"""Configure/apply managed Work IQ billing or verify approved existing-effective billing read-only."""

import argparse
import json
import os
import sys
from pathlib import Path
from uuid import uuid4

from tools import azure_demo_auth as auth, env_config, live_demo, provision_workiq_auth as wi, workiq_billing as billing

GROUP = "IQ_WORKIQ_BILLING_GROUP_ID"
POLICY = "IQ_WORKIQ_BILLING_POLICY_ID"
CREATE_ID = "IQ_WORKIQ_BILLING_CREATE_ID"
LINK_ID = "IQ_WORKIQ_BILLING_LINK_ID"
GROUP_CREATE_ID = "IQ_WORKIQ_BILLING_GROUP_CREATE_ID"
COORDINATES = ("IQ_WORKIQ_BILLING_SUBSCRIPTION_ID", "IQ_WORKIQ_BILLING_RESOURCE_GROUP",
               "IQ_WORKIQ_BILLING_REGION", "IQ_WORKIQ_MONTHLY_CREDITS")
PINS = frozenset({"IQ_M365_TENANT_ID", "IQ_WORKIQ_ACCOUNT", "IQ_WORKIQ_USER_OID",
                  GROUP, POLICY, CREATE_ID, LINK_ID, GROUP_CREATE_ID})


def add_discovery_args(parser):
    parser.add_argument("--discover-ids", nargs="?", const="all", choices=("all", "group"),
                        help="Find existing billing IDs and save them in .env without changing Graph.")
    parser.add_argument("--billing-group-name", help="Exact approved security group name for --discover-ids.")
    parser.add_argument("--billing-policy-name", help="Exact approved policy name for --discover-ids.")


def validate_discovery_args(parser, args):
    names = (args.billing_group_name, args.billing_policy_name)
    if args.discover_ids and (args.apply or getattr(args, "stage", "workiq-billing") != "workiq-billing"):
        parser.error("--discover-ids is only for workiq-billing without --apply.")
    if any(name is not None for name in names) and not args.discover_ids:
        parser.error("Billing names require --discover-ids.")
    if any(name is not None and not name.strip() for name in names):
        parser.error("Billing names must not be blank.")
    if args.discover_ids == "group" and (args.billing_group_name is None or args.billing_policy_name is not None):
        parser.error("--discover-ids group requires --billing-group-name and does not accept a policy name.")


def _setting(key):
    return os.environ.get(key, "").strip()


def _missing_settings():
    keys = [GROUP]
    if not _setting(POLICY) or _setting(CREATE_ID) or any(_setting(key) for key in COORDINATES):
        keys.extend(COORDINATES)
    return [key for key in keys if not _setting(key)]


def _verify_azure_target(tenant, admin, cache, target, *, create_resource_group=False,
                         allow_missing_resource_group=False, location="eastus"):
    env = wi._admin_cli_env(cache)
    subscription = ("--subscription", target.subscription)
    try:
        profile = auth.cli_json("account", "show", *subscription, env=env)
        auth.AzureDemoIdentity(tenant, admin).verify_profile(profile, target.subscription)
        if str(profile.get("id", "")).casefold() != target.subscription:
            raise auth.AzureContextError("Azure CLI did not select the approved billing subscription.")
        if not create_resource_group and not allow_missing_resource_group:
            group = auth.cli_json("group", "show", *subscription, "--name", target.resource_group, env=env)
    except auth.AzureContextError:
        raise billing.BillingError(
            "The existing M365 admin session could not verify the approved enabled Azure billing subscription "
            "and resource group in the isolated M365 tenant."
        ) from None
    expected = f"/subscriptions/{target.subscription}/resourceGroups/{target.resource_group}"
    created = False
    if create_resource_group or allow_missing_resource_group:
        if location != "eastus":
            raise billing.BillingError("New Work IQ billing groups use the reviewed eastus setup region.")
        identity = auth.AzureDemoIdentity(tenant, admin, cache)
        token = identity.token(resource="https://management.azure.com/", subscription=target.subscription)
        url = f"https://management.azure.com{expected}?api-version=2021-04-01"
        try:
            group = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        except live_demo.LiveHttpError as error:
            if error.status != 404:
                raise
            if not create_resource_group:
                return None
            live_demo._json_request(
                url, method="PUT", token=token, no_redirect=True,
                extra_headers={"If-None-Match": "*"},
                body={"location": location, "tags": {"iq-demo-track": "workiq-billing"}},
            )
            created = True
            group = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        if created and (
            not isinstance(group, dict) or group.get("location") != location
            or not isinstance(group.get("tags"), dict) or group["tags"].get("iq-demo-track") != "workiq-billing"
        ):
            raise billing.BillingError("The new billing resource group could not be verified; inspect it before retrying.")
    if not isinstance(group, dict) or str(group.get("id", "")).casefold() != expected.casefold():
        raise billing.BillingError("Azure Resource Manager returned a different billing resource group.")
    return created


