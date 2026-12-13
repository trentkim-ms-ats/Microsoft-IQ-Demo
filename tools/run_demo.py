"""Check, sign in, set up, and verify all four tracks from the repository root."""

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID
from zipfile import BadZipFile
from xml.etree.ElementTree import ParseError

from tools import azure_demo_auth as auth, browser_auth, check_demo, env_config, fabric_graph, live_demo, m365_auth
from tools import provision_foundry_iq as search, provision_m365, provision_track3_foundry as models
from tools import provision_workiq_auth, provision_workiq_billing, publish_m365, sql_runtime, verify_m365
from tools import provision_fabric_capacity
from tools.run_track4_demo import _dedicated_target
from track1 import run_track1

ROOT = live_demo.ROOT
LOGIN_PROFILES = {
    "azure": ("IQ_AZURE_TENANT_ID", "IQ_AZURE_ACCOUNT", "AZURE_CONFIG_DIR"),
    "fabric": ("IQ_FABRIC_TENANT_ID", "IQ_FABRIC_ACCOUNT", "IQ_FABRIC_AZURE_CONFIG_DIR"),
    "m365-publisher": ("IQ_M365_TENANT_ID", "IQ_M365_ACCOUNT", "IQ_M365_AZURE_CONFIG_DIR"),
    "m365-admin": ("IQ_M365_TENANT_ID", "IQ_M365_ADMIN_ACCOUNT", "IQ_M365_ADMIN_AZURE_CONFIG_DIR"),
    "workiq-query": ("IQ_M365_TENANT_ID", "IQ_WORKIQ_ACCOUNT", "IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR"),
}
M365_CACHE_DEFAULTS = {
    "IQ_M365_AZURE_CONFIG_DIR": ".azure-iq-m365-publisher",
    "IQ_M365_ADMIN_AZURE_CONFIG_DIR": ".azure-iq-m365-admin",
}
M365_STAGES = {
    "m365-app": "register_m365_app", "m365-consent": "grant_m365_consent",
    "m365-targets": "provision_m365", "m365-publish": "publish_m365",
}
WORKIQ_STAGES = ("workiq-user", "workiq-billing", "workiq-auth")
STAGES = ("fabric-capacity", "fabric", *M365_STAGES, "track3-model", "track4-model", "search-model",
          "search", *WORKIQ_STAGES, "knowledge", "track4-agent")
FABRIC_KEYS = ("FABRIC_LAKEHOUSE_ID", "FABRIC_ONTOLOGY_ID", "FABRIC_GRAPH_MODEL_ID")
APP_PROFILES = ("administrator", "publisher", "query", "workiq")


def _required(key):
    value = os.environ.get(key, "").strip()
    if not value:
        raise ValueError(f"Set {key} in .env or the process environment.")
    return value


def _uuid(key):
    value = _required(key)
    try:
        return UUID(value)
    except ValueError as error:
        raise ValueError(f"{key} must be a UUID.") from error


def _m365_config(path):
    config = json.loads(path.read_bytes())
    _uuid("IQ_AZURE_TENANT_ID")
    tenant = str(_uuid("IQ_M365_TENANT_ID"))
    if (
        not isinstance(config, dict)
        or config.get("tenantId") != tenant
        or str(config.get("publisherUpn", "")).casefold() != _required("IQ_M365_ACCOUNT").casefold()
    ):
        raise ValueError(f"{path.name} must pin the M365 tenant and publisher selected in .env.")
    return config


def _cache_path(key, values=None):
    values = os.environ if values is None else values
    value = values.get(key, "").strip()
    if value:
        return Path(value)
    if key in M365_CACHE_DEFAULTS:
        return Path.home() / M365_CACHE_DEFAULTS[key]
    return None


def _isolated_cache(key, values=None):
    values = os.environ if values is None else values
    path = _cache_path(key, values)
    if path is None:
        raise ValueError(f"Set {key} in .env or the process environment.")
    if not path.is_absolute():
        raise ValueError(f"Set {key} to a full absolute path; .env does not expand $HOME.")
    cache = path.resolve()
    blocked = [(Path.home() / ".azure").resolve(), ROOT.resolve()]
    for other_key in auth.CACHE_PROFILES:
        if other_key != key and (other_path := _cache_path(other_key, values)) is not None:
            if (cache == other_path.expanduser().resolve()
                    and auth.same_cache_identity(key, other_key, values)):
                continue
            blocked.append(other_path.expanduser().resolve())
    if any(cache.is_relative_to(other) or other.is_relative_to(cache) for other in blocked):
        raise ValueError(f"Set {key} to a distinct demo Azure CLI cache outside the repository.")
    return cache


def _m365_admin_upn(prompt_tenant=None):
    account = os.environ.get("IQ_M365_ADMIN_ACCOUNT", "").strip()
    if account:
        return account
    if prompt_tenant is None or not sys.stdin.isatty():
        raise ValueError(
            "For m365-consent, set IQ_M365_ADMIN_ACCOUNT to the authorized administrator's sign-in UPN, "
            "or run `python3 -m tools.run_demo login m365-admin` in a terminal to configure it."
        )
    print(
        f"Enter the authorized M365 administrator UPN for tenant {prompt_tenant} "
        "(saved to .env after successful verification; blank to cancel): ",
        end="", file=sys.stderr, flush=True,
    )
    try:
        account = input().strip()
    except (EOFError, KeyboardInterrupt):
        account = ""
    if not account:
        raise ValueError("Administrator sign-in cancelled; no account was saved.")
    return account


