"""Provision Work IQ authentication in the M365 tenant, without saving tokens.

Microsoft references:
https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq
https://learn.microsoft.com/microsoft-365/copilot/extensibility/work-iq/enable-work-iq
https://learn.microsoft.com/graph/api/oauth2permissiongrant-post

The default CLI is an offline plan. --check-existing reads the M365 tenant
with its existing admin CLI session or WORKIQ_ADMIN_GRAPH_TOKEN. --apply uses
that process-only token or an already approved public provisioning client and
browser session. Tokens are never saved. A missing session can open account/MFA
sign-in after terminal approval, or automatically within the interactive wizard.
Missing-consent errors never trigger a retry.

Settings are loaded from .env; explicit arguments take precedence. Run
``python3 -m tools.provision_workiq_auth`` for an offline plan. After review,
add --apply --confirm-tenant <M365-ID> --ack-preview-and-billing.
IQ_WORKIQ_ADMIN_ACCOUNT and IQ_WORKIQ_AZURE_CONFIG_DIR can override the existing
M365 admin profile. IQ_WORKIQ_PROVISIONING_CLIENT_ID selects the Graph client.
AZURE_CONFIG_DIR continues to identify the separate Azure demo cache.

Apply checks the user's effective Work IQ policy and its Azure billing resource
before enabling the first-party service or configuring the separate demo apps.
Enabling Preview, linking an approved group to an existing policy, and both
consent writes have separate options. No new billing target or policy is created.

Application object IDs are saved immediately after creation and reused on
restart. An ambiguous Graph write must be inspected manually. Never run two
instances concurrently. Only non-secret IDs enter demo configuration. Optional
OS-encrypted MSAL sessions retain refresh tokens separately, never in reports.
Exit 2 reports blocked readiness; app readiness is not a successful demo query.
"""

import argparse
import contextlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

from tools import auth_session, azure_demo_auth as auth, browser_auth, demo_tls, env_config, live_demo, provision_foundry_iq, workiq_billing

GRAPH = "https://graph.microsoft.com/v1.0"
WORKIQ_APP = "fdcc1f02-fc51-4226-8753-f668596af7f7"
WORKIQ_SCOPE = "0b1715fd-f4bf-4c63-b16d-5be31f9847c2"
AUDIENCE = "api://AzureADTokenExchange"
API_NAME = "IQ Workshop Work IQ API"
CLIENT_NAME = "IQ Workshop Work IQ Client"
TRACK2_CONFIG = Path(__file__).resolve().parents[1] / "track2/provision-config.local.json"
ADMIN_TOKEN = "WORKIQ_ADMIN_GRAPH_TOKEN"
WIZARD_ADMIN_SIGNIN = "IQ_WIZARD_AUTO_ADMIN_SIGNIN"
RISK = (
    "Work IQ is Preview: queries can perform actions, incur usage-based charges, "
    "and send data outside the Azure compliance boundary. Review governance and permissions. "
    "Use only an approved billing policy and an isolated demo user."
)
FEDERATION_TENANT_ERROR = (
    "This provisioning flow uses a single-tenant Work IQ app and a system-assigned Search identity. "
    "They must share a tenant; the cross-tenant configuration failed live with AADSTS700236. "
    "Review a same-tenant Work IQ Search target before applying; do not retry consent or change the issuer "
    "to a tenant that does not own the Search identity."
)


class ProvisionError(ValueError):
    """Provisioning stopped; no automatic retry of an ambiguous write."""


class ProvisionConsentRequiredError(ProvisionError, browser_auth.ConsentRequiredError):
    """Provisioning-client consent must be reviewed before authentication."""


def _id(value, name):
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        raise ProvisionError(f"{name} must be a UUID.") from None


def _upn(value, name):
    if not isinstance(value, str) or not re.fullmatch(r"[^@\s]+@[^@\s]+", value):
        raise ProvisionError(f"{name} must be a user principal name.")
    return value.casefold()


def _azure_account(value):
    if "@" in value:
        return _upn(value, "Azure account")
    return _id(value, "Azure account application ID")


@dataclass(frozen=True)
class Config:
    m365_tenant: str
    azure_tenant: str
    admin_upn: str
    workiq_upn: str
    azure_account: str
    issuer: str
    subject: str
    azure_config_dir: str
    azure_demo_config_dir: str
    track2_upn: str
    federated_name: str = "search-identity"

    def validate(self):
        m365 = _id(self.m365_tenant, "M365 tenant")
        azure = _id(self.azure_tenant, "Azure tenant")
        subject = _id(self.subject, "Search managed identity principal ID")
        if self.m365_tenant != m365 or self.azure_tenant != azure:
            raise ProvisionError("Use canonical lowercase tenant UUIDs.")
        if self.issuer != f"https://login.microsoftonline.com/{azure}/v2.0":
            raise ProvisionError("Issuer must exactly match the Azure tenant's v2.0 issuer.")
        admin = _upn(self.admin_upn, "M365 administrator")
        work = _upn(self.workiq_upn, "Work IQ user")
        track2 = _upn(self.track2_upn, "Track 2 account")
        azure_account = _azure_account(self.azure_account)
        if work in {admin, track2, azure_account, os.environ.get("IQ_M365_ADMIN_ACCOUNT", "").strip().casefold(),
                    os.environ.get("IQ_AZURE_ACCOUNT", "").strip().casefold()}:
            raise ProvisionError("Use a separate non-admin demo query user, not an operator or publisher.")
        if m365 != azure and azure_account in {admin, track2}:
            raise ProvisionError("The Azure account must differ from M365 accounts.")
        cache = Path(self.azure_config_dir).expanduser().resolve()
        azure_cache = Path(self.azure_demo_config_dir).expanduser().resolve()
        default = (Path.home() / ".azure").resolve()
        shared = (
            cache == azure_cache and m365 == azure and admin == azure_account
            and auth.same_cache_identity("IQ_WORKIQ_AZURE_CONFIG_DIR", "AZURE_CONFIG_DIR")
        )
        if (not self.azure_config_dir or not self.azure_demo_config_dir or
                cache == default or (cache == azure_cache and not shared) or
                cache in azure_cache.parents or azure_cache in cache.parents):
            raise ProvisionError("Use a separate AZURE_CONFIG_DIR, distinct from Azure demo and default caches.")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{2,119}", self.federated_name):
            raise ProvisionError("Invalid federated credential name.")
        if TRACK2_CONFIG.is_file():
            try:
                data = json.loads(TRACK2_CONFIG.read_text(encoding="utf-8"))
                if (_id(data["tenantId"], "Track 2 tenant") != m365 or
                        _upn(data["publisherUpn"], "Track 2 publisher") != track2):
                    raise ProvisionError("Track 2 tenant or publisher differs from the selected M365 context.")
            except (OSError, KeyError, TypeError, json.JSONDecodeError):
                raise ProvisionError("Cannot verify the local Track 2 configuration.") from None
        if subject != self.subject:
            raise ProvisionError("Use the canonical lowercase managed identity UUID.")


