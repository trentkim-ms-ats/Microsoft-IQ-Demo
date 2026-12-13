"""Initialize isolated demo settings, preserve local state, and inventory cleanup targets."""

import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from contextlib import ExitStack, contextmanager
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from uuid import UUID, uuid4

from tools import azure_demo_auth as auth, env_config, live_demo

ROOT = live_demo.ROOT
STATE_FILES = (
    ".env", "track2/provision-config.local.json", "track2/publish-config.provisioned.local.json",
    "track2/entra-app-state.local.json", "track2/provision_state.local.json",
    "track2/publish_state.local.json", "track3/foundry.provisioned.local.json",
)
STATE_LOCKS = (
    "track2/entra-app-state.local.lock", "track2/provision_state.local.lock",
    "track2/publish_state.local.lock",
)
SECRET_KEY = re.compile(r"password|secret|access.?token|refresh.?token|authorization|api.?key", re.I)


def _validate_content(name, text):
    if not isinstance(text, str):
        raise ValueError(f"{name}: expected text.")
    if name == ".env":
        values = env_config._parse(text)
        if values.keys() - env_config.CONFIG_KEYS:
            raise ValueError("State bundles accept only allowlisted .env settings.")
        if any(not env_config._safe_value(value) for value in values.values()):
            raise ValueError("Unsafe .env values cannot be archived.")
        return values
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"{name}: expected a JSON object.")

    def check(value):
        if isinstance(value, dict):
            if any(SECRET_KEY.search(str(key)) for key in value):
                raise ValueError("State contains credential fields; backup/restore refused.")
            for child in value.values():
                check(child)
        elif isinstance(value, list):
            for child in value:
                check(child)
        elif isinstance(value, str) and not env_config._safe_value(value):
            raise ValueError("State contains unsafe credential-like values.")
    check(data)
    return data


def _context(values):
    auth.validate_topology(values)
    result = {key: str(UUID(values.get(key, ""))) for key in ("IQ_AZURE_TENANT_ID", "IQ_M365_TENANT_ID")}
    for key in ("IQ_AZURE_ACCOUNT", "IQ_M365_ACCOUNT", "IQ_M365_ADMIN_ACCOUNT"):
        if not re.fullmatch(r"[^@\s]+@[^@\s]+", values.get(key, "")):
            raise ValueError(f"Set {key} to the approved new account UPN.")
        result[key] = values[key].casefold()
    fabric = [values.get(key, "").strip() for key in auth.FABRIC_IDENTITY_KEYS]
    if any(fabric):
        if not all(fabric) or not re.fullmatch(r"[^@\s]+@[^@\s]+", fabric[1]):
            raise ValueError("A separate Fabric profile requires its tenant, user UPN, and dedicated cache.")
        result["IQ_FABRIC_TENANT_ID"] = str(UUID(fabric[0]))
        result["IQ_FABRIC_ACCOUNT"] = fabric[1].casefold()
    if auth.search_uses_fabric(values):
        if not all(fabric):
            raise ValueError("Split Search requires a complete dedicated Fabric profile.")
        result["IQ_SEARCH_USE_FABRIC_IDENTITY"] = "true"
    return result


def _private_write(path, text):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    created = False
    try:
        with open(path, "x", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600)) as file:
            created = True
            file.write(text)
    except OSError:
        if created:
            path.unlink()
        raise


@contextmanager
def _state_lock():
    if env_config.fcntl is None:
        raise ValueError("State backup/restore requires macOS or Linux file locks.")
    with ExitStack() as stack:
        for name in STATE_LOCKS:
            path = ROOT / name
            lock = stack.enter_context(path.open("a+b"))
            env_config.fcntl.flock(lock.fileno(), env_config.fcntl.LOCK_EX)
        yield


def _new_cache_root(name, cache_root):
    if not re.fullmatch(r"[a-z][a-z0-9-]{2,30}", name):
        raise ValueError("Use a lowercase environment name of 3-31 characters.")
    cache_root = cache_root.expanduser().resolve()
    if cache_root.is_relative_to(ROOT.resolve()) or cache_root.is_relative_to((Path.home() / ".azure").resolve()):
        raise ValueError("Use a new private cache root outside the checkout and the default Azure cache.")
    if cache_root.exists():
        raise ValueError("The new-account cache root already exists; choose an unused directory.")
    if any((ROOT / path).exists() or (ROOT / path).is_symlink() for path in STATE_FILES):
        raise ValueError("This checkout already has local configuration. Back it up and use a clean worktree for new accounts.")
    return cache_root


