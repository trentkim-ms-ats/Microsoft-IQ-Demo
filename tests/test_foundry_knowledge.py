import copy
import contextlib
import json
import os
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from tests.test_foundry_ontology import TARGET as ONTOLOGY, retrieval_response, user_token
from tests.test_foundry_workiq import TARGET as WORKIQ, assertion, response as work_response
from tools import azure_demo_auth as auth, foundry_knowledge as knowledge, live_demo, synthesis_contract

TARGET = knowledge.KnowledgeTarget(
    replace(ONTOLOGY, knowledge_base="unified-kb"),
    replace(WORKIQ, knowledge_base="unified-kb"), "demo-web",
)
SPEC = {
    "query": "Public payment reconciliation guidance", "topic": "Payments", "allowedDomains": [],
    "minimumCitations": 1, "scope": "Public background", "boundary": "Not internal evidence",
}


def mixed_response():
    fabric = retrieval_response()
    work = work_response()
    work["activity"][0].update(id=8)
    work["references"][0].update(activitySource=8)
    return {
        "activity": fabric["activity"] + work["activity"] + [
            {"id": 9, "type": "web", "knowledgeSourceName": TARGET.web_source},
            {"id": 10, "type": "modelWebSummarization"},
        ],
        "references": fabric["references"] + work["references"] + [{
            "type": "web", "id": "web-ref", "activitySource": 9,
            "title": "Public guidance", "url": "https://public.example/guidance",
            "sourceData": {"content": "Reconcile payment records before retrying."},
        }],
    }


class UnifiedKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.identity = Mock(account="admin@example.com", tenant=TARGET.workiq.tenant)
        self.identity.token.return_value = user_token()
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(os.environ, {}, clear=True))
        self.stack.enter_context(patch.object(auth, "search_identity", return_value=self.identity))
        self.stack.enter_context(patch.object(auth, "ontology_identity", return_value=self.identity))

    def retrieve(self, payload):
        with patch.object(live_demo, "_json_request", return_value=payload) as request:
            result = knowledge.retrieve(self.identity, TARGET, assertion(), "Q1", SPEC)
        return result, request

    def test_one_request_carries_both_user_headers_and_all_required_sources(self):
        result, request = self.retrieve(mixed_response())
        request.assert_called_once()
        url, = request.call_args.args
        options = request.call_args.kwargs
        self.assertIn("knowledgebases('unified-kb')/retrieve", url)
        self.assertEqual(options["extra_headers"]["x-ms-query-source-authorization"], user_token())
        auth.token_claims(options["extra_headers"]["x-ms-query-work-iq-source-authorization"])
        params = options["body"]["knowledgeSourceParams"]
        self.assertEqual({row["kind"] for row in params}, {"fabricOntology", "workIQ", "web"})
        self.assertTrue(all(row["alwaysQuerySource"] and row["failOnError"] for row in params))
        self.assertEqual({row["knowledgeBase"] for row in result.values()}, {"unified-kb"})
        self.assertTrue(all(row["status"] == "succeeded" for row in result.values()))
        self.assertEqual(result["web"]["citations"][0]["referenceId"], "web-ref")
        self.assertNotIn("access_as_user", json.dumps(result))

    def test_mixed_reference_corruption_and_source_errors_are_not_accepted(self):
        for mutation in (
            "duplicate-activity", "wrong-source", "wrong-reference-activity", "duplicate-reference",
            "missing-source-activity", "source-error", "planner-warning", "unknown-reference",
        ):
            payload = mixed_response()
            if mutation == "duplicate-activity":
                payload["activity"][2]["id"] = 8
            elif mutation == "wrong-source":
                payload["activity"][2]["knowledgeSourceName"] = "other-web"
            elif mutation == "wrong-reference-activity":
                payload["references"][2]["activitySource"] = 8
            elif mutation == "duplicate-reference":
                payload["references"][2]["id"] = "0"
            elif mutation == "missing-source-activity":
                payload["activity"].pop(2)
            elif mutation == "source-error":
                payload["activity"][1]["error"] = {"code": "AADSTS700236"}
            elif mutation == "planner-warning":
                payload["activity"][3]["warning"] = "Budget exhausted"
            else:
                payload["references"][2]["type"] = "searchIndex"
            with self.subTest(mutation=mutation), self.assertRaises(live_demo.LiveServiceError):
                self.retrieve(payload)

    def test_native_web_requires_safe_urls_source_grounding_and_distinct_pages(self):
        for changed in (
            {"url": "http://public.example/guidance"}, {"url": "https://user:password@public.example"},
            {"sourceData": None}, {"sourceData": {}},
        ):
            payload = mixed_response()
            payload["references"][-1].update(changed)
            with self.subTest(changed=changed), self.assertRaises(live_demo.LiveServiceError):
                self.retrieve(payload)
        payload = mixed_response()
        second = copy.deepcopy(payload["references"][-1])
        second.update(id="web-duplicate", url="https://www.public.example/guidance?tracking=1")
        payload["references"].append(second)
        projected = knowledge._project(payload, TARGET)
        result = knowledge._web_response(projected["web"], TARGET, "Q1", SPEC | {"minimumCitations": 2})
        self.assertEqual(result["status"], "no-evidence")
        self.assertEqual(len(result["citations"]), 1)

    def test_a_missing_work_reference_remains_no_evidence(self):
        payload = mixed_response()
        payload["references"].pop(1)
        result, _ = self.retrieve(payload)
        self.assertEqual(result["workIQ"]["status"], "no-evidence")
        self.assertEqual(result["ontology"]["status"], "succeeded")

    def test_document_truncation_warnings_preserve_validated_native_grounding(self):
        payload = mixed_response()
        warning = "2 retrieved documents had title or content truncated to fit per-document size limits."
        for activity in payload["activity"]:
            if activity["type"] in {"web", "workIQ"}:
                activity["warning"] = warning
        result, _ = self.retrieve(payload)
        self.assertTrue(all(row["status"] == "succeeded" for row in result.values()))
        self.assertEqual(result["workIQ"]["activity"][0]["warning"], warning)
        self.assertEqual(result["web"]["activity"][0]["warning"], warning)
        for bad in (
            "0 retrieved documents had title or content truncated to fit per-document size limits.",
            warning + "\nBudget exhausted", {"code": "Partial"},
        ):
            changed = copy.deepcopy(payload)
            changed["activity"][2]["warning"] = bad
            with self.subTest(warning=bad), self.assertRaises(live_demo.LiveServiceError):
                self.retrieve(changed)
        payload["activity"][1]["error"] = {"code": "PermissionDenied"}
        with self.assertRaises(live_demo.LiveServiceError):
            self.retrieve(payload)
        payload["activity"][2]["type"] = {"invalid": "web"}
        del payload["activity"][1]["error"]
        with self.assertRaises(live_demo.LiveServiceError):
            self.retrieve(payload)

    def test_native_workiq_text_succeeds_without_fabricating_citation_metadata(self):
        payload = mixed_response()
        payload["references"][1]["sourceData"]["parts"] = [{
            "text": "See [workshop](https://tenant.sharepoint.com/sites/demo/doc).",
        }]
        result, _ = self.retrieve(payload)
        self.assertTrue(all(row["status"] == "succeeded" for row in result.values()))
        work = result["workIQ"]
        self.assertEqual(work["citationMetadataStatus"], "not-provided")
        self.assertEqual(work["references"][0]["text"], payload["references"][1]["sourceData"]["parts"][0]["text"])
        self.assertEqual(work["references"][0]["links"], [])
        self.assertEqual(work["references"][0]["activitySource"], 8)

    def test_cross_tenant_operation_is_rejected_before_any_request(self):
        self.identity.tenant = "different-tenant"
        with patch.object(live_demo, "_json_request") as request:
            with self.assertRaisesRegex(auth.AzureContextError, "across tenants"):
                knowledge.retrieve(self.identity, TARGET, assertion(), "Q1", SPEC)
        request.assert_not_called()

    def test_configuration_selects_one_kb_without_replacing_legacy_names(self):
        values = {
            "FOUNDRY_IQ_SEARCH_ENDPOINT": ONTOLOGY.endpoint,
            "FOUNDRY_IQ_KNOWLEDGE_BASE": ONTOLOGY.knowledge_base,
            "FOUNDRY_IQ_ONTOLOGY_SOURCE": ONTOLOGY.source,
            "FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE": WORKIQ.knowledge_base,
            "FOUNDRY_IQ_WORKIQ_SOURCE": WORKIQ.source,
            "FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE": "unified-kb", "FOUNDRY_IQ_WEB_SOURCE": TARGET.web_source,
            "FABRIC_WORKSPACE_ID": ONTOLOGY.workspace, "FABRIC_ONTOLOGY_ID": ONTOLOGY.ontology,
            "IQ_M365_TENANT_ID": WORKIQ.tenant, "IQ_WORKIQ_ACCOUNT": WORKIQ.account,
            "IQ_WORKIQ_USER_OID": WORKIQ.user_oid, "IQ_WORKIQ_APP_ID": WORKIQ.app_id,
            "IQ_WORKIQ_CLIENT_ID": WORKIQ.client_id, "IQ_WORKIQ_PREVIEW_ACK": "acknowledged",
        }
        with patch.dict(os.environ, values), patch.object(auth, "TRACK2_CONFIG", Path("/nonexistent")):
            self.assertEqual(knowledge.KnowledgeTarget.from_environment(), TARGET)
            self.assertEqual(os.environ["FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE"], WORKIQ.knowledge_base)
            del os.environ["FOUNDRY_IQ_KNOWLEDGE_BASE"]
            del os.environ["FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE"]
            self.assertEqual(knowledge.KnowledgeTarget.from_environment(), TARGET)

    def test_preflight_checks_the_exact_three_source_bindings(self):
        base = {
            "name": "unified-kb", "knowledgeSources": [{"name": name} for name in TARGET.sources.values()],
            "outputMode": "extractiveData",
        }
        web = {"name": TARGET.web_source, "kind": "web", "webParameters": {"domains": None}}
        for parameters in ({"domains": None}, {}):
            with (
                self.subTest(parameters=parameters),
                patch.object(knowledge.foundry_ontology, "verify_target") as fabric,
                patch.object(knowledge.foundry_workiq, "verify_target") as work,
                patch.object(live_demo, "_json_request",
                             side_effect=[base, web | {"webParameters": parameters}]) as request,
            ):
                self.assertEqual(knowledge.verify_target(self.identity, TARGET), TARGET)
            fabric.assert_called_once_with(self.identity, TARGET.ontology, verify_base=False)
            work.assert_called_once_with(self.identity, TARGET.workiq, verify_base=False)
            self.assertEqual(request.call_count, 2)
        for parameters in (None, {"domains": {"blockedDomains": [{"address": "example.com"}]}},
                           {"otherSetting": True}):
            with (
                self.subTest(parameters=parameters),
                patch.object(knowledge.foundry_ontology, "verify_target"),
                patch.object(knowledge.foundry_workiq, "verify_target"),
                patch.object(live_demo, "_json_request",
                             side_effect=[base, web | {"webParameters": parameters}]),
                self.assertRaisesRegex(auth.AzureContextError, "public-web configuration"),
            ):
                knowledge.verify_target(self.identity, TARGET)
        base["knowledgeSources"].append({"name": "extra"})
        with patch.object(live_demo, "_json_request", return_value=base):
            with self.assertRaisesRegex(auth.AzureContextError, "exactly"):
                knowledge.verify_target(self.identity, TARGET)

    def test_each_native_web_excerpt_is_bound_to_its_own_reference(self):
        result, _ = self.retrieve(mixed_response())
        web = result["web"]
        web["citations"].append({"id": "WEB-Q1-02", "text": "Different source grounding"})
        entries = synthesis_contract.catalog({
            "ontology": result["ontology"], "workIQ": result["workIQ"], "web": web,
            "graph": {"citationId": "graph-1", "rows": [{"order": 1}]},
        })
        self.assertNotEqual(entries["WEB-Q1-01"]["text"], entries["WEB-Q1-02"]["text"])
