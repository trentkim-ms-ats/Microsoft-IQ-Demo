"""Run the standalone Track 4 demo in the isolated Azure tenant."""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from tools import azure_demo_auth as auth
from tools import (
    env_config, fabric_graph, foundry_knowledge, foundry_ontology, foundry_workiq, live_demo,
    provision_foundry_iq as search, provision_track3_foundry as provisioning, webiq, metric_contract,
)
from tools import foundry_agent

SCENARIOS = webiq.PROFILES["demo"]
FABRIC_API = "https://api.fabric.microsoft.com"
OPERATION_ERRORS = (live_demo.LiveServiceError, OSError, ValueError)
FIXTURE_COUNTS = {"Q1": 60, "Q2": 2, "Q3": 4, "Q4": 2, "Q5": 81}


def _dedicated_target(subscription):
    return provisioning.Target(
        str(subscription), "rg-iq-foundryiq", f"iq-foundryiq-{subscription.hex[:12]}",
        "eastus", "gpt-6.2-sol", "2026-11-17", 400, track="foundryiq",
    )


def _reject_credentials():
    if os.environ.get("AZURE_OPENAI_API_KEY") or os.environ.get("AZURE_OPENAI_AUTH_TOKEN"):
        raise auth.AzureContextError("Remove standalone Foundry keys/tokens; Track 4 uses the isolated Azure CLI login.")


def _prepare_dedicated_foundry(target, identity):
    provisioning.provision(target, identity)
    endpoint = target.configuration()["endpoint"] + "/openai/v1"

    def respond(body):
        body = {**body, "max_output_tokens": min(body.get("max_output_tokens", 10_000), 10_000)}
        return live_demo._azure_foundry_responses(
            endpoint, body, azure=identity, subscription=target.subscription, rate_limit_wait=120,
        )

    return target.model, respond


def _verify_inference(model, respond):
    for attempt in range(7):
        try:
            response = respond({"model": model, "input": "Reply with OK only.",
                                "max_output_tokens": 256, "store": False})
            live_demo._response_text(response)
            return response["id"]
        except live_demo.LiveHttpError as error:
            if (
                attempt == 6 or error.status not in (401, 403)
                or not str(error).endswith((": PermissionDenied", ": AuthorizationFailed"))
            ):
                raise
            time.sleep(15)


def _read_fixture(identity, target, scenario):
    fabric = live_demo._fabric_query(scenario, azure=identity, target=target)
    return metric_contract.validate(scenario, fabric)


def _fabric_ready(identity):
    identity = auth.fabric_identity(identity)
    try:
        workspace, lakehouse = (
            str(UUID(os.environ.get(key, ""))) for key in ("FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID")
        )
    except ValueError as error:
        raise auth.AzureContextError("Set FABRIC_WORKSPACE_ID and FABRIC_LAKEHOUSE_ID to the approved demo item IDs.") from error
    token = identity.token(resource=FABRIC_API)
    try:
        item = live_demo._json_request(
            f"{FABRIC_API}/v1/workspaces/{workspace}/lakehouses/{lakehouse}",
            token=token, no_redirect=True,
        )
    except live_demo.LiveHttpError as error:
        if error.status not in (401, 403):
            raise
        raise live_demo.LiveServiceError(
            f"{error}. Verify that the current demo login can open the selected Fabric workspace and Lakehouse."
        ) from error
    if (
        not isinstance(item, dict) or item.get("type") != "Lakehouse"
        or item.get("id") != lakehouse or item.get("workspaceId") != workspace
    ):
        raise auth.AzureContextError("Fabric did not return the selected demo lakehouse.")
    properties = item.get("properties")
    sql = properties.get("sqlEndpointProperties") if isinstance(properties, dict) else None
    if not isinstance(sql, dict):
        raise auth.AzureContextError("Fabric did not return SQL endpoint metadata for the selected lakehouse.")
    server, database = sql.get("connectionString"), item.get("displayName")
    if (
        sql.get("provisioningStatus") != "Success" or not isinstance(server, str)
        or not re.fullmatch(r"[a-z0-9-]+\.datawarehouse\.fabric\.microsoft\.com", server, re.I)
        or not isinstance(database, str) or not re.fullmatch(r"[a-z0-9_ -]+", database, re.I)
    ):
        raise auth.AzureContextError("The selected lakehouse does not have a ready, valid SQL endpoint.")
    return server, database


