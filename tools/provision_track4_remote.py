"""Prepare the approved remote MCP hosting, Foundry project and scoped delegation."""

import argparse
import json
import os
import re
import sys
import time
import zipfile
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from tools import azure_demo_auth as auth, env_config, foundry_agent, live_demo
from tools import provision_foundry_iq as search, provision_track4_agent, provision_workiq_auth as entra

API = "2025-06-01"
SCOPES = {"User.Read", "Directory.Read.All", "Application.ReadWrite.All", "DelegatedPermissionGrant.ReadWrite.All"}


def plan():
    suffix = os.environ.get("AZURE_AI_ACCOUNT_NAME", "demo").rsplit("-", 1)[-1]
    values = {
        "IQ_TRACK4_MCP_RESOURCE_GROUP": f"rg-iq-demo-track4-{suffix}",
        "IQ_TRACK4_MCP_APP_NAME": f"iq-track4-{suffix}",
        "IQ_TRACK4_MCP_PLAN_NAME": f"iq-track4-plan-{suffix}",
        "FOUNDRY_MCP_CONNECTION": "iq-demo-track4-mcp",
    }
    values = {key: os.environ.get(key, "").strip() or value for key, value in values.items()}
    if any(not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,59}", value) for value in values.values()):
        raise ValueError("Remote hosting and connection names must be lowercase alphanumeric/hyphen names.")
    subscription = str(UUID(os.environ["AZURE_OPENAI_SUBSCRIPTION"]))
    group = os.environ["AZURE_RESOURCE_GROUP"]
    account = os.environ["AZURE_AI_ACCOUNT_NAME"]
    project_id = os.environ.get("FOUNDRY_PROJECT_RESOURCE_ID", "").strip() or (
        f"/subscriptions/{subscription}/resourceGroups/{group}/providers/Microsoft.CognitiveServices/accounts/{account}/projects/iq-track4"
    )
    prefix = f"/subscriptions/{subscription}/resourceGroups/{group}/providers/Microsoft.CognitiveServices/accounts/{account}/projects/"
    if not project_id.startswith(prefix) or not re.fullmatch(r"[a-zA-Z0-9-]+", project_id[len(prefix):]):
        raise ValueError("The new project must remain under the approved existing answer account.")
    values.update(
        FOUNDRY_MCP_TRANSPORT="adapter",
        FOUNDRY_PROJECT_RESOURCE_ID=project_id,
        FOUNDRY_PROJECT_ENDPOINT=f"https://{account}.services.ai.azure.com/api/projects/{project_id[len(prefix):]}",
        FOUNDRY_MCP_ENDPOINT=f"https://{values['IQ_TRACK4_MCP_APP_NAME']}.azurewebsites.net/mcp",
    )
    root = f"/subscriptions/{subscription}/resourceGroups/{values['IQ_TRACK4_MCP_RESOURCE_GROUP']}"
    return {
        "values": values, "subscription": subscription, "location": "eastus",
        "groupId": root, "managedIdentityId": root + "/providers/Microsoft.ManagedIdentity/userAssignedIdentities/track4-mcp",
        "planId": root + "/providers/Microsoft.Web/serverfarms/" + values["IQ_TRACK4_MCP_PLAN_NAME"],
        "appId": root + "/providers/Microsoft.Web/sites/" + values["IQ_TRACK4_MCP_APP_NAME"],
        "hosting": {"sku": "B1", "runtime": "PYTHON|3.14", "alwaysOn": True, "httpsOnly": True},
        "delegation": "own-audience OAuth; server OBO through user-assigned managed-identity federation",
        "newRoles": ["Search Index Data Reader at the existing Search service", "Foundry Agent Consumer at the new project"],
        "preserved": ["F2", "Basic Search", "answer/planner model deployments", "existing Work IQ public client", "billing"],
    }


def administrator_graph():
    return entra._approved_admin_graph(
        os.environ["IQ_M365_TENANT_ID"], os.environ["IQ_WORKIQ_ADMIN_ACCOUNT"],
        os.environ["IQ_WORKIQ_PROVISIONING_CLIENT_ID"], SCOPES, interactive=False,
    )