@contextlib.contextmanager
def _azure_config(path):
    previous = os.environ.get("AZURE_CONFIG_DIR")
    os.environ["AZURE_CONFIG_DIR"] = str(Path(path).expanduser().resolve())
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("AZURE_CONFIG_DIR", None)
        else:
            os.environ["AZURE_CONFIG_DIR"] = previous


def verify_search_identity(config):
    """Verify the selected Search system identity with an Azure ARM read."""
    target = provision_foundry_iq.Target.from_environment()
    endpoint = os.environ.get("FOUNDRY_IQ_SEARCH_ENDPOINT", "").strip()
    if endpoint and endpoint.rstrip("/").casefold() != target.endpoint.casefold():
        raise ProvisionError("Configured Search endpoint conflicts with the selected Search service.")
    configured_principal = os.environ.get("IQ_SEARCH_PRINCIPAL_ID", "").strip()
    if configured_principal and _id(configured_principal, "IQ_SEARCH_PRINCIPAL_ID") != config.subject:
        raise ProvisionError("IQ_SEARCH_PRINCIPAL_ID conflicts with the selected Search principal.")
    identity = auth.AzureDemoIdentity(config.azure_tenant, _azure_account(config.azure_account))
    with _azure_config(config.azure_demo_config_dir):
        token = identity.token(scope=f"{provision_foundry_iq.ARM}/.default", subscription=target.subscription)
        service = live_demo._json_request(
            provision_foundry_iq._arm_url(target.search_id), token=token, no_redirect=True,
        )
    principal = provision_foundry_iq._verify_service(target, service)
    tenant = _id((service.get("identity") or {}).get("tenantId"), "Search managed identity tenant")
    if principal != config.subject or tenant != config.azure_tenant:
        raise ProvisionError("Search ARM identity principal or tenant differs from the selected issuer and subject.")
    if tenant != config.m365_tenant:
        raise ProvisionError(FEDERATION_TENANT_ERROR)


STATE_KEYS = frozenset({
    "IQ_WORKIQ_API_OBJECT_ID", "IQ_WORKIQ_CLIENT_OBJECT_ID", "IQ_WORKIQ_APP_ID",
    "IQ_WORKIQ_CLIENT_ID", "IQ_WORKIQ_USER_OID", "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID",
    "IQ_M365_TENANT_ID", "IQ_WORKIQ_ACCOUNT",
})


class LocalState:
    """Persist only non-secret IDs and reject differences instead of overwriting."""

    def __init__(self, path, original_env, *, keys=STATE_KEYS):
        self.path = path
        self.original_env = original_env
        self.keys = keys
        missing = keys - env_config.CONFIG_KEYS
        if missing:
            raise ProvisionError("Add these non-secret keys to env_config.CONFIG_KEYS first: " + ", ".join(sorted(missing)))
        self.read()
        for key in keys:
            if key in original_env and (
                not original_env[key] or (
                    self.values.get(key) and self.values[key].casefold() != original_env[key].casefold()
                )
            ):
                raise ProvisionError(f"{key} in the original environment differs from .env or cannot be persisted.")

    def read(self):
        values = {}
        env_config.load_env(self.path, environ=values)
        self.values = values
        return values

    def check(self, values):
        current = self.read()
        for key, value in values.items():
            if key not in self.keys:
                raise ProvisionError(f"Unexpected state key: {key}")
            if key == "IQ_WORKIQ_ACCOUNT":
                _upn(value, key)
            else:
                _id(value, key)
            for existing in (current.get(key), self.original_env.get(key)):
                if existing and existing.casefold() != value.casefold():
                    raise ProvisionError(f"{key} conflicts with the selected or existing resource.")

    def save(self, values, *, context=None):
        expected = (context or {}) | values
        self.check(expected)
        remaining_env = {key: value for key, value in self.original_env.items() if key not in values}
        env_config.write_env_defaults(values, self.path, environ=remaining_env, fill_empty=True, match_existing=expected)
        actual = self.read()
        for key, value in values.items():
            if actual.get(key, "").casefold() != value.casefold():
                raise ProvisionError(f"{key} could not be persisted in .env; inspect before retrying.")
        for key, value in values.items():
            if key not in self.original_env:
                os.environ[key] = value

    def object_id(self, key, explicit):
        current = self.read().get(key, "")
        if explicit and current and _id(explicit, key) != _id(current, key):
            raise ProvisionError(f"{key} conflicts with the explicitly selected object ID.")
        return _id(explicit or current, key) if explicit or current else None


def verify_azure_profile(config):
    """Read the existing Azure CLI profile; never log in or obtain a token."""
    path = Path(config.azure_demo_config_dir).expanduser() / "azureProfile.json"
    try:
        profile = json.loads(path.read_text(encoding="utf-8-sig"))
        defaults = [s for s in profile["subscriptions"] if s.get("isDefault") is True]
        selected = _one(defaults, "default Azure CLI subscription")
        user = selected.get("user") or {}
        expected_type = "user" if "@" in config.azure_account else "servicePrincipal"
        if (_id(selected.get("tenantId"), "Azure profile tenant") != config.azure_tenant or
                str(user.get("name", "")).casefold() != config.azure_account.casefold() or
                user.get("type") != expected_type or selected.get("state") != "Enabled"):
            raise ProvisionError("Azure CLI profile tenant, user, or subscription differs from the approved Azure context.")
    except (OSError, KeyError, TypeError, json.JSONDecodeError):
        raise ProvisionError("Cannot verify the existing Azure CLI profile; sign in separately before running.") from None


