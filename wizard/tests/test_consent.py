import contextlib
import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import unquote

from tools import env_config, provision_workiq_auth as wi, workiq_billing
from wizard import consent
from wizard.state import Journal

TENANT = "11111111-1111-4111-8111-111111111111"
CLIENT = "22222222-2222-4222-8222-222222222222"
APP = "33333333-3333-4333-8333-333333333333"
PRINCIPAL = "44444444-4444-4444-8444-444444444444"
RESOURCE = "55555555-5555-4555-8555-555555555555"
ADMIN = "66666666-6666-4666-8666-666666666666"
OTHER = "77777777-7777-4777-8777-777777777777"
UPN = "admin@demo.example"
CONFIRM = "CONSENT " + CLIENT


def settings():
    return {
        "IQ_M365_TENANT_ID": TENANT, "IQ_M365_ADMIN_ACCOUNT": UPN,
        "IQ_M365_ADMIN_AZURE_CONFIG_DIR": "/isolated/admin-cache",
        "IQ_WORKIQ_PROVISIONING_CLIENT_ID": CLIENT,
        workiq_billing.MODE: "existing-effective",
    }


def grant(identifier, scopes, *, kind="AllPrincipals", subject=None, resource=RESOURCE):
    return {
        "id": identifier, "clientId": PRINCIPAL, "resourceId": resource,
        "consentType": kind, "principalId": subject, "scope": " ".join(sorted(scopes)),
    }


class ConsentGraph:
    def __init__(self):
        self.scopes = {"DelegatedPermissionGrant.ReadWrite.All"}
        self.app = {
            "id": APP, "appId": CLIENT, "displayName": "Reviewed provisioning app",
            "signInAudience": "AzureADMyOrg", "isFallbackPublicClient": True,
            "publicClient": {"redirectUris": ["http://localhost"]},
        }
        values = settings()
        scopes = consent.required_scopes(values, grant_native=True, assign_license=True)
        scopes |= consent.required_scopes(values | {workiq_billing.MODE: "managed"}, create_group=True)
        self.resource = {
            "id": RESOURCE, "appId": consent.GRAPH_APP,
            "oauth2PermissionScopes": [{"value": scope, "isEnabled": True} for scope in sorted(scopes)],
        }
        self.grants = [
            grant("tenant-read", {"User.Read", "Directory.Read.All", "openid", "profile"}),
            grant("other-user", {"Mail.Read"}, kind="Principal", subject=OTHER),
            grant("other-resource", {"unrelated.scope"}, resource=OTHER),
        ]
        self.writes = []
        self.tenant, self.admin = TENANT, UPN
        self.fail_write = False
        self.fail_after_commit = False
        self.drop_write = False

    def collection(self, path):
        if path.startswith("/organization?"):
            result = [{"id": self.tenant}]
        elif path.startswith("/applications?"):
            result = [self.app]
        elif path.startswith("/servicePrincipals?"):
            result = [self.resource] if consent.GRAPH_APP in path else [{"id": PRINCIPAL, "appId": CLIENT}]
        elif path.startswith("/oauth2PermissionGrants?"):
            result = self.grants
        else:
            raise AssertionError(path)
        return copy.deepcopy(result)

    def request(self, method, path, body=None, **kwargs):
        if method == "GET" and path.startswith("/me?"):
            return {"id": ADMIN, "userPrincipalName": self.admin}
        self.writes.append((method, path, copy.deepcopy(body), kwargs))
        if self.fail_write:
            raise wi.ProvisionError("Graph write denied; inspect before retrying.")
        if method == "POST" and path == "/oauth2PermissionGrants":
            result = body | {"id": "created-admin-grant"}
            if not self.drop_write:
                self.grants.append(result)
        elif method == "PATCH" and path.startswith("/oauth2PermissionGrants/"):
            self_grant = next(item for item in self.grants if item["id"] == unquote(path.rsplit("/", 1)[1]))
            if not self.drop_write:
                self_grant.update(body)
            result = {}
        else:
            raise AssertionError((method, path, body))
        if self.fail_after_commit:
            self.fail_after_commit = False
            raise wi.ProvisionError("Graph response timed out; inspect actual grants.")
        return copy.deepcopy(result)


