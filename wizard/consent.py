"""Review provisioning-client consent; write only after explicit administrator approval."""

import argparse
import hashlib
import json
import os
import sys
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import quote

from tools import azure_demo_auth as auth, env_config
from tools import provision_workiq_auth as wi, provision_workiq_billing as billing
from tools import provision_workiq_user as user, workiq_billing
from wizard.state import Journal

GRAPH_APP = "00000003-0000-0000-c000-000000000000"
GRANT_SCOPES = {"DelegatedPermissionGrant.ReadWrite.All", "Directory.ReadWrite.All"}


def required_scopes(values, *, grant_native=False, assign_license=False, create_group=False):
    reuse = workiq_billing.reuses_effective_policy(values)
    if reuse and create_group:
        raise wi.ProvisionError("Existing-effective billing cannot request new billing-group permissions.")
    return (
        user.administrator_scopes(
            assign_license=assign_license,
            reuse_user=bool(values.get("IQ_WORKIQ_ACCOUNT") and values.get("IQ_WORKIQ_USER_OID")),
        )
        | wi.administrator_scopes(allow_consent_write=grant_native)
        | billing.administrator_scopes(
            review=reuse, create=not bool(values.get(billing.POLICY, "").strip()), create_group=create_group,
        )
    )


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def administrator_graph(values, *, apply=False):
    tenant = wi._id(values.get("IQ_M365_TENANT_ID"), "M365 tenant")
    admin = wi._upn(values.get("IQ_WORKIQ_ADMIN_ACCOUNT") or values.get("IQ_M365_ADMIN_ACCOUNT"),
                    "M365 administrator")
    client = wi._id(values.get("IQ_WORKIQ_PROVISIONING_CLIENT_ID"), "Provisioning client")
    cache = (values.get("IQ_WORKIQ_AZURE_CONFIG_DIR") or values.get("IQ_M365_ADMIN_AZURE_CONFIG_DIR")
             or str(Path.home() / ".azure-iq-m365-admin"))
    graph = wi._cached_admin_graph(tenant, admin, cache, read_only=not apply)
    claims = auth.token_claims(graph._token)
    if wi._id(claims.get("azp") or claims.get("appid"), "Existing administrator client") == client:
        raise wi.ProvisionError("Use a separately preauthorized administrator client, not the app receiving consent.")
    return graph


