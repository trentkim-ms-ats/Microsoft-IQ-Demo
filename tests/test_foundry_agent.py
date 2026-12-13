import contextlib
import copy
import json
import os
import unittest
from datetime import datetime, timezone
from dataclasses import replace
from unittest.mock import Mock, patch

from tests.test_track4_demo import ontology_evidence, workiq_evidence, live_response
from tools import azure_demo_auth as auth, foundry_agent as agent, foundry_knowledge as knowledge
from tools import diagnose_track4_agent as diagnostic
from tools import live_demo, metric_contract, run_track4_demo as track4, run_demo, provision_track4_agent as provision

RESOURCE = "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/answer/providers/Microsoft.CognitiveServices/accounts/answer/projects/demo"
TARGET = agent.AgentTarget("https://answer.services.ai.azure.com/api/projects/demo", RESOURCE,
                           "iq-demo-track4-server", "gpt-6.2-sol", "1",
                           mcp_endpoint="https://iq-track4-test.azurewebsites.net/mcp",
                           mcp_connection="iq-demo-track4-mcp", transport="adapter")


def evidence(scenario):
    return {
        "fabric": {"status": "succeeded", "queryId": scenario, "rows": copy.deepcopy(metric_contract.expected_metrics()[scenario]),
                   "citationId": f"sql-{scenario}"},
        "ontology": ontology_evidence(),
        "graph": {"status": "succeeded", "scenarioId": scenario, "citationId": "graph-1", "rows": [{"order_id": "O1"}]},
        "workIQ": workiq_evidence(scenario) | {"citationMetadataStatus": "not-provided"},
        "web": {"status": "succeeded", "scenarioId": scenario, "answer": "Public background",
                "citations": [{"id": f"WEB-{scenario}-01", "text": "Public background"}]},
    }


def tool_response(scenario):
    return {"status": "completed", "id": "resp_tool", "output": [
        {"type": "mcp_approval_request", "name": agent.TOOL_NAME, "server_label": agent.SERVER_LABEL,
         "id": "mcpr_approved", "arguments": json.dumps({"scenarioId": scenario})},
    ]}


def final_response(scenario, *, data=None, mutate=None):
    data = evidence(scenario) if data is None else data
    checked = agent.scenario_evidence(scenario, data)
    catalog = agent.model_evidence(checked)
    selection = {
        "metricRows": [{"rowIndex": 0, "values": copy.deepcopy(catalog["fabric"]["rows"][0])}],
        "observations": [{"citationId": key, "quote": value["text"][:1200]}
                         for key, value in catalog["excerptCatalog"].items()],
    }
    if mutate:
        mutate(selection)
    final = live_response(json.dumps(selection))
    final["output"].insert(0, {
        "type": "mcp_call", "name": agent.TOOL_NAME, "server_label": agent.SERVER_LABEL, "id": "mcp_executed",
        "approval_request_id": "mcpr_approved", "arguments": json.dumps({"scenarioId": scenario}),
        "output": json.dumps({"schemaVersion": 1, "scenarioId": scenario, "evidence": data, "modelEvidence": catalog}),
    })
    return final