@dataclass(frozen=True)
class Approval:
    apply: bool = False
    confirm_tenant: str = ""
    preview_and_billing_ack: bool = False
    grant_user: bool = False
    confirm_user: str = ""
    grant_admin: bool = False
    confirm_admin_tenant: str = ""
    enable_workiq: bool = False
    billing_policy: str | None = None
    billing_group: str | None = None

    def validate(self, config):
        if not self.apply or self.confirm_tenant != config.m365_tenant or not self.preview_and_billing_ack:
            raise ProvisionError("Writes require --apply, exact --confirm-tenant, and --ack-preview-and-billing.")
        if self.grant_user and self.confirm_user.casefold() != config.workiq_upn.casefold():
            raise ProvisionError("User consent requires the exact --confirm-user.")
        if self.grant_admin and self.confirm_admin_tenant != config.m365_tenant:
            raise ProvisionError("Tenant-wide consent requires --grant-admin-consent and exact --confirm-admin-consent-tenant.")
        if (self.billing_policy is None) != (self.billing_group is None):
            raise ProvisionError("Supply both --assign-billing-policy and --billing-group.")
        if self.billing_policy is not None:
            _id(self.billing_policy, "Approved spending policy ID")
            _id(self.billing_group, "Approved billing group ID")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Graph:
    """Graph client using a bearer token held only in memory."""

    def __init__(self, token, *, read_only=False, scopes=()):
        self._token = token
        self._read_only = read_only
        self.scopes = frozenset(scopes)
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=demo_tls.create_https_context()), _NoRedirect(),
        )

    def request(self, method, path, body=None, *, headers=None, expected_status=None, with_headers=False):
        if self._read_only and method != "GET":
            raise ProvisionError("A Work IQ audit cannot write to Graph.")
        url = path if path.startswith("https://") else GRAPH + path
        parsed = urllib.parse.urlsplit(url)
        allowed = (parsed.path.startswith(("/v1.0/", "/beta/copilot/costManagement/"))
                   or (method == "GET" and parsed.path.startswith("/beta/groups/")))
        if parsed.scheme != "https" or parsed.netloc != "graph.microsoft.com" or parsed.fragment or not allowed:
            raise ProvisionError("Refusing an unexpected Graph URL.")
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            url, method=method, data=data,
            headers={**(headers or {}), "Authorization": "Bearer " + self._token,
                     "Accept": "application/json", "Content-Type": "application/json"},
        )
        try:
            with self._opener.open(request, timeout=60) as response:
                status = expected_status or (200 if method == "GET" else None)
                if status is not None and response.status != status:
                    raise ProvisionError(f"Graph {method} returned unexpected HTTP {response.status}; inspect before retrying.")
                payload = response.read()
                response_headers = response.headers
        except urllib.error.HTTPError as error:
            raise ProvisionError(
                f"Graph {method} returned HTTP {error.code}; check permissions/roles. "
                + ("Inspect the tenant before retrying the write." if method != "GET"
                   else "The current state was not verified.")
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ProvisionError("Graph request failed; inspect the tenant before retrying a write.") from None
        try:
            result = json.loads(payload) if payload else {}
        except (ValueError, UnicodeDecodeError):
            raise ProvisionError("Graph returned invalid JSON; inspect the tenant before retrying a write.") from None
        if not isinstance(result, dict):
            raise ProvisionError("Graph returned an unexpected response object.")
        return (result, response_headers) if with_headers else result

    def collection(self, path):
        initial = urllib.parse.urlsplit(path if path.startswith("https://") else GRAPH + path)
        items = []
        seen = set()
        while path:
            if path in seen:
                raise ProvisionError("Graph pagination loop detected.")
            seen.add(path)
            page = self.request("GET", path)
            if not isinstance(page.get("value"), list) or not all(isinstance(item, dict) for item in page["value"]):
                raise ProvisionError("Graph returned an invalid collection.")
            items.extend(page["value"])
            path = page.get("@odata.nextLink")
            if path is not None:
                if not isinstance(path, str):
                    raise ProvisionError("Graph returned an invalid continuation link.")
                next_page = urllib.parse.urlsplit(path)
                if (next_page.scheme, next_page.netloc, next_page.path) != (initial.scheme, initial.netloc, initial.path):
                    raise ProvisionError("Graph continuation left the selected collection.")
        return items


def _query(collection, field, value):
    escaped = value.replace("'", "''")
    return "/" + collection + "?" + urllib.parse.urlencode({"$filter": f"{field} eq '{escaped}'"})


def _one(items, label):
    if len(items) != 1:
        raise ProvisionError(f"{label} must resolve uniquely; found {len(items)}.")
    return items[0]


def _resource_access(app_id, scope_id):
    return [{"resourceAppId": app_id, "resourceAccess": [{"id": scope_id, "type": "Scope"}]}]


def _validate_permissions(app, resource_app, scope_id):
    actual = app.get("requiredResourceAccess") or []
    if len(actual) != 1 or actual[0].get("resourceAppId") != resource_app or actual[0].get("resourceAccess") != [
        {"id": scope_id, "type": "Scope"}
    ]:
        raise ProvisionError("App permissions differ from the requested least-privilege delegated scope.")


def _app(graph, name, existing_id, body, on_create=None):
    fields = ("?$select=id,appId,displayName,signInAudience,api,identifierUris,"
              "requiredResourceAccess,isFallbackPublicClient,publicClient,passwordCredentials,keyCredentials")
    if existing_id:
        expected = _id(existing_id, "application object ID")
        app = graph.request("GET", "/applications/" + expected + fields)
        if _id(app.get("id"), "Application object ID") != expected or app.get("displayName") != name:
            raise ProvisionError("Existing application ID or name differs from the approved app.")
    else:
        matches = graph.collection(_query("applications", "displayName", name))
        if matches:
            ids = ", ".join(str(item.get("id")) for item in matches)
            raise ProvisionError(f"Existing app {name!r}: inspect and explicitly pass its object ID ({ids}).")
        app = graph.request("POST", "/applications", {"displayName": name, "signInAudience": "AzureADMyOrg", **body})
        object_id = _id(app.get("id"), "application object ID")
        print(f"Created {name}; object ID: {object_id}", file=sys.stderr)
        if on_create:
            on_create(object_id)
        app = graph.request("GET", "/applications/" + app["id"] + fields)
    if app.get("signInAudience") != "AzureADMyOrg":
        raise ProvisionError("App must be single-tenant.")
    if app.get("passwordCredentials") or app.get("keyCredentials"):
        raise ProvisionError("Existing app has secrets or certificates; inspect it rather than reusing it.")
    _id(app.get("id"), "application object ID")
    _id(app.get("appId"), "application client ID")
    return app


def _service_principal(graph, app_id, *, create=True, scopes=False):
    path = _query("servicePrincipals", "appId", app_id)
    if scopes:
        path += "&$select=id,appId,accountEnabled,oauth2PermissionScopes"
    matches = graph.collection(path)
    if len(matches) > 1:
        raise ProvisionError("Multiple service principals matched.")
    if not matches and not create:
        return None
    sp = matches[0] if matches else graph.request(
        "POST", "/servicePrincipals", {"appId": app_id}, expected_status=201,
    )
    if sp.get("appId") != app_id:
        raise ProvisionError("Service principal app ID mismatch.")
    _id(sp.get("id"), "service principal object ID")
    return sp


def _workiq_service(graph, *, enable=False):
    sp = _service_principal(graph, WORKIQ_APP, create=False, scopes=True)
    if sp is None and enable:
        _service_principal(graph, WORKIQ_APP)
        sp = _service_principal(graph, WORKIQ_APP, create=False, scopes=True)
        if sp is None:
            raise ProvisionError("Work IQ activation is not visible yet. Inspect the tenant before retrying.")
    if sp is not None:
        if sp.get("accountEnabled") is not True:
            raise ProvisionError("The existing Work IQ service principal is disabled or unverifiable; inspect it manually.")
        scope = _one([item for item in sp.get("oauth2PermissionScopes", [])
                      if item.get("value") == "WorkIQAgent.Ask" and item.get("isEnabled") is True],
                     "enabled WorkIQAgent.Ask scope")
        if _id(scope.get("id"), "Work IQ scope ID") != WORKIQ_SCOPE:
            raise ProvisionError("Work IQ scope ID differs from Microsoft documentation.")
    return sp


def _verify_admin(graph, tenant, admin_upn):
    org = _one(graph.collection("/organization?$select=id"), "Graph organization")
    me = graph.request("GET", "/me?$select=id,userPrincipalName")
    if _id(org.get("id"), "Graph tenant") != tenant or (
        str(me.get("userPrincipalName", "")).casefold() != admin_upn.casefold()
    ):
        raise ProvisionError("Authenticated Graph tenant or administrator does not match; no writes performed.")
    return _id(me.get("id"), "Administrator ID")


def _query_user(graph, account, admin_id, saved_id=None):
    account = _upn(account, "Work IQ query user")
    path = "/users/" + urllib.parse.quote(account, safe="")
    user = graph.request("GET", path + "?$select=id,userPrincipalName,accountEnabled,userType")
    user_id = _id(user.get("id"), "Work IQ user object ID")
    if (str(user.get("userPrincipalName", "")).casefold() != account or user_id == admin_id
            or account == os.environ.get("IQ_M365_ADMIN_ACCOUNT", "").strip().casefold()
            or user.get("accountEnabled") is not True or user.get("userType") != "Member"):
        raise ProvisionError("Use an enabled, non-admin member of the isolated M365 tenant as the query user.")
    if saved_id and _id(saved_id, "Saved query user ID") != user_id:
        raise ProvisionError("The selected query user differs from IQ_WORKIQ_USER_OID.")
    memberships = graph.collection(f"/users/{user_id}/transitiveMemberOf")
    if any(item.get("@odata.type") not in {"#microsoft.graph.group", "#microsoft.graph.administrativeUnit"}
           for item in memberships):
        raise ProvisionError("The query user has a directory role or unverifiable memberships; use a non-admin demo user.")
    return user_id


def _grant(graph, client, resource, scope, user, allowed, consent_type):
    grants = graph.collection(_query("oauth2PermissionGrants", "clientId", client))
    matching = [g for g in grants if g.get("resourceId") == resource and (
        g.get("consentType") == "AllPrincipals" or
        (consent_type == "Principal" and g.get("consentType") == "Principal" and g.get("principalId") == user)
    )]
    if matching:
        if any(set((g.get("scope") or "").split()) != {scope} for g in matching):
            raise ProvisionError("Existing consent has different scopes; review it manually, no grant was modified.")
        return "verified"
    if not allowed:
        return "missing"
    body = {"clientId": client, "resourceId": resource, "scope": scope, "consentType": consent_type}
    if consent_type == "Principal":
        body["principalId"] = user
    grant = graph.request("POST", "/oauth2PermissionGrants", body, expected_status=201)
    if not grant.get("id") or any(grant.get(key) != value for key, value in body.items()):
        raise ProvisionError("Graph did not confirm the requested consent; inspect it before retrying.")
    if _grant(graph, client, resource, scope, user, False, consent_type) != "verified":
        raise ProvisionError("The new consent could not be read back; inspect it before retrying.")
    return "created"


def _verify_saved_federation(graph, app, credential_id, issuer, subject, name):
    credentials = graph.collection(f"/applications/{app['id']}/federatedIdentityCredentials")
    matched = [item for item in credentials if item.get("id") == credential_id]
    credential = _one(matched, "saved federated credential")
    wanted = {"name": name, "issuer": issuer, "subject": subject, "audiences": [AUDIENCE]}
    if any(credential.get(key) != value for key, value in wanted.items()):
        raise ProvisionError("Saved federated credential differs from the verified Search identity.")


def _preflight_saved(graph, config, state, api_object_id, client_object_id):
    """Check all saved object/client/federation identities before any cloud write."""
    saved = state.read()
    if saved.get("IQ_WORKIQ_FEDERATED_CREDENTIAL_ID") and not api_object_id:
        raise ProvisionError("A saved federated credential requires the API application object ID.")
    if api_object_id:
        api = _app(graph, API_NAME, api_object_id, {})
        state.check({"IQ_WORKIQ_API_OBJECT_ID": api["id"], "IQ_WORKIQ_APP_ID": api["appId"]})
        if saved.get("IQ_WORKIQ_FEDERATED_CREDENTIAL_ID"):
            _verify_saved_federation(graph, api, saved["IQ_WORKIQ_FEDERATED_CREDENTIAL_ID"],
                                     config.issuer, config.subject, config.federated_name)
    if client_object_id:
        client = _app(graph, CLIENT_NAME, client_object_id, {})
        state.check({"IQ_WORKIQ_CLIENT_OBJECT_ID": client["id"], "IQ_WORKIQ_CLIENT_ID": client["appId"]})


def provision(config, graph, approval, *, api_object_id=None, client_object_id=None, state=None):
    """Return non-secret IDs and consent blockers; graph implements request/collection.

    Caller must authenticate graph in memory as config.admin_upn in config.m365_tenant.
    Pass LocalState to persist IDs safely, including immediately after each creation.
    """
    config.validate()
    approval.validate(config)
    reuse_billing = workiq_billing.reuses_effective_policy(os.environ)
    if reuse_billing and (approval.billing_policy is not None or approval.billing_group is not None):
        raise workiq_billing.BillingError("Existing-effective mode cannot assign or change a billing policy/group.")
    verify_azure_profile(config)
    verify_search_identity(config)
    if state:
        api_object_id = state.object_id("IQ_WORKIQ_API_OBJECT_ID", api_object_id)
        client_object_id = state.object_id("IQ_WORKIQ_CLIENT_OBJECT_ID", client_object_id)
        current = state.read()
        if (current.get("IQ_WORKIQ_APP_ID") and not api_object_id or
                current.get("IQ_WORKIQ_CLIENT_ID") and not client_object_id):
            raise ProvisionError("Stored client IDs require their matching application object IDs before resuming.")
    admin_id = _verify_admin(graph, config.m365_tenant, config.admin_upn)
    user_id = _query_user(graph, config.workiq_upn, admin_id, os.environ.get("IQ_WORKIQ_USER_OID"))
    work_sp = _workiq_service(graph)
    if work_sp is None and not approval.enable_workiq:
        raise ProvisionError("No Work IQ service principal; enable Work IQ first or explicitly use --enable-workiq.")
    if state:
        state.check({"IQ_WORKIQ_USER_OID": user_id, "IQ_M365_TENANT_ID": config.m365_tenant,
                     "IQ_WORKIQ_ACCOUNT": config.workiq_upn})
        _preflight_saved(graph, config, state, api_object_id, client_object_id)
    if reuse_billing:
        workiq_billing.verify_review(
            workiq_billing.effective_policy_review(graph, config.m365_tenant, user_id), os.environ,
        )
    else:
        workiq_billing.verify_user(graph, user_id, approved_policy=approval.billing_policy,
                                 approved_group=approval.billing_group)
    if work_sp is None:
        work_sp = _workiq_service(graph, enable=True)
    if state:
        state.save({"IQ_WORKIQ_USER_OID": user_id, "IQ_M365_TENANT_ID": config.m365_tenant,
                    "IQ_WORKIQ_ACCOUNT": config.workiq_upn})

    access = _resource_access(WORKIQ_APP, WORKIQ_SCOPE)
    new_scope_id = str(uuid4())
    scope_body = {"id": new_scope_id, "value": "access_as_user", "type": "User", "isEnabled": True,
                  "adminConsentDisplayName": "Access Work IQ via this API",
                  "adminConsentDescription": "Allow access to this API on behalf of the signed-in user.",
                  "userConsentDisplayName": "Access Work IQ via this API",
                  "userConsentDescription": "Allow access to this API on your behalf."}
    api = _app(graph, API_NAME, api_object_id, {"requiredResourceAccess": access, "api": {"oauth2PermissionScopes": [scope_body]}},
               on_create=lambda value: state.save({"IQ_WORKIQ_API_OBJECT_ID": value}) if state else None)
    _validate_permissions(api, WORKIQ_APP, WORKIQ_SCOPE)
    if (api.get("api") or {}).get("preAuthorizedApplications") or (api.get("api") or {}).get("knownClientApplications"):
        raise ProvisionError("API app has preauthorized or bundled clients; inspect it before reuse.")
    scopes = (api.get("api") or {}).get("oauth2PermissionScopes") or []
    if (len(scopes) != 1 or scopes[0].get("value") != "access_as_user" or
            scopes[0].get("type") != "User" or not scopes[0].get("isEnabled")):
        raise ProvisionError("API app must expose only an enabled access_as_user scope.")
    api_scope = _id(scopes[0].get("id"), "API scope ID")
    if state:
        state.save({"IQ_WORKIQ_API_OBJECT_ID": api["id"], "IQ_WORKIQ_APP_ID": api["appId"]})
    uri = "api://" + api["appId"]
    uris = api.get("identifierUris") or []
    if not uris:
        graph.request("PATCH", "/applications/" + api["id"], {"identifierUris": [uri]})
        api = graph.request("GET", "/applications/" + api["id"] + "?$select=id,appId,identifierUris")
        uris = api.get("identifierUris") or []
    if uris != [uri]:
        raise ProvisionError("API app identifier URI differs from api://<client-id>.")
    api_sp = _service_principal(graph, api["appId"])

    client_access = _resource_access(api["appId"], api_scope)
    client = _app(graph, CLIENT_NAME, client_object_id, {
        "isFallbackPublicClient": True, "publicClient": {"redirectUris": ["http://localhost"]},
        "requiredResourceAccess": client_access,
    }, on_create=lambda value: state.save({"IQ_WORKIQ_CLIENT_OBJECT_ID": value}) if state else None)
    _validate_permissions(client, api["appId"], api_scope)
    if client.get("isFallbackPublicClient") is not True or (client.get("publicClient") or {}).get("redirectUris") != ["http://localhost"]:
        raise ProvisionError("Client must be a localhost-only public client.")
    if state:
        state.save({"IQ_WORKIQ_CLIENT_OBJECT_ID": client["id"], "IQ_WORKIQ_CLIENT_ID": client["appId"]})
    client_sp = _service_principal(graph, client["appId"])

    path = "/applications/" + api["id"] + "/federatedIdentityCredentials"
    wanted = {"name": config.federated_name, "issuer": config.issuer, "subject": config.subject, "audiences": [AUDIENCE]}
    credentials = graph.collection(path)
    candidates = [c for c in credentials if c.get("name") == config.federated_name or (
        c.get("issuer") == config.issuer and c.get("subject") == config.subject)]
    if len(candidates) > 1:
        raise ProvisionError("Conflicting federated credentials found.")
    if state:
        saved_federation = state.read().get("IQ_WORKIQ_FEDERATED_CREDENTIAL_ID")
        if saved_federation and (
            not candidates or _id(candidates[0].get("id"), "federated credential ID") != _id(saved_federation, "saved federated credential ID")
        ):
            raise ProvisionError("Saved federated credential does not match the Search identity; refusing to create another.")
    credential = candidates[0] if candidates else graph.request("POST", path, wanted)
    if any(credential.get(key) != value for key, value in wanted.items()):
        raise ProvisionError("Federated credential differs; refusing to alter trust.")
    credential_id = _id(credential.get("id"), "federated credential object ID")
    if state:
        state.save({"IQ_WORKIQ_FEDERATED_CREDENTIAL_ID": credential_id})

    api_consent = _grant(graph, api_sp["id"], work_sp["id"], "WorkIQAgent.Ask", user_id, approval.grant_admin, "AllPrincipals")
    client_consent = _grant(graph, client_sp["id"], api_sp["id"], "access_as_user", user_id, approval.grant_user, "Principal")
    blockers = []
    if api_consent == "missing":
        blockers.append("WorkIQAgent.Ask tenant-wide admin consent is missing.")
    if client_consent == "missing":
        blockers.append("Client access_as_user consent for this user is missing.")
    return {
        "m365TenantId": config.m365_tenant, "apiObjectId": api["id"], "clientObjectId": client["id"],
        "applicationId": api["appId"], "clientId": client["appId"], "userObjectId": user_id,
        "federatedCredentialId": credential_id, "apiConsent": api_consent,
        "clientConsent": client_consent, "billingAndAssignment": "verified",
        "workIQActivation": "verified", "ready": not blockers, "blockers": blockers,
        "env": {"IQ_M365_TENANT_ID": config.m365_tenant, "IQ_WORKIQ_ACCOUNT": config.workiq_upn,
                "IQ_WORKIQ_APP_ID": api["appId"], "IQ_WORKIQ_CLIENT_ID": client["appId"],
                "IQ_WORKIQ_USER_OID": user_id, "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID": credential_id,
                "IQ_WORKIQ_API_OBJECT_ID": api["id"], "IQ_WORKIQ_CLIENT_OBJECT_ID": client["id"]},
    }


def _audit_apps(graph, work_sp, user_id, azure_tenant, api_object_id, client_object_id, federated_name):
    if not api_object_id or not client_object_id:
        counts = {
            key: len(graph.collection(_query("applications", "displayName", name)))
            for key, name in (("namedApiApps", API_NAME), ("namedPublicClients", CLIENT_NAME))
        }
        return {"status": "unconfigured" if any(counts.values()) else "missing", **counts}
    if work_sp is None or user_id is None:
        return {"status": "blocked", "error": "Verify Work IQ activation and the query user before checking consent."}
    api = _app(graph, API_NAME, api_object_id, {})
    client = _app(graph, CLIENT_NAME, client_object_id, {})
    for key, app in (("IQ_WORKIQ_APP_ID", api), ("IQ_WORKIQ_CLIENT_ID", client)):
        if _id(os.environ.get(key), key) != app["appId"]:
            raise ProvisionError(f"{key} differs from the selected application.")
    api_scope = _one((api.get("api") or {}).get("oauth2PermissionScopes") or [], "API scope")
    if api_scope.get("value") != "access_as_user" or api_scope.get("isEnabled") is not True:
        raise ProvisionError("The selected API application does not expose access_as_user.")
    _validate_permissions(api, WORKIQ_APP, WORKIQ_SCOPE)
    _validate_permissions(client, api["appId"], _id(api_scope.get("id"), "API scope ID"))
    api_sp = _service_principal(graph, api["appId"], create=False)
    client_sp = _service_principal(graph, client["appId"], create=False)
    if api_sp is None or client_sp is None:
        return {"status": "missing", "error": "One or both demo app service principals are missing."}
    _verify_saved_federation(
        graph, api, _id(os.environ.get("IQ_WORKIQ_FEDERATED_CREDENTIAL_ID"), "Saved federation ID"),
        f"https://login.microsoftonline.com/{azure_tenant}/v2.0",
        _id(os.environ.get("IQ_SEARCH_PRINCIPAL_ID"), "Search principal ID"), federated_name,
    )
    api_consent = _grant(graph, api_sp["id"], work_sp["id"], "WorkIQAgent.Ask", user_id, False, "AllPrincipals")
    client_consent = _grant(graph, client_sp["id"], api_sp["id"], "access_as_user", user_id, False, "Principal")
    return {"status": "ready" if api_consent == client_consent == "verified" else "missing",
            "apiConsent": api_consent, "clientConsent": client_consent}


def audit(graph, *, tenant, azure_tenant, admin_upn, query_upn=None,
          api_object_id=None, client_object_id=None, federated_name="search-identity"):
    """Report readiness independently of Search RBAC and without modifying Graph or .env."""
    admin_id = _verify_admin(graph, tenant, admin_upn)
    checks = {"federationTopology": (
        {"status": "ready"} if tenant == azure_tenant
        else {"status": "blocked", "error": FEDERATION_TENANT_ERROR}
    )}

    def read(name, call):
        try:
            return call()
        except (ProvisionError, workiq_billing.BillingError) as error:
            checks[name] = {"status": "blocked", "error": str(error)}
            return None

    policies = read("billingPolicies", lambda: workiq_billing.inventory(graph))
    if policies is not None:
        checks["billingPolicies"] = {"status": "read", **policies}
    work_sp = read("workIQActivation", lambda: _workiq_service(graph))
    checks.setdefault("workIQActivation", {"status": "ready" if work_sp else "missing"})
    user_id = None
    if query_upn:
        user_id = read("queryUser", lambda: _query_user(graph, query_upn, admin_id, os.environ.get("IQ_WORKIQ_USER_OID")))
        if user_id:
            checks["queryUser"] = {"status": "ready"}
            read("userBilling", lambda: workiq_billing.verify_user(graph, user_id))
            checks.setdefault("userBilling", {"status": "ready"})
    else:
        checks["queryUser"] = {"status": "unconfigured", "error": "Set IQ_WORKIQ_ACCOUNT to the approved non-admin query user."}
    checks.setdefault("userBilling", {"status": "not-run"})
    apps = read("appsAndConsent", lambda: _audit_apps(
        graph, work_sp, user_id, azure_tenant, api_object_id, client_object_id, federated_name,
    ))
    if apps is not None:
        checks["appsAndConsent"] = apps
    ready = all(checks[key]["status"] == "ready" for key in (
        "federationTopology", "workIQActivation", "queryUser", "userBilling", "appsAndConsent",
    ))
    return {"mode": "read-only", "status": "ready" if ready else "blocked", "checks": checks}


def _graph_from_token(token, tenant, *, read_only=False, expected_client_id=None):
    claims = auth.token_claims(token)
    audience = claims.get("aud")
    scopes, expiry = claims.get("scp"), claims.get("exp")
    if (str(claims.get("tid", "")).casefold() != tenant
            or audience not in ("00000003-0000-0000-c000-000000000000", "https://graph.microsoft.com", "https://graph.microsoft.com/")
            or not isinstance(scopes, str) or not scopes.strip()
            or type(expiry) not in (int, float) or not expiry > time.time()):
        raise ProvisionError("Use an existing, unexpired delegated Microsoft Graph token for the selected M365 tenant.")
    if expected_client_id is not None and (claims.get("azp") or claims.get("appid")) != expected_client_id:
        raise ProvisionError("The administrator Graph token was not issued to the pinned provisioning client.")
    return Graph(token, read_only=read_only, scopes=scopes.split())


def _admin_cli_env(cache, values=None):
    values = os.environ if values is None else values
    root = Path(cache).expanduser()
    resolved = root.resolve()
    blocked = [Path.home() / ".azure", auth.ROOT]
    for key in ("AZURE_CONFIG_DIR", "IQ_FABRIC_AZURE_CONFIG_DIR", "IQ_M365_AZURE_CONFIG_DIR",
                "IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR"):
        if values.get(key):
            other = Path(values[key]).expanduser()
            if (resolved == other.resolve()
                    and auth.same_cache_identity("IQ_WORKIQ_AZURE_CONFIG_DIR", key, values)):
                continue
            blocked.append(other)
    if not values.get("IQ_M365_AZURE_CONFIG_DIR"):
        blocked.append(Path.home() / ".azure-iq-m365-publisher")
    if not root.is_absolute() or any(
        resolved.is_relative_to(path.resolve()) or path.resolve().is_relative_to(resolved) for path in blocked
    ):
        raise ProvisionError("Use the existing dedicated M365 administrator CLI cache, not the Azure or publisher cache.")
    return dict(values, AZURE_CONFIG_DIR=str(resolved))


def _cached_admin_graph(tenant, admin_upn, cache, *, read_only=True):
    env = _admin_cli_env(cache)
    try:
        profile = auth.cli_json("account", "show", env=env)
    except auth.AzureContextError:
        raise ProvisionError("No existing isolated M365 admin CLI session was available; audit did not sign in.") from None
    auth.AzureDemoIdentity(tenant, admin_upn.casefold()).verify_profile(profile)
    try:
        token = auth.cli_json("account", "get-access-token", "--tenant", tenant,
                              "--resource", "https://graph.microsoft.com/", "--query", "accessToken", env=env)
    except auth.AzureContextError:
        raise ProvisionError("The existing admin CLI session could not provide a Graph token without signing in.") from None
    return _graph_from_token(token, tenant, read_only=read_only)


def _approved_admin_graph(tenant, admin_upn, provisioning_client_id, scopes, *, read_only=False, interactive=True):
    """Reuse the pinned client's encrypted session or authenticate with existing consent."""
    client_id = _id(provisioning_client_id, "provisioning client ID")
    try:
        import msal
        from msal.exceptions import MsalError
        from msal.oauth2cli.oauth2 import BrowserInteractionTimeoutError
        from requests.exceptions import RequestException
    except ImportError:
        raise ProvisionError("Install MSAL with `python3 -m pip install -r requirements.txt`.") from None
    try:
        app = auth_session.public_client(msal.PublicClientApplication, client_id, tenant=tenant, account=admin_upn)
        requested = [f"https://graph.microsoft.com/{scope}" for scope in sorted(scopes)]
        result = auth_session.acquire(app, requested, account=admin_upn, allow_browser=interactive)
    except auth.AzureContextError as error:
        raise ProvisionError(str(error)) from error
    except (MsalError, BrowserInteractionTimeoutError, RequestException, OSError, ValueError):
        raise ProvisionError("Existing administrator SSO was unavailable; no interactive consent was requested.") from None
    if not isinstance(result, dict):
        raise ProvisionError("Administrator authentication returned an invalid response.")
    if not result.get("access_token"):
        codes = result.get("error_codes")
        codes = [code for code in codes if type(code) is int] if isinstance(codes, list) else []
        detail = ", ".join(f"AADSTS{code}" for code in codes) or "no access token"
        consent_required = (
            result.get("error") == "consent_required" or result.get("suberror") == "consent_required"
            or 65001 in codes
        )
        needs_signin = (
            result.get("error") in {"login_required", "interaction_required"}
            and all(code in {50058, 50076, 50079} for code in codes)
        )
        if consent_required:
            raise ProvisionConsentRequiredError(
                f"Administrator consent is missing ({detail}). Review the provisioning app's delegated permissions "
                "in Entra and grant approved consent separately; no sign-in/consent retry was started."
            )
        if not needs_signin:
            raise ProvisionError(
                f"Administrator authentication failed ({detail}); check the pinned app/tenant and its approved scopes. "
                "No sign-in/consent retry was started."
            )
        if not interactive:
            raise ProvisionError(
                f"The cached administrator app session needs initial sign-in or policy-required interaction ({detail}). "
                "Run `python3 -m tools.run_demo login apps` in an interactive terminal; no browser was opened."
            )
        if not sys.stdin.isatty():
            raise ProvisionError(
                f"Administrator browser sign-in requires interaction ({detail}). Run the wizard in an interactive "
                "terminal to complete account selection/MFA; CLI login alone does not establish this app's browser SSO."
            )
        print(
            f"Administrator browser SSO is unavailable ({detail}); this is separate from the Azure CLI cache.\n"
            f"Tenant: {tenant}\nAdministrator: {admin_upn}\nProvisioning client: {client_id}\n"
            f"Already approved Graph scopes: {', '.join(sorted(scopes))}\n"
            "Browser sign-in will reuse the existing session where possible, with these same scopes. "
            "MFA is requested only if required. If a NEW permissions-consent page appears, "
            "cancel it and have the administrator review initial consent separately in Entra.",
            file=sys.stderr, flush=True,
        )
        if os.environ.get(WIZARD_ADMIN_SIGNIN) == "1":
            print("Reusing Microsoft browser sign-in for this pinned administrator automatically for the wizard.",
                  file=sys.stderr, flush=True)
        elif input("Allow Microsoft browser sign-in for this pinned administrator if needed? [y/N]: ").strip().casefold() not in ("y", "yes"):
            raise ProvisionError("Administrator interactive sign-in was not approved; no retry was started.")
        try:
            result = app.acquire_token_interactive(
                requested, login_hint=admin_upn, prompt=None, timeout=180,
            )
        except (MsalError, BrowserInteractionTimeoutError, RequestException, OSError, ValueError):
            raise ProvisionError("Administrator interactive sign-in failed or timed out; no further retry was started.") from None
        if not isinstance(result, dict):
            raise ProvisionError("Administrator interactive authentication returned an invalid response.")
    if not result.get("access_token"):
        codes = result.get("error_codes")
        codes = [code for code in codes if type(code) is int] if isinstance(codes, list) else []
        detail = ", ".join(f"AADSTS{code}" for code in codes) or "no access token"
        raise ProvisionError(
            f"Administrator interactive sign-in failed ({detail}); check the selected account and "
            "preapproved app permissions in Entra. No further sign-in/consent retry was started."
        )
    claims = result.get("id_token_claims")
    if claims is not None and (
        not isinstance(claims, dict) or str(claims.get("tid", "")).casefold() != tenant
    ):
        raise ProvisionError(
            "Administrator sign-in did not return a token for the pinned M365 tenant. Check the selected account "
            "and preapproved app permissions; no further sign-in/consent retry was started."
        )
    graph = _graph_from_token(
        result["access_token"], tenant, read_only=read_only, expected_client_id=client_id,
    )
    if not scopes.issubset(graph.scopes):
        raise ProvisionError(
            "The administrator token is missing approved Graph scopes: " + ", ".join(sorted(scopes - graph.scopes))
            + ". Review initial consent in Entra; no consent retry was started."
        )
    _verify_admin(graph, tenant, admin_upn)
    return graph


def administrator_scopes(*, allow_consent_write=False, assign_billing=False):
    scopes = {"User.Read", "Directory.Read.All", "Application.ReadWrite.All",
              workiq_billing.POLICY_READ_SCOPE, workiq_billing.USER_READ_SCOPE}
    if assign_billing:
        scopes.add(workiq_billing.ASSIGN_SCOPE)
    if allow_consent_write:
        scopes.add("DelegatedPermissionGrant.ReadWrite.All")
    return scopes


def interactive_graph(config, provisioning_client_id, *, allow_consent_write=False, assign_billing=False):
    config.validate()
    scopes = administrator_scopes(allow_consent_write=allow_consent_write, assign_billing=assign_billing)
    return _approved_admin_graph(config.m365_tenant, config.admin_upn, provisioning_client_id, scopes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog=RISK,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    for arg in ("m365-tenant", "azure-tenant", "admin-upn", "workiq-upn", "azure-account", "track2-upn",
                "issuer", "subject", "azure-config-dir", "azure-demo-config-dir"):
        parser.add_argument("--" + arg)
    parser.add_argument("--env-file", help="Non-secret dotenv configuration (default: project .env).")
    parser.add_argument("--provisioning-client-id", help="Existing interactive Graph provisioning client ID.")
    parser.add_argument("--api-object-id")
    parser.add_argument("--client-object-id")
    parser.add_argument("--federated-name", help="Existing credential name; single-tenant migrations use a new name.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check-existing", action="store_true",
                      help="Audit the selected M365 tenant without writing or starting a sign-in.")
    parser.add_argument("--confirm-tenant", default="")
    parser.add_argument("--ack-preview-and-billing", action="store_true")
    parser.add_argument("--enable-workiq", action="store_true", help="Enable Work IQ only after billing is verified.")
    parser.add_argument("--assign-billing-policy", metavar="POLICY_ID",
                        help="Link an approved group to this existing Work IQ-only spending policy.")
    parser.add_argument("--billing-group", metavar="GROUP_ID", help="An existing security group with only the query user.")
    parser.add_argument("--grant-user-consent", action="store_true")
    parser.add_argument("--confirm-user", default="")
    parser.add_argument("--grant-admin-consent", action="store_true")
    parser.add_argument("--confirm-admin-consent-tenant", default="")
    args = parser.parse_args(argv)
    if not args.apply and (args.enable_workiq or args.assign_billing_policy is not None
                           or args.billing_group is not None or args.grant_admin_consent or args.grant_user_consent):
        parser.error("Work IQ activation, assignment, and consent options require --apply.")
    try:
        original_env = dict(os.environ)
        env_config.load_env(args.env_file)
        def selected(value, key):
            result = value if value is not None else os.environ.get(key, "")
            if not isinstance(result, str) or not result.strip():
                raise ProvisionError(f"Set {key} or pass its corresponding CLI argument.")
            return result.strip()
        m365 = _id(selected(args.m365_tenant, "IQ_M365_TENANT_ID"), "M365 tenant")
        search_identity = auth.require_search_identity() if auth.search_uses_fabric() else None
        azure = _id(args.azure_tenant if args.azure_tenant is not None
                    else search_identity.tenant if search_identity else selected(None, "IQ_AZURE_TENANT_ID"),
                    "Search tenant")
        admin = args.admin_upn if args.admin_upn is not None else (
            os.environ.get("IQ_WORKIQ_ADMIN_ACCOUNT") or os.environ.get("IQ_M365_ADMIN_ACCOUNT", "")
        )
        admin = _upn(admin.strip(), "M365 administrator (IQ_WORKIQ_ADMIN_ACCOUNT or IQ_M365_ADMIN_ACCOUNT)")
        work = args.workiq_upn if args.workiq_upn is not None else os.environ.get("IQ_WORKIQ_ACCOUNT", "")
        work = work.strip()
        cache = args.azure_config_dir if args.azure_config_dir is not None else (
            os.environ.get("IQ_WORKIQ_AZURE_CONFIG_DIR") or os.environ.get("IQ_M365_ADMIN_AZURE_CONFIG_DIR")
            or str(Path.home() / ".azure-iq-m365-admin")
        )
        token = os.environ.pop(ADMIN_TOKEN, None)
        if args.federated_name is None:
            args.federated_name = os.environ.get("IQ_WORKIQ_FEDERATED_NAME", "").strip() or "search-identity"
        if args.check_existing:
            graph = (_graph_from_token(token, m365, read_only=True) if token is not None
                     else _cached_admin_graph(m365, admin, cache))
            result = audit(
                graph, tenant=m365, azure_tenant=azure, admin_upn=admin, query_upn=work,
                api_object_id=args.api_object_id or os.environ.get("IQ_WORKIQ_API_OBJECT_ID"),
                client_object_id=args.client_object_id or os.environ.get("IQ_WORKIQ_CLIENT_OBJECT_ID"),
                federated_name=args.federated_name,
            )
            print(json.dumps(result, indent=2))
            return 0 if result["status"] == "ready" else 2
        track2 = selected(args.track2_upn, "IQ_M365_ACCOUNT")
        config = Config(
            m365, azure, admin, selected(work, "IQ_WORKIQ_ACCOUNT"),
            args.azure_account if args.azure_account is not None else (
                search_identity.account if search_identity else selected(None, "IQ_AZURE_ACCOUNT")),
            args.issuer if args.issuer is not None else f"https://login.microsoftonline.com/{azure}/v2.0",
            selected(args.subject, "IQ_SEARCH_PRINCIPAL_ID"),
            cache,
            args.azure_demo_config_dir if args.azure_demo_config_dir is not None else (
                search_identity.config_dir if search_identity else selected(None, "AZURE_CONFIG_DIR")),
            track2, args.federated_name,
        )
        approval = Approval(
            args.apply, args.confirm_tenant, args.ack_preview_and_billing, args.grant_user_consent,
            args.confirm_user, args.grant_admin_consent, args.confirm_admin_consent_tenant,
            args.enable_workiq, args.assign_billing_policy, args.billing_group,
        )
        config.validate()
        configured_principal = os.environ.get("IQ_SEARCH_PRINCIPAL_ID", "").strip()
        if configured_principal and _id(configured_principal, "IQ_SEARCH_PRINCIPAL_ID") != config.subject:
            raise ProvisionError("IQ_SEARCH_PRINCIPAL_ID conflicts with the selected Search principal.")
        print(RISK, file=sys.stderr)
        if not args.apply:
            blockers = [FEDERATION_TENANT_ERROR] if config.azure_tenant != config.m365_tenant else []
            print(json.dumps({"mode": "offline-plan", "tenant": config.m365_tenant,
                              "status": "blocked" if blockers else "planned", "blockers": blockers,
                              "operations": ["verify effective Work IQ billing and query user",
                                             "Work IQ API app", "localhost client",
                                             "federated identity", "verify delegated consent"],
                              "consentChanges": False}, indent=2))
            return 2 if blockers else 0
        approval.validate(config)
        state = LocalState(args.env_file, original_env)
        api_object_id = state.object_id("IQ_WORKIQ_API_OBJECT_ID", args.api_object_id or os.environ.get("IQ_WORKIQ_API_OBJECT_ID"))
        client_object_id = state.object_id("IQ_WORKIQ_CLIENT_OBJECT_ID", args.client_object_id or os.environ.get("IQ_WORKIQ_CLIENT_OBJECT_ID"))
        state.check({"IQ_M365_TENANT_ID": config.m365_tenant, "IQ_WORKIQ_ACCOUNT": config.workiq_upn})
        verify_azure_profile(config)
        verify_search_identity(config)
        if token is not None:
            graph = _graph_from_token(token, m365)
        else:
            client_id = selected(args.provisioning_client_id, "IQ_WORKIQ_PROVISIONING_CLIENT_ID")
            graph = interactive_graph(config, client_id,
                                      allow_consent_write=approval.grant_user or approval.grant_admin,
                                      assign_billing=approval.billing_policy is not None)
        result = provision(config, graph, approval, api_object_id=api_object_id, client_object_id=client_object_id, state=state)
        print(json.dumps(result, indent=2))
        return 2 if result["blockers"] else 0
    except workiq_billing.BillingError as error:
        print(f"Work IQ billing blocked: {error}", file=sys.stderr)
        return 2
    except (ValueError, OSError, live_demo.LiveServiceError) as error:
        print(f"Work IQ auth stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