def _configuration(settings, name, cache_root):
    if not isinstance(settings, dict) or settings.keys() - env_config.CONFIG_KEYS:
        raise ValueError("Settings must contain only keys from .env.example.")
    if any(not env_config._safe_value(value) for value in settings.values()):
        raise ValueError("Settings must contain only non-secret single-line strings.")
    context = _context(settings)
    values = {key: "" for key in sorted(env_config.CONFIG_KEYS)}
    suffix = hashlib.sha256((context["IQ_AZURE_TENANT_ID"] + name).encode()).hexdigest()[:10]
    values.update({
        "AZURE_CONFIG_DIR": str(cache_root / "azure"),
        "IQ_M365_AZURE_CONFIG_DIR": str(cache_root / "publisher"),
        "IQ_M365_ADMIN_AZURE_CONFIG_DIR": str(cache_root / "admin"),
        "IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR": str(cache_root / "query"),
        "IQ_SEARCH_LOCATION": "eastus",
        "IQ_TRACK3_RESOURCE_GROUP": f"rg-{name}-web",
        "IQ_TRACK3_ACCOUNT": f"iq-web-{suffix}",
        "IQ_KB_MODEL_RESOURCE_GROUP": f"rg-{name}-web",
        "IQ_KB_MODEL_ACCOUNT": f"iq-web-{suffix}",
        "IQ_KB_MODEL_DEPLOYMENT": "gpt-5.6-sol",
        "AZURE_RESOURCE_GROUP": f"rg-{name}-answer",
        "AZURE_AI_ACCOUNT_NAME": f"iq-answer-{suffix}",
        "IQ_SEARCH_RESOURCE_GROUP": f"rg-{name}-search",
        "IQ_SEARCH_NAME": f"iq-search-{suffix}",
        "FOUNDRY_IQ_KNOWLEDGE_BASE": f"{name}-ontology-kb",
        "FOUNDRY_IQ_ONTOLOGY_SOURCE": f"{name}-ontology",
        "FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE": f"{name}-workiq-kb",
        "FOUNDRY_IQ_WORKIQ_SOURCE": f"{name}-workiq",
    })
    values.update(settings)
    values.update(context)
    if auth.single_tenant(values):
        admin_cache = str(cache_root / "azure")
        values.update({
            "IQ_M365_AZURE_CONFIG_DIR": admin_cache, "IQ_M365_ADMIN_AZURE_CONFIG_DIR": admin_cache,
            "IQ_WORKIQ_AZURE_CONFIG_DIR": admin_cache,
            "IQ_MSAL_CACHE_DIR": str(cache_root / "msal"),
            "IQ_SEARCH_USE_FABRIC_IDENTITY": "false",
            "IQ_SEARCH_SUBSCRIPTION": values["AZURE_OPENAI_SUBSCRIPTION"],
            "IQ_KB_MODEL_SUBSCRIPTION": values["AZURE_OPENAI_SUBSCRIPTION"],
            "IQ_FABRIC_SUBSCRIPTION": values["AZURE_OPENAI_SUBSCRIPTION"],
            "IQ_FABRIC_RESOURCE_GROUP": f"rg-{name}-fabric",
            "IQ_FABRIC_CAPACITY_NAME": "iqfabric" + suffix,
            "IQ_FABRIC_LOCATION": "eastus", "IQ_FABRIC_WORKSPACE_NAME": f"IQ Demo {suffix}",
            "IQ_WORKIQ_FEDERATED_NAME": "search-" + suffix,
            "FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE": f"{name}-unified-kb",
            "FOUNDRY_IQ_WEB_SOURCE": f"{name}-web",
        })
        if values["IQ_M365_ACCOUNT"].casefold() != values["IQ_M365_ADMIN_ACCOUNT"].casefold():
            raise ValueError("New single-tenant environments use the administrator for provisioning/publication.")
        auth.validate_topology(values)
    # Caller-supplied cache paths cannot bypass new-account isolation.
    for key in ("AZURE_CONFIG_DIR", "IQ_M365_AZURE_CONFIG_DIR", "IQ_M365_ADMIN_AZURE_CONFIG_DIR",
                "IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR", "IQ_FABRIC_AZURE_CONFIG_DIR"):
        if key in settings:
            raise ValueError("Cache paths are generated under --cache-root; do not override them in settings.")
    if any(key in os.environ and os.environ[key] != value for key, value in values.items()):
        raise ValueError("Existing process settings would override the new environment; unset them before initialization.")
    config = {"tenantId": context["IQ_M365_TENANT_ID"], "publisherUpn": context["IQ_M365_ACCOUNT"],
              "teamDisplayName": f"IQ Workshop {name}", "teamDescription": "Isolated Microsoft IQ demo."}
    return values, config


