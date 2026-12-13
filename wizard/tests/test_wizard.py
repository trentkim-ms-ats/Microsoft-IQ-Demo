import contextlib
import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from tools import check_demo, env_config, setup_demo
from wizard import cli, consent, m365
from wizard.state import Journal

A = "11111111-1111-4111-8111-111111111111"
B = "22222222-2222-4222-8222-222222222222"
SUB = "33333333-3333-4333-8333-333333333333"
BSUB = "44444444-4444-4444-8444-444444444444"
WORKSPACE = "55555555-5555-4555-8555-555555555555"
GROUP = "66666666-6666-4666-8666-666666666666"
CAPACITY = "77777777-7777-4777-8777-777777777777"
CLIENT = "88888888-8888-4888-8888-888888888888"
USER = "99999999-9999-4999-8999-999999999999"


class WizardTests(unittest.TestCase):
    def test_single_tenant_login_automatically_reuses_sessions_without_refresh_question(self):
        values = self.values() | {
            "IQ_DEPLOYMENT_MODE": "single-tenant", "IQ_AZURE_ACCOUNT": "admin@a.example",
            "IQ_M365_ACCOUNT": "admin@a.example",
        }
        self.save_env(values)
        with patch.object(cli, "_yes", return_value=True) as question, \
                patch.object(self.wizard, "module") as module:
            self.wizard.login()
        question.assert_called_once_with("Continue with these saved identities")
        module.assert_called_once_with("tools.run_demo", "login", "all")

    def test_unified_plan_checks_sources_before_any_billable_stage_and_includes_billing_rg_creation(self):
        values = self.values() | {
            "FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE": "unified-kb",
            "FOUNDRY_IQ_ONTOLOGY_SOURCE": "ontology", "FOUNDRY_IQ_WORKIQ_SOURCE": "workiq",
            "FOUNDRY_IQ_WEB_SOURCE": "web",
        }
        plan = setup_demo.plan(self.options, values)
        self.assertEqual(plan["knowledgeTarget"]["mode"], "unified")
        billing_step = next(step for step in plan["steps"] if step["stage"] == "workiq-billing")
        self.assertIn("--create-resource-group", billing_step["command"])
        self.assertIn("FOUNDRY_IQ_WEB_SOURCE", setup_demo.plan(self.options, values | {
            "FOUNDRY_IQ_WEB_SOURCE": "",
        })["missingSettings"])
        with self.assertRaisesRegex(ValueError, "same Fabric/Search/M365"):
            setup_demo.plan(self.options, values | {
                "IQ_FABRIC_TENANT_ID": B, "IQ_FABRIC_ACCOUNT": "fabric@b.example",
                "IQ_FABRIC_AZURE_CONFIG_DIR": str(self.cache / "fabric"),
            })

    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        directory = Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.root = directory / "repo"
        self.root.mkdir()
        self.cache = directory / "cache"
        self.env = self.root / ".env"
        self.stack.enter_context(patch.object(cli, "ROOT", self.root))
        self.stack.enter_context(patch.object(env_config, "DEFAULT_PATH", self.env))
        self.stack.enter_context(patch.dict(os.environ, {"PATH": os.environ.get("PATH", "")}, clear=True))
        self.stack.enter_context(patch.object(cli.sys.stdin, "isatty", return_value=True))
        self.output = self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.journal = Journal(self.root / "wizard/.state")
        self.journal.directory.mkdir(parents=True, mode=0o700)
        self.wizard = cli.Wizard(self.journal, dict(os.environ))
        self.options = SimpleNamespace(
            create_billing_group=None, existing_team_id=None, license_sku=None, usage_location=None,
            register_providers=True, enable_workiq=True, grant_workiq_consent=True,
        )

    def values(self, *, split=False):
        result = {key: "" for key in env_config.CONFIG_KEYS}
        result.update({
            "IQ_AZURE_TENANT_ID": A, "IQ_AZURE_ACCOUNT": "operator@a.example",
            "AZURE_CONFIG_DIR": str(self.cache / "azure"), "AZURE_OPENAI_SUBSCRIPTION": SUB,
            "IQ_M365_TENANT_ID": A, "IQ_M365_ACCOUNT": "publisher@a.example",
            "IQ_M365_ADMIN_ACCOUNT": "admin@a.example",
            "IQ_M365_AZURE_CONFIG_DIR": str(self.cache / "publisher"),
            "IQ_M365_ADMIN_AZURE_CONFIG_DIR": str(self.cache / "admin"),
            "IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR": str(self.cache / "query"),
            "IQ_WORKIQ_ACCOUNT": "query@a.example", "IQ_WORKIQ_USER_OID": USER,
            "IQ_WORKIQ_PROVISIONING_CLIENT_ID": CLIENT,
            "IQ_WORKIQ_BILLING_SUBSCRIPTION_ID": SUB, "IQ_WORKIQ_BILLING_RESOURCE_GROUP": "rg-billing",
            "IQ_WORKIQ_BILLING_REGION": "UnitedStates", "IQ_WORKIQ_MONTHLY_CREDITS": "25",
            "IQ_WORKIQ_BILLING_GROUP_ID": GROUP,
            "FABRIC_WORKSPACE_ID": WORKSPACE, "IQ_KB_MODEL_DEPLOYMENT": "gpt-5.6-sol",
            "FOUNDRY_PROJECT_ENDPOINT": "https://answer.services.ai.azure.com/api/projects/demo",
            "FOUNDRY_PROJECT_RESOURCE_ID": f"/subscriptions/{SUB}/resourceGroups/answer/providers/Microsoft.CognitiveServices/accounts/answer/projects/demo",
        })
        if split:
            result.update({
                "IQ_FABRIC_TENANT_ID": B, "IQ_FABRIC_ACCOUNT": "fabric@b.example",
                "IQ_FABRIC_AZURE_CONFIG_DIR": str(self.cache / "fabric"),
                "IQ_SEARCH_USE_FABRIC_IDENTITY": "true", "IQ_SEARCH_SUBSCRIPTION": BSUB,
                "IQ_KB_MODEL_RESOURCE_GROUP": "rg-planner", "IQ_KB_MODEL_ACCOUNT": "iq-planner",
            })
        return result

    def save_env(self, values):
        env_config.write_env_defaults(values, self.env, environ={})
        self.journal.data["configurationDigest"] = cli._digest()

    def checkpoint(self, step="deploy"):
        self.journal.data.update(nextStep=step, configurationDigest=cli._digest())
        self.journal.save()

    def fake_setup(self, fail=None, exitcode=None):
        calls = []

        def execute(*command):
            calls.append(command)
            directory = Path(command[command.index("--report-dir") + 1])
            directory.mkdir(mode=0o700)
            start = command[command.index("--from-stage") + 1]
            plan = setup_demo.plan(self.options, cli._values())
            steps = [step["stage"] for step in plan["steps"]]
            rows = []
            started = False
            for step in steps:
                started = started or step == start
                rows.append({"stage": step, "status": "not-run" if not started else
                             "blocked" if step == fail else "succeeded"})
                if step == fail:
                    break
            report = {"mode": "live-setup", "fromStage": start,
                      "status": "incomplete" if fail else "succeeded", "steps": rows}
            env_config_fd = os.open(directory / "setup.json", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(env_config_fd, "w") as file:
                json.dump(report, file)
            return exitcode if exitcode is not None else int(bool(fail))
        return execute, calls

    def test_plan_and_status_are_read_only_without_auth_or_state_creation(self):
        self.journal.directory.rmdir()
        with patch.object(cli.subprocess, "run") as process:
            self.assertEqual(cli.main(["--plan"]), 0)
            self.assertEqual(cli.main(["--status"]), 0)
        output = self.output.getvalue()
        headings = [line for line in output.splitlines() if line.startswith("Track ")]
        self.assertEqual(headings, [
            "Track 1 - Fabric IQ", "Track 2 - Work IQ", "Track 3 - Web IQ", "Track 4 - Foundry IQ",
        ])
        for detail in ("Lakehouse", "GraphModel", "Microsoft Search", "web_search",
                       "Work/Fabric/Web Knowledge Sources", "Q1-Q5", "grounded answer synthesis"):
            self.assertIn(detail, output)
        self.assertIn("M365-only mode: --m365", output)
        process.assert_not_called()
        self.assertFalse(self.journal.directory.exists())
        self.assertFalse(self.env.exists())

    def test_native_plan_can_prepare_missing_project_without_any_cloud_write(self):
        values = self.values() | {"FOUNDRY_PROJECT_ENDPOINT": "", "FOUNDRY_PROJECT_RESOURCE_ID": ""}
        with patch.object(cli.subprocess, "run") as process:
            plan = setup_demo.plan(self.options, values)
        self.assertNotIn("FOUNDRY_PROJECT_ENDPOINT", plan["missingSettings"])
        self.assertNotIn("FOUNDRY_PROJECT_RESOURCE_ID", plan["missingSettings"])
        self.assertEqual(plan["track4Agent"]["projectCreation"], "approved-if-absent")
        self.assertEqual(plan["track4Agent"]["mode"], "prompt-agent-with-native-kb-mcp")
        self.assertFalse(plan["track4Agent"]["newHosting"])
        stages = [step["stage"] for step in plan["steps"]]
        self.assertLess(stages.index("knowledge"), stages.index("track4-agent"))
        self.assertLess(stages.index("track4-agent"), stages.index("verify"))
        process.assert_not_called()

    def test_m365_only_mode_saves_private_actual_result_without_advancing_full_wizard(self):
        self.save_env(self.values())
        self.checkpoint()
        before = self.journal.path.read_bytes()
        with patch.object(cli.Wizard, "preflight"), \
                patch.object(m365, "run", return_value={"status": "incomplete", "fullDemoVerified": False}) as prepare, \
                patch.object(cli.Wizard, "run") as full:
            self.assertEqual(cli.main(["--m365"]), 1)
        full.assert_not_called()
        prepare.assert_called_once()
        self.assertEqual(self.journal.path.read_bytes(), before)
        reports = list(self.journal.directory.glob("m365-*.json"))
        self.assertEqual(len(reports), 1)
        self.assertEqual(stat.S_IMODE(reports[0].stat().st_mode), 0o600)
        self.assertEqual(json.loads(reports[0].read_text())["status"], "incomplete")

    def test_korean_plan_translates_every_section_without_auth_configuration_or_state_io(self):
        self.journal.directory.rmdir()
        with patch.object(cli.subprocess, "run") as process, patch.object(cli, "_values") as values, \
                patch.object(Journal, "load") as load, patch.object(Journal, "save") as save:
            self.assertEqual(cli.main(["--plan", "--lang", "ko"]), 0)
        output = self.output.getvalue()
        self.assertEqual([line for line in output.splitlines() if line.startswith("트랙 ")], [
            "트랙 1 - Fabric IQ", "트랙 2 - Work IQ", "트랙 3 - Web IQ", "트랙 4 - Foundry IQ",
        ])
        for detail in ("저장된 관리자", "관리자 사전 준비", "구성:", "검증:",
                       "Work/Fabric/Web", "MFA", "조건부 액세스", "클라우드 변경",
                       "DelegatedPermissionGrant.ReadWrite.All", "http://localhost"):
            self.assertIn(detail, output)
        for untranslated in ("Manual administrator prerequisite", "Four-track setup and verification scope",
                             "M365-only mode", "No files, logins or cloud changes"):
            self.assertNotIn(untranslated, output)
        process.assert_not_called()
        values.assert_not_called()
        load.assert_not_called()
        save.assert_not_called()
        self.assertFalse(self.journal.directory.exists())
        self.assertFalse(self.env.exists())

    def test_explicit_english_plan_preserves_the_default_output(self):
        with contextlib.redirect_stdout(io.StringIO()) as default:
            self.assertEqual(cli.main(["--plan"]), 0)
        with contextlib.redirect_stdout(io.StringIO()) as english:
            self.assertEqual(cli.main(["--plan", "--lang", "en"]), 0)
        self.assertEqual(default.getvalue(), english.getvalue())

    def test_plan_language_rejects_unknown_languages_and_nonplan_modes(self):
        with patch.object(cli.Wizard, "run") as run, patch.object(m365, "run") as m365_run:
            for arguments in (["--plan", "--lang", "fr"], ["--lang", "ko"],
                              ["--status", "--lang", "ko"], ["--resume", "--lang", "ko"],
                              ["--m365", "--lang", "ko"]):
                with self.subTest(arguments=arguments), self.assertRaises(SystemExit) as error:
                    cli.main(arguments)
                self.assertEqual(error.exception.code, 2)
        run.assert_not_called()
        m365_run.assert_not_called()

    def test_wizard_enables_automatic_admin_signin_for_children_and_billing_review_only_in_process(self):
        values = self.values()
        self.save_env(values)
        original_env = dict(os.environ)
        before = self.env.read_bytes()
        flag = cli.workiq_auth.WIZARD_ADMIN_SIGNIN
        with patch.object(cli.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as process:
            self.wizard.module("tools.setup_demo", "--help")
        child_env = process.call_args.kwargs["env"]
        self.assertEqual(child_env, original_env | {flag: "1", cli.browser_auth.WIZARD_USER_SIGNIN: "1"})
        self.assertFalse(env_config.CONFIG_KEYS.intersection(child_env))

        def inspect(*args, **kwargs):
            self.assertEqual(os.environ.get(flag), "1")
            return self.existing_review()

        with patch.object(cli.billing, "review_existing", side_effect=inspect), \
                patch("builtins.input", return_value=CAPACITY), \
                patch.object(cli, "_save_settings"):
            self.wizard.existing_billing(values)
        self.assertEqual(os.environ, original_env)
        self.assertEqual(self.env.read_bytes(), before)
        self.assertNotIn(flag, env_config.CONFIG_KEYS)
        self.assertNotIn(cli.browser_auth.WIZARD_USER_SIGNIN, env_config.CONFIG_KEYS)

    def test_noninteractive_and_process_overrides_are_rejected_before_writes(self):
        self.journal.directory.rmdir()
        with patch.object(cli.sys.stdin, "isatty", return_value=False), patch.object(cli.subprocess, "run") as process:
            self.assertEqual(cli.main([]), 1)
            process.assert_not_called()
        with patch.dict(os.environ, {"IQ_AZURE_ACCOUNT": ""}):
            self.assertEqual(cli.main([]), 1)
        self.assertFalse(self.journal.directory.exists())

    def test_fresh_flow_initializes_with_login_and_requires_full_live_receipt(self):
        initialize = Mock(side_effect=lambda *args: self.save_env(self.values()))
        execute, commands = self.fake_setup()
        with patch.object(cli.Wizard, "preflight"), patch.object(cli.Wizard, "module", initialize), \
                patch.object(cli.Wizard, "topology"), patch.object(cli.Wizard, "workspace"), \
                patch.object(cli.Wizard, "workiq"), patch.object(cli.Wizard, "providers"), \
                patch.object(cli.Wizard, "options", return_value=self.options), \
                patch.object(cli.Wizard, "_run", side_effect=execute), \
                patch("builtins.input", side_effect=["new-demo", "admin@a.example", "query@a.example", "DEPLOY", A, A]):
            self.assertEqual(cli.main([]), 0)
        initialize.assert_called_once_with(
            "tools.demo_environment", "init", "--login", "--single-tenant", "--name", "new-demo",
            "--admin-upn", "admin@a.example", "--query-upn", "query@a.example",
        )
        self.assertIn("--grant-workiq-consent", commands[0])
        self.assertIn("--enable-workiq", commands[0])
        self.assertIn("--prepare-m365", commands[0])
        self.assertTrue(self.journal.load())
        self.assertEqual(self.journal.data["nextStep"], "done")
        self.assertEqual(self.journal.data["status"], "succeeded")
        self.assertEqual(stat.S_IMODE(self.journal.path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.journal.directory.stat().st_mode), 0o700)

    def test_activation_and_native_consent_are_allowed_without_questions_and_displayed_before_deploy(self):
        self.save_env(self.values())
        self.checkpoint()
        execute, commands = self.fake_setup()
        with patch.object(cli.Wizard, "preflight"), \
                patch.object(cli.Wizard, "_run", side_effect=execute), \
                patch("builtins.input", side_effect=["", "", "", "", ""]) as prompt:
            self.assertEqual(cli.main(["--resume"]), 0)
        self.assertIn("--enable-workiq", commands[0])
        self.assertIn("--grant-workiq-consent", commands[0])
        questions = [entry.args[0] for entry in prompt.call_args_list]
        self.assertFalse(any("Explicitly allow missing Work IQ Preview activation" in question for question in questions))
        self.assertFalse(any("native Work IQ admin/query-user consent" in question for question in questions))
        self.assertTrue(any("Enter to approve" in question and "[DEPLOY]" in question for question in questions))
        output = self.output.getvalue()
        self.assertIn("Native Work IQ consent automatically allowed", output)
        self.assertIn("WorkIQAgent.Ask: tenant-wide admin consent", output)
        self.assertIn("access_as_user: consent for the pinned query user only", output)
        self.assertIn("No consent has been granted by this notice", output)

    def test_failure_resumes_actual_service_stage_not_entire_wizard(self):
        self.save_env(self.values(split=True))
        self.checkpoint()
        blocked, first = self.fake_setup("search")
        with patch.object(cli.Wizard, "preflight"), patch.object(cli.Wizard, "options", return_value=self.options), \
                patch.object(cli.Wizard, "_run", side_effect=blocked), \
                patch("builtins.input", side_effect=["DEPLOY", A, A, B]):
            self.assertEqual(cli.main(["--resume"]), 1)
        self.journal.load()
        self.assertEqual(self.journal.data["resumeFrom"], "search")
        self.assertEqual(self.journal.data["nextStep"], "deploy")
        self.assertEqual(self.journal.data["status"], "blocked")
        completed, second = self.fake_setup()
        with patch.object(cli.Wizard, "preflight"), patch.object(cli.Wizard, "options", return_value=self.options), \
                patch.object(cli.Wizard, "login") as login, patch.object(cli.Wizard, "_run", side_effect=completed), \
                patch("builtins.input", side_effect=["DEPLOY", "", "", ""]):
            self.assertEqual(cli.main(["--resume"]), 0)
        login.assert_not_called()
        self.assertEqual(second[0][second[0].index("--from-stage") + 1], "search")
        self.assertIn("--confirm-search-tenant", first[0])
        for role, tenant in (("azure", A), ("m365", A), ("search", B)):
            self.assertEqual(second[0][second[0].index("--confirm-" + role + "-tenant") + 1], tenant)

    def test_explicit_consent_recovery_preserves_receipt_and_resumes_failed_service(self):
        self.save_env(self.values())
        self.checkpoint()
        blocked, _ = self.fake_setup("workiq-user")
        directory = self.journal.directory / ("setup-" + "c" * 32)
        blocked("python", "--report-dir", str(directory), "--from-stage", "azure-providers")
        receipt = directory / "setup.json"
        self.journal.data.update(report=str(receipt.relative_to(self.root)), resumeFrom="workiq-user")
        self.journal.save()
        before = receipt.read_bytes()
        execute, commands = self.fake_setup()
        with patch.object(cli.Wizard, "preflight"), \
                patch.object(cli.Wizard, "options", return_value=self.options) as options, \
                patch.object(consent, "prepare", return_value={"status": "ready"}) as prepare, \
                patch.object(cli.Wizard, "_run", side_effect=execute), \
                patch("builtins.input", side_effect=["DEPLOY", A, A]):
            self.assertEqual(cli.main(["--resume", "--review-consent"]), 0)
        options.assert_called_once()
        self.assertEqual(prepare.call_args.args, (self.values(),))
        self.assertTrue(prepare.call_args.kwargs["apply"])
        self.assertTrue(prepare.call_args.kwargs["grant_native"])
        self.assertFalse(prepare.call_args.kwargs["assign_license"])
        self.assertEqual(commands[0][commands[0].index("--from-stage") + 1], "workiq-user")
        self.assertEqual(receipt.read_bytes(), before)

    def test_failed_consent_does_not_replace_report_or_advance_progress(self):
        self.save_env(self.values())
        self.journal.data.update(report="wizard/.state/setup-" + "d" * 32 + "/setup.json", resumeFrom="workiq-user")
        self.checkpoint()
        report = self.journal.data["report"]
        with patch.object(cli.Wizard, "preflight"), \
                patch.object(cli.Wizard, "options", return_value=self.options), \
                patch.object(consent, "prepare", side_effect=ValueError("Consent denied")), \
                patch.object(cli.Wizard, "_run") as execute:
            self.assertEqual(cli.main(["--resume", "--review-consent"]), 1)
        execute.assert_not_called()
        self.journal.load()
        self.assertEqual(self.journal.data["report"], report)
        self.assertEqual(self.journal.data["resumeFrom"], "workiq-user")
        self.assertEqual(self.journal.data["nextStep"], "deploy")

    def test_consent_approval_rejects_configuration_changed_during_prompt(self):
        self.save_env(self.values())

        def prepare(values, **kwargs):
            env_config.write_env_defaults({"IQ_SEARCH_NAME": "changed"}, self.env, environ={}, fill_empty=True)
            kwargs["prompt"]("Type CONSENT " + CLIENT)

        with patch.object(self.wizard, "options", return_value=self.options), \
                patch.object(consent, "prepare", side_effect=prepare), \
                patch("builtins.input", return_value="CONSENT " + CLIENT), \
                self.assertRaisesRegex(ValueError, "changed during consent"):
            self.wizard.review_consent()

    def test_zero_exit_with_incomplete_verification_does_not_complete(self):
        self.save_env(self.values())
        self.checkpoint()
        execute, _ = self.fake_setup("verify", exitcode=0)
        with patch.object(cli.Wizard, "preflight"), patch.object(cli.Wizard, "options", return_value=self.options), \
                patch.object(cli.Wizard, "_run", side_effect=execute), \
                patch("builtins.input", side_effect=["DEPLOY", A, A]):
            self.assertEqual(cli.main(["--resume"]), 1)
        self.journal.load()
        self.assertEqual(self.journal.data["resumeFrom"], "verify")
        self.assertNotEqual(self.journal.data["status"], "succeeded")

    def test_abrupt_interruption_recovers_receipt_before_selecting_resume_stage(self):
        self.save_env(self.values())
        self.checkpoint()
        previous, _ = self.fake_setup("workiq-billing")
        directory = self.journal.directory / ("setup-" + "a" * 32)
        previous("python", "--report-dir", str(directory), "--from-stage", "azure-providers")
        self.journal.data["report"] = str((directory / "setup.json").relative_to(self.root))
        self.journal.save()
        execute, resumed = self.fake_setup()
        with patch.object(cli.Wizard, "preflight"), patch.object(cli.Wizard, "options", return_value=self.options), \
                patch.object(cli.Wizard, "_run", side_effect=execute), \
                patch("builtins.input", side_effect=["DEPLOY", A, A]):
            self.assertEqual(cli.main(["--resume"]), 0)
        self.assertEqual(resumed[0][resumed[0].index("--from-stage") + 1], "workiq-billing")

    def test_saved_success_is_historical_and_does_not_run_queries_again(self):
        self.save_env(self.values())
        self.journal.data.update(nextStep="done", status="succeeded")
        self.checkpoint("done")
        with patch.object(cli.subprocess, "run") as process:
            self.assertEqual(cli.main(["--resume"]), 0)
        process.assert_not_called()
        self.assertIn("historical", self.output.getvalue())

    def test_changed_configuration_cannot_be_accepted_by_cancelling_review(self):
        self.save_env(self.values())
        self.checkpoint()
        before = self.journal.path.read_bytes()
        env_config.write_env_defaults({"IQ_SEARCH_NAME": "changed-search"}, self.env, environ={}, fill_empty=True)
        for answer in ("", "q"):
            with self.subTest(answer=answer), patch("builtins.input", return_value=answer):
                self.assertEqual(cli.main(["--resume"]), 130)
            self.assertEqual(self.journal.path.read_bytes(), before)
        with patch("builtins.input", return_value="REVIEW"), patch.object(cli.Wizard, "preflight"), \
                patch.object(cli.Wizard, "login", side_effect=cli.Paused("stop")):
            self.assertEqual(cli.main(["--resume"]), 130)
        self.journal.load()
        self.assertEqual(self.journal.data["nextStep"], "login")
        self.assertIsNone(self.journal.data["report"])
        self.assertEqual(self.journal.data["resumeFrom"], "azure-providers")

    def test_invalid_or_unrequested_progress_is_preserved(self):
        self.journal.path.write_text('{"version":99}\n')
        before = self.journal.path.read_bytes()
        self.assertEqual(cli.main(["--resume"]), 1)
        self.assertEqual(self.journal.path.read_bytes(), before)
        self.journal.save()
        before = self.journal.path.read_bytes()
        self.assertEqual(cli.main([]), 1)
        self.assertEqual(self.journal.path.read_bytes(), before)

    def test_deployment_cancellation_and_wrong_tenant_do_not_launch_setup(self):
        self.save_env(self.values())
        self.checkpoint()
        with patch.object(self.wizard, "options", return_value=self.options), \
                patch.object(self.wizard, "_run") as execute:
            for answers in (["no"], ["q"], ["DEPLOY", B], ["", B], ["", "", "q"]):
                with patch("builtins.input", side_effect=answers), self.assertRaises(cli.Paused):
                    self.wizard.deploy()
        execute.assert_not_called()
        self.assertIsNone(self.journal.data["report"])

    def test_tenant_confirmations_show_saved_defaults_and_accept_enter(self):
        for split in (False, True):
            targets = [("azure", A), ("m365", A)] + ([("search", B)] if split else [])
            with self.subTest(split=split), patch("builtins.input", return_value="") as prompt:
                confirmations = self.wizard.confirmations(self.values(split=split))
                self.assertEqual(
                    confirmations,
                    [argument for role, tenant in targets for argument in ("--confirm-" + role + "-tenant", tenant)],
                )
                self.assertEqual(prompt.call_count, len(targets))
                for question, (role, tenant) in zip(prompt.call_args_list, targets):
                    self.assertIn(role + " tenant UUID", question.args[0])
                    self.assertIn("Enter to keep", question.args[0])
                    self.assertIn("[" + tenant + "]", question.args[0])

    def test_enter_cannot_approve_configuration_changed_during_tenant_review(self):
        values = self.values(split=True)
        self.save_env(values)
        for stage, approval in (("providers", "yes"), ("deploy", "")):
            with self.subTest(stage=stage), \
                    patch.object(cli, "_values", side_effect=[values, values | {"IQ_FABRIC_TENANT_ID": A}]), \
                    patch.object(cli.setup_demo, "azure_prerequisites", return_value={"status": "blocked"}), \
                    patch.object(self.wizard, "options", return_value=self.options), \
                    patch.object(self.wizard, "module") as module, \
                    patch.object(self.wizard, "_run") as execute, \
                    patch("builtins.input", side_effect=[approval, "", "", ""]), \
                    self.assertRaisesRegex(ValueError, "Configuration changed"):
                getattr(self.wizard, stage)()
            module.assert_not_called()
            execute.assert_not_called()
            self.assertIsNone(self.journal.data["report"])

    def test_macos_openssl_is_discovered_before_runtime_probes_and_passed_to_setup(self):
        self.save_env(self.values())
        before = self.env.read_bytes()
        original = dict(os.environ)
        prefix = self.root.parent / "Homebrew OpenSSL"
        directory = prefix / "lib"
        directory.mkdir(parents=True)
        for name in ("libssl.3.dylib", "libcrypto.3.dylib"):
            (directory / name).touch()
        ready = SimpleNamespace(returncode=0)
        with patch.object(cli.sys, "platform", "darwin"), \
                patch.object(cli.shutil, "which", side_effect=lambda name, **kwargs: "/tools/" + name), \
                patch.object(cli.subprocess, "run", side_effect=[
                    SimpleNamespace(returncode=0, stdout=str(prefix) + "\n"), ready, ready, ready,
                ]) as process:
            self.wizard.preflight()
            self.wizard.module("tools.setup_demo", "--help")
        discovery, probe, check, setup = process.call_args_list
        self.assertEqual(discovery.args[0], ["/tools/brew", "--prefix", "openssl@3"])
        self.assertNotIn("DYLD_LIBRARY_PATH", discovery.kwargs["env"])
        self.assertEqual(probe.args[0][1], "-c")
        self.assertEqual(check.args[0][1:], ("-m", "tools.run_demo", "check"))
        self.assertEqual(setup.args[0][1:], ("-m", "tools.setup_demo", "--help"))
        for invocation in (probe, check, setup):
            self.assertEqual(invocation.kwargs["env"], original | {
                cli.workiq_auth.WIZARD_ADMIN_SIGNIN: "1", cli.browser_auth.WIZARD_USER_SIGNIN: "1",
                "DYLD_LIBRARY_PATH": str(directory),
            })
        self.assertEqual(dict(os.environ), original)
        self.assertEqual(self.env.read_bytes(), before)
        self.assertIn(str(directory), self.output.getvalue())

    def test_openssl_discovery_preserves_explicit_paths_and_skips_other_platforms(self):
        for platform, path in (("darwin", "/custom/lib:/another/lib"), ("linux", None)):
            with self.subTest(platform=platform):
                original = dict(os.environ)
                if path:
                    original["DYLD_LIBRARY_PATH"] = path
                wizard = cli.Wizard(self.journal, original)
                before = dict(wizard.original)
                with patch.object(cli.sys, "platform", platform), \
                        patch.object(cli.shutil, "which") as which, \
                        patch.object(cli.subprocess, "run") as process:
                    wizard._configure_sql_runtime()
                which.assert_not_called()
                process.assert_not_called()
                self.assertEqual(wizard.original, before)

    def test_macos_without_homebrew_preserves_existing_library_search_and_explains_it(self):
        before = dict(self.wizard.original)
        with patch.object(cli.sys, "platform", "darwin"), \
                patch.object(cli.shutil, "which", return_value=None), \
                patch.object(cli.subprocess, "run") as process:
            self.wizard._configure_sql_runtime()
        process.assert_not_called()
        self.assertEqual(self.wizard.original, before)
        self.assertIn("Homebrew was not found", self.output.getvalue())
        self.assertIn("docs/SETUP.md", self.output.getvalue())

    def test_failed_or_incomplete_openssl_discovery_stops_before_runtime_and_setup(self):
        prefix = self.root.parent / "incomplete-openssl"
        (prefix / "lib").mkdir(parents=True)
        (prefix / "lib/libssl.3.dylib").touch()
        cases = (
            (SimpleNamespace(returncode=1), "could not locate openssl@3"),
            (cli.subprocess.TimeoutExpired("brew", 15), "discovery timed out"),
            (SimpleNamespace(returncode=0, stdout=str(prefix)), "both libssl.3.dylib and libcrypto.3.dylib"),
            (SimpleNamespace(returncode=0, stdout="relative-prefix"), "absolute library directory"),
        )
        before = dict(self.wizard.original)
        for result, message in cases:
            with self.subTest(message=message), \
                    patch.object(cli.sys, "platform", "darwin"), \
                    patch.object(cli.shutil, "which", side_effect=lambda name, **kwargs: "/tools/" + name), \
                    patch.object(cli.subprocess, "run", side_effect=[result]) as process, \
                    patch.object(self.wizard, "_run") as execute, \
                    self.assertRaisesRegex(ValueError, message):
                self.wizard.preflight()
            execute.assert_not_called()
            process.assert_called_once()
            self.assertEqual(self.wizard.original, before)

    def test_missing_dependencies_install_only_into_approved_private_runtime(self):
        with patch.object(cli.sys, "platform", "linux"), \
                patch.object(cli.shutil, "which", return_value="/usr/local/bin/az"), \
                patch.object(cli.subprocess, "run", return_value=SimpleNamespace(returncode=1)), \
                patch.object(self.wizard, "_run", return_value=0) as execute, \
                patch.object(self.wizard, "module") as module, patch("builtins.input", return_value="yes"):
            self.wizard.preflight()
        runtime = str(self.journal.directory / "runtime/bin/python")
        self.assertEqual(execute.call_args_list[1], call(runtime, "-m", "pip", "install", "-r",
                                                       str(self.root / "requirements.txt")))
        module.assert_called_once_with("tools.run_demo", "check")
        with patch.object(cli.sys, "platform", "linux"), \
                patch.object(cli.shutil, "which", return_value="/usr/local/bin/az"), \
                patch.object(cli.subprocess, "run", return_value=SimpleNamespace(returncode=1)), \
                patch.object(self.wizard, "_run") as execute, patch("builtins.input", return_value="no"), \
                self.assertRaises(cli.Paused):
            self.wizard.preflight()
        execute.assert_not_called()

    def test_workspace_creation_is_explicit_and_saved_without_changing_other_values(self):
        values = self.values()
        values["FABRIC_WORKSPACE_ID"] = ""
        self.save_env(values)
        selected = {"id": WORKSPACE, "capacityId": CAPACITY, "type": "Workspace", "displayName": "Demo"}
        identity = SimpleNamespace(tenant=A, token=Mock(return_value="private-token"))
        with patch.object(cli.auth, "require_fabric_identity", return_value=identity), \
                patch.object(cli, "_fabric_list", side_effect=[[], [
                    {"id": CAPACITY, "state": "Active", "sku": "F64", "region": "West US 3"},
                ]]), patch.object(cli.live_demo, "_json_request", side_effect=[{"id": WORKSPACE}, selected]) as request, \
                patch("builtins.input", side_effect=["1", "1", "Demo", "yes", "yes"]):
            self.wizard.workspace()
        self.assertEqual(request.call_args_list[0].kwargs["body"], {"displayName": "Demo", "capacityId": CAPACITY})
        self.assertEqual(request.call_args_list[0].kwargs["method"], "POST")
        self.assertEqual(cli._values(), values | {"FABRIC_WORKSPACE_ID": WORKSPACE})
        self.assertIsNone(self.journal.data["workspaceRequest"])

    def fabric_values(self):
        return self.values() | {
            "IQ_DEPLOYMENT_MODE": "single-tenant", "IQ_AZURE_ACCOUNT": "admin@a.example",
            "IQ_M365_ACCOUNT": "admin@a.example",
            "IQ_M365_AZURE_CONFIG_DIR": str(self.cache / "azure"),
            "IQ_M365_ADMIN_AZURE_CONFIG_DIR": str(self.cache / "azure"),
            "FABRIC_WORKSPACE_ID": "", "IQ_FABRIC_SUBSCRIPTION": SUB,
            "IQ_FABRIC_RESOURCE_GROUP": "rg-demo-fabric", "IQ_FABRIC_CAPACITY_NAME": "iqdemofabric",
            "IQ_FABRIC_LOCATION": "eastus", "IQ_FABRIC_WORKSPACE_NAME": "IQ Demo",
        }

    def test_f2_target_selection_saves_admin_subscription_region_and_names_without_cloud_writes(self):
        values = self.fabric_values()
        self.save_env(values)
        identity = Mock(tenant=A, account="admin@a.example")
        subscriptions = {
            SUB: {"displayName": "A model subscription"}, BSUB: {"displayName": "A Fabric subscription"},
        }
        with patch.object(cli.auth, "require_separate_identity", return_value=identity), \
                patch.object(cli.demo_environment, "enabled_subscriptions", return_value=subscriptions), \
                patch.object(cli.live_demo, "_json_request") as request, patch.object(self.wizard, "module") as module, \
                patch("builtins.input", side_effect=["2", "rg-new-fabric", "iqnewfabric", "centralus", "New IQ Demo", "yes"]):
            self.wizard.workspace()
        identity.verify_cli.assert_called_once_with(BSUB)
        request.assert_not_called()
        module.assert_not_called()
        selected = values | {
            "IQ_FABRIC_SUBSCRIPTION": BSUB, "IQ_FABRIC_RESOURCE_GROUP": "rg-new-fabric",
            "IQ_FABRIC_CAPACITY_NAME": "iqnewfabric", "IQ_FABRIC_LOCATION": "centralus",
            "IQ_FABRIC_WORKSPACE_NAME": "New IQ Demo",
        }
        self.assertEqual(cli._values(), selected)
        self.assertIn("A Fabric subscription", self.output.getvalue())
        self.assertIn("No cloud write occurs", self.output.getvalue())
        execute, commands = self.fake_setup()
        with patch.object(self.wizard, "options", return_value=self.options), \
                patch.object(self.wizard, "_run", side_effect=execute), \
                patch("builtins.input", side_effect=["DEPLOY", A, A]):
            self.wizard.deploy()
        self.assertIn("--apply", commands[0])
        self.assertIn("--register-providers", commands[0])
        receipt = json.loads((self.root / self.journal.data["report"]).read_text())
        stages = [row["stage"] for row in receipt["steps"]]
        self.assertLess(stages.index("m365-session"), stages.index("fabric-capacity"))
        self.assertLess(stages.index("fabric-capacity"), stages.index("fabric"))
        self.assertIn('"location": "centralus"', self.output.getvalue())

    def test_f2_target_declined_or_changed_during_review_is_not_saved(self):
        values = self.fabric_values()
        self.save_env(values)
        before = self.env.read_bytes()
        identity = Mock()
        with patch.object(cli.auth, "require_separate_identity", return_value=identity), \
                patch.object(cli.demo_environment, "enabled_subscriptions", return_value={SUB: {"displayName": "A"}}), \
                patch("builtins.input", side_effect=["1", "", "", "", "", "no"]), \
                self.assertRaises(cli.Paused):
            self.wizard.workspace()
        self.assertEqual(self.env.read_bytes(), before)
        answers = iter(["1", "", "", "", ""])

        def answer(label):
            if label.startswith("Save/review"):
                env_config.write_env_defaults({"IQ_SEARCH_NAME": "external-change"}, environ={}, fill_empty=True)
                return "yes"
            return next(answers)

        with patch.object(cli.auth, "require_separate_identity", return_value=identity), \
                patch.object(cli.demo_environment, "enabled_subscriptions", return_value={SUB: {"displayName": "A"}}), \
                patch("builtins.input", side_effect=answer), self.assertRaisesRegex(ValueError, "changed"):
            self.wizard.workspace()
        self.assertEqual(cli._values()["IQ_FABRIC_CAPACITY_NAME"], values["IQ_FABRIC_CAPACITY_NAME"])

    def test_f2_target_pins_pending_or_created_resources_without_reselecting_or_losing_displayed_ids(self):
        for pin in ("IQ_FABRIC_CAPACITY_ID", cli.provision_fabric_capacity.PENDING, "report"):
            values = self.fabric_values()
            self.journal.data["report"] = None
            if pin == "report":
                self.journal.data["report"] = "wizard/.state/setup-" + "a" * 32 + "/setup.json"
            else:
                values[pin] = CAPACITY
            env_config.write_env_defaults(values, environ={}, replace_existing=cli._values())
            with self.subTest(pin=pin), \
                    patch.object(cli.demo_environment, "enabled_subscriptions") as subscriptions, \
                    patch("builtins.input", return_value="yes"):
                self.wizard.workspace()
            subscriptions.assert_not_called()
            self.assertEqual(cli._values(), values)
        self.assertIn(CAPACITY, self.output.getvalue())

    def test_f2_rejects_no_subscription_or_wrong_admin_context_before_saving(self):
        self.save_env(self.fabric_values())
        before = self.env.read_bytes()
        identity = Mock()
        with patch.object(cli.auth, "require_separate_identity", return_value=identity), \
                patch.object(cli.demo_environment, "enabled_subscriptions", return_value={}), \
                self.assertRaisesRegex(ValueError, "No enabled"):
            self.wizard.workspace()
        identity.verify_cli.side_effect = ValueError("wrong tenant")
        with patch.object(cli.auth, "require_separate_identity", return_value=identity), \
                patch.object(cli.demo_environment, "enabled_subscriptions", return_value={SUB: {"displayName": "A"}}), \
                patch("builtins.input", return_value="1"), self.assertRaisesRegex(ValueError, "wrong tenant"):
            self.wizard.workspace()
        self.assertEqual(self.env.read_bytes(), before)

    def test_ambiguous_workspace_creation_is_not_repeated_on_resume(self):
        values = self.values()
        values["FABRIC_WORKSPACE_ID"] = ""
        self.save_env(values)
        identity = SimpleNamespace(tenant=A, token=Mock(return_value="private-token"))
        capacity = {"id": CAPACITY, "state": "Active"}
        with patch.object(cli.auth, "require_fabric_identity", return_value=identity), \
                patch.object(cli, "_fabric_list", side_effect=[[], [capacity]]), \
                patch.object(cli.live_demo, "_json_request", side_effect=cli.live_demo.LiveServiceError("timeout")), \
                patch("builtins.input", side_effect=["1", "1", "Demo", "yes"]), \
                self.assertRaises(cli.live_demo.LiveServiceError):
            self.wizard.workspace()
        self.journal.load()
        self.assertEqual(self.journal.data["workspaceRequest"]["capacityId"], CAPACITY)
        self.assertFalse(cli._values()["FABRIC_WORKSPACE_ID"])
        selected = {"id": WORKSPACE, "capacityId": CAPACITY, "type": "Workspace", "displayName": "Demo"}
        unrelated = selected | {"displayName": "Unrelated", "id": USER}
        with patch.object(cli.auth, "require_fabric_identity", return_value=identity), \
                patch.object(cli, "_fabric_list", return_value=[selected, unrelated]), \
                patch.object(cli.live_demo, "_json_request") as request, \
                patch("builtins.input", side_effect=["1", "yes"]):
            self.wizard.workspace()
        request.assert_not_called()
        self.assertEqual(cli._values()["FABRIC_WORKSPACE_ID"], WORKSPACE)

    def test_no_capacity_or_unconfirmed_pending_workspace_blocks_without_post(self):
        values = self.values()
        values["FABRIC_WORKSPACE_ID"] = ""
        self.save_env(values)
        identity = SimpleNamespace(tenant=A, token=Mock(return_value="private-token"))
        with patch.object(cli.auth, "require_fabric_identity", return_value=identity), \
                patch.object(cli, "_fabric_list", return_value=[]), \
                patch.object(cli.live_demo, "_json_request") as request:
            with patch("builtins.input", return_value="1"), self.assertRaisesRegex(ValueError, "No accessible active"):
                self.wizard.workspace()
            self.journal.data["workspaceRequest"] = {"tenant": A, "displayName": "Pending", "capacityId": CAPACITY}
            with self.assertRaisesRegex(ValueError, "unconfirmed"):
                self.wizard.workspace()
        request.assert_not_called()

    def test_workspace_save_rejects_configuration_changed_during_prompt(self):
        values = self.values()
        values["FABRIC_WORKSPACE_ID"] = ""
        self.save_env(values)
        item = {"id": WORKSPACE, "type": "Workspace", "capacityId": CAPACITY}

        def answer(label):
            if label.startswith("Save"):
                env_config.write_env_defaults({"IQ_SEARCH_NAME": "other"}, self.env, environ={}, fill_empty=True)
                return "yes"
            return "1"
        with patch.object(cli.auth, "require_fabric_identity", return_value=SimpleNamespace(tenant=A, token=Mock())), \
                patch.object(cli, "_fabric_list", return_value=[item]), patch("builtins.input", side_effect=answer), \
                self.assertRaises(env_config.EnvConfigError):
            self.wizard.workspace()
        self.assertFalse(cli._values()["FABRIC_WORKSPACE_ID"])

    def test_provider_registration_requires_reviewed_tenant_confirmations(self):
        self.save_env(self.values(split=True))
        with patch.object(cli.setup_demo, "azure_prerequisites", return_value={"status": "blocked"}), \
                patch.object(self.wizard, "module") as module, \
                patch("builtins.input", side_effect=["yes", "", "", ""]):
            self.wizard.providers()
        module.assert_called_once_with(
            "tools.setup_demo", "--azure-prereqs", "--apply", "--register-providers",
            "--confirm-azure-tenant", A, "--confirm-m365-tenant", A, "--confirm-search-tenant", B,
        )
        with patch.object(cli.setup_demo, "azure_prerequisites", return_value={"status": "blocked"}), \
                patch.object(self.wizard, "module") as module, patch("builtins.input", return_value="no"), \
                self.assertRaises(cli.Paused):
            self.wizard.providers()
        module.assert_not_called()

    def test_new_split_topology_changes_only_b_search_and_planning_inputs(self):
        values = self.values(split=True)
        values.update(IQ_SEARCH_USE_FABRIC_IDENTITY="", IQ_SEARCH_SUBSCRIPTION="",
                      IQ_KB_MODEL_RESOURCE_GROUP="rg-a-web", IQ_KB_MODEL_ACCOUNT="iq-a-web")
        self.save_env(values)
        fabric = SimpleNamespace(tenant=B)
        search = SimpleNamespace(tenant=B, verify_cli=Mock())
        with patch.object(cli.auth, "require_fabric_identity", return_value=fabric), \
                patch.object(cli.auth, "require_search_identity", return_value=search), \
                patch.object(cli.auth, "require_separate_identity"), patch.object(cli.auth, "ontology_identity"), \
                patch.object(cli.demo_environment, "_select_search_subscription", return_value=BSUB), \
                patch("builtins.input", side_effect=["yes", "rg-b-planner", "iq-b-planner"]):
            self.wizard.topology()
        self.assertEqual(cli._values(), values | {
            "IQ_SEARCH_USE_FABRIC_IDENTITY": "true", "IQ_SEARCH_SUBSCRIPTION": BSUB,
            "IQ_KB_MODEL_RESOURCE_GROUP": "rg-b-planner", "IQ_KB_MODEL_ACCOUNT": "iq-b-planner",
        })
        search.verify_cli.assert_called_once_with(BSUB)

    def test_partial_split_selects_missing_b_subscription_without_falling_back_to_a(self):
        values = self.values(split=True)
        values["IQ_SEARCH_SUBSCRIPTION"] = ""
        self.save_env(values)
        with patch.object(cli.auth, "require_fabric_identity"), \
                patch.object(cli.demo_environment, "_select_search_subscription", return_value=""), \
                patch.object(cli.auth, "require_search_identity") as search, \
                patch("builtins.input", return_value="yes"), self.assertRaisesRegex(ValueError, "No A fallback"):
            self.wizard.topology()
        search.assert_not_called()
        self.assertEqual(cli._values(), values)

    def test_deployed_search_blocks_implicit_tenant_switch(self):
        values = self.values(split=True)
        values.update(IQ_SEARCH_USE_FABRIC_IDENTITY="", FOUNDRY_IQ_SEARCH_ENDPOINT="https://existing.search.windows.net")
        self.save_env(values)
        with patch.object(cli.demo_environment, "_select_search_subscription") as subscription, \
                self.assertRaisesRegex(ValueError, "reconciliation"):
            self.wizard.topology()
        subscription.assert_not_called()
        self.assertEqual(cli._values(), values)

    def test_new_billing_group_name_survives_without_capturing_secrets_or_commands(self):
        values = self.values()
        for key in ("IQ_WORKIQ_PROVISIONING_CLIENT_ID", *cli.billing.COORDINATES, cli.billing.GROUP):
            values[key] = ""
        self.save_env(values)
        result = {"reviewBeforeRunning": ["python", "-m", "tools.setup_demo", "--create-billing-group", "IQ Demo User"]}
        with patch.object(cli.billing, "configure_inputs", return_value=result) as configure, \
                patch("builtins.input", side_effect=["1", "yes"]):
            self.wizard.workiq()
        configure.assert_called_once()
        self.journal.save()
        self.journal.load()
        self.assertEqual(self.journal.data["preferences"], {"billingGroupName": "IQ Demo User"})
        self.assertNotIn("reviewBeforeRunning", self.journal.path.read_text())
        self.assertNotIn("private-token", self.journal.path.read_text())

    def existing_review(self):
        return {
            "tenant": A, "queryUserId": USER, "policyId": CAPACITY,
            "policy": {"@odata.type": "#microsoft.graph.allUsersSpendingPolicy", "displayName": "All users",
                       "periodLimit": {"@odata.type": "#microsoft.graph.unlimitedCostManagementQuantity"}},
            "serviceSettings": [{"serviceId": "workIQ", "state": "enabled"}], "assignedGroupIds": None,
        }

    def test_existing_effective_choice_reviews_then_pins_policy_without_group_or_billing_writes(self):
        values = self.values()
        values["IQ_WORKIQ_PROVISIONING_CLIENT_ID"] = ""
        for key in (*cli.billing.COORDINATES, cli.billing.GROUP):
            values[key] = ""
        self.save_env(values)
        self.wizard.preferences["billingGroupName"] = "old managed group"
        review = self.existing_review()
        with patch.object(cli.billing, "review_existing", return_value=review) as inspect, \
                patch.object(cli.billing, "configure_inputs") as configure, \
                patch("builtins.input", side_effect=["3", CLIENT, CAPACITY]):
            self.wizard.workiq()
        self.assertEqual(inspect.call_count, 2)
        configure.assert_not_called()
        expected = values | {
            "IQ_WORKIQ_PROVISIONING_CLIENT_ID": CLIENT,
            cli.workiq_billing.MODE: "existing-effective", cli.billing.POLICY: CAPACITY,
            cli.workiq_billing.REVIEW: cli.workiq_billing.review_digest(review),
        }
        self.assertEqual(cli._values(), expected)
        self.assertNotIn("billingGroupName", self.wizard.preferences)
        result = setup_demo.plan(self.options, expected)
        self.assertEqual(result["missingSettings"], [])
        command = next(step["command"] for step in result["steps"] if step["stage"] == "workiq-billing")
        self.assertEqual(command[-1], "tools.provision_workiq_billing")
        self.assertNotIn("--apply", command)

    def test_reuse_cancellation_lookup_failure_and_policy_changes_save_nothing(self):
        values = self.values()
        for key in (*cli.billing.COORDINATES, cli.billing.GROUP):
            values[key] = ""
        self.save_env(values)
        before = self.env.read_bytes()
        review = self.existing_review()
        for answers in (["3", "q"], ["3", GROUP]):
            with patch.object(cli.billing, "review_existing", return_value=review), \
                    patch("builtins.input", side_effect=answers), self.assertRaises(cli.Paused):
                self.wizard.workiq()
            self.assertEqual(self.env.read_bytes(), before)
        with patch.object(cli.billing, "review_existing", side_effect=ValueError("HTTP 403")), \
                patch("builtins.input", side_effect=["3"]), self.assertRaisesRegex(ValueError, "403"):
            self.wizard.workiq()
        with patch.object(cli.billing, "review_existing", side_effect=[review, review | {"policyId": GROUP}]), \
                patch("builtins.input", side_effect=["3", ""]), self.assertRaisesRegex(ValueError, "changed"):
            self.wizard.workiq()
        self.assertEqual(self.env.read_bytes(), before)

    def test_effective_policy_confirmation_defaults_to_fresh_review_not_saved_uuid(self):
        values = self.values() | {cli.billing.POLICY: GROUP}
        self.save_env(values)
        review = self.existing_review()
        with patch.object(cli.billing, "review_existing", return_value=review) as inspect, \
                patch.object(cli.billing, "configure_inputs") as configure, \
                patch("builtins.input", return_value="") as confirm:
            self.wizard.existing_billing(values)
        confirm.assert_called_once()
        self.assertIn("Enter", confirm.call_args.args[0])
        self.assertIn(f"[{review['policyId']}]", confirm.call_args.args[0])
        self.assertNotIn(f"[{GROUP}]", confirm.call_args.args[0])
        self.assertEqual(inspect.call_count, 2)
        configure.assert_not_called()
        self.assertEqual(cli._values()[cli.billing.POLICY], review["policyId"])
        self.assertEqual(cli._values()[cli.workiq_billing.REVIEW], cli.workiq_billing.review_digest(review))

    def test_saved_effective_reuse_rechecks_and_never_uses_stale_managed_inputs(self):
        review = self.existing_review()
        self.save_env(self.values())
        with patch.object(cli.billing, "review_existing", return_value=review), \
                patch("builtins.input", side_effect=["3", CAPACITY]):
            self.wizard.workiq()
        values = self.values() | {
            cli.workiq_billing.MODE: "existing-effective", cli.billing.POLICY: CAPACITY,
            cli.workiq_billing.REVIEW: cli.workiq_billing.review_digest(review),
        }
        self.assertEqual(cli._values(), values)
        self.wizard.preferences["billingGroupName"] = "must not create"
        with patch.object(cli.billing, "review_existing", return_value=review), \
                patch("builtins.input", side_effect=[CAPACITY]):
            self.wizard.workiq()
        targets = setup_demo.provider_targets(values)
        self.assertFalse(any("Microsoft.PowerPlatform" in namespaces for namespaces in targets.values()))
        with patch("builtins.input", side_effect=["", ""]):
            self.assertIsNone(self.wizard.options().create_billing_group)
        self.options.create_billing_group = "must not create"
        with self.assertRaisesRegex(ValueError, "cannot create"):
            setup_demo.plan(self.options, values)

    def test_explicit_billing_review_revisits_step_four_without_accepting_historical_setup_proof(self):
        self.save_env(self.values())
        self.journal.data.update(nextStep="done", status="succeeded")
        self.checkpoint("done")
        with patch.object(cli.Wizard, "preflight"), patch.object(cli.Wizard, "login") as login, \
                patch.object(cli.Wizard, "workiq", side_effect=cli.Paused("review paused")) as review:
            self.assertEqual(cli.main(["--resume", "--review-billing"]), 130)
        login.assert_not_called()
        review.assert_called_once()
        self.journal.load()
        self.assertEqual(self.journal.data["nextStep"], "workiq")
        self.assertIsNone(self.journal.data["report"])
        self.assertEqual(self.journal.data["resumeFrom"], "azure-providers")

    def test_billing_review_cannot_skip_changed_identity_review(self):
        self.save_env(self.values())
        self.checkpoint()
        env_config.write_env_defaults({"IQ_SEARCH_NAME": "changed-search"}, self.env, environ={}, fill_empty=True)
        with patch("builtins.input", return_value="REVIEW"), patch.object(cli.Wizard, "preflight"), \
                patch.object(cli.Wizard, "login", side_effect=cli.Paused("login review")) as login, \
                patch.object(cli.Wizard, "workiq") as billing:
            self.assertEqual(cli.main(["--resume", "--review-billing"]), 130)
        login.assert_called_once()
        billing.assert_not_called()

    def test_resuming_after_billing_still_rechecks_approval_before_any_setup_writes(self):
        review = self.existing_review()
        values = self.values() | {
            cli.workiq_billing.MODE: "existing-effective", cli.billing.POLICY: CAPACITY,
            cli.workiq_billing.REVIEW: cli.workiq_billing.review_digest(review),
        }
        self.save_env(values)
        self.options.__dict__.update(
            confirm_azure_tenant=A, confirm_m365_tenant=A, ack_costs=True, ack_preview_and_billing=True,
            from_stage="knowledge",
        )
        plan = setup_demo.plan(self.options, values)
        with patch.dict(os.environ, values), \
                patch.object(cli.billing, "review_existing", return_value=review | {"policyId": GROUP}) as inspect, \
                patch.object(setup_demo.subprocess, "run") as process, \
                self.assertRaisesRegex(ValueError, "changed"):
            setup_demo.execute(self.options, plan, self.wizard.original)
        inspect.assert_called_once()
        process.assert_not_called()

    def test_fabric_pagination_only_constructs_urls_on_the_fixed_fabric_host(self):
        first = {"value": [{"id": WORKSPACE}], "continuationToken": "https://other.invalid/?token=x"}
        with patch.object(cli.live_demo, "_json_request", side_effect=[first, {"value": []}]) as request:
            self.assertEqual(len(cli._fabric_list("workspaces", "token")), 1)
        self.assertTrue(request.call_args_list[1].args[0].startswith(
            "https://api.fabric.microsoft.com/v1/workspaces?continuationToken=https%3A"))
        with patch.object(cli.live_demo, "_json_request", return_value=first), self.assertRaisesRegex(ValueError, "pagination"):
            cli._fabric_list("workspaces", "token")

    def test_private_state_rejects_symlinks_and_concurrent_wizards(self):
        self.journal.path.symlink_to(self.env)
        with self.assertRaises(OSError):
            self.journal.load()
        self.journal.path.unlink()
        with self.journal.lock(), self.assertRaisesRegex(ValueError, "already running"):
            with Journal(self.journal.directory).lock():
                self.fail("A concurrent wizard acquired the same lock.")

    def test_reordered_or_missing_success_receipts_cannot_be_accepted(self):
        self.save_env(self.values())
        plan = setup_demo.plan(self.options, cli._values())
        directory = self.journal.directory / ("setup-" + "a" * 32)
        directory.mkdir()
        self.journal.data["report"] = str((directory / "setup.json").relative_to(self.root))
        with self.assertRaisesRegex(ValueError, "no report"):
            self.wizard.reconcile(plan, 0)
        (directory / "setup.json").write_text(json.dumps({
            "mode": "live-setup", "fromStage": "azure-providers", "status": "succeeded",
            "steps": [{"stage": "verify", "status": "succeeded"}],
        }))
        with self.assertRaisesRegex(ValueError, "order"):
            self.wizard.reconcile(plan, 0)

    def test_setup_writes_private_receipt_to_exact_new_wizard_directory(self):
        values = self.values()
        args = SimpleNamespace(
            confirm_azure_tenant=A, confirm_m365_tenant=A,
            ack_costs=True, ack_preview_and_billing=True, from_stage="fabric",
            report_dir=self.journal.directory / ("setup-" + "a" * 32),
            prepare_m365=True,
        )
        plan = {
            "context": cli.demo_environment._context(values), "missingSettings": [],
            "steps": [{"stage": "fabric", "command": ["synthetic", "fabric"]},
                      {"stage": "verify", "command": ["synthetic", "verify"]}],
        }
        with patch.object(setup_demo.auth, "require_separate_identity"), \
                patch.object(setup_demo.auth, "ontology_identity"), \
                patch.object(setup_demo.auth, "cli_json", return_value={}), \
                patch.object(setup_demo.auth.AzureDemoIdentity, "verify_profile"), \
                patch.object(setup_demo.run_demo, "_isolated_cache", return_value=self.cache), \
                patch.object(setup_demo.run_demo, "_m365_config"), \
                patch.object(setup_demo.env_config, "save_confirmed_defaults"), \
                patch.object(m365, "run", return_value={"status": "ready", "fullDemoVerified": False}) as prepare, \
                patch.object(setup_demo.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as process, \
                patch.dict(os.environ, {"AZURE_OPENAI_SUBSCRIPTION": SUB}):
            result = setup_demo.execute(args, plan, {})
            path = args.report_dir / "setup.json"
            self.assertEqual(Path(result["report"]), path)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
            self.assertEqual(json.loads(path.read_text())["fromStage"], "fabric")
            prepare.assert_called_once()
            self.assertFalse(prepare.call_args.kwargs["verify"])
            self.assertEqual(json.loads((path.parent / "m365-preparation.json").read_text())["status"], "ready")
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                setup_demo.execute(args, plan, {})
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(process.call_count, 2)

    def test_failed_m365_preparation_blocks_verify_and_preserves_resume_cursor(self):
        for mode, stage, suffix in (("", "verify", "b"), ("single-tenant", "query-session", "c")):
            with self.subTest(mode=mode):
                values = self.values() | {
                    "IQ_DEPLOYMENT_MODE": mode, "IQ_AZURE_ACCOUNT": "admin@a.example",
                    "IQ_M365_ACCOUNT": "admin@a.example",
                }
                args = SimpleNamespace(
                    confirm_azure_tenant=A, confirm_m365_tenant=A, ack_costs=True, ack_preview_and_billing=True,
                    from_stage=stage, prepare_m365=True,
                    report_dir=self.journal.directory / ("setup-" + suffix * 32),
                )
                plan = {"context": cli.demo_environment._context(values), "missingSettings": [], "steps": [
                    {"stage": "fabric", "command": ["synthetic", "fabric"]},
                    {"stage": stage, "command": ["synthetic", stage]},
                ]}
                with patch.object(setup_demo.auth, "require_separate_identity"), \
                        patch.object(setup_demo.auth, "ontology_identity"), \
                        patch.object(setup_demo.auth, "cli_json", return_value={}), \
                        patch.object(setup_demo.auth.AzureDemoIdentity, "verify_profile"), \
                        patch.object(setup_demo.run_demo, "_isolated_cache", return_value=self.cache), \
                        patch.object(setup_demo.run_demo, "_m365_config"), \
                        patch.object(setup_demo.env_config, "save_confirmed_defaults"), \
                        patch.object(m365, "run", side_effect=cli.live_demo.LiveServiceError("sharing not verified")), \
                        patch.object(setup_demo.subprocess, "run") as process, \
                        patch.dict(os.environ, {"AZURE_OPENAI_SUBSCRIPTION": SUB, "IQ_DEPLOYMENT_MODE": mode}):
                    with self.assertRaisesRegex(cli.live_demo.LiveServiceError, "sharing not verified"):
                        setup_demo.execute(args, plan, {})
                process.assert_not_called()
                report = json.loads((args.report_dir / "setup.json").read_text())
                self.assertEqual(report["resumeFrom"], stage)
                self.assertEqual(report["steps"][0]["status"], "not-run")
                self.assertEqual(report["steps"][-1]["status"], "blocked")

    def test_offline_integrity_includes_wizard_links_but_not_private_runtime_docs(self):
        (self.root / "wizard/README.md").write_text("[Broken](../missing.md)\n")
        with self.assertRaisesRegex(ValueError, "wizard/README.md"):
            check_demo._check_docs(self.root)
        (self.root / "wizard/README.md").write_text("# Wizard\n")
        (self.journal.directory / "README.md").write_text("[Private dependency](missing.md)\n")
        self.assertEqual(check_demo._check_docs(self.root), 1)


if __name__ == "__main__":
    unittest.main()
