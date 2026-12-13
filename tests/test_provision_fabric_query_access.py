import contextlib
import copy
import json
import os
import sys
import types
import unittest
from unittest.mock import Mock, patch

from tools import live_demo, provision_fabric_query_access as access

TENANT = "00000000-0000-0000-0000-000000000001"
WORKSPACE = "00000000-0000-0000-0000-000000000002"
USER = "00000000-0000-0000-0000-000000000003"
LAKEHOUSE = "00000000-0000-0000-0000-000000000004"
ENDPOINT = "00000000-0000-0000-0000-000000000005"


def assignment(role="Viewer"):
    return {"id": USER, "principal": {"id": USER, "type": "User"}, "role": role}


class FabricQueryAccessTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {
            "FABRIC_WORKSPACE_ID": WORKSPACE, "IQ_WORKIQ_USER_OID": USER, "FABRIC_LAKEHOUSE_ID": LAKEHOUSE,
        }))
        knowledge = Mock()
        knowledge.sql_agent.workspace = WORKSPACE
        knowledge.sql_agent.artifact = LAKEHOUSE
        self.operator = Mock(tenant=TENANT, account="operator@demo.test")
        self.query = Mock(tenant=TENANT, account="query@demo.test")
        stack.enter_context(patch.object(access.foundry_knowledge.KnowledgeTarget,
                                       "from_environment", return_value=knowledge))
        stack.enter_context(patch.object(access.auth, "require_fabric_identity", return_value=self.operator))
        stack.enter_context(patch.object(access.run_track4_demo, "_agent_query_identity", return_value=self.query))
        stack.enter_context(patch.object(access.foundry_data_agent, "verify_target"))
        stack.enter_context(patch.object(access.fabric_graph, "_token", side_effect=lambda identity:
                                       "private-operator-token" if identity is self.operator else "private-query-token"))
        self.claims = stack.enter_context(patch.object(access.auth, "token_claims",
                                                     return_value={"tid": TENANT, "oid": USER}))
        self.rows, self.requests = [], []
        self.data_roles = [{
            "name": "DefaultReader", "kind": "Policy",
            "decisionRules": [{"effect": "Permit", "permission": [
                {"attributeName": "Path", "attributeValueIncludedIn": ["*"]},
                {"attributeName": "Action", "attributeValueIncludedIn": ["Read"]},
            ]}],
            "members": {"fabricItemMembers": [{"itemAccess": ["ReadAll"], "sourcePath": "private-path"}]},
        }]
        self.role_version = 1
        self.http = stack.enter_context(patch.object(live_demo, "_json_request", side_effect=self.request))
        self.report = {"cloudChanges": False, "writeAttempted": False, "acceptanceEligible": False}

    def request(self, url, **kwargs):
        self.requests.append((url, kwargs))
        self.assertEqual(kwargs["token"], "private-operator-token")
        self.assertTrue(kwargs["no_redirect"])
        if "/lakehouses/" in url:
            return {"id": LAKEHOUSE, "properties": {
                "sqlEndpointProperties": {"id": ENDPOINT, "provisioningStatus": "Success"},
            }}
        if url.endswith("/refreshMetadata"):
            self.assertIn(f"/sqlEndpoints/{ENDPOINT}/", url)
            self.assertFalse(kwargs["body"]["recreateTables"])
            self.assertEqual(kwargs["body"]["tables"], [
                {"schema": "dbo", "tableNames": sorted(f"workshop_{name}" for name in access.FILES)},
            ])
            return {"value": [{"tableName": f"dbo.workshop_{name}", "status": "Success"}
                              for name in access.FILES]}, 200, {}
        if "/dataAccessRoles" in url:
            if kwargs.get("method") == "POST":
                self.assertTrue(url.endswith("?preview=true&dataAccessRoleConflictPolicy=Abort"))
                self.assertEqual(kwargs["extra_headers"], {"If-Match": '"role-1"'})
                self.assertTrue(kwargs["allow_empty"])
                self.data_roles.append(copy.deepcopy(kwargs["body"]))
                self.role_version += 1
                return None, 201, {}
            return {"value": copy.deepcopy(self.data_roles)}, 200, {"ETag": f"role-{self.role_version}"}
        if not url.endswith("/roleAssignments"):
            self.assertTrue(url.endswith("/" + WORKSPACE))
            return {"id": WORKSPACE, "type": "Workspace"}
        if kwargs.get("method") == "POST":
            self.assertEqual(kwargs["body"], {
                "principal": {"id": USER, "type": "User"}, "role": "Viewer",
            })
            self.assertEqual(kwargs["expected_status"], 201)
            self.rows.append(assignment())
            return self.rows[-1]
        self.assertEqual(kwargs["expected_status"], 200)
        return {"value": self.rows[:]}

    def test_plan_checks_pinned_user_and_workspace_without_writing(self):
        access.run(apply=False, report=self.report)
        self.assertEqual(self.report["status"], "planned")
        self.assertEqual(self.report["action"], "add-workspace-viewer")
        self.assertFalse(self.report["writeAttempted"])
        self.assertEqual(self.rows, [])

    def test_apply_adds_exact_viewer_reads_back_and_rerun_does_not_duplicate(self):
        access.run(apply=True, report=self.report)
        self.assertTrue(self.report["roleAssignmentVerified"])
        self.assertEqual(self.report["confirmedRole"], "Viewer")
        self.assertTrue(self.report["cloudChanges"])
        repeated = {"cloudChanges": False, "writeAttempted": False}
        access.run(apply=True, report=repeated)
        self.assertEqual(sum(kwargs.get("method") == "POST" for _, kwargs in self.requests), 1)
        self.assertFalse(repeated["cloudChanges"])
        self.assertFalse(repeated["writeAttempted"])
        self.assertEqual(repeated["status"], "succeeded")
        for private in (USER, "private-", "query@demo.test", "operator@demo.test"):
            self.assertNotIn(private, json.dumps(self.report))

    def test_existing_higher_role_is_preserved_without_updates_or_downgrades(self):
        self.rows = [assignment("Member")]
        access.run(apply=True, report=self.report)
        self.assertEqual(self.report["confirmedRole"], "Member")
        self.assertFalse(self.report["cloudChanges"])
        self.assertTrue(all(kwargs.get("method", "GET") == "GET" for _, kwargs in self.requests))

    def test_wrong_query_user_or_tenant_blocks_before_workspace_request(self):
        for claims in ({"tid": TENANT, "oid": WORKSPACE}, {"tid": WORKSPACE, "oid": USER}):
            with self.subTest(claims=claims):
                self.claims.return_value = claims
                with self.assertRaisesRegex(access.auth.AzureContextError, "object ID"):
                    access.run(apply=True, report=self.report)
        self.http.assert_not_called()

    def test_missing_pinned_workspace_or_user_blocks_before_workspace_request(self):
        for missing in ("FABRIC_WORKSPACE_ID", "IQ_WORKIQ_USER_OID"):
            environment = {"FABRIC_WORKSPACE_ID": WORKSPACE, "IQ_WORKIQ_USER_OID": USER}
            environment.pop(missing)
            with self.subTest(missing=missing), patch.dict(os.environ, environment, clear=True):
                with self.assertRaises(ValueError):
                    access.run(apply=True, report=self.report)
        self.http.assert_not_called()
        self.assertFalse(self.report["writeAttempted"])

    def test_role_pagination_is_complete_and_foreign_continuations_never_receive_token(self):
        url = f"{access.fabric_graph.FABRIC_API}/v1/workspaces/{WORKSPACE}/roleAssignments"
        with patch.object(live_demo, "_json_request", side_effect=[
            {"value": [], "continuationToken": "next/value"},
            {"value": [assignment()]},
        ]) as request:
            rows = access._assignments(url, "private")
        self.assertEqual(rows[0][3], "Viewer")
        self.assertIn("continuationToken=next%2Fvalue", request.call_args.args[0])
        for continuation in ("https://unapproved.example/roles", url.replace(WORKSPACE, TENANT), url):
            with self.subTest(continuation=continuation), patch.object(
                live_demo, "_json_request", return_value={"value": [], "continuationUri": continuation},
            ) as request:
                with self.assertRaisesRegex(live_demo.LiveServiceError, "unsafe or repeated"):
                    access._assignments(url, "private")
                self.assertEqual(request.call_count, 1)

    def test_malformed_partial_or_duplicate_role_listing_blocks_grant(self):
        for page in ({"value": [], "nextLink": "more"}, {"value": [None]},
                     {"value": [assignment(), assignment()]}, {"value": [assignment("Unknown")]},
                     {"value": [assignment([])]}):
            with self.subTest(page=page), patch.object(live_demo, "_json_request", side_effect=[
                {"id": WORKSPACE, "type": "Workspace"}, page,
            ]) as request:
                with self.assertRaises(live_demo.LiveServiceError):
                    access.run(apply=True, report=self.report)
                self.assertEqual(request.call_count, 2)
                self.assertFalse(self.report["writeAttempted"])

    def test_uncertain_write_is_not_retried_or_reported_as_success(self):
        with patch.object(live_demo, "_json_request", side_effect=[
            {"id": WORKSPACE, "type": "Workspace"}, {"value": []},
            live_demo.LiveHttpError("Conflict; inspect before rerunning.", 409, None),
        ]) as request:
            with self.assertRaises(live_demo.LiveHttpError):
                access.run(apply=True, report=self.report)
        self.assertTrue(self.report["writeAttempted"])
        self.assertIsNone(self.report["cloudChanges"])
        self.assertEqual(request.call_count, 3)
        self.assertNotEqual(self.report.get("status"), "succeeded")

    def test_missing_readback_does_not_confirm_grant(self):
        with patch.object(live_demo, "_json_request", side_effect=[
            {"id": WORKSPACE, "type": "Workspace"}, {"value": []}, assignment(), {"value": []},
        ]):
            with self.assertRaisesRegex(live_demo.LiveServiceError, "readback"):
                access.run(apply=True, report=self.report)
        self.assertTrue(self.report["cloudChanges"])
        self.assertNotEqual(self.report.get("status"), "succeeded")

    def test_table_plan_is_read_only_and_apply_preserves_default_role_and_is_idempotent(self):
        self.rows = [assignment()]
        before = copy.deepcopy(self.data_roles)
        access.run(apply=False, report=self.report, onelake_tables=True)
        self.assertEqual(self.data_roles, before)
        self.assertEqual(self.report["status"], "planned")
        access.run(apply=True, report=self.report, onelake_tables=True)
        self.assertEqual(self.data_roles[0], before[0])
        role = self.data_roles[1]
        self.assertEqual(role["members"], {"microsoftEntraMembers": [{"objectId": USER, "tenantId": TENANT}]})
        self.assertEqual(role["decisionRules"], [{"effect": "Permit", "permission": [
            {"attributeName": "Path", "attributeValueIncludedIn": ["Tables"]},
            {"attributeName": "Action", "attributeValueIncludedIn": ["Read"]},
        ]}])
        self.assertTrue(self.report["oneLakeTables"]["existingRolesPreserved"])
        self.assertTrue(self.report["oneLakeTables"]["roleAssignmentVerified"])
        repeated = {"cloudChanges": False, "writeAttempted": False}
        access.run(apply=True, report=repeated, onelake_tables=True)
        self.assertFalse(repeated["cloudChanges"])
        self.assertEqual(sum(kwargs.get("method") == "POST" for _, kwargs in self.requests), 1)
        for private in (USER, TENANT, "private-", "query@demo.test"):
            self.assertNotIn(private, json.dumps(self.report))

    def test_conflicting_table_role_or_wrong_lakehouse_never_writes(self):
        self.rows = [assignment()]
        conflict = copy.deepcopy(self.data_roles[0])
        conflict["name"] = access.TABLE_READER_ROLE
        self.data_roles.append(conflict)
        with self.assertRaisesRegex(live_demo.LiveServiceError, "different grants"):
            access.run(apply=True, report=self.report, onelake_tables=True)
        self.assertFalse(self.report["writeAttempted"])
        self.data_roles.pop()
        original = self.request

        def wrong_lakehouse(url, **kwargs):
            return {"id": WORKSPACE} if "/lakehouses/" in url else original(url, **kwargs)

        self.http.side_effect = wrong_lakehouse
        with self.assertRaises(access.auth.AzureContextError):
            access.run(apply=True, report=self.report, onelake_tables=True)
        self.assertTrue(all(kwargs.get("method", "GET") == "GET" for _, kwargs in self.requests))

    def test_partial_roles_invalid_etag_or_concurrent_change_never_grants(self):
        self.rows = [assignment()]
        for payload, headers in (({"value": [], "continuationToken": "more"}, {"ETag": "role-1"}),
                                 ({"value": []}, {"ETag": "invalid\r\nheader"})):
            with self.subTest(payload=payload, headers=headers), patch.object(
                live_demo, "_json_request", return_value=(payload, 200, headers),
            ), self.assertRaises(live_demo.LiveServiceError):
                access._table_roles("https://api.fabric.microsoft.com/roles", "private")
        before = {row["name"]: access._role_definition(row) for row in self.data_roles}
        with patch.object(access, "_table_roles", side_effect=[(before, '"role-1"'), (before, '"role-2"')]), \
                self.assertRaisesRegex(live_demo.LiveServiceError, "stale grant"):
            access.run(apply=True, report=self.report, onelake_tables=True)
        self.assertFalse(self.report["writeAttempted"])

    def test_missing_optional_etag_still_requires_atomic_conflict_abort_without_overwrite(self):
        self.rows = [assignment()]
        original = self.request

        def without_etag(url, **kwargs):
            if "/dataAccessRoles" in url:
                if kwargs.get("method") == "POST":
                    self.assertTrue(url.endswith("dataAccessRoleConflictPolicy=Abort"))
                    self.assertEqual(kwargs["extra_headers"], {})
                    self.data_roles.append(copy.deepcopy(kwargs["body"]))
                    return None, 201, {}
                return {"value": copy.deepcopy(self.data_roles)}, 200, {}
            return original(url, **kwargs)

        self.http.side_effect = without_etag
        access.run(apply=True, report=self.report, onelake_tables=True)
        self.assertEqual(self.report["oneLakeTables"]["concurrencyProtection"], "single-role-create-conflict-abort")
        self.assertTrue(self.report["oneLakeTables"]["existingRolesPreserved"])

    def test_role_etag_is_an_opaque_http_validator_not_only_a_uuid(self):
        for value, expected in (("abc+/=", '"abc+/="'), ('W/"abc+/="', 'W/"abc+/="')):
            with self.subTest(value=value), patch.object(
                live_demo, "_json_request", return_value=({"value": []}, 200, {"ETag": value}),
            ):
                self.assertEqual(access._table_roles("https://api.fabric.microsoft.com/roles", "private")[1], expected)

    def test_uncertain_table_write_is_not_retried_or_reported_as_success(self):
        self.rows = [assignment()]
        original = self.request

        def uncertain(url, **kwargs):
            if "/dataAccessRoles" in url and kwargs.get("method") == "POST":
                raise live_demo.LiveHttpError("Conflict; inspect before rerunning.", 409, None)
            return original(url, **kwargs)

        self.http.side_effect = uncertain
        with self.assertRaises(live_demo.LiveHttpError):
            access.run(apply=True, report=self.report, onelake_tables=True)
        self.assertTrue(self.report["writeAttempted"])
        self.assertIsNone(self.report["oneLakeTables"]["cloudChanges"])
        self.assertEqual(sum(call.kwargs.get("method") == "POST" for call in self.http.call_args_list), 1)

    def test_table_readback_rejects_changed_existing_roles(self):
        self.rows = [assignment()]
        original = self.request

        def changed(url, **kwargs):
            result = original(url, **kwargs)
            if "/dataAccessRoles" in url and kwargs.get("method") == "POST":
                self.data_roles[0]["decisionRules"] = []
            return result

        self.http.side_effect = changed
        with self.assertRaisesRegex(live_demo.LiveServiceError, "readback"):
            access.run(apply=True, report=self.report, onelake_tables=True)
        self.assertTrue(self.report["cloudChanges"])
        self.assertNotEqual(self.report.get("status"), "succeeded")

    def test_sql_refresh_plan_never_writes_and_apply_only_refreshes_bound_workshop_metadata(self):
        self.rows = [assignment()]
        access.run(apply=False, report=self.report, refresh_sql_metadata=True)
        self.assertEqual(self.report["sqlMetadataRefresh"]["status"], "planned")
        self.assertFalse(self.report["writeAttempted"])
        access.run(apply=True, report=self.report, refresh_sql_metadata=True)
        self.assertEqual(self.report["sqlMetadataRefresh"]["status"], "succeeded")
        self.assertTrue(self.report["cloudChanges"])
        self.assertEqual(sum(kwargs.get("method") == "POST" for _, kwargs in self.requests), 1)

    def test_sql_refresh_lro_uses_canonical_host_and_fetches_completed_result(self):
        self.rows = [assignment()]
        original = self.request
        operation = "00000000-0000-0000-0000-000000000006"

        def deferred(url, **kwargs):
            if url.endswith("/refreshMetadata"):
                return None, 202, {
                    "x-ms-operation-id": operation, "Location": "https://unapproved.example/result",
                }
            if url.endswith(f"/operations/{operation}"):
                return {"status": "Succeeded"}
            if url.endswith(f"/operations/{operation}/result"):
                return {"value": [{"tableName": f"workshop_{name}", "status": "Success"} for name in access.FILES]}
            return original(url, **kwargs)

        self.http.side_effect = deferred
        with patch.object(access.time, "sleep"):
            access.run(apply=True, report=self.report, refresh_sql_metadata=True)
        self.assertEqual(self.report["sqlMetadataRefresh"]["status"], "succeeded")
        self.assertEqual(self.report["sqlMetadataRefresh"]["operationId"], operation)
        self.assertTrue(all(call.args[0].startswith(access.fabric_graph.FABRIC_API) for call in self.http.call_args_list))

    def test_failed_or_partial_sql_refresh_is_not_success_or_retried(self):
        self.rows = [assignment()]
        original = self.request
        for rows in ([], [{"tableName": f"workshop_{name}", "status": "Failure"} for name in access.FILES]):
            def failed(url, **kwargs):
                return ({"value": rows}, 200, {}) if url.endswith("/refreshMetadata") else original(url, **kwargs)

            with self.subTest(rows=len(rows)):
                self.http.side_effect = failed
                self.http.reset_mock()
                with self.assertRaises(live_demo.LiveServiceError):
                    access.run(apply=True, report=self.report, refresh_sql_metadata=True)
                self.assertEqual(sum(call.kwargs.get("method") == "POST" for call in self.http.call_args_list), 1)
                self.assertNotEqual(self.report["sqlMetadataRefresh"]["status"], "succeeded")

    def test_sql_security_uses_each_pinned_identity_and_never_queries_business_rows(self):
        connection = Mock()
        connection.__enter__ = Mock(return_value=connection)
        connection.__exit__ = Mock(return_value=False)
        connection.cursor.return_value.fetchone.side_effect = [
            (self.operator.account, "Demo", 1, 1, 0), (0, 0), (self.query.account, "Demo", 1, 1, 0),
        ]
        metadata = [(f"workshop_{name}", 1, 0, 10) for name in sorted(access.FILES)]
        connection.cursor.return_value.fetchall.side_effect = [metadata, [], [], [], metadata]
        connect = Mock(return_value=connection)
        module = types.SimpleNamespace(connect=connect, Error=RuntimeError)
        with patch.dict(sys.modules, {"mssql_python": module}), patch.object(
            access.run_track4_demo, "_fabric_ready", return_value=("private-server", "Demo"),
        ):
            access.run(apply=False, report=self.report, sql_security_check=True)
        self.assertEqual([call.kwargs["token_provider"] for call in connect.call_args_list],
                         [self.operator, self.query])
        for call in connection.cursor.return_value.execute.call_args_list:
            self.assertNotRegex(call.args[0].upper(), r"FROM\s+(?:\[?DBO\]?\.)?\[?WORKSHOP_")
        history_call = next(call for call in connection.cursor.return_value.execute.call_args_list
                            if "queryinsights.exec_requests_history" in call.args[0])
        self.assertIn("DATEADD(MINUTE, -90", history_call.args[0])
        self.assertEqual(history_call.args[1], (
            self.query.account, "azuread\\" + self.query.account, self.operator.account, self.query.account,
            "azuread\\" + self.operator.account, "azuread\\" + self.query.account,
        ))
        self.assertEqual(self.report["sqlSecurityCheck"]["callers"]["queryUser"]["canSelectOrders"], 1)
        self.assertFalse(self.report["writeAttempted"])
        self.assertNotIn(self.query.account, json.dumps(self.report))

    def test_sql_security_connection_failure_keeps_only_error_codes_and_blocks_success(self):
        connect = Mock(side_effect=RuntimeError("[28000] Login failed for private-user (18456)"))
        with patch.dict(sys.modules, {"mssql_python": types.SimpleNamespace(connect=connect, Error=RuntimeError)}), \
                patch.object(access.run_track4_demo, "_fabric_ready", return_value=("private-server", "Demo")):
            with self.assertRaisesRegex(live_demo.LiveServiceError, "unavailable"):
                access.run(apply=False, report=self.report, sql_security_check=True)
        result = self.report["sqlSecurityCheck"]["callers"]["queryUser"]
        self.assertEqual(result["nativeErrorCodes"], ["18456"])
        self.assertEqual(result["sqlStates"], ["28000"])
        self.assertNotIn("private-user", json.dumps(self.report))
        self.assertFalse(self.report["writeAttempted"])

    def test_sql_security_rejects_wrong_effective_identity_or_database_before_permissions_are_accepted(self):
        for account, database in (("other@demo.test", "Demo"), (self.operator.account, "Different")):
            with self.subTest(account=account, database=database):
                connection = Mock()
                connection.__enter__ = Mock(return_value=connection)
                connection.__exit__ = Mock(return_value=False)
                connection.cursor.return_value.fetchone.return_value = (account, database, 1, 1, 0)
                connect = Mock(return_value=connection)
                with patch.dict(sys.modules, {"mssql_python": types.SimpleNamespace(connect=connect, Error=RuntimeError)}), \
                        patch.object(access.run_track4_demo, "_fabric_ready", return_value=("private-server", "Demo")):
                    with self.assertRaisesRegex(access.auth.AzureContextError, "pinned caller/database"):
                        access.run(apply=False, report=self.report, sql_security_check=True)
                self.assertEqual(self.report["sqlSecurityCheck"]["callers"], {})
                self.assertFalse(self.report["writeAttempted"])

    def test_sql_history_bounds_metadata_and_rejects_unknown_labels_without_exporting_text(self):
        cursor = Mock()
        row = ("queryUser", "2026-12-10T01:41:04.346667", "Succeeded", 0, "authorization-check", ENDPOINT)
        cursor.fetchall.return_value = [row] * 101
        result = access._sql_execution_history(cursor, self.operator, self.query)
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["events"]), 100)
        self.assertEqual(result["events"][0]["statementId"], ENDPOINT)
        self.assertEqual(set(result["events"][0]), {
            "caller", "submittedAt", "status", "errorCode", "statementKind", "statementId",
        })
        self.assertNotIn(self.query.account, json.dumps(result))
        for invalid in (
            ("private-user", *row[1:]), (*row[:4], "raw-private-sql", row[5]),
        ):
            cursor.fetchall.return_value = [invalid]
            with self.assertRaisesRegex(live_demo.LiveServiceError, "invalid metadata"):
                access._sql_execution_history(cursor, self.operator, self.query)

    def test_payment_history_reports_only_bounded_literal_flags(self):
        cursor = Mock()
        row = ("queryUser", "2026-12-11T17:30:20", "Succeeded", ENDPOINT, 1, 0, 0)
        cursor.fetchall.return_value = [row] * 101
        result = access._sql_payment_history(cursor, self.operator, self.query)
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["events"]), 100)
        self.assertTrue(result["events"][0]["containsAuthorizedLiteral"])
        self.assertFalse(result["events"][0]["containsSuccessLiteral"])
        self.assertNotIn(self.query.account, json.dumps(result))
        cursor.fetchall.return_value = [(*row[:4], 2, 0, 0)]
        with self.assertRaisesRegex(live_demo.LiveServiceError, "invalid metadata"):
            access._sql_payment_history(cursor, self.operator, self.query)

    def test_selected_source_catalog_exposes_missing_permissions_and_rejects_partial_results(self):
        cursor = Mock()
        rows = [(f"workshop_{name}", 1, 0, 10) for name in sorted(access.FILES)]
        rows[0] = (rows[0][0], None, None, 0)
        cursor.fetchall.return_value = rows
        result = access._sql_source_metadata(cursor)
        self.assertIsNone(result["tables"][0]["canSelect"])
        self.assertEqual(result["tables"][0]["visibleColumnCount"], 0)
        self.assertEqual(cursor.execute.call_args.args[1], tuple(row[0] for row in rows))
        self.assertNotRegex(cursor.execute.call_args.args[0].upper(), r"FROM\s+DBO\.WORKSHOP_")
        for invalid in (rows[:-1], [rows[0], *rows[:-1]], [(rows[0][0], 1, 0, -1), *rows[1:]]):
            cursor.fetchall.return_value = invalid
            with self.assertRaisesRegex(live_demo.LiveServiceError, "invalid or incomplete"):
                access._sql_source_metadata(cursor)

    def test_metadata_trial_scopes_grants_to_pinned_tables_and_revokes_after_success_or_failure(self):
        for fails in (False, True):
            with self.subTest(fails=fails), contextlib.ExitStack() as stack:
                connection = Mock()
                connection.__enter__ = Mock(return_value=connection)
                connection.__exit__ = Mock(return_value=False)
                cursor = connection.cursor.return_value
                cursor.fetchone.side_effect = [
                    (self.operator.account, "Demo"), (0,),
                    (self.query.account, "Demo"), (self.query.account, "Demo"),
                ]
                connect = Mock(return_value=connection)
                stack.enter_context(patch.dict(sys.modules, {"mssql_python": types.SimpleNamespace(
                    connect=connect, Error=type("DriverError", (Exception,), {}),
                )}))
                stack.enter_context(patch.object(access.run_track4_demo, "_fabric_ready",
                                                return_value=("private-server", "Demo")))
                stack.enter_context(patch.object(access, "_sql_query_principal",
                                                side_effect=[None, self.query.account, self.query.account]))
                tables = sorted(f"workshop_{name}" for name in access.FILES)
                granted = dict.fromkeys(tables, "G")
                stack.enter_context(patch.object(access, "_sql_metadata_grants",
                                                side_effect=[{}, granted, granted, {}]))
                stack.enter_context(patch.object(access, "_sql_source_metadata", side_effect=[
                    {"tables": [{"canSelect": 1, "canViewDefinition": 0} for _ in tables]},
                    {"tables": [{"canSelect": 1, "canViewDefinition": 1} for _ in tables]},
                ]))
                knowledge = types.SimpleNamespace(sql_agent=types.SimpleNamespace(artifact=LAKEHOUSE))
                operation = Mock(side_effect=ValueError("native failed")) if fails else Mock(return_value={"answer": "native"})
                report = {}
                if fails:
                    with self.assertRaisesRegex(ValueError, "native failed"):
                        access.sql_metadata_trial(knowledge, self.operator, self.query, operation, report)
                else:
                    self.assertEqual(access.sql_metadata_trial(
                        knowledge, self.operator, self.query, operation, report,
                    ), {"answer": "native"})
                statements = [call.args[0] for call in cursor.execute.call_args_list]
                grants = next(text for text in statements if text.startswith("GRANT"))
                revokes = next(text for text in statements if text.startswith("REVOKE"))
                self.assertEqual(len(grants.splitlines()), len(tables))
                self.assertEqual(len(revokes.splitlines()), len(tables))
                for table in tables:
                    self.assertIn(f"GRANT VIEW DEFINITION ON OBJECT::[dbo].[{table}] TO [{self.query.account}];", grants)
                    self.assertIn(f"REVOKE VIEW DEFINITION ON OBJECT::[dbo].[{table}] FROM [{self.query.account}];", revokes)
                self.assertNotIn("WITH GRANT OPTION", grants)
                self.assertEqual([call.kwargs["token_provider"] for call in connect.call_args_list],
                                 [self.operator, self.query, self.query])
                self.assertTrue(all(call.kwargs["autocommit"] for call in connect.call_args_list))
                self.assertEqual(report["sqlMetadataTrial"]["rollbackStatus"], "restored-and-verified")
                self.assertTrue(report["sqlMetadataTrial"]["actualQueryUserMetadataGrantEffective"])
                self.assertNotIn(self.query.account, json.dumps(report))

    def test_metadata_trial_refuses_existing_permissions_before_any_grant(self):
        connection = Mock()
        connection.__enter__ = Mock(return_value=connection)
        connection.__exit__ = Mock(return_value=False)
        cursor = connection.cursor.return_value
        cursor.fetchone.side_effect = [(self.operator.account, "Demo"), (1,)]
        operation = Mock()
        with patch.dict(sys.modules, {"mssql_python": types.SimpleNamespace(
            connect=Mock(return_value=connection), Error=type("DriverError", (Exception,), {}),
        )}), patch.object(access.run_track4_demo, "_fabric_ready", return_value=("server", "Demo")), \
                patch.object(access, "_sql_query_principal", return_value=self.query.account), \
                patch.object(access, "_sql_metadata_grants", return_value={"workshop_orders": "D"}):
            report = {}
            with self.assertRaisesRegex(live_demo.LiveServiceError, "must not be overwritten"):
                access.sql_metadata_trial(types.SimpleNamespace(sql_agent=types.SimpleNamespace(artifact=LAKEHOUSE)),
                                          self.operator, self.query, operation, report)
        operation.assert_not_called()
        self.assertFalse(report["sqlMetadataTrial"]["writeAttempted"])
        self.assertFalse(any(call.args[0].startswith(("GRANT", "REVOKE")) for call in cursor.execute.call_args_list))

    def test_metadata_grant_catalog_rejects_out_of_scope_or_duplicate_rows(self):
        cursor = Mock()
        for rows in ([("outside-table", "G")], [("workshop_orders", "G")] * 2, [("workshop_orders", "unknown")]):
            cursor.fetchall.return_value = rows
            with self.subTest(rows=rows), self.assertRaisesRegex(live_demo.LiveServiceError, "invalid or ambiguous"):
                access._sql_metadata_grants(cursor, self.query.account)

    def test_sql_principal_lookup_requires_pinned_object_id_before_database_lookup(self):
        cursor = Mock()
        self.claims.return_value = {"tid": TENANT, "oid": WORKSPACE}
        with self.assertRaisesRegex(access.auth.AzureContextError, "pinned query-user object ID"):
            access._sql_query_principal(cursor, self.query)
        cursor.execute.assert_not_called()

    def test_sql_principal_state_counts_explicit_grants_and_roles_without_exporting_names(self):
        cursor = Mock()
        cursor.fetchone.return_value = (1, 0, 1)
        with patch.object(access, "_sql_query_principal", return_value=self.query.account):
            result = access._sql_principal_state(cursor, self.query)
        self.assertTrue(result["existingExplicitPrincipal"])
        self.assertEqual(result["explicitPermissionCount"], 1)
        self.assertEqual(result["explicitRoleMembershipCount"], 0)
        self.assertEqual(result["explicitConnectGrantCount"], 1)
        self.assertNotIn(self.query.account, json.dumps(result))


if __name__ == "__main__":
    unittest.main()