def _write_configuration(values, config):
    text = "".join(f"{key}={shlex.quote(value)}\n" for key, value in values.items())
    created = []
    try:
        for path, content in (
            (ROOT / ".env", text),
            (ROOT / STATE_FILES[1], json.dumps(config, indent=2) + "\n"),
        ):
            _private_write(path, content)
            created.append(path)
    except OSError:
        for path in created:
            path.unlink()
        raise


def initialize(settings, name, cache_root):
    cache_root = _new_cache_root(name, cache_root)
    values, config = _configuration(settings, name, cache_root)
    cache_root.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        _write_configuration(values, config)
    except OSError:
        cache_root.rmdir()
        raise
    return {"status": "initialized", "environment": name, "cloudChanges": False,
            "next": (["python3 -m tools.run_demo login all"] if auth.single_tenant(values) else
                     ["python3 -m tools.run_demo login " + profile
                      for profile in ("azure", "m365-publisher", "m365-admin")])}


def _cli_command(*args, env):
    try:
        result = subprocess.run(
            ["az", *args, "--output", "none"], env=env, check=False,
            timeout=None if args[0] == "login" else 60,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError("Azure CLI did not respond; no demo settings were saved.") from error
    if result.returncode:
        raise ValueError(f"Azure CLI {args[0]} failed; no demo settings were saved.")


def _profile_identity(profile):
    if not isinstance(profile, dict) or not isinstance(profile.get("user"), dict):
        raise ValueError("Azure CLI returned no verifiable user profile.")
    user = profile["user"]
    if (user.get("type") != "user" or not isinstance(user.get("name"), str)
            or not re.fullmatch(r"[^@\s]+@[^@\s]+", user["name"])):
        raise ValueError("Interactive initialization requires a signed-in user UPN, not an application identity.")
    if not isinstance(profile.get("tenantId"), str):
        raise ValueError("The signed-in profile has no tenant UUID.")
    return str(UUID(profile["tenantId"])), user["name"].casefold()


def _login_identity(label, cache, *, azure=False, tenant=None):
    cache.mkdir(mode=0o700)
    env = dict(os.environ, AZURE_CONFIG_DIR=str(cache), AZURE_CORE_LOGIN_EXPERIENCE_V2="off")
    print(f"Sign in with the intended new {label} account in the browser.", file=sys.stderr, flush=True)
    args = ["login"]
    if tenant:
        args += ["--tenant", tenant]
    if not azure:
        args.append("--allow-no-subscriptions")
    _cli_command(*args, env=env)
    profiles = auth.cli_json("account", "list", "--all", env=env)
    if not isinstance(profiles, list):
        raise ValueError("Azure CLI returned an invalid account list.")
    candidates = {}
    for profile in profiles:
        profile_tenant, account = _profile_identity(profile)
        if not isinstance(profile.get("id"), str):
            raise ValueError("The signed-in profile has no account context UUID.")
        subscription = str(UUID(profile["id"]))
        if (tenant and profile_tenant != tenant) or (azure and profile.get("state") != "Enabled"):
            continue
        key = subscription if azure else (profile_tenant, account)
        candidates.setdefault(key, profile)
    choices = list(candidates.values())
    if not choices:
        raise ValueError(f"No {'enabled subscription' if azure else 'user profile in the required tenant'} found for {label}.")
    for index, profile in enumerate(choices, 1):
        print(f"{index}. user={profile['user']['name']} tenant={profile['tenantId']}"
              + (f" subscription={profile.get('name', '')} ({profile['id']})" if azure else ""), file=sys.stderr)
    if len(choices) > 1:
        selected = input(f"Select the approved {label} {'subscription' if azure else 'tenant'} number: ").strip()
        if not selected.isascii() or not selected.isdigit() or not 1 <= int(selected) <= len(choices):
            raise ValueError("Select one of the displayed account numbers; no default was chosen.")
        profile = choices[int(selected) - 1]
    else:
        profile = choices[0]
    selected_tenant, account = _profile_identity(profile)
    subscription = str(UUID(profile["id"]))
    _cli_command("account", "set", "--subscription", subscription, env=env)
    current = auth.cli_json("account", "show", env=env)
    auth.AzureDemoIdentity(selected_tenant, account).verify_profile(current, subscription if azure else None)
    if not isinstance(current.get("id"), str) or current["id"].casefold() != subscription:
        raise ValueError("Azure CLI did not select the approved account context.")
    token = auth.cli_json(
        "account", "get-access-token", "--tenant", selected_tenant,
        "--resource", "https://management.azure.com/", "--query", "accessToken", env=env,
    )
    claims = auth.token_claims(token)
    token_user = claims.get("preferred_username") or claims.get("upn") or claims.get("unique_name")
    if (str(claims.get("tid", "")).casefold() != selected_tenant
            or not isinstance(token_user, str) or token_user.casefold() != account):
        raise ValueError("The authenticated token does not match the selected tenant and user.")
    if not isinstance(claims.get("oid"), str):
        raise ValueError("The authenticated token has no user object UUID.")
    object_id = str(UUID(claims["oid"]))
    return selected_tenant, account, subscription, object_id


def initialize_with_login(name, cache_root, *, single_tenant=False, admin_upn=None, query_upn=None):
    cache_root = _new_cache_root(name, cache_root)
    if not sys.stdin.isatty():
        raise ValueError("Run init --login in an interactive terminal for browser sign-in and identity confirmation.")
    if env_config.CONFIG_KEYS.intersection(os.environ):
        raise ValueError("Unset existing demo process settings before login initialization; they override .env.")
    cache_root.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        azure_tenant, azure_user, subscription, azure_oid = _login_identity("Azure", cache_root / "azure", azure=True)
        if admin_upn and azure_user != admin_upn.strip().casefold():
            raise ValueError("The signed-in Azure operator differs from the requested administrator.")
        if single_tenant:
            m365_tenant, publisher, publisher_oid = azure_tenant, azure_user, azure_oid
            admin, admin_oid = azure_user, azure_oid
        else:
            m365_tenant, publisher, _, publisher_oid = _login_identity("M365 publisher", cache_root / "publisher")
            _, admin, _, admin_oid = _login_identity("M365 admin", cache_root / "admin", tenant=m365_tenant)
        query_tenant, query_user, _, query_oid = _login_identity(
            "Work IQ query user (separate non-admin account)", cache_root / "query", tenant=m365_tenant,
        )
        if query_upn and query_user != query_upn.strip().casefold():
            raise ValueError("The signed-in query account differs from the requested existing user.")
        if (query_tenant != m365_tenant or query_user in {azure_user, publisher, admin}
                or query_oid in {publisher_oid, admin_oid}
                or (query_tenant == azure_tenant and query_oid == azure_oid)):
            raise ValueError("Work IQ requires a separate query user in the M365 tenant, not the publisher or administrator.")
        settings = {
            "IQ_AZURE_TENANT_ID": azure_tenant, "IQ_AZURE_ACCOUNT": azure_user,
            "AZURE_OPENAI_SUBSCRIPTION": subscription,
            "IQ_M365_TENANT_ID": m365_tenant, "IQ_M365_ACCOUNT": publisher,
            "IQ_M365_ADMIN_ACCOUNT": admin,
            "IQ_WORKIQ_ACCOUNT": query_user, "IQ_WORKIQ_USER_OID": query_oid,
        }
        if single_tenant:
            settings["IQ_DEPLOYMENT_MODE"] = "single-tenant"
        values, config = _configuration(settings, name, cache_root)
        print(json.dumps({key: values[key] for key in (
            "IQ_AZURE_TENANT_ID", "IQ_AZURE_ACCOUNT", "AZURE_OPENAI_SUBSCRIPTION",
            "IQ_M365_TENANT_ID", "IQ_M365_ACCOUNT", "IQ_M365_ADMIN_ACCOUNT",
            "IQ_WORKIQ_ACCOUNT", "IQ_WORKIQ_USER_OID",
        )}, indent=2), file=sys.stderr)
        if input("Save these verified identities and the Azure subscription to .env? [y/N]: ").strip().casefold() not in ("y", "yes"):
            raise ValueError("Saving the discovered identities was cancelled.")
        _write_configuration(values, config)
    except (ValueError, OSError, EOFError, KeyboardInterrupt) as error:
        raise ValueError(
            f"{str(error) or 'Login cancelled'}. Dedicated login caches remain at {cache_root}; "
            "retry with a new cache root. No demo configuration was saved by this attempt."
        ) from error
    return {
        "status": "initialized", "environment": name, "cloudChanges": False,
        "authenticatedProfiles": (["administrator", "workiq-query"] if single_tenant else
                                  ["azure", "m365-publisher", "m365-admin", "workiq-query"]),
        "savedFiles": [".env", STATE_FILES[1]], "credentialsIncluded": False,
        "next": ["python3 -m tools.setup_demo"],
        "warning": "Sign-in does not verify non-admin query-user eligibility, licenses, consent or billing. "
                   "Setup checks directory roles separately; native Work IQ still requires its app-specific browser authentication.",
    }


def _check_fabric_replacement(values):
    if not all(values.get(key, "").strip() for key in auth.FABRIC_IDENTITY_KEYS):
        raise ValueError("No complete Fabric profile exists to replace; omit --replace for the first login.")
    if any(values.get(key, "").strip() for key in (
        "FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID", "FABRIC_ONTOLOGY_ID", "FABRIC_GRAPH_MODEL_ID",
        "FOUNDRY_IQ_SEARCH_ENDPOINT", "IQ_SEARCH_PRINCIPAL_ID", "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID",
    )):
        raise ValueError("Existing Fabric/Search resource IDs require explicit reconciliation before replacing the B profile.")


def enabled_subscriptions(identity):
    """Discover actual enabled subscriptions in the selected identity's tenant."""
    token = identity.token(scope="https://management.azure.com/.default")
    url = "https://management.azure.com/subscriptions?api-version=2022-12-01"
    choices, seen = {}, set()
    while url:
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.netloc.casefold() != "management.azure.com"
                or parsed.path.rstrip("/") != "/subscriptions" or parsed.fragment
                or url in seen or len(seen) >= 100):
            raise ValueError("ARM subscription listing could not continue safely; no settings were saved.")
        seen.add(url)
        page = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        if not isinstance(page, dict) or not isinstance(page.get("value"), list):
            raise ValueError("ARM returned an invalid subscription list; no settings were saved.")
        for item in page["value"]:
            if not isinstance(item, dict):
                raise ValueError("ARM returned an invalid subscription; no settings were saved.")
            if item.get("state") == "Enabled" and str(item.get("tenantId", "")).casefold() == identity.tenant:
                if not isinstance(item.get("subscriptionId"), str):
                    raise ValueError("ARM returned an invalid subscription ID; no settings were saved.")
                choices[str(UUID(item["subscriptionId"]))] = item
        url = page.get("nextLink")
        if url is not None and not isinstance(url, str):
            raise ValueError("ARM returned an invalid continuation link; no settings were saved.")
    return choices


