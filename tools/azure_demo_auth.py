"""Pin Fabric and Foundry calls to an explicitly selected Entra identity and tenant."""

import base64
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
TRACK2_CONFIG = ROOT / "track2/provision-config.local.json"
CACHE_PROFILES = {
    "AZURE_CONFIG_DIR": ("IQ_AZURE_TENANT_ID", "IQ_AZURE_ACCOUNT"),
    "IQ_FABRIC_AZURE_CONFIG_DIR": ("IQ_FABRIC_TENANT_ID", "IQ_FABRIC_ACCOUNT"),
    "IQ_M365_AZURE_CONFIG_DIR": ("IQ_M365_TENANT_ID", "IQ_M365_ACCOUNT"),
    "IQ_M365_ADMIN_AZURE_CONFIG_DIR": ("IQ_M365_TENANT_ID", "IQ_M365_ADMIN_ACCOUNT"),
    "IQ_WORKIQ_AZURE_CONFIG_DIR": ("IQ_M365_TENANT_ID", "IQ_WORKIQ_ADMIN_ACCOUNT"),
    "IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR": ("IQ_M365_TENANT_ID", "IQ_WORKIQ_ACCOUNT"),
}


class AzureContextError(ValueError):
    """The selected identity or resource could not be verified."""


def single_tenant(values=None):
    env = os.environ if values is None else values
    mode = env.get("IQ_DEPLOYMENT_MODE", "").strip()
    if mode not in ("", "single-tenant"):
        raise AzureContextError("IQ_DEPLOYMENT_MODE must be blank (legacy) or single-tenant.")
    return mode == "single-tenant"


def validate_topology(values=None):
    env = os.environ if values is None else values
    if not single_tenant(env):
        return
    tenant = _tenant_id(env.get("IQ_M365_TENANT_ID", ""), "IQ_M365_TENANT_ID")
    admin = env.get("IQ_M365_ADMIN_ACCOUNT", "").strip().casefold()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", admin):
        raise AzureContextError("Single-tenant setup requires the pinned M365 administrator UPN.")
    if _tenant_id(env.get("IQ_AZURE_TENANT_ID", ""), "IQ_AZURE_TENANT_ID") != tenant:
        raise AzureContextError("IQ_AZURE_TENANT_ID differs from the single M365 deployment tenant.")
    if env.get("IQ_AZURE_ACCOUNT", "").strip().casefold() != admin:
        raise AzureContextError("IQ_AZURE_ACCOUNT must use the pinned administrator in single-tenant mode.")
    for key in ("IQ_AZURE_TENANT_ID", "IQ_FABRIC_TENANT_ID"):
        if env.get(key) and _tenant_id(env[key], key) != tenant:
            raise AzureContextError(f"{key} differs from the single M365 deployment tenant.")
    for key in ("IQ_AZURE_ACCOUNT", "IQ_FABRIC_ACCOUNT", "IQ_WORKIQ_ADMIN_ACCOUNT"):
        if env.get(key) and env[key].strip().casefold() != admin:
            raise AzureContextError(f"{key} must use the pinned administrator in single-tenant mode.")
    if search_uses_fabric(env):
        raise AzureContextError("Single-tenant setup must not route Search to the legacy Fabric profile.")
    subscription = env.get("AZURE_OPENAI_SUBSCRIPTION", "").strip()
    for key in ("IQ_SEARCH_SUBSCRIPTION", "IQ_KB_MODEL_SUBSCRIPTION",
                "IQ_WORKIQ_BILLING_SUBSCRIPTION_ID"):
        if env.get(key) and str(UUID(env[key])) != str(UUID(subscription)):
            raise AzureContextError(f"{key} differs from the approved single-tenant Azure subscription.")
    if env.get("IQ_FABRIC_SUBSCRIPTION"):
        UUID(env["IQ_FABRIC_SUBSCRIPTION"])
    query = env.get("IQ_WORKIQ_ACCOUNT", "").strip().casefold()
    if query and query == admin:
        raise AzureContextError("Use the pinned non-admin user, not the administrator, for Work IQ queries.")