def _resource(resource_id, token, *, body=None, api=API):
    url = search.ARM + resource_id + "?api-version=" + api
    if body is not None:
        existing = search._optional(url, token)
        if existing is not None:
            if not search._definition_subset(existing, body):
                raise ValueError(f"Existing resource conflicts with the reviewed remote configuration: {resource_id}")
            return existing
        _, status, _ = live_demo._json_request(url, token=token, method="PUT", body=body, no_redirect=True, with_metadata=True)
        if status not in {200, 201, 202}:
            raise ValueError("Azure returned an unexpected creation status; inspect the named resource before retrying.")
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        current = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        state = (current.get("properties") or {}).get("provisioningState", "Succeeded")
        if state == "Succeeded":
            if str(current.get("id", "")).casefold() != resource_id.casefold():
                raise ValueError("Azure returned a different resource ID.")
            return current
        if state not in {"Creating", "Updating", "Accepted", "Running"}:
            raise ValueError(f"Remote resource provisioning ended in {state}; inspect the named resource before retrying.")
        time.sleep(5)
    raise ValueError("Remote provisioning is pending; resume by reading the same named resource, not creating another.")


def _app(graph, name, object_key, id_key, body, original):
    app = entra._app(
        graph, name, os.environ.get(object_key), body,
        on_create=lambda object_id: env_config.save_confirmed_defaults({object_key: object_id}, original),
    )
    if not search._definition_subset(app, body):
        raise ValueError("Existing Track 4 Entra app differs from the reviewed delegated configuration.")
    env_config.save_confirmed_defaults({id_key: app["appId"]}, original)
    return app, entra._service_principal(graph, app["appId"])


def prepare(identity, original):
    target = plan()
    graph = administrator_graph()  # Fail before paid resources if approved auth is unavailable.
    user_id = str(UUID(os.environ["IQ_WORKIQ_USER_OID"]))
    user = graph.request("GET", f"/users/{user_id}?$select=id,userPrincipalName,accountEnabled,userType")
    if user.get("userPrincipalName", "").casefold() != os.environ["IQ_WORKIQ_ACCOUNT"].casefold() or not user.get("accountEnabled"):
        raise ValueError("The approved query user could not be verified.")
    provider = identity.cli("provider", "show", "--namespace", "Microsoft.Web", "--subscription", target["subscription"])
    if provider.get("registrationState") != "Registered":
        identity.cli("provider", "register", "--namespace", "Microsoft.Web",
                     "--subscription", target["subscription"], "--wait")
        provider = identity.cli("provider", "show", "--namespace", "Microsoft.Web", "--subscription", target["subscription"])
        if provider.get("registrationState") != "Registered":
            raise ValueError("Microsoft.Web registration is pending; no paid hosting was created.")
    env_config.save_confirmed_defaults(target["values"], original)
    token = identity.token(scope=search.ARM + "/.default", subscription=target["subscription"])
    tags = {"iq-demo-component": "track4-mcp"}
    _resource(target["groupId"], token, body={"location": target["location"], "tags": tags}, api="2024-03-01")
    managed = _resource(target["managedIdentityId"], token, body={"location": target["location"], "tags": tags}, api="2023-01-31")
    client_id = str(UUID(managed["properties"]["clientId"]))
    principal = str(UUID(managed["properties"]["principalId"]))
    env_config.save_confirmed_defaults({
        "IQ_TRACK4_MANAGED_IDENTITY_CLIENT_ID": client_id,
        "IQ_TRACK4_MANAGED_IDENTITY_RESOURCE_ID": target["managedIdentityId"],
    }, original)
    search_target = search.Target.from_environment()
    scope = f"/subscriptions/{search_target.subscription}/resourceGroups/{search_target.group}/providers/Microsoft.Search/searchServices/{search_target.search}"
    search._ensure_role(search_target, scope, principal, "Search Index Data Reader", "ServicePrincipal", identity)
    project_id = target["values"]["FOUNDRY_PROJECT_RESOURCE_ID"]
    account_id = project_id.rsplit("/projects/", 1)[0]
    account = _resource(account_id, token)
    if not account.get("properties", {}).get("allowProjectManagement") or not account.get("identity"):
        patch = {"properties": {"allowProjectManagement": True}}
        if not account.get("identity"):
            patch["identity"] = {"type": "SystemAssigned"}
        live_demo._json_request(search.ARM + account_id + "?api-version=" + API,
                                token=token, method="PATCH", body=patch, no_redirect=True)
        account = _resource(account_id, token)
        if account.get("properties", {}).get("allowProjectManagement") is not True:
            raise ValueError("The existing answer account did not enable Foundry project management.")
    _resource(project_id, token, body={
        "location": account["location"], "identity": {"type": "SystemAssigned"},
        "properties": {"displayName": "Track 4 server-side KB agent"}, "tags": tags,
    })
    roles = identity.cli("role", "definition", "list", "--name", "Foundry Agent Consumer", "--subscription", target["subscription"])
    if len(roles) != 1:
        raise ValueError("The least-privilege Foundry Agent Consumer role is unavailable; no broader consumer role was granted.")
    scope_target = type("Scope", (), {"subscription": target["subscription"], "model_subscription": target["subscription"], "account_id": ""})()
    search._ensure_role(scope_target, project_id, user_id, "Foundry Agent Consumer", "User", identity)
    provision_track4_agent.verify_project(identity, foundry_agent.AgentTarget.from_environment(require_version=False))
    return {"target": target, "managedPrincipal": principal, "graph": graph, "token": token, "identity": identity}


