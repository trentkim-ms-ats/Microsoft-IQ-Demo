import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tools import browser_auth, check_demo, env_config, live_demo, run_demo
from track1 import deploy_fabric, materialize_graph, upload_fabric_notebooks

AZURE = "10000000-0000-0000-0000-000000000001"
M365 = "10000000-0000-0000-0000-000000000002"
WORKSPACE = "10000000-0000-0000-0000-000000000003"
LAKEHOUSE = "10000000-0000-0000-0000-000000000004"
ONTOLOGY = "10000000-0000-0000-0000-000000000005"
GRAPH = "10000000-0000-0000-0000-000000000006"


class RunDemoTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.env = self.root / ".env"
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {}, clear=True))
        stack.enter_context(patch.object(env_config, "DEFAULT_PATH", self.env))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))

    def test_planner_setup_uses_b_without_saving_or_retargeting_a_models(self):
        settings = {
            "IQ_SEARCH_USE_FABRIC_IDENTITY": "true", "IQ_SEARCH_SUBSCRIPTION": M365,
            "IQ_KB_MODEL_RESOURCE_GROUP": "planner-group", "IQ_KB_MODEL_ACCOUNT": "planner-b",
            "IQ_KB_MODEL_DEPLOYMENT": run_demo.models.DEFAULT_MODEL,
            "AZURE_OPENAI_SUBSCRIPTION": AZURE, "AZURE_RESOURCE_GROUP": "answer-group",
            "AZURE_AI_ACCOUNT_NAME": "answer-a", "IQ_TRACK3_RESOURCE_GROUP": "web-group",
            "IQ_TRACK3_ACCOUNT": "web-a",
        }
        fabric = run_demo.auth.AzureDemoIdentity(M365, "fabric@example.test", str(self.root / "fabric-cache"))
        with (
            patch.dict(os.environ, settings),
            patch.object(run_demo.auth, "require_search_identity", return_value=fabric),
            patch.object(run_demo.auth, "require_separate_identity") as answer_identity,
            patch.object(run_demo.models, "provision") as provision,
            patch.object(env_config, "save_confirmed_defaults") as save,
        ):
            result = run_demo._setup_model("search-model", True, {})
            target, identity = provision.call_args.args
            self.assertEqual((target.subscription, target.group, target.account), (M365, "planner-group", "planner-b"))
            self.assertEqual(target.config_dir, fabric.config_dir)
            self.assertIs(identity, fabric)
            self.assertEqual(result["target"]["subscription"], M365)
            answer_identity.assert_not_called()
            save.assert_not_called()
            for key, value in settings.items():
                self.assertEqual(os.environ[key], value)
            provision.reset_mock()
            run_demo._setup_model("search-model", False, {})
            provision.assert_not_called()
            answer_identity.return_value = run_demo.auth.AzureDemoIdentity(
                AZURE, "answer@example.test", str(self.root / "answer-cache")
            )
            (self.root / "track3").mkdir()
            with patch.object(run_demo, "ROOT", self.root):
                for stage, group, account in (
                    ("track3-model", "web-group", "web-a"), ("track4-model", "answer-group", "answer-a"),
                ):
                    run_demo._setup_model(stage, True, {})
                    selected, selected_identity = provision.call_args.args
                    self.assertEqual((selected.subscription, selected.group, selected.account), (AZURE, group, account))
                    self.assertIs(selected_identity, answer_identity.return_value)

    def test_shared_model_provisioner_keeps_all_arm_and_role_calls_in_the_selected_cache(self):
        target = run_demo.models.Target(
            M365, "planner-group", "planner-b", "eastus",
            run_demo.models.DEFAULT_MODEL, run_demo.models.DEFAULT_VERSION, run_demo.models.DEFAULT_CAPACITY,
        )
        identity = run_demo.auth.AzureDemoIdentity(M365, "fabric@example.test", str(self.root / "fabric-cache"))
        role = {
            "scope": target.account_id, "principalId": WORKSPACE,
            "roleDefinitionId": f"/roles/{run_demo.models.INFERENCE_ROLE}",
        }
        with (
            patch.dict(os.environ, {"AZURE_CONFIG_DIR": "/private/answer-cache"}),
            patch.object(run_demo.auth.AzureDemoIdentity, "token", return_value="token"),
            patch.object(run_demo.auth, "token_claims", return_value={"oid": WORKSPACE}),
            patch.object(run_demo.models, "check_capacity"),
            patch.object(run_demo.models, "verify_account"),
            patch.object(run_demo.models, "verify_deployment"),
            patch.object(run_demo.auth, "cli_json", side_effect=[
                {"state": "Enabled"}, "Registered", False, {"isSubdomainAvailable": True},
                {}, {}, {}, [role],
            ]) as cli,
        ):
            run_demo.models.provision(target, identity)
            self.assertGreaterEqual(cli.call_count, 8)
            for call in cli.call_args_list:
                self.assertEqual(call.kwargs["env"]["AZURE_CONFIG_DIR"], identity.config_dir)
                self.assertEqual(call.args[-2:], ("--subscription", M365))
            self.assertEqual(os.environ["AZURE_CONFIG_DIR"], "/private/answer-cache")

    def test_setup_explains_stage_placeholder_without_loading_config(self):
        stderr = io.StringIO()
        with (
            contextlib.redirect_stderr(stderr),
            patch.object(env_config, "load_env") as load_env,
            self.assertRaises(SystemExit) as error,
        ):
            run_demo.main(["setup", "STAGE"])
        self.assertEqual(error.exception.code, 2)
        self.assertIn("STAGE is a placeholder", stderr.getvalue())
        self.assertIn("python3 -m tools.run_demo setup --help", stderr.getvalue())
        load_env.assert_not_called()

    def _configure_logins(self, *, default_m365_caches=False, admin_upn="admin@example.com"):
        caches = [self.root / name for name in ("azure cli", "publisher cli", "admin cli")]
        self.env.write_text(
            f"IQ_AZURE_TENANT_ID={AZURE}\nIQ_AZURE_ACCOUNT=azure@example.com\n"
            f"IQ_M365_TENANT_ID={M365}\nIQ_M365_ACCOUNT=publisher@example.com\n"
            f"IQ_M365_ADMIN_ACCOUNT={admin_upn}\n"
            f'AZURE_CONFIG_DIR="{caches[0]}"\n'
            + (
                "IQ_M365_ADMIN_AZURE_CONFIG_DIR=\n"
                if default_m365_caches else
                f'IQ_M365_AZURE_CONFIG_DIR="{caches[1]}"\nIQ_M365_ADMIN_AZURE_CONFIG_DIR="{caches[2]}"\n'
            ),
            encoding="utf-8",
        )
        config = self.root / "provision-config.local.json"
        config.write_text(json.dumps({"tenantId": M365, "publisherUpn": "publisher@example.com"}), encoding="utf-8")
        patcher = patch.object(run_demo.auth, "TRACK2_CONFIG", config)
        patcher.start()
        self.addCleanup(patcher.stop)
        return caches

    def test_login_reads_three_profiles_and_verifies_each_in_its_own_cache(self):
        azure, publisher, admin = self._configure_logins()
        for role, cache, tenant, upn in (
            ("azure", azure, AZURE, "azure@example.com"),
            ("m365-publisher", publisher, M365, "publisher@example.com"),
            ("m365-admin", admin, M365, "admin@example.com"),
        ):
            account = {"tenantId": tenant, "user": {"name": upn.upper()}}
            with (
                self.subTest(role=role),
                patch.object(run_demo.subprocess, "run", side_effect=[
                    SimpleNamespace(returncode=0),
                    SimpleNamespace(returncode=0, stdout=json.dumps(account)),
                ]) as az,
            ):
                self.assertEqual(run_demo.main(["login", role]), 0)
                self.assertTrue(cache.is_dir())
                login, verify = az.call_args_list
                self.assertEqual(login.args[0][:4], ["az", "login", "--tenant", tenant])
                self.assertEqual("--allow-no-subscriptions" in login.args[0], role != "azure")
                self.assertEqual(verify.args[0][:3], ["az", "account", "show"])
                self.assertEqual(login.kwargs["env"]["AZURE_CONFIG_DIR"], str(cache.resolve()))
                self.assertEqual(verify.kwargs["env"]["AZURE_CONFIG_DIR"], str(cache.resolve()))
                self.assertEqual(os.environ["AZURE_CONFIG_DIR"], str(azure))

    def test_m365_login_and_setup_use_the_same_default_caches(self):
        self._configure_logins(default_m365_caches=True)
        for profile, stage, upn in (
            ("m365-publisher", "m365-app", "publisher@example.com"),
            ("m365-admin", "m365-consent", "admin@example.com"),
        ):
            cache = (self.root / f".azure-iq-{profile}").resolve()
            account = {"tenantId": M365, "user": {"name": upn}}
            with (
                self.subTest(profile=profile),
                patch.object(Path, "home", return_value=self.root),
                patch.object(run_demo.subprocess, "run", side_effect=[
                    SimpleNamespace(returncode=0),
                    SimpleNamespace(returncode=0, stdout=json.dumps(account)),
                    SimpleNamespace(returncode=0),
                ]) as run,
            ):
                self.assertEqual(run_demo.main(["login", profile]), 0)
                self.assertEqual(run_demo.main(["setup", stage, "--apply", "--confirm-tenant", M365]), 0)
                login, verify, setup = run.call_args_list
                self.assertTrue(cache.is_dir())
                self.assertEqual(login.kwargs["env"]["AZURE_CONFIG_DIR"], str(cache))
                self.assertEqual(verify.kwargs["env"]["AZURE_CONFIG_DIR"], str(cache))
                if stage == "m365-app":
                    self.assertEqual(setup.kwargs["env"]["AZURE_CONFIG_DIR"], str(cache))
                else:
                    command = setup.args[0]
                    self.assertEqual(command[command.index("--azure-config-dir") + 1], str(cache))

    def test_fabric_relogin_preserves_azure_and_uses_the_dedicated_tenant_cache(self):
        azure, _, _ = self._configure_logins()
        cache = self.root / "fabric cli"
        with self.env.open("a") as file:
            file.write(f'IQ_FABRIC_TENANT_ID={WORKSPACE}\nIQ_FABRIC_ACCOUNT=fabric@example.com\n'
                       f'IQ_FABRIC_AZURE_CONFIG_DIR="{cache}"\n')
        profile = {"tenantId": WORKSPACE, "user": {"name": "fabric@example.com"}}
        with patch.object(run_demo.subprocess, "run", side_effect=[
            SimpleNamespace(returncode=0), SimpleNamespace(returncode=0, stdout=json.dumps(profile)),
        ]) as az:
            self.assertEqual(run_demo.main(["login", "fabric"]), 0)
        login, verify = az.call_args_list
        self.assertIn(WORKSPACE, login.args[0])
        self.assertIn("--allow-no-subscriptions", login.args[0])
        self.assertEqual(verify.kwargs["env"]["AZURE_CONFIG_DIR"], str(cache.resolve()))
        self.assertEqual(os.environ["AZURE_CONFIG_DIR"], str(azure))

    def test_login_rejects_a_shared_cache_before_running_azure_cli(self):
        azure, _, _ = self._configure_logins()
        with (
            patch.dict(os.environ, {"IQ_M365_AZURE_CONFIG_DIR": str(azure)}),
            patch.object(run_demo.subprocess, "run") as az,
        ):
            self.assertEqual(run_demo.main(["login", "m365-publisher"]), 1)
            az.assert_not_called()
        self.assertFalse(azure.exists())

    def test_an_explicit_publisher_cache_cannot_use_the_admin_default(self):
        self._configure_logins(default_m365_caches=True)
        with (
            patch.object(Path, "home", return_value=self.root),
            patch.dict(os.environ, {"IQ_M365_AZURE_CONFIG_DIR": str(self.root / ".azure-iq-m365-admin")}),
            patch.object(run_demo.subprocess, "run") as az,
        ):
            self.assertEqual(run_demo.main(["login", "m365-publisher"]), 1)
            az.assert_not_called()

    def test_first_admin_login_saves_only_a_verified_upn(self):
        self._configure_logins(admin_upn="")
        for signed_in_upn, expected in (("other@example.com", ""), ("admin@example.com", "admin@example.com")):
            account = {"tenantId": M365, "user": {"name": signed_in_upn}}
            with (
                self.subTest(signed_in_upn=signed_in_upn),
                patch.dict(os.environ, {}, clear=True),
                patch.object(run_demo.sys.stdin, "isatty", return_value=True),
                patch("builtins.input", return_value="admin@example.com") as prompt,
                patch.object(run_demo.subprocess, "run", side_effect=[
                    SimpleNamespace(returncode=0),
                    SimpleNamespace(returncode=0, stdout=json.dumps(account)),
                ]) as az,
            ):
                self.assertEqual(run_demo.main(["login", "m365-admin"]), 0 if expected else 1)
                prompt.assert_called_once()
                self.assertEqual(az.call_count, 2)
                saved = {}
                env_config.load_env(environ=saved)
                self.assertEqual(saved["IQ_M365_ADMIN_ACCOUNT"], expected)

    def test_missing_admin_upn_requires_interactive_login_or_explicit_configuration(self):
        self._configure_logins(admin_upn="")
        stderr = io.StringIO()
        with (
            contextlib.redirect_stderr(stderr),
            patch.object(run_demo.sys.stdin, "isatty", return_value=False),
            patch("builtins.input") as prompt,
            patch.object(run_demo.subprocess, "run") as az,
        ):
            self.assertEqual(run_demo.main(["login", "m365-admin"]), 1)
            prompt.assert_not_called()
            az.assert_not_called()
        self.assertIn("IQ_M365_ADMIN_ACCOUNT", stderr.getvalue())
        self.assertIn("login m365-admin` in a terminal", stderr.getvalue())

    def test_login_reports_a_different_signed_in_user(self):
        self._configure_logins()
        account = {"tenantId": M365, "user": {"name": "other@example.com"}}
        stderr = io.StringIO()
        with (
            contextlib.redirect_stderr(stderr),
            patch.object(run_demo.subprocess, "run", side_effect=[
                SimpleNamespace(returncode=0),
                SimpleNamespace(returncode=0, stdout=json.dumps(account)),
            ]),
        ):
            self.assertEqual(run_demo.main(["login", "m365-admin"]), 1)
        self.assertIn("not signed in as the configured demo account", stderr.getvalue())

    def test_apply_shows_the_configured_tenant_and_passes_it_only_after_approval(self):
        self._configure_logins()
        stage = ["setup", "m365-targets", "--apply"]
        stderr = io.StringIO()
        with (
            contextlib.redirect_stderr(stderr),
            patch.object(run_demo.sys.stdin, "isatty", return_value=True),
            patch("builtins.input", side_effect=["", "yes"]),
            patch.object(run_demo.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run,
        ):
            self.assertEqual(run_demo.main(stage), 1)
            run.assert_not_called()
            self.assertEqual(run_demo.main(stage), 0)
            run.assert_called_once()
            command = run.call_args.args[0]
            self.assertEqual(command[-3:], ["--apply", "--confirm-tenant", M365])
        self.assertIn(f"IQ_M365_TENANT_ID={M365}? [y/N]", stderr.getvalue())

    def test_apply_without_a_terminal_still_requires_an_explicit_tenant(self):
        with (
            patch.object(run_demo.sys.stdin, "isatty", return_value=False),
            patch.object(env_config, "load_env") as load,
            self.assertRaises(SystemExit) as error,
        ):
            run_demo.main(["setup", "fabric", "--apply"])
        self.assertEqual(error.exception.code, 2)
        load.assert_not_called()

    def test_wrong_tenant_blocks_setup_before_getting_credentials(self):
        self.env.write_text(f"IQ_AZURE_TENANT_ID={AZURE}\n", encoding="utf-8")
        with patch.object(run_demo.auth, "require_fabric_identity") as auth:
            result = run_demo.main(["setup", "fabric", "--apply", "--confirm-tenant", M365])
        self.assertEqual(result, 1)
        auth.assert_not_called()

    def test_fabric_pins_tokens_and_fills_empty_ids_without_overwriting_settings(self):
        self.env.write_text(
            f"IQ_AZURE_TENANT_ID={AZURE}\nFABRIC_WORKSPACE_ID={WORKSPACE}\nFABRIC_GRAPH_MODEL_ID=''\n",
            encoding="utf-8",
        )
        identity = Mock()
        identity.token.side_effect = ("fabric-token", "storage-token")
        output = {"deployment": {"lakehouse": {"id": WORKSPACE}},
                  "graph": {"ontology_id": AZURE, "graph_model_id": M365}}
        with patch.object(run_demo.auth, "require_fabric_identity", return_value=identity), \
             patch.object(run_demo.run_track1, "run", return_value=output) as run:
            result = run_demo.main(["setup", "fabric", "--apply", "--confirm-tenant", AZURE])
        self.assertEqual(result, 0)
        self.assertEqual([call.kwargs["resource"] for call in identity.token.call_args_list], [
            "https://api.fabric.microsoft.com", "https://storage.azure.com/",
        ])
        self.assertEqual(run.call_args.kwargs["workspace_id"], WORKSPACE)
        self.assertEqual(run.call_args.kwargs["fabric_token"], "fabric-token")
        self.assertEqual(run.call_args.kwargs["storage_token"], "storage-token")
        saved = {}
        env_config.load_env(environ=saved)
        self.assertEqual(saved, {
            "IQ_AZURE_TENANT_ID": AZURE, "FABRIC_WORKSPACE_ID": WORKSPACE,
            "FABRIC_LAKEHOUSE_ID": WORKSPACE, "FABRIC_ONTOLOGY_ID": AZURE, "FABRIC_GRAPH_MODEL_ID": M365,
        })

    def test_partial_fabric_commands_read_the_same_dotenv_targets(self):
        self._configure_logins()
        with self.env.open("a", encoding="utf-8") as file:
            file.write(
                f"FABRIC_WORKSPACE_ID={WORKSPACE}\nFABRIC_LAKEHOUSE_ID={LAKEHOUSE}\n"
                f"FABRIC_ONTOLOGY_ID={ONTOLOGY}\nFABRIC_GRAPH_MODEL_ID={GRAPH}\n"
                'FABRIC_LAKEHOUSE_NAME="Demo Lakehouse"\n'
            )
        for module, operation, result, positional, settings in (
            (deploy_fabric, "deploy", {}, (), {
                "workspace_id": WORKSPACE, "expected_lakehouse_id": LAKEHOUSE, "lakehouse_name": "Demo Lakehouse",
            }),
            (upload_fabric_notebooks, "publish", [], (WORKSPACE,), {
                "lakehouse_id": LAKEHOUSE, "lakehouse_name": "Demo Lakehouse",
            }),
            (materialize_graph, "run", {}, (), {
                "workspace_id": WORKSPACE, "lakehouse_id": LAKEHOUSE, "ontology_id": ONTOLOGY,
                "expected_graph_model_id": GRAPH,
            }),
        ):
            with (
                self.subTest(operation=operation),
                patch.dict(os.environ, {}, clear=True),
                patch.object(run_demo.sys, "argv", [module.__name__]),
                patch.object(module, operation, return_value=result) as invoke,
            ):
                self.assertEqual(module.main(), 0)
                self.assertEqual(invoke.call_args.args, positional)
                self.assertEqual({key: invoke.call_args.kwargs[key] for key in settings}, settings)
                self.assertFalse(invoke.call_args.kwargs["apply"])

    def test_explicit_workspaces_do_not_inherit_the_configured_lakehouse(self):
        self._configure_logins()
        with self.env.open("a", encoding="utf-8") as file:
            file.write(
                f"FABRIC_WORKSPACE_ID={WORKSPACE}\nFABRIC_LAKEHOUSE_ID={LAKEHOUSE}\n"
                "FABRIC_LAKEHOUSE_NAME=OtherLakehouse\n"
            )
        args = ["deploy_fabric", "--workspace-name", "Separate workspace", "--create-workspace", "--capacity-id", M365]
        with (
            patch.object(run_demo.sys, "argv", args),
            patch.object(deploy_fabric, "deploy", return_value={}) as deploy,
        ):
            self.assertEqual(deploy_fabric.main(), 0)
        self.assertEqual(deploy.call_args.kwargs["workspace_name"], "Separate workspace")
        self.assertIsNone(deploy.call_args.kwargs["workspace_id"])
        self.assertIsNone(deploy.call_args.kwargs["expected_lakehouse_id"])
        self.assertNotEqual(deploy.call_args.kwargs["lakehouse_name"], "OtherLakehouse")

    def test_single_fabric_sql_query_loads_endpoint_and_cache_from_dotenv(self):
        azure, _, _ = self._configure_logins()
        with self.env.open("a", encoding="utf-8") as file:
            file.write("FABRIC_SQL_SERVER=lakehouse.example.test\nFABRIC_SQL_DATABASE=DemoDatabase\n")
        observed = {}

        def query(scenario):
            observed.update({key: os.environ[key] for key in (
                "FABRIC_SQL_SERVER", "FABRIC_SQL_DATABASE", "AZURE_CONFIG_DIR",
            )})
            return {"queryId": scenario, "status": "succeeded"}

        with (
            patch.object(run_demo.sys, "argv", ["live_demo", "--track", "fabric", "--scenario", "Q1"]),
            patch.object(live_demo, "_fabric_query", side_effect=query),
        ):
            self.assertEqual(live_demo.main(), 0)
        self.assertEqual(observed, {
            "FABRIC_SQL_SERVER": "lakehouse.example.test", "FABRIC_SQL_DATABASE": "DemoDatabase",
            "AZURE_CONFIG_DIR": str(azure),
        })

    def test_search_does_not_export_dotenv_blanks_or_share_a_model_resource_group(self):
        config = (
            f"IQ_AZURE_TENANT_ID={AZURE}\nAZURE_RESOURCE_GROUP=answer-rg\n"
            "IQ_SEARCH_RESOURCE_GROUP=search-rg\nFOUNDRY_IQ_SEARCH_ENDPOINT=''\nIQ_SEARCH_PRINCIPAL_ID=''\n"
        )
        self.env.write_text(config, encoding="utf-8")
        args = ["setup", "search", "--apply", "--confirm-tenant", AZURE]
        with patch.object(run_demo.search.Target, "from_environment", return_value=SimpleNamespace(model_group="model-rg")), \
             patch.object(run_demo.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
            self.assertEqual(run_demo.main(args), 0)
            self.assertNotIn("FOUNDRY_IQ_SEARCH_ENDPOINT", run.call_args.kwargs["env"])
            self.assertNotIn("IQ_SEARCH_PRINCIPAL_ID", run.call_args.kwargs["env"])
            self.assertIn("--apply", run.call_args.args[0])
            run.reset_mock()
            os.environ["IQ_SEARCH_RESOURCE_GROUP"] = "answer-rg"
            self.assertEqual(run_demo.main(args), 1)
            run.assert_not_called()

    def test_verify_continues_across_tracks_without_treating_preflight_as_live_success(self):
        output_dir = self.root / "reports"
        statuses = iter(("succeeded", "blocked", "succeeded", "ready"))
        with patch.object(run_demo, "_m365_config"), patch.object(
            run_demo, "_live_stage", side_effect=lambda *args: {"status": next(statuses)},
        ) as run:
            self.assertEqual(run_demo.main(["verify", "--m365-interactive", "--output-dir", str(output_dir)]), 1)
        invocations = [(call.args[0], call.args[1]) for call in run.call_args_list]
        self.assertEqual([name for name, _ in invocations], [
            "verify_fabric", "verify_m365", "run_track3_daily_briefing", "run_track4_demo",
        ])
        self.assertIn("--interactive", invocations[1][1])
        self.assertIn("--provisioned-config", invocations[2][1])
        self.assertIn("--preflight-only", invocations[3][1])
        self.assertNotIn("--provision", invocations[3][1])
        report = json.loads(next(output_dir.glob("*/verification.json")).read_bytes())
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["tracks"]["track4"]["status"], "ready")
        self.assertTrue(all(Path(item["report"]).is_file() for item in report["tracks"].values()))

    def test_explicit_native_workiq_and_shared_foundry_use_only_configured_targets(self):
        for flag in ("--include-native-workiq", "--workiq-live"):
            with (
                self.subTest(flag=flag),
                patch.object(run_demo, "_m365_config"),
                patch.object(run_demo, "_live_stage", return_value={"status": "succeeded"}) as stage,
            ):
                output_dir = self.root / flag.lstrip("-")
                args = ["verify", flag, "--shared-foundry", "--output-dir", str(output_dir)]
                self.assertEqual(run_demo.main(args), 0)
                self.assertNotIn("--provisioned-config", stage.call_args_list[2].args[1])
                self.assertNotIn("--preflight-only", stage.call_args_list[3].args[1])
                self.assertNotIn("--provision", stage.call_args_list[3].args[1])

    def test_metadata_only_run_cannot_succeed_even_if_all_children_report_success(self):
        output_dir = self.root / "reports"
        with patch.object(run_demo, "_m365_config"), patch.object(
            run_demo, "_live_stage", return_value={"status": "succeeded"},
        ):
            self.assertEqual(run_demo.main(["verify", "--output-dir", str(output_dir)]), 1)
        report = json.loads(next(output_dir.glob("*/verification.json")).read_bytes())
        self.assertEqual(report["status"], "incomplete")

    def test_legacy_track4_receipt_cannot_complete_whole_demo_even_with_success_status(self):
        output_dir = self.root / "legacy-reports"
        with patch.object(run_demo, "_m365_config"), patch.object(
            run_demo, "_live_stage", side_effect=lambda module, *args: {
                "status": "succeeded", **({"acceptanceEligible": False} if module == "run_track4_demo" else {}),
            },
        ):
            self.assertEqual(run_demo.main([
                "verify", "--include-native-workiq", "--output-dir", str(output_dir),
            ]), 1)
        report = json.loads(next(output_dir.glob("*/track4.json")).read_text())
        self.assertEqual(report["status"], "blocked")
        self.assertIn("Legacy direct", report["error"])

    def test_m365_requires_both_verified_booleans(self):
        result = SimpleNamespace(
            stdout='{"publicationVerified": true, "graphSearchSmokePassed": "false"}',
            returncode=0,
        )
        with patch.object(run_demo.subprocess, "run", return_value=result):
            self.assertEqual(run_demo._live_stage("verify_m365", [], {})["status"], "incomplete")

    def test_functional_results_need_teams_search_evidence_for_aggregate_success(self):
        passed = {
            "publicationVerified": True, "graphSearchSmokePassed": True, "verificationPassed": True,
            "teamsMicrosoftSearch": {"status": "succeeded"},
        }
        for extra, expected in (({}, "succeeded"), ({"verificationPassed": False}, "incomplete"),
                                ({"teamsMicrosoftSearch": {"status": "incomplete"}}, "incomplete")):
            result = SimpleNamespace(stdout=json.dumps(passed | extra), returncode=0)
            with patch.object(run_demo.subprocess, "run", return_value=result):
                self.assertEqual(run_demo._live_stage("verify_m365", [], {})["status"], expected)

    def test_integrated_verify_forwards_signin_and_isolates_query_credentials(self):
        configured = {
            "DYLD_LIBRARY_PATH": "/approved/openssl/lib", "GRAPH_ACCESS_TOKEN": "publisher",
            "GRAPH_M365_QUERY_ACCESS_TOKEN": "query",
        }
        with (
            patch.object(run_demo.sql_runtime, "environment", return_value=configured),
            patch.object(run_demo, "_m365_config"),
            patch.object(run_demo, "_live_stage", return_value={"status": "succeeded"}) as live,
        ):
            self.assertEqual(run_demo.main([
                "verify", "--interactive", "--include-native-workiq",
                "--output-dir", str(self.root / "interactive"),
            ]), 0)
        for invocation in live.call_args_list:
            self.assertEqual(invocation.args[2]["DYLD_LIBRARY_PATH"], configured["DYLD_LIBRARY_PATH"])
            if invocation.args[0] != "verify_m365":
                self.assertNotIn("GRAPH_ACCESS_TOKEN", invocation.args[2])
                self.assertNotIn("GRAPH_M365_QUERY_ACCESS_TOKEN", invocation.args[2])
        self.assertIn("--interactive", live.call_args_list[1].args[1])
        self.assertIn("--interactive", live.call_args_list[3].args[1])

    def test_wizard_signin_notices_are_visible_while_json_failures_remain_in_reports(self):
        error = {"status": "blocked", "error": "Publisher interactive sign-in failed."}
        result = SimpleNamespace(stdout=json.dumps(error), stderr=None, returncode=1)
        with patch.object(run_demo.subprocess, "run", return_value=result) as process, \
                patch.object(run_demo.sys.stdin, "isatty", return_value=True):
            report = run_demo._live_stage("verify_m365", ["--interactive"], {browser_auth.WIZARD_USER_SIGNIN: "1"})
        self.assertEqual(process.call_args.kwargs["stdout"], run_demo.subprocess.PIPE)
        self.assertNotIn("capture_output", process.call_args.kwargs)
        self.assertNotIn("stderr", process.call_args.kwargs)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["result"], error)
        with patch.object(run_demo.subprocess, "run", return_value=result) as process, \
                patch.object(run_demo.sys.stdin, "isatty", return_value=False):
            run_demo._live_stage("verify_m365", ["--interactive"], {})
        self.assertTrue(process.call_args.kwargs["capture_output"])

    def test_post_login_run_prepares_and_verifies_in_dependency_order(self):
        self._configure_logins()
        calls = []

        def prepare(track, args, original_env):
            calls.append(f"prepare:{track}")
            self.assertNotIn("WORKIQ_ADMIN_GRAPH_TOKEN", original_env)
            self.assertNotIn("WORKIQ_ADMIN_GRAPH_TOKEN", os.environ)
            return ({"status": "applied"}, "approved-publisher-token") if track == "track2" else (
                {"status": "reused"}, None
            )

        def verify(module, parameters, environ):
            calls.append(module)
            self.assertNotIn("WORKIQ_ADMIN_GRAPH_TOKEN", environ)
            if module == "verify_m365":
                self.assertEqual(environ["GRAPH_ACCESS_TOKEN"], "approved-publisher-token")
                self.assertEqual(parameters, ["--interactive", "--wait-for-index"])
            else:
                self.assertNotIn("GRAPH_ACCESS_TOKEN", environ)
            if module == "run_track4_demo":
                self.assertNotIn("--prepare-knowledge", parameters)
                self.assertNotIn("--preflight-only", parameters)
            return {"status": "succeeded"}

        reports = self.root / "reports"
        with (
            patch.dict(os.environ, {"WORKIQ_ADMIN_GRAPH_TOKEN": "workiq-only-token"}),
            patch.object(run_demo, "_prepare_track", side_effect=prepare),
            patch.object(run_demo, "_m365_config"),
            patch.object(run_demo, "_live_stage", side_effect=verify),
            patch("builtins.input") as confirmation,
        ):
            self.assertEqual(run_demo.main(["run", "--apply", "--m365-sso", "--output-dir", str(reports)]), 0)
        confirmation.assert_not_called()
        self.assertEqual(calls, [
            "prepare:track1", "verify_fabric", "prepare:track2", "verify_m365",
            "prepare:track3", "run_track3_daily_briefing", "prepare:track4", "run_track4_demo",
        ])
        report_path = next(reports.glob("*/verification.json"))
        self.assertEqual(json.loads(report_path.read_text())["setup"]["track2"]["status"], "applied")
        self.assertNotIn("approved-publisher-token", report_path.read_text())
        self.assertEqual(report_path.stat().st_mode & 0o077, 0)

    def test_single_tenant_run_keeps_four_tracks_and_independent_login_contexts(self):
        caches = self._configure_logins()
        self.env.write_text(self.env.read_text().replace(f"IQ_M365_TENANT_ID={M365}", f"IQ_M365_TENANT_ID={AZURE}"))
        config = {"tenantId": AZURE, "publisherUpn": "publisher@example.com"}
        run_demo.auth.TRACK2_CONFIG.write_text(json.dumps(config))
        with patch.dict(os.environ, {"IQ_AZURE_TENANT_ID": AZURE, "IQ_M365_TENANT_ID": AZURE,
                                    "IQ_M365_ACCOUNT": "publisher@example.com"}):
            self.assertEqual(run_demo._m365_config(run_demo.auth.TRACK2_CONFIG), config)
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(run_demo, "_m365_config", return_value=config),
            patch.object(run_demo, "_prepare_track", return_value=({"status": "reused"}, None)),
            patch.object(run_demo, "_live_stage", return_value={"status": "succeeded"}) as live,
        ):
            self.assertEqual(run_demo.main(["run", "--apply", "--output-dir", str(self.root / "single-reports")]), 0)
        self.assertEqual([seen.args[0] for seen in live.call_args_list], [
            "verify_fabric", "verify_m365", "run_track3_daily_briefing", "run_track4_demo",
        ])
        self.assertNotIn("--prepare-knowledge", live.call_args.args[1])
        self.assertEqual(len(set(caches)), 3)

    def test_workiq_audit_uses_the_dedicated_script_without_approval_or_writes(self):
        with (
            patch.dict(os.environ, {"WORKIQ_ADMIN_GRAPH_TOKEN": "workiq-only-token"}),
            patch.object(run_demo.subprocess, "run", return_value=SimpleNamespace(returncode=2)) as child,
        ):
            self.assertEqual(run_demo.main(["setup", "workiq-auth", "--check-existing"]), 2)
        self.assertEqual(child.call_args.args[0][1:], ["-m", "tools.provision_workiq_auth", "--check-existing"])
        self.assertEqual(child.call_args.kwargs["env"]["WORKIQ_ADMIN_GRAPH_TOKEN"], "workiq-only-token")

    def test_workiq_user_forwards_only_opted_in_tokens_and_m365_tenant(self):
        self._configure_logins()
        user = "demo@example.onmicrosoft.com"
        with (
            patch.dict(os.environ, {
                "WORKIQ_ADMIN_GRAPH_TOKEN": "workiq-admin-token", "GRAPH_ACCESS_TOKEN": "publisher-token",
            }),
            patch.object(run_demo.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as child,
        ):
            with self.assertRaises(SystemExit):
                run_demo.main(["setup", "workiq-user", "--apply", "--confirm-tenant", M365])
            child.assert_not_called()
            self.assertEqual(run_demo.main(["setup", "workiq-user"]), 0)
            self.assertNotIn("GRAPH_ACCESS_TOKEN", child.call_args.kwargs["env"])
            os.environ["WORKIQ_ADMIN_GRAPH_TOKEN"] = "workiq-admin-token"
            self.assertEqual(run_demo.main([
                "setup", "workiq-user", "--apply", "--confirm-tenant", M365, "--confirm-user", user, "--share-samples",
            ]), 0)
        self.assertEqual(child.call_args.args[0][1:], [
            "-m", "tools.provision_workiq_user", "--confirm-user", user, "--share-samples",
            "--apply", "--confirm-tenant", M365,
        ])
        self.assertEqual(child.call_args.kwargs["env"]["WORKIQ_ADMIN_GRAPH_TOKEN"], "workiq-admin-token")
        self.assertEqual(child.call_args.kwargs["env"]["GRAPH_ACCESS_TOKEN"], "publisher-token")

    def test_workiq_billing_assignment_and_activation_only_forward_after_opt_in(self):
        self._configure_logins()
        flags = ["--enable-workiq", "--assign-billing-policy", WORKSPACE, "--billing-group", ONTOLOGY]
        with patch.object(run_demo.subprocess, "run", return_value=SimpleNamespace(returncode=2)) as child:
            with self.assertRaises(SystemExit):
                run_demo.main(["setup", "workiq-auth", "--check-existing", *flags])
            child.assert_not_called()
            self.assertEqual(run_demo.main([
                "setup", "workiq-auth", "--apply", "--confirm-tenant", M365,
                "--ack-preview-and-billing", *flags,
            ]), 2)
        self.assertEqual(child.call_args.args[0][1:], [
            "-m", "tools.provision_workiq_auth", "--ack-preview-and-billing", *flags,
            "--apply", "--confirm-tenant", M365,
        ])

    def test_workiq_billing_stage_requires_explicit_approval_and_never_uses_the_publisher_token(self):
        self._configure_logins()
        user = "query@example.com"
        with (
            patch.dict(os.environ, {"WORKIQ_ADMIN_GRAPH_TOKEN": "workiq-only", "GRAPH_ACCESS_TOKEN": "publisher-only"}),
            patch.object(run_demo.subprocess, "run", return_value=SimpleNamespace(returncode=2)) as child,
        ):
            stage = ["setup", "workiq-billing"]
            with self.assertRaises(SystemExit):
                run_demo.main([*stage, "--apply", "--confirm-tenant", M365, "--confirm-user", user])
            child.assert_not_called()
            self.assertEqual(run_demo.main(stage), 2)
            self.assertEqual(child.call_args.args[0][1:], ["-m", "tools.provision_workiq_billing"])
            os.environ["WORKIQ_ADMIN_GRAPH_TOKEN"] = "workiq-only"
            self.assertEqual(run_demo.main([
                *stage, "--apply", "--confirm-tenant", M365, "--confirm-user", user, "--ack-preview-and-billing",
            ]), 2)
        self.assertEqual(child.call_args.args[0][1:], [
            "-m", "tools.provision_workiq_billing", "--confirm-user", user, "--ack-preview-and-billing",
            "--apply", "--confirm-tenant", M365,
        ])
        for invocation in child.call_args_list:
            self.assertEqual(invocation.kwargs["env"]["WORKIQ_ADMIN_GRAPH_TOKEN"], "workiq-only")
            self.assertNotIn("GRAPH_ACCESS_TOKEN", invocation.kwargs["env"])

    def test_billing_id_discovery_is_routed_to_billing_without_apply_or_publisher_credentials(self):
        discovery = ["--discover-ids", "group", "--billing-group-name", "Approved AlexW billing"]
        with (
            patch.dict(os.environ, {"WORKIQ_ADMIN_GRAPH_TOKEN": "workiq-only", "GRAPH_ACCESS_TOKEN": "publisher-only"}),
            patch.object(run_demo.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as child,
        ):
            for args in (["setup", "workiq-user", *discovery], ["setup", "workiq-billing", "--apply", *discovery]):
                with self.assertRaises(SystemExit):
                    run_demo.main(args)
            child.assert_not_called()
            self.assertEqual(run_demo.main(["setup", "workiq-billing", *discovery]), 0)
        self.assertEqual(child.call_args.args[0][1:], ["-m", "tools.provision_workiq_billing", *discovery])
        self.assertEqual(child.call_args.kwargs["env"]["WORKIQ_ADMIN_GRAPH_TOKEN"], "workiq-only")
        self.assertNotIn("GRAPH_ACCESS_TOKEN", child.call_args.kwargs["env"])

    def test_opted_in_billing_has_its_own_report_and_gates_live_track4(self):
        self._configure_logins()
        user = "query@example.com"
        for status in ("blocked", "ready"):
            reports = self.root / status
            approvals = ["--confirm-tenant", M365, "--confirm-user", user, "--ack-preview-and-billing"]
            args = ["run", "--apply", "--apply-workiq-billing", *approvals, "--output-dir", str(reports)]

            def verify(module, parameters, environ):
                self.assertNotIn("WORKIQ_ADMIN_GRAPH_TOKEN", os.environ)
                if module == "provision_workiq_billing":
                    self.assertEqual(environ["WORKIQ_ADMIN_GRAPH_TOKEN"], "workiq-only")
                    self.assertNotIn("GRAPH_ACCESS_TOKEN", environ)
                    self.assertEqual(parameters, ["--apply", *approvals])
                    return {"status": status}
                self.assertNotIn("WORKIQ_ADMIN_GRAPH_TOKEN", environ)
                if module == "run_track4_demo":
                    self.assertEqual("--preflight-only" in parameters, status == "blocked")
                    self.assertNotIn("--prepare-knowledge", parameters)
                    return {"status": "ready" if status == "blocked" else "succeeded"}
                return {"status": "succeeded"}

            with (
                self.subTest(status=status),
                patch.dict(os.environ, {
                    "WORKIQ_ADMIN_GRAPH_TOKEN": "workiq-only", "GRAPH_ACCESS_TOKEN": "publisher-only",
                    "IQ_WORKIQ_ACCOUNT": user,
                }),
                patch.object(run_demo, "_m365_config"),
                patch.object(run_demo, "_prepare_track", return_value=({"status": "reused"}, None)) as prepare,
                patch.object(run_demo, "_live_stage", side_effect=verify) as live,
            ):
                self.assertEqual(run_demo.main(args), 1 if status == "blocked" else 0)
                self.assertEqual(prepare.call_count, 3 if status == "blocked" else 4)
                self.assertEqual([seen.args[0] for seen in live.call_args_list], [
                    "verify_fabric", "verify_m365", "run_track3_daily_briefing",
                    "provision_workiq_billing", "run_track4_demo",
                ])
                report = json.loads(next(reports.glob("*/verification.json")).read_text())
                self.assertEqual(report["workiqBilling"]["status"], status)
                billing_report = Path(report["workiqBilling"]["report"])
                self.assertEqual(json.loads(billing_report.read_text())["status"], status)
                self.assertEqual(billing_report.stat().st_mode & 0o077, 0)
                self.assertEqual(report["track4Mode"], "preflight-only" if status == "blocked" else "live")

    def test_post_login_run_checks_independent_tracks_after_a_fabric_block(self):
        self._configure_logins()
        reports = self.root / "reports"
        with (
            patch.object(run_demo, "_prepare_track", side_effect=[
                ValueError("Fabric unavailable"), *[({"status": "reused"}, None)] * 3,
            ]),
            patch.object(run_demo, "_m365_config"),
            patch.object(run_demo, "_live_stage", side_effect=[
                {"status": "blocked"}, {"status": "succeeded"}, {"status": "succeeded"}, {"status": "blocked"},
            ]) as verify,
        ):
            self.assertEqual(run_demo.main(["run", "--apply", "--output-dir", str(reports)]), 1)
        self.assertEqual(verify.call_count, 4)
        self.assertNotIn("--prepare-knowledge", verify.call_args.args[1])
        report = json.loads(next(reports.glob("*/verification.json")).read_text())
        self.assertEqual(report["setup"]["track1"]["error"], "Fabric unavailable")
        self.assertEqual(report["tracks"]["track3"]["status"], "succeeded")

    def test_post_login_run_requires_explicit_write_opt_in(self):
        with patch.object(env_config, "load_env") as load_env, self.assertRaises(SystemExit) as error:
            run_demo.main(["run"])
        self.assertEqual(error.exception.code, 2)
        load_env.assert_not_called()

    def test_m365_preparation_reuses_only_current_content_with_existing_consent(self):
        self._configure_logins()
        env_config.load_env()
        inputs = run_demo.auth.TRACK2_CONFIG
        setup = json.loads(inputs.read_text()) | {"teamDisplayName": "Dedicated Demo"}
        inputs.write_text(json.dumps(setup), encoding="utf-8")
        provision, publisher = run_demo.provision_m365, run_demo.publish_m365
        output = self.root / "publish-config.json"
        target = provision._build_publish_config(
            setup, "sp-drive", "od-drive", "team",
            {name: name for name in provision.CHANNELS},
        )
        items = publisher._catalog()
        receipts = {item["id"]: {"source": item["source"], "completed": True} for item in items}
        with (
            patch.object(provision, "PUBLISH_CONFIG_PATH", output),
            patch.object(publisher, "_load_state", side_effect=[{"items": {}}, {
                "items": receipts, "context": publisher._state_context(target),
                "contentVersion": publisher.m365_content.VERSION,
            }, {"items": receipts, "context": publisher._state_context(target)}]),
            patch.object(run_demo.check_demo, "_check_track2"),
            patch.object(run_demo.m365_auth, "publisher_token", return_value="token") as auth,
            patch.object(run_demo.m365_auth, "publisher_profile", return_value={"userPrincipalName": setup["publisherUpn"]}),
            patch.object(provision, "_provision_with_lock", return_value=target) as resources,
            patch.object(publisher, "_publish_with_lock") as publish,
        ):
            self.assertEqual(run_demo._prepare_m365(True)[0]["status"], "applied")
            self.assertEqual(run_demo._prepare_m365(True), ({"status": "reused"}, None))
            with self.assertRaisesRegex(live_demo.LiveServiceError, "predate the corrected"):
                run_demo._prepare_m365(True)
        auth.assert_called_once()
        self.assertEqual(auth.call_args.kwargs, {"interactive": True, "existing_consent": True})
        resources.assert_called_once_with(setup, "token")
        publish.assert_called_once_with(target, items, "token", setup["publisherUpn"])
        self.assertEqual(json.loads(output.read_text()), target)

    def test_m365_preparation_stops_before_writes_without_an_approved_token(self):
        self._configure_logins()
        env_config.load_env()
        inputs = run_demo.auth.TRACK2_CONFIG
        setup = json.loads(inputs.read_text()) | {"teamDisplayName": "Dedicated Demo"}
        inputs.write_text(json.dumps(setup), encoding="utf-8")
        with (
            patch.object(run_demo.provision_m365, "PUBLISH_CONFIG_PATH", self.root / "missing.json"),
            patch.object(run_demo.publish_m365, "_load_state", return_value={"items": {}}),
            patch.object(run_demo.check_demo, "_check_track2"),
            patch.object(run_demo.m365_auth, "publisher_token", side_effect=live_demo.LiveServiceError("consent_required")),
            patch.object(run_demo.provision_m365, "_provision_with_lock") as resources,
            patch.object(run_demo.publish_m365, "_publish_with_lock") as publish,
        ):
            with self.assertRaisesRegex(live_demo.LiveServiceError, "consent_required"):
                run_demo._prepare_m365(True)
        resources.assert_not_called()
        publish.assert_not_called()

    def test_check_validates_shipped_package_without_reading_local_dotenv(self):
        self.env.write_text("invalid .env", encoding="utf-8")
        with patch.object(run_demo.subprocess, "run") as process:
            self.assertEqual(run_demo.main(["check"]), 0)
        process.assert_not_called()

    def test_check_accepts_explicit_named_markdown_anchors(self):
        (self.root / "README.md").write_text(
            '<a name="runtime"></a>\n## 실행 환경\n[Runtime](#runtime)\n', encoding="utf-8",
        )
        self.assertEqual(check_demo._check_docs(self.root), 1)

    def test_check_rejects_broken_local_sections_but_ignores_fenced_examples(self):
        (self.root / "README.md").write_text(
            '```md\n[example](missing.md)\n<a name="missing"></a>\n```\n[section](README.md#missing)\n',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "missing section"):
            check_demo._check_docs(self.root)

    def test_check_requires_english_word_copy_in_the_matching_directory(self):
        generated = self.root / "generated"
        original = generated / "onedrive" / "Briefings" / "Sample.docx"
        original.parent.mkdir(parents=True)
        original.touch()
        english = self.root / "en"
        other_source = english / "sharepoint" / "Briefings" / "Sample.en.docx"
        other_source.parent.mkdir(parents=True)
        other_source.touch()
        with self.assertRaisesRegex(ValueError, r"missing=.*onedrive/Briefings/Sample\.en\.docx"):
            check_demo._check_word_translations(generated, english)


if __name__ == "__main__":
    unittest.main()