def administrator_scopes(*, create=False, create_group=False, review=False):
    if review:
        return {"User.Read", "Directory.Read.All", billing.USER_READ_SCOPE, billing.POLICY_READ_SCOPE}
    scopes = {"User.Read", "Directory.Read.All", billing.USER_READ_SCOPE, billing.ASSIGN_SCOPE,
              billing.POLICY_WRITE_SCOPE if create else billing.POLICY_READ_SCOPE}
    if create_group:
        scopes.add("Group.ReadWrite.All")
    return scopes


def _admin_graph(token, tenant, admin, cache, *, apply, create, create_group=False, review=False):
    scopes = administrator_scopes(create=create, create_group=create_group, review=review)
    if review:
        if token is not None:
            return wi._graph_from_token(token, tenant, read_only=True)
        if client := _setting("IQ_WORKIQ_PROVISIONING_CLIENT_ID"):
            return wi._approved_admin_graph(tenant, admin, client, scopes, read_only=True)
        return wi._cached_admin_graph(tenant, admin, cache, read_only=True)
    client = _setting("IQ_WORKIQ_PROVISIONING_CLIENT_ID")
    if token is not None:
        graph = wi._graph_from_token(token, tenant, read_only=not apply)
    elif apply and client:
        graph = wi._approved_admin_graph(tenant, admin, client, scopes)
    else:
        graph = wi._cached_admin_graph(tenant, admin, cache, read_only=not apply)
    if apply:
        available = graph.scopes
        if billing.POLICY_WRITE_SCOPE in available:
            available = available | {billing.POLICY_READ_SCOPE}
        if missing := scopes - available:
            raise billing.BillingError(
                "The existing delegated Graph authorization is missing approved scopes: " + ", ".join(sorted(missing))
            )
    return graph


def _reserve(state, key, message):
    if state.object_id(key, _setting(key)):
        raise billing.BillingError(message)
    state.save({key: str(uuid4())})


def _require_reconciled_policy(state, policy_id):
    if policy_id is None and (state.object_id(CREATE_ID, _setting(CREATE_ID))
                              or state.object_id(LINK_ID, _setting(LINK_ID))):
        raise billing.BillingError("A previous policy write was started. Inspect the tenant and pin the policy ID before retrying.")


def _create_group(graph, state, user_id, name):
    if not name.strip() or len(name) > 120:
        raise billing.BillingError("Use a reviewed billing group name of 1-120 characters.")
    if billing._by_name(graph, "/groups", name):
        raise billing.BillingError("A billing group already has this name; inspect it and pin its ID instead of creating a duplicate.")
    _reserve(state, GROUP_CREATE_ID, "A previous group creation is unconfirmed; inspect it and pin its ID.")
    group = graph.request("POST", "/groups", {
        "displayName": name, "description": "Microsoft IQ demo billing for " + user_id,
        "mailEnabled": False, "mailNickname": "iq-demo-" + user_id.replace("-", ""),
        "securityEnabled": True, "groupTypes": [], "visibility": "Private",
        "isAssignableToRole": False,
        "members@odata.bind": [f"https://graph.microsoft.com/v1.0/users/{user_id}"],
    }, expected_status=201)
    group_id = wi._id(group.get("id"), "Created billing group ID")
    state.save({GROUP: group_id})
    billing._validate_group(graph, group_id, user_id, name=name)
    return group_id