def configure_delegation(state, original):
    graph, target = state["graph"], state["target"]
    tenant, user = os.environ["IQ_M365_TENANT_ID"], os.environ["IQ_WORKIQ_USER_OID"]
    from urllib.parse import urlencode
    search_sp = entra._one(graph.collection("/servicePrincipals?" + urlencode({
        "$filter": "servicePrincipalNames/any(x:x eq 'https://search.azure.com')",
        "$select": "id,appId,oauth2PermissionScopes",
    })), "Azure Search delegated resource")
    search_scope = entra._one(
        [s for s in search_sp["oauth2PermissionScopes"] if s.get("value") == "user_impersonation" and s.get("isEnabled")],
        "Search user_impersonation",
    )
    work_sp = entra._service_principal(graph, os.environ["IQ_WORKIQ_APP_ID"], create=False, scopes=True)
    if not work_sp:
        raise ValueError("The existing Work IQ delegated app is missing.")
    work_scope = entra._one([s for s in work_sp["oauth2PermissionScopes"] if s.get("value") == "access_as_user" and s.get("isEnabled")], "Work IQ scope")
    scope_id = str(uuid5(NAMESPACE_URL, f"track4-mcp:{tenant}:{target['values']['IQ_TRACK4_MCP_APP_NAME']}"))
    body = {
        "api": {"requestedAccessTokenVersion": 2, "oauth2PermissionScopes": [{
            "id": scope_id, "value": "access_as_user", "type": "Admin", "isEnabled": True,
            "adminConsentDisplayName": "Query the Track 4 five-source KB",
            "adminConsentDescription": "Read the five-source demo KB as the approved query user.",
        }]},
        "requiredResourceAccess": [
            {"resourceAppId": search_sp["appId"], "resourceAccess": [{"id": search_scope["id"], "type": "Scope"}]},
            {"resourceAppId": work_sp["appId"], "resourceAccess": [{"id": work_scope["id"], "type": "Scope"}]},
        ],
    }
    api, api_sp = _app(graph, target["values"]["IQ_TRACK4_MCP_APP_NAME"] + "-api",
                      "IQ_TRACK4_MCP_APP_OBJECT_ID", "IQ_TRACK4_MCP_APP_ID", body, original)
    uri = f"api://{api['appId']}"
    if api.get("identifierUris") != [uri]:
        if api.get("identifierUris"):
            raise ValueError("The adapter app already exposes a different audience; no audience was overwritten.")
        graph.request("PATCH", f"/applications/{api['id']}", {"identifierUris": [uri]}, expected_status=204)
        if graph.request("GET", f"/applications/{api['id']}").get("identifierUris") != [uri]:
            raise ValueError("Graph did not confirm the adapter's own audience.")
    oauth, oauth_sp = _app(
        graph, target["values"]["IQ_TRACK4_MCP_APP_NAME"] + "-oauth",
        "IQ_TRACK4_OAUTH_CLIENT_OBJECT_ID", "IQ_TRACK4_OAUTH_CLIENT_ID",
        {"isFallbackPublicClient": True, "requiredResourceAccess": entra._resource_access(api["appId"], scope_id)}, original,
    )
    federation = {
        "name": "track4-managed-identity", "issuer": f"https://login.microsoftonline.com/{tenant}/v2.0",
        "subject": state["managedPrincipal"], "audiences": ["api://AzureADTokenExchange"],
    }
    path = f"/applications/{api['id']}/federatedIdentityCredentials"
    existing = graph.collection(path)
    if existing:
        if len(existing) != 1 or not search._definition_subset(existing[0], federation):
            raise ValueError("Adapter federation differs from the reviewed managed identity.")
    else:
        graph.request("POST", path, federation, expected_status=201)
        if not any(search._definition_subset(item, federation) for item in graph.collection(path)):
            raise ValueError("Graph did not confirm managed-identity federation.")
    for client, resource, scope in (
        (api_sp["id"], search_sp["id"], "user_impersonation"),
        (api_sp["id"], work_sp["id"], "access_as_user"),
        (oauth_sp["id"], api_sp["id"], "access_as_user"),
    ):
        entra._grant(graph, client, resource, scope, user, True, "Principal")
    endpoint = f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0"
    connection_id = target["values"]["FOUNDRY_PROJECT_RESOURCE_ID"] + "/connections/" + target["values"]["FOUNDRY_MCP_CONNECTION"]
    properties = {
        "authType": "OAuth2", "category": "RemoteTool", "target": target["values"]["FOUNDRY_MCP_ENDPOINT"],
        "authorizationUrl": endpoint + "/authorize", "tokenUrl": endpoint + "/token",
        "refreshUrl": endpoint + "/token", "scopes": [uri + "/access_as_user", "offline_access"],
        "credentials": {"clientId": oauth["appId"]}, "metadata": {"ApiType": "Azure"},
    }
    connection = _resource(connection_id, state["token"], body={"properties": properties}, api="2025-04-01-preview")
    props = connection.get("properties", {})
    redirect = props.get("redirectUrl")
    if not isinstance(redirect, str) or not redirect.startswith("https://") or len(redirect) > 2000:
        raise ValueError("Foundry did not return its OAuth redirect URL; inspect the connection before configuring the callback.")
    if oauth.get("publicClient", {}).get("redirectUris") != [redirect]:
        if oauth.get("publicClient", {}).get("redirectUris"):
            raise ValueError("OAuth client has an unexpected redirect URI; no existing callback was overwritten.")
        graph.request("PATCH", f"/applications/{oauth['id']}", {"publicClient": {"redirectUris": [redirect]}}, expected_status=204)
        if graph.request("GET", f"/applications/{oauth['id']}").get("publicClient", {}).get("redirectUris") != [redirect]:
            raise ValueError("Graph did not confirm the Foundry callback.")
    return connection_id


