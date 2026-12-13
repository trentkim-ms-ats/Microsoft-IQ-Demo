import copy
import json
import time
import unittest
from unittest.mock import Mock, patch

from tests.test_foundry_data_agent import FIVE, response as five_response
from tests.test_foundry_knowledge import SPEC, TARGET, mixed_response
from tests.test_foundry_workiq import assertion, jwt, response
from tools import azure_demo_auth as auth, live_demo, track4_direct_retrieve as direct


class DirectRetrieveTests(unittest.TestCase):
    def setUp(self):
        self.identity = Mock(account=TARGET.workiq.account, tenant=TARGET.workiq.tenant)
        self.token = jwt({
            "aud": "https://search.azure.com", "scp": "user_impersonation",
            "tid": TARGET.workiq.tenant, "oid": TARGET.workiq.user_oid, "exp": time.time() + 3600,
        })
        self.identity.token.return_value = self.token

    def test_user_credentials_are_separate_and_not_returned(self):
        work_assertion = assertion()
        with patch.object(live_demo, "_json_request", return_value=mixed_response()) as request:
            result = direct.retrieve(self.identity, TARGET, work_assertion, "Q1", SPEC)
        options = request.call_args.kwargs
        self.assertEqual(options["token"], self.token)
        self.assertEqual(options["extra_headers"]["x-ms-query-source-authorization"], self.token)
        self.assertEqual(options["extra_headers"]["x-ms-query-work-iq-source-authorization"], work_assertion)
        self.assertEqual(options["body"]["maxRuntimeInSeconds"], 120)
        self.assertNotIn(work_assertion, json.dumps(result))
        self.assertNotIn(self.token, json.dumps(direct.summarize(result)))

    def test_workiq_only_uses_source_scoped_request_and_reports_citation_status(self):
        payload = response()
        payload["activity"][0]["knowledgeSourceName"] = TARGET.workiq.source
        with patch.object(live_demo, "_json_request", return_value=payload) as request:
            result = direct.retrieve(self.identity, TARGET, assertion(), "Q1", SPEC, workiq_only=True)
        params = request.call_args.kwargs["body"]["knowledgeSourceParams"]
        self.assertEqual([item["kind"] for item in params], ["workIQ"])
        self.assertEqual(result["workIQ"]["status"], "succeeded")
        self.assertEqual(direct.summarize(result)["workIQ"]["originalAccess"], "not-verified")

    def test_five_sources_are_required_and_checked_separately(self):
        with patch.object(live_demo, "_json_request", return_value=five_response()) as request:
            result = direct.retrieve(self.identity, FIVE, assertion(), "Q1", SPEC)
        self.assertEqual(set(result), {"fabric", "graph", "ontology", "workIQ", "web"})
        self.assertTrue(all(item["status"] == "succeeded" for item in result.values()))
        self.assertEqual(len(request.call_args.kwargs["body"]["knowledgeSourceParams"]), 5)

    def test_bad_assertion_and_wrong_query_user_fail_before_request(self):
        for token in ("", assertion(aud="wrong"), assertion(oid="wrong"), assertion(tid="wrong"),
                      assertion(azp="wrong"), assertion(scp="other"), assertion(exp=time.time() - 1)):
            with self.subTest(token=token), patch.object(live_demo, "_json_request") as request:
                with self.assertRaises((ValueError, auth.AzureContextError)):
                    direct.retrieve(self.identity, TARGET, token, "Q1", SPEC)
                request.assert_not_called()
        for override in ({"oid": "wrong"}, {"tid": "wrong"}, {"exp": time.time() - 1},
                         {"aud": "wrong"}, {"scp": ""}):
            claims = {"aud": "https://search.azure.com", "scp": "user_impersonation",
                      "tid": TARGET.workiq.tenant, "oid": TARGET.workiq.user_oid, "exp": time.time() + 3600}
            claims.update(override)
            self.identity.token.return_value = jwt(claims)
            with self.subTest(claims=override), patch.object(live_demo, "_json_request") as request:
                with self.assertRaises(auth.AzureContextError):
                    direct.retrieve(self.identity, TARGET, assertion(), "Q1", SPEC)
                request.assert_not_called()
        self.identity.account = "another@example.com"
        with patch.object(live_demo, "_json_request") as request:
            with self.assertRaises(auth.AzureContextError):
                direct.retrieve(self.identity, TARGET, assertion(), "Q1", SPEC)
            request.assert_not_called()

    def test_missing_workiq_activity_is_not_success(self):
        payload = copy.deepcopy(mixed_response())
        payload["activity"] = [row for row in payload["activity"] if row["type"] != "workIQ"]
        with patch.object(live_demo, "_json_request", return_value=payload):
            with self.assertRaises(live_demo.LiveServiceError):
                direct.retrieve(self.identity, TARGET, assertion(), "Q1", SPEC)


if __name__ == "__main__":
    unittest.main()