def _select_search_subscription(identity):
    choices = list(enabled_subscriptions(identity).items())
    if not choices:
        print("No actual Enabled Azure subscription in this Fabric tenant is accessible. "
              "Search deployment remains blocked; no A subscription will be substituted.", file=sys.stderr)
        return ""
    for number, (subscription, item) in enumerate(choices, 1):
        print(f"{number}. {item.get('displayName', '')} subscription={subscription}", file=sys.stderr)
    selected = "1" if len(choices) == 1 else input("Select the approved B Search subscription number: ").strip()
    if not selected.isascii() or not selected.isdigit() or not 1 <= int(selected) <= len(choices):
        raise ValueError("Select one of the displayed B subscriptions; no settings were saved.")
    subscription = choices[int(selected) - 1][0]
    identity.verify_cli(subscription)
    return subscription


def configure_fabric(tenant, account, cache, *, replace=False, expected_profile=None):
    """Verify a new Fabric profile and explicitly select its existing workspace."""
    original = dict(os.environ)
    if set(auth.FABRIC_IDENTITY_KEYS).intersection(original) or "FABRIC_WORKSPACE_ID" in original:
        raise ValueError("Unset Fabric process overrides before saving a new Fabric profile.")
    values = dict(original)
    env_config.load_env(environ=values)
    _context(values)
    if auth.single_tenant(values):
        raise ValueError("Single-tenant setup uses the pinned administrator; use login all and the reviewed fabric-capacity stage.")
    if expected_profile is not None and any(
        values.get(key, "") != value for key, value in expected_profile.items()
    ):
        raise ValueError("The B profile changed during login; no settings were saved.")
    if replace:
        _check_fabric_replacement(values)
        if (str(UUID(tenant)), account.casefold()) == (
            values["IQ_FABRIC_TENANT_ID"], values["IQ_FABRIC_ACCOUNT"].casefold()
        ):
            raise ValueError("Select a different B account, not the existing unavailable Fabric account.")
    settings = dict(zip(auth.FABRIC_IDENTITY_KEYS, (str(UUID(tenant)), account.casefold(), str(cache))))
    if not replace and any(
        values.get(key, "") and values[key].casefold() != value.casefold() for key, value in settings.items()
    ):
        raise ValueError("A different Fabric profile is already saved; no identity or item IDs were replaced.")
    identity = auth.fabric_identity(values=values | settings)
    token = identity.token(resource="https://api.fabric.microsoft.com")
    workspaces = []
    url = "https://api.fabric.microsoft.com/v1/workspaces"
    seen = set()
    while url:
        if url in seen or len(seen) >= 100:
            raise ValueError("Workspace listing did not finish within the setup limit; no settings were saved.")
        seen.add(url)
        page = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        if not isinstance(page, dict) or not isinstance(page.get("value"), list):
            raise ValueError("Fabric returned an invalid workspace list; no settings were saved.")
        workspaces.extend(page["value"])
        continuation = page.get("continuationToken")
        if continuation:
            url = "https://api.fabric.microsoft.com/v1/workspaces?" + urlencode({"continuationToken": continuation})
        else:
            url = None
        if len(workspaces) > 10000:
            raise ValueError("Workspace listing exceeded the setup limit; no settings were saved.")
    choices = []
    for item in workspaces:
        if not isinstance(item, dict):
            raise ValueError("Fabric returned an invalid workspace; no settings were saved.")
        workspace = str(UUID(str(item.get("id", ""))))
        if item.get("capacityId") and item.get("type") == "Workspace":
            choices.append((workspace, item))
    pinned = values.get("FABRIC_WORKSPACE_ID", "").strip()
    if pinned:
        choices = [(key, item) for key, item in choices if key == str(UUID(pinned))]
        if not choices:
            raise ValueError("The new Fabric account cannot access the saved capacity-backed workspace; no settings were saved.")
    for number, (key, item) in enumerate(choices, 1):
        print(f"{number}. {item.get('displayName', '')} workspace={key} capacity={item['capacityId']}", file=sys.stderr)
    if choices:
        selected = "1" if len(choices) == 1 else input("Select the approved Fabric workspace number: ").strip()
        if not selected.isascii() or not selected.isdigit() or not 1 <= int(selected) <= len(choices):
            raise ValueError("Select one of the displayed workspace numbers; no workspace was chosen.")
        settings["FABRIC_WORKSPACE_ID"] = choices[int(selected) - 1][0]
    elif any(values.get(key, "").strip() for key in ("FABRIC_LAKEHOUSE_ID", "FABRIC_ONTOLOGY_ID", "FABRIC_GRAPH_MODEL_ID")):
        raise ValueError("Existing Fabric item IDs require a verified workspace; no settings were saved.")
    else:
        print("No capacity-backed shared workspace is available. The Fabric identity can be saved, "
              "but a dedicated demo workspace is still required; My workspace is not selected.", file=sys.stderr)
    if replace and auth.search_uses_fabric(values):
        settings["IQ_SEARCH_SUBSCRIPTION"] = _select_search_subscription(identity)
    print(json.dumps(settings, indent=2), file=sys.stderr)
    prompt = ("Replace only the B Fabric profile/Search subscription, preserving A and M365 settings? [y/N]: "
              if replace else "Save only this Fabric profile/workspace, preserving Azure and M365 settings? [y/N]: ")
    if input(prompt).strip().casefold() not in ("y", "yes"):
        raise ValueError("Fabric configuration cancelled; no settings were saved.")
    previous = {key: values.get(key, "") for key in settings} if replace else None
    guards = {key: value for key, value in values.items() if key in env_config.CONFIG_KEYS} if replace else settings
    env_config.write_env_defaults(
        settings, environ=original, fill_empty=True, match_existing=guards, replace_existing=previous,
    )
    return {"status": "configured", "cloudChanges": False, "settings": settings,
            "workspaceReady": bool(settings.get("FABRIC_WORKSPACE_ID")),
            "warning": "Native Ontology still requires Search in the Fabric tenant and this user to have Search retrieval access."}