def _check(call):
    try:
        return {"status": "ready"}, call()
    except OPERATION_ERRORS as error:
        return {"status": "blocked", "error": str(error)}, None


def _read_ontology(identity, target, scenario):
    question = live_demo._scenario(scenario)["ontologyQuery"]
    result = foundry_ontology.retrieve(identity, target, question)
    if result["status"] != "succeeded":
        raise live_demo.LiveServiceError(f"{scenario}: the Ontology source returned no usable evidence.")
    return result


def _read_graph(identity, target, scenario):
    result = fabric_graph.retrieve(identity, target, scenario)
    if result["status"] != "succeeded":
        raise live_demo.LiveServiceError(f"{scenario}: the GraphModel returned no relationship rows.")
    return result


def _read_workiq(identity, target, assertion, scenario):
    result = foundry_workiq.retrieve(identity, target, assertion, scenario)
    if result["status"] != "succeeded":
        raise live_demo.LiveServiceError(f"{scenario}: Work IQ returned no usable source-bound text.")
    return result


def _retrieval_result(call, label):
    result = live_demo._attempt_live(call)
    if result["status"] == "succeeded":
        data = result.get("data")
        if not isinstance(data, dict) or data.get("status") not in ("succeeded", "no-evidence"):
            return {"status": "failed", "error": f"{label} returned an invalid evidence result."}
        if data["status"] != "succeeded":
            result["status"] = data["status"]
            result["error"] = f"{label} returned no usable evidence."
    return result


def _prepare_sources(identity, original_env, *, interactive=False):
    identity = auth.search_identity(identity)
    unified = foundry_knowledge.configured()
    steps = {name: {"status": "not-run"} for name in ("search", "ontology", "workIQ")}

    def existing_search():
        if any(
            key in original_env and not original_env[key].strip()
            for key in ("FOUNDRY_IQ_SEARCH_ENDPOINT", "IQ_SEARCH_PRINCIPAL_ID")
        ):
            raise ValueError("Unset empty process overrides for the verified Search settings; .env may be blank.")
        target = search.Target.from_environment(ontology_only=not unified)
        search.require_dedicated_group(target.model_group)
        principal, model = search.verify_knowledge_service(target, identity)
        defaults = {
            key: value for key, value in {
                "FOUNDRY_IQ_SEARCH_ENDPOINT": target.endpoint, "IQ_SEARCH_PRINCIPAL_ID": principal,
            }.items() if not os.environ.get(key, "").strip()
        }
        if defaults:
            env_config.save_confirmed_defaults(defaults, original_env)
        return target, model

    steps["search"], selected = _check(existing_search)
    if selected is None:
        return steps, None
    steps["search"]["status"] = "reused"
    target, model = selected
    if unified:
        ontology_action = "pending-unified"
        steps["web"] = {"status": "not-run"}
        steps["knowledgeBase"] = {"status": "not-run"}
    else:
        steps["ontology"], ontology_action = _check(lambda: search.ensure_ontology(target, identity, model))
        if ontology_action:
            steps["ontology"]["status"] = ontology_action

    def approved_workiq():
        search.workiq_tenant(identity)
        account = os.environ.get("IQ_WORKIQ_ACCOUNT", "").strip().casefold()
        if not account or account in {
            os.environ.get(key, "").strip().casefold()
            for key in ("IQ_M365_ADMIN_ACCOUNT", "IQ_WORKIQ_ADMIN_ACCOUNT")
        }:
            raise ValueError("Set IQ_WORKIQ_ACCOUNT explicitly to the approved non-admin demo query user.")
        credential = search._uuid(
            os.environ.get("IQ_WORKIQ_FEDERATED_CREDENTIAL_ID", "").strip(),
            "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID",
        )
        app = foundry_workiq.WorkIQTarget.from_environment(foundry_ontology.OntologyTarget.from_environment())
        assertion = foundry_workiq.acquire_assertion(app, interactive=interactive)
        action = search.ensure_workiq(target, identity, model, app, credential)
        return assertion, action

    if ontology_action:
        steps["workIQ"], approved = _check(approved_workiq)
        if approved:
            assertion, steps["workIQ"]["status"] = approved
            if unified:
                for name in ("ontology", "web", "knowledgeBase"):
                    steps[name] = {"status": steps["workIQ"]["status"]}
            return steps, assertion
    return steps, None


