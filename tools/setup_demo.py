"""Plan or execute the four-track setup with explicit account and cost confirmations."""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from tools import azure_demo_auth as auth, demo_environment, env_config, provision_fabric_capacity, provision_m365, run_demo
from tools import workiq_billing as billing

ROOT = run_demo.ROOT
STEPS = (
    "azure-providers", "authentication", "fabric-capacity", "fabric", "m365-app", "m365-consent",
    "m365-session", "m365-targets", "m365-publish",
    "track3-model", "track4-model", "search-model", "search", "workiq-user", "workiq-billing",
    "workiq-auth", "workiq-session", "knowledge", "track4-agent", "query-session", "verify",
)
SESSION_STAGES = {
    "m365-session": "publisher", "workiq-session": "workiq", "query-session": "query",
}


def provider_targets(values):
    context = demo_environment._context(values)
    azure = auth.AzureDemoIdentity(
        context["IQ_AZURE_TENANT_ID"], context["IQ_AZURE_ACCOUNT"],
        str(run_demo._isolated_cache("AZURE_CONFIG_DIR", values)),
    )
    split = auth.search_uses_fabric(values)
    search = auth.fabric_identity(values=values) if split else azure
    targets = {}

    def add(identity, subscription, *namespaces):
        key = (identity, str(UUID(subscription)))
        selected = targets.setdefault(key, [])
        selected.extend(namespace for namespace in namespaces if namespace not in selected)

    add(azure, values.get("AZURE_OPENAI_SUBSCRIPTION", ""), "Microsoft.CognitiveServices", "Microsoft.Quota")
    if provision_fabric_capacity.configured(values):
        add(azure, values.get("IQ_FABRIC_SUBSCRIPTION", ""), "Microsoft.Fabric")
    subscription = auth.search_subscription(values)
    add(search, subscription, "Microsoft.Search")
    add(search, values.get("IQ_KB_MODEL_SUBSCRIPTION", "").strip() or subscription,
        "Microsoft.CognitiveServices", "Microsoft.Quota")
    if (not billing.reuses_effective_policy(values)
            and (subscription := values.get("IQ_WORKIQ_BILLING_SUBSCRIPTION_ID", "").strip())):
        admin = values.get("IQ_WORKIQ_ADMIN_ACCOUNT", "").strip() or context["IQ_M365_ADMIN_ACCOUNT"]
        cache = values.get("IQ_WORKIQ_AZURE_CONFIG_DIR", "").strip() or str(
            run_demo._cache_path("IQ_M365_ADMIN_AZURE_CONFIG_DIR", values)
        )
        cache = run_demo.provision_workiq_auth._admin_cli_env(cache, values)["AZURE_CONFIG_DIR"]
        add(auth.AzureDemoIdentity(context["IQ_M365_TENANT_ID"], admin.casefold(), cache),
            subscription, "Microsoft.PowerPlatform")
    return targets


