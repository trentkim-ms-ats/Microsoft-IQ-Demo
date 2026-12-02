"""Audit, discover, or apply Work IQ billing for one pinned M365 user."""

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

from tools import azure_demo_auth as auth, env_config, provision_workiq_auth as wi, workiq_billing as billing

GROUP = "IQ_WORKIQ_BILLING_GROUP_ID"
POLICY = "IQ_WORKIQ_BILLING_POLICY_ID"
CREATE_ID = "IQ_WORKIQ_BILLING_CREATE_ID"
LINK_ID = "IQ_WORKIQ_BILLING_LINK_ID"
COORDINATES = ("IQ_WORKIQ_BILLING_SUBSCRIPTION_ID", "IQ_WORKIQ_BILLING_RESOURCE_GROUP",
               "IQ_WORKIQ_BILLING_REGION", "IQ_WORKIQ_MONTHLY_CREDITS")
PINS = frozenset({"IQ_M365_TENANT_ID", "IQ_WORKIQ_ACCOUNT", "IQ_WORKIQ_USER_OID", GROUP, POLICY, CREATE_ID, LINK_ID})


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


def _verify_azure_target(tenant, admin, cache, target):
    env = wi._admin_cli_env(cache)
    subscription = ("--subscription", target.subscription)
    try:
        profile = auth.cli_json("account", "show", *subscription, env=env)
        auth.AzureDemoIdentity(tenant, admin).verify_profile(profile, target.subscription)
        if str(profile.get("id", "")).casefold() != target.subscription:
            raise auth.AzureContextError("Azure CLI did not select the approved billing subscription.")
        group = auth.cli_json("group", "show", *subscription, "--name", target.resource_group, env=env)
    except auth.AzureContextError:
        raise billing.BillingError(
            "The existing M365 admin session could not verify the approved enabled Azure billing subscription "
            "and resource group in the isolated M365 tenant."
        ) from None
    expected = f"/subscriptions/{target.subscription}/resourceGroups/{target.resource_group}"
    if not isinstance(group, dict) or str(group.get("id", "")).casefold() != expected.casefold():
        raise billing.BillingError("Azure Resource Manager returned a different billing resource group.")


def _admin_graph(token, tenant, admin, cache, *, apply, create):
    scopes = {"User.Read", "Directory.Read.All", billing.USER_READ_SCOPE, billing.ASSIGN_SCOPE,
              billing.POLICY_WRITE_SCOPE if create else billing.POLICY_READ_SCOPE}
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Link an approved group or create and link a reviewed policy.")
    parser.add_argument("--confirm-tenant", default="", help="Exact isolated M365 tenant UUID for apply.")
    parser.add_argument("--confirm-user", default="", help="Exact pinned Work IQ user UPN for apply.")
    parser.add_argument("--ack-preview-and-billing", action="store_true",
                        help="Acknowledge that creating or linking this policy can enable charges.")
    add_discovery_args(parser)
    args = parser.parse_args(argv)
    validate_discovery_args(parser, args)
    if not args.apply and (args.confirm_tenant or args.confirm_user or args.ack_preview_and_billing):
        parser.error("Billing confirmations require --apply.")
    token = os.environ.pop(wi.ADMIN_TOKEN, None)
    original_env = dict(os.environ)
    mode = "discover-ids" if args.discover_ids else ("apply" if args.apply else "read-only")
    result = {"mode": mode, "status": "blocked"}
    try:
        env_config.load_env()
        tenant = wi._id(_setting("IQ_M365_TENANT_ID"), "IQ_M365_TENANT_ID")
        if tenant == wi._id(_setting("IQ_AZURE_TENANT_ID"), "IQ_AZURE_TENANT_ID"):
            raise billing.BillingError("Billing must use the isolated M365 tenant, not the Azure demo tenant.")
        upn = wi._upn(_setting("IQ_WORKIQ_ACCOUNT"), "IQ_WORKIQ_ACCOUNT")
        user_pin = wi._id(_setting("IQ_WORKIQ_USER_OID"), "IQ_WORKIQ_USER_OID")
        admin = wi._upn(_setting("IQ_WORKIQ_ADMIN_ACCOUNT") or _setting("IQ_M365_ADMIN_ACCOUNT"),
                        "M365 billing administrator")
        if upn in {admin, _setting("IQ_M365_ACCOUNT").casefold(), _setting("IQ_AZURE_ACCOUNT").casefold()}:
            raise billing.BillingError("Work IQ billing requires a separate non-admin query user.")
        cache = (_setting("IQ_WORKIQ_AZURE_CONFIG_DIR") or _setting("IQ_M365_ADMIN_AZURE_CONFIG_DIR")
                 or str(Path.home() / ".azure-iq-m365-admin"))
        result.update(tenant=tenant, queryUpn=upn, missingApplySettings=_missing_settings())
        policy_id = _setting(POLICY) or None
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
        graph = _admin_graph(token, tenant, admin, cache, apply=args.apply, create=args.apply and policy_id is None)
        admin_id = wi._verify_admin(graph, tenant, admin)
        user_id = wi._query_user(graph, upn, admin_id, user_pin)
        result.update(queryUser="verified", effectiveBilling="unverified")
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
    except (ValueError, OSError) as error:
        result["error"] = str(error)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ready" else 2


if __name__ == "__main__":
    raise SystemExit(main())