def login_fabric(*, replace=False):
    if not sys.stdin.isatty():
        raise ValueError("Run login-fabric in an interactive terminal for browser sign-in and workspace confirmation.")
    existing = dict(os.environ)
    env_config.load_env(environ=existing)
    _context(existing)
    if auth.single_tenant(existing):
        raise ValueError("Single-tenant setup reuses the administrator session; use python3 -m tools.run_demo login all.")
    if replace:
        _check_fabric_replacement(existing)
    elif any(existing.get(key, "").strip() for key in auth.FABRIC_IDENTITY_KEYS):
        raise ValueError("A Fabric profile is already saved. Use python3 -m tools.run_demo login fabric to sign in again.")
    cache = Path.home() / ".cache/microsoft-iq-demo" / ("fabric-" + uuid4().hex[:12])
    cache.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        tenant, account, _, object_id = _login_identity("Fabric only", cache)
        values = dict(os.environ)
        env_config.load_env(environ=values)
        if (tenant == values.get("IQ_M365_TENANT_ID") and object_id == values.get("IQ_WORKIQ_USER_OID")):
            raise ValueError("The Fabric operator must not be the Work IQ query user.")
        expected = {key: existing.get(key, "") for key in (
            *auth.FABRIC_IDENTITY_KEYS, "IQ_SEARCH_SUBSCRIPTION", "IQ_SEARCH_USE_FABRIC_IDENTITY",
        )} if replace else None
        return configure_fabric(tenant, account, cache, replace=replace, expected_profile=expected)
    except (ValueError, OSError, EOFError, KeyboardInterrupt, live_demo.LiveServiceError) as error:
        raise ValueError(f"{str(error) or 'Fabric login cancelled'}. Dedicated Fabric cache preserved at {cache}.") from error