def same_cache_identity(left, right, values=None):
    env = os.environ if values is None else values
    if not single_tenant(env):
        return False
    validate_topology(env)

    def principal(key):
        tenant_key, user_key = CACHE_PROFILES[key]
        tenant, account = env.get(tenant_key, ""), env.get(user_key, "")
        if key == "IQ_WORKIQ_AZURE_CONFIG_DIR":
            account = account or env.get("IQ_M365_ADMIN_ACCOUNT", "")
        if key == "IQ_FABRIC_AZURE_CONFIG_DIR":
            tenant = tenant or env.get("IQ_AZURE_TENANT_ID", "")
            account = account or env.get("IQ_AZURE_ACCOUNT", "")
        return (tenant.strip().casefold(), account.strip().casefold())

    first, second = principal(left), principal(right)
    return all(first) and first == second


def fabric_collection(collection, token):
    from tools import live_demo

    if collection not in ("capacities", "workspaces"):
        raise AzureContextError("Unsupported Fabric collection.")
    base = f"https://api.fabric.microsoft.com/v1/{collection}"
    url, seen, items = base, set(), []
    while url:
        if url in seen or len(seen) >= 100:
            raise AzureContextError("Fabric pagination did not finish safely.")
        seen.add(url)
        page = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        if not isinstance(page, dict) or not isinstance(page.get("value"), list):
            raise AzureContextError("Fabric returned an invalid list.")
        for item in page["value"]:
            if not isinstance(item, dict):
                raise AzureContextError("Fabric returned an invalid item.")
            items.append(item | {"id": str(UUID(str(item.get("id", ""))))})
        if len(items) > 10000:
            raise AzureContextError("Fabric listing exceeded the demo limit.")
        continuation = page.get("continuationToken")
        if continuation is not None and not isinstance(continuation, str):
            raise AzureContextError("Fabric returned an invalid continuation token.")
        url = base + "?" + urlencode({"continuationToken": continuation}) if continuation else None
    return items


def cli_command(*args, env=None, output="none"):
    try:
        result = subprocess.run(
            ["az", *args, "--only-show-errors", "-o", output],
            capture_output=True, text=True, check=False, timeout=60, env=env,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as error:
        raise AzureContextError("Azure CLI is missing or did not respond.") from error
    if result.returncode:
        raise AzureContextError("Azure CLI command failed: " + result.stderr.strip()[:400])
    return result.stdout


def cli_json(*args, env=None):
    output = cli_command(*args, env=env, output="json")
    try:
        return json.loads(output)
    except json.JSONDecodeError as error:
        raise AzureContextError("Azure CLI did not return JSON (az " + " ".join(args[:2]) + ").") from error


def _tenant_id(value, label):
    try:
        return str(UUID(value))
    except (AttributeError, ValueError) as error:
        raise AzureContextError(f"{label} must contain a tenant UUID.") from error


def token_claims(token):
    try:
        segment = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))
    except (AttributeError, IndexError, ValueError) as error:
        raise AzureContextError("The Azure access token identity could not be checked.") from error
    if not isinstance(claims, dict):
        raise AzureContextError("The Azure access token identity could not be checked.")
    return claims


@dataclass(frozen=True)
class AzureDemoIdentity:
    tenant: str
    account: str
    config_dir: str | None = None

    def cli(self, *args, expect_json=True):
        command = cli_json if expect_json else cli_command
        if self.config_dir is None:
            return command(*args)
        return command(*args, env=dict(os.environ, AZURE_CONFIG_DIR=self.config_dir))

    def verify_cli(self, subscription=None):
        args = ("--subscription", subscription) if subscription else ()
        self.verify_profile(self.cli("account", "show", *args), subscription)

    def verify_profile(self, current, subscription=None):
        if not isinstance(current, dict) or str(current.get("tenantId", "")).casefold() != self.tenant:
            raise AzureContextError("Azure CLI is not using the configured demo tenant.")
        user = current.get("user")
        if not isinstance(user, dict) or str(user.get("name", "")).casefold() != self.account:
            raise AzureContextError("Azure CLI is not signed in as the configured demo account.")
        if subscription and current.get("state") != "Enabled":
            raise AzureContextError(
                "The selected Azure demo subscription is not Enabled. "
                "Restore the selected subscription before rerunning; no fallback subscription is used."
            )

    def token(self, *, scope=None, resource=None, subscription=None):
        self.verify_cli(subscription)
        args = ("--subscription", subscription) if subscription else ("--tenant", self.tenant)
        audience = ("--scope", scope) if scope else ("--resource", resource)
        token = self.cli("account", "get-access-token", *audience, *args, "--query", "accessToken")
        claims = token_claims(token)
        if (claims.get("tid") or "").casefold() != self.tenant:
            raise AzureContextError("Access token tenant differs from the configured Azure demo tenant.")
        if "@" in self.account:
            identity = claims.get("preferred_username") or claims.get("upn") or claims.get("unique_name")
        else:
            identity = claims.get("azp") or claims.get("appid")
        if not isinstance(identity, str) or identity.casefold() != self.account:
            raise AzureContextError("Access token does not belong to the configured Azure demo account.")
        return token

    def get_token(self, scope):
        return SimpleNamespace(token=self.token(scope=scope))