def _run_legacy(now, *, scenario=None, preflight_only=False, provision_subscription=None, prepare_env=None,
                interactive=False):
    selected = (scenario,) if scenario else SCENARIOS
    dedicated = _dedicated_target(provision_subscription) if provision_subscription else None
    if dedicated and preflight_only:
        raise ValueError("Provisioning cannot be combined with a read-only preflight.")
    if prepare_env is not None and (preflight_only or dedicated):
        raise ValueError("Preparing knowledge requires an existing deployment and a scenario run.")
    preflight = {}
    preflight["identity"], identity = _check(auth.require_separate_identity)
    preflight["catalog"], specs = _check(lambda: webiq.load_specs("demo", now, 7))
    foundry = target = ontology_target = graph_target = workiq_target = knowledge_target = None
    fixture = {}
    ontology_fixture = {}
    graph_fixture = {}
    workiq_fixture = {}
    knowledge_fixture = {}
    assertion = None
    setup = None
    if identity:
        preflight["fabric"], target = _check(lambda: _fabric_ready(identity))
        preflight["graph"], graph_target = _check(
            lambda: fabric_graph.verify_target(identity, fabric_graph.GraphTarget.from_environment())
        )
        if prepare_env is not None and target and graph_target:
            setup, assertion = _prepare_sources(identity, prepare_env, interactive=interactive)
        if foundry_knowledge.configured():
            preflight["knowledgeBase"], knowledge_target = _check(
                lambda: foundry_knowledge.verify_target(identity, foundry_knowledge.KnowledgeTarget.from_environment())
            )
            for name in ("ontology", "workIQ", "webKnowledgeSource"):
                preflight[name] = dict(preflight["knowledgeBase"])
            if knowledge_target:
                ontology_target, workiq_target = knowledge_target.ontology, knowledge_target.workiq
        else:
            preflight["ontology"], ontology_config = _check(foundry_ontology.OntologyTarget.from_environment)
            if ontology_config:
                preflight["ontology"], ontology_target = _check(
                    lambda: foundry_ontology.verify_target(identity, ontology_config)
                )
                preflight["workIQ"], workiq_target = _check(
                    lambda: foundry_workiq.verify_target(
                        identity, foundry_workiq.WorkIQTarget.from_environment(ontology_config)
                    )
                )
            else:
                preflight["workIQ"] = {"status": "not-run", "error": "The Search endpoint and Ontology target are required first."}
        if not dedicated:
            preflight["foundry"], foundry = _check(
                lambda: live_demo.prepare_separate_foundry(identity, allow_services_endpoint=True)
            )
    else:
        preflight["fabric"] = {"status": "not-run"}
        preflight["ontology"] = {"status": "not-run"}
        preflight["graph"] = {"status": "not-run"}
        preflight["workIQ"] = {"status": "not-run"}
        preflight["foundry"] = {"status": "not-run"}
    preflight["workIQAuthentication"] = {"status": "not-run"}

    report = {
        "mode": "preflight" if preflight_only else "live",
        "startedAt": now.isoformat(timespec="seconds"),
        "status": "blocked",
        "preflight": preflight,
        "plannedScenarios": list(selected),
        "scenarios": [],
        "workIQ": "separate-delegated-user",
        "humanApprovalRequired": True,
        "knowledgeRetrieval": "unified" if foundry_knowledge.configured() else "legacy-separated",
    }
    if prepare_env is not None:
        report["knowledgeSetup"] = setup or {
            "search": {"status": "not-run", "error": "Fabric and GraphModel metadata must be ready first."}
        }
        if assertion:
            preflight["workIQAuthentication"] = {"status": "ready"}
        else:
            if setup and setup["ontology"]["status"] in {"applied", "reused"} and ontology_target:
                check, evidence = _check(lambda: _read_ontology(identity, ontology_target, selected[0]))
                preflight[f"ontology.{selected[0]}"] = check
                if evidence:
                    check["references"] = len(evidence["references"])
            if foundry:
                check, response_id = _check(lambda: _verify_inference(*foundry))
                preflight["inference"] = check
                if response_id:
                    check["responseId"] = response_id
            return report
    if dedicated:
        report["foundryTarget"] = dedicated.configuration() | {
            "region": dedicated.location, "modelVersion": dedicated.version,
            "sku": provisioning.SKU, "capacity": dedicated.capacity,
        }
        preflight["foundry"] = {"status": "not-run"}
        preflight["inference"] = {"status": "not-run"}
        preflight["foundryCredentials"], _ = _check(_reject_credentials)
        if not (identity and specs and target and ontology_target and graph_target and workiq_target
                and preflight["foundryCredentials"]["status"] == "ready"):
            return report
        for scenario_id in selected:
            check, fabric = _check(lambda: _read_fixture(identity, target, scenario_id))
            preflight[f"fabricSQL.{scenario_id}"] = check
            if fabric:
                check["rows"] = len(fabric["rows"])
                fixture[scenario_id] = fabric
        if len(fixture) != len(selected):
            return report
        if not knowledge_target:
            for scenario_id in selected:
                check, ontology = _check(lambda: _read_ontology(identity, ontology_target, scenario_id))
                preflight[f"ontology.{scenario_id}"] = check
                if ontology:
                    check["references"] = len(ontology["references"])
                    ontology_fixture[scenario_id] = ontology
            if len(ontology_fixture) != len(selected):
                return report
        for scenario_id in selected:
            check, graph = _check(lambda: _read_graph(identity, graph_target, scenario_id))
            preflight[f"graph.{scenario_id}"] = check
            if graph:
                check["rows"] = len(graph["rows"])
                graph_fixture[scenario_id] = graph
        if len(graph_fixture) != len(selected):
            return report
        preflight["workIQAuthentication"], assertion = _check(
            lambda: foundry_workiq.acquire_assertion(workiq_target, interactive=interactive)
        )
        if not assertion:
            return report
        for scenario_id in selected:
            if knowledge_target:
                def read_all():
                    data = foundry_knowledge.retrieve(identity, knowledge_target, assertion, scenario_id, specs[scenario_id])
                    if any(data[name]["status"] != "succeeded" for name in ("ontology", "workIQ", "web")):
                        raise live_demo.LiveServiceError("The unified KB did not return usable evidence from all three sources.")
                    return data
                check, knowledge = _check(read_all)
                preflight[f"knowledgeBase.{scenario_id}"] = check
                if knowledge:
                    knowledge_fixture[scenario_id] = knowledge
            else:
                check, workiq = _check(lambda: _read_workiq(identity, workiq_target, assertion, scenario_id))
                preflight[f"workIQ.{scenario_id}"] = check
                if workiq:
                    check["references"] = len(workiq["references"])
                    workiq_fixture[scenario_id] = workiq
        if len(knowledge_fixture if knowledge_target else workiq_fixture) != len(selected):
            return report
        preflight["foundry"], foundry = _check(lambda: _prepare_dedicated_foundry(dedicated, identity))
        if foundry:
            preflight["inference"], smoke_id = _check(lambda: _verify_inference(*foundry))
            if not smoke_id:
                return report
            preflight["inference"]["responseId"] = smoke_id

    if preflight_only:
        if specs and foundry and target and ontology_target and graph_target and workiq_target:
            report["status"] = "ready"
        return report
    if not (specs and foundry and target and ontology_target and graph_target and workiq_target):
        return report
    if assertion is None:
        preflight["workIQAuthentication"], assertion = _check(
            lambda: foundry_workiq.acquire_assertion(workiq_target, interactive=interactive)
        )
        if not assertion:
            return report

    model, respond = foundry
    for scenario in selected:
        if knowledge_target:
            combined = live_demo._attempt_live(lambda: (
                knowledge_fixture[scenario] if scenario in knowledge_fixture else
                foundry_knowledge.retrieve(identity, knowledge_target, assertion, scenario, specs[scenario])
            ))
            if combined["status"] == "succeeded":
                data = combined["data"]
                web = data["web"]
                ontology_result = _retrieval_result(lambda: data["ontology"], "The unified Ontology source")
                workiq_result = _retrieval_result(lambda: data["workIQ"], "The unified Work IQ source")
            else:
                ontology_result, workiq_result = dict(combined), dict(combined)
                web = {"scenarioId": scenario, "status": "failed", "citations": [], "error": combined["error"]}
        else:
            web = live_demo.collect_web_evidence(scenario, specs[scenario], model, respond)
        try:
            if not knowledge_target:
                ontology_result = _retrieval_result(lambda: (
                    ontology_fixture[scenario] if scenario in ontology_fixture
                    else foundry_ontology.retrieve(
                        identity, ontology_target, live_demo._scenario(scenario)["ontologyQuery"]
                    )
                ), "The Ontology source")
                workiq_result = _retrieval_result(lambda: (
                    workiq_fixture[scenario] if scenario in workiq_fixture
                    else foundry_workiq.retrieve(identity, workiq_target, assertion, scenario)
                ), "Work IQ")
            graph_result = _retrieval_result(lambda: (
                graph_fixture[scenario] if scenario in graph_fixture
                else fabric_graph.retrieve(identity, graph_target, scenario)
            ), "The GraphModel")
            result = live_demo.run_separate(
                scenario, azure=identity, fabric_target=target, web=web, model=model, respond=respond,
                current_fabric=fixture.get(scenario), ontology_result=ontology_result,
                graph_result=graph_result, workiq_result=workiq_result,
            )
        except OPERATION_ERRORS as error:
            result = {"scenarioId": scenario, "status": "failed", "synthesisStatus": "not-run", "error": str(error)}
        report["scenarios"].append(result)
    report["status"] = (
        "succeeded"
        if all(row["status"] == row["synthesisStatus"] == "succeeded" for row in report["scenarios"])
        else "incomplete"
    )
    return report


