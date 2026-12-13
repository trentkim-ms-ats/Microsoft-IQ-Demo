import json
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from tests.test_foundry_agent import TARGET
from tools import diagnose_foundry_routes as routes, live_demo


class FoundryRouteDiagnosticTests(unittest.TestCase):
    workspace = (
        "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/logs/"
        "providers/Microsoft.OperationalInsights/workspaces/existing"
    )

    def run_diagnostic(self, *, partial=False, foreign=False, metrics_error=False, request_ids=()):
        requests = []
        token = "never-record-token"
        identity = Mock()
        identity.token.return_value = token

        def http(url, **kwargs):
            requests.append((url, kwargs))
            self.assertTrue(kwargs["no_redirect"])
            self.assertEqual(kwargs["expected_status"], 200)
            self.assertEqual(kwargs["token"], token)
            if "/deployments/" in url:
                return {"properties": {"model": {"name": TARGET.model}, "capabilities": {"responses": "true"}}}
            if "/diagnosticSettings?" in url:
                return {"value": [{"properties": {
                    "workspaceId": self.workspace.replace("000000000001", "000000000002") if foreign else self.workspace,
                    "logs": [{"categoryGroup": "allLogs", "enabled": True}], "storageAccountId": "excluded",
                }}]}
            if "/workspaces/" in url and "management.azure.com" in url:
                return {"properties": {"customerId": "00000000-0000-0000-0000-000000000003",
                                       "private": "do-not-export"}}
            if "loganalytics.azure.com" in url:
                query = kwargs["body"]["query"]
                self.assertIn("TimeGenerated > ago(12h)", query)
                self.assertIn("_ResourceId =~", query)
                self.assertNotIn("promptText", query)
                return {"tables": [], **({"error": {"code": "PartialError"}} if partial else {})}
            if "/metricDefinitions?" in url:
                return {"value": [{"name": {"value": name}, "dimensions": [{"value": "ApiName"}]}
                                  for name in ("AzureOpenAIRequests", "ProcessedPromptTokens", "GeneratedTokens")]}
            if "/metrics?" in url:
                self.assertRegex(parse_qs(urlsplit(url).query)["timespan"][0],
                                 r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ/\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
                return {"value": [{"name": {"value": name}, "errorCode": "BadRequest" if metrics_error else "Success"}
                                  for name in ("AzureOpenAIRequests", "ProcessedPromptTokens", "GeneratedTokens")]}
            raise AssertionError("Unexpected diagnostic URL: " + url)

        def project(identity, path):
            if path.startswith("/deployments?"):
                return {"value": [{"name": TARGET.model, "modelName": TARGET.model,
                                   "capabilities": {"chat_completion": "true"}}]}
            if path.startswith("/connections?"):
                return {"value": [{"name": "native", "type": "RemoteTool", "credentials": {"secret": "excluded"}}]}
            raise AssertionError("No inference or agent mutation is allowed.")

        with patch.object(routes.foundry_agent.AgentTarget, "from_environment", return_value=TARGET), \
                patch.object(routes.auth, "require_separate_identity", return_value=identity), \
                patch.object(routes, "_search_diagnostic_destinations", return_value={"settings": []}), \
                patch.object(routes, "_fabric_source_access", return_value={}), \
                patch.object(routes, "_fabric_ai_settings", return_value={}), \
                patch.object(routes.diagnose_fabric_caller, "run", return_value={}), \
                patch.object(routes, "_caller_sign_ins", return_value={}), \
                patch.object(routes.foundry_agent, "verify_target"), \
                patch.object(routes.foundry_agent.AgentTarget, "request", side_effect=project), \
                patch.object(live_demo, "_json_request", side_effect=http), patch("builtins.print"):
            result = routes.run(request_ids)
        return result, requests

    def test_ai_settings_are_read_only_scoped_and_do_not_export_group_identifiers(self):
        knowledge = Mock()
        knowledge.sql_agent.workspace = "workspace"
        capacity = "00000000-0000-0000-0000-000000000003"
        settings = {"value": [
            {"settingName": "Copilot", "enabled": True,
             "enabledSecurityGroups": [{"graphId": "private-group", "name": "private-name"}]},
            {"settingName": "Agent365Observability", "enabled": False,
             "title": "Enable sending observability data from Fabric agents to Agent 365"},
            {"settingName": "UnrelatedSetting", "enabled": True},
        ]}
        with patch.object(routes.auth, "ontology_identity"), \
                patch.object(routes.fabric_graph, "_token", return_value="private-token"), \
                patch.object(routes.foundry_knowledge.KnowledgeTarget, "from_environment", return_value=knowledge), \
                patch.object(live_demo, "_json_request", side_effect=[
                    {"id": "workspace", "capacityId": capacity}, settings,
                    live_demo.LiveHttpError("Forbidden", 403, None),
                ]) as request:
            result = routes._fabric_ai_settings("operator")
        self.assertEqual(result["tenant"]["settings"][0]["enabledGroupCount"], 1)
        self.assertEqual(len(result["tenant"]["settings"]), 2)
        self.assertFalse(result["tenant"]["settings"][1]["enabled"])
        self.assertEqual(result["capacityOverrides"]["status"], "unavailable")
        self.assertNotIn("private-", json.dumps(result))
        for call in request.call_args_list:
            self.assertNotIn("method", call.kwargs)
            self.assertTrue(call.kwargs["no_redirect"])
        self.assertIn(f"/capacities/{capacity}/delegatedTenantSettingOverrides", request.call_args.args[0])

    def test_partial_ai_settings_never_confirm_user_eligibility(self):
        knowledge = Mock()
        knowledge.sql_agent.workspace = "workspace"
        for page in ({"value": [], "continuationToken": "more"}, {"value": [{
            "settingName": "Copilot", "enabled": True, "enabledSecurityGroups": "invalid",
        }]}):
            with self.subTest(page=page), \
                    patch.object(routes.auth, "ontology_identity"), \
                    patch.object(routes.fabric_graph, "_token", return_value="token"), \
                    patch.object(routes.foundry_knowledge.KnowledgeTarget, "from_environment", return_value=knowledge), \
                    patch.object(live_demo, "_json_request", side_effect=[
                        {"id": "workspace", "capacityId": "00000000-0000-0000-0000-000000000003"},
                        page, {"value": []},
                    ]):
                result = routes._fabric_ai_settings("operator")
            self.assertEqual(result["tenant"]["status"], "unavailable")

    def test_caller_sign_ins_are_bounded_to_pinned_user_and_report_only_error_metadata(self):
        user = "00000000-0000-0000-0000-000000000003"
        identity = Mock(tenant="tenant")
        payload = {"value": [{
            "userId": user, "createdDateTime": "2026-12-09T14:30:00Z",
            "resourceDisplayName": "Microsoft Power BI",
            "appDisplayName": "Azure AI Search",
            "appId": "00000000-0000-0000-0000-000000000005",
            "resourceId": "00000000-0000-0000-0000-000000000006",
            "conditionalAccessStatus": "success",
            "correlationId": "00000000-0000-0000-0000-000000000004",
            "status": {"errorCode": 65001, "failureReason": "user token required; private-user"},
            "userPrincipalName": "private-user", "ipAddress": "private-address",
        }, {
            "userId": user, "resourceDisplayName": "private-unrecognized-resource",
            "status": {"errorCode": 53003, "failureReason": "private-policy"},
            "conditionalAccessStatus": "failure",
        }]}
        with patch.object(routes.foundry_knowledge.KnowledgeTarget, "from_environment"), \
                patch.object(routes.run_track4_demo, "_agent_query_identity", return_value=identity), \
                patch.object(routes.auth, "token_claims", return_value={"tid": "tenant", "oid": user}), \
                patch.object(live_demo, "_json_request", return_value=payload) as http:
            result = routes._caller_sign_ins()
        event = result["callers"]["queryUser"]["events"][0]
        self.assertEqual(event["errorCode"], 65001)
        self.assertEqual(event["resourceKind"], "fabric")
        self.assertEqual(event["clientKind"], "search")
        self.assertEqual(event["correlationId"], payload["value"][0]["correlationId"])
        self.assertEqual(event["clientApplicationId"], payload["value"][0]["appId"])
        self.assertEqual(event["resourceApplicationId"], payload["value"][0]["resourceId"])
        self.assertEqual(event["conditionalAccessStatus"], "success")
        unknown = result["callers"]["queryUser"]["events"][1]
        self.assertEqual(unknown["resourceKind"], "other")
        self.assertEqual(unknown["conditionalAccessStatus"], "failure")
        self.assertEqual(unknown["errorCode"], 53003)
        self.assertEqual(result["callers"]["queryUser"]["status"], "collected")
        self.assertNotIn("private-", json.dumps(result))
        for call in http.call_args_list:
            self.assertIn("/beta/auditLogs/signIns?", call.args[0])
            query = parse_qs(urlsplit(call.args[0]).query)
            self.assertIn(f"userId eq '{user}'", query["$filter"][0])
            self.assertIn("createdDateTime ge", query["$filter"][0])
            self.assertIn("nonInteractiveUser", query["$filter"][0])
            self.assertEqual(query["$top"], ["30"])
            self.assertNotIn("method", call.kwargs)

    def test_caller_audit_denial_or_foreign_user_is_explicitly_unavailable(self):
        identity = Mock(tenant="tenant")
        user = "00000000-0000-0000-0000-000000000003"
        for response in (live_demo.LiveHttpError("No audit permission", 403, None),
                         live_demo.LiveHttpError("Throttled", 429, "60"), {"value": [{
            "userId": "another-user", "status": {"errorCode": 0},
        }]}):
            with self.subTest(response=response), \
                    patch.object(routes.foundry_knowledge.KnowledgeTarget, "from_environment"), \
                    patch.object(routes.run_track4_demo, "_agent_query_identity", return_value=identity), \
                    patch.object(routes.auth, "token_claims", return_value={"tid": "tenant", "oid": user}), \
                    patch.object(live_demo, "_json_request", side_effect=[response]) as http:
                result = routes._caller_sign_ins()
            self.assertEqual(result["callers"]["queryUser"]["status"], "unavailable")
            self.assertEqual(http.call_count, 1)
            if isinstance(response, live_demo.LiveHttpError) and response.status == 429:
                self.assertEqual(result["callers"]["queryUser"]["retryAfter"], "60")

    def test_historical_caller_audit_uses_only_correlated_request_times(self):
        tables = [{"columns": [{"name": "TimeGenerated"}], "rows": [
            ["2026-12-09T14:32:40.0000000Z"], ["2026-12-09T14:33:51.35Z"], ["2026-12-09T14:35:27Z"],
        ]}]
        with patch.object(routes, "_caller_sign_ins", return_value={"callers": {}}) as collect:
            routes._request_sign_ins(tables)
        self.assertEqual(collect.call_args.kwargs["start"].isoformat(), "2026-12-09T14:31:40+00:00")
        self.assertEqual(collect.call_args.kwargs["end"].isoformat(), "2026-12-09T14:36:27+00:00")
        self.assertEqual(collect.call_args.kwargs["row_limit"], 200)
        tables[0]["rows"].append(["2026-12-09T15:35:27Z"])
        with patch.object(routes, "_caller_sign_ins") as collect:
            with self.assertRaisesRegex(ValueError, "15-minute"):
                routes._request_sign_ins(tables)
        collect.assert_not_called()

    def test_request_audit_includes_request_duration_before_completion(self):
        tables = [{"columns": [{"name": "TimeGenerated"}, {"name": "DurationMs"}], "rows": [
            ["2026-12-10T14:39:01.678Z", 96987],
            ["2026-12-10T14:39:01.476Z", 96724],
        ]}]
        with patch.object(routes, "_caller_sign_ins", return_value={"callers": {}}) as collect:
            routes._request_sign_ins(tables)
        self.assertEqual(collect.call_args.kwargs["start"].isoformat(), "2026-12-10T14:36:24.691000+00:00")
        self.assertEqual(collect.call_args.kwargs["end"].isoformat(), "2026-12-10T14:40:01.678000+00:00")
        for duration in (-1, 900001, "96987"):
            with self.subTest(duration=duration), patch.object(routes, "_caller_sign_ins") as collect:
                tables[0]["rows"][0][1] = duration
                with self.assertRaises(ValueError):
                    routes._request_sign_ins(tables)
                collect.assert_not_called()

    def test_request_window_can_compare_each_pinned_callers_own_sign_ins(self):
        users = {"query-token": "00000000-0000-0000-0000-000000000003",
                 "operator-token": "00000000-0000-0000-0000-000000000004"}
        query, operator = Mock(tenant="tenant"), Mock(tenant="tenant")
        query.token.return_value = "query-token"
        operator.token.return_value = "operator-token"

        def response(url, **kwargs):
            user = users[kwargs["token"]]
            self.assertIn(f"userId eq '{user}'", parse_qs(urlsplit(url).query)["$filter"][0])
            return {"value": [{"userId": user, "resourceDisplayName": "Microsoft SQL Azure",
                               "status": {"errorCode": 0}}]}

        with patch.object(routes.foundry_knowledge.KnowledgeTarget, "from_environment"), \
                patch.object(routes.run_track4_demo, "_agent_query_identity", return_value=query), \
                patch.object(routes.auth, "ontology_identity", return_value=operator), \
                patch.object(routes.auth, "token_claims", side_effect=lambda token: {
                    "tid": "tenant", "oid": users[token],
                }), patch.object(live_demo, "_json_request", side_effect=response) as http:
            result = routes._caller_sign_ins(operator="existing-operator")
        self.assertEqual(http.call_count, 2)
        for label in ("queryUser", "fabricOperator"):
            self.assertEqual(result["callers"][label]["status"], "collected")
            self.assertEqual(result["callers"][label]["events"][0]["resourceKind"], "sql")
        self.assertNotIn("-token", json.dumps(result))

    def test_source_access_compares_both_users_with_read_only_metadata_and_no_tokens_in_report(self):
        knowledge = Mock()
        knowledge.sql_agent.workspace = "workspace"
        knowledge.sql_agent.agent = "agent"
        knowledge.sql_agent.artifact = "lakehouse"
        operator, query = Mock(), Mock()
        operator.token.return_value = "private-operator-token"
        query.token.return_value = "private-query-token"
        seen = []

        def metadata(url, **kwargs):
            self.assertNotIn("method", kwargs)
            self.assertNotIn("body", kwargs)
            seen.append((url, kwargs["token"]))
            if kwargs["token"] == "private-query-token":
                raise live_demo.LiveHttpError("Not authorized", 403, None)
            return {"id": url.rsplit("/", 1)[1], "displayName": "not-exported"}

        with patch.object(routes.foundry_knowledge.KnowledgeTarget, "from_environment", return_value=knowledge), \
                patch.object(routes.auth, "ontology_identity", return_value=operator), \
                patch.object(routes.run_track4_demo, "_agent_query_identity", return_value=query), \
                patch.object(routes.auth, "token_claims", return_value={
                    "tid": "tenant", "appid": "client", "scp": "user_impersonation",
                }), patch.object(live_demo, "_json_request", side_effect=metadata):
            result = routes._fabric_source_access("existing-operator")
        self.assertEqual(len(seen), 6)
        self.assertTrue(result["sameTenantClientAndScopes"])
        self.assertEqual(result["fabricOperator"]["metadata"]["sqlDataAgent"]["status"], "readable")
        self.assertEqual(result["queryUser"]["metadata"]["sqlDataAgent"]["httpStatus"], 403)
        self.assertNotIn("private-", json.dumps(result))
        self.assertNotIn("not-exported", json.dumps(result))

    def test_source_access_reports_unavailable_token_and_rejects_wrong_resource_without_inference(self):
        knowledge = Mock()
        knowledge.sql_agent.workspace = "workspace"
        knowledge.sql_agent.agent = "agent"
        knowledge.sql_agent.artifact = "lakehouse"
        query = Mock()
        query.token.side_effect = live_demo.LiveServiceError("Pinned user token unavailable.")
        with patch.object(routes.foundry_knowledge.KnowledgeTarget, "from_environment", return_value=knowledge), \
                patch.object(routes.auth, "ontology_identity"), \
                patch.object(routes.run_track4_demo, "_agent_query_identity", return_value=query), \
                patch.object(routes.auth, "token_claims", return_value={
                    "tid": "tenant", "appid": "client", "scp": "user_impersonation",
                }), patch.object(live_demo, "_json_request", return_value={"id": "wrong-item"}) as request:
            result = routes._fabric_source_access("existing-operator")
        self.assertEqual(request.call_count, 3)
        self.assertFalse(result["sameTenantClientAndScopes"])
        self.assertEqual(result["queryUser"]["token"]["status"], "unavailable")
        for item in result["fabricOperator"]["metadata"].values():
            self.assertEqual(item["status"], "unavailable")
            self.assertIn("requested resource", item["error"])

    def test_search_diagnostic_destinations_use_search_identity_and_read_only_resource_scope(self):
        target = Mock(subscription="search-sub", search_id="/subscriptions/search-sub/searchServices/demo")
        identity = Mock()
        identity.token.return_value = "private-token"
        response = {"value": [{"properties": {
            "workspaceId": self.workspace, "storageAccountId": "not-exported",
            "logs": [{"category": "OperationLogs", "enabled": True, "private": "not-exported"}],
        }}]}
        with patch.object(routes.provision_foundry_iq.Target, "from_environment", return_value=target), \
                patch.object(routes.auth, "search_identity", return_value=identity) as select, \
                patch.object(live_demo, "_json_request", return_value=response) as http:
            result = routes._search_diagnostic_destinations("operator")
        select.assert_called_once_with("operator")
        identity.token.assert_called_once_with(scope="https://management.azure.com/.default", subscription="search-sub")
        self.assertIn(target.search_id + "/providers/Microsoft.Insights/diagnosticSettings?", http.call_args.args[0])
        self.assertNotIn("method", http.call_args.kwargs)
        self.assertTrue(http.call_args.kwargs["no_redirect"])
        self.assertEqual(result["settings"][0]["logs"], [{"category": "OperationLogs", "categoryGroup": None, "enabled": True}])
        self.assertNotIn("private", json.dumps(result))
        self.assertNotIn("not-exported", json.dumps(result))

    def test_partial_or_malformed_search_settings_are_not_reported_as_no_logs(self):
        for response in ({"value": [], "nextLink": "more"}, {"value": [None]}, {"value": [{"properties": None}]}):
            with self.subTest(response=response), \
                    patch.object(routes.provision_foundry_iq.Target, "from_environment"), \
                    patch.object(routes.auth, "search_identity"), \
                    patch.object(live_demo, "_json_request", return_value=response):
                with self.assertRaisesRegex(live_demo.LiveServiceError, "invalid or incomplete"):
                    routes._search_diagnostic_destinations("operator")

    def test_scoped_read_only_metadata_and_logs_never_become_component_confirmation(self):
        result, requests = self.run_diagnostic()
        self.assertFalse(result["acceptanceEligible"])
        self.assertFalse(result["exactInternalComponentConfirmed"])
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["observations"]["accountDeployment"]["result"]["capabilities"], {"responses": "true"})
        self.assertEqual(result["observations"]["projectDeployment"]["result"]["capabilities"], {"chat_completion": "true"})
        self.assertEqual(result["observations"]["requestUsage"]["status"], "collected")
        self.assertEqual(result["observations"]["projectConnections"]["result"][0]["connectionType"], "RemoteTool")
        self.assertEqual(result["observations"]["deploymentMetrics"]["status"], "collected")
        for url, kwargs in requests:
            self.assertEqual(kwargs.get("method", "GET"), "POST" if "loganalytics.azure.com" in url else "GET")
        for private in ("excluded", "do-not-export", "never-record-token"):
            self.assertNotIn(private, json.dumps(result))

    def test_partial_telemetry_is_explicitly_unavailable_not_empty_success(self):
        result, _ = self.run_diagnostic(partial=True)
        self.assertEqual(result["observations"]["requestUsage"]["status"], "unavailable")
        self.assertIn("partial", result["observations"]["requestUsage"]["error"])

    def test_unapproved_subscription_workspace_is_not_queried(self):
        result, requests = self.run_diagnostic(foreign=True)
        self.assertEqual(result["observations"]["logWorkspace"]["status"], "unavailable")
        self.assertFalse(any("loganalytics.azure.com" in url for url, _ in requests))

    def test_request_filter_uses_only_validated_ids_and_preserves_structured_token_fields(self):
        identifier = "00000000-0000-0000-0000-000000000004"
        query = routes.queries(TARGET, [identifier])["requestUsage"]
        self.assertIn(f"CorrelationId in ('{identifier}')", query)
        self.assertIn("PromptTokenDetails=p.promptTokens", query)
        self.assertIn("GeneratedTokenDetails=p.generatedTokens", query)
        with self.assertRaises(ValueError):
            routes.queries(TARGET, ["' | take 1"])

    def test_scoped_run_queries_only_the_requested_log_rows_not_the_general_schema(self):
        identifier = "00000000-0000-0000-0000-000000000004"
        result, requests = self.run_diagnostic(request_ids=(identifier,))
        queries = [kwargs["body"]["query"] for url, kwargs in requests if "loganalytics.azure.com" in url]
        self.assertEqual(len(queries), 1)
        self.assertIn(f"CorrelationId in ('{identifier}')", queries[0])
        self.assertEqual(result["requestIds"], [identifier])

    def test_per_metric_failure_cannot_be_reported_as_collected(self):
        result, _ = self.run_diagnostic(metrics_error=True)
        self.assertEqual(result["observations"]["deploymentMetrics"]["status"], "unavailable")
        self.assertIn("per-metric", result["observations"]["deploymentMetrics"]["error"])

    def test_capacity_history_is_resource_scoped_paginated_and_never_resumes_or_records_raw_claims(self):
        resource = ("/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/fabric/"
                    "providers/Microsoft.Fabric/capacities/demo")
        target = Mock(resource_id=resource, subscription="00000000-0000-0000-0000-000000000001")
        identity = Mock(account="operator@demo.test")
        requests = []
        path = ("/subscriptions/" + target.subscription +
                "/providers/Microsoft.Insights/eventtypes/management/values")

        def request(url, **kwargs):
            requests.append(url)
            self.assertNotIn("method", kwargs)
            self.assertTrue(kwargs["no_redirect"])
            if "graph.microsoft.com" in url:
                self.assertIn("servicePrincipals(appId='00000000-0000-0000-0000-000000000004')", url)
                return {"appId": "00000000-0000-0000-0000-000000000004",
                        "displayName": "Capacity scheduler", "servicePrincipalType": "Application"}
            if "/availabilityStatuses/" in url:
                raise live_demo.LiveHttpError("AuthError", 409, None)
            if "/eventtypes/" not in url:
                return {"id": resource, "sku": {"name": "F4"}, "properties": {"state": "Paused"}}
            if "skiptoken=" in url:
                return {"value": []}
            self.assertIn(f"resourceUri eq '{resource}'", parse_qs(urlsplit(url).query)["$filter"][0])
            return {"value": [{
                "resourceId": resource, "eventTimestamp": "2026-12-08T15:00:00Z",
                "operationName": {"value": "Microsoft.Fabric/capacities/suspend/action"},
                "status": {"value": "Succeeded"}, "caller": "operator@demo.test",
                "claims": {"idtyp": "app", "appid": "00000000-0000-0000-0000-000000000004",
                           "private": "do-not-export"},
            }], "nextLink": "https://management.azure.com" + path + "?skiptoken=next"}

        with patch.object(routes.provision_fabric_capacity.Target, "from_environment", return_value=target), \
                patch.object(routes.auth, "require_fabric_identity", return_value=identity), \
                patch.object(live_demo, "_json_request", side_effect=request):
            result = routes.run_capacity_history()
        self.assertEqual(len(requests), 5)
        observations = result["observations"]
        self.assertEqual(observations["resourceHealth"]["status"], "unavailable")
        self.assertEqual(observations["capacityState"]["result"]["state"], "Paused")
        event = observations["activity"]["result"]["events"][0]
        self.assertEqual(event["status"], "Succeeded")
        self.assertTrue(event["callerMatchesPinnedOperator"])
        self.assertTrue(observations["activity"]["result"]["complete"])
        self.assertEqual(observations["suspensionActor"]["result"]["displayName"], "Capacity scheduler")
        self.assertFalse(result["cloudChanges"])
        self.assertNotIn("do-not-export", json.dumps(result))
        self.assertNotIn("operator@demo.test", json.dumps(result))

    def test_capacity_history_rejects_foreign_activity_pagination_before_forwarding_a_token(self):
        target = Mock(resource_id="/capacity", subscription="00000000-0000-0000-0000-000000000001")
        with patch.object(routes.provision_fabric_capacity.Target, "from_environment", return_value=target), \
                patch.object(routes.auth, "require_fabric_identity"), \
                patch.object(live_demo, "_json_request", side_effect=[
                    {"properties": {}}, {"id": "/capacity", "sku": {"name": "F4"}, "properties": {"state": "Paused"}},
                    {"value": [], "nextLink": "https://unapproved.example/next"},
                ]) as request:
            result = routes.run_capacity_history()
        self.assertEqual(request.call_count, 3)
        self.assertEqual(result["observations"]["activity"]["status"], "unavailable")
        self.assertIn("pagination", result["observations"]["activity"]["error"])

    def test_model_inventory_uses_only_the_pinned_account_and_excludes_unrelated_models(self):
        model = "gpt-6.1-sol"
        account = TARGET.resource_id.rsplit("/projects/", 1)[0]
        identity = Mock()
        identity.cli.side_effect = [
            [{"name": model, "format": "OpenAI", "version": "2026-10-01", "skus": [{"name": "GlobalStandard"}]},
             {"name": "unrelated", "format": "OpenAI", "version": "private"}],
            [{"name": "requested", "properties": {"model": {"name": model}, "provisioningState": "Succeeded"}},
             {"name": "excluded", "properties": {"model": {"name": "other"}}}],
            [{"name": {"value": "OpenAI.GlobalStandard." + model}, "limit": 400, "currentValue": 0}],
        ]
        with patch.object(routes.foundry_agent.AgentTarget, "from_environment", return_value=TARGET), \
                patch.object(routes.auth, "require_separate_identity", return_value=identity), \
                patch.object(routes.foundry_agent, "verify_target"), \
                patch.object(routes.foundry_agent, "verify_native_connection"), \
                patch.object(live_demo, "_json_request", return_value={"id": account, "location": "eastus"}):
            report = routes.model_inventory(model)
        self.assertEqual(len(report["availableModels"]), 1)
        self.assertEqual(report["requestedModel"], model)
        self.assertFalse(report["cloudChanges"])
        self.assertNotIn("excluded", json.dumps(report))
        self.assertNotIn("private", json.dumps(report))
        for call in identity.cli.call_args_list:
            self.assertIn("--subscription", call.args)
            self.assertNotIn("create", call.args)


if __name__ == "__main__":
    unittest.main()