def review_existing(values, *, token=None, require_pin=True):
    """Inspect one pinned user's effective billing; never create or link anything."""
    if any(values.get(key, "").strip() for key in billing.PENDING):
        raise billing.BillingError("Reconcile pending billing/group writes first; do not erase reservations.")
    tenant = wi._id(values.get("IQ_M365_TENANT_ID"), "M365 tenant")
    admin = wi._upn(values.get("IQ_WORKIQ_ADMIN_ACCOUNT") or values.get("IQ_M365_ADMIN_ACCOUNT", ""), "M365 administrator")
    upn = wi._upn(values.get("IQ_WORKIQ_ACCOUNT", ""), "Work IQ query user")
    user_pin = wi._id(values.get("IQ_WORKIQ_USER_OID"), "Query user ID")
    if upn in {admin, values.get("IQ_M365_ACCOUNT", "").casefold(), values.get("IQ_AZURE_ACCOUNT", "").casefold()}:
        raise billing.BillingError("Work IQ billing requires a separate non-admin query user.")
    cache = values.get("IQ_WORKIQ_AZURE_CONFIG_DIR") or values.get("IQ_M365_ADMIN_AZURE_CONFIG_DIR") or str(
        Path.home() / ".azure-iq-m365-admin"
    )
    graph = _admin_graph(token, tenant, admin, cache, apply=False, create=False, review=True)
    admin_id = wi._verify_admin(graph, tenant, admin)
    user_id = wi._query_user(graph, upn, admin_id, user_pin)
    return billing.effective_policy_review(
        graph, tenant, user_id, approved_policy=(values.get(POLICY) or None) if require_pin else None,
    )