def _login(profile, original_env):
    tenant_key, account_key, cache_key = LOGIN_PROFILES[profile]
    tenant = str(_uuid(tenant_key))
    if profile == "azure":
        auth.require_separate_identity()
    elif profile == "fabric":
        auth.require_fabric_identity()
    else:
        _m365_config(auth.TRACK2_CONFIG)

    cache = _isolated_cache(cache_key)
    save_admin = profile == "m365-admin" and not os.environ.get(account_key)
    if save_admin and account_key in original_env:
        raise ValueError(f"Unset the empty {account_key} process override to use or save its .env value.")
    if profile == "m365-admin":
        account = _m365_admin_upn(tenant if save_admin else None)
    else:
        account = _required(account_key)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", account):
        raise ValueError(f"Set {account_key} to the user's sign-in UPN for interactive login.")

    if auth.single_tenant():
        identity = auth.AzureDemoIdentity(tenant, account.casefold(), str(cache))
        try:
            token = identity.token(resource="https://management.azure.com/")
        except auth.AzureContextError as error:
            print(f"The pinned {profile} session needs sign-in: {error}", file=sys.stderr, flush=True)
        else:
            if profile == "workiq-query" and str(auth.token_claims(token).get("oid", "")).casefold() != str(
                _uuid("IQ_WORKIQ_USER_OID")
            ):
                raise ValueError("The cached query identity differs from the pinned user object ID.")
            print(f"Reused the verified {profile} session for {account}; no browser login.")
            return 0
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    env = dict(os.environ, AZURE_CONFIG_DIR=str(cache))
    command = ["az", "login", "--tenant", tenant, "--output", "none"]
    if profile != "azure":
        command.append("--allow-no-subscriptions")
    print(f"Sign in as {account} in the configured {profile} tenant.", file=sys.stderr, flush=True)
    if subprocess.run(command, env=env, check=False).returncode:
        raise ValueError(f"Azure CLI login failed for {profile}.")
    identity = auth.AzureDemoIdentity(tenant, account.casefold())
    identity.verify_profile(auth.cli_json("account", "show", env=env))
    if profile == "workiq-query":
        token = auth.AzureDemoIdentity(tenant, account.casefold(), str(cache)).token(
            resource="https://management.azure.com/",
        )
        if str(auth.token_claims(token).get("oid", "")).casefold() != str(_uuid("IQ_WORKIQ_USER_OID")):
            raise ValueError("The signed-in query identity differs from the pinned user object ID.")
    if save_admin:
        env_config.save_confirmed_defaults({account_key: account}, original_env)
        print(f"Saved {account_key} in .env.")
    print(f"Verified Azure CLI sign-in for {profile}.")
    return 0


def _login_apps(profiles=APP_PROFILES, *, interactive=True, defer_consent=False):
    """Prepare available preapproved app sessions; never register apps or grant consent."""
    from tools import foundry_workiq, register_m365_app
    from wizard.consent import required_scopes

    auth.validate_topology()
    if not profiles or len(set(profiles)) != len(profiles) or set(profiles) - set(APP_PROFILES):
        raise ValueError("Select distinct administrator, publisher, query or workiq app profiles.")
    sessions = {}

    def deferred(profile, reason):
        sessions[profile] = {"status": "deferred", "reason": reason}

    if "administrator" in profiles:
        client = os.environ.get("IQ_WORKIQ_PROVISIONING_CLIENT_ID", "").strip()
        if not client:
            deferred("administrator", "Register and preconsent the provisioning client first.")
        else:
            scopes = required_scopes(os.environ)
            try:
                graph = provision_workiq_auth._approved_admin_graph(
                    _required("IQ_M365_TENANT_ID"), _required("IQ_M365_ADMIN_ACCOUNT").casefold(),
                    client, scopes, read_only=True, interactive=interactive,
                )
            except browser_auth.ConsentRequiredError as error:
                if not defer_consent:
                    raise
                deferred("administrator", str(error))
            else:
                profile = graph.request("GET", "/me?$select=id,userPrincipalName")
                if str(profile.get("userPrincipalName", "")).casefold() != _required("IQ_M365_ADMIN_ACCOUNT").casefold():
                    raise ValueError("The provisioning app session belongs to a different administrator.")
                sessions["administrator"] = {"status": "ready", "scopes": sorted(scopes)}
    for name, scopes in (("publisher", register_m365_app.FULL_DEMO_SCOPES), ("query", verify_m365.QUERY_SCOPES)):
        if name not in profiles:
            continue
        if not m365_auth.APP_STATE_PATH.exists():
            deferred(name, "The Track 2 app has not been registered and consented yet.")
            continue
        config = _m365_config(auth.TRACK2_CONFIG)
        account = config["publisherUpn"] if name == "publisher" else m365_auth.query_account(config)
        try:
            token = (
                m365_auth.publisher_token(config, scopes, interactive=interactive, existing_consent=True,
                                          app_state=m365_auth.APP_STATE_PATH)
                if name == "publisher" else m365_auth.query_token(config, scopes, interactive=interactive)
            )
        except browser_auth.ConsentRequiredError as error:
            if not defer_consent:
                raise
            deferred(name, str(error))
            continue
        profile = m365_auth.user_profile(config["tenantId"], account, token, scopes)
        if name == "query" and str(profile["id"]).casefold() != str(_uuid("IQ_WORKIQ_USER_OID")):
            raise ValueError("The Track 2 app session differs from the pinned query user object ID.")
        sessions[name] = {"status": "ready", "scopes": sorted(scopes)}
    if "workiq" in profiles:
        bindings = [os.environ.get(key, "").strip() for key in ("IQ_WORKIQ_APP_ID", "IQ_WORKIQ_CLIENT_ID")]
        if not any(bindings):
            deferred("workiq", "The native Work IQ apps and approved consent are not ready yet.")
        elif not all(bindings):
            raise ValueError("Native Work IQ app/client bindings are incomplete; reconcile them before authentication.")
        else:
            target = foundry_workiq.WorkIQTarget(
                "", "", "", _required("IQ_M365_TENANT_ID"), _required("IQ_WORKIQ_ACCOUNT").casefold(),
                _required("IQ_WORKIQ_USER_OID"), _required("IQ_WORKIQ_APP_ID"), _required("IQ_WORKIQ_CLIENT_ID"),
            )
            try:
                foundry_workiq.acquire_assertion(target, interactive=interactive, silent_only=not interactive)
            except browser_auth.ConsentRequiredError as error:
                if not defer_consent:
                    raise
                deferred("workiq", str(error))
            else:
                sessions["workiq"] = {"status": "ready", "scopes": [f"api://{target.app_id}/access_as_user"]}
    return {
        "status": "ready" if all(row["status"] == "ready" for row in sessions.values()) else "partial",
        "sessions": sessions, "cloudChanges": False,
    }