def azure_prerequisites(args, values):
    context = demo_environment._context(values)
    targets = provider_targets(values)
    if args.apply:
        if args.confirm_azure_tenant != context["IQ_AZURE_TENANT_ID"]:
            raise ValueError("Provider apply requires the exact --confirm-azure-tenant.")
        if auth.search_uses_fabric(values) and args.confirm_search_tenant != context["IQ_FABRIC_TENANT_ID"]:
            raise ValueError("Provider apply requires the exact --confirm-search-tenant.")
        if (not billing.reuses_effective_policy(values) and values.get("IQ_WORKIQ_BILLING_SUBSCRIPTION_ID")
                and args.confirm_m365_tenant != context["IQ_M365_TENANT_ID"]):
            raise ValueError("Billing provider apply requires the exact --confirm-m365-tenant.")
    for identity, subscription in targets:
        profile = identity.cli("account", "show", "--subscription", subscription)
        identity.verify_profile(profile, subscription)
        if str(profile.get("id", "")).casefold() != subscription:
            raise ValueError("The provider target differs from the approved subscription.")
    rows, changed = [], False
    for (identity, subscription), namespaces in targets.items():
        for namespace in namespaces:
            command = ("--namespace", namespace, "--subscription", subscription)
            state = identity.cli("provider", "show", *command, "--query", "registrationState")
            if state not in ("Registered", "Registering", "NotRegistered", "Unregistered", "Unregistering"):
                raise ValueError(f"{namespace} returned an unknown registration state.")
            if args.apply and args.register_providers and state != "Registered":
                if state == "Unregistering":
                    raise ValueError(f"{namespace} is unregistering; resolve that operation before retrying.")
                if state != "Registering":
                    identity.cli("provider", "register", *command, expect_json=False)
                    changed = True
                deadline = time.monotonic() + 300
                while state != "Registered":
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise ValueError(f"{namespace} is not Registered yet; rerun --azure-prereqs before deploying.")
                    time.sleep(min(5, remaining))
                    state = identity.cli("provider", "show", *command, "--query", "registrationState")
                    if state not in ("Registering", "Registered"):
                        raise ValueError(f"{namespace} registration did not complete (state={state}).")
            rows.append({"tenant": identity.tenant, "subscription": subscription,
                         "namespace": namespace, "registrationState": state})
    ready = all(row["registrationState"] == "Registered" for row in rows)
    return {
        "mode": "azure-prerequisites", "status": "ready" if ready else "blocked",
        "providers": rows, "cloudChanges": changed, "modelQuota": "not-checked",
        "nextStep": ("Model stages check the exact model/version/SKU/capacity before creating resources. "
                     "Provider registration does not grant quota or approve deployment costs."
                     if ready else "Review targets, then use --apply --register-providers with exact tenant confirmations."),
    }


def _save_report(path, report):
    temporary = path.with_suffix(".tmp")
    run_demo._write_private_json(temporary, report)
    os.replace(temporary, path)


