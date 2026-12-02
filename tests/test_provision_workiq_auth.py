import contextlib
import copy
import io
import json
import unittest
import urllib.parse
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID

from tools import provision_workiq_auth as workiq


def uid(number):
    return str(UUID(int=number))


TENANT = uid(1)
AZURE = uid(2)
SUBJECT = uid(3)
USER = uid(4)
ADMIN = uid(5)


class FakeGraph:
    def __init__(self):
        self.tenant = TENANT
        self.apps = {}
        self.sps = {
            workiq.WORKIQ_APP: {
                "id": uid(6), "appId": workiq.WORKIQ_APP, "accountEnabled": True,
                "oauth2PermissionScopes": [
                    {"id": workiq.WORKIQ_SCOPE, "value": "WorkIQAgent.Ask", "isEnabled": True}
                ],
            }
        }
        self.credentials = {}
        self.grants = []
        self.writes = []
        self.user_membership = []
        self.counter = 20

    def next_id(self):
        self.counter += 1
        return uid(self.counter)

    def request(self, method, path, body=None, **options):
        if method != "GET":
            self.writes.append((method, path, copy.deepcopy(body)))
        if path.startswith("/me?"):
            return {"id": ADMIN, "userPrincipalName": "admin@m365.example"}
        if path.startswith("/users/"):
            return {"id": USER, "userPrincipalName": "user@m365.example",
                    "accountEnabled": True, "userType": "Member"}
        if method == "POST" and path == "/applications":
            app = {**copy.deepcopy(body), "id": self.next_id(), "appId": self.next_id()}
            self.apps[app["id"]] = app
            return copy.deepcopy(app)
        if path.startswith("/applications/") and "/federatedIdentityCredentials" not in path:
            app = self.apps[path.split("/")[2].split("?")[0]]
            if method == "PATCH":
                app.update(copy.deepcopy(body))
                return {}
            return copy.deepcopy(app)
        if method == "POST" and path == "/servicePrincipals":
            sp = {"id": self.next_id(), "appId": body["appId"]}
            if body["appId"] == workiq.WORKIQ_APP:
                sp.update(accountEnabled=True, oauth2PermissionScopes=[
                    {"id": workiq.WORKIQ_SCOPE, "value": "WorkIQAgent.Ask", "isEnabled": True}
                ])
            self.sps[body["appId"]] = sp
            return copy.deepcopy(sp)
        if method == "POST" and path.endswith("/federatedIdentityCredentials"):
            credential = {**copy.deepcopy(body), "id": self.next_id()}
            self.credentials[path] = [credential]
            return copy.deepcopy(credential)
        if method == "POST" and path == "/oauth2PermissionGrants":
            grant = {**copy.deepcopy(body), "id": self.next_id()}
            self.grants.append(grant)
            return copy.deepcopy(grant)
        raise AssertionError((method, path, body))

    def collection(self, path):
        if path.startswith("/organization?"):
            return [{"id": self.tenant}]
        if path == f"/users/{USER}/transitiveMemberOf":
            return self.user_membership
        if path.endswith("/federatedIdentityCredentials"):
            return copy.deepcopy(self.credentials.get(path, []))
        parsed = urllib.parse.urlsplit(path)
        query = urllib.parse.parse_qs(parsed.query)["$filter"][0]
        value = query.split("'", 1)[1].rsplit("'", 1)[0].replace("''", "'")
        if parsed.path == "/applications":
            return [copy.deepcopy(app) for app in self.apps.values() if app["displayName"] == value]
        if parsed.path == "/servicePrincipals":
            return [copy.deepcopy(self.sps[value])] if value in self.sps else []
        if parsed.path == "/oauth2PermissionGrants":
            return [copy.deepcopy(grant) for grant in self.grants if grant["clientId"] == value]
        raise AssertionError(path)


class ProvisionWorkIQTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict("os.environ", {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.track2 = patch.object(workiq, "TRACK2_CONFIG", Path("tests/nonexistent-track2-config"))
        self.track2.start()
        self.addCleanup(self.track2.stop)
        self.azure_profile = patch.object(workiq, "verify_azure_profile")
        self.azure_profile.start()
        self.addCleanup(self.azure_profile.stop)
        self.search_identity = patch.object(workiq, "verify_search_identity")
        self.search_identity.start()
        self.addCleanup(self.search_identity.stop)
        billing = patch.object(workiq.workiq_billing, "verify_user")
        self.verify_billing = billing.start()
        self.addCleanup(billing.stop)
        self.config = workiq.Config(
            TENANT, AZURE, "admin@m365.example", "user@m365.example", "azure@azure.example",
            f"https://login.microsoftonline.com/{AZURE}/v2.0", SUBJECT,
            "/separate-workiq-auth", "/separate-azure-demo", "publisher@m365.example",
        )
        self.approval = workiq.Approval(True, TENANT, True)
        self.graph = FakeGraph()

    def provision(self, approval=None, **kwargs):
        with contextlib.redirect_stderr(io.StringIO()):
            return workiq.provision(self.config, self.graph, approval or self.approval, **kwargs)

    def test_create_and_explicit_reuse_are_idempotent(self):
        result = self.provision()
        self.assertEqual(result["apiConsent"], "missing")
        self.assertEqual(result["clientConsent"], "missing")
        self.assertEqual(result["userObjectId"], USER)
        self.assertEqual(result["env"]["IQ_WORKIQ_APP_ID"], result["applicationId"])
        self.assertFalse(any(path == "/oauth2PermissionGrants" for _, path, _ in self.graph.writes))
        self.graph.writes.clear()
        again = self.provision(api_object_id=result["apiObjectId"], client_object_id=result["clientObjectId"])
        self.assertEqual(result, again)
        self.assertEqual(self.graph.writes, [])
        with self.assertRaisesRegex(workiq.ProvisionError, "explicitly pass"):
            self.provision()

    def test_admin_and_user_grants_require_separate_approval_and_are_reused(self):
        result = self.provision()
        ids = {"api_object_id": result["apiObjectId"], "client_object_id": result["clientObjectId"]}
        bad = replace(self.approval, grant_admin=True, confirm_admin_tenant=AZURE)
        self.graph.writes.clear()
        with self.assertRaisesRegex(workiq.ProvisionError, "Tenant-wide"):
            self.provision(bad, **ids)
        self.assertEqual(self.graph.writes, [])
        bad_user = replace(self.approval, grant_user=True, confirm_user="other@m365.example")
        with self.assertRaisesRegex(workiq.ProvisionError, "User consent"):
            self.provision(bad_user, **ids)
        good = replace(self.approval, grant_admin=True, confirm_admin_tenant=TENANT,
                       grant_user=True, confirm_user=self.config.workiq_upn)
        result = self.provision(good, **ids)
        self.assertEqual((result["apiConsent"], result["clientConsent"]), ("created", "created"))
        self.assertTrue(result["ready"])
        grants = [body for _, path, body in self.graph.writes if path == "/oauth2PermissionGrants"]
        self.assertEqual([item["consentType"] for item in grants], ["AllPrincipals", "Principal"])
        self.assertNotIn("principalId", grants[0])
        self.assertEqual(grants[1]["principalId"], USER)
        self.graph.writes.clear()
        result = self.provision(self.approval, **ids)
        self.assertEqual((result["apiConsent"], result["clientConsent"]), ("verified", "verified"))
        self.assertEqual(self.graph.writes, [])

    def test_wrong_tenant_and_identity_stop_before_writes(self):
        self.graph.tenant = AZURE
        with self.assertRaisesRegex(workiq.ProvisionError, "tenant or administrator"):
            self.provision()
        self.assertFalse(self.graph.writes)
        self.graph.tenant = TENANT
        with self.assertRaisesRegex(workiq.ProvisionError, "Issuer"):
            workiq.provision(replace(self.config, issuer=f"https://login.microsoftonline.com/{TENANT}/v2.0"),
                             self.graph, self.approval)
        self.assertFalse(self.graph.writes)
        with self.assertRaisesRegex(workiq.ProvisionError, "separate AZURE_CONFIG_DIR"):
            workiq.provision(replace(self.config, azure_config_dir=self.config.azure_demo_config_dir),
                             self.graph, self.approval)
        with patch.object(self.graph, "request", return_value={"id": ADMIN, "userPrincipalName": "other@m365.example"}):
            with self.assertRaisesRegex(workiq.ProvisionError, "tenant or administrator"):
                self.provision()
        self.assertFalse(self.graph.writes)

    def test_existing_grants_with_extra_scopes_are_not_overwritten(self):
        result = self.provision()
        good = replace(self.approval, grant_admin=True, confirm_admin_tenant=TENANT)
        ids = {"api_object_id": result["apiObjectId"], "client_object_id": result["clientObjectId"]}
        self.provision(good, **ids)
        self.graph.grants[0]["scope"] += " Other.Scope"
        self.graph.writes.clear()
        with self.assertRaisesRegex(workiq.ProvisionError, "different scopes"):
            self.provision(good, **ids)
        self.assertFalse(self.graph.writes)

    def test_conflicting_federation_is_not_overwritten(self):
        result = self.provision()
        self.graph.credentials[next(iter(self.graph.credentials))][0]["subject"] = uid(99)
        self.graph.writes.clear()
        with self.assertRaisesRegex(workiq.ProvisionError, "credential differs"):
            self.provision(api_object_id=result["apiObjectId"], client_object_id=result["clientObjectId"])
        self.assertFalse(self.graph.writes)

    def test_missing_workiq_sp_and_unapproved_apply_stop_before_writes(self):
        del self.graph.sps[workiq.WORKIQ_APP]
        with self.assertRaisesRegex(workiq.ProvisionError, "enable Work IQ first"):
            self.provision()
        self.assertFalse(self.graph.writes)
        with self.assertRaisesRegex(workiq.ProvisionError, "Writes require"):
            self.provision(replace(self.approval, preview_and_billing_ack=False))
        self.assertFalse(self.graph.writes)

    def test_query_user_with_directory_role_is_blocked_before_billing(self):
        self.graph.user_membership = [{"@odata.type": "#microsoft.graph.directoryRole", "id": uid(90)}]
        with self.assertRaisesRegex(workiq.ProvisionError, "directory role"):
            self.provision()
        self.verify_billing.assert_not_called()
        self.assertFalse(self.graph.writes)

    def test_explicit_workiq_activation_waits_for_billing_and_reuses_the_principal(self):
        del self.graph.sps[workiq.WORKIQ_APP]
        opts = replace(self.approval, enable_workiq=True, billing_policy=uid(90), billing_group=uid(91))
        self.verify_billing.side_effect = workiq.workiq_billing.BillingError("No verified billing")
        with self.assertRaisesRegex(workiq.workiq_billing.BillingError, "No verified billing"):
            self.provision(opts)
        self.assertFalse(self.graph.writes)

        self.verify_billing.side_effect = None
        result = self.provision(opts)
        self.verify_billing.assert_called_with(self.graph, USER, approved_policy=uid(90), approved_group=uid(91))
        self.assertEqual(self.graph.writes[0], ("POST", "/servicePrincipals", {"appId": workiq.WORKIQ_APP}))
        self.assertFalse(any(path == "/oauth2PermissionGrants" for _, path, _ in self.graph.writes))
        self.graph.writes.clear()
        self.provision(opts, api_object_id=result["apiObjectId"], client_object_id=result["clientObjectId"])
        self.assertFalse(self.graph.writes)

    def test_live_audit_distinguishes_denied_billing_from_missing_activation_and_apps(self):
        del self.graph.sps[workiq.WORKIQ_APP]
        with patch.object(workiq.workiq_billing, "inventory", side_effect=workiq.ProvisionError("Graph GET returned HTTP 403")):
            result = workiq.audit(self.graph, tenant=TENANT, azure_tenant=AZURE, admin_upn=self.config.admin_upn)
        checks = result["checks"]
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(checks["billingPolicies"], {"status": "blocked", "error": "Graph GET returned HTTP 403"})
        self.assertEqual(checks["workIQActivation"], {"status": "missing"})
        self.assertEqual(checks["appsAndConsent"], {"status": "missing", "namedApiApps": 0, "namedPublicClients": 0})
        self.assertEqual(checks["userBilling"], {"status": "not-run"})
        self.verify_billing.assert_not_called()
        self.assertFalse(self.graph.writes)

    def test_audit_rechecks_pinned_app_consents_and_federation_without_modifying_them(self):
        result = self.provision(replace(self.approval, grant_admin=True, confirm_admin_tenant=TENANT,
                                        grant_user=True, confirm_user=self.config.workiq_upn))
        self.graph.writes.clear()
        with (
            patch.dict("os.environ", result["env"] | {"IQ_SEARCH_PRINCIPAL_ID": SUBJECT}),
            patch.object(workiq.workiq_billing, "inventory", return_value={"count": 1, "enabled": 1}),
        ):
            settings = dict(tenant=TENANT, azure_tenant=AZURE, admin_upn=self.config.admin_upn,
                            query_upn=self.config.workiq_upn, api_object_id=result["apiObjectId"],
                            client_object_id=result["clientObjectId"])
            self.assertEqual(workiq.audit(self.graph, **settings)["status"], "ready")
            self.graph.grants.pop()
            consent = workiq.audit(self.graph, **settings)["checks"]["appsAndConsent"]
        self.assertEqual(consent, {"status": "missing", "apiConsent": "verified", "clientConsent": "missing"})
        self.assertFalse(self.graph.writes)

    def test_azure_profile_validates_selected_tenant_and_account(self):
        self.azure_profile.stop()
        profile = '{"subscriptions":[{"isDefault":true,"tenantId":"' + AZURE + '",' \
                  '"state":"Enabled","user":{"type":"user","name":"azure@azure.example"}}]}'
        with patch.object(Path, "read_text", return_value=profile):
            workiq.verify_azure_profile(self.config)
            with self.assertRaisesRegex(workiq.ProvisionError, "profile tenant"):
                workiq.verify_azure_profile(replace(self.config, azure_account="wrong@azure.example"))
            with self.assertRaisesRegex(workiq.ProvisionError, "profile tenant"):
                workiq.verify_azure_profile(replace(self.config, azure_tenant=TENANT))

    def test_cli_default_plan_is_offline_and_never_authenticates(self):
        args = [
            "--m365-tenant", TENANT, "--azure-tenant", AZURE, "--admin-upn", self.config.admin_upn,
            "--workiq-upn", self.config.workiq_upn, "--track2-upn", self.config.track2_upn,
            "--azure-account", self.config.azure_account, "--issuer", self.config.issuer,
            "--subject", SUBJECT, "--azure-config-dir", self.config.azure_config_dir,
            "--azure-demo-config-dir", self.config.azure_demo_config_dir,
        ]
        with patch.object(workiq.env_config, "load_env"), patch.object(workiq, "interactive_graph") as sign_in, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(workiq.main(args), 0)
            sign_in.assert_not_called()

    def test_dotenv_state_recovers_after_interrupted_creation(self):
        stored = {}
        snapshot = {}
        calls = []

        def load(path=None, *, environ=None):
            environ.update(stored)
            return tuple(stored)

        def write(values, path=None, *, environ=None, fill_empty=False, match_existing=None):
            calls.append((dict(values), environ, fill_empty))
            for key, value in values.items():
                if key not in environ and not stored.get(key):
                    stored[key] = value
            return tuple(values)

        original_request = self.graph.request
        interrupted = False

        def fail_after_create(method, path, body=None, **options):
            nonlocal interrupted
            if method == "GET" and path.startswith("/applications/") and not interrupted:
                interrupted = True
                raise workiq.ProvisionError("Simulated interruption after creation")
            return original_request(method, path, body, **options)

        with patch.object(workiq.env_config, "load_env", side_effect=load), \
                patch.object(workiq.env_config, "write_env_defaults", side_effect=write):
            state = workiq.LocalState("ignored.env", snapshot)
            with patch.object(self.graph, "request", side_effect=fail_after_create):
                with self.assertRaisesRegex(workiq.ProvisionError, "interruption"):
                    self.provision(state=state)
            api_object = stored["IQ_WORKIQ_API_OBJECT_ID"]
            self.assertIn(api_object, self.graph.apps)
            result = self.provision(state=state)
            self.assertEqual(result["apiObjectId"], api_object)
            self.assertEqual(stored["IQ_WORKIQ_FEDERATED_CREDENTIAL_ID"], result["federatedCredentialId"])
            self.assertEqual(workiq.os.environ["IQ_WORKIQ_FEDERATED_CREDENTIAL_ID"], result["federatedCredentialId"])
            self.assertEqual(stored["IQ_WORKIQ_USER_OID"], USER)
            self.assertEqual(stored["IQ_M365_TENANT_ID"], TENANT)
            self.graph.writes.clear()
            self.provision(state=state)
            self.assertFalse(self.graph.writes)
            saved_federation = stored["IQ_WORKIQ_FEDERATED_CREDENTIAL_ID"]
            stored["IQ_WORKIQ_FEDERATED_CREDENTIAL_ID"] = uid(99)
            with self.assertRaisesRegex(workiq.ProvisionError, "saved federated credential"):
                self.provision(state=state)
            self.assertFalse(self.graph.writes)
            stored["IQ_WORKIQ_FEDERATED_CREDENTIAL_ID"] = saved_federation
            self.assertTrue(all(environ == snapshot and fill for _, environ, fill in calls))

    def test_external_state_values_can_be_persisted_without_overriding_them(self):
        stored = {}
        external = {"IQ_M365_TENANT_ID": TENANT}

        def load(path=None, *, environ=None):
            environ.update(stored)
            return tuple(stored)

        def write(values, path=None, *, environ=None, fill_empty=False, match_existing=None):
            for key, value in values.items():
                if key not in environ and not stored.get(key):
                    stored[key] = value
            return tuple(values)

        with patch.object(workiq.env_config, "load_env", side_effect=load), \
                patch.object(workiq.env_config, "write_env_defaults", side_effect=write):
            state = workiq.LocalState("ignored.env", external)
            state.save({"IQ_M365_TENANT_ID": TENANT})
            self.assertEqual(stored["IQ_M365_TENANT_ID"], TENANT)
            with self.assertRaisesRegex(workiq.ProvisionError, "conflicts"):
                state.save({"IQ_M365_TENANT_ID": AZURE})

    def test_dotenv_conflicts_and_external_values_are_rejected(self):
        saved = {"IQ_WORKIQ_API_OBJECT_ID": uid(50), "IQ_WORKIQ_APP_ID": uid(51)}

        def load(path=None, *, environ=None):
            environ.update(saved)
            return tuple(saved)

        with patch.object(workiq.env_config, "load_env", side_effect=load), \
                patch.object(workiq.env_config, "write_env_defaults") as write:
            with self.assertRaisesRegex(workiq.ProvisionError, "original environment"):
                workiq.LocalState("ignored.env", {"IQ_WORKIQ_API_OBJECT_ID": uid(52)})
            state = workiq.LocalState("ignored.env", {})
            with self.assertRaisesRegex(workiq.ProvisionError, "explicitly selected"):
                self.provision(state=state, api_object_id=uid(52))
            self.assertFalse(self.graph.writes)
            write.assert_not_called()

    def test_search_arm_identity_is_verified_before_graph_or_state_writes(self):
        self.search_identity.stop()
        target = SimpleNamespace(subscription=uid(90), search_id="/search-id")
        identity = Mock()
        identity.token.return_value = "in-memory-arm-token"
        service = {"identity": {"tenantId": AZURE}}
        with patch.object(workiq.provision_foundry_iq.Target, "from_environment", return_value=target), \
                patch.object(workiq.auth, "AzureDemoIdentity", return_value=identity), \
                patch.object(workiq.live_demo, "_json_request", return_value=service), \
                patch.object(workiq.provision_foundry_iq, "_verify_service", return_value=uid(99)) as verify:
            with self.assertRaisesRegex(workiq.ProvisionError, "Search ARM identity"):
                self.provision()
            verify.return_value = SUBJECT
            service["identity"]["tenantId"] = TENANT
            with self.assertRaisesRegex(workiq.ProvisionError, "Search ARM identity"):
                self.provision()
            self.assertFalse(self.graph.writes)
            self.assertEqual(identity.token.call_count, 2)
            identity.token.assert_called_with(scope=f"{workiq.provision_foundry_iq.ARM}/.default",
                                              subscription=target.subscription)
        self.assertNotIn("AZURE_CONFIG_DIR", workiq.os.environ)

    def test_env_defaults_and_explicit_cli_precedence(self):
        values = {
            "IQ_M365_TENANT_ID": TENANT, "IQ_AZURE_TENANT_ID": AZURE,
            "IQ_WORKIQ_ADMIN_ACCOUNT": self.config.admin_upn, "IQ_WORKIQ_ACCOUNT": self.config.workiq_upn,
            "IQ_AZURE_ACCOUNT": self.config.azure_account, "IQ_M365_ACCOUNT": self.config.track2_upn,
            "IQ_SEARCH_PRINCIPAL_ID": SUBJECT, "IQ_WORKIQ_AZURE_CONFIG_DIR": self.config.azure_config_dir,
            "AZURE_CONFIG_DIR": self.config.azure_demo_config_dir,
        }

        def load(path=None, *, environ=None):
            target = workiq.os.environ if environ is None else environ
            for key, value in values.items():
                target.setdefault(key, value)
            return tuple(values)

        out = io.StringIO()
        with patch.object(workiq.env_config, "load_env", side_effect=load), \
                patch.object(workiq, "Config", wraps=workiq.Config) as factory, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(workiq.main(["--admin-upn", "explicit@m365.example"]), 0)
        self.assertEqual(factory.call_args.args[2], "explicit@m365.example")
        self.assertEqual(json.loads(out.getvalue())["tenant"], TENANT)

    def test_apply_search_mismatch_precedes_interactive_graph_login(self):
        args = [
            "--m365-tenant", TENANT, "--azure-tenant", AZURE, "--admin-upn", self.config.admin_upn,
            "--workiq-upn", self.config.workiq_upn, "--track2-upn", self.config.track2_upn,
            "--azure-account", self.config.azure_account, "--subject", SUBJECT,
            "--azure-config-dir", self.config.azure_config_dir, "--azure-demo-config-dir",
            self.config.azure_demo_config_dir, "--provisioning-client-id", uid(80),
            "--apply", "--confirm-tenant", TENANT, "--ack-preview-and-billing",
        ]
        state = Mock()
        state.object_id.return_value = None
        with patch.object(workiq.env_config, "load_env"), \
                patch.object(workiq, "LocalState", return_value=state), \
                patch.object(workiq, "verify_search_identity", side_effect=workiq.ProvisionError("ARM mismatch")), \
                patch.object(workiq, "interactive_graph") as sign_in, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(workiq.main(args), 1)
            sign_in.assert_not_called()
            state.save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
