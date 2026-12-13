"""Review or safely migrate local deployment bindings to one administrator tenant."""

import argparse
import hashlib
import json
import os
import re
import sys
from contextlib import nullcontext
from pathlib import Path
from uuid import UUID, uuid4

from tools import azure_demo_auth as auth, demo_environment, env_config, live_demo, provision_fabric_capacity, run_demo


def settings(values, *, subscription, admin, query, name="iq-demo", location="eastus"):
    tenant = str(UUID(values["IQ_M365_TENANT_ID"]))
    subscription = str(UUID(subscription))
    admin, query = admin.strip().casefold(), query.strip().casefold()
    if any(not re.fullmatch(r"[^@\s]+@[^@\s]+", account) for account in (admin, query)):
        raise ValueError("Pin valid administrator and query-user sign-in UPNs.")
    if query == admin:
        raise ValueError("The functional user must differ from the administrator.")
    if (values.get("IQ_M365_ACCOUNT", "").casefold() != admin
            or values.get("IQ_M365_ADMIN_ACCOUNT", "").casefold() != admin):
        raise ValueError("This migration preserves the existing administrator/publisher; reconcile different M365 identities separately.")
    if values.get("IQ_WORKIQ_ACCOUNT", "").casefold() != query or not values.get("IQ_WORKIQ_USER_OID"):
        raise ValueError("Pin the existing query user's verified UPN/object ID first; this migration never creates another user.")
    UUID(values["IQ_WORKIQ_USER_OID"])
    if not re.fullmatch(r"[a-z][a-z0-9-]{2,30}", name) or location != "eastus":
        raise ValueError("Use a lowercase environment name of 3-31 characters and the verified eastus recipe.")
    for key in ("IQ_WORKIQ_BILLING_CREATE_ID", "IQ_WORKIQ_BILLING_LINK_ID",
                "IQ_WORKIQ_BILLING_GROUP_CREATE_ID", provision_fabric_capacity.PENDING):
        if values.get(key):
            raise ValueError(f"Reconcile pending {key} before changing the deployment topology.")
    suffix = hashlib.sha256(f"{tenant}\n{subscription}\n{name}\nsingle-tenant".encode()).hexdigest()[:10]
    azure_cache = values.get("AZURE_CONFIG_DIR", "")
    if not azure_cache or values.get("IQ_AZURE_ACCOUNT", "").casefold() != admin or (
        values.get("IQ_AZURE_TENANT_ID") != tenant
    ):
        raise ValueError("A verified administrator Azure profile in the M365 tenant is required before migration.")
    session_root = Path.home() / ".cache/microsoft-iq-demo" / ("single-" + suffix)
    desired = {
        "IQ_DEPLOYMENT_MODE": "single-tenant",
        "IQ_AZURE_TENANT_ID": tenant, "IQ_AZURE_ACCOUNT": admin,
        "IQ_FABRIC_TENANT_ID": tenant, "IQ_FABRIC_ACCOUNT": admin,
        "IQ_FABRIC_AZURE_CONFIG_DIR": azure_cache,
        "IQ_M365_ADMIN_AZURE_CONFIG_DIR": azure_cache, "IQ_M365_AZURE_CONFIG_DIR": azure_cache,
        "IQ_WORKIQ_ADMIN_ACCOUNT": admin, "IQ_WORKIQ_AZURE_CONFIG_DIR": azure_cache,
        "IQ_MSAL_CACHE_DIR": str(session_root / "msal"),
        "IQ_SEARCH_USE_FABRIC_IDENTITY": "false", "AZURE_OPENAI_SUBSCRIPTION": subscription,
        "IQ_SEARCH_SUBSCRIPTION": subscription, "IQ_KB_MODEL_SUBSCRIPTION": subscription,
        "IQ_FABRIC_SUBSCRIPTION": subscription,
        "IQ_FABRIC_RESOURCE_GROUP": f"rg-{name}-fabric", "IQ_FABRIC_CAPACITY_NAME": "iqfabric" + suffix,
        "IQ_FABRIC_LOCATION": location, "IQ_FABRIC_WORKSPACE_NAME": f"IQ Demo {suffix}",
        "IQ_SEARCH_NAME": "iq-search-" + suffix, "IQ_SEARCH_LOCATION": location,
        "IQ_SEARCH_RESOURCE_GROUP": f"rg-{name}-search-a",
        "IQ_KB_MODEL_RESOURCE_GROUP": values.get("IQ_TRACK3_RESOURCE_GROUP", ""),
        "IQ_KB_MODEL_ACCOUNT": values.get("IQ_TRACK3_ACCOUNT", ""),
        "IQ_WORKIQ_FEDERATED_NAME": "search-a-" + suffix,
        "FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE": f"{name}-unified-kb",
        "FOUNDRY_IQ_WEB_SOURCE": f"{name}-web",
        "FOUNDRY_IQ_ONTOLOGY_SOURCE": values.get("FOUNDRY_IQ_ONTOLOGY_SOURCE", "").strip() or f"{name}-ontology",
        "FOUNDRY_IQ_WORKIQ_SOURCE": values.get("FOUNDRY_IQ_WORKIQ_SOURCE", "").strip() or f"{name}-workiq",
        provision_fabric_capacity.PENDING: "",
        "IQ_WORKIQ_BILLING_CREATE_ID": "", "IQ_WORKIQ_BILLING_LINK_ID": "", "IQ_WORKIQ_BILLING_GROUP_CREATE_ID": "",
    }
    if not all(desired[key] for key in ("IQ_KB_MODEL_RESOURCE_GROUP", "IQ_KB_MODEL_ACCOUNT")):
        raise ValueError("Pin the A Track 3 model account/group to reuse for knowledge planning.")
    if not values.get("IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR"):
        desired["IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR"] = str(session_root / "query")
    if values.get("IQ_DEPLOYMENT_MODE") == "single-tenant":
        if any(values.get(key, "") != value for key, value in desired.items()):
            raise ValueError("A different single-tenant target is already configured; review it instead of resetting deployed IDs.")
        return {}
    desired.update({key: "" for key in (
        "FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID", "FABRIC_ONTOLOGY_ID", "FABRIC_GRAPH_MODEL_ID",
        "FABRIC_SQL_SERVER", "FABRIC_SQL_DATABASE", "IQ_FABRIC_CAPACITY_ID",
        "FOUNDRY_IQ_SEARCH_ENDPOINT", "IQ_SEARCH_PRINCIPAL_ID", "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID",
    )})
    auth.validate_topology(values | desired)
    for key in auth.CACHE_PROFILES:
        path = (values | desired).get(key)
        if path:
            run_demo._isolated_cache(key, values | desired)
    return desired


