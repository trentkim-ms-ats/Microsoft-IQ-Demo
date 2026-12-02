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
    env_config, fabric_graph, foundry_ontology, foundry_workiq, live_demo,
    provision_foundry_iq as search, provision_track3_foundry as provisioning, webiq,
)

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
    actual = len(fabric["rows"])
    expected = FIXTURE_COUNTS[scenario]
    if fabric["status"] != "succeeded" or actual != expected:
        raise live_demo.LiveServiceError(f"{scenario}: the original workshop fixture must return {expected} rows, got {actual}.")
    return fabric


def _fabric_ready(identity):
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
        raise live_demo.LiveServiceError(f"{scenario}: Work IQ returned no usable cited evidence.")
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


def _prepare_sources(identity, original_env):
    steps = {name: {"status": "not-run"} for name in ("search", "ontology", "workIQ")}

    def existing_search():
        if any(
            key in original_env and not original_env[key].strip()
            for key in ("FOUNDRY_IQ_SEARCH_ENDPOINT", "IQ_SEARCH_PRINCIPAL_ID")
        ):
            raise ValueError("Unset empty process overrides for the verified Search settings; .env may be blank.")
        target = search.Target.from_environment(ontology_only=True)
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
        assertion = foundry_workiq.acquire_assertion(app)
        action = search.ensure_workiq(target, identity, model, app, credential)
        return assertion, action

    if ontology_action:
        steps["workIQ"], approved = _check(approved_workiq)
        if approved:
            assertion, steps["workIQ"]["status"] = approved
            return steps, assertion
    return steps, None


