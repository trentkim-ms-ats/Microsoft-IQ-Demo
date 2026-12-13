"""Compare existing native routing or scoped SQL metadata permissions, then restore them."""

import argparse
import copy
import hashlib
import json
import os
import re
from dataclasses import replace
from pathlib import Path

from tools import diagnose_track4_agent as diagnostic, foundry_agent, foundry_knowledge
from tools import azure_demo_auth as auth, live_demo, provision_fabric_query_access, provision_track4_agent
from tools import run_track4_demo, trial_track4_model

VARIANTS = ("instructions", "medium", "sql-description", "sql-only", "sql-only-operator", "sql-only-agent-endpoint",
            "sql-only-view-definition",
            "graph-only", "graph-only-operator", "ontology-only", "workiq-only", "web-only", "without-workiq",
            "sql-graph", "ontology-web", "five-source-operator",
            "discard-header-trial")


def _configuration(value):
    if isinstance(value, dict):
        return {key: _configuration(item) for key, item in value.items()
                if key != "@odata.etag" and item is not None}
    if isinstance(value, list):
        return [_configuration(item) for item in value]
    return value


def _etag(value):
    tag = value.get("@odata.etag") if isinstance(value, dict) else None
    if not isinstance(tag, str) or not re.fullmatch(r'W/"[^"\r\n]+"|"[^"\r\n]+"', tag):
        raise live_demo.LiveServiceError("The KB did not return an ETag for a concurrency-guarded update.")
    return tag


def _save(path, value):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(value, output, ensure_ascii=False, indent=2)
        output.write("\n")


def _abandoned_header_definition(target):
    """Historical definition for exact-match cleanup only, never registration or invocation."""
    definition = copy.deepcopy(target.definition)
    definition["tools"][0]["headers"] = {
        "x-ms-query-source-authorization": "{{search_auth_token}}",
        "x-ms-query-work-iq-source-authorization": "{{workiq_auth_token}}",
    }
    definition["structured_inputs"] = {
        key: {"description": description, "required": True, "schema": {"type": "string"}}
        for key, description in (
            ("search_auth_token", "Per-user Search token for native Fabric source authorization."),
            ("workiq_auth_token", "Per-user app-audience assertion for the native Work IQ source."),
        )
    }
    return definition


def _discard_header_trial(operator, original, candidate, *, apply, report):
    expected = _abandoned_header_definition(candidate)
    fingerprint = hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()
    path = f"/agents/{candidate.name}/versions/{candidate.version}?api-version=v1"
    actual = candidate.request(operator, path)
    definition = copy.deepcopy(actual.get("definition")) if isinstance(actual, dict) else None
    metadata = actual.get("metadata") if isinstance(actual, dict) else None
    if isinstance(definition, dict):
        tools = definition.get("tools")
        if isinstance(tools, list) and len(tools) == 1 and isinstance(tools[0], dict) and tools[0].get("headers") == {}:
            tools[0]["headers"] = expected["tools"][0]["headers"]
    if (
        candidate.transport != "native" or candidate.version == original.version
        or not isinstance(actual, dict) or actual.get("name") != candidate.name
        or actual.get("version") != candidate.version or actual.get("status") != "active"
        or actual.get("draft") is True or not isinstance(metadata, dict)
        or metadata.get("iq-demo-definition") != fingerprint
        or not foundry_agent.matches_definition(definition, expected)
    ):
        raise live_demo.LiveServiceError("Refusing to delete anything except the unpinned, exact abandoned header trial.")
    report.update(
        status="planned", variant="discard-header-trial", version=candidate.version,
        localConfigurationChanged=False, rollbackStatus="not-needed-no-kb-change",
    )
    if apply:
        report.update(status="incomplete", cloudChanges=True)
        deleted = candidate.request(operator, path, method="DELETE")
        if (
            not isinstance(deleted, dict) or deleted.get("deleted") is not True
            or deleted.get("name") != candidate.name or deleted.get("version") != candidate.version
        ):
            raise live_demo.LiveServiceError("Foundry did not confirm deletion of the abandoned trial version.")
        remaining = candidate.request(operator, f"/agents/{candidate.name}/versions?api-version=v1")
        versions = remaining.get("data") if isinstance(remaining, dict) else None
        if (
            not isinstance(versions, list) or remaining.get("has_more") or remaining.get("nextLink")
            or not all(isinstance(item, dict) for item in versions)
            or any(item.get("version") == candidate.version for item in versions)
            or not any(item.get("version") == original.version for item in versions)
        ):
            raise live_demo.LiveServiceError("Agent version cleanup readback could not confirm preservation of the default.")
        report.update(status="trial-version-deleted", cleanupConfirmed=True)