def _login_all(original_env):
    auth.validate_topology()
    if not auth.single_tenant():
        raise ValueError("login all requires the reviewed single-tenant configuration.")
    _required("IQ_MSAL_CACHE_DIR")
    seen = set()
    for profile in ("azure", "m365-admin", "m365-publisher", "fabric", "workiq-query"):
        tenant_key, account_key, cache_key = LOGIN_PROFILES[profile]
        if profile == "fabric" and not os.environ.get(account_key):
            continue
        principal = (_required(tenant_key).casefold(), _required(account_key).casefold(),
                     str(_isolated_cache(cache_key)))
        if principal not in seen:
            _login(profile, original_env)
            seen.add(principal)
    print(json.dumps(_login_apps(defer_consent=True), indent=2))
    print("Unavailable apps are authenticated after their reviewed registration/consent, not marked ready now.")
    print("Subsequent app calls reuse their encrypted sessions; MFA, consent and policy expiry can still require sign-in.")
    return 0


def _setup_fabric(apply, original_env):
    identity = auth.require_fabric_identity()
    workspace = str(_uuid("FABRIC_WORKSPACE_ID"))
    lakehouse = str(_uuid(FABRIC_KEYS[0])) if os.environ.get(FABRIC_KEYS[0], "").strip() else None
    lakehouse_name = os.environ.get("FABRIC_LAKEHOUSE_NAME", "").strip() or run_track1.deploy_fabric.LAKEHOUSE_NAME
    if apply:
        if any(key in original_env and not original_env[key].strip() for key in FABRIC_KEYS):
            raise ValueError("Unset empty process overrides for Fabric item IDs before applying; .env may be blank.")
        if any(os.environ.get(key, "").strip() for key in FABRIC_KEYS[1:]):
            fabric_graph.verify_target(identity, fabric_graph.GraphTarget.from_environment())
    result = run_track1.run(
        workspace_id=workspace, lakehouse_id=lakehouse, lakehouse_name=lakehouse_name, apply=apply,
        fabric_token=identity.token(resource=fabric_graph.FABRIC_API),
        storage_token=identity.token(resource="https://storage.azure.com/") if apply else None,
    )
    if apply:
        values = (
            result["deployment"]["lakehouse"]["id"],
            result["graph"]["ontology_id"], result["graph"]["graph_model_id"],
        )
        env_config.save_confirmed_defaults({key: str(UUID(value)) for key, value in zip(FABRIC_KEYS, values)}, original_env)
    return result