def run(now, *, scenario=None, preflight_only=False, provision_subscription=None, prepare_env=None):
    selected = (scenario,) if scenario else SCENARIOS
    dedicated = _dedicated_target(provision_subscription) if provision_subscription else None
    if dedicated and preflight_only:
        raise ValueError("Provisioning cannot be combined with a read-only preflight.")
    if prepare_env is not None and (preflight_only or dedicated):
        raise ValueError("Preparing knowledge requires an existing deployment and a scenario run.")
    preflight = {}
    preflight["identity"], identity = _check(auth.require_separate_identity)
    preflight["catalog"], specs = _check(lambda: webiq.load_specs("demo", now, 7))
    foundry = target = ontology_target = graph_target = workiq_target = None
    fixture = {}
    ontology_fixture = {}
    graph_fixture = {}
    workiq_fixture = {}
    assertion = None
    setup = None
    if identity:
        preflight["fabric"], target = _check(lambda: _fabric_ready(identity))
        preflight["graph"], graph_target = _check(
            lambda: fabric_graph.verify_target(identity, fabric_graph.GraphTarget.from_environment())
        )
        if prepare_env is not None and target and graph_target:
            setup, assertion = _prepare_sources(identity, prepare_env)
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
            lambda: foundry_workiq.acquire_assertion(workiq_target)
        )
        if not assertion:
            return report
        for scenario_id in selected:
            check, workiq = _check(lambda: _read_workiq(identity, workiq_target, assertion, scenario_id))
            preflight[f"workIQ.{scenario_id}"] = check
            if workiq:
                check["references"] = len(workiq["references"])
                workiq_fixture[scenario_id] = workiq
        if len(workiq_fixture) != len(selected):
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
            lambda: foundry_workiq.acquire_assertion(workiq_target)
        )
        if not assertion:
            return report

    model, respond = foundry
    for scenario in selected:
        web = live_demo.collect_web_evidence(scenario, specs[scenario], model, respond)
        try:
            ontology_result = _retrieval_result(lambda: (
                ontology_fixture[scenario] if scenario in ontology_fixture
                else foundry_ontology.retrieve(
                    identity, ontology_target, live_demo._scenario(scenario)["ontologyQuery"]
                )
            ), "The Ontology source")
            graph_result = _retrieval_result(lambda: (
                graph_fixture[scenario] if scenario in graph_fixture
                else fabric_graph.retrieve(identity, graph_target, scenario)
            ), "The GraphModel")
            workiq_result = _retrieval_result(lambda: (
                workiq_fixture[scenario] if scenario in workiq_fixture
                else foundry_workiq.retrieve(identity, workiq_target, assertion, scenario)
            ), "Work IQ")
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
        for key in ("question", "answer", "limitations", "error", "synthesisError"):
            if row.get(key):
                lines.extend([live_demo.markdown_literal(row[key]), ""])
        for source, value in row.get("sources", {}).items():
            lines.append(f"- {source}: `{value['status']}`")
            if value.get("error"):
                lines.extend(["", live_demo.markdown_literal(value["error"]), ""])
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
                f"GraphModel: {graph['graphModelId']}\nQuery: {graph['query']}\n"
                f"Rows:\n{json.dumps(graph['rows'], ensure_ascii=False, indent=2)}"
            ), ""])
        if row.get("workIQ"):
            work = row["workIQ"]
            lines.extend(["", "Work IQ retrieval:", "", live_demo.markdown_literal(
                f"Knowledge base: {work['knowledgeBase']}\n"
                f"Source: {work['knowledgeSource']}\n"
                f"Identity: {json.dumps(work['identity'], ensure_ascii=False)}\nQuery: {work['query']}"
            ), ""])
            for activity in work["activity"]:
                lines.extend(["Activity:", "", live_demo.markdown_literal(
                    json.dumps(activity, ensure_ascii=False, indent=2)
                ), ""])
            for ref in work["references"]:
                links = "\n".join(link["url"] for link in ref["links"])
                lines.extend([live_demo.markdown_literal(
                    f"[{ref['citationId']}] reference {ref['id']}, activity {ref['activitySource']}\n"
                    f"{ref['text']}\n{links}"
                ), ""])
        citations = row.get("web", {}).get("citations", [])
        if citations:
            lines.append("")
            for cite in citations:
                lines.extend([
                    live_demo.markdown_literal(f"{cite['id']}: {cite['title']}\n{cite['url']}\n{cite['observedAt']}"), "",
                ])
    (directory / "demo.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=SCENARIOS, help="Run one scenario instead of Q1–Q5.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preflight-only", action="store_true", help="Check identity and resource metadata without running retrieval, models or SQL.")
    mode.add_argument("--prepare-knowledge", action="store_true", help="Create missing definitions on the existing Search service; do not grant permissions.")
    mode.add_argument(
        "--provision", type=UUID, metavar="SUBSCRIPTION_ID",
        help="Create or reuse the dedicated Foundry IQ stack in this subscription, then run the scenarios.",
    )
    parser.add_argument("--confirm-tenant", help="Exact Azure tenant UUID; required for --prepare-knowledge.")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/track4"))
    args = parser.parse_args()
    try:
        original_env = dict(os.environ)
        env_config.load_env()
        if args.prepare_knowledge and (
            not args.confirm_tenant or args.confirm_tenant != str(UUID(os.environ.get("IQ_AZURE_TENANT_ID", "")))
        ):
            raise ValueError("Pass --confirm-tenant with the exact configured Azure tenant UUID.")
        if args.confirm_tenant and not args.prepare_knowledge:
            raise ValueError("--confirm-tenant requires --prepare-knowledge.")
    except ValueError as error:
        print(f"Track 4 configuration blocked: {error}", file=sys.stderr)
        return 1
    now = datetime.now(timezone.utc)
    report = run(
        now, scenario=args.scenario, preflight_only=args.preflight_only, provision_subscription=args.provision,
        prepare_env=original_env if args.prepare_knowledge else None,
    )
    path = save_report(report, args.output_dir, now)
    summary = {"status": report["status"], "report": str(path)}
    if "knowledgeSetup" in report:
        summary["knowledgeSetup"] = report["knowledgeSetup"]
    print(json.dumps(summary))
    return 0 if report["status"] in ("ready", "succeeded") else 1


if __name__ == "__main__":
    raise SystemExit(main())
