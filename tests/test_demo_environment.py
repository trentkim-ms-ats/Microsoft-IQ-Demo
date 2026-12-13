import argparse
import base64
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import demo_environment as environment, env_config, provision_m365, setup_demo
from tools import provision_workiq_billing as billing_setup

AZURE = "00000000-0000-0000-0000-000000000001"
M365 = "00000000-0000-0000-0000-000000000002"
SUBSCRIPTION = "00000000-0000-0000-0000-000000000003"
QUERY_OID = "00000000-0000-0000-0000-000000000004"
SETTINGS = {
    "IQ_AZURE_TENANT_ID": AZURE, "IQ_M365_TENANT_ID": M365,
    "IQ_AZURE_ACCOUNT": "azure@example.test", "IQ_M365_ACCOUNT": "publisher@example.test",
    "IQ_M365_ADMIN_ACCOUNT": "admin@example.test",
}


class DemoEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "checkout"
        (self.root / "track2").mkdir(parents=True)
        self.addCleanup(patch.stopall)
        patch.object(environment, "ROOT", self.root).start()
        patch.object(env_config, "DEFAULT_PATH", self.root / ".env").start()

    def initialize(self):
        return environment.initialize(SETTINGS, "new-demo", self.base / "new-cache")

    def _existing_b_profile(self):
        self.initialize()
        old = {
            "IQ_FABRIC_TENANT_ID": SUBSCRIPTION, "IQ_FABRIC_ACCOUNT": "old-b@example.test",
            "IQ_FABRIC_AZURE_CONFIG_DIR": str(self.base / "old-b-cache"),
            "IQ_SEARCH_USE_FABRIC_IDENTITY": "true", "IQ_SEARCH_SUBSCRIPTION": SUBSCRIPTION,
        }
        env_config.write_env_defaults(old, environ={}, fill_empty=True)
        return old

    def test_replacing_b_profile_preserves_a_m365_bytes_and_old_cache(self):
        old = self._existing_b_profile()
        Path(old["IQ_FABRIC_AZURE_CONFIG_DIR"]).mkdir()
        before = (self.root / ".env").read_bytes()
        publisher = (self.root / environment.STATE_FILES[1]).read_bytes()
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(environment.auth.AzureDemoIdentity, "token", return_value="token"),
            patch.object(environment.live_demo, "_json_request", return_value={"value": []}),
            patch.object(environment, "_select_search_subscription", return_value=QUERY_OID),
            patch("builtins.input", return_value="y"),
            patch.object(environment.sys, "stderr", io.StringIO()),
        ):
            result = environment.configure_fabric(M365, "new-b@example.test", self.base / "new-b-cache", replace=True)
        saved = {}
        env_config.load_env(environ=saved)
        self.assertEqual(saved["IQ_FABRIC_TENANT_ID"], M365)
        self.assertEqual(saved["IQ_FABRIC_ACCOUNT"], "new-b@example.test")
        self.assertEqual(saved["IQ_SEARCH_SUBSCRIPTION"], QUERY_OID)
        changed = {*environment.auth.FABRIC_IDENTITY_KEYS, "IQ_SEARCH_SUBSCRIPTION"}
        keep = lambda data: b"".join(line for line in data.splitlines(keepends=True)
                                     if line.split(b"=", 1)[0].decode() not in changed)
        self.assertEqual(keep((self.root / ".env").read_bytes()), keep(before))
        self.assertEqual((self.root / environment.STATE_FILES[1]).read_bytes(), publisher)
        self.assertTrue(Path(old["IQ_FABRIC_AZURE_CONFIG_DIR"]).is_dir())
        self.assertEqual((self.root / ".env").stat().st_mode & 0o777, 0o600)
        self.assertFalse(result["workspaceReady"])

    def test_cancelled_b_replacement_preserves_the_original_profile(self):
        self._existing_b_profile()
        before = (self.root / ".env").read_bytes()
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(environment.auth.AzureDemoIdentity, "token", return_value="token"),
            patch.object(environment.live_demo, "_json_request", return_value={"value": []}),
            patch.object(environment, "_select_search_subscription", return_value=""),
            patch("builtins.input", return_value="no"),
            patch.object(environment.sys, "stderr", io.StringIO()),
            self.assertRaisesRegex(ValueError, "cancelled"),
        ):
            environment.configure_fabric(M365, "new-b@example.test", self.base / "new-b-cache", replace=True)
        self.assertEqual((self.root / ".env").read_bytes(), before)

    def test_b_replacement_blocks_deployed_targets_or_the_same_unavailable_account_before_access(self):
        old = self._existing_b_profile()
        before = (self.root / ".env").read_bytes()
        with patch.dict(os.environ, {}, clear=True), patch.object(
            environment.auth.AzureDemoIdentity, "token"
        ) as token:
            with self.assertRaisesRegex(ValueError, "different B account"):
                environment.configure_fabric(SUBSCRIPTION, old["IQ_FABRIC_ACCOUNT"], self.base / "new-cache", replace=True)
            with patch.dict(os.environ, {"IQ_SEARCH_PRINCIPAL_ID": QUERY_OID}):
                with self.assertRaisesRegex(ValueError, "reconciliation"):
                    environment.configure_fabric(M365, "new-b@example.test", self.base / "new-cache", replace=True)
            token.assert_not_called()
        self.assertEqual((self.root / ".env").read_bytes(), before)

    def test_b_replacement_refuses_a_profile_changed_while_browser_login_was_pending(self):
        old = self._existing_b_profile()
        with patch.dict(os.environ, {}, clear=True), patch.object(
            environment.auth.AzureDemoIdentity, "token"
        ) as token:
            with self.assertRaisesRegex(ValueError, "changed during login"):
                environment.configure_fabric(
                    M365, "new-b@example.test", self.base / "new-cache", replace=True,
                    expected_profile=old | {"IQ_FABRIC_ACCOUNT": "previous-b@example.test"},
                )
            token.assert_not_called()

    def test_replacement_cli_launches_fresh_login_and_passes_the_original_snapshot(self):
        old = self._existing_b_profile()
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(environment.sys.stdin, "isatty", return_value=True),
            patch.object(environment.Path, "home", return_value=self.base),
            patch.object(environment, "_login_identity", return_value=(M365, "new-b@example.test", QUERY_OID, QUERY_OID)) as login,
            patch.object(environment, "configure_fabric", return_value={"status": "configured"}) as configure,
            patch.object(environment.sys, "stdout", io.StringIO()),
        ):
            self.assertEqual(environment.main(["login-fabric", "--replace"]), 0)
        self.assertEqual(login.call_args.args[0], "Fabric only")
        self.assertEqual(configure.call_args.args[:2], (M365, "new-b@example.test"))
        self.assertTrue(configure.call_args.kwargs["replace"])
        self.assertEqual(configure.call_args.kwargs["expected_profile"], old)
        self.assertEqual(configure.call_args.args[2], login.call_args.args[1])

    def test_b_subscription_selection_uses_arm_and_only_enabled_subscriptions_in_that_tenant(self):
        identity = Mock(tenant=M365)
        pages = [
            {"value": [{"tenantId": AZURE, "state": "Enabled", "subscriptionId": AZURE}],
             "nextLink": "https://management.azure.com/subscriptions?api-version=2022-12-01&skip=1"},
            {"value": [
                {"tenantId": M365, "state": "Disabled", "subscriptionId": SUBSCRIPTION},
                {"tenantId": M365, "state": "Enabled", "subscriptionId": QUERY_OID, "displayName": "Actual B"},
            ]},
        ]
        with patch.object(environment.live_demo, "_json_request", side_effect=pages), patch.object(
            environment.sys, "stderr", io.StringIO()
        ):
            self.assertEqual(environment._select_search_subscription(identity), QUERY_OID)
        identity.verify_cli.assert_called_once_with(QUERY_OID)
        identity.verify_cli.reset_mock()
        with patch.object(environment.live_demo, "_json_request", return_value={"value": []}), patch.object(
            environment.sys, "stderr", io.StringIO()
        ):
            self.assertEqual(environment._select_search_subscription(identity), "")
        identity.verify_cli.assert_not_called()

    def test_b_subscription_pagination_never_forwards_a_token_to_another_host(self):
        with patch.object(environment.live_demo, "_json_request", return_value={
            "value": [], "nextLink": "https://untrusted.example/subscriptions",
        }) as request:
            with self.assertRaisesRegex(ValueError, "safely"):
                environment._select_search_subscription(Mock(tenant=M365))
        self.assertEqual(request.call_count, 1)

    def test_fabric_configuration_keeps_azure_m365_and_selects_only_capacity_backed_shared_workspace(self):
        self.initialize()
        before = (self.root / ".env").read_text()
        publisher = (self.root / environment.STATE_FILES[1]).read_bytes()
        cache = self.base / "fabric-cache"
        pages = [
            {"value": [{"id": M365, "type": "Personal", "capacityId": AZURE}], "continuationToken": "next"},
            {"value": [{"id": SUBSCRIPTION, "displayName": "Fabric demo", "type": "Workspace", "capacityId": AZURE}]},
        ]
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(environment.auth.AzureDemoIdentity, "token", return_value="token"),
            patch.object(environment.live_demo, "_json_request", side_effect=pages),
            patch("builtins.input", return_value="y"),
            patch.object(environment.sys, "stderr", io.StringIO()),
        ):
            result = environment.configure_fabric(M365, "fabric@example.test", cache)
        values = {}
        env_config.load_env(environ=values)
        self.assertEqual(values["IQ_AZURE_TENANT_ID"], AZURE)
        self.assertEqual(values["IQ_M365_TENANT_ID"], M365)
        self.assertEqual(values["IQ_FABRIC_ACCOUNT"], "fabric@example.test")
        self.assertEqual(values["FABRIC_WORKSPACE_ID"], SUBSCRIPTION)
        self.assertTrue(result["workspaceReady"])
        self.assertEqual((self.root / environment.STATE_FILES[1]).read_bytes(), publisher)
        self.assertEqual((self.root / ".env").stat().st_mode & 0o777, 0o600)
        saved = (self.root / ".env").read_bytes()
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "already saved"):
                environment.configure_fabric(M365, "other@example.test", cache)
        self.assertEqual((self.root / ".env").read_bytes(), saved)
        self.assertNotEqual(before.encode(), saved)

    def test_failed_or_cancelled_fabric_discovery_never_changes_settings(self):
        self.initialize()
        before = (self.root / ".env").read_bytes()
        for response, answer in (({"value": []}, "no"), ({"value": "invalid"}, "y")):
            with (
                self.subTest(response=response),
                patch.dict(os.environ, {}, clear=True),
                patch.object(environment.auth.AzureDemoIdentity, "token", return_value="token"),
                patch.object(environment.live_demo, "_json_request", return_value=response),
                patch("builtins.input", return_value=answer),
                patch.object(environment.sys, "stderr", io.StringIO()),
                self.assertRaises(ValueError),
            ):
                environment.configure_fabric(M365, "fabric@example.test", self.base / "fabric-cache")
            self.assertEqual((self.root / ".env").read_bytes(), before)

    def test_personal_workspace_saves_identity_only_and_backup_preserves_fabric_context(self):
        self.initialize()
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(environment.auth.AzureDemoIdentity, "token", return_value="token"),
            patch.object(environment.live_demo, "_json_request", return_value={
                "value": [{"id": SUBSCRIPTION, "type": "Personal", "capacityId": AZURE}],
            }),
            patch("builtins.input", return_value="y"),
            patch.object(environment.sys, "stderr", io.StringIO()),
        ):
            result = environment.configure_fabric(M365, "fabric@example.test", self.base / "fabric-cache")
        values = {}
        env_config.load_env(environ=values)
        self.assertFalse(result["workspaceReady"])
        self.assertEqual(values["FABRIC_WORKSPACE_ID"], "")
        self.assertEqual(values["IQ_FABRIC_ACCOUNT"], "fabric@example.test")
        bundle = self.base / "backup.json"
        environment.backup(bundle)
        saved = json.loads(bundle.read_text())
        self.assertEqual(saved["context"]["IQ_FABRIC_TENANT_ID"], M365)
        self.assertEqual(saved["context"]["IQ_FABRIC_ACCOUNT"], "fabric@example.test")
        self.assertFalse(saved["credentialsIncluded"])
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(environment.sys.stdin, "isatty", return_value=True),
            patch.object(environment, "_login_identity") as login,
            self.assertRaisesRegex(ValueError, "tools.run_demo login fabric"),
        ):
            environment.login_fabric()
        login.assert_not_called()

    def test_initialization_creates_nonsecret_settings_with_separate_new_caches(self):
        self.initialize()
        values = {}
        env_config.load_env(environ=values)
        self.assertEqual(values["IQ_AZURE_ACCOUNT"], SETTINGS["IQ_AZURE_ACCOUNT"])
        self.assertEqual(len({values[key] for key in (
            "AZURE_CONFIG_DIR", "IQ_M365_AZURE_CONFIG_DIR", "IQ_M365_ADMIN_AZURE_CONFIG_DIR",
        )}), 3)
        self.assertEqual((self.root / ".env").stat().st_mode & 0o777, 0o600)
        self.assertFalse(values["IQ_WORKIQ_PREVIEW_ACK"])
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.initialize()

    def test_initialization_refuses_old_configuration_and_credential_fields(self):
        with self.assertRaises(ValueError):
            environment.initialize(SETTINGS | {"password": "do-not-store"}, "new-demo", self.base / "cache")
        with patch.dict(os.environ, {"AZURE_CONFIG_DIR": "/old/profile"}):
            with self.assertRaisesRegex(ValueError, "process settings"):
                environment.initialize(SETTINGS, "new-demo", self.base / "cache")
        self.assertFalse((self.base / "cache").exists())
        (self.root / ".env").write_text("IQ_AZURE_ACCOUNT=old@example.test\n")
        with self.assertRaisesRegex(ValueError, "already has local"):
            environment.initialize(SETTINGS, "new-demo", self.base / "cache")
        self.assertEqual((self.root / ".env").read_text(), "IQ_AZURE_ACCOUNT=old@example.test\n")

    def test_login_initialization_discovers_and_saves_verified_profiles_without_json(self):
        profiles = {
            "azure": {"tenantId": AZURE, "id": SUBSCRIPTION, "state": "Enabled",
                      "user": {"type": "user", "name": SETTINGS["IQ_AZURE_ACCOUNT"]}},
            "publisher": {"tenantId": M365, "id": M365,
                          "user": {"type": "user", "name": SETTINGS["IQ_M365_ACCOUNT"]}},
            "admin": {"tenantId": M365, "id": M365,
                      "user": {"type": "user", "name": SETTINGS["IQ_M365_ADMIN_ACCOUNT"]}},
            "query": {"tenantId": M365, "id": M365,
                      "user": {"type": "user", "name": "query@example.test"}},
        }

        def cli(*args, env):
            profile = profiles[Path(env["AZURE_CONFIG_DIR"]).name]
            if args[:2] == ("account", "list"):
                return [profile]
            if args[:2] == ("account", "show"):
                return profile
            self.assertEqual(args[:2], ("account", "get-access-token"))
            claims = {"tid": profile["tenantId"], "upn": profile["user"]["name"],
                      "oid": QUERY_OID if Path(env["AZURE_CONFIG_DIR"]).name == "query" else profile["id"]}
            return "eyJhbGciOiJub25lIn0." + base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=") + ".signature"

        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(environment.sys.stdin, "isatty", return_value=True),
            patch.object(environment.sys, "stderr", io.StringIO()),
            patch.object(environment.subprocess, "run", return_value=Mock(returncode=0)) as process,
            patch.object(environment.auth, "cli_json", side_effect=cli),
            patch("builtins.input", return_value="yes"),
        ):
            result = environment.initialize_with_login("new-demo", self.base / "new-cache")
        values = {}
        env_config.load_env(environ=values)
        for key, value in SETTINGS.items():
            self.assertEqual(values[key], value)
        self.assertEqual(values["AZURE_OPENAI_SUBSCRIPTION"], SUBSCRIPTION)
        self.assertEqual(values["FABRIC_WORKSPACE_ID"], "")
        self.assertEqual(values["IQ_WORKIQ_PROVISIONING_CLIENT_ID"], "")
        self.assertFalse(result["credentialsIncluded"])
        self.assertEqual(len(result["authenticatedProfiles"]), 4)
        self.assertEqual(values["IQ_WORKIQ_ACCOUNT"], "query@example.test")
        self.assertEqual(values["IQ_WORKIQ_USER_OID"], QUERY_OID)
        self.assertNotEqual(values["IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR"], values["IQ_M365_ADMIN_AZURE_CONFIG_DIR"])
        logins = [call for call in process.call_args_list if call.args[0][1] == "login"]
        self.assertEqual(len(logins), 4)
        self.assertEqual(len({call.kwargs["env"]["AZURE_CONFIG_DIR"] for call in logins}), 4)
        self.assertIn("--allow-no-subscriptions", logins[-1].args[0])
        self.assertIn(M365, logins[-1].args[0])
        self.assertNotIn("signature", (self.root / ".env").read_text())
        self.assertEqual((self.root / ".env").stat().st_mode & 0o777, 0o600)
        with (
            patch.object(environment, "initialize_with_login", return_value=result) as bootstrap,
            patch.object(environment.sys, "stdout", io.StringIO()),
        ):
            self.assertEqual(environment.main(["init", "--login", "--name", "new-demo"]), 0)
        self.assertEqual(bootstrap.call_args.args[0], "new-demo")
        self.assertEqual(bootstrap.call_args.args[1].parent, Path.home() / ".cache/microsoft-iq-demo")

    def test_login_initialization_never_overwrites_or_uses_process_overrides(self):
        with (
            patch.object(environment.sys.stdin, "isatty", return_value=True),
            patch.object(environment, "_login_identity") as login,
        ):
            with patch.dict(os.environ, {"AZURE_CONFIG_DIR": "/old/profile"}):
                with self.assertRaisesRegex(ValueError, "process settings"):
                    environment.initialize_with_login("new-demo", self.base / "new-cache")
            self.assertFalse((self.base / "new-cache").exists())
            (self.root / ".env").write_text("# existing settings\n")
            with self.assertRaisesRegex(ValueError, "already has local"):
                environment.initialize_with_login("new-demo", self.base / "new-cache")
        login.assert_not_called()
        self.assertEqual((self.root / ".env").read_text(), "# existing settings\n")

    def test_query_login_rejects_reused_identity_wrong_tenant_and_cancellation(self):
        for label, query in (
            ("publisher", (M365, SETTINGS["IQ_M365_ACCOUNT"], M365, QUERY_OID)),
            ("admin-alias", (M365, "alias@example.test", M365, M365)),
            ("wrong-tenant", (AZURE, "query@example.test", AZURE, QUERY_OID)),
            ("cancel", KeyboardInterrupt()),
        ):
            logins = [
                (AZURE, SETTINGS["IQ_AZURE_ACCOUNT"], SUBSCRIPTION, AZURE),
                (M365, SETTINGS["IQ_M365_ACCOUNT"], M365, M365),
                (M365, SETTINGS["IQ_M365_ADMIN_ACCOUNT"], M365, M365),
                query,
            ]
            with (
                self.subTest(label=label),
                patch.dict(os.environ, {}, clear=True),
                patch.object(environment.sys.stdin, "isatty", return_value=True),
                patch.object(environment, "_login_identity", side_effect=logins),
                patch("builtins.input") as confirm,
            ):
                with self.assertRaisesRegex(ValueError, "No demo configuration was saved"):
                    environment.initialize_with_login("new-demo", self.base / ("query-" + label))
                confirm.assert_not_called()
                self.assertFalse((self.root / ".env").exists())
                self.assertFalse((self.root / environment.STATE_FILES[1]).exists())

    def test_login_requires_an_interactive_terminal(self):
        with patch.object(environment.sys.stdin, "isatty", return_value=False):
            with self.assertRaisesRegex(ValueError, "interactive terminal"):
                environment.initialize_with_login("new-demo", self.base / "new-cache")
        self.assertFalse((self.base / "new-cache").exists())

    def test_cancelled_or_failed_login_leaves_no_demo_configuration(self):
        for failure in ("declined", "interrupted", "failed"):
            with (
                self.subTest(failure=failure),
                patch.dict(os.environ, {}, clear=True),
                patch.object(environment.sys.stdin, "isatty", return_value=True),
                patch.object(environment.sys, "stderr", io.StringIO()),
                patch.object(environment, "_login_identity", side_effect=[
                    (AZURE, SETTINGS["IQ_AZURE_ACCOUNT"], SUBSCRIPTION, AZURE),
                    (M365, SETTINGS["IQ_M365_ACCOUNT"], M365, M365),
                    (M365, SETTINGS["IQ_M365_ADMIN_ACCOUNT"], M365, M365),
                    (M365, "query@example.test", M365, QUERY_OID),
                ]) as login,
                patch("builtins.input", return_value="no", side_effect=KeyboardInterrupt if failure == "interrupted" else None),
            ):
                if failure == "failed":
                    login.side_effect = ValueError("Sign-in failed")
                with self.assertRaisesRegex(ValueError, "No demo configuration was saved"):
                    environment.initialize_with_login("new-demo", self.base / ("cache-" + failure))
                self.assertFalse((self.root / ".env").exists())
                self.assertFalse((self.root / environment.STATE_FILES[1]).exists())

    def test_login_accepts_same_tenant_and_checks_token_identity(self):
        profile = {"tenantId": AZURE, "id": SUBSCRIPTION, "state": "Enabled",
                   "user": {"type": "user", "name": SETTINGS["IQ_AZURE_ACCOUNT"]}}
        with (
            patch.object(environment.sys, "stderr", io.StringIO()),
            patch.object(environment, "_cli_command"),
            patch.object(environment.auth, "cli_json", side_effect=[[profile], profile, "token"]),
            patch.object(environment.auth, "token_claims", return_value={
                "tid": AZURE, "upn": SETTINGS["IQ_AZURE_ACCOUNT"], "oid": AZURE,
            }),
        ):
            self.assertEqual(
                environment._login_identity("M365 publisher", self.base / "same-tenant", tenant=AZURE),
                (AZURE, SETTINGS["IQ_AZURE_ACCOUNT"], SUBSCRIPTION, AZURE),
            )
        with (
            patch.object(environment.sys, "stderr", io.StringIO()),
            patch.object(environment, "_cli_command"),
            patch.object(environment.auth, "cli_json", side_effect=[[profile], profile, "not-a-token"]),
            patch.object(environment.auth, "token_claims", return_value={"tid": M365, "upn": SETTINGS["IQ_AZURE_ACCOUNT"]}),
        ):
            with self.assertRaisesRegex(ValueError, "token does not match"):
                environment._login_identity("Azure", self.base / "wrong-token", azure=True)
        with self.assertRaisesRegex(ValueError, "application identity"):
            environment._profile_identity(profile | {"user": {"type": "servicePrincipal", "name": SUBSCRIPTION}})
        with (
            patch.object(environment.sys, "stderr", io.StringIO()),
            patch.object(environment, "_cli_command"),
            patch.object(environment.auth, "cli_json", return_value=[profile]),
        ):
            with self.assertRaisesRegex(ValueError, "required tenant"):
                environment._login_identity("M365 admin", self.base / "wrong-admin", tenant=M365)

    def test_single_tenant_bootstrap_roundtrip_and_plan_keep_query_user_separate(self):
        operator = "operator@example.test"
        identities = [
            (AZURE, operator, SUBSCRIPTION, AZURE),
            (AZURE, operator, SUBSCRIPTION, AZURE),
            (AZURE, operator, SUBSCRIPTION, AZURE),
            (AZURE, "query@example.test", SUBSCRIPTION, QUERY_OID),
        ]
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(environment.sys.stdin, "isatty", return_value=True),
            patch.object(environment.sys, "stderr", io.StringIO()),
            patch.object(environment, "_login_identity", side_effect=identities),
            patch("builtins.input", return_value="yes"),
        ):
            environment.initialize_with_login("single-demo", self.base / "single-cache")
        values = {}
        env_config.load_env(environ=values)
        self.assertEqual(values["IQ_AZURE_TENANT_ID"], values["IQ_M365_TENANT_ID"])
        self.assertEqual(values["IQ_WORKIQ_USER_OID"], QUERY_OID)
        backup = self.base / "single-state.json"
        environment.backup(backup)
        environment.restore(backup, AZURE, AZURE)
        args = argparse.Namespace(enable_workiq=False, grant_workiq_consent=False,
                                  existing_team_id=None, license_sku=None, usage_location=None,
                                  create_billing_group=None)
        plan = setup_demo.plan(args, values)
        self.assertEqual(plan["context"]["IQ_M365_TENANT_ID"], AZURE)
        self.assertEqual(plan["steps"][-1]["command"][-1], "--include-native-workiq")

    def test_login_selects_an_enabled_subscription_without_guessing(self):
        profile = {"tenantId": AZURE, "id": SUBSCRIPTION, "state": "Enabled",
                   "user": {"type": "user", "name": SETTINGS["IQ_AZURE_ACCOUNT"]}}
        second = profile | {"id": M365}
        with (
            patch.object(environment.sys, "stderr", io.StringIO()),
            patch.object(environment, "_cli_command") as command,
            patch.object(environment.auth, "cli_json", side_effect=[[profile, second], second, "token"]),
            patch.object(environment.auth, "token_claims", return_value={"tid": AZURE, "upn": SETTINGS["IQ_AZURE_ACCOUNT"], "oid": AZURE}),
            patch("builtins.input", return_value="2"),
        ):
            selected = environment._login_identity("Azure", self.base / "selection", azure=True)
        self.assertEqual(selected[2], M365)
        self.assertEqual(command.call_args.args, ("account", "set", "--subscription", M365))
        with (
            patch.object(environment.sys, "stderr", io.StringIO()),
            patch.object(environment, "_cli_command") as command,
            patch.object(environment.auth, "cli_json", return_value=[profile, second]),
            patch("builtins.input", return_value=""),
        ):
            with self.assertRaisesRegex(ValueError, "no default"):
                environment._login_identity("Azure", self.base / "no-selection", azure=True)
        self.assertEqual(command.call_count, 1)
        with (
            patch.object(environment.sys, "stderr", io.StringIO()),
            patch.object(environment, "_cli_command"),
            patch.object(environment.auth, "cli_json", return_value=[profile | {"state": "Disabled"}]),
        ):
            with self.assertRaisesRegex(ValueError, "No enabled subscription"):
                environment._login_identity("Azure", self.base / "disabled", azure=True)

    def test_backup_restore_roundtrip_checks_tenants_paths_and_private_permissions(self):
        self.initialize()
        backup = self.base / "state.json"
        environment.backup(backup)
        original = (self.root / ".env").read_text()
        self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
        (self.root / ".env").unlink()
        (self.root / environment.STATE_FILES[1]).unlink()
        with self.assertRaisesRegex(ValueError, "confirmed tenants"):
            environment.restore(backup, M365, AZURE)
        self.assertFalse((self.root / ".env").exists())
        environment.restore(backup, AZURE, M365)
        self.assertEqual((self.root / ".env").read_text(), original)
        bundle = json.loads(backup.read_text())
        bundle["files"]["../../outside"] = bundle["files"][".env"]
        backup.write_text(json.dumps(bundle))
        with self.assertRaisesRegex(ValueError, "paths"):
            environment.restore(backup, AZURE, M365)

    def test_restore_refuses_tampering_or_conflicting_state_without_partial_writes(self):
        self.initialize()
        backup = self.base / "state.json"
        environment.backup(backup)
        bundle = json.loads(backup.read_text())
        bundle["files"][".env"]["content"] += "# altered\n"
        backup.write_text(json.dumps(bundle))
        with self.assertRaisesRegex(ValueError, "checksum"):
            environment.restore(backup, AZURE, M365)
        backup.unlink()
        environment.backup(backup)
        provision = self.root / environment.STATE_FILES[1]
        provision.write_text("{}")
        before = (self.root / ".env").read_text()
        with self.assertRaisesRegex(ValueError, "nothing was restored"):
            environment.restore(backup, AZURE, M365)
        self.assertEqual((self.root / ".env").read_text(), before)
        self.assertEqual(provision.read_text(), "{}")

    def test_inventory_does_not_authorize_deletion_or_call_services(self):
        self.initialize()
        with patch.object(environment.live_demo, "_json_request") as service:
            result = environment.inventory()
        service.assert_not_called()
        self.assertFalse(result["cloudChanges"])
        self.assertFalse(result["deletionAuthorized"])

    def test_existing_named_team_blocks_implicit_duplicate_and_can_be_explicitly_adopted(self):
        config = {"teamDisplayName": "Demo"}
        state = {"team": {}}
        with (
            patch.object(provision_m365, "_collection", return_value=[{"id": AZURE, "displayName": "Demo"}]),
            patch.object(provision_m365, "_request") as request,
            self.assertRaisesRegex(provision_m365.LiveServiceError, "existing-team-id"),
        ):
            provision_m365._ensure_team(config, {"id": M365}, state, "token")
        request.assert_not_called()
        with (
            patch.object(provision_m365, "_request", return_value=(
                {"id": AZURE, "displayName": "Demo", "visibility": "private"}, {}, 200,
            )) as request,
            patch.object(provision_m365, "_verify_team_owner") as members,
            patch.object(provision_m365, "_save_json"),
        ):
            actual = provision_m365._ensure_team(config | {"existingTeamId": AZURE}, {"id": M365}, state, "token")
        self.assertEqual(actual, AZURE)
        members.assert_called_once_with(AZURE, M365, "token")
        self.assertEqual(request.call_args.kwargs, {"token": "token"})

    def test_setup_plan_is_local_and_defaults_to_full_verification(self):
        args = argparse.Namespace(enable_workiq=False, grant_workiq_consent=False,
                                  existing_team_id=None, license_sku=None, usage_location=None,
                                  create_billing_group=None)
        with patch.object(setup_demo.subprocess, "run") as process:
            result = setup_demo.plan(args, SETTINGS)
        process.assert_not_called()
        self.assertFalse(result["cloudChanges"])
        self.assertTrue(result["missingSettings"])
        self.assertEqual(result["steps"][-1]["command"][-1], "--include-native-workiq")
        self.assertNotIn("--grant-admin-consent", result["steps"][-3]["command"])

    def _provider_values(self):
        self.initialize()
        values = {}
        env_config.load_env(environ=values)
        return values | {
            "AZURE_OPENAI_SUBSCRIPTION": SUBSCRIPTION, "IQ_SEARCH_SUBSCRIPTION": M365,
            "IQ_SEARCH_USE_FABRIC_IDENTITY": "true", "IQ_FABRIC_TENANT_ID": QUERY_OID,
            "IQ_FABRIC_ACCOUNT": "fabric@example.test", "IQ_FABRIC_AZURE_CONFIG_DIR": str(self.base / "fabric"),
        }

    def _provider_args(self, **overrides):
        return argparse.Namespace(apply=False, register_providers=False, confirm_azure_tenant=AZURE,
                                  confirm_search_tenant=QUERY_OID, confirm_m365_tenant=M365, **overrides)

    def test_provider_preflight_routes_a_b_and_billing_to_their_own_caches(self):
        values = self._provider_values() | {"IQ_WORKIQ_BILLING_SUBSCRIPTION_ID": AZURE}
        with patch.dict(os.environ, values, clear=True):
            targets = setup_demo.provider_targets(values)
        actual = {(identity.tenant, identity.config_dir, subscription): namespaces
                  for (identity, subscription), namespaces in targets.items()}
        self.assertEqual(actual[AZURE, values["AZURE_CONFIG_DIR"], SUBSCRIPTION],
                         ["Microsoft.CognitiveServices", "Microsoft.Quota"])
        self.assertEqual(actual[QUERY_OID, str(Path(values["IQ_FABRIC_AZURE_CONFIG_DIR"]).resolve()), M365],
                         ["Microsoft.Search", "Microsoft.CognitiveServices", "Microsoft.Quota"])
        self.assertEqual(actual[M365, str(Path(values["IQ_M365_ADMIN_AZURE_CONFIG_DIR"]).resolve()), AZURE],
                         ["Microsoft.PowerPlatform"])
        legacy = values | {"IQ_M365_ADMIN_AZURE_CONFIG_DIR": ""}
        with patch.dict(os.environ, legacy, clear=True):
            targets = setup_demo.provider_targets(legacy)
        billing_identity = next(identity for identity, subscription in targets if subscription == AZURE)
        self.assertEqual(billing_identity.config_dir, str((Path.home() / ".azure-iq-m365-admin").resolve()))

    def test_provider_preflight_requires_opt_in_and_is_idempotent(self):
        values = self._provider_values()
        registered, writes = set(), []

        def cli(identity, *args, expect_json=True):
            subscription = args[args.index("--subscription") + 1]
            if args[:2] == ("account", "show"):
                return {"id": subscription, "tenantId": identity.tenant, "state": "Enabled",
                        "user": {"name": identity.account}}
            namespace = args[args.index("--namespace") + 1]
            key = subscription, namespace
            if args[:2] == ("provider", "register"):
                self.assertFalse(expect_json)
                writes.append(key)
                registered.add(key)
                return None
            self.assertEqual(args[:2], ("provider", "show"))
            return "Registered" if key in registered else "NotRegistered"

        args = self._provider_args()
        with patch.object(setup_demo.auth.AzureDemoIdentity, "cli", autospec=True, side_effect=cli), patch.object(
            setup_demo.time, "sleep"
        ):
            self.assertEqual(setup_demo.azure_prerequisites(args, values)["status"], "blocked")
            args.apply = True
            self.assertEqual(setup_demo.azure_prerequisites(args, values)["status"], "blocked")
            self.assertFalse(writes)
            args.register_providers = True
            result = setup_demo.azure_prerequisites(args, values)
            self.assertEqual((result["status"], result["cloudChanges"]), ("ready", True))
            self.assertEqual(len(writes), 5)
            repeated = setup_demo.azure_prerequisites(args, values)
            self.assertEqual((repeated["status"], repeated["cloudChanges"]), ("ready", False))
            self.assertEqual(len(writes), 5)
            self.assertEqual(result["modelQuota"], "not-checked")

    def test_provider_registration_accepts_empty_stdout_and_rechecks_before_resume(self):
        values = self._provider_values()
        args = self._provider_args()
        args.apply = args.register_providers = True
        identities = {
            str(Path(values["AZURE_CONFIG_DIR"]).resolve()): (AZURE, values["IQ_AZURE_ACCOUNT"]),
            str(Path(values["IQ_FABRIC_AZURE_CONFIG_DIR"]).resolve()): (QUERY_OID, values["IQ_FABRIC_ACCOUNT"]),
        }
        registered, writes, reads = set(), [], []

        def process(command, **kwargs):
            tenant, account = identities[kwargs["env"]["AZURE_CONFIG_DIR"]]
            subscription = command[command.index("--subscription") + 1]
            if command[1:3] == ["account", "show"]:
                self.assertEqual(command[-2:], ["-o", "json"])
                response = {"id": subscription, "tenantId": tenant, "state": "Enabled",
                            "user": {"name": account}}
            else:
                namespace = command[command.index("--namespace") + 1]
                key = subscription, namespace
                if command[1:3] == ["provider", "register"]:
                    writes.append(key)
                    registered.add(key)
                    return Mock(returncode=0, stdout="", stderr="")
                self.assertEqual(command[1:3], ["provider", "show"])
                self.assertEqual(command[-2:], ["-o", "json"])
                response = "Registered" if key in registered else "NotRegistered"
                reads.append((key, response))
            return Mock(returncode=0, stdout=json.dumps(response), stderr="")

        with patch.object(environment.auth.subprocess, "run", side_effect=process), patch.object(
            setup_demo.time, "sleep"
        ):
            result = setup_demo.azure_prerequisites(args, values)
            self.assertEqual((result["status"], result["cloudChanges"]), ("ready", True))
            self.assertEqual(len(writes), 5)
            self.assertEqual(reads, [row for key in writes for row in (
                (key, "NotRegistered"), (key, "Registered"),
            )])
            repeated = setup_demo.azure_prerequisites(args, values)
        self.assertEqual((repeated["status"], repeated["cloudChanges"]), ("ready", False))
        self.assertEqual(len(writes), 5)

    def test_outputless_provider_registration_still_rejects_cli_failure(self):
        identity = environment.auth.AzureDemoIdentity(AZURE, "azure@example.test", "/private/demo-cache")
        with patch.object(environment.auth.subprocess, "run", return_value=Mock(
            returncode=1, stdout="", stderr="AuthorizationFailed",
        )) as process:
            with self.assertRaisesRegex(environment.auth.AzureContextError, "AuthorizationFailed"):
                identity.cli("provider", "register", "--namespace", "Microsoft.Quota",
                             "--subscription", SUBSCRIPTION, expect_json=False)
        self.assertEqual(process.call_args.kwargs["env"]["AZURE_CONFIG_DIR"], identity.config_dir)
        self.assertEqual(process.call_args.args[0][-2:], ["-o", "none"])

    def test_provider_reads_still_require_valid_json(self):
        identity = environment.auth.AzureDemoIdentity(AZURE, "azure@example.test", "/private/demo-cache")
        for output in ("", "not JSON"):
            with self.subTest(output=output), patch.object(
                environment.auth.subprocess, "run",
                return_value=Mock(returncode=0, stdout=output, stderr=""),
            ) as process:
                with self.assertRaisesRegex(environment.auth.AzureContextError, "did not return JSON"):
                    identity.cli("provider", "show", "--namespace", "Microsoft.Quota",
                                 "--subscription", SUBSCRIPTION, "--query", "registrationState")
            self.assertEqual(process.call_args.args[0][-2:], ["-o", "json"])

    def test_provider_setup_checks_all_identities_and_confirmations_before_registration(self):
        values = self._provider_values()
        args = self._provider_args()
        args.apply = args.register_providers = True
        args.confirm_search_tenant = AZURE
        with patch.object(setup_demo.auth.AzureDemoIdentity, "cli") as cli:
            with self.assertRaisesRegex(ValueError, "confirm-search-tenant"):
                setup_demo.azure_prerequisites(args, values)
            cli.assert_not_called()
        args.confirm_search_tenant = QUERY_OID

        def profile(identity, *args):
            self.assertEqual(args[:2], ("account", "show"))
            return {"id": args[-1], "tenantId": AZURE, "state": "Enabled", "user": {"name": identity.account}}

        with patch.object(setup_demo.auth.AzureDemoIdentity, "cli", autospec=True, side_effect=profile) as cli:
            with self.assertRaisesRegex(ValueError, "tenant"):
                setup_demo.azure_prerequisites(args, values)
        self.assertTrue(all(call.args[1:3] == ("account", "show") for call in cli.call_args_list))

    def test_registering_provider_is_waited_on_but_not_submitted_again(self):
        values = self._provider_values()
        args = self._provider_args()
        args.apply = args.register_providers = True

        def cli(identity, *args):
            if args[:2] == ("account", "show"):
                return {"id": args[-1], "tenantId": identity.tenant, "state": "Enabled",
                        "user": {"name": identity.account}}
            self.assertEqual(args[:2], ("provider", "show"))
            return "Registering"

        with (
            patch.object(setup_demo.auth.AzureDemoIdentity, "cli", autospec=True, side_effect=cli),
            patch.object(setup_demo.time, "monotonic", side_effect=[0, 301]),
            self.assertRaisesRegex(ValueError, "not Registered yet"),
        ):
            setup_demo.azure_prerequisites(args, values)

    def test_provider_preflight_rejects_a_shared_operator_cache_before_cli_calls(self):
        values = self._provider_values()
        values["IQ_FABRIC_AZURE_CONFIG_DIR"] = values["AZURE_CONFIG_DIR"]
        with patch.object(setup_demo.auth.AzureDemoIdentity, "cli") as cli:
            with self.assertRaisesRegex(ValueError, "distinct demo"):
                setup_demo.azure_prerequisites(self._provider_args(), values)
            cli.assert_not_called()

    def test_full_plan_starts_with_explicit_provider_stage(self):
        args = argparse.Namespace(enable_workiq=True, grant_workiq_consent=True, register_providers=True,
                                  existing_team_id=None, license_sku=None, usage_location=None,
                                  create_billing_group="Approved demo billing")
        result = setup_demo.plan(args, self._provider_values())
        first = result["steps"][0]
        self.assertEqual(first["stage"], "azure-providers")
        self.assertIn("--register-providers", first["command"])
        self.assertIn("--azure-prereqs", first["command"])

    def test_split_plan_orders_b_planner_before_search_and_requires_b_confirmation_before_writes(self):
        values = SETTINGS | {
            "IQ_FABRIC_TENANT_ID": QUERY_OID, "IQ_FABRIC_ACCOUNT": "fabric@example.test",
            "IQ_FABRIC_AZURE_CONFIG_DIR": str(self.base / "fabric-cache"),
            "IQ_SEARCH_USE_FABRIC_IDENTITY": "true",
        }
        args = argparse.Namespace(
            enable_workiq=False, grant_workiq_consent=False, existing_team_id=None,
            license_sku=None, usage_location=None, create_billing_group=None,
            confirm_azure_tenant=AZURE, confirm_m365_tenant=M365,
            ack_costs=True, ack_preview_and_billing=True, from_stage="fabric",
        )
        result = setup_demo.plan(args, values)
        stages = [step["stage"] for step in result["steps"]]
        self.assertLess(stages.index("search-model"), stages.index("search"))
        self.assertIn("IQ_SEARCH_SUBSCRIPTION", result["missingSettings"])
        for step in result["steps"]:
            if step["stage"] in ("search-model", "search", "knowledge", "track3-model", "track4-model"):
                tenant = step["command"][step["command"].index("--confirm-tenant") + 1]
                self.assertEqual(tenant, QUERY_OID if step["stage"] in ("search-model", "search", "knowledge") else AZURE)
        result["missingSettings"] = []
        with patch.object(setup_demo.auth, "require_separate_identity") as login, patch.object(
            setup_demo.subprocess, "run"
        ) as process:
            for selected in (None, AZURE):
                args.confirm_search_tenant = selected
                with self.assertRaisesRegex(ValueError, "confirm-search-tenant"):
                    setup_demo.execute(args, result, {})
            login.assert_not_called()
            process.assert_not_called()
        legacy = setup_demo.plan(args, SETTINGS)
        self.assertNotIn("search-model", [step["stage"] for step in legacy["steps"]])

    def test_backup_restore_preserves_split_search_context(self):
        self.initialize()
        additions = {
            "IQ_SEARCH_USE_FABRIC_IDENTITY": "true", "IQ_SEARCH_SUBSCRIPTION": SUBSCRIPTION,
            "IQ_FABRIC_TENANT_ID": QUERY_OID, "IQ_FABRIC_ACCOUNT": "fabric@example.test",
            "IQ_FABRIC_AZURE_CONFIG_DIR": str(self.base / "fabric-cache"),
        }
        env_config.write_env_defaults(additions, environ={}, fill_empty=True, match_existing=additions)
        bundle = self.base / "split-backup.json"
        environment.backup(bundle)
        saved = json.loads(bundle.read_text())
        self.assertEqual(saved["context"]["IQ_SEARCH_USE_FABRIC_IDENTITY"], "true")
        for relative in environment.STATE_FILES:
            (self.root / relative).unlink(missing_ok=True)
        environment.restore(bundle, AZURE, M365)
        restored = {}
        env_config.load_env(environ=restored)
        for key, value in additions.items():
            self.assertEqual(restored[key], value)

    def test_split_execution_verifies_b_subscription_without_switching_a(self):
        context = SETTINGS | {
            "IQ_FABRIC_TENANT_ID": QUERY_OID, "IQ_FABRIC_ACCOUNT": "fabric@example.test",
            "IQ_SEARCH_USE_FABRIC_IDENTITY": "true",
        }
        args = argparse.Namespace(
            confirm_azure_tenant=AZURE, confirm_m365_tenant=M365, confirm_search_tenant=QUERY_OID,
            ack_costs=True, ack_preview_and_billing=True, from_stage="search",
        )
        result = {"context": context, "missingSettings": [],
                  "steps": [{"stage": "search", "command": ["synthetic", "search"]}]}
        azure, search = Mock(), Mock()
        with (
            patch.object(setup_demo, "ROOT", self.root),
            patch.dict(os.environ, {"IQ_SEARCH_USE_FABRIC_IDENTITY": "true",
                                    "IQ_SEARCH_SUBSCRIPTION": SUBSCRIPTION, "AZURE_OPENAI_SUBSCRIPTION": AZURE}),
            patch.object(setup_demo.auth, "require_separate_identity", return_value=azure),
            patch.object(setup_demo.auth, "ontology_identity", return_value=search),
            patch.object(setup_demo.auth, "require_search_identity", return_value=search),
            patch.object(setup_demo.auth, "cli_json", return_value={}),
            patch.object(setup_demo.auth.AzureDemoIdentity, "verify_profile"),
            patch.object(setup_demo.run_demo, "_isolated_cache", return_value=self.base),
            patch.object(setup_demo.run_demo, "_m365_config"),
            patch.object(setup_demo.env_config, "save_confirmed_defaults"),
            patch.object(setup_demo.subprocess, "run", return_value=Mock(returncode=0)),
        ):
            self.assertEqual(setup_demo.execute(args, result, {})["status"], "succeeded")
        azure.verify_cli.assert_called_once_with(AZURE)
        self.assertEqual(search.verify_cli.call_args.args, (SUBSCRIPTION,))

    def test_group_creation_is_reserved_and_verified_before_billing(self):
        events = []
        graph, state = Mock(), Mock()
        graph.request.side_effect = lambda *a, **k: events.append("create") or {"id": AZURE}
        state.save.side_effect = lambda data: events.append("save")
        with (
            patch.object(billing_setup.billing, "_by_name", return_value=[]),
            patch.object(billing_setup, "_reserve", side_effect=lambda *a: events.append("reserve")),
            patch.object(billing_setup.billing, "_validate_group", side_effect=lambda *a, **k: events.append("verify")),
        ):
            self.assertEqual(billing_setup._create_group(graph, state, M365, "New billing group"), AZURE)
        self.assertEqual(events, ["reserve", "create", "save", "verify"])
        payload = graph.request.call_args.args[2]
        self.assertFalse(payload["mailEnabled"])
        self.assertFalse(payload["isAssignableToRole"])
        self.assertEqual(payload["members@odata.bind"], [f"https://graph.microsoft.com/v1.0/users/{M365}"])

    def test_uncertain_group_creation_or_name_collision_is_not_retried(self):
        graph, state = Mock(), Mock()
        with (
            patch.object(billing_setup.billing, "_by_name", return_value=[{"id": AZURE}]),
            self.assertRaisesRegex(ValueError, "duplicate"),
        ):
            billing_setup._create_group(graph, state, M365, "Existing group")
        graph.request.assert_not_called()
        with (
            patch.object(billing_setup.billing, "_by_name", return_value=[]),
            patch.object(billing_setup, "_reserve", side_effect=ValueError("pending")),
            self.assertRaisesRegex(ValueError, "pending"),
        ):
            billing_setup._create_group(graph, state, M365, "New group")
        graph.request.assert_not_called()

    def test_setup_apply_stops_at_failure_and_does_not_run_later_steps(self):
        args = argparse.Namespace(
            confirm_azure_tenant=AZURE, confirm_m365_tenant=M365,
            ack_costs=True, ack_preview_and_billing=True, from_stage="fabric",
        )
        result = {"context": SETTINGS, "missingSettings": [], "steps": [
            {"stage": "fabric", "command": ["synthetic", "fabric"]},
            {"stage": "m365-app", "command": ["synthetic", "m365-app"]},
        ]}
        with (
            patch.object(setup_demo, "ROOT", self.root),
            patch.dict(os.environ, {"AZURE_OPENAI_SUBSCRIPTION": AZURE}),
            patch.object(setup_demo.auth, "require_separate_identity"),
            patch.object(setup_demo.auth, "cli_json", return_value={}),
            patch.object(setup_demo.auth.AzureDemoIdentity, "verify_profile"),
            patch.object(setup_demo.run_demo, "_isolated_cache", return_value=self.base),
            patch.object(setup_demo.run_demo, "_m365_config"),
            patch.object(setup_demo.env_config, "save_confirmed_defaults"),
            patch.object(setup_demo.subprocess, "run", return_value=Mock(returncode=1)) as process,
        ):
            report = setup_demo.execute(args, result, {})
            self.assertEqual(process.call_count, 1)
            process.reset_mock()
            process.side_effect = [Mock(returncode=0), Mock(returncode=0)]
            success = setup_demo.execute(args, result, {})
            saved = json.loads(Path(success["report"]).read_text())
            self.assertEqual(saved["status"], "succeeded")
            self.assertEqual([row["status"] for row in saved["steps"]], ["succeeded", "succeeded"])
            process.side_effect = OSError("Unable to start subprocess")
            with self.assertRaisesRegex(OSError, "Unable to start"):
                setup_demo.execute(args, result, {})
            latest = sorted((self.root / "outputs/setup").glob("*/setup.json"))[-1]
            blocked = json.loads(latest.read_text())
            self.assertEqual(blocked["resumeFrom"], "fabric")
            self.assertEqual(blocked["steps"][0]["errorType"], "OSError")
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["resumeFrom"], "fabric")


if __name__ == "__main__":
    unittest.main()