class ProvisioningConsentTests(unittest.TestCase):
    def test_pinned_existing_query_user_does_not_request_user_write_consent(self):
        values = self.values | {"IQ_WORKIQ_ACCOUNT": "adile@example.test", "IQ_WORKIQ_USER_OID": ADMIN}
        scopes = consent.required_scopes(values)
        self.assertNotIn("User.ReadWrite.All", scopes)
        self.assertNotIn("LicenseAssignment.ReadWrite.All", scopes)
        self.assertIn("User.ReadWrite.All", consent.required_scopes(values, assign_license=True))

    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.output = self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.stack.enter_context(patch.dict(os.environ, {}, clear=True))
        self.stack.enter_context(patch.object(consent.sys.stdin, "isatty", return_value=True))
        self.values = settings()
        self.graph = ConsentGraph()

    def review(self, **options):
        return consent.review(self.graph, self.values, **options)

    def apply(self, reviewed, **options):
        return consent.apply_review(self.graph, self.values, reviewed, confirmation=CONFIRM, **options)

    def test_scopes_follow_actual_stage_helpers_and_exclude_unselected_writes(self):
        scopes = consent.required_scopes(self.values)
        self.assertIn("User.ReadWrite.All", scopes)
        self.assertNotIn(workiq_billing.POLICY_WRITE_SCOPE, scopes)
        self.assertNotIn(workiq_billing.ASSIGN_SCOPE, scopes)
        self.assertNotIn("Group.ReadWrite.All", scopes)
        self.assertNotIn("LicenseAssignment.ReadWrite.All", scopes)
        self.assertNotIn("DelegatedPermissionGrant.ReadWrite.All", scopes)
        self.assertIn("DelegatedPermissionGrant.ReadWrite.All",
                      consent.required_scopes(self.values, grant_native=True))
        self.assertIn("LicenseAssignment.ReadWrite.All",
                      consent.required_scopes(self.values, assign_license=True))
        managed = self.values | {workiq_billing.MODE: "managed"}
        scopes = consent.required_scopes(managed, create_group=True)
        self.assertTrue({workiq_billing.POLICY_WRITE_SCOPE, workiq_billing.ASSIGN_SCOPE, "Group.ReadWrite.All"} <= scopes)
        with self.assertRaisesRegex(ValueError, "Existing-effective"):
            consent.required_scopes(self.values, create_group=True)

    def test_default_review_and_bad_approval_never_write(self):
        with patch.object(consent, "administrator_graph", return_value=self.graph) as connect:
            reviewed = consent.prepare(self.values)
        connect.assert_called_once_with(self.values, apply=False)
        self.assertEqual(reviewed["status"], "needs-consent")
        for answer in ("", "y", "CONSENT " + OTHER):
            with self.assertRaisesRegex(ValueError, "not explicitly approved"):
                consent.apply_review(self.graph, self.values, reviewed, confirmation=answer)
        self.assertEqual(self.graph.writes, [])

    def test_missing_bootstrap_authority_and_noninteractive_approval_stop_without_writes(self):
        self.graph.scopes = {"Directory.Read.All"}
        prompt = Mock(return_value=CONFIRM)
        with patch.object(consent, "administrator_graph", return_value=self.graph), \
                self.assertRaisesRegex(ValueError, "separately approved"):
            consent.prepare(self.values, apply=True, prompt=prompt)
        prompt.assert_not_called()
        with self.assertRaisesRegex(ValueError, "establish bootstrap"):
            self.apply(self.review())
        self.graph.scopes = {"DelegatedPermissionGrant.ReadWrite.All"}
        with patch.object(consent, "administrator_graph", return_value=self.graph), \
                patch.object(consent.sys.stdin, "isatty", return_value=False), \
                self.assertRaisesRegex(ValueError, "interactive terminal"):
            consent.prepare(self.values, apply=True, prompt=prompt)
        self.assertEqual(self.graph.writes, [])

    def test_create_adds_only_missing_scopes_for_the_pinned_admin_and_is_idempotent(self):
        before_app = copy.deepcopy(self.graph.app)
        before_grants = copy.deepcopy(self.graph.grants)
        reviewed = self.review(grant_native=True)
        result = self.apply(reviewed, grant_native=True)
        self.assertEqual(result["status"], "ready")
        method, path, body, keywords = self.graph.writes[0]
        self.assertEqual((method, path, keywords), ("POST", "/oauth2PermissionGrants", {"expected_status": 201}))
        self.assertEqual(body, {
            "clientId": PRINCIPAL, "resourceId": RESOURCE, "consentType": "Principal",
            "principalId": ADMIN, "scope": " ".join(reviewed["missingScopes"]),
        })
        self.assertEqual(self.graph.grants[:-1], before_grants)
        self.assertEqual(self.graph.app, before_app)
        self.apply(self.review(grant_native=True), grant_native=True)
        self.assertEqual(len(self.graph.writes), 1)

    def test_extend_principal_preserves_its_existing_scopes_and_every_other_grant(self):
        self.graph.grants.append(grant("admin-grant", {"Mail.Read"}, kind="Principal", subject=ADMIN))
        before = copy.deepcopy(self.graph.grants[:-1])
        reviewed = self.review(assign_license=True)
        result = self.apply(reviewed, assign_license=True)
        self.assertEqual(result["status"], "ready")
        method, path, body, keywords = self.graph.writes[0]
        self.assertEqual((method, path, keywords), ("PATCH", "/oauth2PermissionGrants/admin-grant", {"expected_status": 204}))
        self.assertEqual(set(body["scope"].split()), {"Mail.Read"} | set(reviewed["missingScopes"]))
        self.assertEqual(self.graph.grants[:-1], before)
        self.assertNotIn("User.Read", body["scope"].split())

    def test_already_consenting_all_principals_needs_no_write_or_bootstrap_authority(self):
        self.graph.grants[0]["scope"] = " ".join(sorted(consent.required_scopes(self.values)))
        self.graph.scopes = {"Directory.Read.All"}
        self.assertEqual(self.apply(self.review())["status"], "ready")
        self.assertEqual(self.graph.writes, [])

    def test_registered_browser_client_does_not_require_fallback_public_client(self):
        for fallback in (None, False):
            with self.subTest(fallback=fallback):
                self.graph.app["isFallbackPublicClient"] = fallback
                before = copy.deepcopy(self.graph.app)
                reviewed = self.review(grant_native=True)
                self.assertEqual(self.apply(reviewed, grant_native=True)["status"], "ready")
                self.assertEqual(self.graph.app, before)

    def test_wrong_tenant_admin_or_client_and_unexpected_app_config_stop(self):
        for field in ("tenant", "admin"):
            with self.subTest(field=field):
                old = getattr(self.graph, field)
                setattr(self.graph, field, OTHER if field == "tenant" else "other@demo.example")
                with self.assertRaisesRegex(ValueError, "does not match"):
                    self.review()
                setattr(self.graph, field, old)
        for change in (
            {"appId": OTHER}, {"signInAudience": "AzureADMultipleOrgs"},
            {"publicClient": None}, {"publicClient": {"redirectUris": []}},
            {"publicClient": {"redirectUris": "http://localhost"}},
        ):
            with self.subTest(change=change):
                original = self.graph.app
                self.graph.app = original | change
                with self.assertRaisesRegex(ValueError, "single-tenant public"):
                    self.review()
                self.graph.app = original
        self.assertEqual(self.graph.writes, [])

    def test_disabled_scopes_duplicate_grants_and_changed_review_stop(self):
        self.graph.resource["oauth2PermissionScopes"][0]["isEnabled"] = False
        with self.assertRaisesRegex(ValueError, "lacks enabled"):
            self.review()
        self.graph.resource["oauth2PermissionScopes"][0]["isEnabled"] = True
        self.graph.grants.extend([
            grant("duplicate-1", {"User.Read"}, kind="Principal", subject=ADMIN),
            grant("duplicate-2", {"Mail.Read"}, kind="Principal", subject=ADMIN),
        ])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.review()
        self.graph.grants = self.graph.grants[:-2]
        reviewed = self.review()
        self.graph.grants[0]["scope"] += " Mail.Read"
        with self.assertRaisesRegex(ValueError, "changed during review"):
            self.apply(reviewed)
        reviewed = self.review()
        self.graph.app["publicClient"]["redirectUris"].append("http://localhost:6789")
        with self.assertRaisesRegex(ValueError, "changed during review"):
            self.apply(reviewed)
        self.assertEqual(self.graph.writes, [])

    def test_denied_ambiguous_and_unverified_writes_are_not_retried(self):
        self.graph.fail_write = True
        with self.assertRaisesRegex(ValueError, "denied"):
            self.apply(self.review())
        self.assertEqual(len(self.graph.writes), 1)
        self.graph.fail_write = False
        self.graph.fail_after_commit = True
        with self.assertRaisesRegex(ValueError, "timed out"):
            self.apply(self.review())
        self.assertEqual(len(self.graph.writes), 2)
        self.assertEqual(self.apply(self.review())["status"], "ready")
        self.assertEqual(len(self.graph.writes), 2)
        self.graph.grants.pop()
        self.graph.drop_write = True
        with self.assertRaisesRegex(ValueError, "verification changed or failed"):
            self.apply(self.review())
        self.assertEqual(len(self.graph.writes), 3)

    def test_post_write_verification_rejects_unexpected_changes_to_other_grants(self):
        reviewed = self.review()
        write = self.graph.request

        def change_other_grant(*args, **kwargs):
            result = write(*args, **kwargs)
            if args[0] != "GET":
                self.graph.grants[0]["scope"] += " Mail.Read"
            return result

        with patch.object(self.graph, "request", side_effect=change_other_grant), \
                self.assertRaisesRegex(ValueError, "verification changed or failed"):
            self.apply(reviewed)
        self.assertEqual(len(self.graph.writes), 1)

    def test_bootstrap_uses_isolated_existing_cli_context_and_rejects_self_consent(self):
        self.graph._token = "in-memory-test-token"
        values = self.values | {"IQ_WORKIQ_ADMIN_ACCOUNT": "override@demo.example",
                                "IQ_WORKIQ_AZURE_CONFIG_DIR": "/isolated/workiq-cache"}
        with patch.object(wi, "_cached_admin_graph", return_value=self.graph) as cached, \
                patch.object(consent.auth, "token_claims", return_value={"azp": OTHER}):
            self.assertIs(consent.administrator_graph(values), self.graph)
        cached.assert_called_once_with(TENANT, "override@demo.example", "/isolated/workiq-cache", read_only=True)
        with patch.object(wi, "_cached_admin_graph", return_value=self.graph), \
                patch.object(consent.auth, "token_claims", return_value={"appid": CLIENT}), \
                self.assertRaisesRegex(ValueError, "separately preauthorized"):
            consent.administrator_graph(values, apply=True)
        self.assertEqual(self.graph.writes, [])

    def test_cli_requires_exact_tenant_and_pinned_client_and_keeps_review_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            env_config.write_env_defaults(self.values, path, environ={})
            state = Path(directory) / "wizard/.state"
            with patch.object(env_config, "DEFAULT_PATH", path), \
                    patch.object(consent, "administrator_graph", return_value=self.graph) as connect, \
                    patch.object(consent, "Journal", return_value=Journal(state)):
                self.assertEqual(consent.main(["--apply", "--confirm-tenant", OTHER]), 1)
                self.assertEqual(consent.main(["--client-id", OTHER]), 1)
                connect.assert_not_called()
                self.assertEqual(consent.main([]), 0)
                connect.assert_called_once_with(self.values, apply=False)
                self.assertFalse(state.exists())
                with patch("builtins.input", return_value=CONFIRM):
                    self.assertEqual(consent.main(["--apply", "--confirm-tenant", TENANT]), 0)
                self.assertFalse((state / "progress.json").exists())
            loaded = {}
            env_config.load_env(path, environ=loaded)
            self.assertEqual(loaded, self.values)
            self.assertEqual(len(self.graph.writes), 1)

    def test_cli_configuration_changes_during_approval_stop_before_write(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            env_config.write_env_defaults(self.values, path, environ={})

            def answer(_):
                env_config.write_env_defaults({"IQ_SEARCH_NAME": "changed"}, path, environ={}, fill_empty=True)
                return CONFIRM

            with patch.object(env_config, "DEFAULT_PATH", path), \
                    patch.object(consent, "administrator_graph", return_value=self.graph), \
                    patch.object(consent, "Journal", return_value=Journal(Path(directory) / "wizard/.state")), \
                    patch("builtins.input", side_effect=answer):
                self.assertEqual(consent.main(["--apply", "--confirm-tenant", TENANT]), 1)
            self.assertEqual(self.graph.writes, [])

    def test_standalone_apply_honors_the_existing_wizard_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            env_config.write_env_defaults(self.values, path, environ={})
            state = Path(directory) / "wizard/.state"
            with Journal(state).lock(), patch.object(env_config, "DEFAULT_PATH", path), \
                    patch.object(consent, "administrator_graph") as connect, \
                    patch.object(consent, "Journal", return_value=Journal(state)):
                self.assertEqual(consent.main(["--apply", "--confirm-tenant", TENANT]), 1)
            connect.assert_not_called()
            self.assertFalse((state / "progress.json").exists())


if __name__ == "__main__":
    unittest.main()