def configure_inputs(tenant, admin, cache, original_env, *, allow_missing_resource_group=False):
    if not sys.stdin.isatty():
        raise billing.BillingError("Run --configure in an interactive terminal to review billing inputs.")
    if any(_setting(key) for key in (POLICY, CREATE_ID, LINK_ID, GROUP_CREATE_ID)):
        raise billing.BillingError("Existing or pending billing writes require reconciliation; use --discover-ids for reuse.")
    before = {}
    env_config.load_env(environ=before)
    keys = ("IQ_WORKIQ_PROVISIONING_CLIENT_ID", *COORDINATES, GROUP)
    if any(key in original_env for key in keys):
        raise billing.BillingError("Unset Work IQ billing/client process overrides before saving reviewed inputs.")

    def prompt(key, label):
        current = _setting(key)
        return input(label + (f" [{current}]" if current else "") + ": ").strip() or current

    print(wi.RISK, file=sys.stderr)
    settings = {
        "IQ_WORKIQ_PROVISIONING_CLIENT_ID": wi._id(
            prompt(keys[0], "Already admin-consented public provisioning client ID"), keys[0],
        ),
    }
    inputs = [prompt(key, label) for key, label in zip(COORDINATES, (
        f"Approved Azure billing subscription in M365 tenant {tenant}",
        ("Approved existing or NEW billing resource group (created only after final deployment approval)"
         if allow_missing_resource_group else "Existing approved billing resource group"),
        "Billing geography key (for example UnitedStates; not eastus)",
        "Approved positive monthly Copilot Credits limit (not a total Azure spending cap)",
    ))]
    target = billing.BillingTarget.parse(*inputs)
    settings.update(dict(zip(COORDINATES, (
        target.subscription, target.resource_group, target.region, str(target.monthly_credits),
    ))))
    group = prompt(GROUP, "Existing single-query-user security group ID (blank to name a new group)")
    name = None
    if group:
        settings[GROUP] = wi._id(group, GROUP)
    else:
        name = input("Approved name of a new private single-query-user billing group: ").strip()
        if not name or len(name) > 120 or any(ord(char) < 32 for char in name):
            raise billing.BillingError("Use a reviewed billing group name of 1-120 characters.")
    for key, value in settings.items():
        if before.get(key) and before[key].casefold() != value.casefold():
            raise billing.BillingError(f"{key} is already configured differently; no settings were overwritten.")
    guards = {key: before.get(key, "") for key in (
        "IQ_M365_TENANT_ID", "IQ_M365_ADMIN_ACCOUNT", "IQ_M365_ADMIN_AZURE_CONFIG_DIR",
        "IQ_WORKIQ_ADMIN_ACCOUNT", "IQ_WORKIQ_AZURE_CONFIG_DIR", "IQ_WORKIQ_ACCOUNT", "IQ_WORKIQ_USER_OID",
        POLICY, CREATE_ID, LINK_ID, GROUP_CREATE_ID,
    )}
    command = [sys.executable, "-m", "tools.setup_demo", "--apply", "--register-providers",
               "--confirm-azure-tenant", _setting("IQ_AZURE_TENANT_ID"), "--confirm-m365-tenant", tenant,
               "--ack-costs", "--ack-preview-and-billing", "--enable-workiq", "--grant-workiq-consent"]
    if auth.search_uses_fabric():
        command += ["--confirm-search-tenant", wi._id(_setting("IQ_FABRIC_TENANT_ID"), "Fabric/Search tenant")]
    if name:
        command += ["--create-billing-group", name]
    group_status = _verify_azure_target(
        tenant, admin, cache, target, allow_missing_resource_group=allow_missing_resource_group,
    ) if allow_missing_resource_group else _verify_azure_target(tenant, admin, cache, target)
    print(json.dumps({"tenant": tenant, "queryUser": _setting("IQ_WORKIQ_ACCOUNT"), "settings": settings,
                      "newBillingGroup": name, "cloudChanges": False,
                      "billingResourceGroup": "missing-create-after-approval" if group_status is None else "verified",
                      }, indent=2), file=sys.stderr)
    if input("Save only these inputs, without activation, consent, or billing writes? [y/N]: ").strip().casefold() not in ("y", "yes"):
        raise billing.BillingError("Configuration cancelled; no settings were saved.")
    saved = guards | settings
    env_config.write_env_defaults(
        saved, environ=original_env, fill_empty=True, replace_existing={key: before.get(key, "") for key in saved},
    )
    return {"mode": "configure", "status": "configured", "cloudChanges": False,
            "authorizationVerified": False, "settings": settings, "reviewBeforeRunning": command}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Link an approved group or create and link a reviewed policy.")
    parser.add_argument("--configure", action="store_true",
                        help="Interactively verify and save approved billing/client inputs only; no Graph writes or consent.")
    parser.add_argument("--confirm-tenant", default="", help="Exact isolated M365 tenant UUID for apply.")
    parser.add_argument("--confirm-user", default="", help="Exact pinned Work IQ user UPN for apply.")
    parser.add_argument("--ack-preview-and-billing", action="store_true",
                        help="Acknowledge that creating or linking this policy can enable charges.")
    parser.add_argument("--create-group-name", help="Explicitly create a new private static single-query-user billing group.")
    parser.add_argument("--create-resource-group", action="store_true",
                        help="With approved new-policy apply, create a missing Azure billing resource group in eastus.")
    add_discovery_args(parser)
    args = parser.parse_args(argv)
    validate_discovery_args(parser, args)
    if args.configure and (args.apply or args.discover_ids or args.create_group_name):
        parser.error("--configure cannot be combined with apply, discovery, or group creation.")
    if args.create_group_name and not args.apply:
        parser.error("--create-group-name requires --apply.")
    if args.create_resource_group and not args.apply:
        parser.error("--create-resource-group requires --apply.")
    if not args.apply and (args.confirm_tenant or args.confirm_user or args.ack_preview_and_billing):
        parser.error("Billing confirmations require --apply.")
    token = os.environ.pop(wi.ADMIN_TOKEN, None)
    original_env = dict(os.environ)
    mode = "configure" if args.configure else "discover-ids" if args.discover_ids else ("apply" if args.apply else "read-only")
    result = {"mode": mode, "status": "blocked"}
    try:
        env_config.load_env()
        if billing.reuses_effective_policy(os.environ):
            if args.apply or args.configure or args.discover_ids or args.create_group_name or args.create_resource_group:
                raise billing.BillingError("Existing-effective mode is read-only; run without --apply/configure/discovery/group creation.")
            billing.validate_reuse_settings(os.environ)
            review = review_existing(os.environ, token=token)
            billing.verify_review(review, os.environ)
            print(json.dumps({
                "mode": "existing-effective", "status": "ready", "cloudChanges": False,
                "effectiveBilling": "verified", "policyId": review["policyId"], "review": review,
            }, indent=2))
            return 0
        tenant = wi._id(_setting("IQ_M365_TENANT_ID"), "IQ_M365_TENANT_ID")
        wi._id(_setting("IQ_AZURE_TENANT_ID"), "IQ_AZURE_TENANT_ID")
        upn = wi._upn(_setting("IQ_WORKIQ_ACCOUNT"), "IQ_WORKIQ_ACCOUNT")
        user_pin = wi._id(_setting("IQ_WORKIQ_USER_OID"), "IQ_WORKIQ_USER_OID")
        admin = wi._upn(_setting("IQ_WORKIQ_ADMIN_ACCOUNT") or _setting("IQ_M365_ADMIN_ACCOUNT"),
                        "M365 billing administrator")
        if upn in {admin, _setting("IQ_M365_ACCOUNT").casefold(), _setting("IQ_AZURE_ACCOUNT").casefold()}:
            raise billing.BillingError("Work IQ billing requires a separate non-admin query user.")
        cache = (_setting("IQ_WORKIQ_AZURE_CONFIG_DIR") or _setting("IQ_M365_ADMIN_AZURE_CONFIG_DIR")
                 or str(Path.home() / ".azure-iq-m365-admin"))
        result.update(tenant=tenant, queryUpn=upn, missingApplySettings=_missing_settings())
        if args.configure:
            result = configure_inputs(tenant, admin, cache, original_env)
            print(json.dumps(result, indent=2))
            return 0
        if args.create_group_name:
            result["missingApplySettings"] = [key for key in result["missingApplySettings"] if key != GROUP]
        policy_id = _setting(POLICY) or None
        if args.create_resource_group and policy_id:
            result["billingResourceGroupCreation"] = "not-needed-for-pinned-policy"
        if args.apply:
            if (not args.ack_preview_and_billing or args.confirm_tenant != tenant
                    or wi._upn(args.confirm_user, "--confirm-user") != upn):
                raise billing.BillingError("Apply requires exact M365 tenant and query user confirmations and billing acknowledgement.")
            if result["missingApplySettings"]:
                raise billing.BillingError("Set the approved billing settings: " + ", ".join(result["missingApplySettings"]))
        if args.apply or args.discover_ids:
            state = wi.LocalState(None, original_env, keys=PINS | frozenset(COORDINATES))
            context = {"IQ_M365_TENANT_ID": tenant, "IQ_WORKIQ_ACCOUNT": upn, "IQ_WORKIQ_USER_OID": user_pin}
            state.check(context)
            group_id = state.object_id(GROUP, _setting(GROUP))
            if args.discover_ids != "group":
                policy_id = state.object_id(POLICY, policy_id)
                _require_reconciled_policy(state, policy_id)
                coordinates = tuple(map(_setting, COORDINATES))
                if any(coordinates) or _setting(CREATE_ID):
                    if not all(coordinates):
                        raise billing.BillingError("Set all approved billing coordinates and the monthly credits limit.")
                    target = billing.BillingTarget.parse(*coordinates)
                else:
                    target = None
        graph = _admin_graph(token, tenant, admin, cache, apply=args.apply, create=args.apply and policy_id is None,
                             create_group=bool(args.create_group_name and not group_id))
        admin_id = wi._verify_admin(graph, tenant, admin)
        user_id = wi._query_user(graph, upn, admin_id, user_pin)
        result.update(queryUser="verified", effectiveBilling="unverified")
        if args.create_group_name and not group_id:
            group_id = _create_group(graph, state, user_id, args.create_group_name)
            result["groupCreated"] = True
        elif args.create_group_name:
            billing._validate_group(graph, group_id, user_id, name=args.create_group_name)
        if args.discover_ids:
            if args.discover_ids == "group":
                group_id = billing.discover_group(graph, user_id, name=args.billing_group_name, group_id=group_id)
                saved = {GROUP: group_id}
                result["effectiveBilling"] = "not-checked"
            else:
                group_id, policy_id, verified = billing.discover_ids(
                    graph, user_id, policy_id=policy_id, group_id=group_id, target=target,
                    policy_name=args.billing_policy_name, group_name=args.billing_group_name,
                )
                saved = {GROUP: group_id, POLICY: policy_id}
                result["effectiveBilling"] = "verified" if verified else "unverified"
            state.save(saved, context=context)
            result.update(savedIds=saved, missingApplySettings=_missing_settings())
        elif not args.apply:
            result["policyId"] = billing.verify_user(graph, user_id, approved_policy=policy_id)
            result["effectiveBilling"] = "verified"
        else:
            def create():
                if args.create_resource_group:
                    result["billingResourceGroupCreated"] = _verify_azure_target(
                        tenant, admin, cache, target, create_resource_group=True,
                    )
                else:
                    _verify_azure_target(tenant, admin, cache, target)
                created_id = billing.create_policy(
                    graph, user_id, target, reserve=lambda: _reserve(
                        state, CREATE_ID, "A previous policy creation is unconfirmed; inspect it and pin its ID.",
                    ),
                )
                result.update(policyId=created_id, policyCreated=True)
                state.save({POLICY: created_id})
                return created_id

            def reserve_link():
                _reserve(state, LINK_ID, "A previous group link is unconfirmed; inspect the policy audience before retrying.")

            billing.apply_assignment(
                graph, user_id, group_id, policy_id, target=target, create=create, reserve_link=reserve_link, result=result,
            )
            result["effectiveBilling"] = "verified"
        result["status"] = "ready"
    except (ValueError, OSError, live_demo.LiveServiceError) as error:
        result["error"] = str(error)
    except (EOFError, KeyboardInterrupt):
        result["error"] = "Configuration interrupted; inspect saved state before retrying."
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ready" else 2


if __name__ == "__main__":
    raise SystemExit(main())