def run(now, *, scenario=None, preflight_only=False, provision_subscription=None, prepare_env=None,
        interactive=False, legacy_direct=False):
    if legacy_direct:
        report = _run_legacy(
            now, scenario=scenario, preflight_only=preflight_only, provision_subscription=provision_subscription,
            prepare_env=prepare_env, interactive=interactive,
        )
        report["knowledgeRetrieval"] = "legacy-direct-diagnostic"
        report["acceptanceEligible"] = False
        return report
    if provision_subscription or prepare_env is not None:
        raise ValueError("Prepare the agent stack with tools.provision_track4_agent; Track 4 execution never provisions models.")
    selected = (scenario,) if scenario else SCENARIOS
    preflight = {}
    report = {
        "mode": "preflight" if preflight_only else "live",
        "startedAt": now.isoformat(timespec="seconds"), "status": "blocked",
        "preflight": preflight, "plannedScenarios": list(selected), "scenarios": [],
        "workIQ": "separate-delegated-user", "humanApprovalRequired": True,
        "knowledgeRetrieval": foundry_agent.RETRIEVAL_MODE, "acceptanceEligible": True,
    }
    preflight["identity"], identity = _check(auth.require_separate_identity)
    preflight["catalog"], specs = _check(lambda: webiq.load_specs("demo", now, 7))
    preflight["agentConfiguration"], agent = _check(foundry_agent.AgentTarget.from_environment)
    preflight["knowledgeConfiguration"], knowledge = _check(
        lambda: foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    )
    if not (identity and specs and agent and knowledge):
        return report
    report["knowledgeRetrieval"] = agent.retrieval_mode
    if agent.transport == "native":
        report["acceptanceEligible"] = False
        report["sourceAuthorization"] = {
            "search": "agent-service-user-context",
            "workIQ": "not-forwarded-by-this-native-client",
            "workIQSupport": "unverified; requires separate customer-app assertion",
        }
    preflight["foundryCredentials"], _ = _check(_reject_credentials)
    if preflight["foundryCredentials"]["status"] != "ready":
        return report
    preflight["graph"], _ = _check(
        lambda: fabric_graph.verify_target(identity, fabric_graph.GraphTarget.from_environment())
    )
    preflight["knowledgeBase"], verified_knowledge = _check(lambda: foundry_knowledge.verify_target(identity, knowledge))
    preflight["agent"], verified_agent = _check(lambda: foundry_agent.verify_target(identity, agent))
    if not verified_knowledge or not verified_agent or preflight["graph"]["status"] != "ready":
        return report
    if agent.transport == "native":
        preflight["nativeConnection"], verified_connection = _check(
            lambda: foundry_agent.verify_native_connection(identity, agent)
        )
        if not verified_connection:
            return report
    if preflight_only:
        report["status"] = "ready"
        return report
    preflight["queryIdentity"], query_identity = _check(lambda: _agent_query_identity(knowledge.workiq))
    if not query_identity:
        return report
    preflight["publishedSqlAgent"], direct_probe = _check(
        lambda: _check_published_sql_agent(query_identity, knowledge.sql_agent)
    )
    if not direct_probe:
        return report
    preflight["publishedSqlAgent"].update(direct_probe)
    for key in selected:
        try:
            result = foundry_agent.invoke(query_identity, agent, key)
        except OPERATION_ERRORS as error:
            result = {
                "scenarioId": key, "status": "failed", "synthesisStatus": "failed",
                "error": str(error), "knowledgeRetrieval": foundry_agent.RETRIEVAL_MODE,
            }
            if isinstance(error, foundry_agent.AgentExecutionError):
                result["agentDiagnostics"] = error.diagnostics
        report["scenarios"].append(result)
    report["status"] = "succeeded" if all(
        row["status"] == row["synthesisStatus"] == "succeeded" for row in report["scenarios"]
    ) else "incomplete"
    if any(row.get("acceptanceEligible") is False for row in report["scenarios"]):
        report["acceptanceEligible"] = False
    report["remoteExecutionStatus"] = "succeeded" if all(
        row.get("agentExecutionStatus") == "succeeded" for row in report["scenarios"]
    ) else "incomplete"
    report["agentResponseStatus"] = "completed" if all(
        row.get("agentResponseStatus") == "completed" for row in report["scenarios"]
    ) else "incomplete"
    return report


