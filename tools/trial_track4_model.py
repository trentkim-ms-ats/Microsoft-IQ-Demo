"""Try an explicitly selected model on the existing native Track 4 agent only."""

import argparse
import json
import os
import re
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from tools import diagnose_foundry_routes as routes, diagnose_track4_agent as diagnostic
from tools import foundry_agent, live_demo
from tools import provision_track3_foundry as models, provision_track4_agent as agents, run_track4_demo


def scenario(identity, target, key, *, sql_probe=None, request_variant=""):
    if request_variant not in {"", "agent-endpoint"}:
        raise ValueError("Source diagnostics support only the existing project or pinned agent endpoint.")
    observed = diagnostic.DiagnosticTarget(**target.__dict__, variant=request_variant)
    row = {"scenarioId": key, "status": "failed", "requests": observed.requests}
    try:
        result = foundry_agent.invoke(
            identity, observed, key, **({"diagnostic": sql_probe} if sql_probe is not None else {}),
        )
        responses = [item["response"] for item in observed.requests
                     if urlsplit(item["url"]).path.endswith("/responses") and "response" in item]
        if not responses or any(item.get("model") != target.model for item in responses):
            raise live_demo.LiveServiceError("Responses did not confirm the requested model deployment.")
        row.update(result)
    except run_track4_demo.OPERATION_ERRORS as error:
        row["error"] = str(error)
        if isinstance(error, foundry_agent.AgentExecutionError):
            row["agentDiagnostics"] = error.diagnostics
    row["cleanupConfirmed"] = bool(
        observed.requests and observed.requests[-1].get("cleanupConfirmed")
    )
    return row


def run(model, version, capacity, *, apply, report):
    run_track4_demo._reject_credentials()
    original, operator, query_user = diagnostic._targets()
    if model == original.model:
        raise ValueError("A model trial must select a different deployment; the original is preserved.")
    inventory = routes.model_inventory(model)
    available = [item for item in inventory["availableModels"] if item["version"] == version]
    if len(available) != 1 or any(
        str(available[0].get("capabilities", {}).get(key)).lower() != "true" for key in ("responses", "agentsV2")
    ):
        raise ValueError("The exact requested model version does not confirm Responses and agent support.")
    baseline = [item for item in inventory["existingDeployments"] if item["name"] == original.model]
    if len(baseline) != 1 or baseline[0]["sku"]["name"] != models.SKU or baseline[0]["sku"]["capacity"] != capacity:
        raise ValueError("The trial must preserve the original GlobalStandard SKU and capacity.")
    policy = baseline[0].get("raiPolicyName")
    if not isinstance(policy, str) or not policy:
        raise ValueError("The existing content-filter policy was not confirmed.")
    deployment = models.Target(
        original.resource_id.split("/")[2], original.resource_id.split("/")[4],
        original.resource_id.split("/")[8], inventory["location"], model, version, capacity,
        track="foundryiq", config_dir=operator.config_dir,
    )
    existing = [item for item in inventory["existingDeployments"] if item["name"] == model]
    if len(existing) > 1:
        raise ValueError("Multiple deployments have the requested trial name.")
    report.update(
        model=model, modelVersion=version, accountId=deployment.account_id,
        projectEndpoint=original.endpoint, agent=original.name, originalModel=original.model,
        originalAgentVersion=original.version, sku=models.SKU, capacity=capacity, raiPolicyName=policy,
        definitionChanges=["model"], localConfigurationChanged=False,
        approvalHandling="Read the same conversation; replay the validated pending request only when absent.",
        deploymentId=deployment.deployment_id, scenarios=[], modelControls=[],
    )
    if not existing:
        models.check_capacity(deployment)
    if not apply:
        report["status"] = "planned"
        return
    if not existing:
        report.update(stage="create-model-deployment", cloudChanges=True)
        deployment.arm("put", deployment.deployment_id, body={
            "sku": {"name": models.SKU, "capacity": capacity},
            "properties": {
                "model": {"format": "OpenAI", "name": model, "version": version},
                "versionUpgradeOption": "NoAutoUpgrade", "raiPolicyName": policy,
            },
        })
    report["stage"] = "verify-model-deployment"
    models.verify_deployment(deployment)
    current = deployment.arm("get", deployment.deployment_id)
    if current["properties"].get("raiPolicyName") != policy:
        raise ValueError("The trial deployment did not preserve the content-filter policy.")
    report["deploymentVerified"] = True
    candidate = replace(original, model=model, version="")
    agents.verify_project(operator, candidate)
    foundry_agent.verify_native_connection(operator, candidate)
    report["stage"] = "register-model-only-agent-version"
    trial_version = agents.ensure_agent(operator, candidate, allow_new_version=True, change_report=report)
    candidate = replace(candidate, version=trial_version)
    report["agentVersion"] = trial_version
    report["stage"] = "inference-controls"
    account = replace(candidate, endpoint="https://" + original.endpoint.split("/")[2])
    body = {"model": model, "input": "Reply with exactly OK.", "tools": [], "tool_choice": "none",
            "max_output_tokens": 8192, "store": False}
    for label, destination in (("account-model-only", account), ("project-model-only", candidate)):
        observed = diagnostic.DiagnosticTarget(**destination.__dict__)
        report["modelControls"].append(diagnostic._model_control(operator, observed, body, label))
    report["stage"] = "native-query-user-scenarios"
    for key in run_track4_demo.SCENARIOS:
        row = scenario(query_user, candidate, key)
        report["scenarios"].append(row)
        if not row["cleanupConfirmed"] or (key == "Q1" and row.get("agentExecutionStatus") != "succeeded"):
            break
    report.update(
        status="incomplete", stage="reported",
        answerRecovered=len(report["scenarios"]) == 5 and all(
            item.get("agentExecutionStatus") == "succeeded" and bool(item.get("answer"))
            and item["cleanupConfirmed"] and not item.get("error")
            for item in report["scenarios"]
        ),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--model-version", required=True)
    parser.add_argument("--capacity", type=int, required=True)
    parser.add_argument("--apply", action="store_true", help="Create/reuse only the selected deployment and model-only agent version.")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value)
           for value in (args.model, args.model_version)) or args.capacity < 1:
        parser.error("Use an explicit model/version and positive capacity.")
    args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {
        "mode": "native-agent-model-trial", "status": "blocked",
        "startedAt": datetime.now(timezone.utc).isoformat(),
        "acceptanceEligible": False, "cloudChanges": False, "answerRecovered": False,
    }
    try:
        run(args.model, args.model_version, args.capacity, apply=args.apply, report=report)
    except run_track4_demo.OPERATION_ERRORS as error:
        report.update(status="blocked", error=str(error))
    path = args.output_dir / "trial.json"
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(json.dumps({"status": report["status"], "answerRecovered": report["answerRecovered"],
                      "acceptanceEligible": False, "report": str(path)}))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
