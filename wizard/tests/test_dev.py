import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wizard import dev


class WizardEntrypointTests(unittest.TestCase):
    def test_default_and_compatibility_entrypoints_use_same_unattended_plan(self):
        root = Path(__file__).resolve().parents[2]
        plans = []
        for command in (
            [sys.executable, "-m", "wizard", "--plan"],
            [sys.executable, "-m", "wizard.dev", "--plan"],
            [sys.executable, str(root / "wizard" / "__main__.py"), "--plan"],
        ):
            with self.subTest(command=command):
                result = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL,
                                        capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                plans.append(json.loads(result.stdout))
        self.assertEqual(plans[0], plans[1])
        self.assertEqual(plans[0], plans[2])
        self.assertFalse(plans[0]["interactive"])
        self.assertEqual(plans[0]["action"], "run")

    def test_interactive_backup_is_explicit_and_default_rejects_resume(self):
        root = Path(__file__).resolve().parents[2]
        backup = subprocess.run([sys.executable, "-m", "wizard.backup", "--plan"], cwd=root,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        self.assertEqual(backup.returncode, 0, backup.stderr)
        self.assertIn("wizard.backup --resume", backup.stdout)
        default = subprocess.run([sys.executable, "-m", "wizard", "--resume"], cwd=root,
                                 stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(default.returncode, 0)
        self.assertIn("unrecognized arguments: --resume", default.stderr)


class DevelopmentWizardTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.stack.enter_context(patch.object(dev, "ROOT", self.root))
        self.stack.enter_context(patch.dict(os.environ, {"PATH": os.defpath}, clear=True))
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.stack.enter_context(patch("builtins.input", side_effect=AssertionError("Interactive input")))
        (self.root / ".env").write_text("AZURE_OPENAI_MODEL=saved-model\nFOUNDRY_AGENT_VERSION=3\n")
        state = self.root / "wizard/.state"
        state.mkdir(parents=True)
        self.progress = state / "progress.json"
        self.progress.write_text('{"nextStep":"deploy","resumeFrom":"fabric-capacity"}\n')
        self.before = self.progress.read_bytes()

    def report(self):
        paths = list((self.root / "outputs/dev-wizard").glob("*/report.json"))
        self.assertEqual(len(paths), 1)
        return paths[0], json.loads(paths[0].read_text())

    def process(self, code=0, failed=None, mutate=None, invalid_verify=False, expected_model="saved-model"):
        calls = []

        def run(command, **kwargs):
            calls.append((command, kwargs))
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            self.assertEqual(kwargs["cwd"], self.root)
            self.assertFalse(kwargs["check"])
            self.assertEqual(kwargs["env"][dev.browser_auth.WIZARD_USER_SIGNIN], "0")
            self.assertEqual(kwargs["env"][dev.provision_workiq_auth.WIZARD_ADMIN_SIGNIN], "0")
            if command[2] in {"tools.run_track3_daily_briefing", "tools.run_track4_demo", "tools.track4_direct_retrieve",
                              "tools.diagnose_track4_agent", "tools.diagnose_foundry_routes",
                              "tools.trial_track4_model", "tools.trial_track4_sources",
                              "tools.provision_fabric_query_access"} or "verify" in command:
                self.assertEqual(kwargs["env"]["AZURE_OPENAI_MODEL"], expected_model)
            else:
                self.assertFalse(set(kwargs["env"]) & dev.env_config.CONFIG_KEYS)
            self.assertFalse(any(flag in command for flag in (
                "--interactive", "--register-providers", "--grant-admin-consent",
            )))
            if "--apply" in command:
                self.assertIn(command[2], {"tools.trial_track4_model", "tools.trial_track4_sources",
                                          "tools.provision_fabric_query_access"})
            result = {"status": "succeeded"}
            if "--preflight-only" in command:
                result["status"] = "ready"
            if "verify" in command:
                result.update(track4Mode="live", tracks={
                    f"track{i}": {"status": "succeeded"} for i in range(1, 5)
                })
                if invalid_verify:
                    result["tracks"]["track4"]["status"] = "incomplete"
            kwargs["stdout"].write(json.dumps(result))
            if mutate is not None:
                mutate()
            return subprocess.CompletedProcess(command, code if failed is None or failed in command else 0)
        return run, calls

    def test_direct_workiq_precedes_five_sources_and_stops_on_failure(self):
        process, calls = self.process(failed="workiq", code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["track4-direct", "--scenario", "Q2"]), 1)
        self.assertEqual(len(calls), 1)
        self.assertIn("workiq", calls[0][0])
        self.assertIn("Q2", calls[0][0])
        _, report = self.report()
        self.assertFalse(report["fullDemoVerified"])

    def test_default_runs_both_suites_preflight_and_all_live_tracks_without_prompts(self):
        process, calls = self.process()
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main([]), 0)
        path, report = self.report()
        self.assertEqual([row["stage"] for row in report["steps"]], [
            "check", "tests", "wizard-tests", "preflight", "verify",
        ])
        self.assertTrue(report["fullDemoVerified"])
        self.assertEqual(report["status"], "succeeded")
        self.assertEqual(calls[-1][0][2:5], ["tools.run_demo", "verify", "--include-native-workiq"])
        self.assertEqual(self.progress.read_bytes(), self.before)
        self.assertEqual((self.root / ".env").read_text(),
                         "AZURE_OPENAI_MODEL=saved-model\nFOUNDRY_AGENT_VERSION=3\n")
        self.assertNotIn("saved-model", path.read_text())
        for item in (path, *path.parent.glob("*.log")):
            self.assertEqual(stat.S_IMODE(item.stat().st_mode), 0o600)

    def test_focused_tests_are_combined_and_do_not_need_saved_configuration_or_cloud(self):
        (self.root / ".env").unlink()
        with patch.object(dev.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run, \
                patch.object(dev, "runtime", side_effect=AssertionError("Cloud runtime")):
            self.assertEqual(dev.main([
                "test", "--test", "tests.test_foundry_agent",
                "--test", "wizard.tests.test_dev",
            ]), 0)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0][-2:], ["tests.test_foundry_agent", "wizard.tests.test_dev"])
        self.assertFalse(self.report()[1]["fullDemoVerified"])

    def test_inherited_live_configuration_and_tokens_do_not_leak_into_offline_tests(self):
        inherited = {
            "AZURE_OPENAI_MODEL": "process-model", "IQ_MSAL_CACHE_DIR": "/private/cache",
            "GRAPH_ACCESS_TOKEN": "unused-test-token",
            dev.provision_workiq_auth.ADMIN_TOKEN: "unused-test-token",
            dev.browser_auth.WIZARD_USER_SIGNIN: "1",
            dev.provision_workiq_auth.WIZARD_ADMIN_SIGNIN: "1",
        }
        process, calls = self.process()
        with patch.dict(os.environ, inherited), patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["test"]), 0)
        for _, kwargs in calls:
            self.assertNotIn("GRAPH_ACCESS_TOKEN", kwargs["env"])
            self.assertNotIn(dev.provision_workiq_auth.ADMIN_TOKEN, kwargs["env"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_live_verification_honors_existing_process_overrides_without_changing_dotenv(self):
        process, _ = self.process(expected_model="process-model")
        before = (self.root / ".env").read_bytes()
        with patch.dict(os.environ, {"AZURE_OPENAI_MODEL": "process-model"}), \
                patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["verify"]), 0)
        self.assertEqual((self.root / ".env").read_bytes(), before)

    def test_track4_uses_exact_scenario_and_preflight_never_becomes_demo_success(self):
        for arguments in (["track4", "--scenario", "Q1"], ["preflight"]):
            with self.subTest(arguments=arguments), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / ".env").write_text("AZURE_OPENAI_MODEL=saved-model\n")
                process, calls = self.process()
                with patch.object(dev, "ROOT", root), \
                        patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                        patch.object(dev.subprocess, "run", side_effect=process):
                    self.root, previous = root, self.root
                    try:
                        self.assertEqual(dev.main(arguments), 0)
                        self.assertFalse(self.report()[1]["fullDemoVerified"])
                    finally:
                        self.root = previous
                command = calls[0][0]
                if arguments[0] == "track4":
                    self.assertEqual(command[-2:], ["--scenario", "Q1"])
                else:
                    self.assertIn("--preflight-only", command)

    def test_track3_reuses_saved_web_target_and_selects_demo_for_a_focused_question(self):
        process, calls = self.process()
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["track3", "--scenario", "Q3"]), 0)
        command = calls[0][0]
        self.assertEqual(command[2:5], ["tools.run_track3_daily_briefing", "--profile", "demo"])
        self.assertEqual(command[command.index("--provisioned-config") + 1],
                         str(self.root / "track3/foundry.provisioned.local.json"))
        self.assertEqual(command[-2:], ["--scenario", "Q3"])
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_track4_protocol_diagnostics_use_live_defaults_and_never_become_demo_success(self):
        process, calls = self.process(code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["track4-diagnose"]), 1)
        self.assertEqual(calls[0][0][2:5], ["tools.diagnose_track4_agent", "--scenario", "Q1"])
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_reasoning_diagnostic_uses_named_non_provisioning_entrypoint(self):
        process, calls = self.process(code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["track4-reasoning", "--scenario", "Q1"]), 1)
        self.assertEqual(calls[0][0][2:5], ["tools.diagnose_track4_agent", "--scenario", "Q1"])
        self.assertEqual(calls[0][0][-1], "--reasoning-contexts")
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_stateless_history_diagnostic_preserves_no_input_and_nonacceptance(self):
        process, calls = self.process(code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["track4-replay", "--scenario", "Q1"]), 1)
        self.assertEqual(calls[0][0][2:5], ["tools.diagnose_track4_agent", "--scenario", "Q1"])
        self.assertEqual(calls[0][0][-1], "--stateless-history")
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_internal_route_diagnostic_uses_saved_target_without_prompts_or_provisioning(self):
        process, calls = self.process(code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main([
                "track4-internals", "--request-id", "00000000-0000-0000-0000-000000000001",
            ]), 1)
        self.assertEqual(calls[0][0][2], "tools.diagnose_foundry_routes")
        self.assertEqual(calls[0][0][-2:], ["--request-id", "00000000-0000-0000-0000-000000000001"])
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_account_route_uses_named_no_input_entrypoint_without_running_q1(self):
        process, calls = self.process(code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["track4-account"]), 1)
        self.assertEqual(calls[0][0][2:4], ["tools.diagnose_track4_agent", "--account-route"])
        self.assertNotIn("--scenario", calls[0][0])
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_published_fabric_permissions_probe_is_explicit_and_never_acceptance(self):
        process, calls = self.process(code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["fabric-mcp-permissions", "--sql-probe", "order-count"]), 1)
        self.assertEqual(calls[0][0][2:4],
                         ["tools.diagnose_foundry_routes", "--published-sql-permissions"])
        self.assertIn("--sql-probe", calls[0][0])
        self.assertEqual(calls[0][0][-1], "order-count")
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)
        for arguments in (
            ["fabric-mcp-permissions", "--sql-probe", "unknown"],
            ["track4", "--sql-probe", "order-count"],
        ):
            with self.subTest(arguments=arguments), self.assertRaises(SystemExit):
                dev.main(arguments)

    def test_parameter_and_capacity_diagnostics_keep_no_input_and_nonacceptance(self):
        for action, module, option in (
            ("track4-parameters", "tools.diagnose_track4_agent", "--parameter-alternatives"),
            ("capacity-diagnose", "tools.diagnose_foundry_routes", "--capacity-history"),
        ):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as folder:
                previous = self.root
                self.root = Path(folder)
                try:
                    (self.root / ".env").write_text("AZURE_OPENAI_MODEL=saved-model\n")
                    process, calls = self.process(code=1)
                    with patch.object(dev, "ROOT", self.root), \
                            patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                            patch.object(dev.subprocess, "run", side_effect=process):
                        self.assertEqual(dev.main([action]), 1)
                    self.assertEqual(calls[0][0][2:4], [module, option])
                    self.assertFalse(self.report()[1]["fullDemoVerified"])
                finally:
                    self.root = previous

    def test_sdk_completion_uses_no_input_scenario_routing_without_changing_original_progress(self):
        process, calls = self.process(code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["track4-completion", "--scenario", "Q1"]), 1)
        self.assertEqual(calls[0][0][2:5], ["tools.diagnose_track4_agent", "--scenario", "Q1"])
        self.assertEqual(calls[0][0][-1], "--agent-completion")
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_model_inventory_requires_an_explicit_model_without_provisioning(self):
        process, calls = self.process(code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["track4-models", "--model", "gpt-6.1-sol"]), 1)
        self.assertEqual(calls[0][0][2:5], ["tools.diagnose_foundry_routes", "--model-inventory", "gpt-6.1-sol"])
        self.assertFalse(self.report()[1]["provisioning"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_source_contract_requires_existing_model_version_and_remains_nonacceptance(self):
        process, calls = self.process(code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main([
                "track4-sources", "--model", "gpt-6.1-sol", "--agent-version", "4",
            ]), 1)
        self.assertEqual(calls[0][0][2:9], [
            "tools.diagnose_track4_agent", "--source-contract", "--model", "gpt-6.1-sol",
            "--agent-version", "4", "--scenario",
        ])
        self.assertFalse(self.report()[1]["provisioning"])
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)
        for arguments in (
            ["track4-sources", "--model", "gpt-6.1-sol"],
            ["track4-sources", "--model", "gpt-6.1-sol", "--agent-version", "latest"],
            ["track4", "--agent-version", "4"],
        ):
            with self.subTest(arguments=arguments), self.assertRaises(SystemExit):
                dev.main(arguments)

    def test_source_trial_limits_apply_to_one_explicitly_selected_restored_setting(self):
        process, calls = self.process(code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main([
                "track4-source-trial", "--model", "gpt-6.1-sol", "--agent-version", "4",
                "--source-variant", "instructions", "--apply",
            ]), 1)
        self.assertEqual(calls[0][0][2], "tools.trial_track4_sources")
        self.assertEqual(calls[0][0][-1], "--apply")
        self.assertTrue(self.report()[1]["provisioning"])
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)
        with self.assertRaises(SystemExit):
            dev.main(["track4-source-trial", "--model", "gpt-6.1-sol", "--agent-version", "4", "--apply"])

    def test_explicit_model_trial_is_the_only_scoped_provisioning_exception(self):
        process, calls = self.process(code=1)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main([
                "track4-model-trial", "--model", "gpt-6.1-sol", "--model-version", "2026-09-29",
                "--capacity", "400", "--apply",
            ]), 1)
        self.assertEqual(calls[0][0][2], "tools.trial_track4_model")
        self.assertEqual(calls[0][0][-1], "--apply")
        self.assertTrue(self.report()[1]["provisioning"])
        self.assertEqual(self.progress.read_bytes(), self.before)
        with self.assertRaises(SystemExit):
            dev.main(["track4", "--apply"])

    def test_sql_probe_forwards_only_allowlisted_questions_to_sql_only_q1_trials(self):
        process, calls = self.process(code=1)
        base = ["track4-source-trial", "--model", "gpt-6.1-sol", "--agent-version", "4"]
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main([
                *base, "--source-variant", "sql-only", "--sql-probe", "order-count", "--apply",
            ]), 1)
        self.assertEqual(calls[0][0][-2:], ["--sql-probe", "order-count"])
        self.assertIn("--apply", calls[0][0])
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        for arguments in (
            ["track4", "--sql-probe", "order-count"],
            [*base, "--source-variant", "graph-only", "--sql-probe", "order-count"],
            [*base, "--source-variant", "sql-only", "--scenario", "Q2", "--sql-probe", "order-count"],
            [*base, "--source-variant", "sql-only", "--sql-probe", "arbitrary-sql"],
        ):
            with self.subTest(arguments=arguments), self.assertRaises(SystemExit):
                dev.main(arguments)

    def test_workspace_query_access_requires_explicit_apply_and_never_accepts_full_demo(self):
        process, calls = self.process()
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["fabric-query-access", "--apply"]), 0)
        self.assertEqual(calls[0][0][2], "tools.provision_fabric_query_access")
        self.assertEqual(calls[0][0][-1], "--apply")
        self.assertTrue(self.report()[1]["provisioning"])
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_workspace_query_access_plan_does_not_forward_apply(self):
        process, calls = self.process()
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["fabric-query-access"]), 0)
        self.assertNotIn("--apply", calls[0][0])
        self.assertFalse(self.report()[1]["provisioning"])

    def test_table_read_grant_flag_is_scoped_to_workspace_access_and_forwarded(self):
        process, calls = self.process()
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["fabric-query-access", "--onelake-tables", "--apply"]), 0)
        self.assertEqual(calls[0][0][-2:], ["--apply", "--onelake-tables"])
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        with self.assertRaises(SystemExit):
            dev.main(["track4", "--onelake-tables"])

    def test_sql_metadata_refresh_is_explicit_and_scoped_to_access_remediation(self):
        process, calls = self.process()
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["fabric-query-access", "--refresh-sql-metadata", "--apply"]), 0)
        self.assertEqual(calls[0][0][-2:], ["--apply", "--refresh-sql-metadata"])
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        with self.assertRaises(SystemExit):
            dev.main(["track4", "--refresh-sql-metadata"])

    def test_sql_security_check_is_read_only_and_scoped_to_access_diagnostics(self):
        process, calls = self.process()
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["fabric-query-access", "--sql-security-check"]), 0)
        self.assertEqual(calls[0][0][-1], "--sql-security-check")
        self.assertNotIn("--apply", calls[0][0])
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        with self.assertRaises(SystemExit):
            dev.main(["track4", "--sql-security-check"])

    def test_workspace_query_access_apply_rejects_plan_only_success_exit(self):
        def process(command, **kwargs):
            json.dump({"status": "planned"}, kwargs["stdout"])
            return subprocess.CompletedProcess(command, 0)

        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["fabric-query-access", "--apply"]), 1)
        self.assertEqual(self.report()[1]["status"], "blocked")
        self.assertFalse(self.report()[1]["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_failure_stops_next_stage_and_preserves_nonzero_result(self):
        process, calls = self.process(code=7, failed="unittest")
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main([]), 1)
        report = self.report()[1]
        self.assertEqual(len(calls), 2)
        self.assertEqual(report["failedStage"], "tests")
        self.assertEqual(report["steps"][-1]["exitCode"], 7)
        self.assertFalse(report["fullDemoVerified"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_success_exit_does_not_mask_incomplete_live_verification(self):
        process, _ = self.process(invalid_verify=True)
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main(["verify"]), 1)
        report = self.report()[1]
        self.assertEqual(report["status"], "blocked")
        self.assertFalse(report["fullDemoVerified"])

    def test_configuration_changes_block_following_stages_without_rewriting_settings(self):
        process, calls = self.process(mutate=lambda: (self.root / ".env").write_text("AZURE_OPENAI_MODEL=changed\n"))
        with patch.object(dev, "runtime", side_effect=lambda env: ("/existing/python", env)), \
                patch.object(dev.subprocess, "run", side_effect=process):
            self.assertEqual(dev.main([]), 1)
        report = self.report()[1]
        self.assertEqual(len(calls), 1)
        self.assertEqual(report["failedStage"], "check")
        self.assertIn("configuration changed", report["error"])
        self.assertEqual((self.root / ".env").read_text(), "AZURE_OPENAI_MODEL=changed\n")

    def test_expired_runtime_or_missing_configuration_blocks_without_signin_or_install(self):
        with patch.object(dev, "runtime", side_effect=ValueError("login_required")), \
                patch.object(dev.subprocess, "run") as process:
            self.assertEqual(dev.main(["verify"]), 1)
        process.assert_not_called()
        self.assertIn("login_required", self.report()[1]["error"])
        self.assertEqual(self.progress.read_bytes(), self.before)

    def test_live_action_does_not_initialize_missing_saved_configuration(self):
        (self.root / ".env").unlink()
        with patch.object(dev, "runtime") as runtime, patch.object(dev.subprocess, "run") as process:
            self.assertEqual(dev.main(["verify"]), 1)
        runtime.assert_not_called()
        process.assert_not_called()
        self.assertIn("saved .env is missing", self.errors.getvalue())
        self.assertFalse((self.root / "outputs").exists())

    def test_runtime_reuses_existing_environment_after_missing_dependencies_without_installing(self):
        candidate = self.root / ".venv/bin/python"
        candidate.parent.mkdir(parents=True)
        candidate.touch()
        with patch.object(dev.shutil, "which", return_value="/existing/az"), \
                patch.object(dev.sql_runtime, "environment", side_effect=lambda env: env), \
                patch.object(dev.subprocess, "run", side_effect=[
                    subprocess.CompletedProcess([], 1, stderr=b"ModuleNotFoundError: msal"),
                    subprocess.CompletedProcess([], 0),
                ]) as process:
            python, environment = dev.runtime({"PATH": os.defpath})
        self.assertEqual(python, str(candidate))
        self.assertEqual(environment, {"PATH": os.defpath})
        for call in process.call_args_list:
            self.assertEqual(call.kwargs["stdin"], subprocess.DEVNULL)
            self.assertEqual(call.args[0][1], "-c")
        self.assertIn("ModuleNotFoundError: msal", self.errors.getvalue())

    def test_plan_and_help_are_read_only_and_an_active_interactive_wizard_blocks_execution(self):
        with patch.object(dev.subprocess, "run") as process:
            self.assertEqual(dev.main(["--plan"]), 0)
            with self.assertRaises(SystemExit) as result:
                dev.main(["--help"])
            self.assertEqual(result.exception.code, 0)
            with dev.Journal(self.root / "wizard/.state").lock():
                self.assertEqual(dev.main(["test"]), 1)
        process.assert_not_called()
        self.assertFalse((self.root / "outputs").exists())
        self.assertEqual(self.progress.read_bytes(), self.before)


if __name__ == "__main__":
    unittest.main()
