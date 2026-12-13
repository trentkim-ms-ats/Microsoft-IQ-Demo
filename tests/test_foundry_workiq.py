import base64
import copy
import io
import json
import os
import sys
import time
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import azure_demo_auth as auth, browser_auth, foundry_ontology, foundry_workiq as workiq, live_demo

AZURE_TENANT = "00000000-0000-0000-0000-000000000001"
M365_TENANT = "00000000-0000-0000-0000-000000000002"
USER = "00000000-0000-0000-0000-000000000003"
APP = "00000000-0000-0000-0000-000000000004"
CLIENT = "00000000-0000-0000-0000-000000000005"
FEDERATION = "00000000-0000-0000-0000-000000000006"
TARGET = workiq.WorkIQTarget(
    "https://demo.search.windows.net", "work-kb", "work-source", M365_TENANT,
    "work@example.com", USER, APP, CLIENT,
)


def jwt(claims):
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{payload}.signature"


def assertion(**overrides):
    claims = {
        "aud": APP, "scp": "access_as_user", "tid": M365_TENANT,
        "oid": USER, "azp": CLIENT, "exp": time.time() + 3600,
    }
    claims.update(overrides)
    return jwt(claims)


def response():
    return {
        "activity": [{"type": "workIQ", "id": 7, "knowledgeSourceName": TARGET.source}],
        "references": [{
            "type": "workIQ", "id": "ref-1", "activitySource": 7,
            "sourceData": {"parts": [
                {"text": "The campaign needs payment reconciliation."},
                {"mediaType": "application/vnd.ms-workiq-reference", "data": {
                    "cite-1": {
                        "targetLink": "https://tenant.sharepoint.com/sites/demo/doc",
                        "isCitedInResponse": True, "isSourceFiltered": False,
                    },
                }},
            ]},
        }],
    }