def separate_identity():
    validate_topology()
    tenant = os.environ.get("IQ_AZURE_TENANT_ID", "").strip()
    account = os.environ.get("IQ_AZURE_ACCOUNT", "").strip().casefold()
    track2_tenant = os.environ.get("IQ_M365_TENANT_ID", "").strip()
    if not (tenant or account or track2_tenant):
        return None
    tenant = _tenant_id(tenant, "IQ_AZURE_TENANT_ID")
    if "@" not in account:
        try:
            account = str(UUID(account))
        except ValueError as error:
            raise AzureContextError("Set IQ_AZURE_ACCOUNT to the Azure login UPN or federated application client ID.") from error
    cache = os.environ.get("AZURE_CONFIG_DIR")
    if not cache or Path(cache).expanduser().resolve() == (Path.home() / ".azure").resolve():
        raise AzureContextError("Set AZURE_CONFIG_DIR to a dedicated Azure demo login cache.")

    publisher = os.environ.get("IQ_M365_ACCOUNT", "").strip().casefold()
    if TRACK2_CONFIG.is_file():
        try:
            track2 = json.loads(TRACK2_CONFIG.read_text(encoding="utf-8"))
            local_tenant = _tenant_id(track2["tenantId"], "Track 2 tenantId")
            publisher = track2["publisherUpn"].casefold()
        except (OSError, KeyError, TypeError, AttributeError, json.JSONDecodeError) as error:
            raise AzureContextError("Could not verify the existing Track 2 identity.") from error
        if track2_tenant and _tenant_id(track2_tenant, "IQ_M365_TENANT_ID") != local_tenant:
            raise AzureContextError("IQ_M365_TENANT_ID does not match the local Track 2 tenant.")
        track2_tenant = local_tenant
    if "@" in account and not publisher:
        raise AzureContextError("Set IQ_M365_ACCOUNT to the Track 2 publisher when there is no local Track 2 config.")
    m365_tenant = _tenant_id(track2_tenant, "IQ_M365_TENANT_ID (required when no local Track 2 config exists)")
    if publisher == account and tenant != m365_tenant:
        raise AzureContextError("The Azure demo account must differ from the Track 2 publisher.")
    return AzureDemoIdentity(tenant, account)


def require_separate_identity():
    missing = [
        name for name in ("IQ_AZURE_TENANT_ID", "IQ_AZURE_ACCOUNT", "AZURE_CONFIG_DIR")
        if not os.environ.get(name, "").strip()
    ]
    if missing:
        raise AzureContextError("Set " + ", ".join(missing) + " for the pinned Azure context.")
    return separate_identity()


FABRIC_IDENTITY_KEYS = ("IQ_FABRIC_TENANT_ID", "IQ_FABRIC_ACCOUNT", "IQ_FABRIC_AZURE_CONFIG_DIR")