def backup(destination):
    destination = destination.expanduser().resolve()
    if destination.is_relative_to(ROOT.resolve()):
        raise ValueError("Store the private state backup outside the checkout.")
    with _state_lock():
        files = {}
        for name in STATE_FILES:
            path = ROOT / name
            if path.is_symlink():
                raise ValueError("State files must not be symbolic links.")
            if path.exists():
                text = path.read_text(encoding="utf-8")
                _validate_content(name, text)
                files[name] = {"content": text, "sha256": hashlib.sha256(text.encode()).hexdigest()}
        if ".env" not in files:
            raise ValueError("No configured environment to back up.")
        context = _context(_validate_content(".env", files[".env"]["content"]))
        bundle = {"version": 1, "context": context, "files": files, "credentialsIncluded": False}
        _private_write(destination, json.dumps(bundle, ensure_ascii=False, indent=2) + "\n")
    return {"status": "backed-up", "fileCount": len(files), "credentialsIncluded": False}


def restore(source, azure_tenant, m365_tenant):
    bundle = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(bundle, dict) or bundle.get("version") != 1 or not isinstance(bundle.get("files"), dict):
        raise ValueError("Invalid state bundle.")
    files = bundle["files"]
    if ".env" not in files or files.keys() - set(STATE_FILES):
        raise ValueError("Unexpected state bundle paths.")
    parsed = {}
    for name, entry in files.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("content"), str):
            raise ValueError("Invalid state bundle entry.")
        if hashlib.sha256(entry["content"].encode()).hexdigest() != entry.get("sha256"):
            raise ValueError(f"{name}: state checksum mismatch.")
        parsed[name] = _validate_content(name, entry["content"])
    context = _context(parsed[".env"])
    if context != bundle.get("context") or (
        context["IQ_AZURE_TENANT_ID"], context["IQ_M365_TENANT_ID"]
    ) != (str(UUID(azure_tenant)), str(UUID(m365_tenant))):
        raise ValueError("Bundle identities differ from the explicitly confirmed tenants.")
    for name, data in parsed.items():
        if name.startswith("track2/"):
            identity = data.get("context", data)
            if identity.get("tenantId") != context["IQ_M365_TENANT_ID"] or (
                str(identity.get("publisherUpn", "")).casefold() != context["IQ_M365_ACCOUNT"]
            ):
                raise ValueError(f"{name}: tenant/publisher context is missing or differs from the bundle.")
    with _state_lock():
        if any((ROOT / name).exists() and name not in files for name in STATE_FILES):
            raise ValueError("Additional local state is not in this bundle; use a clean checkout before restoring.")
        for name in files:
            path = ROOT / name
            if path.is_symlink() or (path.exists() and path.read_text(encoding="utf-8") != files[name]["content"]):
                raise ValueError(f"{name}: existing local state differs; nothing was restored.")
        created = []
        try:
            for name, entry in files.items():
                path = ROOT / name
                if not path.exists():
                    _private_write(path, entry["content"])
                    created.append(path)
        except OSError:
            for path in created:
                path.unlink()
            raise
    return {"status": "restored", "fileCount": len(files), "loginRequired": True,
            "warning": "Restored receipts are not live proof. Run read-only verification before any publication."}