def run(model, version, scenario, variant, *, apply, directory, report, sql_probe=None):
    if sql_probe is not None:
        if variant not in {"sql-only", "sql-only-operator", "sql-only-agent-endpoint", "sql-only-view-definition"}:
            raise ValueError("SQL diagnostic questions require a SQL-only caller comparison.")
        foundry_agent.native_question(scenario, diagnostic=sql_probe)
    run_track4_demo._reject_credentials()
    if variant == "discard-header-trial":
        original, operator, query_user = diagnostic._targets(verify_knowledge=False)
        candidate = replace(original, model=model, version=version)
        _discard_header_trial(operator, original, candidate, apply=apply, report=report)
        return
    candidate, operator, query_user = diagnostic._targets(
        verify_knowledge=apply, model=model, version=version,
    )
    provision_track4_agent.verify_project(operator, candidate)
    knowledge = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    isolated_sources = {
        "sql-only": knowledge.sql_agent.source, "sql-only-operator": knowledge.sql_agent.source,
        "sql-only-agent-endpoint": knowledge.sql_agent.source,
        "sql-only-view-definition": knowledge.sql_agent.source,
        "graph-only": knowledge.graph_agent.source, "graph-only-operator": knowledge.graph_agent.source,
        "ontology-only": knowledge.ontology.source, "workiq-only": knowledge.workiq.source,
        "web-only": knowledge.web_source,
    }
    token = foundry_knowledge.foundry_ontology._token(auth.search_identity(operator))
    source_trial = variant == "sql-description"
    url = knowledge.ontology.url(
        "knowledgesources" if source_trial else "knowledgebases",
        knowledge.sql_agent.source if source_trial else candidate.knowledge_base,
    )
    baseline = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
    if source_trial and not foundry_knowledge.provision_foundry_iq._definition_subset(
        baseline, knowledge.sql_agent.knowledge_source(),
    ):
        raise live_demo.LiveServiceError("SQL source trial requires the exact existing Fabric Data Agent binding.")
    if any(
        item.get("kind") != "azureOpenAI"
        or item.get("azureOpenAIParameters", {}).get("apiKey")
        or item.get("azureOpenAIParameters", {}).get("authIdentity")
        for item in baseline.get("models", [])
    ) or baseline.get("encryptionKey"):
        raise ValueError("Source trials require the existing credential-free managed-identity KB.")
    tag = _etag(baseline)
    snapshot = "sql-source" if source_trial else "knowledge-base"
    _save(directory / f"{snapshot}-before.json", baseline)
    proposed = copy.deepcopy(baseline)
    proposed.pop("@odata.etag")
    if variant == "instructions":
        proposed["retrievalInstructions"] = (
            f"For numerical questions about workshop data, use {knowledge.sql_agent.source} as the sole "
            "authoritative source for metrics. Query only the minimum source set required by the question; "
            "do not fan out to other sources for redundant numbers. For Q2, complaint_orders and "
            "complaint_rate_pct mean orders with at least one COMPLAINT ticket, exactly as defined by SQL. "
            "Ontology ticket_orders is a different metric and must never be renamed or substituted for "
            "complaint_orders. Ontology, Graph, Work IQ and public Web may be queried only when the question "
            "specifically requests non-numeric entity, relationship, internal-business, or public context; "
            "never use them to replace missing SQL metrics. Keep source failures explicit and do not infer "
            "that an unqueried source succeeded."
        )
    elif variant == "medium":
        proposed["retrievalReasoningEffort"] = {"kind": "medium"}
    elif variant in {*isolated_sources, "without-workiq", "sql-graph", "ontology-web", "five-source-operator"}:
        sources = baseline.get("knowledgeSources")
        if (
            not isinstance(sources, list) or len(sources) != len(knowledge.sources)
            or any(not isinstance(item, dict) for item in sources)
            or {item.get("name") for item in sources} != set(knowledge.sources.values())
        ):
            raise live_demo.LiveServiceError("Source controls require the exact existing five-source KB.")
        if variant == "without-workiq":
            proposed["knowledgeSources"] = [
                item for item in sources if item["name"] != knowledge.workiq.source
            ]
        elif variant in {"sql-graph", "ontology-web"}:
            selected = (
                {knowledge.sql_agent.source, knowledge.graph_agent.source}
                if variant == "sql-graph" else {knowledge.ontology.source, knowledge.web_source}
            )
            proposed["knowledgeSources"] = [item for item in sources if item["name"] in selected]
        elif variant != "five-source-operator":
            proposed["knowledgeSources"] = [
                item for item in sources if item["name"] == isolated_sources[variant]
            ]
    elif source_trial:
        proposed["description"] = (
            "Authoritative internal workshop SQL analytics through the published Fabric Data Agent. "
            "Use for campaign-attributed orders, successful-payment order ratios, payment retries "
            "and missing payment records, promotion profit and margin, returns by channel and "
            "customer tier, inventory, and delivery analysis. "
            "Return complete aggregate result rows for the original question, not public Web background. "
            "Do not replace missing SQL results with estimates."
        )
    else:
        raise ValueError("Unknown source trial variant.")
    report.update(
        status="planned", model=model, version=version, scenarioId=scenario, variant=variant,
        knowledgeBase=candidate.knowledge_base, localConfigurationChanged=False,
        resourceKind="knowledgeSource" if source_trial else "knowledgeBase",
        changedFields=[key for key, value in proposed.items() if baseline.get(key) != value],
        rollbackStatus="not-needed", requests=[], scenarios=[],
    )
    if variant in isolated_sources:
        report["diagnosticSourceSubset"] = [isolated_sources[variant]]
    elif variant in {"without-workiq", "sql-graph", "ontology-web"}:
        report["diagnosticSourceSubset"] = [
            item["name"] for item in proposed["knowledgeSources"]
        ]
    operator_control = variant in {"sql-only-operator", "graph-only-operator", "five-source-operator"}
    report["executionIdentity"] = "operator-diagnostic-only" if operator_control else "query-user"
    if sql_probe is not None:
        report["diagnosticQuestion"] = sql_probe
    if variant == "sql-only-agent-endpoint":
        report["invocationRoute"] = "pinned-agent-endpoint"
    if variant == "sql-only-view-definition":
        report["additionalTemporaryPermission"] = "VIEW DEFINITION on the 14 selected dbo workshop tables only."
    _save(directory / f"{snapshot}-proposed.json", proposed)
    if not apply:
        return
    if variant == "five-source-operator":
        observed = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        if _etag(observed) != tag or _configuration(observed) != _configuration(baseline):
            raise live_demo.LiveServiceError("The original five-source KB changed before the caller control.")
        report.update(status="incomplete", rollbackStatus="not-needed-no-kb-change")
        report["scenarios"].append(trial_track4_model.scenario(operator, candidate, scenario))
        return
    applied_tag = None
    attempted = False
    try:
        attempted = True
        report.update(status="incomplete", cloudChanges=True, rollbackStatus="pending")
        updated = live_demo._json_request(
            url, method="PUT", token=token, body=proposed, no_redirect=True, expected_status=200,
            extra_headers={"If-Match": tag, "Prefer": "return=representation"},
        )
        applied_tag = _etag(updated)
        if _configuration(updated) != _configuration(proposed):
            raise live_demo.LiveServiceError("The KB did not confirm the exact requested source-trial configuration.")
        observed = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        if _etag(observed) != applied_tag or _configuration(observed) != _configuration(proposed):
            raise live_demo.LiveServiceError("The source-trial KB changed before invocation.")
        caller = operator if operator_control else query_user
        def invoke():
            return trial_track4_model.scenario(
                caller, candidate, scenario, **({"sql_probe": sql_probe} if sql_probe is not None else {}),
                **({"request_variant": "agent-endpoint"} if variant == "sql-only-agent-endpoint" else {}),
            )

        report["scenarios"].append(
            provision_fabric_query_access.sql_metadata_trial(knowledge, operator, query_user, invoke, report)
            if variant == "sql-only-view-definition" else invoke()
        )
    finally:
        if attempted:
            current = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
            current_tag = _etag(current)
            if _configuration(current) == _configuration(baseline):
                report["rollbackStatus"] = "original-confirmed"
            elif applied_tag == current_tag and _configuration(current) == _configuration(proposed):
                restored = live_demo._json_request(
                    url, method="PUT", token=token, body={
                        key: value for key, value in baseline.items() if key != "@odata.etag"
                    }, no_redirect=True, expected_status=200,
                    extra_headers={"If-Match": applied_tag, "Prefer": "return=representation"},
                )
                if _configuration(restored) != _configuration(baseline):
                    raise live_demo.LiveServiceError("KB rollback did not confirm the original configuration.")
                verified = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
                if _configuration(verified) != _configuration(baseline):
                    raise live_demo.LiveServiceError("KB rollback readback differs from the original configuration.")
                report["rollbackStatus"] = "restored-and-verified"
            else:
                report["rollbackStatus"] = "blocked-concurrent-or-unconfirmed-write"
                raise live_demo.LiveServiceError(
                    "KB state changed concurrently or its update was not confirmed; refusing an unsafe rollback. "
                    "Inspect the saved before/proposed definitions."
                )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--agent-version", required=True)
    parser.add_argument("--scenario", choices=run_track4_demo.SCENARIOS, default="Q1")
    parser.add_argument("--source-variant", required=True, choices=VARIANTS)
    parser.add_argument("--sql-probe", choices=foundry_agent.SQL_DIAGNOSTICS,
                        help="Use an allowlisted read-only diagnostic question with SQL-only Q1 controls.")
    parser.add_argument("--apply", action="store_true", help="Apply the selected reversible KB/SQL-metadata trial, or delete the exact abandoned header-trial version.")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", args.model)
            or not re.fullmatch(r"[0-9]{1,12}", args.agent_version)):
        parser.error("Use an explicit existing model and numeric agent version.")
    args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {"mode": "native-kb-source-trial", "status": "blocked",
              "cloudChanges": False, "acceptanceEligible": False}
    try:
        run(args.model, args.agent_version, args.scenario, args.source_variant,
            apply=args.apply, directory=args.output_dir, report=report, sql_probe=args.sql_probe)
    except run_track4_demo.OPERATION_ERRORS as error:
        report.update(status="blocked", error=str(error))
    path = args.output_dir / "trial.json"
    _save(path, report)
    print(json.dumps({"status": report["status"], "acceptanceEligible": False,
                      "rollbackStatus": report.get("rollbackStatus"), "report": str(path)}))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