def review(graph, values, **options):
    tenant = wi._id(values.get("IQ_M365_TENANT_ID"), "M365 tenant")
    client = wi._id(values.get("IQ_WORKIQ_PROVISIONING_CLIENT_ID"), "Provisioning client")
    admin = wi._upn(values.get("IQ_WORKIQ_ADMIN_ACCOUNT") or values.get("IQ_M365_ADMIN_ACCOUNT"),
                    "M365 administrator")
    admin_id = wi._verify_admin(graph, tenant, admin)
    scopes = required_scopes(values, **options)
    app = wi._one(graph.collection(
        wi._query("applications", "appId", client)
        + "&$select=id,appId,displayName,signInAudience,isFallbackPublicClient,publicClient"
    ), "provisioning application")
    public = app.get("publicClient")
    if (app.get("appId") != client or app.get("signInAudience") != "AzureADMyOrg"
            or not isinstance(public, dict) or not isinstance(public.get("redirectUris"), list)
            or "http://localhost" not in public["redirectUris"]):
        raise wi.ProvisionError("Use the configured single-tenant public provisioning app with http://localhost.")
    wi._id(app.get("id"), "Provisioning application object")
    principal = wi._one(graph.collection(
        wi._query("servicePrincipals", "appId", client) + "&$select=id,appId"
    ), "existing provisioning service principal")
    resource = wi._one(graph.collection(
        wi._query("servicePrincipals", "appId", GRAPH_APP) + "&$select=id,appId,oauth2PermissionScopes"
    ), "Microsoft Graph service principal")
    if principal.get("appId") != client or resource.get("appId") != GRAPH_APP:
        raise wi.ProvisionError("Service principal application IDs differ from the reviewed clients.")
    principal_id = wi._id(principal.get("id"), "Provisioning service principal")
    resource_id = wi._id(resource.get("id"), "Microsoft Graph service principal")
    definitions = resource.get("oauth2PermissionScopes")
    if not isinstance(definitions, list) or any(not isinstance(item, dict) for item in definitions):
        raise wi.ProvisionError("Graph returned incomplete delegated permission definitions.")
    enabled = {item.get("value") for item in definitions if item.get("isEnabled") is True}
    if scopes - enabled:
        raise wi.ProvisionError("Graph lacks enabled delegated scopes: " + ", ".join(sorted(scopes - enabled)))
    grants = []
    for grant in graph.collection(wi._query("oauth2PermissionGrants", "clientId", principal_id)):
        if grant.get("clientId") != principal_id:
            raise wi.ProvisionError("Graph returned consent for another client.")
        if grant.get("resourceId") != resource_id:
            continue
        kind, subject, scope = grant.get("consentType"), grant.get("principalId"), grant.get("scope")
        if (not isinstance(grant.get("id"), str) or not grant["id"]
                or not isinstance(scope, str) or kind not in {"Principal", "AllPrincipals"}
                or (kind == "AllPrincipals" and subject is not None)):
            raise wi.ProvisionError("Existing Graph consent is incomplete; inspect it before proceeding.")
        if kind == "Principal":
            wi._id(subject, "Consent user")
        grants.append({
            "id": grant["id"], "consentType": kind, "principalId": subject, "scopes": sorted(set(scope.split())),
        })
    grants.sort(key=lambda grant: grant["id"])
    own = [grant for grant in grants if grant["consentType"] == "Principal" and grant["principalId"] == admin_id]
    tenantwide = [grant for grant in grants if grant["consentType"] == "AllPrincipals"]
    if len(own) > 1 or len(tenantwide) > 1:
        raise wi.ProvisionError("Duplicate administrator/tenant-wide grants require manual reconciliation.")
    own_scopes = set(own[0]["scopes"]) if own else set()
    tenant_scopes = set(tenantwide[0]["scopes"]) if tenantwide else set()
    missing = scopes - own_scopes - tenant_scopes
    after = own_scopes | missing
    if len(" ".join(sorted(after))) > 3850:
        raise wi.ProvisionError("The administrator grant would exceed the Graph scope length limit.")
    other_grants = [grant for grant in grants if grant not in own]
    return {
        "status": "needs-consent" if missing else "ready",
        "tenant": tenant, "administrator": admin, "administratorId": admin_id,
        "provisioningClientId": client, "displayName": app.get("displayName"),
        "clientServicePrincipalId": principal_id, "resourceServicePrincipalId": resource_id,
        "requiredScopes": sorted(scopes), "missingScopes": sorted(missing),
        "existingAdministratorScopes": sorted(own_scopes), "existingTenantWideScopes": sorted(tenant_scopes),
        "consentType": "Principal", "administratorGrantId": own[0]["id"] if own else None,
        "scopeAfterApproval": sorted(after), "bootstrapCanManageConsent": bool(graph.scopes & GRANT_SCOPES),
        "stateSHA256": _digest({"application": app, "administrator": admin_id, "grants": grants}),
        "preservedGrantsSHA256": _digest(other_grants),
    }


def apply_review(graph, values, reviewed, *, confirmation, **options):
    if confirmation != "CONSENT " + reviewed["provisioningClientId"]:
        raise wi.ProvisionError("Consent was not explicitly approved; no writes performed.")
    current = review(graph, values, **options)
    if current != reviewed:
        raise wi.ProvisionError("Consent or app configuration changed during review; review again before writing.")
    if not current["missingScopes"]:
        return current
    if not current["bootstrapCanManageConsent"]:
        raise wi.ProvisionError(
            "The existing administrator client lacks DelegatedPermissionGrant.ReadWrite.All. "
            "An authorized administrator must establish bootstrap consent separately in Entra; no retry or grant was made."
        )
    scope = " ".join(current["scopeAfterApproval"])
    grant_id = current["administratorGrantId"]
    if grant_id:
        graph.request("PATCH", "/oauth2PermissionGrants/" + quote(grant_id, safe=""),
                      {"scope": scope}, expected_status=204)
    else:
        body = {
            "clientId": current["clientServicePrincipalId"], "resourceId": current["resourceServicePrincipalId"],
            "consentType": "Principal", "principalId": current["administratorId"], "scope": scope,
        }
        created = graph.request("POST", "/oauth2PermissionGrants", body, expected_status=201)
        grant_id = created.get("id")
        if (not isinstance(grant_id, str) or not grant_id
                or not isinstance(created.get("scope"), str) or set(created["scope"].split()) != set(scope.split())
                or any(created.get(key) != value for key, value in body.items() if key != "scope")):
            raise wi.ProvisionError("Graph did not confirm the requested grant. Inspect consent before retrying.")
    verified = review(graph, values, **options)
    if (verified["missingScopes"] or verified["administratorGrantId"] != grant_id
            or verified["scopeAfterApproval"] != current["scopeAfterApproval"]
            or verified["preservedGrantsSHA256"] != current["preservedGrantsSHA256"]):
        raise wi.ProvisionError("Consent verification changed or failed. Inspect actual grants before retrying.")
    return verified