def plan(args, values):
    context = demo_environment._context(values)
    reuse_billing = billing.reuses_effective_policy(values)
    if reuse_billing:
        billing.validate_reuse_settings(values)
        if args.create_billing_group:
            raise ValueError("Existing-effective billing cannot create a billing group.")
    split = auth.search_uses_fabric(values)
    if values.get("IQ_SEARCH_LOCATION", "eastus") not in ("", "eastus"):
        raise ValueError("The current setup recipe supports eastus only; other regions need capability verification.")
    query_user = values.get("IQ_WORKIQ_ACCOUNT", "").strip()
    unified = values.get("FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE", "").strip()
    required = (
        "AZURE_OPENAI_SUBSCRIPTION", "IQ_KB_MODEL_DEPLOYMENT",
        "IQ_WORKIQ_PROVISIONING_CLIENT_ID", "IQ_WORKIQ_ACCOUNT",
    )
    missing = [key for key in required if not values.get(key, "").strip()]
    transport = values.get("FOUNDRY_MCP_TRANSPORT", "").strip() or "native"
    if transport not in {"native", "adapter"}:
        raise ValueError("FOUNDRY_MCP_TRANSPORT must be native or the explicit adapter alternative.")
    if transport == "adapter":
        missing += [key for key in ("FOUNDRY_PROJECT_ENDPOINT", "FOUNDRY_PROJECT_RESOURCE_ID", "FOUNDRY_MCP_ENDPOINT")
                    if not values.get(key, "").strip()]
    if unified:
        source_keys = ("FOUNDRY_IQ_ONTOLOGY_SOURCE", "FOUNDRY_IQ_WORKIQ_SOURCE", "FOUNDRY_IQ_WEB_SOURCE")
        source_names = [values.get(key, "").strip() for key in source_keys]
        missing += [key for key, value in zip(source_keys, source_names) if not value]
        if any(value and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}", value)
               for value in [unified, *source_names]):
            raise ValueError("Unified KB and knowledge source names must be valid lowercase Search resource names.")
        if len([value for value in source_names if value]) != len({value for value in source_names if value}):
            raise ValueError("Unified Work/Fabric/Web knowledge sources must have distinct names.")
        if unified in {values.get("FOUNDRY_IQ_KNOWLEDGE_BASE"), values.get("FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE")}:
            raise ValueError("Choose a new unified KB name; existing dedicated bases are preserved.")
        if context["IQ_M365_TENANT_ID"] != context["IQ_AZURE_TENANT_ID"] or (
            context.get("IQ_FABRIC_TENANT_ID", context["IQ_AZURE_TENANT_ID"]) != context["IQ_M365_TENANT_ID"]
        ):
            raise ValueError("Unified knowledge must use the same Fabric/Search/M365 tenant before any deployment.")
    managed_fabric = provision_fabric_capacity.configured(values)
    fabric_target = None
    if managed_fabric:
        fabric_missing = [key for key in (
            "IQ_FABRIC_SUBSCRIPTION", "IQ_FABRIC_RESOURCE_GROUP", "IQ_FABRIC_LOCATION", "IQ_FABRIC_WORKSPACE_NAME",
        ) if not values.get(key, "").strip()]
        missing += fabric_missing
        if not fabric_missing:
            fabric_target = provision_fabric_capacity.Target.from_environment(values).plan(values)
    elif not values.get("FABRIC_WORKSPACE_ID", "").strip():
        missing.append("FABRIC_WORKSPACE_ID")
    if split:
        missing += [key for key in ("IQ_SEARCH_SUBSCRIPTION", "IQ_KB_MODEL_RESOURCE_GROUP", "IQ_KB_MODEL_ACCOUNT")
                    if not values.get(key, "").strip()]
    if not reuse_billing and not values.get("IQ_WORKIQ_BILLING_GROUP_ID") and not args.create_billing_group:
        missing.append("IQ_WORKIQ_BILLING_GROUP_ID (or --create-billing-group NAME)")
    if not reuse_billing and not values.get("IQ_WORKIQ_BILLING_POLICY_ID", "").strip():
        missing += [key for key in run_demo.provision_workiq_billing.COORDINATES if not values.get(key, "").strip()]
    steps = []
    stages = list(STEPS)
    if auth.single_tenant(values):
        early = ["m365-app", "m365-consent", "m365-session"]
        stages = [step for step in stages if step not in early]
        stages[stages.index("fabric-capacity"):stages.index("fabric-capacity")] = early
    else:
        stages = [step for step in stages if step not in SESSION_STAGES and step != "authentication"]
    for step in stages:
        if step == "fabric-capacity" and not managed_fabric:
            continue
        if step == "search-model" and not split:
            continue
        if step == "authentication":
            module, parameters = "tools.run_demo", ["login", "all"]
        elif step in SESSION_STAGES:
            module, parameters = "tools.run_demo", ["login", "apps", "--app", SESSION_STAGES[step]]
        elif step == "azure-providers":
            module = "tools.setup_demo"
            parameters = ["--azure-prereqs", "--apply", "--confirm-azure-tenant", context["IQ_AZURE_TENANT_ID"],
                          "--confirm-m365-tenant", context["IQ_M365_TENANT_ID"]]
            if split:
                parameters += ["--confirm-search-tenant", context["IQ_FABRIC_TENANT_ID"]]
            if getattr(args, "register_providers", False):
                parameters.append("--register-providers")
        elif step == "verify":
            signin = "--interactive" if getattr(args, "prepare_m365", False) else "--m365-sso"
            module, parameters = "tools.run_demo", ["verify", signin, "--include-native-workiq"]
        elif step == "workiq-auth":
            module = "tools.provision_workiq_auth"
            parameters = ["--apply", "--confirm-tenant", context["IQ_M365_TENANT_ID"], "--ack-preview-and-billing"]
            if args.enable_workiq:
                parameters.append("--enable-workiq")
            if args.grant_workiq_consent:
                parameters += [
                    "--grant-admin-consent", "--confirm-admin-consent-tenant", context["IQ_M365_TENANT_ID"],
                    "--grant-user-consent", "--confirm-user", query_user,
                ]
        elif step == "workiq-billing":
            module = "tools.provision_workiq_billing"
            parameters = [] if reuse_billing else [
                "--apply", "--confirm-tenant", context["IQ_M365_TENANT_ID"],
                "--confirm-user", query_user, "--ack-preview-and-billing",
            ]
            if args.create_billing_group:
                parameters += ["--create-group-name", args.create_billing_group]
            if not reuse_billing and not values.get("IQ_WORKIQ_BILLING_POLICY_ID"):
                parameters.append("--create-resource-group")
        else:
            module = "tools.run_demo"
            tenant = (context["IQ_M365_TENANT_ID"] if step.startswith(("m365-", "workiq-"))
                      else context["IQ_FABRIC_TENANT_ID"] if split and step in ("search-model", "search", "knowledge")
                      else context.get("IQ_FABRIC_TENANT_ID", context["IQ_AZURE_TENANT_ID"]) if step == "fabric"
                      else context["IQ_AZURE_TENANT_ID"])
            parameters = ["setup", step, "--apply", "--confirm-tenant", tenant]
            if step in ("m365-targets", "m365-publish"):
                parameters.append("--interactive")
            if step == "m365-targets" and args.existing_team_id:
                parameters += ["--existing-team-id", str(UUID(args.existing_team_id))]
            if step == "workiq-user":
                parameters += ["--confirm-user", query_user]
            if step == "workiq-user":
                parameters.append("--share-samples")
                if args.license_sku:
                    parameters += ["--license-sku", str(UUID(args.license_sku)), "--usage-location", args.usage_location]
        steps.append({"stage": step, "command": [sys.executable, "-m", module, *parameters]})
    return {
        "mode": "setup-plan", "context": context, "location": "eastus", "missingSettings": sorted(set(missing)),
        "fabricTarget": fabric_target,
        "knowledgeTarget": {
            "mode": "unified" if values.get("FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE") else "legacy-separated",
            "knowledgeBase": values.get("FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE", ""),
            "sources": {kind: values.get(key, "") for kind, key in (
                ("fabricOntology", "FOUNDRY_IQ_ONTOLOGY_SOURCE"), ("workIQ", "FOUNDRY_IQ_WORKIQ_SOURCE"),
                ("web", "FOUNDRY_IQ_WEB_SOURCE"),
            )},
        },
        "track4Agent": {
            "mode": "prompt-agent-with-native-kb-mcp" if transport == "native" else "prompt-agent-with-remote-adapter",
            "projectEndpoint": values.get("FOUNDRY_PROJECT_ENDPOINT", ""),
            "projectResourceId": values.get("FOUNDRY_PROJECT_RESOURCE_ID", ""),
            "knowledgeBase": values.get("FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE") or "iq-demo-agent-kb",
            "requiredSettings": [] if transport == "native" else [
                "FOUNDRY_PROJECT_ENDPOINT", "FOUNDRY_PROJECT_RESOURCE_ID", "FOUNDRY_MCP_ENDPOINT",
            ],
            "projectCreation": "approved-if-absent" if transport == "native" else "not-automatic",
            "newHosting": False, "workIQAssertionForwarding": "unverified" if transport == "native" else "server-obo",
        },
        "billingResourceGroupCreation": (
            {"when": "missing", "location": "eastus", "resourceGroup": values.get("IQ_WORKIQ_BILLING_RESOURCE_GROUP", "")}
            if not reuse_billing and not values.get("IQ_WORKIQ_BILLING_POLICY_ID") else None
        ),
        "steps": steps, "cloudChanges": False,
        "workiqBillingMode": "existing-effective" if reuse_billing else "managed",
        "guidedM365Preparation": bool(getattr(args, "prepare_m365", False)),
        "costs": ("Azure Fabric F2 (when configured), Search Basic, model inference/deployments and Work IQ usage "
                  "incur charges; capacity is not a spending cap."),
        "prerequisites": [
            "Default Track 4 prepares a native KB MCP connection and project under the existing answer account "
            "after approval, without App Service; Work IQ customer-app assertion forwarding is unverified.",
            "Approved Azure/Fabric and M365 contexts (one tenant or separate tenants), licensed publisher, "
            "a separate non-admin query user, Fabric capacity/workspace and Preview eligibility.",
            ("An explicitly reviewed existing effective policy; billing/group/resource writes are prohibited."
             if reuse_billing else
             "A preconsented provisioning client; a reviewed single-user billing group or explicit --create-billing-group."),
            "The query user's initial password change and browser login must be completed by the user; no unattended bypass.",
            ("The B planning deployment is created by search-model before Search in split mode."
             if split else "Knowledge planning deployment must exist when Search setup runs; use the Track 3 deployment name for a new stack."),
            "Native Ontology requires the dedicated Fabric tenant, when configured, to match the selected Search tenant; "
            "the Fabric user also needs Search definition-read and retrieval permissions.",
        ],
    }