def inventory():
    values = {}
    env_config.load_env(environ=values)
    context = _context(values)
    targets = []
    for keys, label in (
        (("FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID", "FABRIC_ONTOLOGY_ID", "FABRIC_GRAPH_MODEL_ID"), "Fabric items"),
        (("AZURE_OPENAI_SUBSCRIPTION", "IQ_TRACK3_RESOURCE_GROUP", "IQ_TRACK3_ACCOUNT"), "Track 3 model"),
        (("AZURE_OPENAI_SUBSCRIPTION", "AZURE_RESOURCE_GROUP", "AZURE_AI_ACCOUNT_NAME"), "Track 4 model"),
        (("AZURE_OPENAI_SUBSCRIPTION", "IQ_SEARCH_RESOURCE_GROUP", "IQ_SEARCH_NAME"), "Search and knowledge definitions"),
        (("IQ_WORKIQ_API_OBJECT_ID", "IQ_WORKIQ_CLIENT_OBJECT_ID", "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID"), "Work IQ apps and federation"),
        (("IQ_WORKIQ_USER_OID", "IQ_WORKIQ_BILLING_GROUP_ID", "IQ_WORKIQ_BILLING_POLICY_ID"), "Query-user license and billing assignment"),
    ):
        targets.append({"kind": label, "identifiers": {key: values[key] for key in keys if values.get(key)},
                        "ownership": "unverified", "action": "Review live ownership and dependencies before removal."})
    for name in STATE_FILES[1:]:
        path = ROOT / name
        if path.exists():
            targets.append({"kind": name, "state": _validate_content(name, path.read_text(encoding="utf-8")),
                            "ownership": "unverified",
                            "action": "Reconcile recorded IDs with live resources; remove only demo-owned items and grants."})
    return {"mode": "local-cleanup-inventory", "context": context, "targets": targets,
            "cloudChanges": False, "deletionAuthorized": False,
            "checklist": [
                "Preserve evidence and state according to retention rules.",
                "Disable only the demo user's Work IQ billing assignment; do not delete shared policies.",
                "Remove recorded file grants, demo mail, Teams threads and demo files after ID/ownership checks.",
                "Review app consent grants, service principals, federation and account-scoped role assignments.",
                "Remove only verified demo-owned model/Search resources; never delete a shared resource group or Fabric capacity.",
                "Review license reclamation and remove dedicated authentication caches manually after sign-out.",
            ]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    init = commands.add_parser("init")
    source = init.add_mutually_exclusive_group(required=True)
    source.add_argument("--settings", type=Path, help="Private JSON object of non-secret .env settings.")
    source.add_argument("--login", action="store_true", help="Discover Azure, M365 publisher/admin and Work IQ query identities through four dedicated logins.")
    init.add_argument("--name", required=True)
    init.add_argument("--single-tenant", action="store_true",
                      help="With --login, sign in once as the administrator and once as the existing query user; provision F2 in Azure.")
    init.add_argument("--admin-upn", help="Reject initialization if the signed-in administrator differs.")
    init.add_argument("--query-upn", help="Reject initialization if the signed-in existing query user differs.")
    init.add_argument("--cache-root", type=Path, help="Unused external cache root; defaults to a new unique path under ~/.cache/microsoft-iq-demo/.")
    fabric = commands.add_parser("login-fabric", help="Sign in separately for Fabric and select an existing capacity-backed workspace.")
    fabric.add_argument("--replace", action="store_true", help="Replace an unprovisioned B profile only after verified login and confirmation.")
    save = commands.add_parser("backup")
    save.add_argument("--output", type=Path, required=True)
    load = commands.add_parser("restore")
    load.add_argument("--input", type=Path, required=True)
    load.add_argument("--confirm-azure-tenant", required=True)
    load.add_argument("--confirm-m365-tenant", required=True)
    commands.add_parser("inventory")
    args = parser.parse_args(argv)
    try:
        if args.action == "init":
            cache_root = args.cache_root or Path.home() / ".cache/microsoft-iq-demo" / f"{args.name}-{uuid4().hex[:8]}"
            if args.login:
                result = initialize_with_login(
                    args.name, cache_root, single_tenant=True, admin_upn=args.admin_upn, query_upn=args.query_upn,
                ) if args.single_tenant else (
                    initialize_with_login(args.name, cache_root)
                )
            else:
                if args.single_tenant:
                    raise ValueError("--single-tenant requires --login; settings files select IQ_DEPLOYMENT_MODE explicitly.")
                result = initialize(json.loads(args.settings.read_text(encoding="utf-8")), args.name, cache_root)
        elif args.action == "login-fabric":
            result = login_fabric(replace=args.replace)
        elif args.action == "backup":
            result = backup(args.output)
        elif args.action == "restore":
            result = restore(args.input, args.confirm_azure_tenant, args.confirm_m365_tenant)
        else:
            result = inventory()
    except (ValueError, OSError) as error:
        print(f"Demo environment {args.action} blocked: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
