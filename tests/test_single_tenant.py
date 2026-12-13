import argparse
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import azure_demo_auth as auth, demo_environment, env_config, provision_fabric_capacity
from tools import run_demo, setup_demo, single_tenant
from wizard.state import Journal

TENANT = "11111111-1111-4111-8111-111111111111"
SUB = "22222222-2222-4222-8222-222222222222"
OLD_TENANT = "33333333-3333-4333-8333-333333333333"
USER = "44444444-4444-4444-8444-444444444444"
ADMIN = "admin@example.test"
QUERY = "query@example.test"


class SingleTenantTests(unittest.TestCase):
    def test_wizard_migration_reuses_its_lock_and_preserves_the_snapshot(self):
        from wizard import cli

        journal = Journal(self.root / "wizard/.state")
        with (
            journal.lock(), patch.object(cli, "ROOT", self.root),
            patch.object(Path, "home", return_value=self.root.parent),
            patch.object(auth.AzureDemoIdentity, "token", return_value="not-saved"),
            patch.object(cli, "_input", side_effect=["iq-demo", "MIGRATE " + TENANT]),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            journal.data.update(report="wizard/.state/setup-" + "a" * 32 + "/setup.json", resumeFrom="verify")
            journal.save()
            cli.Wizard(journal, {}).migrate_single_tenant(self.values)
            self.assertTrue(journal.locked)
            self.assertIsNone(journal.data["report"])
            self.assertEqual(journal.data["resumeFrom"], "azure-providers")
        saved = {}
        env_config.load_env(environ=saved)
        self.assertEqual(saved["FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE"], "iq-demo-unified-kb")
        self.assertEqual(saved["IQ_FABRIC_TENANT_ID"], TENANT)
        self.assertEqual(saved["IQ_WORKIQ_USER_OID"], USER)
        self.assertEqual(saved["IQ_WORKIQ_BILLING_POLICY_ID"], USER)

    def test_unlocked_wizard_cannot_bypass_the_migration_lock(self):
        with patch.object(auth.AzureDemoIdentity, "token"), self.assertRaisesRegex(ValueError, "already locked"):
            single_tenant.migrate(self.values, self.desired(), {}, confirm_tenant=TENANT,
                                  backup_root=self.backups, journal=Journal(self.root / "wizard/.state"))

    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        base = Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.root, self.backups = base / "checkout", base / "backups"
        for directory in ("track2", "track3"):
            (self.root / directory).mkdir(parents=True)
        self.env = self.root / ".env"
        self.stack.enter_context(patch.dict(os.environ, {}, clear=True))
        for module in (auth, demo_environment, run_demo):
            self.stack.enter_context(patch.object(module, "ROOT", self.root))
        self.stack.enter_context(patch.object(env_config, "DEFAULT_PATH", self.env))
        self.stack.enter_context(patch.object(auth, "TRACK2_CONFIG", self.root / demo_environment.STATE_FILES[1]))
        self.values = {
            "IQ_AZURE_TENANT_ID": TENANT, "IQ_AZURE_ACCOUNT": ADMIN, "AZURE_CONFIG_DIR": str(base / "admin"),
            "IQ_M365_TENANT_ID": TENANT, "IQ_M365_ACCOUNT": ADMIN, "IQ_M365_ADMIN_ACCOUNT": ADMIN,
            "IQ_M365_AZURE_CONFIG_DIR": str(base / "publisher"),
            "IQ_M365_ADMIN_AZURE_CONFIG_DIR": str(base / "m365-admin"),
            "IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR": str(base / "query"), "IQ_WORKIQ_ACCOUNT": QUERY,
            "IQ_WORKIQ_USER_OID": USER, "AZURE_OPENAI_SUBSCRIPTION": SUB,
            "IQ_FABRIC_TENANT_ID": OLD_TENANT, "IQ_FABRIC_ACCOUNT": "old-b@example.test",
            "IQ_FABRIC_AZURE_CONFIG_DIR": str(base / "old-b"),
            "IQ_SEARCH_USE_FABRIC_IDENTITY": "true", "IQ_SEARCH_SUBSCRIPTION": OLD_TENANT,
            "FABRIC_WORKSPACE_ID": OLD_TENANT, "FABRIC_LAKEHOUSE_ID": OLD_TENANT,
            "FABRIC_ONTOLOGY_ID": OLD_TENANT, "FABRIC_GRAPH_MODEL_ID": OLD_TENANT,
            "FOUNDRY_IQ_SEARCH_ENDPOINT": "https://old-b.search.windows.net", "IQ_SEARCH_PRINCIPAL_ID": OLD_TENANT,
            "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID": OLD_TENANT, "IQ_WORKIQ_API_OBJECT_ID": TENANT,
            "IQ_WORKIQ_CLIENT_OBJECT_ID": SUB, "IQ_WORKIQ_APP_ID": USER, "IQ_WORKIQ_CLIENT_ID": USER,
            "IQ_TRACK3_ACCOUNT": "web-a", "IQ_TRACK3_RESOURCE_GROUP": "rg-web-a",
            "IQ_KB_MODEL_DEPLOYMENT": "gpt-5.6-sol", "IQ_WORKIQ_PROVISIONING_CLIENT_ID": USER,
            "IQ_WORKIQ_BILLING_GROUP_ID": USER, "IQ_WORKIQ_BILLING_POLICY_ID": USER,
        }
        env_config.write_env_defaults(self.values, environ={})
        config = {"tenantId": TENANT, "publisherUpn": ADMIN}
        (self.root / demo_environment.STATE_FILES[1]).write_text(json.dumps(config))

    def desired(self, values=None):
        return single_tenant.settings(
            self.values if values is None else values, subscription=SUB, admin=ADMIN.upper(), query=QUERY.upper(),
        )

    def migrate(self, desired=None, values=None, original=None):
        return single_tenant.migrate(
            self.values if values is None else values, self.desired() if desired is None else desired,
            {} if original is None else original, confirm_tenant=TENANT, backup_root=self.backups,
        )

    def test_planning_changes_only_bindings_and_preserves_existing_apps_publications_and_billing(self):
        before = self.env.read_bytes()
        with patch.object(auth.AzureDemoIdentity, "token") as token:
            desired = self.desired()
        token.assert_not_called()
        self.assertEqual(self.env.read_bytes(), before)
        self.assertFalse(self.backups.exists())
        self.assertEqual(desired["IQ_FABRIC_ACCOUNT"], ADMIN)
        self.assertEqual(desired["IQ_FABRIC_SUBSCRIPTION"], SUB)
        self.assertEqual(desired["IQ_KB_MODEL_ACCOUNT"], "web-a")
        for key in ("FABRIC_WORKSPACE_ID", "FABRIC_ONTOLOGY_ID", "IQ_SEARCH_PRINCIPAL_ID",
                    "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID"):
            self.assertEqual(desired[key], "")
        self.assertNotEqual(desired["IQ_WORKIQ_FEDERATED_NAME"], "search-identity")
        for key in ("IQ_WORKIQ_ACCOUNT", "IQ_WORKIQ_USER_OID", "IQ_WORKIQ_APP_ID", "IQ_WORKIQ_CLIENT_ID",
                    "IQ_WORKIQ_BILLING_GROUP_ID", "IQ_WORKIQ_BILLING_POLICY_ID"):
            self.assertNotIn(key, desired)

    def test_apply_snapshots_all_local_state_before_atomic_rebinding_and_preserves_wizard_bytes(self):
        journal = Journal(self.root / "wizard/.state")
        with journal.lock():
            journal.data.update(nextStep="deploy", resumeFrom="verify", status="blocked")
            journal.save()
        before = {
            ".env": self.env.read_bytes(),
            "wizard/.state/progress.json": journal.path.read_bytes(),
            demo_environment.STATE_FILES[1]: (self.root / demo_environment.STATE_FILES[1]).read_bytes(),
        }
        with patch.object(auth.AzureDemoIdentity, "token", return_value="not-persisted") as token:
            result = self.migrate()
        token.assert_called_once_with(resource="https://management.azure.com/", subscription=SUB)
        bundle = json.loads(Path(result["backup"]).read_text())
        self.assertFalse(result["cloudChanges"])
        self.assertEqual(Path(result["backup"]).stat().st_mode & 0o777, 0o600)
        for name, content in before.items():
            self.assertEqual(bundle["files"][name]["content"].encode(), content)
            if name != ".env":
                self.assertEqual((self.root / name).read_bytes(), content)
        self.assertNotIn("not-persisted", json.dumps(bundle))
        saved = {}
        env_config.load_env(environ=saved)
        self.assertEqual(saved, self.values | self.desired())
        self.assertEqual(self.desired(saved), {})

    def test_existing_query_object_pin_cannot_be_substituted_or_promoted_to_administrator(self):
        for values in (
            self.values | {"IQ_WORKIQ_ACCOUNT": ADMIN},
            self.values | {"IQ_WORKIQ_USER_OID": ""},
        ):
            with self.assertRaises(ValueError):
                self.desired(values)

    def test_pending_billing_or_workspace_creation_blocks_migration(self):
        for key in ("IQ_WORKIQ_BILLING_CREATE_ID", "IQ_WORKIQ_BILLING_LINK_ID",
                    "IQ_WORKIQ_BILLING_GROUP_CREATE_ID", provision_fabric_capacity.PENDING):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "pending"):
                self.desired(self.values | {key: USER})
        journal = Journal(self.root / "wizard/.state")
        with journal.lock():
            journal.data["workspaceRequest"] = {"tenant": OLD_TENANT, "displayName": "pending", "capacityId": SUB}
            journal.save()
        before = self.env.read_bytes()
        with patch.object(auth.AzureDemoIdentity, "token"), self.assertRaisesRegex(ValueError, "pending workspace"):
            self.migrate()
        self.assertEqual(self.env.read_bytes(), before)
        self.assertFalse(self.backups.exists())

    def test_changed_configuration_wrong_approval_or_process_override_never_replaces_settings(self):
        before = self.env.read_bytes()
        with self.assertRaisesRegex(ValueError, "confirm-tenant"):
            single_tenant.migrate(self.values, self.desired(), {}, confirm_tenant=OLD_TENANT, backup_root=self.backups)
        with self.assertRaisesRegex(ValueError, "process overrides"):
            self.migrate(original={"FABRIC_WORKSPACE_ID": ""})
        with patch.object(auth.AzureDemoIdentity, "token"), self.assertRaisesRegex(ValueError, "changed"):
            self.migrate(values=self.values | {"IQ_SEARCH_PRINCIPAL_ID": USER})
        self.assertEqual(self.env.read_bytes(), before)
        self.assertFalse(self.backups.exists())

    def test_query_pin_changed_after_snapshot_is_not_lost_by_the_final_configuration_write(self):
        write = env_config.write_env_defaults

        def concurrent_write(*args, **kwargs):
            write({"IQ_WORKIQ_USER_OID": TENANT}, environ={},
                  replace_existing={"IQ_WORKIQ_USER_OID": USER})
            return write(*args, **kwargs)

        with patch.object(auth.AzureDemoIdentity, "token"), \
                patch.object(env_config, "write_env_defaults", side_effect=concurrent_write), \
                self.assertRaisesRegex(ValueError, "changed"):
            self.migrate()
        saved = {}
        env_config.load_env(environ=saved)
        self.assertEqual(saved["IQ_WORKIQ_USER_OID"], TENANT)
        self.assertNotEqual(saved.get("IQ_DEPLOYMENT_MODE"), "single-tenant")

    def test_shared_cli_cache_requires_exact_principal_tenant_and_mode(self):
        values = self.values | self.desired()
        cache = Path(values["AZURE_CONFIG_DIR"])
        for key in ("IQ_FABRIC_AZURE_CONFIG_DIR", "IQ_M365_AZURE_CONFIG_DIR", "IQ_M365_ADMIN_AZURE_CONFIG_DIR"):
            self.assertEqual(run_demo._isolated_cache(key, values), cache)
        for changed in (
            values | {"IQ_DEPLOYMENT_MODE": ""},
            values | {"IQ_M365_ACCOUNT": "other@example.test"},
            values | {"IQ_FABRIC_TENANT_ID": OLD_TENANT},
            values | {"IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR": str(cache)},
        ):
            with self.assertRaises(ValueError):
                run_demo._isolated_cache("AZURE_CONFIG_DIR", changed)
        with self.assertRaises(ValueError):
            run_demo._isolated_cache("IQ_M365_AZURE_CONFIG_DIR", values | {
                "IQ_M365_AZURE_CONFIG_DIR": str(cache / "nested"),
            })

    def test_single_tenant_validation_rejects_residual_b_overrides(self):
        values = self.values | self.desired()
        for key in ("IQ_AZURE_TENANT_ID", "IQ_FABRIC_TENANT_ID", "IQ_SEARCH_SUBSCRIPTION",
                    "IQ_KB_MODEL_SUBSCRIPTION", "IQ_WORKIQ_BILLING_SUBSCRIPTION_ID"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                auth.validate_topology(values | {key: OLD_TENANT})
        for key in ("IQ_AZURE_ACCOUNT", "IQ_FABRIC_ACCOUNT", "IQ_WORKIQ_ADMIN_ACCOUNT"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                auth.validate_topology(values | {key: "other@example.test"})

    def test_login_all_deduplicates_administrator_roles_but_keeps_query_user_separate(self):
        values = self.values | self.desired()
        values.update({key: "" for key in (
            "IQ_WORKIQ_APP_ID", "IQ_WORKIQ_CLIENT_ID", "IQ_WORKIQ_PROVISIONING_CLIENT_ID",
        )})
        with patch.dict(os.environ, values), patch.object(run_demo, "_login", return_value=0) as login, \
                patch.object(run_demo.m365_auth, "APP_STATE_PATH", self.root / "missing.json"), \
                contextlib.redirect_stdout(io.StringIO()):
            run_demo._login_all({})
        self.assertEqual(login.call_args_list, [unittest.mock.call("azure", {}), unittest.mock.call("workiq-query", {})])

    def test_valid_cached_administrator_session_does_not_open_browser(self):
        values = self.values | self.desired()
        with patch.dict(os.environ, values), patch.object(auth.AzureDemoIdentity, "token", return_value="token"), \
                patch.object(run_demo.subprocess, "run") as process, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(run_demo._login("azure", {}), 0)
        process.assert_not_called()

    def test_login_all_initializes_existing_app_sessions_without_mixing_users_or_audiences(self):
        from tools import register_m365_app, verify_m365
        from wizard.consent import required_scopes

        values = self.values | self.desired()
        state = self.root / "track2/app-state.local.json"
        state.write_text("{}")
        graph = Mock()
        graph.request.return_value = {"id": TENANT, "userPrincipalName": ADMIN}
        with patch.dict(os.environ, values), patch.object(run_demo, "_login", return_value=0), \
                patch.object(run_demo.m365_auth, "APP_STATE_PATH", state), \
                patch.object(run_demo.provision_workiq_auth, "_approved_admin_graph", return_value=graph) as admin, \
                patch.object(run_demo.m365_auth, "publisher_token", return_value="publisher-token") as publisher, \
                patch.object(run_demo.m365_auth, "query_token", return_value="query-token") as query, \
                patch.object(run_demo.m365_auth, "user_profile", side_effect=[
                    {"id": TENANT}, {"id": USER},
                ]) as profile, patch("tools.foundry_workiq.acquire_assertion") as assertion, \
                contextlib.redirect_stdout(io.StringIO()):
            run_demo._login_all({})
        admin.assert_called_once_with(
            TENANT, ADMIN, USER, required_scopes(values), read_only=True, interactive=True,
        )
        self.assertNotIn("User.ReadWrite.All", admin.call_args.args[3])
        self.assertEqual(publisher.call_args.kwargs["app_state"], state)
        self.assertEqual(publisher.call_args.args[1], register_m365_app.FULL_DEMO_SCOPES)
        self.assertEqual(query.call_args.args[1], verify_m365.QUERY_SCOPES)
        self.assertTrue(query.call_args.kwargs["interactive"])
        self.assertEqual([call.args[1:3] for call in profile.call_args_list],
                         [(ADMIN, "publisher-token"), (QUERY, "query-token")])
        target = assertion.call_args.args[0]
        self.assertEqual((target.account, target.user_oid, target.client_id), (QUERY, USER, USER))

    def test_unregistered_apps_are_deferred_without_false_authentication_success(self):
        values = self.values | self.desired()
        values.update({key: "" for key in (
            "IQ_WORKIQ_APP_ID", "IQ_WORKIQ_CLIENT_ID", "IQ_WORKIQ_PROVISIONING_CLIENT_ID",
        )})
        with patch.dict(os.environ, values), \
                patch.object(run_demo.m365_auth, "APP_STATE_PATH", self.root / "not-registered.json"), \
                patch.object(run_demo.provision_workiq_auth, "_approved_admin_graph") as admin, \
                patch.object(run_demo.m365_auth, "publisher_token") as publisher, \
                patch("tools.foundry_workiq.acquire_assertion") as assertion:
            result = run_demo._login_apps()
        self.assertEqual(result["status"], "partial")
        self.assertTrue(all(row["status"] == "deferred" for row in result["sessions"].values()))
        admin.assert_not_called()
        publisher.assert_not_called()
        assertion.assert_not_called()

    def test_app_warmup_silent_mode_keeps_each_account_and_scope_without_browser_recovery(self):
        values = self.values | self.desired()
        state = self.root / "track2/app-state.local.json"
        state.write_text("{}")
        graph = Mock()
        graph.request.return_value = {"id": TENANT, "userPrincipalName": ADMIN}
        with patch.dict(os.environ, values), \
                patch.object(run_demo.m365_auth, "APP_STATE_PATH", state), \
                patch.object(run_demo.provision_workiq_auth, "_approved_admin_graph", return_value=graph) as admin, \
                patch.object(run_demo.m365_auth, "publisher_token", return_value="publisher-memory") as publisher, \
                patch.object(run_demo.m365_auth, "query_token", return_value="query-memory") as query, \
                patch.object(run_demo.m365_auth, "user_profile", side_effect=[{"id": TENANT}, {"id": USER}]), \
                patch("tools.foundry_workiq.acquire_assertion", return_value="assertion-memory") as assertion:
            result = run_demo._login_apps(interactive=False)
        self.assertEqual(result["status"], "ready")
        self.assertFalse(admin.call_args.kwargs["interactive"])
        self.assertFalse(publisher.call_args.kwargs["interactive"])
        self.assertFalse(query.call_args.kwargs["interactive"])
        self.assertEqual(assertion.call_args.kwargs, {"interactive": False, "silent_only": True})
        self.assertNotIn("memory", json.dumps(result))

    def test_partial_native_app_bindings_never_substitute_another_client(self):
        values = self.values | self.desired() | {"IQ_WORKIQ_CLIENT_ID": ""}
        with patch.dict(os.environ, values), patch("tools.foundry_workiq.acquire_assertion") as assertion, \
                self.assertRaisesRegex(ValueError, "incomplete"):
            run_demo._login_apps(("workiq",))
        assertion.assert_not_called()

    def test_initial_warmup_defers_only_pending_consent_but_postregistration_checks_are_strict(self):
        values = self.values | self.desired()
        state = self.root / "track2/app-state.local.json"
        state.write_text("{}")
        consent = run_demo.browser_auth.ConsentRequiredError("consent_required; review existing app permissions")
        admin_consent = run_demo.provision_workiq_auth.ProvisionConsentRequiredError("consent is missing")
        with patch.dict(os.environ, values), \
                patch.object(run_demo.m365_auth, "APP_STATE_PATH", state), \
                patch.object(run_demo.provision_workiq_auth, "_approved_admin_graph",
                             side_effect=admin_consent) as admin, \
                patch.object(run_demo.m365_auth, "publisher_token", side_effect=consent), \
                patch.object(run_demo.m365_auth, "query_token", side_effect=consent), \
                patch.object(run_demo.m365_auth, "user_profile") as profile, \
                patch("tools.foundry_workiq.acquire_assertion", side_effect=consent):
            result = run_demo._login_apps(defer_consent=True)
            self.assertEqual(result["status"], "partial")
            self.assertTrue(all(row["status"] == "deferred" for row in result["sessions"].values()))
            with self.assertRaises(run_demo.browser_auth.ConsentRequiredError):
                run_demo._login_apps()
            admin.side_effect = run_demo.live_demo.LiveServiceError("invalid_client")
            with self.assertRaisesRegex(run_demo.live_demo.LiveServiceError, "invalid_client"):
                run_demo._login_apps(defer_consent=True)
        profile.assert_not_called()

    def test_query_app_session_rejects_another_object_id_in_the_same_tenant(self):
        values = self.values | self.desired()
        state = self.root / "track2/app-state.local.json"
        state.write_text("{}")
        with patch.dict(os.environ, values), patch.object(run_demo.m365_auth, "APP_STATE_PATH", state), \
                patch.object(run_demo.m365_auth, "query_token", return_value="memory-only"), \
                patch.object(run_demo.m365_auth, "user_profile", return_value={"id": TENANT}), \
                self.assertRaisesRegex(ValueError, "pinned query user object ID"):
            run_demo._login_apps(("query",))

    def test_single_tenant_legacy_fabric_login_stops_before_creating_another_cache(self):
        values = self.values | self.desired()
        with patch.dict(os.environ, values), patch.object(demo_environment.sys.stdin, "isatty", return_value=True), \
                patch.object(demo_environment, "_login_identity") as login, self.assertRaisesRegex(ValueError, "login all"):
            demo_environment.login_fabric()
        login.assert_not_called()

    def test_cached_query_user_object_mismatch_blocks_without_browser_or_account_substitution(self):
        values = self.values | self.desired()
        with patch.dict(os.environ, values), patch.object(auth.AzureDemoIdentity, "token", return_value="token"), \
                patch.object(auth, "token_claims", return_value={"oid": SUB}), \
                patch.object(run_demo.subprocess, "run") as process, self.assertRaisesRegex(ValueError, "object ID"):
            run_demo._login("workiq-query", {})
        process.assert_not_called()

    def test_bare_f2_setup_plans_capacity_before_items_without_requiring_workspace(self):
        values = self.values | self.desired() | {
            "FOUNDRY_PROJECT_ENDPOINT": "https://answer.services.ai.azure.com/api/projects/demo",
            "FOUNDRY_PROJECT_RESOURCE_ID": f"/subscriptions/{SUB}/resourceGroups/answer/providers/Microsoft.CognitiveServices/accounts/answer/projects/demo",
        }
        args = argparse.Namespace(enable_workiq=False, grant_workiq_consent=False,
                                  existing_team_id=None, license_sku=None, usage_location=None,
                                  create_billing_group=None)
        result = setup_demo.plan(args, values)
        self.assertEqual(result["missingSettings"], [])
        stages = [step["stage"] for step in result["steps"]]
        self.assertLess(stages.index("authentication"), stages.index("m365-app"))
        self.assertLess(stages.index("m365-session"), stages.index("fabric-capacity"))
        self.assertLess(stages.index("fabric-capacity"), stages.index("fabric"))
        self.assertLess(stages.index("workiq-auth"), stages.index("workiq-session"))
        self.assertLess(stages.index("workiq-session"), stages.index("query-session"))
        self.assertLess(stages.index("query-session"), stages.index("verify"))
        self.assertNotIn("search-model", [step["stage"] for step in result["steps"]])
        targets = setup_demo.provider_targets(values)
        namespaces = {namespace for items in targets.values() for namespace in items}
        self.assertIn("Microsoft.Fabric", namespaces)
        self.assertTrue(all(identity.tenant == TENANT and subscription == SUB for identity, subscription in targets))

    def test_fabric_can_select_another_subscription_in_the_same_admin_tenant_without_moving_other_services(self):
        values = self.values | self.desired() | {
            "IQ_FABRIC_SUBSCRIPTION": USER, "IQ_FABRIC_LOCATION": "centralus",
        }
        args = argparse.Namespace(enable_workiq=False, grant_workiq_consent=False,
                                  existing_team_id=None, license_sku=None, usage_location=None,
                                  create_billing_group=None)
        result = setup_demo.plan(args, values)
        self.assertEqual(result["fabricTarget"]["subscription"], USER)
        self.assertEqual(result["fabricTarget"]["location"], "centralus")
        self.assertEqual(result["location"], "eastus")
        targets = setup_demo.provider_targets(values)
        fabric = [(identity, subscription) for (identity, subscription), namespaces in targets.items()
                  if "Microsoft.Fabric" in namespaces]
        self.assertEqual(len(fabric), 1)
        self.assertEqual((fabric[0][0].tenant, fabric[0][0].account, fabric[0][1]), (TENANT, ADMIN, USER))
        self.assertTrue(all(subscription == SUB for (_, subscription), namespaces in targets.items()
                            if "Microsoft.Search" in namespaces or "Microsoft.CognitiveServices" in namespaces))

    def test_fresh_single_tenant_initialization_uses_two_verified_logins_and_distinct_app_cache(self):
        for name in demo_environment.STATE_FILES:
            path = self.root / name
            if path.exists():
                path.unlink()
        cache = self.root.parent / "fresh-cache"
        with patch.object(demo_environment, "_login_identity", side_effect=[
            (TENANT, ADMIN, SUB, TENANT), (TENANT, QUERY, "", USER),
        ]) as login, patch.object(demo_environment.sys.stdin, "isatty", return_value=True), \
                patch("builtins.input", return_value="y"), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            demo_environment.initialize_with_login(
                "new-demo", cache, single_tenant=True, admin_upn=ADMIN, query_upn=QUERY,
            )
        self.assertEqual(login.call_count, 2)
        saved = {}
        env_config.load_env(environ=saved)
        self.assertEqual(saved["IQ_DEPLOYMENT_MODE"], "single-tenant")
        self.assertEqual(saved["IQ_M365_ADMIN_AZURE_CONFIG_DIR"], saved["AZURE_CONFIG_DIR"])
        self.assertEqual(saved["IQ_M365_AZURE_CONFIG_DIR"], saved["AZURE_CONFIG_DIR"])
        self.assertNotEqual(saved["IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR"], saved["AZURE_CONFIG_DIR"])
        self.assertEqual(saved["IQ_MSAL_CACHE_DIR"], str(cache / "msal"))
        self.assertTrue(saved["IQ_FABRIC_CAPACITY_NAME"])