def ensure_hosting(state):
    target, token = state["target"], state["token"]
    keys = (
        "IQ_M365_TENANT_ID", "IQ_WORKIQ_ACCOUNT", "IQ_WORKIQ_USER_OID", "IQ_WORKIQ_APP_ID",
        "IQ_WORKIQ_CLIENT_ID", "IQ_WORKIQ_PREVIEW_ACK", "IQ_TRACK4_MCP_APP_ID",
        "IQ_TRACK4_OAUTH_CLIENT_ID", "IQ_TRACK4_MANAGED_IDENTITY_CLIENT_ID", "FOUNDRY_MCP_ENDPOINT",
        "FOUNDRY_IQ_SEARCH_ENDPOINT", "FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE", "FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE",
        "FOUNDRY_IQ_ONTOLOGY_SOURCE", "FOUNDRY_IQ_WORKIQ_SOURCE", "FOUNDRY_IQ_WEB_SOURCE",
        "FOUNDRY_IQ_SQL_SOURCE", "FOUNDRY_IQ_GRAPH_SOURCE", "FABRIC_WORKSPACE_ID", "FABRIC_ONTOLOGY_ID",
        "FABRIC_LAKEHOUSE_ID", "FABRIC_GRAPH_MODEL_ID", "FABRIC_SQL_DATA_AGENT_ID", "FABRIC_GRAPH_DATA_AGENT_ID",
    )
    missing = [key for key in keys if not os.environ.get(key)]
    if missing:
        raise ValueError("Missing verified adapter settings: " + ", ".join(missing))
    settings = {key: os.environ[key] for key in keys}
    settings["SCM_DO_BUILD_DURING_DEPLOYMENT"] = "true"
    tags = {"iq-demo-component": "track4-mcp"}
    _resource(target["planId"], token, api="2024-11-01", body={
        "location": target["location"], "kind": "linux", "tags": tags,
        "sku": {"name": "B1", "tier": "Basic"}, "properties": {"reserved": True},
    })
    startup = "python -m uvicorn tools.track4_mcp_server:create_app --factory --host 0.0.0.0 --port 8000 --no-access-log"
    _resource(target["appId"], token, api="2024-11-01", body={
        "location": target["location"], "kind": "app,linux", "tags": tags,
        "identity": {"type": "UserAssigned", "userAssignedIdentities": {target["managedIdentityId"]: {}}},
        "properties": {"serverFarmId": target["planId"], "httpsOnly": True, "siteConfig": {
            "linuxFxVersion": target["hosting"]["runtime"], "alwaysOn": True, "healthCheckPath": "/health",
            "appCommandLine": startup, "minTlsVersion": "1.2", "ftpsState": "Disabled",
        }},
    })
    root = search.ARM + target["appId"] + "/config/appsettings"
    current = live_demo._json_request(root + "/list?api-version=2024-11-01", token=token, method="POST", no_redirect=True)
    saved = current.get("properties")
    if not isinstance(saved, dict) or any(key in saved and saved[key] != value for key, value in settings.items()):
        raise ValueError("Existing adapter settings conflict; no settings or credentials were overwritten.")
    live_demo._json_request(root + "?api-version=2024-11-01", token=token, method="PUT",
                            body={"properties": saved | settings}, no_redirect=True)
    checked = live_demo._json_request(root + "/list?api-version=2024-11-01", token=token, method="POST", no_redirect=True)
    if not search._definition_subset(checked.get("properties"), settings):
        raise ValueError("Azure did not confirm the nonsecret adapter app settings.")


