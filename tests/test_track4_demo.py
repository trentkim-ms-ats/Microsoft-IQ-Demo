import base64
import io
import json
import os
import re
import sys
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import UUID

from tests.test_foundry_workiq import TARGET as WORKIQ_TARGET, response as native_workiq_response
from tools import live_demo, run_track4_demo as track4
from tools.metric_contract import expected_metrics

NOW = datetime(2026, 11, 22, tzinfo=timezone.utc)
WORKSPACE = "00000000-0000-0000-0000-000000000001"
LAKEHOUSE = "00000000-0000-0000-0000-000000000002"
SERVER = "example.datawarehouse.fabric.microsoft.com"
DATABASE = "Workshop Lakehouse"
SUBSCRIPTION = UUID("a9737323-1111-2222-3333-444455556666")


def live_response(text, urls=()):
    output = []
    if urls:
        output.append({"type": "web_search_call", "status": "completed"})
    output.append({
        "type": "message", "role": "assistant", "status": "completed",
        "content": [{
            "type": "output_text", "text": text,
            "annotations": [{"type": "url_citation", "title": url, "url": url} for url in urls],
        }],
    })
    return {"id": "resp_test", "status": "completed", "output": output}


def ontology_evidence():
    return {
        "status": "succeeded", "query": "relationship query", "identity": "demo@example.com",
        "knowledgeBase": "demo-kb", "knowledgeSource": "demo-ontology",
        "activity": [{
            "type": "fabricOntology", "id": 1, "knowledgeSourceName": "demo-ontology",
            "queryTime": "2026-11-29T00:00:00Z",
            "fabricOntologyArguments": {"search": "find linked orders"},
        }],
        "references": [{
            "citationId": "ontology-1", "id": "0", "activitySource": 1,
            "workspaceId": WORKSPACE, "ontologyId": LAKEHOUSE,
            "sourceData": {"fabricAnswer": "Order relates to Customer", "fabricRawData": "order,customer\n1,2"},
        }],
    }


def graph_evidence(scenario):
    return {
        "status": "succeeded", "scenarioId": scenario, "citationId": "graph-1",
        "workspaceId": WORKSPACE, "graphModelId": LAKEHOUSE, "identity": "azure@example.com",
        "query": "MATCH (a)-[r]->(b) RETURN a, b LIMIT 5",
        "rows": [{"order_id": "O1", "customer_id": "C1"}],
    }


def workiq_evidence(scenario):
    return {
        "status": "succeeded", "scenarioId": scenario, "query": "Find existing messages",
        "knowledgeBase": "work-kb", "knowledgeSource": "work-source",
        "identity": {"tenantId": "m365-tenant", "userObjectId": "m365-user", "loginHint": "work@example.com"},
        "activity": [{"type": "workIQ", "id": 2, "knowledgeSourceName": "work-source"}],
        "references": [{
            "citationId": "workiq-1", "id": "ref", "activitySource": 2,
            "text": "A workshop message", "links": [{"id": "source", "url": "https://work.example/doc"}],
        }],
    }


def answer_with_citations(scenario, ontology="ontology-1"):
    return (
        f"Demo [sql-{scenario}] [{ontology}] [graph-1] "
        f"[workiq-1] [WEB-{scenario}-01]"
    )


def synthesis_response(body, text):
    evidence = json.loads(body["input"])
    ids = re.findall(r"\[([^\]]+)\]", text)
    if "sql-" + evidence["scenarioId"] not in ids:
        return live_response("{}")
    catalog = evidence["excerptCatalog"]
    payload = {
        "metricRows": [{"rowIndex": 0, "values": evidence["fabric"]["rows"][0]}],
        "observations": [
            {"citationId": citation, "quote": catalog.get(citation, {"text": "unknown"})["text"][:1200]}
            for citation in ids if not citation.startswith("sql-")
        ],
    }
    return live_response(json.dumps(payload, ensure_ascii=False))


@contextmanager
def mock_new_sources(*, calls=None, graph_error=None, workiq_error=None, auth_error=None):
    def graph(identity, target, key):
        if calls is not None:
            calls.append(f"graph:{key}")
        if graph_error:
            raise graph_error
        return graph_evidence(key)

    def workiq(identity, target, assertion, key):
        if calls is not None:
            calls.append(f"workIQ:{key}")
        if workiq_error:
            raise workiq_error
        return workiq_evidence(key)

    def authenticate(target, *, interactive=False):
        if calls is not None:
            calls.append("workIQ-auth")
        if auth_error:
            raise auth_error
        return "in-memory-assertion"

    with (
        patch.object(track4.fabric_graph.GraphTarget, "from_environment", return_value=Mock()),
        patch.object(track4.fabric_graph, "verify_target", return_value=Mock()),
        patch.object(track4.fabric_graph, "retrieve", side_effect=graph) as graph_retrieve,
        patch.object(track4.foundry_workiq.WorkIQTarget, "from_environment", return_value=Mock()),
        patch.object(track4.foundry_workiq, "verify_target", return_value=Mock()),
        patch.object(track4.foundry_workiq, "acquire_assertion", side_effect=authenticate),
        patch.object(track4.foundry_workiq, "retrieve", side_effect=workiq) as workiq_retrieve,
    ):
        yield graph_retrieve, workiq_retrieve


