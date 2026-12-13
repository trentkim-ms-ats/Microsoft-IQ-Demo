import contextlib
import copy
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from tests import test_foundry_agent
from tools import trial_track4_sources as trial


class SourceTrialTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.directory = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.target = test_foundry_agent.NativeFoundryAgentTests.target
        self.knowledge = Mock(sources={name: name for name in ("ontology", "workiq", "web", "sql", "graph")})
        self.knowledge.web_source = "web"
        for field, name in (("ontology", "ontology"), ("workiq", "workiq"),
                            ("sql_agent", "sql"), ("graph_agent", "graph")):
            getattr(self.knowledge, field).source = name
        self.baseline = {
            "name": self.target.knowledge_base, "@odata.etag": '"original"',
            "knowledgeSources": [{"name": value} for value in self.knowledge.sources.values()],
            "models": [{"kind": "azureOpenAI", "azureOpenAIParameters": {"deploymentId": "planner"}}],
            "retrievalReasoningEffort": {"kind": "low"}, "outputMode": "extractiveData",
        }
        self.current = copy.deepcopy(self.baseline)
        self.puts = []
        self.report = {"cloudChanges": False, "acceptanceEligible": False}
        self.stack.enter_context(patch.object(trial.run_track4_demo, "_reject_credentials"))
        self.operator, self.query_user = Mock(), Mock()
        def targets(*, verify_knowledge=True, model=None, version=None):
            candidate = replace(self.target, model=model, version=version) if model is not None else self.target
            return candidate, self.operator, self.query_user
        self.stack.enter_context(patch.object(trial.diagnostic, "_targets", side_effect=targets))
        self.stack.enter_context(patch.object(trial.foundry_agent, "verify_target"))
        self.stack.enter_context(patch.object(trial.provision_track4_agent, "verify_project"))
        self.stack.enter_context(patch.object(trial.foundry_knowledge.KnowledgeTarget,
                                            "from_environment", return_value=self.knowledge))
        self.stack.enter_context(patch.object(trial.auth, "search_identity"))
        self.stack.enter_context(patch.object(trial.foundry_knowledge.foundry_ontology, "_token", return_value="private"))
        self.stack.enter_context(patch.object(trial.live_demo, "_json_request", side_effect=self.http))
        self.scenario = self.stack.enter_context(patch.object(trial.trial_track4_model, "scenario", return_value={
            "answer": "Missing SQL data", "cleanupConfirmed": True,
        }))

    def http(self, url, **kwargs):
        if kwargs.get("method", "GET") == "PUT":
            self.assertEqual(kwargs["extra_headers"]["If-Match"], self.current["@odata.etag"])
            self.puts.append(copy.deepcopy(kwargs["body"]))
            self.current = {**copy.deepcopy(kwargs["body"]), "@odata.etag": f'"updated-{len(self.puts)}"'}
        return copy.deepcopy(self.current)

    def run_trial(self, *, apply=True, variant="instructions"):
        trial.run("gpt-6.1-sol", "4", "Q1", variant, apply=apply, directory=self.directory, report=self.report)

    def test_instruction_and_effort_trials_restore_original_after_same_agent_invocation(self):
        for variant in ("instructions", "medium"):
            with self.subTest(variant=variant):
                self.run_trial(variant=variant)
                self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
                self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))
                self.assertEqual(self.puts[-2]["knowledgeSources"], self.baseline["knowledgeSources"])
                self.assertEqual(self.scenario.call_args.args[1].version, "4")
                self.assertFalse(self.report["acceptanceEligible"])
                self.assertFalse(self.report["localConfigurationChanged"])
                for path in self.directory.iterdir():
                    path.unlink()

    def test_metric_first_instructions_keep_sql_authoritative_and_define_q2_complaints(self):
        trial.run("gpt-6.1-sol", "4", "Q2", "instructions", apply=True,
                  directory=self.directory, report=self.report)
        instructions = self.puts[0]["retrievalInstructions"]
        self.assertIn("sole authoritative source for metrics", instructions)
        self.assertIn("Ontology ticket_orders is a different metric", instructions)
        self.assertIn("only the minimum source set", instructions)
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")

    def test_plan_never_changes_kb_or_invokes(self):
        self.run_trial(apply=False)
        self.assertEqual(self.puts, [])
        self.scenario.assert_not_called()
        self.assertFalse(self.report["cloudChanges"])

    def test_selected_version_is_resolved_before_trial_or_kb_changes(self):
        trial.run("gpt-6.1-sol", "6", "Q2", "sql-only", apply=False,
                  directory=self.directory, report=self.report)
        trial.diagnostic._targets.assert_called_once_with(
            verify_knowledge=False, model="gpt-6.1-sol", version="6",
        )
        self.assertEqual(self.report["version"], "6")
        self.assertEqual(self.puts, [])

    def test_unreviewed_candidate_stops_before_kb_read_or_change(self):
        trial.diagnostic._targets.side_effect = ValueError("definition.instructions, definition.tools")
        with self.assertRaisesRegex(ValueError, "definition.instructions"):
            trial.run("gpt-6.1-sol", "6", "Q2", "sql-only", apply=True,
                      directory=self.directory, report=self.report)
        trial.live_demo._json_request.assert_not_called()
        self.scenario.assert_not_called()
        self.assertFalse(self.report["cloudChanges"])

    def test_sql_isolation_invokes_same_agent_with_only_existing_sql_then_restores_all_sources(self):
        def isolated(*args):
            self.assertEqual(self.current["knowledgeSources"], [{"name": "sql"}])
            self.assertEqual(self.current["models"], self.baseline["models"])
            self.assertEqual(args[1].version, "4")
            return {"cleanupConfirmed": True}

        self.scenario.side_effect = isolated
        self.run_trial(variant="sql-only")
        self.assertEqual(self.report["changedFields"], ["knowledgeSources"])
        self.assertEqual(self.report["diagnosticSourceSubset"], ["sql"])
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
        self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))

    def test_other_sources_are_isolated_and_original_configuration_is_restored(self):
        for variant, name in (("ontology-only", "ontology"), ("workiq-only", "workiq"), ("web-only", "web")):
            with self.subTest(variant=variant):
                self.run_trial(variant=variant)
                self.assertEqual(self.puts[-2]["knowledgeSources"], [{"name": name}])
                self.assertEqual(self.report["diagnosticSourceSubset"], [name])
                self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
                self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))
                for path in self.directory.iterdir():
                    path.unlink()

    def test_without_workiq_retains_four_sources_then_restores_original(self):
        self.run_trial(variant="without-workiq")
        expected = [item for item in self.baseline["knowledgeSources"] if item["name"] != "workiq"]
        self.assertEqual(self.puts[-2]["knowledgeSources"], expected)
        self.assertEqual(self.report["diagnosticSourceSubset"], [item["name"] for item in expected])
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
        self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))

    def test_two_source_controls_restore_original(self):
        for variant, selected in (("sql-graph", {"sql", "graph"}), ("ontology-web", {"ontology", "web"})):
            with self.subTest(variant=variant):
                self.run_trial(variant=variant)
                expected = [item for item in self.baseline["knowledgeSources"] if item["name"] in selected]
                self.assertEqual(self.puts[-2]["knowledgeSources"], expected)
                self.assertEqual(self.report["diagnosticSourceSubset"], [item["name"] for item in expected])
                self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
                self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))
                for path in self.directory.iterdir():
                    path.unlink()

    def test_sql_isolation_plan_and_execution_failure_preserve_original(self):
        self.run_trial(variant="sql-only", apply=False)
        self.assertEqual(self.puts, [])
        self.scenario.assert_not_called()
        for path in self.directory.iterdir():
            path.unlink()
        self.scenario.side_effect = ValueError("isolated retrieval failed")
        with self.assertRaisesRegex(ValueError, "isolated retrieval failed"):
            self.run_trial(variant="sql-only")
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
        self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))

    def test_operator_control_changes_only_caller_and_never_counts_as_demo_acceptance(self):
        self.run_trial(variant="sql-only-operator")
        self.assertIs(self.scenario.call_args.args[0], self.operator)
        self.assertEqual(self.report["executionIdentity"], "operator-diagnostic-only")
        self.assertEqual(self.report["changedFields"], ["knowledgeSources"])
        self.assertFalse(self.report["acceptanceEligible"])
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")

    def test_sql_permission_probe_changes_only_question_and_restores_the_original_kb(self):
        trial.run("gpt-6.1-sol", "4", "Q1", "sql-only", apply=True,
                  directory=self.directory, report=self.report, sql_probe="sql-permissions")
        self.assertEqual(self.scenario.call_args.kwargs, {"sql_probe": "sql-permissions"})
        self.assertIs(self.scenario.call_args.args[0], self.query_user)
        self.assertEqual(self.report["diagnosticQuestion"], "sql-permissions")
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
        self.assertFalse(self.report["acceptanceEligible"])
        self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))

    def test_q1_raw_campaign_probe_preserves_caller_and_restores_kb(self):
        trial.run("gpt-6.1-sol", "4", "Q1", "sql-only", apply=True,
                  directory=self.directory, report=self.report, sql_probe="q1-raw-campaign")
        self.assertIs(self.scenario.call_args.args[0], self.query_user)
        self.assertEqual(self.scenario.call_args.kwargs, {"sql_probe": "q1-raw-campaign"})
        self.assertEqual(self.report["diagnosticQuestion"], "q1-raw-campaign")
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
        self.assertFalse(self.report["acceptanceEligible"])
        self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))

    def test_sql_probe_rejects_non_sql_subset_or_non_q1_before_reading_or_writing(self):
        for variant, key in (("graph-only", "Q1"), ("sql-only", "Q2")):
            with self.subTest(variant=variant, key=key), \
                    patch.object(trial.diagnostic, "_targets") as targets:
                with self.assertRaises(ValueError):
                    trial.run("gpt-6.1-sol", "4", key, variant, apply=True, directory=self.directory,
                              report=self.report, sql_probe="order-count")
                targets.assert_not_called()
        self.assertEqual(self.puts, [])
        self.scenario.assert_not_called()

    def test_agent_endpoint_control_preserves_query_user_agent_version_and_restores_sources(self):
        trial.run("gpt-6.1-sol", "4", "Q1", "sql-only-agent-endpoint", apply=True,
                  directory=self.directory, report=self.report, sql_probe="order-count")
        self.assertIs(self.scenario.call_args.args[0], self.query_user)
        self.assertEqual(self.scenario.call_args.args[1].version, "4")
        self.assertEqual(self.scenario.call_args.kwargs,
                         {"sql_probe": "order-count", "request_variant": "agent-endpoint"})
        self.assertEqual(self.report["invocationRoute"], "pinned-agent-endpoint")
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
        self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))

    def test_metadata_control_wraps_only_native_invocation_and_kb_restores_if_grant_fails(self):
        def metadata(knowledge, operator, query, invoke, report):
            self.assertIs(operator, self.operator)
            self.assertIs(query, self.query_user)
            self.assertEqual(self.current["knowledgeSources"], [{"name": "sql"}])
            return invoke()

        with patch.object(trial.provision_fabric_query_access, "sql_metadata_trial", side_effect=metadata):
            trial.run("gpt-6.1-sol", "4", "Q1", "sql-only-view-definition", apply=True,
                      directory=self.directory, report=self.report, sql_probe="order-count")
        self.assertIs(self.scenario.call_args.args[0], self.query_user)
        self.assertEqual(self.scenario.call_args.kwargs, {"sql_probe": "order-count"})
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
        for path in self.directory.iterdir():
            path.unlink()
        with patch.object(trial.provision_fabric_query_access, "sql_metadata_trial",
                          side_effect=trial.live_demo.LiveServiceError("metadata failed")):
            with self.assertRaisesRegex(trial.live_demo.LiveServiceError, "metadata failed"):
                self.run_trial(variant="sql-only-view-definition")
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
        self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))

    def test_metadata_control_plan_never_grants_or_invokes(self):
        with patch.object(trial.provision_fabric_query_access, "sql_metadata_trial") as metadata:
            self.run_trial(variant="sql-only-view-definition", apply=False)
        metadata.assert_not_called()
        self.scenario.assert_not_called()
        self.assertEqual(self.puts, [])
        self.assertFalse(self.report["cloudChanges"])

    def test_graph_isolation_keeps_original_query_user_and_restores_all_five_sources(self):
        def isolated(*args):
            self.assertIs(args[0], self.query_user)
            self.assertEqual(self.current["knowledgeSources"], [{"name": "graph"}])
            self.assertEqual(args[2], "Q1")
            return {"cleanupConfirmed": True}

        self.scenario.side_effect = isolated
        self.run_trial(variant="graph-only")
        self.assertEqual(self.report["diagnosticSourceSubset"], ["graph"])
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
        self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))

    def test_graph_operator_control_changes_only_caller_and_source_subset(self):
        self.run_trial(variant="graph-only-operator")
        self.assertIs(self.scenario.call_args.args[0], self.operator)
        self.assertEqual(self.puts[0]["knowledgeSources"], [{"name": "graph"}])
        self.assertEqual(self.report["changedFields"], ["knowledgeSources"])
        self.assertFalse(self.report["acceptanceEligible"])
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")

    def test_original_five_source_operator_control_never_writes_kb_or_changes_acceptance(self):
        self.run_trial(variant="five-source-operator")
        self.assertIs(self.scenario.call_args.args[0], self.operator)
        self.assertEqual(self.report["executionIdentity"], "operator-diagnostic-only")
        self.assertEqual(self.report["changedFields"], [])
        self.assertFalse(self.report["cloudChanges"])
        self.assertFalse(self.report["acceptanceEligible"])
        self.assertEqual(self.report["rollbackStatus"], "not-needed-no-kb-change")
        self.assertEqual(self.puts, [])

    def test_sql_isolation_rejects_missing_or_duplicate_source_bindings_before_writing(self):
        for sources in ([{"name": "sql"}], [{"name": "sql"}] * 5):
            with self.subTest(sources=sources):
                self.current["knowledgeSources"] = sources
                with self.assertRaisesRegex(trial.live_demo.LiveServiceError, "exact existing five-source"):
                    self.run_trial(variant="sql-only")
                self.assertEqual(self.puts, [])
                for path in self.directory.iterdir():
                    path.unlink()
        self.scenario.assert_not_called()

    def test_sql_description_trial_restores_exact_source_binding_without_changing_kb(self):
        self.baseline = {
            "name": "sql", "kind": "fabricDataAgent", "@odata.etag": '"original"',
            "description": None, "fabricDataAgentParameters": {"workspaceId": "workspace", "dataAgentId": "agent"},
            "userDefinedParameters": {},
        }
        self.knowledge.sql_agent = trial.foundry_knowledge.foundry_data_agent.DataAgentTarget(
            "sql", "agent", "workspace", "artifact", "sql",
        )
        self.current = copy.deepcopy(self.baseline)
        self.run_trial(variant="sql-description")
        self.assertEqual(self.report["changedFields"], ["description"])
        self.assertEqual(self.report["resourceKind"], "knowledgeSource")
        self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))
        self.assertEqual(self.puts[0]["fabricDataAgentParameters"], self.baseline["fabricDataAgentParameters"])
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
        self.assertTrue((self.directory / "sql-source-before.json").is_file())
        self.assertEqual(self.scenario.call_args.args[1].version, "4")

    def header_trial(self):
        candidate = replace(self.target, model="gpt-6.1-sol", version="4")
        definition = trial._abandoned_header_definition(candidate)
        fingerprint = trial.hashlib.sha256(json.dumps(definition, sort_keys=True).encode()).hexdigest()
        definition["tools"][0]["headers"] = {}
        return {
            "name": candidate.name, "version": "4", "status": "active",
            "definition": definition, "metadata": {"iq-demo-definition": fingerprint},
        }

    def test_header_cleanup_only_deletes_exact_unpinned_abandoned_trial_and_confirms_default_remains(self):
        actual = self.header_trial()
        deleted = {"name": actual["name"], "version": "4", "deleted": True}
        remaining = {"data": [{"version": self.target.version}], "has_more": False}
        with patch.object(trial.foundry_agent.AgentTarget, "request",
                          side_effect=[actual, deleted, remaining]) as request:
            self.run_trial(variant="discard-header-trial")
        self.assertEqual(request.call_args_list[1].kwargs, {"method": "DELETE"})
        self.assertTrue(request.call_args_list[1].args[1].endswith("/versions/4?api-version=v1"))
        self.assertTrue(self.report["cleanupConfirmed"])
        self.assertTrue(self.report["cloudChanges"])
        self.assertEqual(self.puts, [])
        self.scenario.assert_not_called()

    def test_header_cleanup_plan_does_not_mutate_or_invoke(self):
        with patch.object(trial.foundry_agent.AgentTarget, "request", return_value=self.header_trial()) as request:
            self.run_trial(variant="discard-header-trial", apply=False)
        self.assertEqual(request.call_count, 1)
        self.assertEqual(self.puts, [])
        self.assertFalse(self.report["cloudChanges"])
        self.scenario.assert_not_called()

    def test_header_cleanup_rejects_default_version_definition_drift_and_missing_fingerprint(self):
        for mutation in ("pinned", "metadata", "fingerprint", "model", "instructions", "tool", "header", "version"):
            actual = self.header_trial()
            if mutation == "metadata":
                actual["metadata"] = None
            elif mutation == "fingerprint":
                actual["metadata"]["iq-demo-definition"] = "different"
            elif mutation in ("model", "instructions"):
                actual["definition"][mutation] = "different"
            elif mutation == "tool":
                actual["definition"]["tools"][0]["server_url"] = "https://other.example/mcp"
            elif mutation == "header":
                actual["definition"]["tools"][0]["headers"] = {"Authorization": "different"}
            elif mutation == "version":
                actual["version"] = "99"
            original = replace(self.target, version="4") if mutation == "pinned" else self.target
            with self.subTest(mutation=mutation), \
                    patch.object(trial.diagnostic, "_targets", return_value=(original, Mock(), Mock())), \
                    patch.object(trial.foundry_agent.AgentTarget, "request", return_value=actual) as request:
                with self.assertRaisesRegex(trial.live_demo.LiveServiceError, "Refusing to delete"):
                    self.run_trial(variant="discard-header-trial")
                self.assertEqual(request.call_count, 1)
                self.assertNotIn("method", request.call_args.kwargs)

    def test_invocation_error_does_not_skip_rollback(self):
        self.scenario.side_effect = ValueError("execution failed")
        with self.assertRaisesRegex(ValueError, "execution failed"):
            self.run_trial()
        self.assertEqual(self.report["rollbackStatus"], "restored-and-verified")
        self.assertEqual(trial._configuration(self.current), trial._configuration(self.baseline))

    def test_rollback_does_not_overwrite_concurrent_external_edit(self):
        def concurrent(*args):
            self.current.update(description="external intent", **{"@odata.etag": '"concurrent"'})
            return {"cleanupConfirmed": True}

        self.scenario.side_effect = concurrent
        with self.assertRaisesRegex(trial.live_demo.LiveServiceError, "unsafe rollback"):
            self.run_trial()
        self.assertEqual(len(self.puts), 1)
        self.assertEqual(self.current["description"], "external intent")
        self.assertEqual(self.report["rollbackStatus"], "blocked-concurrent-or-unconfirmed-write")


if __name__ == "__main__":
    unittest.main()