def package(output):
    root = Path(__file__).resolve().parents[1]
    paths = sorted((root / "tools").glob("*.py"))
    paths += sorted((root / "track1").glob("*.py"))
    paths += [root / name for name in (
        "track1/queries.sql", "track4/scenarios.json", "track3/data/queries.json",
    )]
    paths += sorted((root / "track1/data").glob("*.csv"))
    if any(path.is_symlink() or not path.is_file() for path in paths):
        raise ValueError("The adapter package contains a missing or linked source.")
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED) as archive:
        archive.write(root / "track4/mcp/requirements.txt", "requirements.txt")
        for path in paths:
            archive.write(path, path.relative_to(root))
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm-tenant")
    parser.add_argument("--package", help="Create a new explicit source ZIP without authentication or cloud changes.")
    args = parser.parse_args(argv)
    try:
        original = dict(os.environ)
        env_config.load_env()
        if args.package:
            if args.apply:
                raise ValueError("--package and --apply are separate actions.")
            print(package(args.package))
            return 0
        if not args.apply:
            print(json.dumps({"mode": "plan", "cloudChanges": False, **plan()}, indent=2))
            return 0
        identity = auth.require_separate_identity()
        if args.confirm_tenant != identity.tenant or os.environ["IQ_M365_TENANT_ID"] != identity.tenant:
            raise ValueError("Apply requires the exact approved single-tenant --confirm-tenant.")
        import tempfile
        with tempfile.TemporaryDirectory(prefix="track4-mcp-") as directory:
            archive = package(Path(directory) / "adapter.zip")
            state = prepare(identity, original)
            connection = configure_delegation(state, original)
            agent = provision_track4_agent.prepare(identity, original)
            ensure_hosting(state)
            identity.cli("webapp", "deploy", "--subscription", state["target"]["subscription"],
                         "--resource-group", state["target"]["values"]["IQ_TRACK4_MCP_RESOURCE_GROUP"],
                         "--name", state["target"]["values"]["IQ_TRACK4_MCP_APP_NAME"], "--type", "zip",
                         "--src-path", str(archive), "--track-status", "false", "--enriched-errors", "true")
        print(json.dumps({"mode": "applied", "project": state["target"]["values"]["FOUNDRY_PROJECT_RESOURCE_ID"],
                          "connection": connection, "agent": agent, "hostingDeployment": "deployment-accepted",
                          "userOAuthConsent": "not-verified", "liveQ1Q5": "not-run"}, indent=2))
        return 0
    except (ValueError, KeyError, OSError, live_demo.LiveServiceError) as error:
        print(f"Track 4 remote preparation blocked: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