def _write_private_json(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as file:
        file.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _setup_model(stage, apply, original_env, *, existing_only=False):
    if stage == "search-model":
        if not auth.search_uses_fabric():
            raise ValueError("search-model requires IQ_SEARCH_USE_FABRIC_IDENTITY=true.")
        subscription = os.environ.get("IQ_KB_MODEL_SUBSCRIPTION", "").strip() or auth.search_subscription()
        subscription = str(UUID(subscription))
        target = models.Target(
            subscription, _required("IQ_KB_MODEL_RESOURCE_GROUP"), _required("IQ_KB_MODEL_ACCOUNT"),
            os.environ.get("IQ_SEARCH_LOCATION", "").strip() or "eastus",
            models.DEFAULT_MODEL, models.DEFAULT_VERSION, models.DEFAULT_CAPACITY, track="foundryiq-planner",
        )
        if target.location != "eastus":
            raise ValueError("The Search planning-model recipe supports eastus only.")
        if _required("IQ_KB_MODEL_DEPLOYMENT") != target.model:
            raise ValueError(f"The dedicated planning stage deploys {target.model}; set IQ_KB_MODEL_DEPLOYMENT accordingly.")
        path, saved = None, {}
    else:
        subscription = _uuid("AZURE_OPENAI_SUBSCRIPTION")
    if stage == "track3-model":
        target = models.Target(
            str(subscription), _required("IQ_TRACK3_RESOURCE_GROUP"), _required("IQ_TRACK3_ACCOUNT"),
            "eastus", models.DEFAULT_MODEL, models.DEFAULT_VERSION, models.DEFAULT_CAPACITY,
        )
        if target.group.casefold() == os.environ.get("AZURE_RESOURCE_GROUP", "").strip().casefold():
            raise ValueError("The dedicated Track 3 stack needs a different group from the Track 4 stack.")
        path = ROOT / models.CONFIG_PATH
        if path.exists() and json.loads(path.read_bytes()) != target.configuration():
            raise ValueError("Track 3's existing local target differs; no configuration will be overwritten.")
        saved = {}
    elif stage == "track4-model":
        target = replace(
            _dedicated_target(subscription), group=_required("AZURE_RESOURCE_GROUP"),
            account=_required("AZURE_AI_ACCOUNT_NAME"),
        )
        path = None
        model = os.environ.get("AZURE_OPENAI_MODEL", "").strip()
        endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT", "").strip().rstrip("/")
        foundry_url = target.configuration()["endpoint"]
        allowed = {foundry_url, f"https://{target.account}.openai.azure.com"}
        if (model and model != target.model) or (endpoint and endpoint.removesuffix("/openai/v1") not in allowed):
            raise ValueError("The configured model or endpoint differs from the dedicated Track 4 target.")
        saved = {"AZURE_OPENAI_MODEL": target.model}
        if not endpoint:
            saved["AZURE_OPENAI_ENDPOINT"] = foundry_url
        if apply and any(key in original_env and not original_env[key].strip() for key in saved):
            raise ValueError("Unset empty process overrides for the generated Foundry settings before applying.")
    models.validate_request(target.account, target.group, target.location, target.model, target.version, target.capacity)
    if apply:
        identity = auth.require_search_identity() if stage == "search-model" else auth.require_separate_identity()
        target = replace(target, config_dir=identity.config_dir)
        if existing_only:
            identity.verify_cli(target.subscription)
            models.verify_account(target)
            models.verify_deployment(target)
        else:
            models.provision(target, identity)
        if path is not None:
            try:
                _write_private_json(path, target.configuration())
            except FileExistsError:
                if json.loads(path.read_bytes()) != target.configuration():
                    raise ValueError("Track 3's local target changed during setup; inspect the file before retrying.") from None
        elif saved:
            env_config.save_confirmed_defaults(saved, original_env)
    return {
        "target": target.configuration(), "location": target.location, "modelVersion": target.version,
        "sku": models.SKU, "capacity": target.capacity,
        "raiPolicyName": target.rai_policy,
    }


def _command(module, args):
    return [sys.executable, "-m", f"tools.{module}", *args]


def _confirm_setup(stage, tenant_key, explicit):
    tenant = str(_uuid(tenant_key))
    if explicit is not None:
        if explicit != tenant:
            raise ValueError(f"Pass --confirm-tenant with the exact canonical {tenant_key} UUID.")
    else:
        print(f"Apply {stage} in {tenant_key}={tenant}? [y/N] ", end="", file=sys.stderr, flush=True)
        try:
            answer = input().strip().casefold()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer not in {"y", "yes"}:
            raise ValueError("Setup was not confirmed; no resources were changed.")
    return tenant


def _setup(args, original_env):
    stage = args.stage
    tenant_key = ("IQ_M365_TENANT_ID" if stage in (*M365_STAGES, *WORKIQ_STAGES)
                  else "IQ_FABRIC_TENANT_ID" if stage == "fabric" and os.environ.get("IQ_FABRIC_TENANT_ID")
                  else "IQ_FABRIC_TENANT_ID" if stage in ("search-model", "search", "knowledge") and auth.search_uses_fabric()
                  else "IQ_AZURE_TENANT_ID")
    tenant = _confirm_setup(stage, tenant_key, args.confirm_tenant) if args.apply else None
    if stage == "fabric-capacity":
        target = provision_fabric_capacity.Target.from_environment()
        if args.apply:
            result = provision_fabric_capacity.provision(target, auth.require_fabric_identity(), original_env)
        elif args.check_existing:
            result = provision_fabric_capacity.provision(
                target, auth.require_fabric_identity(), original_env, check_only=True,
            )
        else:
            result = target.plan()
    elif stage == "fabric":
        result = _setup_fabric(args.apply, original_env)
    elif stage in ("track3-model", "track4-model", "search-model"):
        result = _setup_model(stage, args.apply, original_env)
    else:
        env = dict(original_env)
        if stage in M365_STAGES:
            module = M365_STAGES[stage]
            config = provision_m365.PUBLISH_CONFIG_PATH if stage == "m365-publish" else auth.TRACK2_CONFIG
            _m365_config(config)
            parameters = ["--config", str(config)]
            if stage == "m365-app":
                parameters += ["--full-demo"]
                if args.apply:
                    env["AZURE_CONFIG_DIR"] = str(_isolated_cache("IQ_M365_AZURE_CONFIG_DIR"))
            elif stage == "m365-consent":
                parameters += [
                    "--full-demo", "--admin-upn", _m365_admin_upn(),
                    "--azure-config-dir", str(_isolated_cache("IQ_M365_ADMIN_AZURE_CONFIG_DIR")),
                ]
            elif stage == "m365-targets":
                if args.existing_team_id:
                    parameters += ["--existing-team-id", args.existing_team_id]
            else:
                check_demo._check_track2()
            if args.interactive:
                parameters += ["--interactive"]
        elif stage == "workiq-user":
            module, parameters = "provision_workiq_user", []
            if tenant is not None:
                parameters += ["--confirm-user", args.confirm_user]
            if args.license_sku is not None:
                parameters += ["--license-sku", args.license_sku, "--usage-location", args.usage_location]
            if args.share_samples:
                parameters.append("--share-samples")
            else:
                env.pop("GRAPH_ACCESS_TOKEN", None)
        elif stage == "workiq-billing":
            module, parameters = "provision_workiq_billing", []
            env.pop("GRAPH_ACCESS_TOKEN", None)
            if tenant is not None:
                parameters += ["--confirm-user", args.confirm_user, "--ack-preview-and-billing"]
            if args.discover_ids:
                parameters += ["--discover-ids", args.discover_ids]
                for flag, name in (("--billing-group-name", args.billing_group_name),
                                   ("--billing-policy-name", args.billing_policy_name)):
                    if name is not None:
                        parameters += [flag, name]
        elif stage == "workiq-auth":
            module, parameters = "provision_workiq_auth", []
            for enabled, flag in (
                (args.ack_preview_and_billing, "--ack-preview-and-billing"),
                (args.check_existing, "--check-existing"),
                (args.enable_workiq, "--enable-workiq"),
            ):
                if enabled:
                    parameters.append(flag)
            if args.assign_billing_policy is not None:
                parameters += ["--assign-billing-policy", args.assign_billing_policy,
                               "--billing-group", args.billing_group]
        elif stage == "track4-agent":
            module, parameters = "provision_track4_agent", []
        else:
            target = search.Target.from_environment()
            search.require_dedicated_group(target.model_group)
            if stage == "search" and args.apply and any(
                name in original_env and not original_env[name].strip()
                for name in ("FOUNDRY_IQ_SEARCH_ENDPOINT", "IQ_SEARCH_PRINCIPAL_ID")
            ):
                raise ValueError("Unset empty process overrides for the generated Search settings before applying.")
            module, parameters = "provision_foundry_iq", ["--stage", stage]
        if tenant is not None:
            parameters += ["--apply", "--confirm-tenant", tenant]
        # Child provisioners must load .env themselves to distinguish blanks from process overrides.
        return subprocess.run(_command(module, parameters), cwd=ROOT, env=env, check=False).returncode
    print(json.dumps({"mode": "applied" if args.apply else "plan", "stage": stage, "result": result}, indent=2))
    return 0


def _prepare_m365(interactive):
    path = provision_m365.PUBLISH_CONFIG_PATH
    config = _m365_config(path) if path.exists() else None
    items = publish_m365._catalog()
    state = publish_m365._load_state()
    if config is not None:
        publish_m365._validate_config(config, items)
        if not verify_m365.receipt_failures(items, state["items"]):
            publish_m365._validate_state_context(config, state)
            return {"status": "reused"}, None
        publish_m365._validate_state_context(config, state)
        if any(
            state["items"].get(item["id"], {}).get("completed")
            and state["items"][item["id"]].get("source") != item["source"] for item in items
        ):
            raise ValueError("A completed publication receipt differs from the corpus; no content was published.")
    elif state["items"]:
        raise ValueError("Existing publication receipts require their original target file; no new targets were created.")

    check_demo._check_track2()
    scopes = publish_m365.REQUIRED_SCOPES | verify_m365.READ_SCOPES
    if config is None:
        target = provision_m365._validate_config(_m365_config(auth.TRACK2_CONFIG))
        scopes |= provision_m365.REQUIRED_SCOPES
    else:
        target = config
    token = m365_auth.publisher_token(target, scopes, interactive=interactive, existing_consent=True)
    profile = m365_auth.publisher_profile(target, token, scopes)
    if config is None:
        config = provision_m365._provision_with_lock(target, token)
        publish_m365._validate_config(config, items)
        try:
            _write_private_json(path, config)
        except FileExistsError:
            if _m365_config(path) != config:
                raise ValueError("The publisher target changed during setup; no content was published.") from None
    publisher = profile.get("mail") or profile["userPrincipalName"]
    publish_m365._publish_with_lock(config, items, token, publisher)
    return {"status": "applied"}, token


def _prepare_track(name, args, original_env):
    if name == "track2":
        return _prepare_m365(args.m365_interactive)
    if name == "track1":
        if not all(os.environ.get(key, "").strip() for key in FABRIC_KEYS):
            _setup_fabric(True, original_env)
            return {"status": "applied"}, None
    elif name == "track4":
        from tools import provision_track4_agent

        details = provision_track4_agent.prepare(auth.require_separate_identity(), original_env)
        return {"status": "applied", **details}, None
    elif name == "track3" and not (ROOT / models.CONFIG_PATH).is_file():
        _setup_model(f"{name}-model", True, original_env, existing_only=True)
    return {"status": "reused"}, None


def _live_stage(module, args, original_env):
    show_signin = (
        module in {"verify_m365", "run_track4_demo"}
        and (original_env.get(browser_auth.WIZARD_USER_SIGNIN) == "1" or "--interactive" in args)
        and sys.stdin.isatty()
    )
    streams = {"stdout": subprocess.PIPE} if show_signin else {"capture_output": True}
    process = subprocess.run(
        _command(module, args), cwd=ROOT, env=original_env, text=True, check=False, **streams,
    )
    try:
        result = json.loads(process.stdout)
    except json.JSONDecodeError:
        result = None
    if not isinstance(result, dict):
        return {"status": "blocked" if process.returncode else "failed", "exitCode": process.returncode,
                "error": (process.stderr or "").strip() or "Runner returned no JSON result; inspect the terminal."}
    status = result.get("status")
    if module == "verify_m365" and status != "blocked":
        passed = (
            result.get("publicationVerified") is True and result.get("graphSearchSmokePassed") is True
            and result.get("verificationPassed") is True
            and isinstance(result.get("teamsMicrosoftSearch"), dict)
            and result["teamsMicrosoftSearch"].get("status") == "succeeded"
        )
        status = "succeeded" if passed else "incomplete"
    if not isinstance(status, str) or status not in {"succeeded", "ready", "blocked", "incomplete", "failed"}:
        status = "failed"
    if process.returncode and status in {"succeeded", "ready"}:
        status = "failed"
    return {"status": status, "exitCode": process.returncode, "result": result}


def _verify(args, original_env, *, prepare=False, billing_token=None):
    original_env = sql_runtime.environment(original_env)
    if prepare:
        _uuid("IQ_AZURE_TENANT_ID")
        _uuid("IQ_M365_TENANT_ID")
    now = datetime.now(timezone.utc)
    directory = args.output_dir.resolve() / now.strftime("%Y%m%dT%H%M%S%fZ")
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    stages = {
        "track1": ("verify_fabric", []),
        "track2": ("verify_m365", ["--interactive"] if args.m365_interactive else []),
        "track3": ("run_track3_daily_briefing", ["--profile", "all", "--output-dir", str(directory / "track3")]),
        "track4": ("run_track4_demo", ["--output-dir", str(directory / "track4")]),
    }
    if not args.shared_foundry:
        config = args.track3_config.expanduser().resolve() if args.track3_config else ROOT / models.CONFIG_PATH
        stages["track3"][1].extend(["--provisioned-config", str(config)])
    native_workiq = args.include_native_workiq
    if args.interactive and native_workiq:
        stages["track4"][1].append("--interactive")
    billing_report = None
    summary, preparation = {}, {}
    for name, (module, parameters) in stages.items():
        stage_env = {key: value for key, value in original_env.items()
                     if name == "track2" or key not in {"GRAPH_ACCESS_TOKEN", "GRAPH_M365_QUERY_ACCESS_TOKEN"}}
        if name == "track4" and prepare and args.apply_workiq_billing:
            print("Applying reviewed Work IQ billing...", file=sys.stderr, flush=True)
            billing_env = dict(stage_env)
            if billing_token is not None:
                billing_env[provision_workiq_auth.ADMIN_TOKEN] = billing_token
            try:
                billing_result = _live_stage("provision_workiq_billing", [
                    "--apply", "--confirm-tenant", args.confirm_tenant, "--confirm-user", args.confirm_user,
                    "--ack-preview-and-billing",
                ], billing_env)
            except OSError as error:
                billing_result = {"status": "blocked", "error": str(error)}
            report = directory / "workiq-billing.json"
            _write_private_json(report, billing_result)
            billing_report = {"status": billing_result["status"], "report": str(report)}
            native_workiq = billing_result["status"] == "ready"
        if name == "track4" and not native_workiq:
            parameters.append("--preflight-only")
        if prepare and (name != "track4" or native_workiq):
            print(f"Preparing {name} with existing access...", file=sys.stderr, flush=True)
            try:
                preparation[name], token = _prepare_track(name, args, original_env)
            except (OSError, ValueError, KeyError, RuntimeError) as error:
                preparation[name] = {"status": "blocked", "error": str(error)}
            else:
                if token:
                    stage_env = dict(stage_env, GRAPH_ACCESS_TOKEN=token)
                    parameters.append("--wait-for-index")
        print(f"Verifying {name}...", file=sys.stderr, flush=True)
        try:
            if name == "track2":
                _m365_config(provision_m365.PUBLISH_CONFIG_PATH)
            result = _live_stage(module, parameters, stage_env)
            if name == "track4" and result.get("acceptanceEligible") is False:
                result = result | {"status": "blocked", "error": "Legacy direct Track 4 diagnostics are not whole-demo acceptance."}
        except (OSError, ValueError) as error:
            result = {"status": "blocked", "error": str(error)}
        report = directory / f"{name}.json"
        _write_private_json(report, result)
        summary[name] = {"status": result["status"], "report": str(report)}
    passed = native_workiq and all(row["status"] == "succeeded" for row in summary.values())
    if prepare:
        passed = passed and all(row["status"] in {"applied", "reused"} for row in preparation.values())
    status = "succeeded" if passed else "incomplete"
    result = {"mode": "live", "status": status, "tracks": summary,
              "track4Mode": "live" if native_workiq else "preflight-only",
              "startedAt": now.isoformat(timespec="seconds"), "humanReviewRequired": True}
    if prepare:
        result["setup"] = preparation
    if billing_report is not None:
        result["workiqBilling"] = billing_report
    report = directory / "verification.json"
    _write_private_json(report, result)
    public_result = result | {"report": str(report)}
    if prepare:
        public_result["setup"] = {name: {"status": row["status"]} for name, row in preparation.items()}
    print(json.dumps(public_result, indent=2))
    return 0 if status == "succeeded" else 1


def _setup_stage(value):
    if value == "STAGE":
        raise argparse.ArgumentTypeError(
            "STAGE is a placeholder. Choose a stage by name, for example: "
            "python3 -m tools.run_demo setup fabric. "
            "List stages with: python3 -m tools.run_demo setup --help"
        )
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("check", help="Validate the local package without service calls.")
    login = actions.add_parser(
        "login", help="Sign in to the configured demo tenant with a dedicated Azure CLI cache.",
        description="Sign in with the .env settings. For a first separate Fabric login, use tools.demo_environment login-fabric.",
    )
    login.add_argument("profile", choices=(*LOGIN_PROFILES, "all", "apps"))
    login.add_argument("--app", choices=APP_PROFILES, action="append",
                       help="With login apps, prepare only the selected app session(s).")
    login.add_argument("--silent", action="store_true",
                       help="With login apps, verify cached app sessions without opening any browser.")
    setup = actions.add_parser("setup", help="Plan or apply one explicitly selected setup stage.")
    setup.add_argument("stage", choices=STAGES, type=_setup_stage)
    setup.add_argument("--apply", action="store_true", help="Apply the selected stage after tenant confirmation.")
    setup.add_argument("--confirm-tenant", help="Exact tenant UUID for unattended apply; otherwise confirm in the terminal.")
    setup.add_argument("--interactive", action="store_true", help="Use MSAL in m365-targets or m365-publish.")
    setup.add_argument("--existing-team-id", help="Reviewed existing Team UUID (m365-targets only).")
    setup.add_argument("--ack-preview-and-billing", action="store_true", help="Acknowledge risks for workiq-billing or workiq-auth.")
    setup.add_argument("--check-existing", action="store_true",
                       help="Read existing Work IQ readiness or Azure F2 availability without changes.")
    setup.add_argument("--enable-workiq", action="store_true", help="Opt in to activation after verified billing (workiq-auth apply only).")
    setup.add_argument("--assign-billing-policy", metavar="POLICY_ID", help="Approved existing Work IQ policy (workiq-auth apply only).")
    setup.add_argument("--billing-group", metavar="GROUP_ID", help="Approved existing security group with only the query user.")
    setup.add_argument("--confirm-user", help="Exact query user UPN for workiq-user or workiq-billing apply.")
    setup.add_argument("--share-samples", action="store_true", help="Check or apply five file read grants (workiq-user only).")
    setup.add_argument("--license-sku", help="Approved existing SharePoint SKU ID (workiq-user apply only).")
    setup.add_argument("--usage-location", help="Approved two-letter usage location (workiq-user apply only).")
    provision_workiq_billing.add_discovery_args(setup)
    verify = actions.add_parser("verify", help="Verify the configured services; never provision or publish.")
    verify.add_argument(
        "--interactive", action="store_true",
        help="Allow one preapproved publisher/Work IQ account-selection or MFA recovery; never grant consent.",
    )
    verify.add_argument(
        "--m365-sso", "--m365-interactive", dest="m365_interactive", action="store_true",
        help="Use the publisher's existing browser session instead of GRAPH_ACCESS_TOKEN; no consent prompt.",
    )
    verify.add_argument(
        "--include-native-workiq", action="store_true",
        help="Run all Track 4 scenarios using existing Work IQ Preview consent and browser SSO.",
    )
    verify.add_argument("--workiq-live", dest="include_native_workiq", action="store_true", help=argparse.SUPPRESS)
    track3 = verify.add_mutually_exclusive_group()
    track3.add_argument("--track3-config", type=Path, help=f"Dedicated Track 3 target (default: {models.CONFIG_PATH}).")
    track3.add_argument("--shared-foundry", action="store_true", help="Explicitly use the .env Foundry deployment for Track 3.")
    verify.add_argument("--output-dir", type=Path, default=ROOT / "outputs/verification")
    run = actions.add_parser("run", help="Prepare and verify all tracks after sign-in, using existing approvals only.")
    run.add_argument("--apply", action="store_true", required=True, help="Apply to the reviewed targets in .env and the local Track 2 config without confirmation prompts.")
    run.add_argument(
        "--interactive", action="store_true",
        help="Allow one preapproved publisher/Work IQ account-selection or MFA recovery; never grant consent.",
    )
    run.add_argument(
        "--m365-sso", "--m365-interactive", dest="m365_interactive", action="store_true",
        help="Use the publisher's existing browser session instead of GRAPH_ACCESS_TOKEN; no consent prompt.",
    )
    run.add_argument("--apply-workiq-billing", action="store_true", help="Opt in to applying reviewed Work IQ billing before Track 4.")
    run.add_argument("--confirm-tenant", help="Exact isolated M365 tenant UUID for --apply-workiq-billing.")
    run.add_argument("--confirm-user", help="Exact pinned Work IQ user UPN for --apply-workiq-billing.")
    run.add_argument("--ack-preview-and-billing", action="store_true", help="Acknowledge Work IQ billing charges for --apply-workiq-billing.")
    run.add_argument("--output-dir", type=Path, default=ROOT / "outputs/verification")
    run.set_defaults(include_native_workiq=True, shared_foundry=False, track3_config=None)
    args = parser.parse_args(argv)
    if args.action == "login" and (args.app or args.silent) and args.profile != "apps":
        login.error("--app and --silent require login apps.")
    if args.action in ("verify", "run") and args.interactive:
        args.m365_interactive = True
    if args.action == "setup":
        provision_workiq_billing.validate_discovery_args(setup, args)
        if args.confirm_tenant is not None and not args.apply:
            setup.error("--confirm-tenant requires --apply.")
        if args.apply and args.confirm_tenant is None and not sys.stdin.isatty():
            setup.error("Non-interactive --apply requires --confirm-tenant with the exact tenant UUID.")
        if args.interactive and args.stage not in ("m365-targets", "m365-publish"):
            setup.error("--interactive is only for m365-targets and m365-publish.")
        if args.existing_team_id and args.stage != "m365-targets":
            setup.error("--existing-team-id is only for m365-targets.")
        if args.ack_preview_and_billing and not (args.stage == "workiq-auth" or (args.stage == "workiq-billing" and args.apply)):
            setup.error("--ack-preview-and-billing is only for workiq-auth or workiq-billing --apply.")
        if args.check_existing and (args.stage not in ("workiq-auth", "fabric-capacity") or args.apply
                                    or args.ack_preview_and_billing):
            setup.error("--check-existing is only for read-only workiq-auth or fabric-capacity.")
        if (args.assign_billing_policy is None) != (args.billing_group is None):
            setup.error("--assign-billing-policy and --billing-group must be provided together.")
        if (args.enable_workiq or args.assign_billing_policy is not None) and not (
            args.stage == "workiq-auth" and args.apply and args.ack_preview_and_billing
        ):
            setup.error("Work IQ activation or assignment requires workiq-auth --apply --ack-preview-and-billing.")
        if (args.license_sku is None) != (args.usage_location is None):
            setup.error("--license-sku and --usage-location must be provided together.")
        if args.share_samples and args.stage != "workiq-user":
            setup.error("--share-samples is only for workiq-user.")
        if args.license_sku is not None and (args.stage != "workiq-user" or not args.apply):
            setup.error("Licensing requires workiq-user --apply.")
        if args.confirm_user is not None and not (args.stage in ("workiq-user", "workiq-billing") and args.apply):
            setup.error("--confirm-user requires workiq-user or workiq-billing --apply.")
        if args.stage == "workiq-user" and args.apply and not args.confirm_user:
            setup.error("workiq-user apply requires --confirm-user with the exact query user UPN.")
        if args.stage == "workiq-billing" and args.apply and not (
            args.confirm_tenant and args.confirm_user and args.ack_preview_and_billing
        ):
            setup.error("workiq-billing apply requires --confirm-tenant, --confirm-user, and --ack-preview-and-billing.")
    elif args.action == "run":
        if args.apply_workiq_billing and not (args.confirm_tenant and args.confirm_user and args.ack_preview_and_billing):
            run.error("--apply-workiq-billing requires --confirm-tenant, --confirm-user, and --ack-preview-and-billing.")
        if not args.apply_workiq_billing and (args.confirm_tenant or args.confirm_user or args.ack_preview_and_billing):
            run.error("Work IQ billing confirmations require --apply-workiq-billing.")
    try:
        workiq_token = os.environ.pop(provision_workiq_auth.ADMIN_TOKEN, None)
        if args.action == "check":
            print(json.dumps(check_demo.check(), ensure_ascii=False, indent=2))
            return 0
        original_env = dict(os.environ)
        if workiq_token is not None and args.action == "setup" and args.stage in WORKIQ_STAGES:
            original_env[provision_workiq_auth.ADMIN_TOKEN] = workiq_token
        env_config.load_env()
        auth.validate_topology()
        if args.action == "login":
            if args.profile == "apps":
                result = _login_apps(tuple(args.app) if args.app else APP_PROFILES, interactive=not args.silent)
                print(json.dumps(result, indent=2))
                return 0 if result["status"] == "ready" else 2
            return _login_all(original_env) if args.profile == "all" else _login(args.profile, original_env)
        if args.action == "setup":
            return _setup(args, original_env)
        billing_token = None
        if args.action == "run" and args.apply_workiq_billing:
            _confirm_setup("workiq-billing", "IQ_M365_TENANT_ID", args.confirm_tenant)
            if args.confirm_user.casefold() != _required("IQ_WORKIQ_ACCOUNT").casefold():
                raise ValueError("Pass --confirm-user with the pinned IQ_WORKIQ_ACCOUNT UPN.")
            billing_token = workiq_token
        return _verify(args, original_env, prepare=args.action == "run", billing_token=billing_token)
    except (ValueError, KeyError, OSError, SyntaxError, RuntimeError, BadZipFile, ParseError, sqlite3.Error) as error:
        print(f"Demo {args.action} failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