class FoundryAgentTests(unittest.TestCase):
    def run_agent(self, scenario, *, final=None, cleanup=None):
        with patch.object(agent.AgentTarget, "request", side_effect=[
            {"id": "conv_demo"}, tool_response(scenario), final if final is not None else final_response(scenario),
            {"deleted": True} if cleanup is None else cleanup,
        ]) as request, patch.object(knowledge, "retrieve", side_effect=AssertionError("Local KB bypass")) as local:
            result = agent.invoke(Mock(), TARGET, scenario)
        local.assert_not_called()
        return result, request.call_args_list

    def test_q1_q5_approve_remote_mcp_without_sending_local_evidence_or_credentials(self):
        for scenario in ("Q1", "Q2", "Q3", "Q4", "Q5"):
            with self.subTest(scenario=scenario):
                result, requests = self.run_agent(scenario)
                self.assertEqual(result["synthesisStatus"], "succeeded")
                self.assertEqual(result["foundryAgent"]["toolExecution"], "server-side-mcp")
                first, final = requests[1].kwargs["body"], requests[2].kwargs["body"]
                self.assertEqual(first["agent_reference"], final["agent_reference"])
                self.assertEqual(final["previous_response_id"], "resp_tool")
                self.assertNotIn("conversation", final)
                self.assertNotIn("model", first)
                self.assertEqual(final["input"], [{
                    "type": "mcp_approval_response", "approval_request_id": "mcpr_approved", "approve": True,
                }])
                self.assertNotIn("function_call_output", json.dumps(final))
                self.assertEqual(requests[-1].kwargs["method"], "DELETE")

    def test_failed_approval_inspects_persisted_tool_error_without_hiding_original_failure(self):
        target = diagnostic.DiagnosticTarget(**TARGET.__dict__)
        failure = live_demo.LiveHttpError("HTTP 400: tool_user_error", 400, None)
        decision = {"type": "mcp_approval_response", "approval_request_id": "mcpr_approved", "approve": True}
        items = {"data": [
            {"type": "message", "content": "private-prompt"},
            {"type": "mcp_call", "output": json.dumps({"isError": True, "content": [
                {"type": "text", "text": '{"code":"PermissionDenied","message":"HTTP 403 Unauthorized; private-token"}'},
            ]})},
        ], "has_more": False}
        with patch.object(live_demo, "_json_request", side_effect=[failure, (items, 200, {})]) as request, \
                self.assertRaises(live_demo.LiveHttpError) as caught:
            target.request(Mock(), "/openai/v1/responses", method="POST",
                           body={"conversation": "conv_test", "input": [decision]})
        self.assertIs(caught.exception, failure)
        self.assertIn("/conversations/conv_test/items?limit=100", request.call_args.args[0])
        result = target.requests[0]["failedConversation"]
        self.assertEqual(result["itemTypes"], {"message": 1, "mcp_call": 1})
        self.assertIn("PermissionDenied", result["toolErrors"][0]["codes"])
        self.assertEqual(result["toolErrors"][0]["httpStatuses"], [403])
        self.assertNotIn("private", json.dumps(target.requests))

        target.requests.clear()
        with patch.object(live_demo, "_json_request", side_effect=[
            failure, ({"data": [], "has_more": True}, 200, {}),
        ]), self.assertRaises(live_demo.LiveHttpError) as caught:
            target.request(Mock(), "/openai/v1/responses", method="POST",
                           body={"conversation": "conv_test", "input": [decision]})
        self.assertIs(caught.exception, failure)
        self.assertEqual(target.requests[0]["failedConversation"]["status"], "unavailable")

    def test_wrong_server_tool_scenario_extra_arguments_and_multiple_approvals_stop_before_execution(self):
        for mutation in ("wrong-name", "wrong-server", "bad-json", "other-scenario", "extra", "duplicate", "empty-id"):
            initial = tool_response("Q1")
            call = initial["output"][0]
            if mutation == "wrong-name":
                call["name"] = "direct_sql"
            elif mutation == "wrong-server":
                call["server_label"] = "external"
            elif mutation == "bad-json":
                call["arguments"] = "{"
            elif mutation == "other-scenario":
                call["arguments"] = '{"scenarioId":"Q2"}'
            elif mutation == "extra":
                call["arguments"] = '{"scenarioId":"Q1","sql":"DROP TABLE x"}'
            elif mutation == "duplicate":
                initial["output"].append(copy.deepcopy(call))
            else:
                call["id"] = ""
            with self.subTest(mutation=mutation), patch.object(agent.AgentTarget, "request", side_effect=[
                {"id": "conv_demo"}, initial, {"deleted": True},
            ]) as request, self.assertRaises(live_demo.LiveServiceError):
                agent.invoke(Mock(), TARGET, "Q1")
            self.assertEqual(request.call_count, 3)

    def test_invalid_metric_or_excerpt_fails_and_retains_returned_evidence(self):
        for mutate in (
            lambda value: value["observations"].pop(),
            lambda value: value["metricRows"][0]["values"].update(campaign_id="invented"),
            lambda value: value.update(narrative="Made up cause"),
        ):
            result, _ = self.run_agent("Q1", final=final_response("Q1", mutate=mutate))
            self.assertEqual(result["status"], "partial")
            self.assertEqual(result["synthesisStatus"], "failed")
            self.assertIn("fabric", result)

    def test_missing_trace_or_tool_output_is_unverified_not_a_fabric_or_workiq_failure(self):
        for no_trace in (True, False):
            final = final_response("Q1")
            if no_trace:
                final["output"].pop(0)
            else:
                final["output"][0].pop("output")
            result, _ = self.run_agent("Q1", final=final)
            self.assertEqual(result["status"], "unverified")
            self.assertFalse(result["acceptanceEligible"])
            self.assertNotIn("synthesisError", result)

    def test_failed_remote_call_wrong_approval_and_local_function_fallback_are_rejected(self):
        for kind in ("remote-error", "wrong-approval", "local-function", "multiple-calls"):
            final = final_response("Q1")
            if kind == "remote-error":
                final["output"][0]["error"] = {"code": "CapacityLimitExceeded"}
            elif kind == "wrong-approval":
                final["output"][0]["approval_request_id"] = "someone_else"
            elif kind == "local-function":
                final["output"].append({"type": "function_call"})
            else:
                final["output"].append(copy.deepcopy(final["output"][0]))
            with self.subTest(kind=kind), self.assertRaises(live_demo.LiveServiceError):
                self.run_agent("Q1", final=final)

    def test_cleanup_failure_is_not_success_and_preserves_primary_failure(self):
        result, _ = self.run_agent("Q1", cleanup={"deleted": False})
        self.assertEqual(result["status"], "partial")
        self.assertIn("conversationCleanupError", result)
        with patch.object(agent.AgentTarget, "request", side_effect=[
            {"id": "conv_demo"}, live_demo.LiveServiceError("CapacityLimitExceeded"),
            live_demo.LiveServiceError("cleanup denied"),
        ]), self.assertRaisesRegex(live_demo.LiveServiceError, "CapacityLimitExceeded; conversation cleanup also failed"):
            agent.invoke(Mock(), TARGET, "Q1")

    def test_wrong_project_mcp_endpoint_or_unpinned_version_is_rejected_locally(self):
        values = {
            "FOUNDRY_MCP_TRANSPORT": "adapter",
            "FOUNDRY_PROJECT_ENDPOINT": TARGET.endpoint, "FOUNDRY_PROJECT_RESOURCE_ID": RESOURCE,
            "FOUNDRY_MCP_ENDPOINT": TARGET.mcp_endpoint, "AZURE_OPENAI_SUBSCRIPTION": RESOURCE.split("/")[2],
            "AZURE_RESOURCE_GROUP": "answer", "AZURE_AI_ACCOUNT_NAME": "answer",
            "AZURE_OPENAI_MODEL": TARGET.model, "FOUNDRY_AGENT_VERSION": "1",
        }
        with patch.dict(os.environ, values, clear=True):
            self.assertEqual(agent.AgentTarget.from_environment(), TARGET)
            for key, bad in (
                ("FOUNDRY_AGENT_VERSION", ""), ("FOUNDRY_AGENT_VERSION", "latest"),
                ("FOUNDRY_PROJECT_ENDPOINT", TARGET.endpoint + "?token=secret"),
                ("FOUNDRY_MCP_ENDPOINT", "http://localhost/mcp"), ("AZURE_AI_ACCOUNT_NAME", "different"),
            ):
                with self.subTest(key=key), patch.dict(os.environ, {key: bad}), self.assertRaises(ValueError):
                    agent.AgentTarget.from_environment()

    def test_registered_definition_is_mcp_only_and_pins_the_connection(self):
        self.assertEqual(TARGET.definition["tools"][0]["type"], "mcp")
        self.assertEqual(TARGET.definition["tools"][0]["project_connection_id"], RESOURCE + "/connections/iq-demo-track4-mcp")
        payload = {"name": TARGET.name, "version": "1", "status": "active", "definition": TARGET.definition}
        with patch.object(agent.AgentTarget, "request", return_value=payload):
            self.assertEqual(agent.verify_target(Mock(), TARGET), TARGET)
        for change in ("extra-tool", "wrong-version", "inactive", "active-harness"):
            bad = copy.deepcopy(payload)
            if change == "extra-tool":
                bad["definition"]["tools"].append({"type": "web_search"})
            elif change == "wrong-version":
                bad["version"] = "2"
            elif change == "active-harness":
                bad["definition"]["harness"] = {"type": "unexpected"}
            else:
                bad["status"] = "creating"
            with self.subTest(change=change), patch.object(agent.AgentTarget, "request", return_value=bad), self.assertRaises(ValueError):
                agent.verify_target(Mock(), TARGET)

    def test_definition_mismatch_reports_field_names_without_exposing_values(self):
        payload = {"name": TARGET.name, "version": TARGET.version, "status": "active",
                   "definition": copy.deepcopy(TARGET.definition)}
        payload["definition"]["instructions"] = "private instruction"
        payload["definition"]["tools"][0]["server_url"] = "private endpoint"
        with patch.object(agent.AgentTarget, "request", return_value=payload), \
                self.assertRaises(auth.AzureContextError) as caught:
            agent.verify_target(Mock(), TARGET)
        self.assertIn("definition.instructions", str(caught.exception))
        self.assertIn("definition.tools", str(caught.exception))
        self.assertNotIn("private", str(caught.exception))

    def test_auto_approval_is_rejected_with_explicit_reason(self):
        payload = {"name": TARGET.name, "version": TARGET.version, "status": "active",
                   "definition": copy.deepcopy(TARGET.definition)}
        payload["definition"]["tools"][0]["require_approval"] = "never"
        with patch.object(agent.AgentTarget, "request", return_value=payload), \
                self.assertRaises(auth.AzureContextError) as caught:
            agent.verify_target(Mock(), TARGET)
        self.assertIn("remote=never, required=always", str(caught.exception))