def fabric_identity(fallback=None, *, values=None):
    """Use a fully pinned Fabric profile when present, never a partial override."""
    env = os.environ if values is None else values
    validate_topology(env)
    settings = [env.get(key, "").strip() for key in FABRIC_IDENTITY_KEYS]
    if not any(settings):
        return fallback if fallback is not None else separate_identity()
    if not all(settings):
        raise AzureContextError("Set all of " + ", ".join(FABRIC_IDENTITY_KEYS) + " for a separate Fabric login.")
    tenant, account, cache = settings
    tenant = _tenant_id(tenant, "IQ_FABRIC_TENANT_ID")
    account = account.casefold()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", account):
        raise AzureContextError("IQ_FABRIC_ACCOUNT must be a delegated user's UPN.")
    if account == env.get("IQ_WORKIQ_ACCOUNT", "").strip().casefold():
        raise AzureContextError("The Fabric operator must differ from the non-admin Work IQ query user.")
    path = Path(cache)
    blocked = [ROOT, Path.home() / ".azure", Path.home() / ".azure-iq-m365-publisher",
               Path.home() / ".azure-iq-m365-admin"]
    blocked += [Path(env[key]) for key in (
        "AZURE_CONFIG_DIR", "IQ_M365_AZURE_CONFIG_DIR", "IQ_M365_ADMIN_AZURE_CONFIG_DIR",
        "IQ_WORKIQ_AZURE_CONFIG_DIR", "IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR",
    ) if env.get(key) and not (
        Path(env[key]).expanduser().resolve() == path.resolve()
        and same_cache_identity("IQ_FABRIC_AZURE_CONFIG_DIR", key, env)
    )]
    if not path.is_absolute() or any(
        path.resolve().is_relative_to(other.expanduser().resolve())
        or other.expanduser().resolve().is_relative_to(path.resolve()) for other in blocked
    ):
        raise AzureContextError("Use a distinct absolute Fabric CLI cache outside the repository and other login caches.")
    return AzureDemoIdentity(tenant, account, str(path.resolve()))


def require_fabric_identity():
    identity = fabric_identity()
    if identity is None:
        raise AzureContextError("Configure a pinned Azure or dedicated Fabric identity before accessing Fabric.")
    return identity


def search_uses_fabric(values=None):
    env = os.environ if values is None else values
    value = env.get("IQ_SEARCH_USE_FABRIC_IDENTITY", "").strip().casefold()
    if value not in ("", "false", "true"):
        raise AzureContextError("IQ_SEARCH_USE_FABRIC_IDENTITY must be true or false.")
    return value == "true"


def search_identity(fallback=None):
    validate_topology()
    if search_uses_fabric():
        if not all(os.environ.get(key, "").strip() for key in FABRIC_IDENTITY_KEYS):
            raise AzureContextError("Split Search requires a complete dedicated Fabric profile.")
        return require_fabric_identity()
    return fallback if fallback is not None else separate_identity()


def require_search_identity():
    identity = search_identity()
    if identity is None:
        raise AzureContextError("Configure the approved Azure or Fabric-backed Search identity.")
    return identity


def search_subscription(values=None):
    env = os.environ if values is None else values
    value = env.get("IQ_SEARCH_SUBSCRIPTION", "").strip()
    if not value and not search_uses_fabric(env):
        value = env.get("AZURE_OPENAI_SUBSCRIPTION", "").strip()
    try:
        return str(UUID(value))
    except ValueError as error:
        raise AzureContextError("Set IQ_SEARCH_SUBSCRIPTION to the approved Search subscription UUID.") from error


def ontology_identity(azure):
    search = search_identity(azure)
    fabric = fabric_identity(search)
    if fabric.tenant != search.tenant:
        raise AzureContextError(
            "Native Ontology requires Search and Fabric in the same tenant. "
            "The separate Fabric login works for Track 1; explicitly reconfigure Search before running Track 4."
        )
    return fabric


def resolve_foundry_target(identity):
    subscription = os.environ.get("AZURE_OPENAI_SUBSCRIPTION")
    if not subscription:
        raise AzureContextError("Set AZURE_OPENAI_SUBSCRIPTION to the approved Azure subscription.")
    identity.verify_cli(subscription)
    group = os.environ.get("AZURE_RESOURCE_GROUP")
    account = os.environ.get("AZURE_AI_ACCOUNT_NAME")
    if not group or not account:
        raise AzureContextError(
            "Set AZURE_RESOURCE_GROUP and AZURE_AI_ACCOUNT_NAME to the approved Foundry resource."
        )
    domain = identity.cli(
        "cognitiveservices", "account", "show", "-g", group, "-n", account,
        "--subscription", subscription, "--query", "properties.customSubDomainName",
    )
    if not isinstance(domain, str) or not re.fullmatch(r"[a-z0-9-]+", domain):
        raise AzureContextError("The selected Foundry account did not return a valid custom subdomain.")
    return subscription, f"https://{domain}.openai.azure.com/openai/v1"


def verify_foundry_target(identity, endpoint):
    subscription, expected = resolve_foundry_target(identity)
    if endpoint != expected:
        raise AzureContextError("The Foundry endpoint does not match the account in the selected subscription.")
    return subscription