def prepare(values, *, apply=False, prompt=input, **options):
    graph = administrator_graph(values, apply=apply)
    reviewed = review(graph, values, **options)
    print(json.dumps(reviewed, indent=2))
    print("New consent is limited to this administrator, not all tenant users.")
    print("Existing tenant-wide/other-user grants and application configuration are not changed.")
    print("User/app/grant write scopes are privileged. Review the exact list; MFA and administrator roles still apply.")
    if apply and reviewed["missingScopes"]:
        if not sys.stdin.isatty():
            raise wi.ProvisionError("Run consent approval in an interactive terminal; piped approval is not accepted.")
        if not reviewed["bootstrapCanManageConsent"]:
            raise wi.ProvisionError(
                "The existing administrator client needs separately approved DelegatedPermissionGrant.ReadWrite.All "
                "and an authorized directory role. No automatic bootstrap consent or sign-in was attempted."
            )
        confirmation = prompt("Type CONSENT " + reviewed["provisioningClientId"] + " to approve only these additions: ")
        return apply_review(graph, values, reviewed, confirmation=confirmation.strip(), **options)
    return reviewed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Review and explicitly approve administrator-only additions.")
    parser.add_argument("--client-id", help="Registered public provisioning client; defaults to the pinned .env value.")
    parser.add_argument("--confirm-tenant", help="Exact M365 tenant UUID, required with --apply.")
    parser.add_argument("--include-native-consent", action="store_true", help="Include later native Work IQ consent-write authority.")
    parser.add_argument("--include-license-assignment", action="store_true", help="Include the optional approved license-assignment scope.")
    parser.add_argument("--include-group-creation", action="store_true", help="Include managed billing-group creation scope.")
    args = parser.parse_args(argv)
    try:
        values = {}
        env_config.load_env(environ=values)
        saved = dict(values)
        if args.client_id:
            if values.get("IQ_WORKIQ_PROVISIONING_CLIENT_ID") not in ("", None, args.client_id):
                raise wi.ProvisionError("--client-id differs from the pinned provisioning app; no changes made.")
            values["IQ_WORKIQ_PROVISIONING_CLIENT_ID"] = args.client_id
        if args.apply and (args.confirm_tenant != values.get("IQ_M365_TENANT_ID") or not sys.stdin.isatty()):
            raise wi.ProvisionError("Apply requires the exact --confirm-tenant and an interactive terminal.")
        overrides = sorted(env_config.CONFIG_KEYS.intersection(os.environ))
        if overrides:
            raise wi.ProvisionError("Unset demo process overrides so .env remains authoritative: " + ", ".join(overrides))
        from wizard.cli import _configuration

        def approve(label):
            answer = input(label)
            current = {}
            env_config.load_env(environ=current)
            if current != saved:
                raise wi.ProvisionError("Configuration changed during consent review; no writes performed.")
            return answer

        journal = Journal(Path(__file__).resolve().parent / ".state")
        with journal.lock() if args.apply else nullcontext():
            with _configuration(values, dict(os.environ)):
                result = prepare(
                    values, apply=args.apply, prompt=approve, grant_native=args.include_native_consent,
                    assign_license=args.include_license_assignment, create_group=args.include_group_creation,
                )
        print(json.dumps({"mode": "apply" if args.apply else "review", "status": result["status"]}, indent=2))
    except (ValueError, OSError, EOFError, KeyboardInterrupt) as error:
        print(f"Provisioning consent blocked: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
