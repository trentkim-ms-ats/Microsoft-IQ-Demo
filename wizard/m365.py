"""Prepare the configured demo user's Track 2 consent/sharing and functional checks."""

import hashlib
import json
import os
import sys
from contextlib import ExitStack, contextmanager
from urllib.parse import quote

from tools import azure_demo_auth as auth, env_config, m365_auth, provision_m365 as provision
from tools import provision_workiq_auth as wi, publish_m365 as publisher, register_m365_app as registration
from tools import verify_m365
from wizard.state import _open

ADMIN_SCOPES = {
    "User.Read", "Directory.Read.All", "Application.ReadWrite.All", "DelegatedPermissionGrant.ReadWrite.All",
}


@contextmanager
def _locks():
    with ExitStack() as stack:
        for path in (registration.LOCK_PATH, provision.LOCK_PATH, publisher.LOCK_PATH):
            lock = stack.enter_context(os.fdopen(_open(path, os.O_CREAT | os.O_RDWR), "r+b"))
            try:
                env_config.fcntl.flock(lock.fileno(), env_config.fcntl.LOCK_EX | env_config.fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise ValueError("Another Track 2 tool is running; retry after it finishes.") from error
        yield


def _local_snapshot():
    paths = (env_config.DEFAULT_PATH, auth.TRACK2_CONFIG, provision.PUBLISH_CONFIG_PATH,
             registration.STATE_PATH, publisher.STATE_PATH)
    result = {}
    for path in paths:
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Prepare the existing Track 2 configuration/receipts first: {path.name}.")
        result[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def _admin(values):
    tenant = wi._id(values.get("IQ_M365_TENANT_ID"), "M365 tenant")
    admin = wi._upn(values.get("IQ_WORKIQ_ADMIN_ACCOUNT") or values.get("IQ_M365_ADMIN_ACCOUNT"), "M365 administrator")
    client = wi._id(values.get("IQ_WORKIQ_PROVISIONING_CLIENT_ID"), "Existing provisioning client")
    graph = wi._approved_admin_graph(tenant, admin, client, ADMIN_SCOPES)
    return graph, wi._verify_admin(graph, tenant, admin)


def consent_review(graph, config, state, publisher_id, query_id):
    tenant = wi._id(config["tenantId"], "M365 tenant")
    if (state.get("tenantId") != tenant
            or str(state.get("publisherUpn", "")).casefold() != config["publisherUpn"].casefold()):
        raise ValueError("Track 2 app state differs from the selected tenant/publisher.")
    client = wi._id(state.get("clientId"), "Track 2 client")
    app_id = wi._id(state.get("applicationObjectId"), "Track 2 application object")
    principal_id = wi._id(state.get("servicePrincipalId"), "Track 2 service principal")
    claims = auth.token_claims(graph._token)
    if str(claims.get("azp") or claims.get("appid", "")).casefold() == client:
        raise ValueError("The Track 2 client cannot approve its own permissions.")
    resource = wi._one(graph.collection(
        wi._query("servicePrincipals", "appId", registration.GRAPH_APP_ID)
        + "&$select=id,appId,oauth2PermissionScopes"
    ), "Microsoft Graph service principal")
    resource_id = wi._id(resource.get("id"), "Microsoft Graph principal")
    if resource.get("appId") != registration.GRAPH_APP_ID:
        raise ValueError("The permission resource is not Microsoft Graph.")
    scopes = registration.FULL_DEMO_SCOPES
    definitions = resource.get("oauth2PermissionScopes")
    if not isinstance(definitions, list) or not all(isinstance(item, dict) for item in definitions):
        raise ValueError("Graph returned incomplete delegated scope definitions.")
    scope_ids = {item["value"]: item["id"] for item in definitions
                 if item.get("isEnabled") is True and item.get("value") in scopes and item.get("id")}
    if set(scope_ids) != scopes:
        raise ValueError("Graph is missing required enabled delegated scopes.")
    app = graph.request("GET", f"/applications/{app_id}?"
                        "$select=id,appId,displayName,signInAudience,isFallbackPublicClient,publicClient,requiredResourceAccess")
    expected, upgrade = registration.review_full_demo_app(app, scope_ids)
    principal = graph.request("GET", f"/servicePrincipals/{principal_id}?$select=id,appId")
    if (app["id"] != app_id or app["appId"] != client
            or principal.get("id") != principal_id or principal.get("appId") != client):
        raise ValueError("Track 2 app or service principal differs from saved IDs.")
    grants = graph.collection(wi._query("oauth2PermissionGrants", "clientId", principal_id))
    reviewed = []
    for grant in grants:
        if grant.get("clientId") != principal_id:
            raise ValueError("Graph returned a grant for another client.")
        if grant.get("resourceId") != resource_id:
            continue
        kind = grant.get("consentType")
        if (kind not in {"Principal", "AllPrincipals"} or not grant.get("id")
                or not isinstance(grant.get("scope"), str)
                or (kind == "AllPrincipals" and grant.get("principalId") is not None)):
            raise ValueError("Existing delegated consent is incomplete.")
        if kind == "Principal":
            wi._id(grant.get("principalId"), "Consent user")
        reviewed.append(grant)
    changes = []
    for label, user_id, required in (
        ("publisher", publisher_id, scopes), ("query", query_id, verify_m365.QUERY_SCOPES),
    ):
        own = [grant for grant in reviewed if grant.get("principalId") == user_id and grant["consentType"] == "Principal"]
        wide = [grant for grant in reviewed if grant["consentType"] == "AllPrincipals"]
        if len(own) > 1 or len(wide) > 1:
            raise ValueError("Duplicate user/tenant-wide grants require administrator reconciliation.")
        existing = set(own[0]["scope"].split()) if own else set()
        inherited = set(wide[0]["scope"].split()) if wide else set()
        missing = required - existing - inherited
        after = existing | missing
        if len(" ".join(sorted(after))) > 3850:
            raise ValueError("The merged delegated grant would exceed the Graph scope limit.")
        changes.append({
            "user": label, "principalId": user_id, "requiredScopes": sorted(required),
            "missingScopes": sorted(missing), "scopeAfterApproval": sorted(after),
            "grantId": own[0]["id"] if own else None,
        })
    return {
        "tenantId": tenant, "clientId": client, "applicationObjectId": app_id,
        "servicePrincipalId": principal_id, "resourceId": resource_id,
        "addAppScopes": ["Chat.Read"] if upgrade else [], "users": changes,
        "application": app, "grants": sorted(grants, key=lambda grant: grant.get("id", "")),
        "requiredResourceAccess": expected["requiredResourceAccess"],
    }


def apply_consent(graph, config, state, publisher_id, query_id, reviewed):
    current = consent_review(graph, config, state, publisher_id, query_id)
    if current != reviewed:
        raise ValueError("App or consent changed during review; no consent writes were started.")
    if current["addAppScopes"]:
        graph.request("PATCH", "/applications/" + current["applicationObjectId"],
                      {"requiredResourceAccess": current["requiredResourceAccess"]}, expected_status=204)
    changed = set()
    for user in current["users"]:
        if not user["missingScopes"]:
            continue
        scope = " ".join(user["scopeAfterApproval"])
        if user["grantId"]:
            graph.request("PATCH", "/oauth2PermissionGrants/" + quote(user["grantId"], safe=""),
                          {"scope": scope}, expected_status=204)
        else:
            graph.request("POST", "/oauth2PermissionGrants", {
                "clientId": current["servicePrincipalId"], "resourceId": current["resourceId"],
                "consentType": "Principal", "principalId": user["principalId"], "scope": scope,
            }, expected_status=201)
        changed.add(user["principalId"])
    after = consent_review(graph, config, state, publisher_id, query_id)
    preserved = lambda review: [grant for grant in review["grants"] if
                                grant.get("resourceId") != current["resourceId"] or
                                grant.get("consentType") != "Principal" or grant.get("principalId") not in changed]
    expected_app = current["application"] | {"requiredResourceAccess": current["requiredResourceAccess"]}
    if (after["addAppScopes"] or any(user["missingScopes"] for user in after["users"])
            or preserved(current) != preserved(after) or after["application"] != expected_app):
        raise ValueError("Consent verification failed; inspect actual grants before resuming.")
    for user in current["users"]:
        if user["principalId"] not in changed:
            continue
        actual = next(item for item in after["users"] if item["principalId"] == user["principalId"])
        if actual["scopeAfterApproval"] != user["scopeAfterApproval"]:
            raise ValueError("The changed user grant differs from the approved scopes.")


def sharing_review(config, user, token):
    team = quote(config["teams"]["teamId"], safe="")
    remote, _, _ = provision._request(f"{provision.GRAPH_API}/teams/{team}?$select=id,visibility", token=token)
    if remote.get("id") != config["teams"]["teamId"] or str(remote.get("visibility", "")).casefold() != "private":
        raise ValueError("The saved Team must resolve to the private demo Team.")
    channels = provision._collection(
        f"{provision.GRAPH_API}/teams/{team}/channels?$select=id,displayName,membershipType", token,
    )
    pending_channels = []
    for name in provision.CHANNELS:
        channel = config["teams"]["channels"][name]
        if not any(item.get("id") == channel and item.get("displayName") == name
                   and item.get("membershipType") == "shared" for item in channels):
            raise ValueError("Configured shared channel does not match the saved target: " + name)
        members = provision._collection(
            f"{provision.GRAPH_API}/teams/{team}/channels/{quote(channel, safe='')}/members", token,
        )
        by_id = {provision._member_id(member): member for member in members}
        if user["id"] not in by_id:
            pending_channels.append(name)
    pending_folders = []
    for source in ("sharepoint", "onedrive"):
        target = config[source]
        for path in target["folders"].values():
            item = provision._get_item_by_path(target["driveId"], path, token)
            if not item.get("id") or not isinstance(item.get("folder"), dict):
                raise ValueError("A saved document path did not resolve to a folder.")
            url = f"{provision.GRAPH_API}/drives/{quote(target['driveId'], safe='')}/items/{quote(item['id'], safe='')}/permissions"
            permissions = provision._user_permissions(provision._collection(url, token), user["id"], user["userPrincipalName"])
            if not any(set(permission.get("roles", [])) & {"read", "write", "owner"} for permission in permissions):
                pending_folders.append({"source": source, "driveId": target["driveId"], "itemId": item["id"], "path": path})
    return {"addFolderReadAccess": pending_folders, "addChannelMembership": pending_channels}


def run(values, *, prompt, verify=True):
    if not sys.stdin.isatty() or env_config.fcntl is None:
        raise ValueError("Guided M365 preparation requires an interactive terminal on macOS/Linux; piped approval is not accepted.")
    with _locks():
        snapshot = _local_snapshot()
        config = json.loads(provision.PUBLISH_CONFIG_PATH.read_text(encoding="utf-8"))
        base = json.loads(auth.TRACK2_CONFIG.read_text(encoding="utf-8"))
        state = json.loads(registration.STATE_PATH.read_text(encoding="utf-8"))
        if (config.get("tenantId") != values.get("IQ_M365_TENANT_ID")
                or str(config.get("publisherUpn", "")).casefold() != str(values.get("IQ_M365_ACCOUNT", "")).casefold()
                or base.get("tenantId") != config["tenantId"]
                or str(base.get("publisherUpn", "")).casefold() != config["publisherUpn"].casefold()):
            raise ValueError("Saved Track 2 targets differ from the selected M365 identities.")
        items, receipts = publisher._catalog(), publisher._load_state()
        publisher._validate_config(config, items)
        publisher._validate_state_context(config, receipts)
        if (verify_m365.receipt_failures(items, receipts["items"])
                or receipts.get("contentVersion") != publisher.m365_content.VERSION):
            raise ValueError("Complete the corrected publication first; this flow never creates targets or republishes.")
        account = m365_auth.query_account(config, values)
        print("Track 2 functional checks as the configured demo user: " + account)
        print("No separate test user, account/license creation or access-control checks.")
        graph, admin_id = _admin(values)
        query_id = wi._query_user(graph, account, admin_id, values.get("IQ_WORKIQ_USER_OID"))
        publisher_user = graph.request("GET", "/users/" + quote(config["publisherUpn"], safe="") + "?$select=id,userPrincipalName")
        publisher_id = wi._id(publisher_user.get("id"), "Publisher ID")
        if str(publisher_user.get("userPrincipalName", "")).casefold() != config["publisherUpn"].casefold():
            raise ValueError("The publisher does not match the saved publication.")
        reviewed = consent_review(graph, config, state, publisher_id, query_id)
        print(json.dumps({key: value for key, value in reviewed.items() if key not in {
            "application", "grants", "requiredResourceAccess",
        }}, indent=2))
        print("Only publisher/demo-user Principal consent may be extended; existing grants are preserved.")
        if reviewed["addAppScopes"] or any(user["missingScopes"] for user in reviewed["users"]):
            confirmation = "CONSENT " + reviewed["clientId"]
            if prompt("Type " + confirmation + " to approve these exact additions: ").strip() != confirmation:
                raise ValueError("M365 consent was not approved; no consent writes were started.")
            if _local_snapshot() != snapshot:
                raise ValueError("Local configuration changed during consent review.")
            wi._query_user(graph, account, admin_id, query_id)
            apply_consent(graph, config, state, publisher_id, query_id, reviewed)
        saved_config = config
        config = config | {"queryUpn": account}
        token = m365_auth.publisher_token(config, registration.FULL_DEMO_SCOPES, interactive=True, existing_consent=True)
        profile = m365_auth.publisher_profile(config, token, registration.FULL_DEMO_SCOPES)
        if profile["id"] != publisher_id:
            raise ValueError("Publisher sign-in differs from the reviewed account.")
        user = {"id": query_id, "userPrincipalName": account}
        sharing = sharing_review(config, user, token)
        print(json.dumps({"queryUpn": account, "teamId": config["teams"]["teamId"], **sharing}, indent=2))
        print("Share all demo folders and all seven shared channels with this user. Existing access is preserved.")
        if sharing["addFolderReadAccess"] or sharing["addChannelMembership"]:
            if prompt("Type SHARE " + account + " to approve only these additions: ").strip() != "SHARE " + account:
                raise ValueError("Demo sharing was not approved; no shares were added.")
            if _local_snapshot() != snapshot or sharing_review(config, user, token) != sharing:
                raise ValueError("Sharing or local configuration changed during review; no shares were added.")
            wi._query_user(graph, account, admin_id, query_id)
            for name in sharing["addChannelMembership"]:
                provision._ensure_query_channel_member(
                    config["teams"]["teamId"], config["teams"]["channels"][name], query_id, token,
                )
            for folder in sharing["addFolderReadAccess"]:
                provision._ensure_read_share(folder["driveId"], folder["itemId"], user, token)
        final_sharing = sharing_review(config, user, token)
        if final_sharing["addFolderReadAccess"] or final_sharing["addChannelMembership"]:
            raise ValueError("Demo sharing is not ready; inspect the configured targets before resuming.")
        if _local_snapshot() != snapshot:
            raise ValueError("Local configuration changed; the demo query user was not saved.")
        if config != saved_config:
            path = provision.PUBLISH_CONFIG_PATH
            temporary = path.with_name(path.name + ".m365-wizard.tmp")
            fd = _open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as file:
                    file.write(json.dumps(config, ensure_ascii=False, indent=2) + "\n")
                    file.flush()
                    os.fsync(file.fileno())
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)
        result = {"status": "ready", "tenantId": config["tenantId"], "queryUpn": account,
                  "consent": "verified", "demoSharing": "ready", "fullDemoVerified": False}
        if verify:
            print("Running publication and demo-user search checks; no publication writes.")
            acceptance = verify_m365.verify(config, items, receipts, token, wait_for_index=True, interactive=True)
            result.update(status="succeeded" if acceptance["verificationPassed"] else "incomplete", verification=acceptance)
        return result