class Track4DemoTests(unittest.TestCase):
    def setUp(self):
        # Retained diagnostic pipeline; the new default has separate agent tests.
        patcher = patch.object(track4, "run", wraps=track4._run_legacy)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_unified_provision_checks_all_native_evidence_before_paid_model_creation(self):
        for missing_web in (False, True):
            events = []

            def retrieve(identity, target, assertion, scenario, spec):
                events.append("native")
                return {
                    "ontology": ontology_evidence(), "workIQ": workiq_evidence(scenario),
                    "web": {"status": "no-evidence" if missing_web else "succeeded", "scenarioId": scenario,
                            "citations": [{"id": "WEB-Q1-01", "url": "https://public.example", "title": "Source",
                                           "text": "Native web grounding"}], "answer": "Native web grounding"},
                }

            def prepare(*args):
                events.append("paid-model")
                return "model", lambda body: synthesis_response(body, answer_with_citations("Q1"))

            with (
                patch.dict(os.environ, {"FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE": "unified-kb"}, clear=True),
                patch.object(track4.auth, "require_separate_identity", return_value=Mock()),
                patch.object(track4, "_fabric_ready", return_value=(SERVER, DATABASE)),
                patch.object(track4.fabric_graph.GraphTarget, "from_environment"),
                patch.object(track4.fabric_graph, "verify_target"),
                patch.object(track4, "_read_graph", return_value=graph_evidence("Q1")),
                patch.object(track4, "_read_fixture", return_value={
                    "queryId": "Q1", "status": "succeeded", "rows": expected_metrics()["Q1"],
                }),
                patch.object(track4.foundry_knowledge.KnowledgeTarget, "from_environment"),
                patch.object(track4.foundry_knowledge, "verify_target"),
                patch.object(track4.foundry_knowledge, "retrieve", side_effect=retrieve) as native,
                patch.object(track4.foundry_workiq, "acquire_assertion", return_value="memory-only"),
                patch.object(track4, "_prepare_dedicated_foundry", side_effect=prepare) as paid,
                patch.object(track4, "_verify_inference", return_value="resp"),
                patch.object(live_demo, "collect_web_evidence") as web,
            ):
                report = track4.run(NOW, scenario="Q1", provision_subscription=SUBSCRIPTION)
            native.assert_called_once()
            web.assert_not_called()
            self.assertEqual(events, ["native"] if missing_web else ["native", "paid-model"])
            self.assertEqual(report["status"], "blocked" if missing_web else "succeeded")
            self.assertEqual(paid.call_count, 0 if missing_web else 1)

    def test_unified_pipeline_uses_one_native_call_per_scenario_without_legacy_fallback(self):
        for failed, text_only in ((False, False), (True, False), (False, True)):
            def retrieve(identity, target, assertion, scenario, spec):
                if failed:
                    raise live_demo.LiveServiceError("Native source token exchange failed")
                work = workiq_evidence(scenario)
                if text_only:
                    payload = native_workiq_response()
                    payload["references"][0]["sourceData"]["parts"].pop()
                    work = track4.foundry_workiq.parse_response(payload, WORKIQ_TARGET, scenario)
                return {
                    "ontology": ontology_evidence(), "workIQ": work,
                    "web": {"status": "succeeded", "scenarioId": scenario,
                            "citations": [{"id": f"WEB-{scenario}-01", "url": "https://public.example/source",
                                           "title": "Source", "text": "Native web grounding"}],
                            "answer": "Native web grounding"},
                }

            def respond(body):
                self.assertNotIn("tools", body)
                scenario = json.loads(body["input"])["scenarioId"]
                return synthesis_response(body, answer_with_citations(scenario))

            with (
                patch.dict(os.environ, {"FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE": "unified-kb"}, clear=True),
                patch.object(track4.auth, "require_separate_identity", return_value=Mock()),
                patch.object(track4, "_fabric_ready", return_value=(SERVER, DATABASE)),
                patch.object(track4.fabric_graph.GraphTarget, "from_environment"),
                patch.object(track4.fabric_graph, "verify_target"),
                patch.object(track4.fabric_graph, "retrieve", side_effect=lambda i, t, s: graph_evidence(s)),
                patch.object(track4.foundry_knowledge.KnowledgeTarget, "from_environment"),
                patch.object(track4.foundry_knowledge, "verify_target"),
                patch.object(track4.foundry_knowledge, "retrieve", side_effect=retrieve) as native,
                patch.object(track4.foundry_workiq, "acquire_assertion", return_value="memory-only"),
                patch.object(track4.foundry_workiq, "retrieve") as work,
                patch.object(track4.foundry_ontology, "retrieve") as ontology,
                patch.object(live_demo, "collect_web_evidence") as web,
                patch.object(live_demo, "prepare_separate_foundry", return_value=("model", respond)),
                patch.object(live_demo, "_fabric_query", side_effect=lambda s, **k: {
                    "queryId": s, "rows": expected_metrics()[s], "status": "succeeded",
                }),
            ):
                report = track4.run(NOW)
            self.assertEqual(report["knowledgeRetrieval"], "unified")
            self.assertEqual(native.call_count, 5)
            self.assertEqual(report["status"], "incomplete" if failed else "succeeded")
            if text_only:
                for row in report["scenarios"]:
                    self.assertEqual(row["sources"]["workIQ"]["status"], "succeeded")
                    self.assertEqual(row["workIQ"]["citationMetadataStatus"], "not-provided")
                    self.assertEqual(row["synthesisStatus"], "succeeded")
            for spy in (work, ontology, web):
                spy.assert_not_called()
            self.assertNotIn("memory-only", json.dumps(report))

    def test_native_ontology_probe_runs_without_workiq_consent_but_does_not_pass_track4(self):
        setup = {
            "search": {"status": "reused"}, "ontology": {"status": "applied"},
            "workIQ": {"status": "blocked", "error": "Consent unavailable"},
        }
        with (
            patch.object(track4.auth, "require_separate_identity", return_value=Mock()),
            patch.object(track4, "_fabric_ready", return_value=(SERVER, DATABASE)),
            patch.object(track4.fabric_graph.GraphTarget, "from_environment"),
            patch.object(track4.fabric_graph, "verify_target"),
            patch.object(track4.foundry_ontology.OntologyTarget, "from_environment"),
            patch.object(track4.foundry_ontology, "verify_target"),
            patch.object(track4.foundry_workiq.WorkIQTarget, "from_environment", side_effect=ValueError("No approval")),
            patch.object(track4, "_prepare_sources", return_value=(setup, None)),
            patch.object(live_demo, "prepare_separate_foundry", return_value=("model", Mock())),
            patch.object(track4, "_verify_inference", return_value="resp_test") as inference,
            patch.object(track4, "_read_ontology", return_value=ontology_evidence()) as retrieve,
            patch.object(track4.foundry_workiq, "acquire_assertion") as login,
            patch.object(live_demo, "run_separate") as synthesis,
        ):
            result = track4.run(NOW, prepare_env={})
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["scenarios"], [])
        self.assertEqual(result["preflight"]["ontology.Q1"]["references"], 1)
        self.assertEqual(result["knowledgeSetup"]["workIQ"]["status"], "blocked")
        retrieve.assert_called_once()
        inference.assert_called_once()
        login.assert_not_called()
        synthesis.assert_not_called()

    def test_preparing_sources_does_not_request_workiq_consent_without_preview_approval(self):
        identity = Mock(tenant=WORKSPACE)
        with (
            patch.dict(os.environ, {"FOUNDRY_IQ_SEARCH_ENDPOINT": "existing", "IQ_SEARCH_PRINCIPAL_ID": LAKEHOUSE}, clear=True),
            patch.object(track4.search.Target, "from_environment", return_value=Mock()) as target,
            patch.object(track4.search, "require_dedicated_group"),
            patch.object(track4.search, "verify_knowledge_service", return_value=(LAKEHOUSE, {"model": "existing"})),
            patch.object(track4.search, "ensure_ontology", return_value="reused") as ontology,
            patch.object(track4.foundry_workiq, "acquire_assertion") as login,
            patch.object(track4.search, "ensure_workiq") as workiq,
        ):
            result, assertion = track4._prepare_sources(identity, {})
        self.assertIsNone(assertion)
        self.assertEqual(result["ontology"]["status"], "reused")
        self.assertIn("IQ_WORKIQ_PREVIEW_ACK", result["workIQ"]["error"])
        ontology.assert_called_once_with(target.return_value, identity, {"model": "existing"})
        workiq.assert_not_called()
        login.assert_not_called()

    def test_missing_identity_records_blocked_report_without_service_calls(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(track4.auth, "cli_json") as az,
            patch.object(live_demo, "_json_request") as http,
            tempfile.TemporaryDirectory() as folder,
        ):
            report = track4.run(NOW)
            path = track4.save_report(report, Path(folder), NOW)
            self.assertEqual(json.loads(path.read_text()), report)
            markdown = path.with_suffix(".md").read_text()
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["preflight"]["foundry"]["status"], "not-run")
        self.assertIn("IQ_AZURE_TENANT_ID", markdown)
        self.assertIn("Not run: Q1, Q2, Q3, Q4, Q5", markdown)
        az.assert_not_called()
        http.assert_not_called()

    def test_disabled_subscription_is_rejected_before_model_calls(self):
        identity = track4.auth.AzureDemoIdentity("tenant", "demo@example.com")
        with (
            patch.dict(os.environ, {"AZURE_OPENAI_SUBSCRIPTION": "selected"}, clear=True),
            patch.object(track4.auth, "require_separate_identity", return_value=identity),
            patch.object(track4, "_fabric_ready", return_value=(SERVER, DATABASE)),
            patch.object(track4.auth, "cli_json", return_value={
                "tenantId": "tenant", "user": {"name": "demo@example.com"}, "state": "Disabled",
            }) as az,
            patch.object(live_demo, "_post_foundry_response") as post,
        ):
            report = track4.run(NOW)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("not Enabled", report["preflight"]["foundry"]["error"])
        az.assert_called_once_with("account", "show", "--subscription", "selected")
        post.assert_not_called()

    def test_fabric_target_uses_selected_lakehouse_metadata_only(self):
        item = {
            "type": "Lakehouse", "id": LAKEHOUSE, "workspaceId": WORKSPACE, "displayName": DATABASE,
            "properties": {"sqlEndpointProperties": {"provisioningStatus": "Success", "connectionString": SERVER}},
        }
        identity = Mock()
        with (
            patch.dict(os.environ, {
                "FABRIC_WORKSPACE_ID": WORKSPACE, "FABRIC_LAKEHOUSE_ID": LAKEHOUSE,
                "FABRIC_SQL_SERVER": "unrelated.invalid", "FABRIC_SQL_DATABASE": "other",
            }, clear=True),
            patch.object(live_demo, "_json_request", return_value=item) as get,
        ):
            self.assertEqual(track4._fabric_ready(identity), (SERVER, DATABASE))
            get.assert_called_once_with(
                f"{track4.FABRIC_API}/v1/workspaces/{WORKSPACE}/lakehouses/{LAKEHOUSE}",
                token=identity.token.return_value, no_redirect=True,
            )
            item["properties"]["sqlEndpointProperties"]["connectionString"] += ".invalid"
            with self.assertRaisesRegex(ValueError, "valid SQL endpoint"):
                track4._fabric_ready(identity)

    def _run_pipeline(self, *, fail=False, scenario=None, ontology_status="succeeded", cite=True,
                      answer=None, ontology_payload=None, ontology_error=None,
                      graph_status="succeeded", workiq_status="succeeded",
                      graph_error=None, workiq_error=None, empty_graph=False, empty_workiq=False,
                      interactive=False, workiq_payload=None):
        web_requests = []
        synthesis = {}
        identity = Mock()

        def respond(body):
            if "tools" in body:
                web_requests.append(body)
                if fail and len(web_requests) == 1:
                    return live_response("not grounded")
                return live_response(body["input"], ["https://public.example/source"])
            self.assertFalse(body["store"])
            evidence = json.loads(body["input"])
            synthesis[evidence["scenarioId"]] = evidence
            if fail and evidence["scenarioId"] == "Q3":
                return {"id": "incomplete", "status": "incomplete", "output": []}
            text = answer if answer is not None else answer_with_citations(
                evidence["scenarioId"], ontology="ontology-1" if cite else "ontology-absent"
            )
            return synthesis_response(body, text)

        def fabric(scenario, *, azure, target):
            self.assertIs(azure, identity)
            self.assertEqual(target, (SERVER, DATABASE))
            if fail and scenario == "Q2":
                raise live_demo.LiveServiceError("SQL is unavailable")
            return {
                "queryId": scenario, "status": "succeeded", "rows": expected_metrics()[scenario],
                "identity": "azure@example.com",
            }

        def workiq(identity, target, assertion, key):
            if workiq_error:
                raise workiq_error
            data = workiq_payload if workiq_payload is not None else workiq_evidence(key)
            return {
                **data, "status": workiq_status,
                "references": [] if empty_workiq else data["references"],
            }

        with (
            patch.object(track4.auth, "require_separate_identity", return_value=identity),
            patch.object(live_demo, "prepare_separate_foundry", return_value=("model", respond)) as prepare,
            patch.object(track4, "_fabric_ready", return_value=(SERVER, DATABASE)),
            patch.object(track4.foundry_ontology.OntologyTarget, "from_environment", return_value=Mock()),
            patch.object(track4.foundry_ontology, "verify_target", return_value=Mock()),
            patch.object(track4.fabric_graph.GraphTarget, "from_environment", return_value=Mock()),
            patch.object(track4.fabric_graph, "verify_target", return_value=Mock()),
            patch.object(track4.foundry_workiq.WorkIQTarget, "from_environment", return_value=Mock()),
            patch.object(track4.foundry_workiq, "verify_target", return_value=Mock()),
            patch.object(track4.foundry_workiq, "acquire_assertion", return_value="in-memory-assertion") as signin,
            patch.object(
                track4.fabric_graph, "retrieve", side_effect=(
                    graph_error if graph_error else
                    lambda identity, target, key: {
                        **graph_evidence(key), "status": graph_status,
                        "rows": [] if empty_graph else graph_evidence(key)["rows"],
                    }
                ),
            ) as graph_query,
            patch.object(
                track4.foundry_workiq, "retrieve", side_effect=workiq,
            ) as workiq_query,
            patch.object(
                track4.foundry_ontology, "retrieve", side_effect=ontology_error,
                return_value=ontology_payload if ontology_payload is not None else {
                    **ontology_evidence(), "status": ontology_status,
                },
            ) as ontology,
            patch.object(live_demo, "_fabric_query", side_effect=fabric) as sql,
            patch.object(live_demo, "_work_search") as graph,
            patch.object(live_demo, "_web_search") as second_search,
        ):
            preflight = track4.run(NOW, scenario=scenario, preflight_only=True, interactive=interactive)
            self.assertEqual(preflight["status"], "ready")
            prepare.assert_called_once_with(identity, allow_services_endpoint=True)
            sql.assert_not_called()
            graph_query.assert_not_called()
            workiq_query.assert_not_called()
            signin.assert_not_called()
            self.assertFalse(web_requests or synthesis)
            report = track4.run(NOW, scenario=scenario, interactive=interactive)
            self.assertEqual(signin.call_args.kwargs["interactive"], interactive)
        graph.assert_not_called()
        second_search.assert_not_called()
        selected = [scenario] if scenario else list(track4.SCENARIOS)
        self.assertEqual(ontology.call_count, len(selected))
        self.assertEqual(
            [call.args[2] for call in ontology.call_args_list],
            [live_demo._scenario(key)["ontologyQuery"] for key in selected],
        )
        self.assertEqual([call.args[0] for call in sql.call_args_list], selected)
        self.assertEqual([call.args[2] for call in graph_query.call_args_list], selected)
        self.assertEqual([call.args[3] for call in workiq_query.call_args_list], selected)
        self.assertNotIn("in-memory-assertion", json.dumps(report))
        specs = track4.webiq.load_specs("demo", NOW, 7)
        self.assertEqual([request["input"] for request in web_requests], [specs[key]["query"] for key in selected])
        return report, synthesis

    def test_standalone_scenarios_collect_all_sources_and_keep_identities_separate(self):
        report, synthesis = self._run_pipeline()
        self.assertEqual(report["status"], "succeeded")
        self.assertEqual(set(synthesis), set(track4.SCENARIOS))
        for row in report["scenarios"]:
            evidence = synthesis[row["scenarioId"]]
            self.assertEqual(evidence["web"], row["web"])
            self.assertEqual(evidence["sources"]["workIQ"]["status"], "succeeded")
            self.assertEqual(evidence["sources"]["graph"]["status"], "succeeded")
            self.assertEqual(evidence["sources"]["ontology"]["status"], "succeeded")
            self.assertEqual(evidence["ontology"]["references"][0]["citationId"], "ontology-1")
            self.assertNotIn("identity", evidence["fabric"])
            self.assertNotIn("identity", evidence["ontology"])
            self.assertNotIn("identity", evidence["sources"]["ontology"]["data"])
            self.assertNotIn("identity", evidence["graph"])
            self.assertNotIn("identity", evidence["workIQ"])
            self.assertNotIn("identity", evidence["sources"]["workIQ"]["data"])
            self.assertNotIn("https://work.example/doc", json.dumps(evidence))
            self.assertEqual(row["ontology"]["identity"], "demo@example.com")
            self.assertEqual(row["workIQ"]["identity"]["loginHint"], "work@example.com")
            self.assertEqual(row["identityMode"], "separately-authenticated-users")
            self.assertEqual(row["foundryResponseId"], "resp_test")

    def test_single_scenario_does_not_query_the_other_four(self):
        report, synthesis = self._run_pipeline(scenario="Q3")
        self.assertEqual(report["status"], "succeeded")
        self.assertEqual(report["plannedScenarios"], ["Q3"])
        self.assertEqual(list(synthesis), ["Q3"])

    def test_text_only_native_workiq_allows_synthesis_and_reports_its_boundary(self):
        payload = native_workiq_response()
        text = "See [workshop](https://tenant.sharepoint.com/sites/demo/doc)."
        payload["references"][0]["sourceData"]["parts"] = [{"text": text}]
        work = track4.foundry_workiq.parse_response(payload, WORKIQ_TARGET, "Q1")
        report, synthesis = self._run_pipeline(scenario="Q1", workiq_payload=work)
        row = report["scenarios"][0]
        self.assertEqual(report["status"], "succeeded")
        self.assertEqual(row["sources"]["workIQ"]["status"], "succeeded")
        self.assertEqual(row["synthesisStatus"], "succeeded")
        self.assertEqual(synthesis["Q1"]["excerptCatalog"]["workiq-1"]["text"], text)
        self.assertEqual(synthesis["Q1"]["workIQ"]["citationMetadataStatus"], "not-provided")
        self.assertEqual(synthesis["Q1"]["workIQ"]["references"][0]["links"], [])
        self.assertNotIn("isCitedInResponse", json.dumps(row))
        self.assertNotIn("isSourceFiltered", json.dumps(row))
        self.assertIn("Original-document citation metadata was not supplied", row["answer"])
        with tempfile.TemporaryDirectory() as folder:
            path = track4.save_report(report, Path(folder), NOW)
            saved = json.loads(path.read_text())
            markdown = path.with_suffix(".md").read_text()
        self.assertEqual(saved["scenarios"][0]["workIQ"]["citationMetadataStatus"], "not-provided")
        self.assertIn("Citation metadata: not-provided", markdown)
        self.assertIn("Missing original-document citation metadata is not a retrieval failure", markdown)
        self.assertIn(text, markdown)

    def test_explicit_interactive_run_authenticates_the_query_user_only_when_needed(self):
        report, _ = self._run_pipeline(scenario="Q1", interactive=True)
        self.assertEqual(report["status"], "succeeded")

    def test_interactive_cli_option_reaches_the_scenario_runner(self):
        with (
            patch.object(sys, "argv", ["run_track4_demo", "--scenario", "Q1", "--interactive"]),
            patch.object(sys, "stdout", io.StringIO()),
            patch.object(track4.env_config, "load_env"),
            patch.object(track4, "run", return_value={"status": "succeeded"}) as run,
            patch.object(track4, "save_report", return_value=Path("demo.json")),
        ):
            self.assertEqual(track4.main(), 0)
        self.assertTrue(run.call_args.kwargs["interactive"])
        self.assertEqual(run.call_args.kwargs["scenario"], "Q1")

    def test_scenario_retrieves_from_configured_knowledge_base(self):
        claims = {"aud": "https://search.azure.com", "scp": "user_impersonation"}
        payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
        token = f"header.{payload}.signature"
        identity = Mock(account="demo@example.com")
        identity.token.return_value = token
        requests = []
        synthesis = []
        source_data = ontology_evidence()

        def search(request, timeout):
            requests.append((request.get_method(), request.full_url, timeout))
            self.assertEqual(request.get_header("Authorization"), f"Bearer {token}")
            if "/retrieve?" in request.full_url:
                self.assertEqual(request.get_header("X-ms-query-source-authorization"), token)
                body = json.loads(request.data)
                self.assertEqual(body["messages"][0]["content"][0]["text"],
                                 live_demo._scenario("Q1")["ontologyQuery"])
                response_data = {
                    "activity": source_data["activity"],
                    "references": [{
                        "type": "fabricOntology", "id": "0", "activitySource": 1,
                        "workspaceId": WORKSPACE, "ontologyId": LAKEHOUSE,
                        "sourceData": source_data["references"][0]["sourceData"],
                    }],
                }
            elif "/knowledgesources(" in request.full_url:
                response_data = {
                    "name": "demo-ontology", "kind": "fabricOntology",
                    "fabricOntologyParameters": {"workspaceId": WORKSPACE, "ontologyId": LAKEHOUSE},
                }
            else:
                response_data = {"name": "demo-kb", "knowledgeSources": [{"name": "demo-ontology"}]}
            response = Mock(status=200)
            response.headers = {"Content-Type": "application/json"}
            response.read.return_value = json.dumps(response_data).encode()
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            return response

        def respond(body):
            if "tools" in body:
                return live_response("Public context", ["https://public.example/source"])
            synthesis.append(json.loads(body["input"]))
            return synthesis_response(body, answer_with_citations("Q1"))

        opener = Mock()
        opener.open.side_effect = search
        env = {
            "FOUNDRY_IQ_SEARCH_ENDPOINT": "https://demo.search.windows.net",
            "FOUNDRY_IQ_KNOWLEDGE_BASE": "demo-kb",
            "FOUNDRY_IQ_ONTOLOGY_SOURCE": "demo-ontology",
            "FABRIC_WORKSPACE_ID": WORKSPACE,
            "FABRIC_ONTOLOGY_ID": LAKEHOUSE,
        }
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(track4.auth, "require_separate_identity", return_value=identity),
            patch.object(track4, "_fabric_ready", return_value=(SERVER, DATABASE)),
            patch.object(live_demo, "prepare_separate_foundry", return_value=("model", respond)),
            mock_new_sources(),
            patch.object(live_demo, "_fabric_query", return_value={
                "status": "succeeded", "queryId": "Q1", "rows": expected_metrics()["Q1"],
                "identity": identity.account,
            }),
            patch.object(live_demo.urllib.request, "build_opener", return_value=opener),
        ):
            report = track4.run(NOW, scenario="Q1")
        self.assertEqual([item[0] for item in requests], ["GET", "GET", "POST"])
        self.assertEqual(requests[-1][2], 130)
        self.assertEqual(report["status"], "succeeded")
        self.assertEqual(report["scenarios"][0]["ontology"]["references"][0]["citationId"], "ontology-1")
        self.assertNotIn("identity", synthesis[0]["ontology"])

    def test_live_failures_are_isolated_and_never_reported_as_synthesis_success(self):
        report, synthesis = self._run_pipeline(fail=True)
        self.assertEqual(report["status"], "incomplete")
        rows = {row["scenarioId"]: row for row in report["scenarios"]}
        self.assertEqual(rows["Q1"]["sources"]["web"]["status"], "failed")
        self.assertEqual(rows["Q2"]["sources"]["fabric"]["status"], "failed")
        self.assertEqual(rows["Q3"]["synthesisStatus"], "failed")
        self.assertEqual(set(synthesis), {"Q3", "Q4", "Q5"})
        self.assertEqual(rows["Q5"]["synthesisStatus"], "succeeded")

    def test_ontology_no_evidence_blocks_synthesis(self):
        report, synthesis = self._run_pipeline(scenario="Q1", ontology_status="no-evidence")
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["scenarios"][0]["sources"]["ontology"]["status"], "no-evidence")
        self.assertEqual(report["scenarios"][0]["synthesisStatus"], "not-run")
        self.assertFalse(synthesis)

    def test_synthesis_without_ontology_citation_fails(self):
        report, _ = self._run_pipeline(scenario="Q1", cite=False)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["scenarios"][0]["synthesisStatus"], "failed")
        self.assertIn("unknown evidence", report["scenarios"][0]["synthesisError"])

    def test_synthesis_rejects_unknown_ontology_citations(self):
        for answer in (
            answer_with_citations("Q1", ontology="ontology-2"),
            answer_with_citations("Q1", ontology="ontology-1] and [ontology-2"),
        ):
            with self.subTest(answer=answer):
                report, _ = self._run_pipeline(scenario="Q1", answer=answer)
            result = report["scenarios"][0]
            self.assertEqual(result["synthesisStatus"], "failed")
            self.assertNotIn(answer, result["answer"])

    def test_missing_references_or_transport_error_blocks_synthesis(self):
        cases = (
            {"ontology_payload": {**ontology_evidence(), "references": []}},
            {"ontology_error": OSError("Search connection failed")},
        )
        for kwargs in cases:
            with self.subTest(kwargs=kwargs):
                report, synthesis = self._run_pipeline(scenario="Q1", **kwargs)
            result = report["scenarios"][0]
            self.assertEqual(result["sources"]["ontology"]["status"], "failed")
            self.assertEqual(result["synthesisStatus"], "not-run")
            self.assertFalse(synthesis)

    def test_graph_or_workiq_failures_block_synthesis(self):
        cases = (
            ({"graph_status": "no-evidence"}, "graph", "no-evidence"),
            ({"graph_error": OSError("Graph unavailable")}, "graph", "failed"),
            ({"empty_graph": True}, "graph", "failed"),
            ({"workiq_status": "no-evidence"}, "workIQ", "no-evidence"),
            ({"workiq_error": OSError("Work IQ unavailable")}, "workIQ", "failed"),
            ({"empty_workiq": True}, "workIQ", "failed"),
        )
        for kwargs, source, status in cases:
            with self.subTest(source=source, kwargs=kwargs):
                report, synthesis = self._run_pipeline(scenario="Q1", **kwargs)
                result = report["scenarios"][0]
                self.assertEqual(result["sources"][source]["status"], status)
                self.assertEqual(result["synthesisStatus"], "not-run")
                self.assertFalse(synthesis)

    def test_synthesis_requires_valid_citations_for_every_evidence_class(self):
        valid = answer_with_citations("Q1")
        for source in ("sql-Q1", "ontology-1", "graph-1", "workiq-1", "WEB-Q1-01"):
            for replacement in ("", source + "-unknown"):
                with self.subTest(source=source, replacement=replacement):
                    report, _ = self._run_pipeline(
                        scenario="Q1", answer=valid.replace(f"[{source}]", f"[{replacement}]")
                    )
                    self.assertEqual(report["scenarios"][0]["synthesisStatus"], "failed")

    def test_synthesis_rejects_an_unknown_citation_class(self):
        answer = answer_with_citations("Q1") + " [fabric-1]"
        report, _ = self._run_pipeline(scenario="Q1", answer=answer)
        result = report["scenarios"][0]
        self.assertEqual(result["synthesisStatus"], "failed")
        self.assertIn("unknown evidence", result["synthesisError"])
        self.assertNotIn(answer, result["answer"])

    def test_markdown_report_exposes_activity_and_reference_evidence(self):
        report, _ = self._run_pipeline(scenario="Q1")
        warning = "1 retrieved document had title or content truncated to fit per-document size limits."
        report["scenarios"][0]["workIQ"]["activity"][0]["warning"] = warning
        with tempfile.TemporaryDirectory() as folder:
            path = track4.save_report(report, Path(folder), NOW)
            markdown = path.with_suffix(".md").read_text()
            saved = json.loads(path.read_text())
        for text in ('"type": "fabricOntology"', '"search": "find linked orders"',
                     "2026-11-29T00:00:00Z", "[ontology-1]", "order,customer", "demo@example.com",
                     "GraphModel GQL", "[graph-1]", "MATCH (a)", "Work IQ retrieval",
                     "[workiq-1]", "https://work.example/doc"):
            with self.subTest(text=text):
                self.assertIn(text, markdown)
        self.assertEqual(saved["scenarios"][0]["ontology"]["activity"][0]["id"], 1)
        self.assertIn("Native retrieval warning (workIQ, activity 2):", markdown)
        self.assertIn(warning, markdown)
        self.assertEqual(saved["scenarios"][0]["workIQ"]["activity"][0]["warning"], warning)

    def test_native_web_report_does_not_require_a_page_observation_timestamp(self):
        report, _ = self._run_pipeline(scenario="Q1")
        citation = report["scenarios"][0]["web"]["citations"][0]
        citation.pop("observedAt")
        with tempfile.TemporaryDirectory() as folder:
            path = track4.save_report(report, Path(folder), NOW)
            markdown = path.with_suffix(".md").read_text()
        self.assertIn(citation["url"], markdown)
        self.assertNotIn("None", markdown)

    def test_provisioned_run_reuses_checked_live_rows_and_ignores_shared_foundry_settings(self):
        identity = Mock()
        calls = []

        def sql(scenario, *, azure, target):
            calls.append(f"sql:{scenario}")
            self.assertIs(azure, identity)
            self.assertEqual(target, (SERVER, DATABASE))
            return {"status": "succeeded", "queryId": scenario, "identity": "demo@example.com",
                    "rows": expected_metrics()[scenario]}

        def provision(target, user):
            calls.append("provision")
            self.assertEqual(target.track, "foundryiq")
            self.assertIs(user, identity)

        def invoke(endpoint, body, *, azure, subscription, rate_limit_wait):
            self.assertEqual(endpoint, "https://iq-foundryiq-a97373231111.services.ai.azure.com/openai/v1")
            self.assertEqual(subscription, str(SUBSCRIPTION))
            self.assertIs(azure, identity)
            self.assertFalse(body["store"])
            if body.get("tools"):
                return live_response("Public context", ["https://public.example/source"])
            if body["input"] == "Reply with OK only.":
                calls.append("smoke")
                return live_response("OK")
            evidence = json.loads(body["input"])
            self.assertNotIn("identity", evidence["fabric"])
            self.assertEqual(len(evidence["fabric"]["rows"]), track4.FIXTURE_COUNTS[evidence["scenarioId"]])
            return synthesis_response(body, answer_with_citations(evidence["scenarioId"]))

        with (
            patch.dict(os.environ, {"AZURE_OPENAI_ENDPOINT": "https://track3.openai.azure.com"}, clear=True),
            patch.object(track4.auth, "require_separate_identity", return_value=identity),
            patch.object(track4, "_fabric_ready", return_value=(SERVER, DATABASE)),
            patch.object(track4.foundry_ontology.OntologyTarget, "from_environment", return_value=Mock()),
            patch.object(track4.foundry_ontology, "verify_target", return_value=Mock()),
            patch.object(track4.foundry_ontology, "retrieve", return_value=ontology_evidence()) as retrieve,
            mock_new_sources(calls=calls) as (graph_retrieve, workiq_retrieve),
            patch.object(live_demo, "_fabric_query", side_effect=sql),
            patch.object(track4.provisioning, "provision", side_effect=provision),
            patch.object(live_demo, "_azure_foundry_responses", side_effect=invoke),
            patch.object(live_demo, "prepare_separate_foundry") as shared,
            patch.object(live_demo, "_work_search") as graph,
        ):
            report = track4.run(NOW, provision_subscription=SUBSCRIPTION)
        shared.assert_not_called()
        graph.assert_not_called()
        self.assertEqual(
            calls,
            [f"sql:{scenario}" for scenario in track4.SCENARIOS]
            + [f"graph:{scenario}" for scenario in track4.SCENARIOS]
            + ["workIQ-auth"]
            + [f"workIQ:{scenario}" for scenario in track4.SCENARIOS]
            + ["provision", "smoke"],
        )
        self.assertEqual(report["status"], "succeeded")
        self.assertEqual(report["preflight"]["inference"]["responseId"], "resp_test")
        self.assertEqual(report["preflight"]["fabricSQL.Q5"]["rows"], 81)
        self.assertEqual(retrieve.call_count, 5)
        self.assertEqual(graph_retrieve.call_count, 5)
        self.assertEqual(workiq_retrieve.call_count, 5)
        self.assertEqual(report["preflight"]["ontology.Q1"]["references"], 1)

    def test_provision_rejects_bad_fixture_or_standalone_key_before_azure_writes(self):
        for credentials, gate in (({}, "fabricSQL.Q1"), ({"AZURE_OPENAI_API_KEY": "unused"}, "foundryCredentials")):
            with (
                self.subTest(gate=gate), patch.dict(os.environ, credentials, clear=True),
                patch.object(track4.auth, "require_separate_identity"),
                patch.object(track4, "_fabric_ready", return_value=(SERVER, DATABASE)),
                patch.object(track4.foundry_ontology.OntologyTarget, "from_environment", return_value=Mock()),
                patch.object(track4.foundry_ontology, "verify_target", return_value=Mock()),
                mock_new_sources(),
                patch.object(live_demo, "_fabric_query", return_value={"status": "succeeded", "rows": [{"wrong": 1}]}),
                patch.object(track4.provisioning, "provision") as provision,
                patch.object(live_demo, "_azure_foundry_responses") as respond,
            ):
                report = track4.run(NOW, scenario="Q1", provision_subscription=SUBSCRIPTION)
                self.assertEqual(report["status"], "blocked")
                self.assertEqual(report["preflight"][gate]["status"], "blocked")
                provision.assert_not_called()
                respond.assert_not_called()

    def test_provision_requires_ontology_before_azure_writes(self):
        for failure in ("definition", "no-evidence", "retrieval-error"):
            with (
                self.subTest(failure=failure),
                patch.dict(os.environ, {}, clear=True),
                patch.object(track4.auth, "require_separate_identity"),
                patch.object(track4, "_fabric_ready", return_value=(SERVER, DATABASE)),
                patch.object(track4.foundry_ontology.OntologyTarget, "from_environment", return_value=Mock()),
                mock_new_sources(),
                patch.object(
                    track4.foundry_ontology, "verify_target", return_value=Mock(),
                    side_effect=track4.auth.AzureContextError("Invalid source") if failure == "definition" else None,
                ),
                patch.object(
                    track4.foundry_ontology, "retrieve",
                    return_value={**ontology_evidence(), "status": "no-evidence", "references": []},
                    side_effect=live_demo.LiveServiceError("Search unavailable") if failure == "retrieval-error" else None,
                ) as retrieve,
                patch.object(live_demo, "_fabric_query", return_value={
                    "status": "succeeded", "queryId": "Q1", "rows": expected_metrics()["Q1"],
                }),
                patch.object(track4.provisioning, "provision") as provision,
                patch.object(live_demo, "_azure_foundry_responses") as respond,
            ):
                report = track4.run(NOW, scenario="Q1", provision_subscription=SUBSCRIPTION)
                self.assertEqual(report["status"], "blocked")
                gate = "ontology" if failure == "definition" else "ontology.Q1"
                self.assertEqual(report["preflight"][gate]["status"], "blocked")
                if failure == "definition":
                    retrieve.assert_not_called()
                provision.assert_not_called()
                respond.assert_not_called()

    def test_provision_requires_graph_and_workiq_before_azure_writes(self):
        cases = (
            ({"graph_error": live_demo.LiveServiceError("Graph unavailable")}, "graph.Q1"),
            ({"auth_error": live_demo.LiveServiceError("Sign-in failed")}, "workIQAuthentication"),
            ({"workiq_error": live_demo.LiveServiceError("Work IQ unavailable")}, "workIQ.Q1"),
        )
        for failure, gate in cases:
            with (
                self.subTest(gate=gate), patch.dict(os.environ, {}, clear=True),
                patch.object(track4.auth, "require_separate_identity"),
                patch.object(track4, "_fabric_ready", return_value=(SERVER, DATABASE)),
                patch.object(track4.foundry_ontology.OntologyTarget, "from_environment", return_value=Mock()),
                patch.object(track4.foundry_ontology, "verify_target", return_value=Mock()),
                patch.object(track4.foundry_ontology, "retrieve", return_value=ontology_evidence()),
                mock_new_sources(**failure),
                patch.object(live_demo, "_fabric_query", return_value={
                    "status": "succeeded", "queryId": "Q1", "rows": expected_metrics()["Q1"],
                }),
                patch.object(track4.provisioning, "provision") as provision,
                patch.object(live_demo, "_azure_foundry_responses") as respond,
            ):
                report = track4.run(NOW, scenario="Q1", provision_subscription=SUBSCRIPTION)
                self.assertEqual(report["status"], "blocked")
                self.assertEqual(report["preflight"][gate]["status"], "blocked")
                provision.assert_not_called()
                respond.assert_not_called()

    def test_inference_smoke_retries_role_propagation_but_not_invalid_requests(self):
        pending = live_demo.LiveHttpError("HTTP 401: PermissionDenied", 401, None)
        with patch.object(track4.time, "sleep") as sleep:
            respond = Mock(side_effect=[pending, live_response("OK")])
            self.assertEqual(track4._verify_inference("model", respond), "resp_test")
            sleep.assert_called_once_with(15)

            for error in (live_demo.LiveHttpError("HTTP 400: InvalidRequest", 400, None), pending):
                with self.subTest(error=error):
                    respond = Mock(side_effect=error)
                    with self.assertRaises(live_demo.LiveHttpError):
                        track4._verify_inference("model", respond)
                    self.assertEqual(respond.call_count, 7 if error is pending else 1)

    def test_shared_stack_ownership_tags_cannot_be_reused_by_track4(self):
        target = track4._dedicated_target(SUBSCRIPTION)
        with (
            patch.object(track4.auth, "token_claims", return_value={"oid": str(SUBSCRIPTION)}),
            patch.object(track4.provisioning.Target, "arm", return_value={"state": "Enabled"}) as arm,
            patch.object(track4.provisioning.Target, "az", side_effect=[
                "Registered", True, {"tags": {"iq-demo-track": "webiq"}, "location": "eastus"},
            ]) as az,
            self.assertRaisesRegex(ValueError, "without the foundryiq tag"),
        ):
            track4.provisioning.provision(target, Mock(account="demo@example.com"))
        self.assertEqual([call.args[0] for call in arm.call_args_list], ["get"])
        self.assertEqual([call.args[:2] for call in az.call_args_list],
                         [("provider", "show"), ("group", "exists"), ("group", "show")])
