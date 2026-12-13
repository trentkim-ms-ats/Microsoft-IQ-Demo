import base64
import json
import os
import unittest
from unittest.mock import Mock, patch

from tools import azure_demo_auth as auth, foundry_ontology as ontology, live_demo

WORKSPACE = "00000000-0000-0000-0000-000000000001"
ONTOLOGY = "00000000-0000-0000-0000-000000000002"
TARGET = ontology.OntologyTarget(
    "https://demo.search.windows.net", "demo-kb", "demo-ontology", WORKSPACE, ONTOLOGY
)


def user_token(**overrides):
    claims = {"aud": "https://search.azure.com", "scp": "user_impersonation"}
    claims.update(overrides)
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{payload}.signature"


def retrieval_response():
    return {
        "activity": [{
            "type": "fabricOntology", "id": 7, "knowledgeSourceName": TARGET.source,
            "queryTime": "2026-11-29T00:00:00Z", "count": 1,
        }],
        "references": [{
            "type": "fabricOntology", "id": "0", "activitySource": 7,
            "workspaceId": WORKSPACE, "ontologyId": ONTOLOGY,
            "sourceData": {"fabricAnswer": "Order belongs to customer", "fabricRawData": "order,customer\n1,2"},
        }],
    }


class FoundryOntologyTests(unittest.TestCase):
    def setUp(self):
        self.identity = Mock(account="demo@example.com")
        self.identity.token.return_value = user_token()

    def test_separate_fabric_identity_is_used_but_other_tenant_never_reaches_search(self):
        fabric = Mock(account="fabric@example.test", tenant="fabric-tenant")
        fabric.token.return_value = user_token()
        self.identity.tenant = fabric.tenant
        with patch.object(auth, "fabric_identity", return_value=fabric), patch.object(
            live_demo, "_json_request", return_value=retrieval_response()
        ):
            result = ontology.retrieve(self.identity, TARGET, "Find linked orders")
        self.assertEqual(result["identity"], "fabric@example.test")
        fabric.token.assert_called_with(scope=ontology.SEARCH_SCOPE)
        self.identity.token.assert_not_called()
        self.identity.tenant = "other-tenant"
        with patch.object(auth, "fabric_identity", return_value=fabric), patch.object(live_demo, "_json_request") as request:
            with self.assertRaisesRegex(auth.AzureContextError, "same tenant"):
                ontology.verify_target(self.identity, TARGET)
            request.assert_not_called()

    def test_split_search_retrieval_uses_b_while_the_answer_operator_stays_in_a(self):
        fabric = Mock(account="fabric@example.test", tenant="tenant-b")
        fabric.token.return_value = user_token()
        self.identity.tenant = "tenant-a"
        with (
            patch.object(auth, "search_identity", return_value=fabric) as select,
            patch.object(auth, "fabric_identity", return_value=fabric),
            patch.object(live_demo, "_json_request", return_value=retrieval_response()) as request,
        ):
            result = ontology.retrieve(self.identity, TARGET, "Find linked orders")
        select.assert_called_once_with(self.identity)
        self.identity.token.assert_not_called()
        self.assertEqual(request.call_args.kwargs["token"], fabric.token.return_value)
        self.assertEqual(result["identity"], fabric.account)

    def test_target_rejects_untrusted_endpoint_and_invalid_names(self):
        env = {
            "FOUNDRY_IQ_SEARCH_ENDPOINT": TARGET.endpoint,
            "FOUNDRY_IQ_KNOWLEDGE_BASE": TARGET.knowledge_base,
            "FOUNDRY_IQ_ONTOLOGY_SOURCE": TARGET.source,
            "FABRIC_WORKSPACE_ID": WORKSPACE,
            "FABRIC_ONTOLOGY_ID": ONTOLOGY,
        }
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(ontology.OntologyTarget.from_environment(), TARGET)
            for value in ("https://evil.example", "https://demo.search.windows.net.evil.example",
                          "https://demo.search.windows.net/path", "http://demo.search.windows.net"):
                with self.subTest(value=value), patch.dict(os.environ, {"FOUNDRY_IQ_SEARCH_ENDPOINT": value}):
                    with self.assertRaisesRegex(auth.AzureContextError, "Azure AI Search HTTPS"):
                        ontology.OntologyTarget.from_environment()
            with patch.dict(os.environ, {"FOUNDRY_IQ_KNOWLEDGE_BASE": "x')/retrieve"}):
                with self.assertRaisesRegex(auth.AzureContextError, "resource name"):
                    ontology.OntologyTarget.from_environment()

    def test_preflight_validates_dedicated_source_and_fabric_binding(self):
        kb = {"name": TARGET.knowledge_base, "knowledgeSources": [{"name": TARGET.source}]}
        source = {
            "name": TARGET.source, "kind": "fabricOntology",
            "fabricOntologyParameters": {"workspaceId": WORKSPACE, "ontologyId": ONTOLOGY},
        }
        with patch.object(live_demo, "_json_request", side_effect=[kb, source]) as request:
            self.assertEqual(ontology.verify_target(self.identity, TARGET), TARGET)
        self.identity.token.assert_called_with(scope=ontology.SEARCH_SCOPE)
        self.assertIn("knowledgebases('demo-kb')", request.call_args_list[0].args[0])
        self.assertTrue(request.call_args_list[0].kwargs["no_redirect"])
        kb["knowledgeSources"].append({"name": "unrelated-source"})
        with patch.object(live_demo, "_json_request", side_effect=[kb, source]):
            with self.assertRaisesRegex(auth.AzureContextError, "only the selected"):
                ontology.verify_target(self.identity, TARGET)
        kb["knowledgeSources"].pop()
        source["fabricOntologyParameters"]["ontologyId"] = WORKSPACE
        with patch.object(live_demo, "_json_request", side_effect=[kb, source]):
            with self.assertRaisesRegex(auth.AzureContextError, "does not match"):
                ontology.verify_target(self.identity, TARGET)

    def test_retrieve_uses_delegated_header_and_evidence_linked_to_activity(self):
        response = retrieval_response()
        with patch.object(live_demo, "_json_request", return_value=response) as request:
            result = ontology.retrieve(self.identity, TARGET, "Find linked orders")
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["references"][0]["citationId"], "ontology-1")
        _, kwargs = request.call_args
        self.assertEqual(kwargs["token"], self.identity.token.return_value)
        self.assertEqual(kwargs["extra_headers"]["x-ms-query-source-authorization"], self.identity.token.return_value)
        self.assertEqual(kwargs["expected_status"], 200)
        self.assertTrue(kwargs["no_redirect"])
        self.assertEqual(kwargs["body"]["messages"][0]["content"][0]["text"], "Find linked orders")
        self.assertEqual(kwargs["body"]["retrievalReasoningEffort"]["kind"], "low")
        self.assertTrue(kwargs["body"]["knowledgeSourceParams"][0]["alwaysQuerySource"])
        self.assertTrue(kwargs["body"]["knowledgeSourceParams"][0]["failOnError"])
        self.assertTrue(kwargs["body"]["knowledgeSourceParams"][0]["includeReferenceSourceData"])

    def test_rejects_service_principal_or_wrong_token(self):
        self.identity.account = "00000000-0000-0000-0000-000000000003"
        with self.assertRaisesRegex(auth.AzureContextError, "delegated user"):
            ontology.retrieve(self.identity, TARGET, "question")
        self.identity.account = "demo@example.com"
        for token in (user_token(aud="https://other.invalid"), user_token(scp="")):
            self.identity.token.return_value = token
            with self.subTest(token=token), self.assertRaisesRegex(auth.AzureContextError, "delegated"):
                ontology.retrieve(self.identity, TARGET, "question")

    def test_rejects_unbound_references_and_activity_errors(self):
        for mutation in ("wrong-ontology", "wrong-activity", "missing-source-data", "empty-id",
                         "activity-error", "missing-activity"):
            response = retrieval_response()
            if mutation == "wrong-ontology":
                response["references"][0]["ontologyId"] = WORKSPACE
            elif mutation == "wrong-activity":
                response["references"][0]["activitySource"] = 42
            elif mutation == "missing-source-data":
                del response["references"][0]["sourceData"]
            elif mutation == "empty-id":
                response["references"][0]["id"] = ""
            elif mutation == "activity-error":
                response["activity"][0]["error"] = {"code": "Forbidden"}
            else:
                response["activity"] = []
            with self.subTest(mutation=mutation), patch.object(live_demo, "_json_request", return_value=response):
                with self.assertRaises(live_demo.LiveServiceError):
                    ontology.retrieve(self.identity, TARGET, "question")

    def test_empty_references_are_no_evidence(self):
        response = retrieval_response()
        response["references"] = []
        with patch.object(live_demo, "_json_request", return_value=response):
            result = ontology.retrieve(self.identity, TARGET, "question")
        self.assertEqual(result["status"], "no-evidence")
        self.assertEqual(result["references"], [])

    def test_header_only_csv_is_not_evidence(self):
        for raw in ("", "order,customer", "order,customer\n, \n"):
            response = retrieval_response()
            response["references"][0]["sourceData"]["fabricRawData"] = raw
            with self.subTest(raw=raw), patch.object(live_demo, "_json_request", return_value=response):
                result = ontology.retrieve(self.identity, TARGET, "question")
            self.assertEqual(result["status"], "no-evidence")
            self.assertEqual(result["references"], [])
        response = retrieval_response()
        response["references"][0]["sourceData"]["fabricAnswer"] = " "
        with patch.object(live_demo, "_json_request", return_value=response):
            self.assertEqual(ontology.retrieve(self.identity, TARGET, "question")["status"], "no-evidence")

    def test_csv_rows_handle_quotes_and_reject_malformed_data(self):
        response = retrieval_response()
        response["references"][0]["sourceData"]["fabricRawData"] = 'order,customer\n"order\n1","customer,2"'
        with patch.object(live_demo, "_json_request", return_value=response):
            self.assertEqual(ontology.retrieve(self.identity, TARGET, "question")["status"], "succeeded")
        response["references"][0]["sourceData"]["fabricRawData"] += '\n"unterminated'
        with patch.object(live_demo, "_json_request", return_value=response):
            with self.assertRaisesRegex(live_demo.LiveServiceError, "invalid Ontology CSV"):
                ontology.retrieve(self.identity, TARGET, "question")

    def test_http_partial_response_is_not_accepted(self):
        response = Mock(status=206)
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        opener = Mock()
        opener.open.return_value = response
        with patch.object(live_demo.urllib.request, "build_opener", return_value=opener):
            with self.assertRaisesRegex(live_demo.LiveHttpError, "partial results"):
                live_demo._json_request(TARGET.endpoint, no_redirect=True, expected_status=200)
        response.read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