def migrate(values, desired, original, *, confirm_tenant, backup_root, journal=None):
    tenant = values["IQ_M365_TENANT_ID"]
    if confirm_tenant != tenant:
        raise ValueError("Local migration requires the exact --confirm-tenant UUID.")
    if not desired:
        return {"status": "unchanged", "cloudChanges": False}
    if env_config.CONFIG_KEYS.intersection(original):
        raise ValueError("Unset demo process overrides before migration; .env must be the authoritative reviewed configuration.")
    if desired.get("AZURE_OPENAI_SUBSCRIPTION") != values.get("AZURE_OPENAI_SUBSCRIPTION"):
        raise ValueError("This migration preserves existing A model/billing resources; select the already approved A subscription.")
    auth.validate_topology(values | desired)
    identity = auth.AzureDemoIdentity(tenant, desired["IQ_AZURE_ACCOUNT"], desired["IQ_M365_ADMIN_AZURE_CONFIG_DIR"])
    identity.token(resource="https://management.azure.com/", subscription=desired["AZURE_OPENAI_SUBSCRIPTION"])
    backup_root = backup_root.expanduser().resolve()
    if backup_root.is_relative_to(auth.ROOT.resolve()):
        raise ValueError("Store migration backups outside the checkout.")
    backup = backup_root / ("before-single-tenant-" + uuid4().hex + ".json")
    from wizard.state import Journal

    if journal is not None:
        if not journal.locked or journal.directory.resolve() != (auth.ROOT / "wizard/.state").resolve():
            raise ValueError("Integrated migration requires this checkout's already locked wizard journal.")
        wizard_lock = nullcontext()
    else:
        journal = Journal(auth.ROOT / "wizard/.state")
        wizard_lock = journal.lock()
    with wizard_lock, provision_fabric_capacity.configuration_lock(), demo_environment._state_lock():
        if journal.load() and journal.data.get("workspaceRequest"):
            raise ValueError("Reconcile the wizard's pending workspace creation before migration.")
        current = {}
        env_config.load_env(environ=current)
        if current != values:
            raise ValueError("Configuration changed during migration review; no settings were replaced.")
        files = {}
        for name in (*demo_environment.STATE_FILES, "wizard/.state/progress.json"):
            path = auth.ROOT / name
            if path.is_symlink():
                raise ValueError("Migration snapshots must not follow symbolic links.")
            if path.exists():
                text = path.read_text(encoding="utf-8")
                if name in demo_environment.STATE_FILES:
                    demo_environment._validate_content(name, text)
                files[name] = {"content": text, "sha256": hashlib.sha256(text.encode()).hexdigest()}
        demo_environment._private_write(
            backup, json.dumps({
                "format": "single-tenant-migration-v1", "files": files, "credentialsIncluded": False,
            }, indent=2) + "\n",
        )
        updated = values | desired
        env_config.write_env_defaults(
            updated, environ=original, fill_empty=True, match_existing=values,
            replace_existing={key: values.get(key, "") for key in updated},
        )
    saved = {}
    env_config.load_env(environ=saved)
    if any(saved.get(key) != value for key, value in desired.items()):
        raise ValueError("Migration bindings are unconfirmed; preserve the backup and inspect .env.")
    return {
        "status": "configured", "cloudChanges": False, "backup": str(backup),
        "next": ["python3 -m tools.run_demo login all",
                 "python3 -m wizard.backup --resume" if journal.path.exists() else "python3 -m wizard.backup"],
        "warning": "Old B resources, app credentials, publications and wizard receipts are preserved. "
                   "Re-review changed wizard configuration before deploying; the backup is not live proof.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subscription", required=True)
    parser.add_argument("--admin-upn", required=True)
    parser.add_argument("--query-upn", required=True)
    parser.add_argument("--name", default="iq-demo")
    parser.add_argument("--location", default="eastus")
    parser.add_argument("--apply", action="store_true", help="Back up and change only local bindings; never deploy or delete resources.")
    parser.add_argument("--confirm-tenant")
    parser.add_argument("--backup-root", type=Path, default=Path.home() / ".cache/microsoft-iq-demo/backups")
    args = parser.parse_args(argv)
    original, values = dict(os.environ), {}
    try:
        env_config.load_env(environ=values)
        desired = settings(
            values, subscription=args.subscription, admin=args.admin_upn, query=args.query_upn,
            name=args.name, location=args.location,
        )
        if args.apply:
            result = migrate(values, desired, original, confirm_tenant=args.confirm_tenant, backup_root=args.backup_root)
        else:
            result = {"status": "plan", "cloudChanges": False, "changes": {
                key: {"before": values.get(key, ""), "after": value}
                for key, value in desired.items() if values.get(key, "") != value
            }, "preserved": ["M365 publications", "A model resources", "old B resources", "wizard receipts"]}
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, KeyError, OSError, live_demo.LiveServiceError) as error:
        print(f"Single-tenant migration blocked: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