class FoundryWorkIQTests(unittest.TestCase):
    def setUp(self):
        self.identity = Mock(account="azure@example.com", tenant=AZURE_TENANT)
        self.identity.token.return_value = jwt({
            "aud": "https://search.azure.com", "scp": "user_impersonation",
        })

    def test_configuration_requires_preview_ack_and_pinned_user(self):
        env = {
            "FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE": TARGET.knowledge_base,
            "FOUNDRY_IQ_WORKIQ_SOURCE": TARGET.source,
            "IQ_M365_TENANT_ID": M365_TENANT, "IQ_WORKIQ_ACCOUNT": TARGET.account,
            "IQ_WORKIQ_USER_OID": USER, "IQ_WORKIQ_APP_ID": APP, "IQ_WORKIQ_CLIENT_ID": CLIENT,
            "IQ_WORKIQ_PREVIEW_ACK": "acknowledged",
        }
        ontology_target = foundry_ontology.OntologyTarget(
            TARGET.endpoint, "ontology-kb", "ontology-source", USER, APP,
        )
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(auth, "TRACK2_CONFIG", Path("/nonexistent-track2-config")),
        ):
            self.assertEqual(workiq.WorkIQTarget.from_environment(ontology_target), TARGET)
            with patch.dict(os.environ, {"IQ_WORKIQ_PREVIEW_ACK": ""}):
                with self.assertRaisesRegex(auth.AzureContextError, "Preview"):
                    workiq.WorkIQTarget.from_environment(ontology_target)
            with patch.dict(os.environ, {"IQ_WORKIQ_USER_OID": "bad-id"}):
                with self.assertRaisesRegex(auth.AzureContextError, "UUID"):
                    workiq.WorkIQTarget.from_environment(ontology_target)
            with patch.dict(os.environ, {"FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE": "ontology-kb"}):
                with self.assertRaisesRegex(auth.AzureContextError, "separate"):
                    workiq.WorkIQTarget.from_environment(ontology_target)

    def test_split_workiq_uses_b_search_token_but_keeps_the_m365_user_assertion(self):
        search = Mock(account="fabric@example.test", tenant="tenant-b")
        search.token.return_value = jwt({"aud": "https://search.azure.com", "scp": "user_impersonation"})
        user_assertion = assertion()
        with (
            patch.object(auth, "search_identity", return_value=search),
            patch.object(live_demo, "_json_request", return_value=response()) as request,
        ):
            result = workiq.retrieve(self.identity, TARGET, user_assertion, "Q1")
        self.identity.token.assert_not_called()
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(request.call_args.kwargs["token"], search.token.return_value)
        self.assertEqual(request.call_args.kwargs["extra_headers"]["x-ms-query-work-iq-source-authorization"], user_assertion)

    def test_preflight_requires_a_dedicated_source_and_correct_cross_tenant_app(self):
        kb = {"name": TARGET.knowledge_base, "knowledgeSources": [{"name": TARGET.source}]}
        source = {
            "name": TARGET.source, "kind": "workIQ", "workIQParameters": {
                "entraAppAuthentication": {
                    "applicationId": APP, "tenantId": M365_TENANT, "federatedCredentialId": FEDERATION,
                },
            },
        }
        with patch.object(live_demo, "_json_request", side_effect=[kb, source]):
            self.assertEqual(workiq.verify_target(self.identity, TARGET), TARGET)
        for mutate in ("extra-source", "wrong-tenant", "wrong-app", "bad-federation"):
            candidate_kb, candidate_source = copy.deepcopy(kb), copy.deepcopy(source)
            if mutate == "extra-source":
                candidate_kb["knowledgeSources"].append({"name": "other"})
            elif mutate == "wrong-tenant":
                candidate_source["workIQParameters"]["entraAppAuthentication"]["tenantId"] = AZURE_TENANT
            elif mutate == "wrong-app":
                candidate_source["workIQParameters"]["entraAppAuthentication"]["applicationId"] = CLIENT
            else:
                candidate_source["workIQParameters"]["entraAppAuthentication"]["federatedCredentialId"] = "wrong"
            with self.subTest(mutate=mutate), patch.object(
                live_demo, "_json_request", side_effect=[candidate_kb, candidate_source]
            ):
                with self.assertRaises(auth.AzureContextError):
                    workiq.verify_target(self.identity, TARGET)
        self.identity.tenant = M365_TENANT
        with patch.object(live_demo, "_json_request", side_effect=[kb, source]):
            self.assertEqual(workiq.verify_target(self.identity, TARGET), TARGET)
        del source["workIQParameters"]["entraAppAuthentication"]["tenantId"]
        with patch.object(live_demo, "_json_request", side_effect=[kb, source]):
            self.assertEqual(workiq.verify_target(self.identity, TARGET), TARGET)
        self.identity.tenant = AZURE_TENANT
        with patch.object(live_demo, "_json_request", side_effect=[kb, source]):
            with self.assertRaisesRegex(auth.AzureContextError, "M365 tenant"):
                workiq.verify_target(self.identity, TARGET)
        self.identity.account = TARGET.account
        with patch.object(live_demo, "_json_request") as request:
            with self.assertRaisesRegex(auth.AzureContextError, "separate query user"):
                workiq.verify_target(self.identity, TARGET)
            request.assert_not_called()

    def test_assertion_is_pinned_to_the_user_tenant_app_client_and_scope(self):
        for overrides in (
            {"aud": CLIENT}, {"scp": "User.Read"}, {"tid": AZURE_TENANT},
            {"oid": APP}, {"azp": APP}, {"exp": time.time() - 1}, {"exp": time.time() + 100},
        ):
            with self.subTest(overrides=overrides), patch.object(live_demo, "_json_request") as request:
                with self.assertRaises(auth.AzureContextError):
                    workiq.retrieve(self.identity, TARGET, assertion(**overrides), "Q1")
                request.assert_not_called()
        signed = assertion(aud=f"api://{APP}")
        self.assertEqual(workiq._validate_assertion(signed, TARGET), signed)

    def test_interactive_login_requests_only_the_workiq_app_scope(self):
        application = Mock()
        signed = assertion()
        application.acquire_token_interactive.return_value = {"access_token": signed}
        msal = types.ModuleType("msal")
        msal.PublicClientApplication = Mock(return_value=application)
        exceptions = types.ModuleType("msal.exceptions")
        exceptions.MsalError = type("MsalError", (Exception,), {})
        oauth = types.ModuleType("msal.oauth2cli.oauth2")
        oauth.BrowserInteractionTimeoutError = type("BrowserInteractionTimeoutError", (Exception,), {})
        with patch.dict(sys.modules, {
            "msal": msal, "msal.exceptions": exceptions, "msal.oauth2cli.oauth2": oauth,
        }):
            self.assertEqual(workiq.acquire_assertion(TARGET), signed)
        self.assertEqual(application.acquire_token_interactive.call_args.args[0], [f"api://{APP}/access_as_user"])
        self.assertEqual(application.acquire_token_interactive.call_args.kwargs["login_hint"], TARGET.account)
        self.assertEqual(application.acquire_token_interactive.call_args.kwargs["prompt"], "none")

    def test_silent_only_native_session_overrides_wizard_and_interactive_browser_flags(self):
        application = Mock()
        application.get_accounts.return_value = [{"username": TARGET.account}]
        msal = types.ModuleType("msal")
        msal.PublicClientApplication = Mock()
        exceptions = types.ModuleType("msal.exceptions")
        exceptions.MsalError = type("MsalError", (Exception,), {})
        oauth = types.ModuleType("msal.oauth2cli.oauth2")
        oauth.BrowserInteractionTimeoutError = type("BrowserInteractionTimeoutError", (Exception,), {})
        with patch.dict(sys.modules, {
            "msal": msal, "msal.exceptions": exceptions, "msal.oauth2cli.oauth2": oauth,
        }), patch.dict(os.environ, {
            "IQ_MSAL_CACHE_DIR": "/unused-test-cache", browser_auth.WIZARD_USER_SIGNIN: "1",
        }, clear=True), patch.object(workiq.auth_session, "public_client", return_value=application), \
                patch.object(browser_auth, "recover_signin") as recover, \
                patch.object(sys, "stderr", io.StringIO()):
            signed = assertion()
            application.acquire_token_silent_with_error.return_value = {"access_token": signed}
            self.assertEqual(workiq.acquire_assertion(TARGET, interactive=True, silent_only=True), signed)
            application.acquire_token_silent_with_error.return_value = None
            with self.assertRaises(live_demo.LiveServiceError):
                workiq.acquire_assertion(TARGET, interactive=True, silent_only=True)
        application.acquire_token_interactive.assert_not_called()
        recover.assert_not_called()

    def test_wizard_query_user_recovery_keeps_scope_and_rejects_another_users_token(self):
        application = Mock()
        msal = types.ModuleType("msal")
        msal.PublicClientApplication = Mock(return_value=application)
        exceptions = types.ModuleType("msal.exceptions")
        exceptions.MsalError = type("MsalError", (Exception,), {})
        oauth = types.ModuleType("msal.oauth2cli.oauth2")
        oauth.BrowserInteractionTimeoutError = type("BrowserInteractionTimeoutError", (Exception,), {})
        with (
            patch.dict(sys.modules, {"msal": msal, "msal.exceptions": exceptions, "msal.oauth2cli.oauth2": oauth}),
            patch.object(browser_auth.sys.stdin, "isatty", return_value=True),
            patch.object(sys, "stderr", io.StringIO()) as errors,
        ):
            for interactive, overrides in ((False, {}), (False, {"oid": APP}), (True, {}), (True, {"oid": APP})):
                env = {} if interactive else {browser_auth.WIZARD_USER_SIGNIN: "1"}
                with self.subTest(interactive=interactive, overrides=overrides), patch.dict(os.environ, env, clear=True):
                    signed = assertion(**overrides)
                    application.reset_mock()
                    application.acquire_token_interactive.side_effect = [
                        {"error": "login_required"}, {"access_token": signed},
                    ]
                    if overrides:
                        with self.assertRaisesRegex(auth.AzureContextError, "configured user"):
                            workiq.acquire_assertion(TARGET, interactive=interactive)
                    else:
                        self.assertEqual(workiq.acquire_assertion(TARGET, interactive=interactive), signed)
                    calls = application.acquire_token_interactive.call_args_list
                    self.assertEqual([call.kwargs["prompt"] for call in calls], ["none", None])
                    for call in calls:
                        self.assertEqual(call.args[0], [f"api://{APP}/access_as_user"])
                        self.assertEqual(call.kwargs["login_hint"], TARGET.account)
                    self.assertNotIn(signed, errors.getvalue())

    def test_retrieve_uses_distinct_assertion_and_proves_activity_and_source_links(self):
        signed = assertion()
        with patch.object(live_demo, "_json_request", return_value=response()) as request:
            result = workiq.retrieve(self.identity, TARGET, signed, "Q1")
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["references"][0]["citationId"], "workiq-1")
        self.assertEqual(result["references"][0]["links"][0]["url"], "https://tenant.sharepoint.com/sites/demo/doc")
        self.assertEqual(result["identity"]["userObjectId"], USER)
        self.assertEqual(result["identity"]["loginHint"], TARGET.account)
        self.assertNotIn("account", result["identity"])
        kwargs = request.call_args.kwargs
        self.assertEqual(kwargs["token"], self.identity.token.return_value)
        self.assertEqual(kwargs["extra_headers"], {"x-ms-query-work-iq-source-authorization": signed})
        self.assertEqual(kwargs["expected_status"], 200)
        self.assertEqual(kwargs["timeout"], 130)
        self.assertEqual(kwargs["body"]["maxRuntimeInSeconds"], 120)
        self.assertTrue(kwargs["body"]["knowledgeSourceParams"][0]["failOnError"])
        self.assertNotIn(signed, json.dumps(result))
        with self.assertRaises(ValueError):
            workiq.retrieve(self.identity, TARGET, signed, "send a message")

    def test_workiq_preflight_and_retrieval_use_real_http_request_headers(self):
        signed = assertion()
        payloads = [
            {"name": TARGET.knowledge_base, "knowledgeSources": [{"name": TARGET.source}]},
            {"name": TARGET.source, "kind": "workIQ", "workIQParameters": {
                "entraAppAuthentication": {
                    "applicationId": APP, "tenantId": M365_TENANT, "federatedCredentialId": FEDERATION,
                },
            }},
            response(),
        ]
        requests = []

        def send(request, timeout):
            requests.append((request, timeout))
            result = Mock(status=200)
            result.headers = {"Content-Type": "application/json"}
            result.read.return_value = json.dumps(payloads[len(requests) - 1]).encode()
            result.__enter__ = Mock(return_value=result)
            result.__exit__ = Mock(return_value=False)
            return result

        opener = Mock()
        opener.open.side_effect = send
        with patch.object(live_demo.urllib.request, "build_opener", return_value=opener):
            workiq.verify_target(self.identity, TARGET)
            result = workiq.retrieve(self.identity, TARGET, signed, "Q1")

        self.assertEqual([item[0].get_method() for item in requests], ["GET", "GET", "POST"])
        request, timeout = requests[-1]
        self.assertIn("knowledgebases('work-kb')/retrieve?", request.full_url)
        self.assertEqual(request.get_header("Authorization"), f"Bearer {self.identity.token.return_value}")
        self.assertEqual(request.get_header("X-ms-query-work-iq-source-authorization"), signed)
        self.assertEqual(timeout, 130)
        self.assertEqual(json.loads(request.data)["knowledgeSourceParams"][0]["kind"], "workIQ")
        self.assertEqual(result["status"], "succeeded")
        self.assertNotIn(signed, json.dumps(result))

    def test_no_cited_accessible_source_is_not_evidence(self):
        for change in ("empty", "filtered", "uncited", "unsafe", "no-text", "mixed-citations"):
            data = response()
            if change == "empty":
                data["references"] = []
            elif change == "no-text":
                data["references"][0]["sourceData"]["parts"][0]["text"] = ""
            elif change == "mixed-citations":
                data["references"][0]["sourceData"]["parts"][1]["data"]["cite-2"] = {
                    "targetLink": "https://tenant.sharepoint.com/sites/demo/filtered",
                    "isCitedInResponse": True, "isSourceFiltered": True,
                }
            else:
                item = data["references"][0]["sourceData"]["parts"][1]["data"]["cite-1"]
                if change == "filtered":
                    item["isSourceFiltered"] = True
                elif change == "uncited":
                    item["isCitedInResponse"] = False
                else:
                    item["targetLink"] = "https://user:password@malicious.example/"
            if change not in ("empty", "no-text"):
                data["references"][0]["sourceData"]["parts"][0]["text"] += (
                    " See [workshop](https://tenant.sharepoint.com/sites/demo/doc)."
                )
            with self.subTest(change=change), patch.object(live_demo, "_json_request", return_value=data):
                self.assertEqual(workiq.retrieve(self.identity, TARGET, assertion(), "Q1")["status"], "no-evidence")

    def test_source_bound_text_succeeds_without_structured_citation_metadata(self):
        for text in (
            "The campaign needs payment reconciliation.",
            "See [workshop](https://tenant.sharepoint.com/sites/demo/doc).",
        ):
            data = response()
            data["references"][0]["sourceData"]["parts"] = [{"text": text}]
            with self.subTest(text=text):
                result = workiq.parse_response(data, TARGET, "Q1")
                self.assertEqual(result["status"], "succeeded")
                self.assertEqual(result["citationMetadataStatus"], "not-provided")
                ref = result["references"][0]
                self.assertEqual(ref["text"], text)
                self.assertEqual(ref["activitySource"], 7)
                self.assertEqual(ref["citationMetadataStatus"], "not-provided")
                self.assertEqual(ref["links"], [])
                self.assertNotIn("isCitedInResponse", json.dumps(result))
                self.assertNotIn("isSourceFiltered", json.dumps(result))

    def test_mixed_references_preserve_metadata_availability_per_reference(self):
        data = response()
        second = copy.deepcopy(data["references"][0])
        second.update(id="ref-2")
        second["sourceData"]["parts"] = [{"text": "A second native passage."}]
        data["references"].append(second)
        result = workiq.parse_response(data, TARGET, "Q1")
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["citationMetadataStatus"], "partial")
        self.assertEqual(
            [ref["citationMetadataStatus"] for ref in result["references"]],
            ["provided", "not-provided"],
        )
        self.assertEqual(result["references"][1]["links"], [])

    def test_activity_mismatch_or_partial_transport_fails(self):
        for mutation in ("wrong-activity", "warning", "invalid-id"):
            data = response()
            if mutation == "wrong-activity":
                data["references"][0]["activitySource"] = 99
            elif mutation == "warning":
                data["activity"][0]["warning"] = {"code": "Partial"}
            else:
                data["activity"][0]["id"] = None
            with self.subTest(mutation=mutation), patch.object(live_demo, "_json_request", return_value=data):
                with self.assertRaises(live_demo.LiveServiceError):
                    workiq.retrieve(self.identity, TARGET, assertion(), "Q1")
        partial = live_demo.LiveHttpError("HTTP 206 partial", 206, None)
        with patch.object(live_demo, "_json_request", side_effect=partial):
            with self.assertRaises(live_demo.LiveHttpError):
                workiq.retrieve(self.identity, TARGET, assertion(), "Q1")

    def test_document_truncation_keeps_native_text_and_citation_availability(self):
        data = response()
        warning = "1 retrieved document had title or content truncated to fit per-document size limits."
        data["activity"][0]["warning"] = warning
        result = workiq.parse_response(data, TARGET, "Q1")
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["activity"][0]["warning"], warning)
        data["references"][0]["sourceData"]["parts"].pop()
        result = workiq.parse_response(data, TARGET, "Q1")
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["citationMetadataStatus"], "not-provided")
        self.assertEqual(result["activity"][0]["warning"], warning)


if __name__ == "__main__":
    unittest.main()
