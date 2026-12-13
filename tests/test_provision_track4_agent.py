import contextlib
import copy
import io
import json
import os
import unittest
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit
from unittest.mock import Mock, patch

from tests.test_foundry_agent import TARGET
from track1.workshop import FILES
from tools import env_config, foundry_agent as agent, foundry_data_agent as data_agent
from tools import live_demo, provision_track4_agent as provision


class Track4AgentPreparationTests(unittest.TestCase):
    def test_native_connection_and_roles_use_project_identity_without_oauth_or_hosting(self):
        target = replace(TARGET, transport="native", mcp_connection="native", mcp_endpoint=(
            "https://search.search.windows.net/knowledgebases/iq-demo-agent-kb/mcp?api-version=2026-11-01-preview"
        ))
        tenant = "00000000-0000-0000-0000-000000000020"
        principal = "00000000-0000-0000-0000-000000000021"
        user = "00000000-0000-0000-0000-000000000022"
        operator = "00000000-0000-0000-0000-000000000023"
        identity = Mock(tenant=tenant)
        identity.cli.return_value = [{"roleName": "Foundry Agent Consumer"}]
        service = Mock(search_id="/subscriptions/search/resourceGroups/search/providers/Microsoft.Search/searchServices/search")
        with patch.dict(os.environ, {"IQ_WORKIQ_USER_OID": user}, clear=True), patch.object(
            provision, "_arm_resource", side_effect=[
                {"location": "eastus", "identity": {"type": "SystemAssigned"}, "properties": {"allowProjectManagement": True}},
                {"identity": {"tenantId": tenant, "principalId": principal}},
                provision.native_connection(target),
            ]
        ) as resource, patch.object(provision.auth, "token_claims", return_value={"oid": operator}), patch.object(
            provision.search, "_ensure_role"
        ) as roles, patch.object(
            provision, "verify_project"
        ), patch.object(env_config, "save_confirmed_defaults") as save:
            provision.ensure_native_project(identity, target, service, {})
        self.assertEqual(roles.call_args_list[0].args[1:5], (service.search_id, principal, "Search Index Data Reader", "ServicePrincipal"))
        self.assertEqual(roles.call_args_list[1].args[1:5], (target.resource_id, user, "Foundry User", "User"))
        self.assertEqual(roles.call_args_list[2].args[1:5], (target.resource_id, operator, "Foundry User", "User"))
        self.assertEqual(roles.call_count, 3)
        connection = resource.call_args.kwargs["body"]["properties"]
        self.assertEqual(connection["authType"], "ProjectManagedIdentity")
        self.assertEqual(connection["audience"], "https://search.azure.com/")
        self.assertEqual(connection["target"], target.mcp_endpoint)
        self.assertNotIn("credentials", connection)
        self.assertNotIn("IQ_TRACK4_MCP_APP_ID", save.call_args.args[0])

    def test_native_conflicting_existing_resource_is_rejected_without_put(self):
        with patch.object(provision.search, "_optional", return_value={"properties": {"authType": "OAuth2"}}), patch.object(
            live_demo, "_json_request"
        ) as request, self.assertRaisesRegex(ValueError, "refusing to overwrite"):
            provision._arm_resource("/resource", "memory-token", body={"properties": {"authType": "ProjectManagedIdentity"}})
        request.assert_not_called()

    def test_native_pending_create_only_puts_once_and_verifies_readback(self):
        body = {"properties": {"authType": "ProjectManagedIdentity"}}
        with patch.object(provision.search, "_optional", return_value=None), patch.object(
            live_demo, "_json_request", side_effect=[
                (None, 202, {}), {"id": "/resource", "properties": {"provisioningState": "Creating"}},
                {"id": "/resource", "properties": {"provisioningState": "Succeeded", "authType": "ProjectManagedIdentity"}},
            ]
        ) as request, patch.object(provision.time, "sleep"):
            provision._arm_resource("/resource", "memory-token", body=body)
        self.assertEqual(sum(call.kwargs.get("method") == "PUT" for call in request.call_args_list), 1)

    def test_default_plan_never_logs_in_or_calls_cloud(self):
        with patch.object(env_config, "load_env"), patch.dict(os.environ, {}, clear=True), patch.object(
            provision.auth, "require_separate_identity"
        ) as login, patch.object(live_demo, "_json_request") as request, contextlib.redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(provision.main([]), 0)
        report = json.loads(stream.getvalue())
        self.assertFalse(report["cloudChanges"])
        self.assertEqual(report["missingSettings"], [
            "AZURE_OPENAI_SUBSCRIPTION", "AZURE_RESOURCE_GROUP", "AZURE_AI_ACCOUNT_NAME", "FOUNDRY_IQ_SEARCH_ENDPOINT",
        ])
        login.assert_not_called()
        request.assert_not_called()

    def test_markdown_preview_is_local_only_and_preserves_the_original_profile(self):
        target = replace(TARGET, transport="native", version="7")
        with patch.object(env_config, "load_env"), patch.object(
            agent.AgentTarget, "from_environment", return_value=target
        ), patch.object(provision.auth, "require_separate_identity") as login, patch.object(
            live_demo, "_json_request"
        ) as request, patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(provision.main(["--preview-json-markdown"]), 0)
        preview = json.loads(stream.getvalue())
        self.assertEqual(preview["mode"], "local-preview")
        self.assertFalse(preview["cloudChanges"])
        self.assertFalse(preview["localConfigurationChanged"])
        self.assertEqual(preview["definition"], replace(target, instruction_profile="json-markdown").definition)
        self.assertEqual(target.definition["instructions"], agent.INSTRUCTIONS)
        login.assert_not_called()
        request.assert_not_called()

    def test_markdown_preview_and_profile_cannot_apply_or_change_pin(self):
        for args, values in ((["--preview-json-markdown", "--apply"], {}),
                             (["--preview-json-markdown", "--repair-agent-from", "6"], {}),
                             (["--apply"], {"FOUNDRY_AGENT_INSTRUCTION_PROFILE": "json-markdown"})):
            with self.subTest(args=args), patch.object(env_config, "load_env"), patch.dict(
                os.environ, values, clear=True
            ), patch.object(provision.auth, "require_separate_identity") as login, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(provision.main(args), 1)
                login.assert_not_called()

    def test_wizard_prepare_and_low_level_provisioning_refuse_markdown_profile(self):
        target = replace(TARGET, transport="native", instruction_profile="json-markdown")
        with patch.dict(os.environ, {"FOUNDRY_AGENT_INSTRUCTION_PROFILE": "json-markdown"}, clear=True), \
                patch.object(provision, "ensure_native_project") as project, \
                self.assertRaisesRegex(ValueError, "local preview only"):
            provision.prepare(Mock(), {})
        project.assert_not_called()
        with patch.object(provision.search, "_optional") as request, \
                self.assertRaisesRegex(ValueError, "local preview only"):
            provision.ensure_agent(Mock(), replace(target, version=""))
        request.assert_not_called()

    def test_empty_process_override_is_rejected_before_any_cloud_change(self):
        with patch.object(agent.AgentTarget, "from_environment", return_value=TARGET), patch.object(
            provision, "verify_project"
        ) as verify, patch.dict(os.environ, {"FOUNDRY_MCP_TRANSPORT": "adapter"}, clear=True), self.assertRaises(env_config.EnvConfigError):
            provision.prepare(Mock(), {"FABRIC_SQL_DATA_AGENT_ID": ""})
        verify.assert_not_called()

    def test_prompt_agent_creation_uses_documented_http_200_then_pins_readback(self):
        target = replace(TARGET, version="")
        for existing in (None, {"data": [], "has_more": False}):
            report = {"cloudChanges": False}
            with self.subTest(existing=existing), patch.object(provision.search, "_optional", return_value=existing), patch.object(
                agent.AgentTarget, "request", return_value={"version": "1"}
            ) as request, patch.object(agent, "verify_target") as verify:
                self.assertEqual(provision.ensure_agent(Mock(), target, change_report=report), "1")
            self.assertTrue(report["cloudChanges"])
            self.assertEqual(request.call_args.kwargs["status"], 200)
            self.assertEqual(request.call_args.kwargs["body"]["definition"]["tools"][0]["allowed_tools"], [agent.TOOL_NAME])
            self.assertEqual(verify.call_args.args[1].version, "1")

    def test_existing_agent_reuse_and_conflict_never_create_another_version(self):
        target = replace(TARGET, version="")
        for matches in (True, False):
            report = {"cloudChanges": False}
            version = {"name": target.name, "version": "4", "status": "active", "definition": target.definition}
            if not matches:
                version["definition"] = {"kind": "prompt", "model": "different"}
            with self.subTest(matches=matches), patch.object(provision.search, "_optional", return_value={"data": [version]}), patch.object(
                agent.AgentTarget, "request"
            ) as create, patch.object(agent, "verify_target"):
                if matches:
                    self.assertEqual(provision.ensure_agent(Mock(), target, change_report=report), "4")
                else:
                    with self.assertRaises(ValueError):
                        provision.ensure_agent(Mock(), target)
                create.assert_not_called()
                self.assertFalse(report["cloudChanges"])

    def test_created_version_is_preserved_in_failure_report_when_definition_readback_fails(self):
        report = {"cloudChanges": False}
        with patch.object(provision.search, "_optional", return_value={"data": []}), \
                patch.object(agent.AgentTarget, "request", return_value={"version": "5"}), \
                patch.object(agent, "verify_target", side_effect=ValueError("definition readback differs")):
            with self.assertRaisesRegex(ValueError, "readback differs"):
                provision.ensure_agent(Mock(), replace(TARGET, version=""), change_report=report)
        self.assertTrue(report["cloudChanges"])
        self.assertEqual(report["createdAgentVersion"], "5")

    def test_partial_version_list_and_unready_project_are_explicit_blockers(self):
        with patch.object(provision.search, "_optional", return_value={"data": [], "has_more": True}), self.assertRaisesRegex(
            live_demo.LiveServiceError, "partial"
        ):
            provision.ensure_agent(Mock(), replace(TARGET, version=""))
        for payload in ({"id": TARGET.resource_id, "properties": None}, {"id": TARGET.resource_id, "properties": {"provisioningState": "Creating"}}):
            with self.subTest(payload=payload), patch.object(live_demo, "_json_request", return_value=payload), self.assertRaises(ValueError):
                provision.verify_project(Mock(), TARGET)

    def test_explicit_version_upgrade_creates_once_and_reuses_matching_revision(self):
        target = replace(TARGET, version="", transport="native")
        previous = {"version": "1", "status": "active", "definition": {"kind": "prompt", "model": "previous"}}
        matching = {"version": "2", "status": "active", "definition": target.definition}
        for versions, writes in (([previous], 1), ([previous, matching], 0)):
            with self.subTest(writes=writes), patch.object(provision.search, "_optional", return_value={"data": versions}), patch.object(
                agent.AgentTarget, "request", return_value={"version": "2"}
            ) as request, patch.object(agent, "verify_target"):
                self.assertEqual(provision.ensure_agent(Mock(), target, allow_new_version=True), "2")
            self.assertEqual(request.call_count, writes)

    def test_native_upgrade_checks_old_definition_then_safely_replaces_exact_pin(self):
        target = replace(TARGET, transport="native")
        previous = {"name": target.name, "version": "1", "status": "active",
                    "definition": {**target.definition, "text": {"format": {"type": "json_object"}}}}
        with patch.object(agent.AgentTarget, "from_environment", return_value=target), patch.object(
            agent.AgentTarget, "request", return_value=previous
        ), patch.object(provision, "verify_project"), patch.object(agent, "verify_native_connection"), patch.object(
            provision, "ensure_query_role"
        ) as role, patch.object(provision, "ensure_agent", return_value="2") as create, patch.object(
            env_config, "write_env_defaults"
        ) as write, patch.object(env_config, "save_confirmed_defaults"):
            result = provision.upgrade_native_agent(Mock(), {}, "1")
        self.assertEqual(result["version"], "2")
        self.assertEqual(role.call_args.args[1], target)
        self.assertEqual(create.call_args.args[1].version, "")
        self.assertTrue(create.call_args.kwargs["allow_new_version"])
        self.assertEqual(write.call_args.kwargs["replace_existing"], {"FOUNDRY_AGENT_VERSION": "1"})

    def test_native_upgrade_refuses_pin_overrides_and_unrelated_remote_drift_before_role_changes(self):
        target = replace(TARGET, transport="native")
        with patch.object(agent.AgentTarget, "from_environment", return_value=target), patch.object(
            agent.AgentTarget, "request", return_value={"name": target.name, "version": "1", "status": "active",
                                                       "definition": target.definition | {"instructions": "different"}}
        ) as request, patch.object(provision, "ensure_query_role") as role:
            for original, version in (({}, "2"), ({"FOUNDRY_AGENT_VERSION": "1"}, "1")):
                with self.subTest(original=original, version=version), self.assertRaises(ValueError):
                    provision.upgrade_native_agent(Mock(), original, version)
            request.assert_not_called()
            with self.assertRaisesRegex(ValueError, "reviewed output-format"):
                provision.upgrade_native_agent(Mock(), {}, "1")
            role.assert_not_called()

    def test_native_repair_checks_source_and_pins_only_verified_approval_required_agent(self):
        target = replace(TARGET, transport="native", version="4")
        old = copy.deepcopy(target.definition)
        old["instructions"] = agent.INSTRUCTIONS.replace(agent.Q2_METRIC_INSTRUCTIONS, "")
        old["tools"][0]["require_approval"] = "never"
        source = {"name": target.name, "version": "6", "status": "active", "draft": False, "definition": old}
        report = {}
        with patch.object(agent.AgentTarget, "from_environment", return_value=target), \
                patch.object(agent.AgentTarget, "request", return_value=source), \
                patch.object(provision, "verify_project"), patch.object(agent, "verify_native_connection"), \
                patch.object(provision, "ensure_agent", return_value="7") as create, \
                patch.object(env_config, "write_env_defaults") as write, \
                patch.object(provision, "ensure_query_role") as role:
            result = provision.repair_native_agent(Mock(), {}, "6", report)
        self.assertEqual(result["version"], "7")
        self.assertEqual(create.call_args.args[1].definition["tools"][0]["require_approval"], "always")
        self.assertIn(agent.Q2_METRIC_INSTRUCTIONS, create.call_args.args[1].definition["instructions"])
        self.assertEqual(write.call_args.kwargs["replace_existing"], {"FOUNDRY_AGENT_VERSION": "4"})
        self.assertTrue(report["localConfigurationChanged"])
        role.assert_not_called()

    def test_native_repair_rejects_source_drift_or_process_pin_before_mutation(self):
        target = replace(TARGET, transport="native", version="4")
        source = {"name": target.name, "version": "6", "status": "active",
                  "definition": {**target.definition, "instructions": "unexpected"}}
        with patch.object(agent.AgentTarget, "from_environment", return_value=target), \
                patch.object(agent.AgentTarget, "request", return_value=source), \
                patch.object(provision, "ensure_agent") as create, \
                patch.object(env_config, "write_env_defaults") as write:
            for original in ({}, {"FOUNDRY_AGENT_VERSION": "4"}):
                with self.subTest(original=original), self.assertRaises(ValueError):
                    provision.repair_native_agent(Mock(), original, "6", {})
            create.assert_not_called()
            write.assert_not_called()

    def test_native_repair_retains_verified_version_if_pin_update_fails(self):
        target = replace(TARGET, transport="native", version="4")
        old = copy.deepcopy(target.definition)
        old["instructions"] = agent.INSTRUCTIONS.replace(agent.Q2_METRIC_INSTRUCTIONS, "")
        old["tools"][0]["require_approval"] = "never"
        source = {"name": target.name, "version": "6", "status": "active", "definition": old}
        report = {}
        with patch.object(agent.AgentTarget, "from_environment", return_value=target), \
                patch.object(agent.AgentTarget, "request", return_value=source), \
                patch.object(provision, "verify_project"), patch.object(agent, "verify_native_connection"), \
                patch.object(provision, "ensure_agent", return_value="7"), \
                patch.object(env_config, "write_env_defaults", side_effect=ValueError("pin changed")), \
                self.assertRaisesRegex(ValueError, "pin changed"):
            provision.repair_native_agent(Mock(), {}, "6", report)
        self.assertEqual(report["verifiedAgentVersion"], "7")
        self.assertFalse(report["localConfigurationChanged"])

    def test_native_upgrade_accepts_only_the_reviewed_failed_schema_revision(self):
        target = replace(TARGET, version="2", transport="native")
        output_format = {
            "type": "json_schema", "name": "track4_answer", "strict": True,
            "schema": {
                "type": "object",
                "properties": {"scenarioId": {"type": "string", "enum": ["Q1", "Q2", "Q3", "Q4", "Q5"]},
                               "answer": {"type": "string"}},
                "required": ["scenarioId", "answer"], "additionalProperties": False,
            },
        }
        previous = {"name": target.name, "version": "2", "status": "active",
                    "definition": {**target.definition, "text": {"format": output_format}}}
        with patch.object(agent.AgentTarget, "from_environment", return_value=target), patch.object(
            agent.AgentTarget, "request", return_value=previous
        ), patch.object(provision, "verify_project"), patch.object(agent, "verify_native_connection"), patch.object(
            provision, "ensure_query_role"
        ) as role, patch.object(provision, "ensure_agent", return_value="3"), patch.object(
            env_config, "write_env_defaults"
        ) as write, patch.object(env_config, "save_confirmed_defaults"):
            result = provision.upgrade_native_agent(Mock(), {}, "2")
        self.assertEqual(result["version"], "3")
        self.assertEqual(write.call_args.kwargs["replace_existing"], {"FOUNDRY_AGENT_VERSION": "2"})
        role.assert_called_once()
        previous["definition"]["text"]["format"]["schema"]["additionalProperties"] = True
        with patch.object(agent.AgentTarget, "from_environment", return_value=target), patch.object(
            agent.AgentTarget, "request", return_value=previous
        ), patch.object(provision, "ensure_query_role") as role, self.assertRaisesRegex(ValueError, "reviewed output-format"):
            provision.upgrade_native_agent(Mock(), {}, "2")
        role.assert_not_called()

    def test_saved_fabric_operation_resumes_without_duplicate_creation(self):
        operation = "00000000-0000-0000-0000-000000000099"
        with patch.object(live_demo, "_json_request", side_effect=[
            {"status": "Running"}, {"status": "Succeeded"}, {"id": "created"},
        ]) as request, patch.object(provision.time, "sleep"):
            self.assertEqual(provision._operation(operation, "memory-token"), {"id": "created"})
        self.assertTrue(all(call.kwargs.get("method", "GET") == "GET" for call in request.call_args_list))
        self.assertTrue(request.call_args.args[0].endswith("/result"))

    def test_initial_sql_publication_selects_available_tables_then_publishes_once(self):
        identifier = "00000000-0000-0000-0000-000000000011"
        target = data_agent.DataAgentTarget("sql", identifier, "workspace", "lakehouse", "sql")
        source_id = "00000000-0000-0000-0000-000000000022"
        tables = {f"workshop_{name}": [
            {"id": f"old-{name}", "selected": True, "state": "NotAvailable"},
            {"id": f"real/{name}+", "selected": False, "state": "Available"},
        ] for name in FILES}
        selected = {name: [dict(row) for row in rows] for name, rows in tables.items()}
        for rows in selected.values():
            rows[1]["selected"] = True
        by_id = {rows[1]["id"]: name for name, rows in tables.items()}
        requests = []

        def request(url, **kwargs):
            requests.append((url, kwargs))
            if kwargs["method"] == "PATCH":
                element_id = parse_qs(urlsplit(url).query)["id"][0]
                return {"id": element_id, "displayName": by_id[element_id], "type": "Table",
                        "isSelected": True, "state": "Available"}
            return {"publishedDescription": kwargs["body"]["publishedDescription"]}

        marker = "FABRIC_SQL_DATA_AGENT_INITIAL_PUBLISH"
        with patch.dict(os.environ, {marker: f"pending:{identifier}"}, clear=True), patch.object(
            data_agent, "staging_sql_tables", side_effect=[(source_id, tables), (source_id, selected)]
        ), patch.object(env_config, "write_env_defaults") as state, patch.object(
            live_demo, "_json_request", side_effect=request
        ):
            provision._initial_sql_publish("token", "https://api.fabric.microsoft.com/v1/workspaces/workspace", target, {})
            self.assertEqual(os.environ[marker], f"inflight:{identifier}")
        self.assertEqual(len(requests), len(FILES) + 1)
        self.assertTrue(all(call[1]["method"] == "PATCH" and call[1]["body"] == {"isSelected": True}
                            for call in requests[:-1]))
        self.assertTrue(requests[-1][0].endswith("/staging/publish"))
        self.assertEqual(requests[-1][1]["method"], "POST")
        state.assert_called_once_with({marker: f"inflight:{identifier}"}, environ={},
                                      replace_existing={marker: f"pending:{identifier}"})

    def test_initial_sql_publication_rejects_missing_or_ambiguous_available_tables_before_writes(self):
        identifier = "00000000-0000-0000-0000-000000000011"
        target = data_agent.DataAgentTarget("sql", identifier, "workspace", "lakehouse", "sql")
        tables = {f"workshop_{name}": [{"id": name, "selected": False, "state": "Available"}] for name in FILES}
        for mutation in ("missing", "ambiguous"):
            bad = {name: list(rows) for name, rows in tables.items()}
            if mutation == "missing":
                bad.pop(next(iter(bad)))
            else:
                next(iter(bad.values())).append({"id": "other", "selected": False, "state": "Available"})
            with self.subTest(mutation=mutation), patch.dict(
                os.environ, {"FABRIC_SQL_DATA_AGENT_INITIAL_PUBLISH": f"pending:{identifier}"}, clear=True,
            ), patch.object(data_agent, "staging_sql_tables", return_value=("source", bad)), patch.object(
                env_config, "write_env_defaults"
            ) as state, patch.object(live_demo, "_json_request") as request:
                with self.assertRaises(ValueError):
                    provision._initial_sql_publish("token", "root", target, {})
                state.assert_not_called()
                request.assert_not_called()

    def test_interrupted_initial_publication_is_not_blindly_retried(self):
        identifier = "00000000-0000-0000-0000-000000000011"
        target = data_agent.DataAgentTarget("sql", identifier, "workspace", "lakehouse", "sql")
        marker = "FABRIC_SQL_DATA_AGENT_INITIAL_PUBLISH"
        tables = {f"workshop_{name}": [{"id": name, "selected": False, "state": "Available"}] for name in FILES}
        with patch.dict(os.environ, {marker: f"pending:{identifier}"}, clear=True), patch.object(
            data_agent, "staging_sql_tables", return_value=("source", tables)
        ), patch.object(env_config, "write_env_defaults"), patch.object(
            live_demo, "_json_request", side_effect=live_demo.LiveServiceError("unconfirmed")
        ) as request:
            with self.assertRaises(live_demo.LiveServiceError):
                provision._initial_sql_publish("token", "root", target, {})
            self.assertEqual(os.environ[marker], f"inflight:{identifier}")
            with self.assertRaisesRegex(ValueError, "not pending"):
                provision._initial_sql_publish("token", "root", target, {})
            self.assertEqual(request.call_count, 1)

    def test_202_operation_id_is_saved_before_polling_then_cleared_after_verified_item(self):
        graph = Mock(workspace="00000000-0000-0000-0000-000000000002",
                     lakehouse="00000000-0000-0000-0000-000000000003",
                     graph="00000000-0000-0000-0000-000000000004")
        operation = "00000000-0000-0000-0000-000000000099"
        saved = []
        sql_id, graph_id = "00000000-0000-0000-0000-000000000011", "00000000-0000-0000-0000-000000000012"

        def save(values, original):
            saved.extend(values)
            os.environ.update(values)

        def poll(value, token):
            self.assertEqual(value, operation)
            self.assertEqual(os.environ["FABRIC_SQL_DATA_AGENT_OPERATION_ID"], operation)
            return {"id": sql_id, "type": "DataAgent", "workspaceId": graph.workspace}

        def request(url, **options):
            if options.get("method") == "POST":
                return None, 202, {"x-ms-operation-id": operation}
            artifact = url.rsplit("/", 1)[-1]
            return {"id": artifact, "workspaceId": graph.workspace, "displayName": "Workshop",
                    "type": "Lakehouse" if artifact == graph.lakehouse else "GraphModel"}

        def readback(url, token):
            kind = "sql" if sql_id in url else "graph"
            target = data_agent.DataAgentTarget("demo", "demo", graph.workspace,
                                               graph.lakehouse if kind == "sql" else graph.graph, kind)
            return {"definition": data_agent.definition(target, "Workshop")}

        with patch.dict(os.environ, provision.DEFAULTS | {"FABRIC_GRAPH_DATA_AGENT_ID": graph_id}, clear=True), patch.object(
            provision.auth, "ontology_identity", return_value=Mock()
        ), patch.object(provision, "_items", return_value=[]), patch.object(
            live_demo, "_json_request", side_effect=request
        ), patch.object(provision, "_operation", side_effect=poll) as operation_request, patch.object(
            env_config, "save_confirmed_defaults", side_effect=save
        ), patch.object(env_config, "write_env_defaults") as clear, patch.object(
            provision.fabric_graph, "_read_definition", side_effect=readback
        ), patch.object(data_agent, "verify_target"), patch.object(provision, "_initial_sql_publish") as publish:
            targets = provision.ensure_data_agents(Mock(), graph, {})
        self.assertEqual(saved, ["FABRIC_SQL_DATA_AGENT_OPERATION_ID", "FABRIC_SQL_DATA_AGENT_ID",
                                 "FABRIC_SQL_DATA_AGENT_INITIAL_PUBLISH"])
        publish.assert_called_once()
        self.assertEqual(targets[0].agent, sql_id)
        self.assertEqual(operation_request.call_count, 1)
        self.assertEqual(clear.call_args.kwargs["replace_existing"], {"FABRIC_SQL_DATA_AGENT_OPERATION_ID": operation})

    def test_data_agent_creates_are_persisted_before_readback_and_reused_on_resume(self):
        graph = Mock(workspace="00000000-0000-0000-0000-000000000002",
                     lakehouse="00000000-0000-0000-0000-000000000003",
                     graph="00000000-0000-0000-0000-000000000004")
        identity = Mock()
        created = []

        def request(url, **options):
            if options.get("method") == "POST":
                key = "00000000-0000-0000-0000-000000000011" if len(created) == 0 else "00000000-0000-0000-0000-000000000012"
                created.append(key)
                return {"id": key, "type": "DataAgent", "workspaceId": graph.workspace}, 201, {}
            artifact = url.rsplit("/", 1)[-1]
            return {"id": artifact, "workspaceId": graph.workspace, "type": "Lakehouse" if artifact == graph.lakehouse else "GraphModel",
                    "displayName": "Workshop"}

        def readback(url, token):
            kind = "sql" if "00000000-0000-0000-0000-000000000011" in url else "graph"
            target = data_agent.DataAgentTarget("demo", "demo", graph.workspace, graph.lakehouse if kind == "sql" else graph.graph, kind)
            return {"definition": data_agent.definition(target, "Workshop")}

        def save(values, original):
            os.environ.update(values)

        with patch.dict(os.environ, provision.DEFAULTS, clear=True), patch.object(provision.auth, "ontology_identity", return_value=identity), patch.object(
            provision, "_items", return_value=[]
        ), patch.object(live_demo, "_json_request", side_effect=request), patch.object(
            provision.fabric_graph, "_read_definition", side_effect=readback
        ), patch.object(data_agent, "verify_target"), patch.object(env_config, "save_confirmed_defaults", side_effect=save) as save_config:
            with patch.object(env_config, "write_env_defaults"), patch.object(provision, "_initial_sql_publish") as publish:
                first = provision.ensure_data_agents(identity, graph, {})
                second = provision.ensure_data_agents(identity, graph, {})
        publish.assert_called_once()
        self.assertEqual(first, second)
        self.assertEqual(len(created), 2)
        self.assertEqual(save_config.call_count, 2)