def _check_published_sql_agent(identity, target):
    from tools import diagnose_fabric_caller

    result = diagnose_fabric_caller._published_runtime(identity, target, diagnostic_probe="order-count")
    if result.get("status") != "collected" or result.get("dataToolCalled") is not True:
        raise live_demo.LiveServiceError("Published SQL Data Agent diagnostic did not complete for the query user.")
    if result.get("toolIsError") is not False or result.get("possibleErrorMention") is not False:
        raise live_demo.LiveServiceError("Published SQL Data Agent diagnostic reported an error for the query user.")
    evidence = [name for name, field in (
        ("csv-reference", "csvReferenceMention"), ("json-reference", "jsonReferenceMention"),
        ("order-count-row", "orderCountRowPresent"), ("order-count-text", "orderCountTextPresent"),
    ) if result.get(field) is True]
    if not evidence:
        raise live_demo.LiveServiceError(
            "Published SQL Data Agent diagnostic returned no recognized result reference or order-count result. "
            "Inspect the direct Fabric diagnostic; no SQL permission denial is implied."
        )
    return {
        "resultEvidence": evidence, "toolCallRequestIds": result.get("toolCallRequestIds", {}),
        "limitation": "Direct MCP output evidence only; SQL results and Foundry/Search execution are not verified.",
    }