class NativeFoundryAgentTests(unittest.TestCase):
    target = replace(
        TARGET, name="iq-demo-track4-native", transport="native", mcp_connection="iq-demo-native-kb",
        mcp_endpoint="https://search.search.windows.net/knowledgebases/iq-demo-agent-kb/mcp?api-version=2026-11-01-preview",
    )

    def responses(self, scenario, *, output=None, diagnostic=None):
        initial = tool_response(scenario)
        initial["output"][0]["arguments"] = json.dumps({
            "query_variants": [agent.native_question(scenario, diagnostic=diagnostic)],
        })
        final = live_response(json.dumps({"scenarioId": scenario, "answer": "Returned grounding is cited; metrics remain unverified."}))
        final["output"].insert(0, {
            "type": "mcp_call", "name": agent.TOOL_NAME, "server_label": agent.SERVER_LABEL,
            "id": "mcp_native", "approval_request_id": "mcpr_approved",
            "arguments": initial["output"][0]["arguments"],
            "output": json.dumps([{"ref_id": "1", "content": "Native grounding passage."}]) if output is None else output,
        })
        return initial, final

    def invoke(self, scenario, initial, final, *, items=None, diagnostic=None):
        with patch.object(agent.AgentTarget, "request", side_effect=[
            {"id": "conv_native"}, initial, {"data": [], "has_more": False} if items is None else items,
            final, {"deleted": True},
        ]) as request, patch.object(knowledge, "retrieve", side_effect=AssertionError("Local retrieval")), patch.object(
            track4.foundry_workiq, "acquire_assertion", side_effect=AssertionError("Token injection")
        ):
            result = agent.invoke(Mock(), self.target, scenario, diagnostic=diagnostic)
        return result, request.call_args_list

    def test_json_markdown_profile_is_opt_in_and_preserves_strict_v7_definition(self):
        baseline = replace(self.target, version="7")
        candidate = replace(baseline, instruction_profile="json-markdown")
        expected = copy.deepcopy(baseline.definition)
        self.assertEqual(expected["instructions"], agent.INSTRUCTIONS)
        self.assertEqual(candidate.definition, expected | {"instructions": agent.JSON_MARKDOWN_INSTRUCTIONS})
        self.assertIn(agent.Q2_METRIC_INSTRUCTIONS, candidate.definition["instructions"])
        self.assertEqual(candidate.definition["tools"][0]["require_approval"], "always")
        self.assertNotEqual(candidate.fingerprint, baseline.fingerprint)
        record = {"name": baseline.name, "version": "7", "status": "active", "definition": expected}
        with patch.object(agent.AgentTarget, "request", return_value=record):
            agent.verify_target(Mock(), baseline)
            with self.assertRaisesRegex(ValueError, "definition.instructions"):
                agent.verify_target(Mock(), candidate)

    def test_json_markdown_answer_remains_a_normal_json_answer(self):
        initial, final = self.responses("Q1")
        answer = "## 결과\n\n| 항목 | 결과 |\n| --- | --- |\n| 주문 | 확인됨 |\n\n출처 [1]."
        final["output"][-1]["content"][0]["text"] = json.dumps({"scenarioId": "Q1", "answer": answer})
        result, _ = self.invoke("Q1", initial, final)
        self.assertEqual(result["answer"], answer)
        self.assertFalse(result["acceptanceEligible"])

    def test_sql_diagnostic_questions_use_same_agent_and_approve_only_exact_allowlisted_question(self):
        for diagnostic in agent.SQL_DIAGNOSTICS:
            with self.subTest(diagnostic=diagnostic):
                initial, final = self.responses("Q1", diagnostic=diagnostic)
                result, calls = self.invoke("Q1", initial, final, diagnostic=diagnostic)
                question = agent.native_question("Q1", diagnostic=diagnostic)
                self.assertLessEqual(len(question), 400)
                self.assertEqual(calls[1].kwargs["body"]["input"], question)
                self.assertEqual(calls[1].kwargs["body"]["agent_reference"]["version"], self.target.version)
                self.assertEqual(result["question"], question)
                self.assertEqual(result["diagnosticQuestion"], diagnostic)
                self.assertFalse(result["acceptanceEligible"])
                with self.assertRaises(agent.AgentExecutionError):
                    self.invoke("Q1", initial, final)

    def test_sql_diagnostics_reject_other_scenarios_adapters_or_unreviewed_questions_before_service_calls(self):
        for target, key, diagnostic in (
            (self.target, "Q2", "order-count"), (TARGET, "Q1", "order-count"),
            (self.target, "Q1", "arbitrary-sql"),
        ):
            with self.subTest(key=key, diagnostic=diagnostic), patch.object(agent.AgentTarget, "request") as request:
                with self.assertRaises(ValueError):
                    agent.invoke(Mock(), target, key, diagnostic=diagnostic)
                request.assert_not_called()

    def test_native_q1_q5_copy_complete_question_and_preserve_native_grounding(self):
        response_format = self.target.definition["text"]["format"]
        self.assertEqual(response_format, {"type": "text"})
        for scenario in ("Q1", "Q2", "Q3", "Q4", "Q5"):
            with self.subTest(scenario=scenario):
                result, calls = self.invoke(scenario, *self.responses(scenario))
                question = calls[1].kwargs["body"]["input"]
                self.assertEqual(question, f"{scenario}: {live_demo._scenario(scenario)['question']}")
                self.assertNotIn("json", question.lower())
                self.assertLessEqual(len(question), 400)
                self.assertEqual(result["nativeGrounding"][0]["content"], "Native grounding passage.")
                self.assertEqual(result["agentExecutionStatus"], "succeeded")
                self.assertEqual(result["status"], "unverified")
                self.assertFalse(result["acceptanceEligible"])
                self.assertNotIn("workIQ", result)
                self.assertNotIn("fabric", result)
                self.assertNotIn("structured_inputs", json.dumps([call.kwargs for call in calls]))
                self.assertEqual(calls[3].kwargs["body"]["conversation"], calls[1].kwargs["body"]["conversation"])
                self.assertNotIn("previous_response_id", calls[3].kwargs["body"])
                self.assertFalse(calls[3].kwargs["body"]["parallel_tool_calls"])
                approval, decision = calls[3].kwargs["body"]["input"]
                self.assertEqual(approval, {
                    "type": "mcp_approval_request", "id": decision["approval_request_id"],
                    "server_label": agent.SERVER_LABEL, "name": agent.TOOL_NAME,
                    "arguments": json.dumps({"query_variants": [question]}),
                })
                self.assertEqual(decision["approve"], True)

    def test_native_q2_does_not_present_ontology_ticket_totals_as_complaint_metrics(self):
        output = json.dumps({"documents": [{
            "content": "shipment_group,shipped_orders,return_orders,ticket_orders,return_rate_pct,ticket_rate_pct\n"
                       "Delayed,666,290,423,43.54,63.51\nOther,1337,257,606,19.22,45.33",
        }]})
        initial, final = self.responses("Q2", output=output)
        result, _ = self.invoke("Q2", initial, final)
        self.assertEqual(result["agentExecutionStatus"], "succeeded")
        self.assertEqual(result["metricValidation"], "blocked-no-authoritative-q2-sql-evidence")
        self.assertEqual(result["metricWarning"], "Ontology ticket_orders is not the SQL COMPLAINT-only metric.")
        self.assertNotIn("423건", result["answer"])
        self.assertNotIn("63.51%", result["answer"])
        self.assertIn("ticket_orders", result["answer"])
        self.assertFalse(result["acceptanceEligible"])

    def test_native_q2_allows_authoritative_sql_metric_columns_without_claiming_validation(self):
        output = json.dumps({"documents": [{
            "content": "delayed,orders_count,returned_orders,complaint_orders,return_rate_pct,complaint_rate_pct\n"
                       "1,666,290,212,43.54,31.83\n0,1337,257,303,19.22,22.66",
        }]})
        initial, final = self.responses("Q2", output=output)
        result, _ = self.invoke("Q2", initial, final)
        self.assertEqual(result["metricValidation"], "unverified-no-independent-source-tables")
        self.assertNotIn("metricWarning", result)

    def test_native_missing_trace_and_output_do_not_manufacture_source_failures(self):
        for missing in ("trace", "output"):
            initial, final = self.responses("Q1")
            if missing == "trace":
                final["output"].pop(0)
            else:
                final["output"][0].pop("output")
            result, _ = self.invoke("Q1", initial, final)
            self.assertEqual(result["nativeGroundingStatus"], "not-returned")
            self.assertEqual(result["agentResponseStatus"], "completed")
            self.assertNotIn("synthesisError", result)
            if missing == "trace":
                self.assertEqual(result["agentExecutionStatus"], "unverified")

    def test_native_plain_text_and_mcp_content_do_not_require_adapter_envelope(self):
        for output in ("Native grounding without an output schema.", json.dumps({
            "content": [{"type": "text", "text": '[{"ref_id":"0","content":"Grounding"}]'}], "isError": False,
        })):
            with self.subTest(output=output):
                result, _ = self.invoke("Q1", *self.responses("Q1", output=output))
                self.assertEqual(result["nativeGroundingStatus"], "provided")
                self.assertEqual(result["evidenceValidation"], "unverified-native-grounding-not-source-execution-records")

    def test_native_text_tool_error_is_not_reported_as_success(self):
        error = "An error occurred invoking 'knowledge_base_retrieve': GatewayTimeout RequestId: example"
        result, _ = self.invoke("Q1", *self.responses("Q1", output=error))
        self.assertEqual(result["agentExecutionStatus"], "failed")
        self.assertEqual(result["nativeGrounding"], error)
        self.assertEqual(result["agentResponseStatus"], "completed")
        self.assertEqual(result["status"], "unverified")

    def test_native_rewritten_other_question_extra_query_or_adapter_arguments_are_not_approved(self):
        for arguments in (
            {"scenarioId": "Q1"}, {"query_variants": [agent.native_question("Q2")]},
            {"query_variants": [agent.native_question("Q1"), "second question"]},
            {"query_variants": [agent.native_question("Q1")], "alwaysQuerySource": True},
        ):
            initial, _ = self.responses("Q1")
            initial["output"][0]["arguments"] = json.dumps(arguments)
            with self.subTest(arguments=arguments), patch.object(agent.AgentTarget, "request", side_effect=[
                {"id": "conv_native"}, initial, {"deleted": True},
            ]) as request, self.assertRaises(live_demo.LiveServiceError):
                agent.invoke(Mock(), self.target, "Q1")
            self.assertEqual(request.call_count, 3)

    def test_native_tool_failures_and_invalid_answers_are_not_unverified_success(self):
        for failure in ("tool", "empty", "answer", "scenario", "invalid-json", "extra-field", "non-string", "missing-answer"):
            initial, final = self.responses("Q1")
            if failure == "tool":
                final["output"][0]["output"] = '{"isError":true,"content":[{"type":"text","text":"failure"}]}'
            elif failure == "empty":
                final["output"][0]["output"] = ""
            elif failure == "invalid-json":
                final["output"][-1]["content"][0]["text"] = '```json\n{"scenarioId":"Q1","answer":"text"}\n```'
            elif failure == "extra-field":
                final["output"][-1]["content"][0]["text"] = '{"scenarioId":"Q1","answer":"text","extra":"rejected"}'
            elif failure == "non-string":
                final["output"][-1]["content"][0]["text"] = '{"scenarioId":"Q1","answer":42}'
            elif failure == "missing-answer":
                final["output"].pop()
            else:
                final["output"][-1]["content"][0]["text"] = json.dumps(
                    {"scenarioId": "Q2" if failure == "scenario" else "Q1", "answer": "" if failure == "answer" else "text"}
                )
            with self.subTest(failure=failure), self.assertRaises(live_demo.LiveServiceError):
                self.invoke("Q1", initial, final)

    def test_empty_answer_preserves_response_ids_types_and_usage_without_grounding_or_reasoning(self):
        initial, final = self.responses("Q1")
        final["output"] = final["output"][:1] + [{"type": "reasoning", "encrypted_content": "private-reasoning"}]
        final["usage"] = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "extra": "private"}
        with self.assertRaises(agent.AgentExecutionError) as raised:
            self.invoke("Q1", initial, final)
        details = raised.exception.diagnostics
        self.assertIn("no answer text", str(raised.exception))
        self.assertEqual(details["stage"], "answer-validation")
        self.assertEqual(details["responses"][-1]["id"], final["id"])
        self.assertEqual(details["responses"][-1]["outputTypes"], ["mcp_call", "reasoning"])
        self.assertEqual(details["responses"][-1]["usage"], {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0})
        self.assertNotIn("private", json.dumps(details))
        self.assertNotIn("Native grounding", json.dumps(details))

    def test_malformed_final_output_still_reports_the_original_validation_error(self):
        initial, final = self.responses("Q1")
        final["output"] = None
        with self.assertRaisesRegex(agent.AgentExecutionError, "invalid final response"):
            self.invoke("Q1", initial, final)

    def test_protocol_diagnostics_change_only_the_named_option_and_reject_non_agent_account_inference(self):
        initial, _ = self.responses("Q1")
        original = {"agent_reference": {"type": "agent_reference", "name": self.target.name,
                                        "version": self.target.version},
                    "conversation": "conv_native", "input": agent.native_question("Q1"), "tool_choice": "required"}
        approval = dict(original, input=[initial["output"][0], {
            "type": "mcp_approval_response", "approval_request_id": "mcpr_approved", "approve": True,
        }])
        for variant in diagnostic.VARIANTS:
            target = diagnostic.DiagnosticTarget(**self.target.__dict__, variant=variant)
            with self.subTest(variant=variant), patch.object(live_demo, "_json_request", return_value=(
                initial, 200, {"Authorization": "never-record", "apim-request-id": "correlation-id"},
            )) as request:
                if variant == "account-agent-reference":
                    with self.assertRaisesRegex(live_demo.LiveServiceError, "did not confirm"):
                        target.request(Mock(), "/openai/v1/responses", method="POST", body=original)
                    sent = request.call_args.kwargs["body"]
                    self.assertNotIn("conversation", sent)
                    self.assertEqual(sent["model"], self.target.model)
                    self.assertEqual(request.call_args.args[0],
                                     "https://answer.services.ai.azure.com/openai/v1/responses")
                else:
                    target.request(Mock(), "/openai/v1/responses", method="POST", body=approval)
                    sent = request.call_args.kwargs["body"]
                    self.assertEqual(sent["conversation"], "conv_native")
                    self.assertEqual(sent["input"], approval["input"])
                    if variant == "approval-tool-choice-none":
                        self.assertEqual(sent["tool_choice"], "none")
                        self.assertNotIn("model", sent)
                    else:
                        self.assertEqual(sent["model"], self.target.model)
                self.assertEqual(sent["agent_reference"], original["agent_reference"])
                self.assertNotIn("never-record", json.dumps(target.requests))
                self.assertNotIn("arguments", json.dumps(target.requests))
        self.assertNotIn("model", original)
        self.assertEqual(approval["tool_choice"], "required")

    def test_source_contract_probe_pins_existing_candidate_without_approving_or_executing_retrieval(self):
        initial, _ = self.responses("Q1")
        initial["model"] = "gpt-6.1-sol"
        initial["output"].insert(0, {
            "type": "mcp_list_tools", "server_label": agent.SERVER_LABEL,
            "tools": [{"name": agent.TOOL_NAME, "input_schema": {
                "type": "object", "properties": {"query_variants": {"type": "array"}},
            }}],
        })
        base = {"name": self.target.knowledge_base, "knowledgeSources": [
            {"name": "ontology"}, {"name": "workiq"}, {"name": "web"}, {"name": "sql"}, {"name": "graph"},
        ]}
        target = Mock(sources={name: name for name in ("ontology", "workiq", "web", "sql", "graph")})
        for mutation in ("none", "wrong-model", "extra-arguments", "no-contract", "cleanup"):
            response = copy.deepcopy(initial)
            if mutation == "wrong-model":
                response["model"] = "another-model"
            elif mutation == "extra-arguments":
                response["output"][-1]["arguments"] = json.dumps({
                    "query_variants": [agent.native_question("Q1")], "sql": "unexpected",
                })
            elif mutation == "no-contract":
                response["output"] = response["output"][1:]
            candidate = replace(self.target, model="gpt-6.1-sol", version="4")
            with self.subTest(mutation=mutation), \
                    patch.object(diagnostic, "_targets", return_value=(candidate, Mock(), Mock())) as targets, \
                    patch.object(provision, "verify_project"), \
                    patch.object(knowledge.KnowledgeTarget, "from_environment", return_value=target), \
                    patch.object(knowledge.foundry_ontology, "_token", return_value="not-recorded"), \
                    patch.object(auth, "search_identity"), \
                    patch.object(live_demo, "_json_request", side_effect=[
                        base, *({"name": name, "kind": name} for name in target.sources),
                    ]) as metadata, \
                    patch.object(diagnostic.DiagnosticTarget, "request", side_effect=[
                        {"id": "conv_source"}, response, {"deleted": mutation != "cleanup"},
                    ]) as request, patch.object(knowledge, "retrieve") as retrieval:
                report = diagnostic.run_source_contract("gpt-6.1-sol", "4", "Q1")
            targets.assert_called_once_with(model="gpt-6.1-sol", version="4")
            self.assertEqual(request.call_count, 3)
            self.assertEqual(request.call_args.kwargs["method"], "DELETE")
            self.assertTrue(all(call.kwargs.get("method", "GET") == "GET" for call in metadata.call_args_list))
            self.assertFalse(report["approvalSubmitted"])
            self.assertFalse(report["retrievalExecuted"])
            self.assertFalse(report["acceptanceEligible"])
            retrieval.assert_not_called()
            self.assertEqual(report["status"], "inspected-without-approval" if mutation == "none" else "blocked")
            if mutation == "none":
                self.assertEqual(report["knowledgeBase"], {
                    **base, "retrievalReasoningEffort": None, "outputMode": None, "retrieveDefaults": None,
                })
                self.assertEqual(report["mcpToolContracts"][0]["tools"], initial["output"][0]["tools"])
                self.assertNotIn("not-recorded", json.dumps(report))

    def test_protocol_probes_stop_after_unconfirmed_cleanup_and_separate_operator_controls(self):
        operator, query = Mock(), Mock()
        identities = []
        initial, final = self.responses("Q1")

        def request(target, identity, path, *, method="GET", body=None, status=200):
            identities.append((target.variant, identity))
            target.requests.append({"method": method, "httpStatus": 200, "cleanupConfirmed": False})
            if not target.variant:
                self.assertEqual(body["input"], "Reply with exactly OK.")
                self.assertEqual(body["tool_choice"], "none")
                return live_response("OK")
            if path == "/openai/v1/conversations":
                return {"id": "conv_native"}
            if method == "DELETE":
                return {"deleted": False}
            if "/items?" in path:
                return {"data": [], "has_more": False}
            return final if isinstance(body["input"], list) else initial

        with patch.object(agent.AgentTarget, "from_environment", return_value=self.target), \
                patch.object(auth, "require_separate_identity", return_value=operator), \
                patch.object(agent, "verify_target"), patch.object(agent, "verify_native_connection"), \
                patch.object(knowledge.KnowledgeTarget, "from_environment", return_value=Mock()), \
                patch.object(knowledge, "verify_target"), \
                patch.object(track4, "_agent_query_identity", return_value=query), \
                patch.object(diagnostic.DiagnosticTarget, "request", autospec=True, side_effect=request):
            result = diagnostic.run("Q1")
        self.assertEqual([row["variant"] for row in result["variants"]], ["approval-tool-choice-none"])
        self.assertIn("cleanup", result["variants"][0]["error"])
        self.assertEqual(result["status"], "incomplete")
        self.assertFalse(result["acceptanceEligible"])
        self.assertTrue(all(identity is (query if variant else operator) for variant, identity in identities))

    def test_reasoning_context_probe_preserves_agent_approval_and_never_mutates_registered_definition(self):
        initial, _ = self.responses("Q1")
        original = {"agent_reference": {"type": "agent_reference", "name": self.target.name,
                                        "version": self.target.version},
                    "conversation": "conv_native", "input": [
                        initial["output"][0],
                        {"type": "mcp_approval_response", "approval_request_id": "mcpr_approved", "approve": True},
                    ]}
        definition = copy.deepcopy(self.target.definition)
        for variant, context in diagnostic.CONTEXT_VARIANTS.items():
            target = diagnostic.DiagnosticTarget(**self.target.__dict__, variant=variant)
            final = live_response("OK")
            final["reasoning"] = {"context": context}
            with self.subTest(context=context), patch.object(live_demo, "_json_request", return_value=(
                final, 200, {},
            )) as request:
                target.request(Mock(), "/openai/v1/responses", method="POST", body=original)
                self.assertEqual(request.call_args.kwargs["body"], dict(original, reasoning={"context": context}))
                self.assertEqual(target.requests[-1]["response"]["reasoningContext"], context)
        self.assertNotIn("reasoning", original)
        self.assertEqual(self.target.definition, definition)

    def test_account_route_keeps_identities_distinct_without_conversations_or_mcp_execution(self):
        operator, query = Mock(), Mock()
        operator.token.return_value = "operator-private-token"
        query.token.return_value = "query-private-token"

        def request(url, **kwargs):
            self.assertEqual(url, "https://answer.services.ai.azure.com/openai/v1/responses")
            self.assertEqual(kwargs["method"], "POST")
            self.assertTrue(kwargs["no_redirect"])
            body = kwargs["body"]
            self.assertFalse(body["store"])
            self.assertNotIn("conversation", body)
            self.assertEqual(body["model"], self.target.model)
            self.assertEqual(body["input"], "Reply with exactly OK.")
            if kwargs["token"] == "query-private-token":
                raise live_demo.LiveHttpError("PermissionDenied", 401, None)
            if "agent_reference" in body:
                self.assertEqual(body["agent_reference"], {
                    "type": "agent_reference", "name": self.target.name, "version": self.target.version,
                })
                self.assertNotIn("tools", body)
                self.assertNotIn("tool_choice", body)
                raise live_demo.LiveHttpError("unknown_parameter: agent_reference", 400, None)
            self.assertEqual(body["tool_choice"], "none")
            return live_response("OK"), 200, {"apim-request-id": "correlation-id"}

        with patch.object(diagnostic, "_targets", return_value=(self.target, operator, query)), \
                patch.object(live_demo, "_json_request", side_effect=request) as http, \
                patch.object(diagnostic, "_agent_probe", side_effect=AssertionError("Unrequested Q1 retrieval")):
            report = diagnostic.run_account_route()
        self.assertEqual(http.call_count, 4)
        controls = report["modelControls"]
        self.assertTrue(controls[0]["expectedAnswerReturned"])
        self.assertEqual([row["identity"] for row in controls], [
            "operator-diagnostic-only", "operator-diagnostic-only",
            "query-user-diagnostic-only", "query-user-diagnostic-only",
        ])
        self.assertEqual([row["requests"][0]["httpStatus"] for row in controls], [200, 400, 401, 401])
        self.assertFalse(controls[1]["pinnedAgentReferenceReturned"])
        self.assertFalse(report["registeredAgentExecutionVerified"])
        self.assertFalse(report["acceptanceEligible"])
        self.assertNotIn("private-token", json.dumps(report))

    def test_account_only_target_resolution_does_not_depend_on_fabric_capacity(self):
        operator, query, kb = Mock(), Mock(), Mock()
        for verify in (False, True):
            with self.subTest(verify_knowledge=verify), \
                    patch.object(agent.AgentTarget, "from_environment", return_value=self.target), \
                    patch.object(auth, "require_separate_identity", return_value=operator), \
                    patch.object(agent, "verify_target"), patch.object(agent, "verify_native_connection"), \
                    patch.object(knowledge.KnowledgeTarget, "from_environment", return_value=kb), \
                    patch.object(knowledge, "verify_target") as check, \
                    patch.object(track4, "_agent_query_identity", return_value=query):
                self.assertEqual(diagnostic._targets(verify_knowledge=verify), (self.target, operator, query))
            self.assertEqual(check.call_count, int(verify))

    def test_source_target_verifies_selected_version_not_saved_default(self):
        operator, query, kb = Mock(), Mock(), Mock()
        candidate = replace(self.target, model="new-model", version="6")
        with patch.object(agent.AgentTarget, "from_environment", return_value=self.target), \
                patch.object(auth, "require_separate_identity", return_value=operator), \
                patch.object(agent, "verify_target") as verify, patch.object(agent, "verify_native_connection"), \
                patch.object(knowledge.KnowledgeTarget, "from_environment", return_value=kb), \
                patch.object(knowledge, "verify_target"), \
                patch.object(track4, "_agent_query_identity", return_value=query):
            self.assertEqual(diagnostic._targets(model="new-model", version="6"), (candidate, operator, query))
            verify.assert_called_once_with(operator, candidate)
            with self.assertRaises(ValueError):
                diagnostic._targets(model="new-model")

    def test_account_model_answer_cannot_confirm_an_ignored_agent_reference(self):
        target = diagnostic.DiagnosticTarget(**self.target.__dict__)
        with patch.object(live_demo, "_json_request", return_value=(live_response("OK"), 200, {})):
            row = diagnostic._model_control(Mock(), target, {
                "agent_reference": {"type": "agent_reference", "name": self.target.name, "version": self.target.version},
            }, "account-agent-reference")
        self.assertTrue(row["expectedAnswerReturned"])
        self.assertFalse(row["pinnedAgentReferenceReturned"])

    def test_selector_and_completion_controls_keep_agent_binding_out_of_account_model_fields(self):
        initial, _ = self.responses("Q1")
        requests = []

        def request(url, **kwargs):
            requests.append((url, kwargs))
            body = kwargs["body"]
            self.assertFalse(body["store"])
            self.assertEqual(body["max_output_tokens"], 32768)
            self.assertNotIn("conversation", body)
            if "/agents/" in url:
                self.assertEqual(url, self.target.endpoint +
                                 f"/agents/{self.target.name}/endpoint/protocols/openai/responses?api-version=v1")
                self.assertNotIn("model", body)
                self.assertNotIn("agent_reference", body)
                self.assertEqual(kwargs["extra_headers"]["x-agent-version-override"], self.target.version)
                self.assertEqual(body["input"], [{"role": "user", "content": agent.native_question("Q1")}])
                self.assertEqual(body["tool_choice"], "required")
                return initial, 200, {}
            if "agent_reference" in body:
                raise live_demo.LiveHttpError("unknown_parameter; parameter=agent_reference", 400, None)
            if "/api/projects/" in url:
                if "reasoning" in body:
                    raise live_demo.LiveHttpError("unsupported_parameter; parameter=reasoning.effort", 400, None)
                response = live_response("unused")
                response["output"] = [{"type": "reasoning", "encrypted_content": "private-opaque"}]
                return response, 200, {}
            self.assertEqual(body["reasoning"], {"effort": "low"})
            return live_response("OK"), 200, {}

        with patch.object(diagnostic, "_targets", return_value=(self.target, Mock(), Mock())), \
                patch.object(live_demo, "_json_request", side_effect=request):
            report = diagnostic.run_parameter_alternatives()
        self.assertEqual(len(requests), 7)
        self.assertNotIn("model", requests[0][1]["body"])
        self.assertEqual(requests[1][1]["body"]["model"], self.target.model)
        self.assertEqual(requests[-1][1]["extra_headers"]["Foundry-Features"], diagnostic.SDK_AGENT_FEATURES)
        self.assertNotIn("Foundry-Features", requests[-2][1]["extra_headers"])
        self.assertTrue(all(not row.get("approvalSubmitted") for row in report["controls"][-2:]))
        self.assertFalse(report["acceptanceEligible"])
        self.assertFalse(report["registeredAgentExecutionVerified"])
        self.assertNotIn("private-opaque", json.dumps(report))

    def test_reasoning_item_does_not_replace_overall_completion_state_or_incomplete_reason(self):
        for status, details in (("completed", None), ("incomplete", {"reason": "max_output_tokens"})):
            with self.subTest(status=status):
                summary = agent.response_diagnostics({
                    "status": status, "output": [{"type": "reasoning", "encrypted_content": "private-opaque"}],
                    "incomplete_details": details,
                })
                self.assertEqual(summary["status"], status)
                self.assertEqual(summary.get("incompleteReason"), details["reason"] if details else None)
                self.assertNotIn("private-opaque", json.dumps(summary))

    def test_sdk_completion_keeps_validated_native_approval_and_cleanup_with_larger_budget(self):
        requests = []
        initial, final = self.responses("Q1")
        responses = iter([{"id": "conv_native"}, initial, {"data": [], "has_more": False}, final, {"deleted": True}])

        def request(url, **kwargs):
            requests.append((url, kwargs))
            self.assertTrue(url.startswith(self.target.endpoint +
                                           f"/agents/{self.target.name}/endpoint/protocols/openai/"))
            self.assertEqual(kwargs["extra_headers"]["x-agent-version-override"], self.target.version)
            self.assertEqual(kwargs["extra_headers"]["Foundry-Features"], diagnostic.SDK_AGENT_FEATURES)
            if "/responses?" in url:
                self.assertNotIn("agent_reference", kwargs["body"])
                self.assertNotIn("model", kwargs["body"])
                self.assertEqual(kwargs["body"]["max_output_tokens"], 32768)
            return next(responses), 200, {}

        with patch.object(diagnostic, "_targets", return_value=(self.target, Mock(), Mock())), \
                patch.object(live_demo, "_json_request", side_effect=request), \
                patch.object(knowledge, "retrieve", side_effect=AssertionError("Local retrieval")):
            result = diagnostic.run_agent_completion("Q1")
        self.assertEqual(len(requests), 5)
        self.assertIn("/items?limit=100&api-version=v1", requests[2][0])
        self.assertEqual(requests[3][1]["body"]["input"][1],
                         {"type": "mcp_approval_response", "approval_request_id": "mcpr_approved", "approve": True})
        self.assertEqual(requests[-1][1]["method"], "DELETE")
        self.assertTrue(result["variants"][0]["cleanupConfirmed"])
        self.assertFalse(result["acceptanceEligible"])

    def test_native_approval_replays_only_when_missing_from_complete_conversation(self):
        initial, final = self.responses("Q1")
        approval = initial["output"][0]
        decision = {"type": "mcp_approval_response", "approval_request_id": approval["id"], "approve": True}
        for persisted in (True, False):
            with self.subTest(persisted=persisted):
                result, calls = self.invoke("Q1", initial, final, items={
                    "data": [approval] if persisted else [], "has_more": False,
                })
                self.assertIn("/conversations/conv_native/items?limit=100", calls[2].args[1])
                self.assertEqual(calls[3].kwargs["body"]["input"], [decision] if persisted else [approval, decision])
                self.assertEqual(result["agentExecutionStatus"], "succeeded")

    def test_native_approval_refuses_changed_partial_malformed_or_decided_server_state(self):
        approval = self.responses("Q1")[0]["output"][0]
        decision = {"type": "mcp_approval_response", "approval_request_id": approval["id"], "approve": True}
        for items in (
            {"data": [], "has_more": True},
            {"data": []},
            {"data": [None], "has_more": False},
            {"data": [{**approval, "arguments": "changed"}], "has_more": False},
            {"data": [approval, approval], "has_more": False},
            {"data": [approval, decision], "has_more": False},
        ):
            with self.subTest(items=items), patch.object(agent.AgentTarget, "request", side_effect=[
                {"id": "conv_native"}, self.responses("Q1")[0], items, {"deleted": True},
            ]) as request, self.assertRaisesRegex(agent.AgentExecutionError, "approval|Approval"):
                agent.invoke(Mock(), self.target, "Q1")
            self.assertEqual(request.call_count, 4)
            self.assertEqual(request.call_args.kwargs["method"], "DELETE")

    def test_native_tool_failure_is_not_hidden_by_missing_final_text(self):
        initial, final = self.responses("Q1", output='{"isError":true,"content":[]}')
        final["output"].pop()
        with self.assertRaisesRegex(agent.AgentExecutionError, "Native KB MCP reported a tool failure"):
            self.invoke("Q1", initial, final)

    def test_rejected_project_reasoning_context_does_not_trigger_mcp_retrieval(self):
        def control(identity, target, body, label):
            return {"label": label, "requests": [{"httpStatus": 400 if label.startswith("project-") else 200}]}

        with patch.object(diagnostic, "_targets", return_value=(self.target, Mock(), Mock())), \
                patch.object(diagnostic, "_model_control", side_effect=control), \
                patch.object(diagnostic, "_agent_probe", side_effect=AssertionError("Rejected project mode")):
            result = diagnostic.run_reasoning_contexts("Q1")
        self.assertEqual(len(result["modelControls"]), 4)
        self.assertTrue(all(row["status"] == "not-run" for row in result["variants"]))
        self.assertEqual(result["status"], "incomplete")
        self.assertFalse(result["acceptanceEligible"])

    def test_stateless_replay_preserves_complete_history_without_logging_or_changing_it(self):
        initial, final = self.responses("Q1")
        initial["output"].insert(0, {"type": "reasoning", "encrypted_content": "opaque-private"})
        final["output"].pop()
        history = []
        with patch.object(live_demo, "_json_request", side_effect=[
            ({"id": "conv_native"}, 200, {}), (initial, 200, {}),
            ({"data": [], "has_more": False}, 200, {}),
            (final, 200, {}), ({"deleted": True}, 200, {}),
        ]) as request:
            row = diagnostic._agent_probe(Mock(), self.target, "Q1", "stateless-history", history=history)
        first, second = request.call_args_list[1], request.call_args_list[3]
        self.assertEqual(first.kwargs["body"]["input"], [{"role": "user", "content": agent.native_question("Q1")}])
        self.assertEqual(second.kwargs["body"]["input"], [
            *first.kwargs["body"]["input"], *initial["output"],
            {"type": "mcp_approval_response", "approval_request_id": "mcpr_approved", "approve": True},
        ])
        self.assertEqual(history, second.kwargs["body"]["input"] + final["output"])
        for call in (first, second):
            self.assertFalse(call.kwargs["body"]["store"])
            self.assertNotIn("conversation", call.kwargs["body"])
            self.assertNotIn("previous_response_id", call.kwargs["body"])
            self.assertNotIn("model", call.kwargs["body"])
            self.assertEqual(call.kwargs["body"]["agent_reference"]["version"], self.target.version)
        self.assertEqual(row["failureStage"], "answer-validation")
        self.assertTrue(row["cleanupConfirmed"])
        self.assertNotIn("opaque-private", json.dumps(row))
        self.assertNotIn("Native grounding", json.dumps(row))

    def test_stateless_replay_rejects_mismatched_history_before_http_request(self):
        initial, _ = self.responses("Q1")
        target = diagnostic.DiagnosticTarget(**self.target.__dict__, variant="stateless-history",
                                             history=[{"type": "mcp_approval_request", "id": "another-request"}])
        with patch.object(live_demo, "_json_request") as request, self.assertRaisesRegex(ValueError, "original approval"):
            target.request(Mock(), "/openai/v1/responses", method="POST", body={"input": [
                initial["output"][0],
                {"type": "mcp_approval_response", "approval_request_id": "mcpr_approved", "approve": True},
            ]})
        request.assert_not_called()

    def test_stateless_answer_turn_uses_query_user_same_agent_and_real_history_only(self):
        _, final = self.responses("Q1")
        final["output"].pop(0)
        query = Mock()
        history = [{"type": "mcp_call", "output": "private-server-output"}]

        def probe(identity, target, scenario, variant, *, history):
            self.assertIs(identity, query)
            history.append({"type": "mcp_call", "output": "private-server-output"})
            return {"cleanupConfirmed": True, "failureStage": "answer-validation",
                    "error": "Foundry Responses API returned no answer text."}

        for response, expected in ((final, "answer-returned-unverified"), (tool_response("Q1"), "failed")):
            with self.subTest(expected=expected), patch.object(
                diagnostic, "_targets", return_value=(self.target, Mock(), query),
            ), patch.object(diagnostic, "_agent_probe", side_effect=probe), patch.object(
                live_demo, "_json_request", return_value=(response, 200, {}),
            ) as request:
                report = diagnostic.run_stateless_history("Q1")
            body = request.call_args.kwargs["body"]
            self.assertEqual(body["input"][:-1], history)
            self.assertEqual(body["tool_choice"], "none")
            self.assertFalse(body["store"])
            self.assertNotIn("model", body)
            self.assertEqual(body["agent_reference"]["name"], self.target.name)
            self.assertEqual(report["variants"][-1]["status"], expected)
            self.assertEqual(report["status"], "incomplete")
            self.assertFalse(report["acceptanceEligible"])
            self.assertNotIn("private-server-output", json.dumps(report))

    def test_stateless_answer_turn_is_skipped_after_cleanup_or_tool_validation_failure(self):
        for row in (
            {"cleanupConfirmed": False, "failureStage": "answer-validation",
             "error": "Foundry Responses API returned no answer text."},
            {"cleanupConfirmed": True, "failureStage": "tool-selection"},
            {"cleanupConfirmed": True, "failureStage": "answer-validation", "error": "Invalid JSON answer."},
        ):
            with self.subTest(row=row), patch.object(
                diagnostic, "_targets", return_value=(self.target, Mock(), Mock()),
            ), patch.object(diagnostic, "_agent_probe", return_value=row), patch.object(
                live_demo, "_json_request", side_effect=AssertionError("Unvalidated continuation"),
            ):
                report = diagnostic.run_stateless_history("Q1")
            self.assertEqual(report["variants"], [row])

    def test_native_url_defaults_and_connection_pin_reject_other_kb_or_adapter(self):
        values = {
            "FOUNDRY_PROJECT_ENDPOINT": self.target.endpoint, "FOUNDRY_PROJECT_RESOURCE_ID": RESOURCE,
            "AZURE_OPENAI_SUBSCRIPTION": RESOURCE.split("/")[2], "AZURE_RESOURCE_GROUP": "answer",
            "AZURE_AI_ACCOUNT_NAME": "answer", "AZURE_OPENAI_MODEL": self.target.model,
            "FOUNDRY_AGENT_VERSION": "1", "FOUNDRY_IQ_SEARCH_ENDPOINT": "https://search.search.windows.net",
        }
        with patch.dict(os.environ, values, clear=True):
            self.assertEqual(agent.AgentTarget.from_environment(), self.target)
            with patch.dict(os.environ, {"FOUNDRY_AGENT_INSTRUCTION_PROFILE": "json-markdown"}):
                self.assertEqual(agent.AgentTarget.from_environment().instruction_profile, "json-markdown")
            with patch.dict(os.environ, {"FOUNDRY_AGENT_INSTRUCTION_PROFILE": "unknown"}), self.assertRaises(ValueError):
                agent.AgentTarget.from_environment()
            for endpoint in (TARGET.mcp_endpoint, self.target.mcp_endpoint.replace("agent-kb", "unified-kb"),
                             self.target.mcp_endpoint + "&token=secret"):
                with self.subTest(endpoint=endpoint), patch.dict(os.environ, {"FOUNDRY_MCP_ENDPOINT": endpoint}), self.assertRaises(ValueError):
                    agent.AgentTarget.from_environment()
        self.assertEqual(self.target.definition["tools"][0]["project_connection_id"], "iq-demo-native-kb")
        self.assertNotIn("headers", self.target.definition["tools"][0])
        with self.assertRaises(ValueError):
            replace(TARGET, instruction_profile="json-markdown")

    def test_overlong_question_is_rejected_not_truncated(self):
        with patch.object(live_demo, "_scenario", return_value={"question": "Q" * 400}), self.assertRaisesRegex(
            live_demo.LiveServiceError, "not truncated"
        ):
            agent.native_question("Q1")

    def test_native_connection_readback_rejects_stored_credentials_or_wrong_audience(self):
        payload = agent.native_connection(self.target) | {
            "id": self.target.resource_id + "/connections/" + self.target.mcp_connection,
        }
        with patch.object(live_demo, "_json_request", return_value=payload):
            self.assertEqual(agent.verify_native_connection(Mock(), self.target), self.target)
        for key, value in (("audience", "https://graph.microsoft.com/"),
                           ("authType", "OAuth2"), ("credentials", {"accessToken": "not-used"})):
            bad = copy.deepcopy(payload)
            bad["properties"][key] = value
            with self.subTest(key=key), patch.object(live_demo, "_json_request", return_value=bad), self.assertRaises(ValueError):
                agent.verify_native_connection(Mock(), self.target)

    def test_native_tool_filter_readback_preserves_exact_allowed_names(self):
        current = copy.deepcopy(self.target.definition)
        current["tools"][0]["allowed_tools"] = {"tool_names": [agent.TOOL_NAME]}
        self.assertTrue(agent.matches_definition(current, self.target.definition))
        current["tools"][0]["allowed_tools"]["tool_names"].append("unapproved")
        self.assertFalse(agent.matches_definition(current, self.target.definition))
        current["tools"][0]["allowed_tools"] = {"tool_names": [agent.TOOL_NAME], "read_only": False}
        self.assertFalse(agent.matches_definition(current, self.target.definition))