def execute(args, result, original_env):
    context = result["context"]
    if (
        args.confirm_azure_tenant != context["IQ_AZURE_TENANT_ID"]
        or args.confirm_m365_tenant != context["IQ_M365_TENANT_ID"]
        or not args.ack_costs or not args.ack_preview_and_billing
    ):
        raise ValueError("Apply requires exact Azure/M365 tenant confirmations, --ack-costs and --ack-preview-and-billing.")
    if context.get("IQ_SEARCH_USE_FABRIC_IDENTITY") == "true" and (
        getattr(args, "confirm_search_tenant", None) != context["IQ_FABRIC_TENANT_ID"]
    ):
        raise ValueError("Split apply requires --confirm-search-tenant with the exact Fabric/Search tenant UUID.")
    if result["missingSettings"]:
        raise ValueError("Set all reviewed setup inputs before applying: " + ", ".join(result["missingSettings"]))
    if billing.reuses_effective_policy(os.environ):
        billing.verify_review(run_demo.provision_workiq_billing.review_existing(os.environ), os.environ)
    identity = auth.require_separate_identity()
    auth.ontology_identity(identity).verify_cli()
    if auth.search_uses_fabric() or os.environ.get("IQ_SEARCH_SUBSCRIPTION", "").strip():
        auth.require_search_identity().verify_cli(auth.search_subscription())
    identity.verify_cli(os.environ["AZURE_OPENAI_SUBSCRIPTION"])
    for profile in ("azure", "m365-publisher", "m365-admin"):
        _, account_key, cache_key = run_demo.LOGIN_PROFILES[profile]
        cache = run_demo._isolated_cache(cache_key)
        tenant = context["IQ_AZURE_TENANT_ID"] if profile == "azure" else context["IQ_M365_TENANT_ID"]
        auth.AzureDemoIdentity(tenant, context[account_key]).verify_profile(
            auth.cli_json("account", "show", env=dict(os.environ, AZURE_CONFIG_DIR=str(cache))),
        )
    run_demo._m365_config(auth.TRACK2_CONFIG)
    env_config.save_confirmed_defaults({"IQ_WORKIQ_PREVIEW_ACK": "acknowledged"}, original_env)
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    report_dir = getattr(args, "report_dir", None)
    directory = report_dir.expanduser().resolve() if report_dir else ROOT / "outputs/setup" / now
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {"mode": "live-setup", "status": "incomplete", "steps": [], "humanReviewRequired": True,
              "fromStage": args.from_stage}
    path = directory / "setup.json"
    started = False
    for step in result["steps"]:
        started = started or step["stage"] == args.from_stage
        if not started:
            report["steps"].append({"stage": step["stage"], "status": "not-run"})
            continue
        print(f"Executing reviewed setup stage: {step['stage']}", file=sys.stderr, flush=True)
        # Children reload updated .env; never export the parent's stale generated values.
        try:
            preparation_stage = "query-session" if auth.single_tenant() else "verify"
            if step["stage"] == preparation_stage and getattr(args, "prepare_m365", False):
                from wizard import m365

                print("Preparing the demo user's Track 2 consent/sharing before functional verification.", file=sys.stderr, flush=True)
                preparation = m365.run(os.environ, prompt=input, verify=False)
                _save_report(directory / "m365-preparation.json", preparation)
                report["m365Preparation"] = str(directory / "m365-preparation.json")
            if step["stage"] == "m365-targets" and provision_m365.PUBLISH_CONFIG_PATH.exists():
                saved = run_demo._m365_config(provision_m365.PUBLISH_CONFIG_PATH)
                run_demo.publish_m365._validate_config(saved, run_demo.publish_m365._catalog())
                if args.existing_team_id and saved["teams"]["teamId"] != str(UUID(args.existing_team_id)):
                    raise ValueError("The explicit Team differs from the saved publisher targets.")
                report["steps"].append({"stage": step["stage"], "status": "reused"})
                _save_report(path, report)
                continue
            completed = subprocess.run(step["command"], cwd=ROOT, env=original_env, check=False)
        except (ValueError, OSError, run_demo.live_demo.LiveServiceError) as error:
            report["steps"].append({"stage": step["stage"], "status": "blocked", "errorType": type(error).__name__})
            report["resumeFrom"] = step["stage"]
            _save_report(path, report)
            raise
        row = {"stage": step["stage"], "exitCode": completed.returncode,
               "status": "succeeded" if completed.returncode == 0 else "blocked"}
        report["steps"].append(row)
        _save_report(path, report)
        if completed.returncode:
            report["resumeFrom"] = step["stage"]
            _save_report(path, report)
            return {"status": "incomplete", "report": str(path), "resumeFrom": step["stage"]}
    report["status"] = "succeeded"
    _save_report(path, report)
    return {"status": "succeeded", "report": str(path)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Without this option, only produce a local plan.")
    parser.add_argument("--azure-prereqs", action="store_true",
                        help="Check only selected Azure provider registrations; no workspace or billing inputs required.")
    parser.add_argument("--register-providers", action="store_true",
                        help="With --apply, register only required providers in the pinned A/B/billing subscriptions.")
    parser.add_argument("--confirm-azure-tenant")
    parser.add_argument("--confirm-m365-tenant")
    parser.add_argument("--confirm-search-tenant", help="Required for split Fabric/Search deployment; never changes the A tenant.")
    parser.add_argument("--ack-costs", action="store_true")
    parser.add_argument("--ack-preview-and-billing", action="store_true")
    parser.add_argument("--enable-workiq", action="store_true", help="Explicitly allow Work IQ Preview activation.")
    parser.add_argument("--grant-workiq-consent", action="store_true",
                        help="Allow the native Work IQ admin and pinned-user grants, not arbitrary tenant consent.")
    parser.add_argument("--prepare-m365", action="store_true",
                        help="Prepare the configured demo user's Track 2 consent/sharing before functional verification.")
    parser.add_argument("--existing-team-id")
    parser.add_argument("--create-billing-group", metavar="NAME", help="Explicitly allow a new private single-query-user group.")
    parser.add_argument("--license-sku", help="Already purchased approved SharePoint SKU; no purchase.")
    parser.add_argument("--usage-location")
    parser.add_argument("--from-stage", choices=STEPS, default=STEPS[0], help="Resume at a reconciled stage; never deletes state.")
    parser.add_argument("--report-dir", type=Path,
                        help="New private directory for this invocation's setup.json; must not already exist.")
    args = parser.parse_args(argv)
    if bool(args.license_sku) != bool(args.usage_location):
        parser.error("--license-sku and --usage-location must be provided together.")
    if args.usage_location and (len(args.usage_location) != 2 or not args.usage_location.isupper() or not args.usage_location.isalpha()):
        parser.error("--usage-location must be a two-letter uppercase country code.")
    original_env = dict(os.environ)
    try:
        if args.apply and args.prepare_m365 and not sys.stdin.isatty():
            raise ValueError("--prepare-m365 apply requires an interactive terminal for consent/sharing approval.")
        env_config.load_env()
        if args.azure_prereqs:
            result = azure_prerequisites(args, os.environ)
        else:
            result = plan(args, os.environ)
            if args.apply:
                result = execute(args, result, original_env)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("status", "plan") in ("plan", "ready", "succeeded") else 1
    except (ValueError, OSError, run_demo.live_demo.LiveServiceError) as error:
        print(f"Demo setup blocked: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