def _agent_query_identity(workiq):
    cache = os.environ.get("IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR", "").strip()
    if not cache:
        raise auth.AzureContextError("Set the existing IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR for the approved non-admin query user.")
    identity = auth.AzureDemoIdentity(workiq.tenant, workiq.account, cache)
    identity.verify_cli()
    return identity


def save_report(report, output, now):
    directory = output / now.strftime("%Y%m%dT%H%M%S%fZ")
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    json_path = directory / "demo.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=live_demo._json_default) + "\n", encoding="utf-8")
    run_type = "Metadata preflight" if report["mode"] == "preflight" else "Scenario execution"
    lines = [
        "# Track 4 — FoundryIQ", "",
        f"Run: {run_type} | Status: `{report['status']}` | UTC: {report['startedAt']}", "",
        "Work IQ uses a separately authenticated Track 2 user. Review the retrieved evidence before presenting.", "",
        f"Architecture: `{report.get('knowledgeRetrieval', 'not-recorded')}`.", "",
        "## Preflight", "",
    ]
    for name, check in report.get("knowledgeSetup", {}).items():
        lines.extend([f"- Setup {name}: `{check['status']}`", ""])
        if check.get("error"):
            lines.extend([live_demo.markdown_literal(check["error"]), ""])
    if target := report.get("foundryTarget"):
        lines.extend([f"Foundry: `{target['resourceGroup']}` / `{target['account']}` / "
                      f"`{target['deployment']}` (`{target['modelVersion']}`, {target['sku']}).", ""])
    for name, check in report["preflight"].items():
        lines.extend([f"- {name}: `{check['status']}`", ""])
        if check.get("error"):
            lines.extend([live_demo.markdown_literal(check["error"]), ""])
    lines.extend(["## Fabric SQL + Ontology + GraphModel + Work IQ + WebIQ synthesis", ""])
    if not report["scenarios"]:
        lines.extend(["Not run: " + ", ".join(report["plannedScenarios"]), ""])
    for row in report["scenarios"]:
        lines.extend([f"### {row['scenarioId']} — {row['status']}", ""])
        lines.extend([f"Synthesis: `{row['synthesisStatus']}`", ""])
        for key in ("question", "answer", "limitations", "error", "synthesisError", "conversationCleanupError"):
            if row.get(key):
                lines.extend([live_demo.markdown_literal(row[key]), ""])
        if row.get("foundryAgent"):
            lines.extend(["Foundry Prompt Agent:", "", live_demo.markdown_literal(
                json.dumps(row["foundryAgent"], ensure_ascii=False, indent=2)
            ), ""])
        if "nativeGroundingStatus" in row:
            lines.extend([
                f"Remote execution: `{row.get('agentExecutionStatus', 'not-recorded')}`.",
                f"Native grounding: `{row['nativeGroundingStatus']}`.",
                f"Evidence validation: `{row['evidenceValidation']}`.",
                f"Metric validation: `{row['metricValidation']}`.", "",
            ])
            if row.get("nativeGrounding") is not None:
                lines.extend(["Returned native grounding:", "", live_demo.markdown_literal(
                    json.dumps(row["nativeGrounding"], ensure_ascii=False, indent=2)
                ), ""])
        for source, value in row.get("sources", {}).items():
            lines.append(f"- {source}: `{value['status']}`")
            if value.get("error"):
                lines.extend(["", live_demo.markdown_literal(value["error"]), ""])
        for source in ("ontology", "workIQ", "web"):
            for activity in row.get(source, {}).get("activity", []):
                if activity.get("warning"):
                    lines.extend([
                        "", f"Native retrieval warning ({source}, activity {activity['id']}):",
                        live_demo.markdown_literal(activity["warning"]), "",
                    ])
        if row.get("fabric"):
            fabric = row["fabric"]
            lines.extend(["", f"Fabric `{fabric['queryId']}`: {len(fabric['rows'])} rows (see `demo.json`).", ""])
        if row.get("ontology"):
            ontology = row["ontology"]
            lines.extend(["", "Ontology retrieval:", ""])
            lines.extend([live_demo.markdown_literal(
                f"Knowledge base: {ontology['knowledgeBase']}\n"
                f"Source: {ontology['knowledgeSource']}\n"
                f"Identity: {ontology['identity']}\nQuery: {ontology['query']}"
            ), ""])
            for activity in ontology["activity"]:
                lines.extend(["Activity:", "", live_demo.markdown_literal(
                    json.dumps(activity, ensure_ascii=False, indent=2)
                ), ""])
            for ref in ontology["references"]:
                lines.extend([live_demo.markdown_literal(
                    f"[{ref['citationId']}] reference {ref['id']}, activity {ref['activitySource']}\n"
                    f"Workspace: {ref['workspaceId']}\nOntology: {ref['ontologyId']}\n"
                    f"Answer: {ref['sourceData']['fabricAnswer']}\n"
                    f"Data:\n{ref['sourceData']['fabricRawData']}"
                ), ""])
        if row.get("graph"):
            graph = row["graph"]
            lines.extend(["", "GraphModel GQL:", "", live_demo.markdown_literal(
                f"[{graph['citationId']}] workspace: {graph['workspaceId']}\n"
                f"GraphModel: {graph['graphModelId']}\n"
                f"Query template: {graph.get('queryTemplate', graph.get('query', 'not-recorded'))}\n"
                f"Query provenance: {graph.get('queryProvenance', 'direct-fixed-query')}\n"
                f"Rows:\n{json.dumps(graph['rows'], ensure_ascii=False, indent=2)}"
            ), ""])
        if row.get("workIQ"):
            work = row["workIQ"]
            lines.extend(["", "Work IQ retrieval:", "", live_demo.markdown_literal(
                f"Knowledge base: {work['knowledgeBase']}\n"
                f"Source: {work['knowledgeSource']}\n"
                f"Identity: {json.dumps(work['identity'], ensure_ascii=False)}\nQuery: {work['query']}\n"
                f"Citation metadata: {work.get('citationMetadataStatus', 'not-recorded')}"
            ), ""])
            if work.get("citationMetadataStatus") in {"not-provided", "partial"}:
                lines.extend([
                    "Work IQ excerpt IDs cite the returned text. Missing original-document citation "
                    "metadata is not a retrieval failure; inline links do not establish citation flags.", "",
                ])
            for activity in work["activity"]:
                lines.extend(["Activity:", "", live_demo.markdown_literal(
                    json.dumps(activity, ensure_ascii=False, indent=2)
                ), ""])
            for ref in work["references"]:
                links = "\n".join(link["url"] for link in ref["links"])
                lines.extend([live_demo.markdown_literal(
                    f"[{ref['citationId']}] reference {ref['id']}, activity {ref['activitySource']}\n"
                    f"Citation metadata: {ref.get('citationMetadataStatus', 'not-recorded')}\n"
                    f"{ref['text']}\n{links}"
                ), ""])
        citations = row.get("web", {}).get("citations", [])
        if citations:
            lines.append("")
            for cite in citations:
                details = f"{cite['id']}: {cite['title']}\n{cite['url']}"
                if cite.get("observedAt"):
                    details += f"\n{cite['observedAt']}"
                lines.extend([
                    live_demo.markdown_literal(details), "",
                ])
    (directory / "demo.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=SCENARIOS, help="Run one scenario instead of Q1–Q5.")
    parser.add_argument(
        "--interactive", action="store_true",
        help="Allow one account-selection/MFA recovery for the preapproved Work IQ user; never grant consent.",
    )
    parser.add_argument("--legacy-direct", action="store_true",
                        help="Explicit diagnostic only: use the former direct SQL/GQL pipeline; not full-demo acceptance.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preflight-only", action="store_true", help="Check identity and resource metadata without running retrieval, models or SQL.")
    mode.add_argument("--prepare-knowledge", action="store_true", help="Create missing definitions on the existing Search service; do not grant permissions.")
    mode.add_argument(
        "--provision", type=UUID, metavar="SUBSCRIPTION_ID",
        help="Create or reuse the dedicated Foundry IQ stack in this subscription, then run the scenarios.",
    )
    parser.add_argument("--confirm-tenant", help="Exact selected Search tenant UUID; required for --prepare-knowledge.")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/track4"))
    args = parser.parse_args()
    if (args.provision or args.prepare_knowledge) and not args.legacy_direct:
        parser.error("--provision and --prepare-knowledge are legacy diagnostics; use tools.provision_track4_agent for the new stack.")
    try:
        original_env = dict(os.environ)
        env_config.load_env()
        if args.prepare_knowledge and (
            not args.confirm_tenant or args.confirm_tenant != auth.require_search_identity().tenant
        ):
            raise ValueError("Pass --confirm-tenant with the exact configured Search tenant UUID.")
        if args.confirm_tenant and not args.prepare_knowledge:
            raise ValueError("--confirm-tenant requires --prepare-knowledge.")
    except ValueError as error:
        print(f"Track 4 configuration blocked: {error}", file=sys.stderr)
        return 1
    now = datetime.now(timezone.utc)
    report = run(
        now, scenario=args.scenario, preflight_only=args.preflight_only, provision_subscription=args.provision,
        prepare_env=original_env if args.prepare_knowledge else None, interactive=args.interactive,
        legacy_direct=args.legacy_direct,
    )
    path = save_report(report, args.output_dir, now)
    summary = {"status": report["status"], "report": str(path)}
    if "knowledgeSetup" in report:
        summary["knowledgeSetup"] = report["knowledgeSetup"]
    print(json.dumps(summary))
    return 0 if report["status"] in ("ready", "succeeded") else 1


if __name__ == "__main__":
    from tools import sql_runtime

    raise SystemExit(sql_runtime.run(
        main, enabled="--legacy-direct" in sys.argv[1:] and "--preflight-only" not in sys.argv[1:],
    ))
