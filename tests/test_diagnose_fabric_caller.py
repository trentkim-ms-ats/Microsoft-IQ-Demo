import base64
import json
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from tools import diagnose_fabric_caller as caller, live_demo


OPERATOR = "00000000-0000-0000-0000-000000000001"
QUERY = "00000000-0000-0000-0000-000000000002"


class FabricCallerDiagnosticTests(unittest.TestCase):
    def test_published_runtime_only_initializes_and_lists_never_calls_business_tool(self):
        target = SimpleNamespace(workspace=OPERATOR, agent=QUERY)
        tool = {"name": "private-agent-tool", "description": "private-description",
                "inputSchema": {"type": "object", "properties": {"question": {"type": "string"}}}}
        with patch.object(caller.fabric_graph, "_token", return_value="private-token"), \
                patch.object(live_demo, "_json_request", side_effect=[
                    ({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26"}},
                     200, {"Mcp-Session-Id": "private-session", "RequestId": OPERATOR}),
                    (None, 202, {}),
                    ({"jsonrpc": "2.0", "id": 2, "result": {"tools": [tool]}}, 200, {}),
                    (None, 200, {}),
                ]) as request:
            result = caller._published_runtime(Mock(), target)
        self.assertEqual(result["status"], "collected")
        self.assertFalse(result["dataToolCalled"])
        self.assertEqual(result["sessionCleanup"], "confirmed")
        self.assertEqual(result["initializeRequestIds"], {"requestid": OPERATOR})
        self.assertEqual([call.kwargs["body"]["method"] for call in request.call_args_list[:3]],
                         ["initialize", "notifications/initialized", "tools/list"])
        self.assertEqual(request.call_args.kwargs["method"], "DELETE")
        self.assertNotIn("private", json.dumps(result))

    def test_published_runtime_rejects_partial_tools_and_still_terminates_session(self):
        with patch.object(caller.fabric_graph, "_token", return_value="private-token"), \
                patch.object(live_demo, "_json_request", side_effect=[
                    ({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26"}},
                     200, {"Mcp-Session-Id": "private-session"}),
                    (None, 202, {}),
                    ({"jsonrpc": "2.0", "id": 2, "result": {"tools": [], "nextCursor": "more"}}, 200, {}),
                    (None, 200, {}),
                ]) as request:
            with self.assertRaisesRegex(live_demo.LiveServiceError, "one complete"):
                caller._published_runtime(Mock(), SimpleNamespace(workspace=OPERATOR, agent=QUERY))
        self.assertEqual(request.call_args.kwargs["method"], "DELETE")

    def test_explicit_published_probe_calls_only_allowlisted_question_without_retaining_answer(self):
        tool = {"name": "agent", "inputSchema": {"properties": {"question": {"type": "string"}}}}
        with patch.object(caller.fabric_graph, "_token", return_value="token"), \
                patch.object(live_demo, "_json_request", side_effect=[
                    ({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26"}},
                     200, {"Mcp-Session-Id": "session"}),
                    (None, 202, {}),
                    ({"jsonrpc": "2.0", "id": 2, "result": {"tools": [tool]}}, 200, {}),
                    ({"jsonrpc": "2.0", "id": 3, "result": {
                        "content": [{"type": "text", "text": "private-answer error"}], "isError": True,
                        "structuredContent": {
                            "errorCode": "FABRIC_AGENT_SQL_ACCESS", "requestId": OPERATOR,
                            "message": "private-question",
                        },
                        "_meta": {"error": {"statusCode": 403, "activityId": QUERY},
                                  "private": "do-not-export"},
                    }}, 200, {}),
                    (None, 200, {}),
                ]) as request:
            result = caller._published_runtime(
                Mock(), SimpleNamespace(workspace=OPERATOR, agent=QUERY), diagnostic_probe="sql-permissions",
            )
        self.assertTrue(result["dataToolCalled"])
        self.assertTrue(result["toolIsError"])
        self.assertTrue(result["possibleErrorMention"])
        self.assertNotIn("private-answer", json.dumps(result))
        self.assertEqual(request.call_args_list[3].kwargs["body"]["params"]["arguments"]["question"],
                         caller.foundry_agent.SQL_DIAGNOSTICS["sql-permissions"])
        self.assertEqual(result["structuredError"], {
            "resultFields": ["_meta", "content", "isError", "structuredContent"],
            "contentBlockTypes": ["text"],
            "structuredContentFields": ["errorCode", "message", "requestId"],
            "metaDiagnosticFields": ["activityid", "error", "statuscode"],
            "machineErrorCodes": ["FABRIC_AGENT_SQL_ACCESS"],
            "httpStatuses": [403],
            "requestIds": [OPERATOR, QUERY],
        })
        self.assertNotIn("private-question", json.dumps(result))
        self.assertEqual(request.call_args_list[3].kwargs["event_stream_response_id"], 3)
        self.assertEqual(request.call_args.kwargs["method"], "DELETE")

    def test_json_error_response_extracts_safe_nested_diagnostics_only(self):
        tool = {"name": "agent", "inputSchema": {"properties": {"question": {"type": "string"}}}}
        error_text = json.dumps({"error": {"code": "AccessDenied", "message": "permission denied",
                                           "details": [{"message": "private-answer"}]}})
        with patch.object(caller.fabric_graph, "_token", return_value="token"), \
                patch.object(live_demo, "_json_request", side_effect=[
                    ({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26"}}, 200, {}),
                    (None, 202, {}),
                    ({"jsonrpc": "2.0", "id": 2, "result": {"tools": [tool]}}, 200, {}),
                    ({"jsonrpc": "2.0", "id": 3, "result": {
                        "content": [{"type": "text", "text": error_text}], "isError": True,
                    }}, 200, {}),
                ]):
            result = caller._published_runtime(
                Mock(), SimpleNamespace(workspace=OPERATOR, agent=QUERY), diagnostic_probe="sql-permissions",
            )
        self.assertIn("AccessDenied", result["jsonErrorDiagnostics"]["codes"])
        self.assertIn("permission-denied", result["jsonErrorDiagnostics"]["messageIndicators"])
        self.assertNotIn("private-answer", json.dumps(result))

    def test_explicit_published_probe_uses_the_selected_allowlisted_question(self):
        tool = {"name": "agent", "inputSchema": {"properties": {"question": {"type": "string"}}}}
        with patch.object(caller.fabric_graph, "_token", return_value="token"), \
                patch.object(live_demo, "_json_request", side_effect=[
                    ({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26"}}, 200, {}),
                    (None, 202, {}),
                    ({"jsonrpc": "2.0", "id": 2, "result": {"tools": [tool]}}, 200, {}),
                    ({"jsonrpc": "2.0", "id": 3, "result": {
                        "content": [{"type": "text", "text": "2003"}], "isError": False,
                    }}, 200, {}),
                ]) as request:
            result = caller._published_runtime(
                Mock(), SimpleNamespace(workspace=OPERATOR, agent=QUERY), diagnostic_probe="order-count",
            )
        self.assertTrue(result["dataToolCalled"])
        self.assertFalse(result["toolIsError"])
        self.assertEqual(request.call_args_list[3].kwargs["body"]["params"]["arguments"]["question"],
                         caller.foundry_agent.SQL_DIAGNOSTICS["order-count"])

    def test_published_order_probe_recognizes_json_evidence_without_retaining_results(self):
        tool = {"name": "agent", "inputSchema": {"properties": {"question": {"type": "string"}}}}
        cases = (
            ("Result: dbo_workshop_orders_order_count.json", None, True, False),
            ('{"order_count":2003}', None, False, True),
            ("result ready", [{"order_count": 2003}], False, True),
            ('{"order_count":true}', None, False, False),
            ('{"order_count":-1}', None, False, False),
            ('{"order_count":2003,"other":"private"}', None, False, False),
            ("result is json formatted", None, False, False),
        )
        for text, structured, reference, row in cases:
            with self.subTest(text=text), patch.object(caller.fabric_graph, "_token", return_value="token"), \
                    patch.object(live_demo, "_json_request", side_effect=[
                        ({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26"}}, 200, {}),
                        (None, 202, {}),
                        ({"jsonrpc": "2.0", "id": 2, "result": {"tools": [tool]}}, 200, {}),
                        ({"jsonrpc": "2.0", "id": 3, "result": {
                            "content": [{"type": "text", "text": text}], "isError": False,
                            "structuredContent": structured,
                        }}, 200, {}),
                    ]):
                result = caller._published_runtime(
                    Mock(), SimpleNamespace(workspace=OPERATOR, agent=QUERY), diagnostic_probe="order-count",
                )
            self.assertEqual(result["jsonReferenceMention"], reference)
            self.assertEqual(result["orderCountRowPresent"], row)
            self.assertNotIn("2003", json.dumps(result))
            self.assertNotIn("private", json.dumps(result))

    def test_order_count_text_requires_a_valid_explicit_result(self):
        for text in ("order_count: 2003", "order_count is 2,003",
                     "| order_count |\n| --- |\n| 2003 |"):
            with self.subTest(text=text):
                self.assertTrue(caller._order_count_text(text))
        for text in ("order_count: -1", "order_count: 3.14", "order_count: 1,23",
                     "order_count.json", "SELECT COUNT(*) AS order_count FROM dbo.orders"):
            with self.subTest(text=text):
                self.assertFalse(caller._order_count_text(text))

    def test_published_error_text_is_detected_even_with_result_file_name(self):
        tool = {"name": "agent", "inputSchema": {"properties": {"question": {"type": "string"}}}}
        for text in ("Timeout fetching output.json", "No CSV result returned",
                     "Unable to retrieve output.json", "Unauthorized: order_count: 2003"):
            with self.subTest(text=text), patch.object(caller.fabric_graph, "_token", return_value="token"), \
                    patch.object(live_demo, "_json_request", side_effect=[
                        ({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26"}}, 200, {}),
                        (None, 202, {}),
                        ({"jsonrpc": "2.0", "id": 2, "result": {"tools": [tool]}}, 200, {}),
                        ({"jsonrpc": "2.0", "id": 3, "result": {
                            "content": [{"type": "text", "text": text}], "isError": False,
                        }}, 200, {}),
                    ]):
                result = caller._published_runtime(
                    Mock(), SimpleNamespace(workspace=OPERATOR, agent=QUERY), diagnostic_probe="order-count",
                )
                self.assertTrue(result["possibleErrorMention"])

    def test_error_excerpt_keeps_only_generic_words_and_never_identifiers(self):
        excerpt = caller._safe_error_excerpt(
            "Error: user private-person@example.com failed to access customer-123 with Bearer secret-token"
        )
        self.assertIn("error", excerpt)
        self.assertIn("failed", excerpt)
        for secret in ("private", "person", "example", "customer", "123", "bearer", "secret"):
            self.assertNotIn(secret, excerpt)
        self.assertIn("[redacted]", excerpt)

    def test_published_runtime_rejects_error_or_wrong_response_id_without_echoing_content(self):
        for payload in (
            {"jsonrpc": "2.0", "id": 1, "error": {"code": -32000, "message": "private-token private-question"}},
            {"jsonrpc": "2.0", "id": 99, "result": {"protocolVersion": "2025-03-26"}},
        ):
            with self.subTest(payload=payload), patch.object(caller.fabric_graph, "_token", return_value="token"), \
                    patch.object(live_demo, "_json_request", return_value=(payload, 200, {})) as request:
                with self.assertRaises(live_demo.LiveServiceError) as caught:
                    caller._published_runtime(Mock(), SimpleNamespace(workspace=OPERATOR, agent=QUERY))
                self.assertNotIn("private", str(caught.exception))
                self.assertEqual(request.call_count, 1)

    def test_published_runtime_does_not_forward_unsafe_session_headers(self):
        for session in ("unsafe\r\nAuthorization: private", "", "a" * 513):
            with self.subTest(session=session), patch.object(caller.fabric_graph, "_token", return_value="token"), \
                    patch.object(live_demo, "_json_request", return_value=(
                        {"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2025-03-26"}},
                        200, {"Mcp-Session-Id": session},
                    )) as request:
                with self.assertRaisesRegex(live_demo.LiveServiceError, "invalid session"):
                    caller._published_runtime(Mock(), SimpleNamespace(workspace=OPERATOR, agent=QUERY))
                self.assertEqual(request.call_count, 1)

    def test_item_permissions_keep_only_pinned_callers_not_names_or_other_users(self):
        result = caller._item_access({"accessDetails": [
            {"principal": {"id": QUERY, "type": "User", "displayName": "private-user"},
             "itemAccessDetails": {"permissions": ["Read"], "additionalPermissions": ["ReadData"]}},
            {"principal": {"id": "private-group", "type": "Group"},
             "itemAccessDetails": {"permissions": ["Read"]}},
        ]}, {"queryUser": QUERY, "fabricOperator": OPERATOR})
        self.assertEqual(result["callers"]["queryUser"][0]["additionalPermissions"], ["ReadData"])
        self.assertEqual(result["callers"]["fabricOperator"], [])
        self.assertEqual(result["otherPrincipalCount"], 1)
        self.assertNotIn("private", json.dumps(result))

    def test_role_constraints_and_direct_membership_exclude_policy_expressions(self):
        result = caller._roles({"value": [{
            "name": "private-role",
            "members": {"microsoftEntraMembers": [{"objectId": QUERY}],
                        "fabricItemMembers": [{"itemAccess": ["ReadAll"], "sourcePath": "private-path"}]},
            "decisionRules": [{"constraints": {"rows": [{"value": "private-predicate"}]}}],
        }]}, {"queryUser": QUERY, "fabricOperator": OPERATOR})
        role = result["roles"][0]
        self.assertTrue(role["directCallerMembership"]["queryUser"])
        self.assertFalse(role["directCallerMembership"]["fabricOperator"])
        self.assertTrue(role["rowConstraintsPresent"])
        self.assertEqual(role["inheritedItemAccess"], [["ReadAll"]])
        self.assertNotIn("private", json.dumps(result))

    def test_effective_access_distinguishes_omitted_columns_from_empty_allowlist(self):
        result = caller._principal_access({"value": [
            {"path": "Tables/dbo/workshop_orders", "access": ["Read"], "effect": "Permit"},
            {"path": "Tables/dbo/workshop_payments", "access": ["Read"], "effect": "Permit",
             "columns": [], "rows": "private-predicate"},
        ]})
        self.assertFalse(result["tables"]["workshop_orders"][0]["columnFilterPresent"])
        self.assertTrue(result["tables"]["workshop_payments"][0]["columnFilterPresent"])
        self.assertTrue(result["tables"]["workshop_payments"][0]["rowFilterPresent"])
        self.assertEqual(result["tables"]["workshop_customers"], [])
        self.assertNotIn("private", json.dumps(result))

    def test_partial_or_malformed_policy_does_not_report_no_restrictions(self):
        for payload in ({"value": [], "continuationToken": "more"}, {"value": [None]}, {"value": [{
            "path": "Tables/dbo/workshop_orders", "effect": "Deny", "access": ["Read"],
        }]}):
            with self.subTest(payload=payload):
                with self.assertRaises(live_demo.LiveServiceError):
                    caller._principal_access(payload)

    def test_public_expanded_access_reports_denials_and_constraints_without_exposing_them(self):
        payload = {"value": [
            {"type": "ExpandedTable", "path": "/Tables/dbo/workshop_orders",
             "effect": "Permit", "access": ["Read"], "rowsConstraint": "private-predicate",
             "columnConstraints": [{"name": "private-column"}]},
            {"type": "ExpandedTable", "path": "/Tables/dbo/workshop_payments",
             "effect": "Deny", "access": ["Read"]},
        ]}
        result = caller._public_principal_access(payload)
        self.assertTrue(result["tables"]["workshop_orders"][0]["rowFilterPresent"])
        self.assertTrue(result["tables"]["workshop_orders"][0]["columnFilterPresent"])
        self.assertEqual(result["tables"]["workshop_payments"][0]["effect"], "Deny")
        self.assertNotIn("private", json.dumps(result))
        for invalid in ({**payload, "continuationToken": "more"}, {"value": [
            {"type": "Table", "path": "/Tables/dbo", "effect": "Permit", "access": ["Read"]},
        ]}):
            with self.subTest(invalid=invalid), self.assertRaises(live_demo.LiveServiceError):
                caller._public_principal_access(invalid)

    def test_table_inventory_keeps_only_workshop_metadata_and_rejects_partial_results(self):
        payload = {"data": [
            {"name": "workshop_orders", "type": "Managed", "format": "Delta", "location": "private-path"},
            {"name": "private-table", "type": "External", "format": "Delta", "location": "private-path"},
        ]}
        result = caller._table_metadata(payload)
        self.assertEqual(result["tables"]["workshop_orders"], [{"type": "Managed", "format": "Delta"}])
        self.assertEqual(result["tables"]["workshop_payments"], [])
        self.assertEqual(result["listedTableCount"], 2)
        self.assertNotIn("private", json.dumps(result))
        with self.assertRaisesRegex(live_demo.LiveServiceError, "partial"):
            caller._table_metadata({**payload, "continuationToken": "more"})

    def test_sql_connection_metadata_compares_binding_without_retaining_the_host(self):
        server = "private-host.region.datawarehouse.fabric.microsoft.com"
        result = caller._connection_metadata({"connectionString": server.upper()}, server)
        self.assertTrue(result["matchesBoundLakehouse"])
        self.assertNotIn("private-host", json.dumps(result))
        self.assertFalse(caller._connection_metadata(
            {"connectionString": "different.datawarehouse.fabric.microsoft.com"}, server,
        )["matchesBoundLakehouse"])
        for invalid in ("https://" + server, "Server=" + server, None):
            with self.subTest(invalid=invalid), self.assertRaises(live_demo.LiveServiceError):
                caller._connection_metadata({"connectionString": invalid}, server)

    def test_delta_metadata_excludes_owner_paths_and_column_names_and_rejects_another_table(self):
        payload = {
            "name": "workshop_orders", "schema_name": "dbo", "data_source_format": "DELTA",
            "columns": [{"name": "private-column"}], "owner": "private-owner", "storage_location": "private-path",
        }
        result = caller._delta_table_metadata(payload)
        self.assertEqual(result["columnCount"], 1)
        self.assertNotIn("private", json.dumps(result))
        with self.assertRaises(live_demo.LiveServiceError):
            caller._delta_table_metadata({**payload, "name": "another-table"})

    def test_discovery_checks_binding_and_reports_only_publication_and_property_names(self):
        payload = {"workspace": {"id": "workspace", "name": "private-workspace"}, "items": [{
            "id": "agent", "name": "private-agent", "engines": [
                {"name": "Agent", "published": True, "endpoints": [
                    {"data": "private-url", "properties": {"Port": "private-value"}},
                ]},
            ],
        }]}
        result = caller._endpoint_discovery(payload, "workspace", "agent")
        self.assertEqual(result["engines"], [{
            "kind": "Agent", "published": True, "connectionPropertyNames": ["Port"],
        }])
        self.assertNotIn("private", json.dumps(result))
        with self.assertRaises(live_demo.LiveServiceError):
            caller._endpoint_discovery(payload, "another-workspace", "agent")
        payload["items"][0]["engines"][0]["endpoints"][0]["properties"] = []
        with self.assertRaises(live_demo.LiveServiceError):
            caller._endpoint_discovery(payload, "workspace", "agent")

    def test_pinned_read_only_probes_do_not_turn_denial_into_absent_policy(self):
        identities = {label: Mock(tenant="tenant", account=f"{label}@demo.test")
                      for label in ("fabricOperator", "queryUser")}
        for label, identity in identities.items():
            identity.token.return_value = label + "-token"
        knowledge = Mock()
        knowledge.sql_agent.workspace = "workspace"
        knowledge.sql_agent.agent = "agent"
        knowledge.sql_agent.artifact = "lakehouse"
        knowledge.sql_agent.kind = "sql"
        knowledge.graph_agent.agent = "graph-agent"
        knowledge.graph_agent.artifact = "graph-model"
        calls = []

        def request(url, **kwargs):
            calls.append((url, kwargs))
            self.assertEqual(kwargs.get("method", "GET"), "GET")
            self.assertTrue(kwargs["no_redirect"])
            if "/securityPolicy/principalAccess" in url:
                self.assertIn(kwargs["body"]["aadObjectId"], {OPERATOR, QUERY})
                self.assertEqual(kwargs["body"]["inputPath"], "Tables")
                raise live_demo.LiveHttpError("Not authorized for policy metadata", 403, None)
            if "/principalDataAccessRecords?" in url:
                self.assertIn(kwargs["token"], {"fabricOperator-token", "queryUser-token"})
                return {"value": [{"type": "ExpandedTable", "path": "/Tables/dbo/workshop_orders",
                                   "effect": "Permit", "access": ["Read"]}]}
            if "/me?" in url:
                if kwargs["token"].startswith("fabricOperator"):
                    raise live_demo.LiveHttpError("InvalidAuthenticationToken", 401, None)
                return {"id": QUERY, "userType": "Member", "accountEnabled": True,
                        "assignedPlans": [{"service": "PowerBI", "capabilityStatus": "Enabled"},
                                          {"service": "private-service", "capabilityStatus": "Suspended"}]}
            if "/dataAccessRoles" in url:
                return {"value": []}
            if url.endswith("/staging/datasources"):
                raise live_demo.LiveHttpError("Staging metadata unavailable", 403, None)
            if url.endswith("/sqlEndpoints"):
                return {"value": []}
            if url.endswith("/connectionString"):
                return {"connectionString": "private-host.datawarehouse.fabric.microsoft.com"}
            if "/endpoints" in url:
                return {"workspace": {"id": "workspace"}, "items": [{
                    "id": url.split("/")[-2], "engines": [{"name": "Agent", "published": True}],
                }]}
            if "onelake.table.fabric.microsoft.com" in url:
                if kwargs["token"].startswith("queryUser"):
                    raise live_demo.LiveHttpError("Not authorized for catalog metadata", 403, None)
                return {"name": "workshop_orders", "schema_name": "dbo", "data_source_format": "DELTA",
                        "columns": [{"name": "private-column"}]}
            if "/tables?" in url:
                if kwargs["token"].startswith("queryUser"):
                    raise live_demo.LiveHttpError("Not authorized for table metadata", 403, None)
                return {"data": [{"name": "workshop_orders", "type": "Managed", "format": "Delta",
                                  "location": "private-path"}]}
            if "/lakehouses/" in url:
                return {"id": "lakehouse", "displayName": "Workshop", "properties": {"sqlEndpointProperties": {
                    "id": "00000000-0000-0000-0000-000000000003", "provisioningStatus": "Success",
                    "connectionString": "private-host.datawarehouse.fabric.microsoft.com",
                }}}
            return {"accessDetails": []}

        def claims(token):
            return {"tid": "tenant", "scp": "user_impersonation",
                    "aud": "https://database.windows.net/",
                    "oid": QUERY if token.startswith("queryUser") else OPERATOR}

        definition = {"parts": [{
            "path": "Files/Config/published/source/datasource.json", "payloadType": "InlineBase64",
            "payload": base64.b64encode(b'{"type":"lakehouse"}').decode(),
        }]}
        with patch.object(caller.foundry_knowledge.KnowledgeTarget, "from_environment", return_value=knowledge), \
                patch.object(caller.auth, "ontology_identity", return_value=identities["fabricOperator"]), \
                patch.object(caller.run_track4_demo, "_agent_query_identity", return_value=identities["queryUser"]), \
                patch.object(caller.auth, "token_claims", side_effect=claims), \
                patch.dict(caller.os.environ, {"IQ_WORKIQ_USER_OID": QUERY}), \
                patch.object(caller.provision_fabric_query_access, "_assignments", return_value=[
                    ("assignment", QUERY, "User", "Viewer"),
                ]), patch.object(live_demo, "_json_request", side_effect=request), \
                patch.object(caller, "_published_runtime", return_value={"status": "collected", "dataToolCalled": False}), \
                patch.object(caller.fabric_graph, "_read_definition", return_value={
                    "definition": definition,
                }) as read_definition:
            result = caller.run("operator")
        observed = result["observations"]
        self.assertEqual(observed["workspaceRoles"]["result"]["queryUser"], ["Viewer"])
        self.assertEqual(observed["queryUserOneLakeEffectiveAccess"]["status"], "unavailable")
        self.assertEqual(observed["queryUserOneLakeEffectiveAccess"]["httpStatus"], 403)
        self.assertTrue(observed["queryUserPublicOneLakeEffectiveAccess"]["result"]["tables"]
                        ["workshop_orders"][0]["read"])
        self.assertEqual(observed["queryUserOneLakeRoles"]["result"]["roles"], [])
        self.assertEqual(observed["queryUserEligibility"]["result"]["fabricPowerBiPlanStates"], ["Enabled"])
        self.assertFalse(observed["queryUserEligibility"]["result"]["agent365HuntingScopePresent"])
        self.assertEqual(observed["queryUserSqlTokenEligibility"]["status"], "collected")
        self.assertEqual(observed["queryUserLakehouseTables"]["httpStatus"], 403)
        self.assertEqual(observed["fabricOperatorLakehouseTables"]["result"]["listedTableCount"], 1)
        self.assertTrue(observed["queryUserSqlConnectionMetadata"]["result"]["matchesBoundLakehouse"])
        self.assertTrue(observed["queryUserLakehouseMetadata"]["result"]["sqlEndpointBindingConfirmed"])
        self.assertTrue(observed["queryUserSqlDataAgentDefinitionExport"]["result"]["matchesOperatorDefinition"])
        self.assertEqual([call.args[1] for call in read_definition.call_args_list],
                         ["fabricOperator-token", "queryUser-token"])
        self.assertEqual(observed["fabricOperatorOneLakeOrderTableMetadata"]["result"]["columnCount"], 1)
        self.assertEqual(observed["queryUserOneLakeOrderTableMetadata"]["httpStatus"], 403)
        self.assertTrue(observed["queryUserSqlDataAgentEndpointDiscovery"]["result"]["engines"][0]["published"])
        self.assertEqual(observed["fabricOperatorEligibility"]["status"], "unavailable")
        self.assertFalse(result["cloudChanges"])
        self.assertFalse(result["dataQueryExecuted"])
        self.assertNotIn("private-service", json.dumps(result))
        self.assertNotIn("-token", json.dumps(result))
        self.assertNotIn("private-host", json.dumps(result))
        self.assertNotIn("private-path", json.dumps(result))
        self.assertEqual(len(calls), 27)
        self.assertIn("sqlEndpointAccess", observed)

    def test_wrong_saved_query_user_stops_before_reading_any_access_policies(self):
        identity = Mock(tenant="tenant")
        with patch.object(caller.foundry_knowledge.KnowledgeTarget, "from_environment"), \
                patch.object(caller.auth, "ontology_identity", return_value=identity), \
                patch.object(caller.run_track4_demo, "_agent_query_identity", return_value=identity), \
                patch.object(caller.auth, "token_claims", side_effect=[
                    {"tid": "tenant", "scp": "user_impersonation", "oid": OPERATOR},
                    {"tid": "tenant", "scp": "user_impersonation", "oid": QUERY},
                ]), patch.dict(caller.os.environ, {"IQ_WORKIQ_USER_OID": OPERATOR}), \
                patch.object(live_demo, "_json_request") as request:
            with self.assertRaisesRegex(caller.auth.AzureContextError, "saved query-user"):
                caller.run("operator")
        request.assert_not_called()

    def test_sql_token_probe_rejects_another_user_or_audience_without_querying_data(self):
        identity = Mock(tenant="tenant")
        for update in ({"oid": OPERATOR}, {"aud": "https://graph.microsoft.com"}, {"scp": None}):
            with self.subTest(update=update), patch.object(caller.auth, "token_claims", return_value={
                "tid": "tenant", "oid": QUERY, "scp": "user_impersonation",
                "aud": "https://database.windows.net/", **update,
            }), patch.object(live_demo, "_json_request") as request:
                with self.assertRaises(caller.auth.AzureContextError):
                    caller._sql_token_eligibility(identity, QUERY)
                request.assert_not_called()