class PublishedSqlAgentProbeTests(unittest.TestCase):
    def test_requires_a_successful_tool_call_with_recognized_result_evidence(self):
        from tools import diagnose_fabric_caller

        valid = {"status": "collected", "dataToolCalled": True, "toolIsError": False,
                 "possibleErrorMention": False, "toolCallRequestIds": {"requestid": "test"}}
        for field, expected in (("csvReferenceMention", "csv-reference"),
                                ("jsonReferenceMention", "json-reference"),
                                ("orderCountRowPresent", "order-count-row"),
                                ("orderCountTextPresent", "order-count-text")):
            with self.subTest(field=field), patch.object(
                diagnose_fabric_caller, "_published_runtime", return_value=valid | {field: True}
            ) as probe:
                result = track4._check_published_sql_agent(Mock(), Mock())
            self.assertEqual(result["resultEvidence"], [expected])
            self.assertEqual(probe.call_args.kwargs["diagnostic_probe"], "order-count")
        for key, value in (("status", "unavailable"), ("dataToolCalled", False),
                           ("toolIsError", True), ("possibleErrorMention", True),
                           ("csvReferenceMention", False)):
            with self.subTest(key=key), patch.object(
                diagnose_fabric_caller, "_published_runtime", return_value=valid | {"csvReferenceMention": True, key: value},
            ), self.assertRaises(live_demo.LiveServiceError):
                track4._check_published_sql_agent(Mock(), Mock())


