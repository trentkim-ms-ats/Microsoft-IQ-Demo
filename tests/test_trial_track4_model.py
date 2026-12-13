import contextlib
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from tests import test_foundry_agent
from tools import trial_track4_model as trial


class ModelTrialTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.original = test_foundry_agent.NativeFoundryAgentTests.target
        self.operator, self.user = Mock(config_dir="/saved/operator"), Mock()
        self.deployment = Mock()
        self.deployment.arm.return_value = {"properties": {"raiPolicyName": "Microsoft.DefaultV2"}}
        self.inventory = {
            "location": "eastus",
            "availableModels": [{"version": "2026-09-29", "capabilities": {"responses": "true", "agentsV2": "true"}}],
            "existingDeployments": [{"name": self.original.model, "sku": {"name": "GlobalStandard", "capacity": 400},
                                     "raiPolicyName": "Microsoft.DefaultV2"}],
        }
        self.report = {"cloudChanges": False, "acceptanceEligible": False, "answerRecovered": False}
        self.stack.enter_context(patch.object(trial.run_track4_demo, "_reject_credentials"))
        self.stack.enter_context(patch.object(trial.diagnostic, "_targets", return_value=(
            self.original, self.operator, self.user,
        )))
        self.stack.enter_context(patch.object(trial.routes, "model_inventory", return_value=self.inventory))
        self.stack.enter_context(patch.object(trial.models, "Target", return_value=self.deployment))
        self.quota = self.stack.enter_context(patch.object(trial.models, "check_capacity"))
        self.verify = self.stack.enter_context(patch.object(trial.models, "verify_deployment"))
        self.stack.enter_context(patch.object(trial.agents, "verify_project"))
        self.stack.enter_context(patch.object(trial.foundry_agent, "verify_native_connection"))
        self.agent = self.stack.enter_context(patch.object(trial.agents, "ensure_agent", return_value="4"))
        self.stack.enter_context(patch.object(trial.diagnostic, "_model_control", return_value={"expectedAnswerReturned": True}))
        self.real_scenario = trial.scenario
        self.scenarios = self.stack.enter_context(patch.object(trial, "scenario", side_effect=lambda _, target, key: {
            "scenarioId": key, "status": "unverified", "agentExecutionStatus": "succeeded",
            "answer": "Grounded answer", "cleanupConfirmed": True,
        }))

    def run_trial(self, apply=True):
        trial.run("gpt-6.1-sol", "2026-09-29", 400, apply=apply, report=self.report)

    def test_plan_never_deploys_registers_or_invokes(self):
        self.run_trial(apply=False)
        self.deployment.arm.assert_not_called()
        self.agent.assert_not_called()
        self.scenarios.assert_not_called()
        self.assertFalse(self.report["cloudChanges"])

    def test_only_model_changes_preserving_original_and_unverified_acceptance(self):
        self.run_trial()
        put = self.deployment.arm.call_args_list[0]
        self.assertEqual(put.args[0], "put")
        self.assertEqual(put.kwargs["body"]["properties"], {
            "model": {"format": "OpenAI", "name": "gpt-6.1-sol", "version": "2026-09-29"},
            "versionUpgradeOption": "NoAutoUpgrade", "raiPolicyName": "Microsoft.DefaultV2",
        })
        candidate = self.agent.call_args.args[1]
        self.assertEqual(candidate.definition, {**self.original.definition, "model": "gpt-6.1-sol"})
        self.assertEqual(candidate.version, "")
        self.assertEqual(self.scenarios.call_count, 5)
        self.assertTrue(all(call.args[1].version == "4" for call in self.scenarios.call_args_list))
        self.assertTrue(self.report["answerRecovered"])
        self.assertFalse(self.report["acceptanceEligible"])
        self.assertFalse(self.report["localConfigurationChanged"])
        self.assertNotEqual(self.original.model, candidate.model)

    def test_existing_named_deployment_is_verified_not_overwritten(self):
        self.inventory["existingDeployments"].append({"name": "gpt-6.1-sol"})
        self.verify.side_effect = ValueError("existing deployment differs")
        with self.assertRaisesRegex(ValueError, "differs"):
            self.run_trial()
        self.deployment.arm.assert_not_called()
        self.agent.assert_not_called()

    def test_missing_capability_or_changed_capacity_stops_before_writes(self):
        self.inventory["availableModels"][0]["capabilities"]["agentsV2"] = "false"
        with self.assertRaisesRegex(ValueError, "support"):
            self.run_trial()
        self.inventory["availableModels"][0]["capabilities"]["agentsV2"] = "true"
        self.inventory["existingDeployments"][0]["sku"]["capacity"] = 200
        with self.assertRaisesRegex(ValueError, "capacity"):
            self.run_trial()
        self.deployment.arm.assert_not_called()

    def test_q1_failure_stops_repeating_other_questions(self):
        self.scenarios.side_effect = lambda _, target, key: {
            "scenarioId": key, "status": "failed", "error": "no answer", "cleanupConfirmed": True,
        }
        self.run_trial()
        self.assertEqual(self.scenarios.call_count, 1)
        self.assertFalse(self.report["answerRecovered"])

    def test_scenario_rejects_an_ignored_model_change_without_losing_cleanup_evidence(self):
        candidate = replace(self.original, model="gpt-6.1-sol", version="4")

        def invoke(identity, observed, key):
            observed.requests.extend([
                {"url": observed.endpoint + "/openai/v1/responses", "response": {"model": self.original.model}},
                {"url": observed.endpoint + "/openai/v1/conversations/conv_native", "cleanupConfirmed": True},
            ])
            return {"answer": "Wrong deployment answer", "agentExecutionStatus": "succeeded"}

        with patch.object(trial.foundry_agent, "invoke", side_effect=invoke):
            row = self.real_scenario(self.user, candidate, "Q1")
        self.assertNotIn("answer", row)
        self.assertIn("requested model", row["error"])
        self.assertTrue(row["cleanupConfirmed"])

    def test_scenario_recognizes_response_model_at_pinned_endpoint_with_query_string(self):
        candidate = replace(self.original, model="gpt-6.1-sol", version="4")

        def invoke(identity, observed, key):
            self.assertIs(identity, self.user)
            self.assertEqual(observed.variant, "agent-endpoint")
            observed.requests.extend([
                {"url": observed.endpoint + "/agents/native/endpoint/protocols/openai/responses?api-version=v1",
                 "response": {"model": candidate.model}},
                {"url": observed.endpoint + "/conversations/conv_native?api-version=v1", "cleanupConfirmed": True},
            ])
            return {"answer": "Grounded answer", "agentExecutionStatus": "succeeded"}

        with patch.object(trial.foundry_agent, "invoke", side_effect=invoke):
            row = self.real_scenario(self.user, candidate, "Q1", request_variant="agent-endpoint")
        self.assertNotIn("error", row)
        self.assertEqual(row["agentExecutionStatus"], "succeeded")
        self.assertTrue(row["cleanupConfirmed"])


if __name__ == "__main__":
    unittest.main()