class Track4AgentPipelineTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(os.environ, {}, clear=True))
        self.stack.enter_context(patch.object(auth, "require_separate_identity", return_value=Mock()))
        self.query = Mock()
        self.stack.enter_context(patch.object(track4, "_agent_query_identity", return_value=self.query))
        self.sql_probe = self.stack.enter_context(patch.object(
            track4, "_check_published_sql_agent", return_value={"csvReferenceMention": True},
        ))
        self.stack.enter_context(patch.object(agent.AgentTarget, "from_environment", return_value=TARGET))
        self.stack.enter_context(patch.object(agent, "verify_target", return_value=TARGET))
        self.stack.enter_context(patch.object(knowledge.KnowledgeTarget, "from_environment", return_value=Mock()))
        self.stack.enter_context(patch.object(knowledge, "verify_target", return_value=Mock()))
        self.stack.enter_context(patch.object(track4.fabric_graph.GraphTarget, "from_environment", return_value=Mock()))
        self.stack.enter_context(patch.object(track4.fabric_graph, "verify_target", return_value=Mock()))
        for owner, name in (
            (live_demo, "_fabric_query"), (track4.fabric_graph, "retrieve"), (live_demo, "run_separate"),
            (knowledge, "retrieve"), (track4.foundry_workiq, "acquire_assertion"),
        ):
            self.stack.enter_context(patch.object(owner, name, side_effect=AssertionError("Client-side retrieval/auth bypass")))

    def test_default_cli_only_invokes_remote_agent_as_the_query_user(self):
        with patch.object(agent, "invoke", side_effect=lambda identity, target, key:
                          agent.scenario_evidence(key, evidence(key)) | {"synthesisStatus": "succeeded"}) as remote:
            result = track4.run(datetime.now(timezone.utc))
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(remote.call_count, 5)
        self.assertTrue(all(call.args[0] is self.query and len(call.args) == 3 for call in remote.call_args_list))

    def test_failed_answer_retains_safe_agent_diagnostics_and_is_not_reported_as_success(self):
        details = {"stage": "answer-validation", "responses": [{"id": "resp_failure", "outputTypes": ["reasoning"]}]}
        with patch.object(agent, "invoke", side_effect=agent.AgentExecutionError("No answer", details)):
            result = track4.run(datetime.now(timezone.utc), scenario="Q1")
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["scenarios"][0]["agentDiagnostics"], details)
        self.assertEqual(result["scenarios"][0]["status"], "failed")

    def test_metadata_preflight_does_not_invoke_sources(self):
        with patch.object(agent, "invoke") as remote:
            self.assertEqual(track4.run(datetime.now(timezone.utc), preflight_only=True)["status"], "ready")
        remote.assert_not_called()
        self.sql_probe.assert_not_called()

    def test_failed_direct_query_user_probe_blocks_the_native_scenarios(self):
        self.sql_probe.side_effect = live_demo.LiveServiceError("Published SQL Data Agent unavailable")
        with patch.object(agent, "invoke") as remote:
            result = track4.run(datetime.now(timezone.utc), scenario="Q1")
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["preflight"]["publishedSqlAgent"]["status"], "blocked")
        remote.assert_not_called()

    def test_missing_agent_has_no_fallback_and_legacy_is_ineligible(self):
        with patch.object(agent.AgentTarget, "from_environment", side_effect=ValueError("Missing project")), patch.object(
            track4, "_run_legacy", return_value={"status": "succeeded"}
        ) as legacy:
            self.assertEqual(track4.run(datetime.now(timezone.utc))["status"], "blocked")
            legacy.assert_not_called()
            self.assertFalse(track4.run(datetime.now(timezone.utc), legacy_direct=True)["acceptanceEligible"])

    def test_top_level_preparation_uses_agent_provisioner(self):
        with patch.object(provision, "prepare", return_value={"agent": TARGET.name}) as prepare:
            result, token = run_demo._prepare_track("track4", Mock(), {})
        prepare.assert_called_once()
        self.assertEqual(result["status"], "applied")
        self.assertIsNone(token)
