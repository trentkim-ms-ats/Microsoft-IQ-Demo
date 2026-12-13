from contextlib import redirect_stderr, redirect_stdout
import copy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import grant_m365_consent as consent


class GrantM365ConsentTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "tenantId": "tenant-id",
            "publisherUpn": "publisher@example.com",
            "teamDisplayName": "demo",
        }
        self.state = {
            "tenantId": "tenant-id",
            "publisherUpn": "publisher@example.com",
            "applicationObjectId": "app-object-id",
            "clientId": "client-id",
            "servicePrincipalId": "client-sp-id",
        }
        self.admin = "admin@example.com"
        self.scope_ids = {name: f"id-{name}" for name in consent.SCOPES}
        self.graph_sp = {
            "id": "graph-sp-id",
            "oauth2PermissionScopes": [
                {"value": name, "id": value, "isEnabled": True}
                for name, value in self.scope_ids.items()
            ],
        }
        self.app = {
            **consent._app_body(self.scope_ids),
            "id": "app-object-id",
            "appId": "client-id",
        }
        self.service_principal = {"id": "client-sp-id", "appId": "client-id"}
        self.claims = {"tid": "tenant-id"}
        self.token_scopes = {"DelegatedPermissionGrant.ReadWrite.All"}

    def _run_grant(self, existing=None, admin=None, full_demo=False, grant_reads=None, calls=None):
        calls = [] if calls is None else calls
        stored = copy.deepcopy(existing or [])
        reads = list(grant_reads or [])
        graph_sp, app = self.graph_sp, self.app
        if full_demo:
            scope_ids = {name: f"id-{name}" for name in consent.FULL_DEMO_SCOPES}
            graph_sp = {
                **self.graph_sp,
                "oauth2PermissionScopes": [
                    {"value": name, "id": value, "isEnabled": True} for name, value in scope_ids.items()
                ],
            }
            app = {**consent._app_body(scope_ids, full_demo=True),
                   "id": "app-object-id", "appId": "client-id"}

        def az(*args):
            if args[:2] == ("account", "show"):
                return {"tenantId": "tenant-id"}
            return {"accessToken": "token"}

        def graph(method, url, body=None):
            calls.append((method, url, body))
            if "/me?" in url:
                return {"id": "admin-id", "userPrincipalName": admin or self.admin}
            if "/applications/" in url:
                return app
            if "/servicePrincipals/" in url:
                return self.service_principal
            if "/users/" in url:
                return {"id": "publisher-id", "userPrincipalName": self.config["publisherUpn"]}
            if "/oauth2PermissionGrants/" in url:
                grant = next(item for item in stored if url.endswith("/" + item["id"]))
                if method == "patch":
                    grant.update(body)
                    return None
                return copy.deepcopy(reads.pop(0) if reads else grant)
            if method == "post":
                return {"id": "grant-id", **body}
            self.fail(f"Unexpected Graph request: {method} {url}")

        with patch.object(consent, "_az", side_effect=az), \
                patch.object(consent, "_graph", side_effect=graph), \
                patch.object(consent, "_graph_token_claims", return_value=(self.claims, self.token_scopes)), \
                patch.object(consent, "_list_graph", side_effect=[[graph_sp], copy.deepcopy(stored)]):
            result = consent.grant(self.config, self.state, self.admin, full_demo=full_demo)
        return result, calls

    def _publisher_grant(self, scopes):
        return {
            "id": "grant-id", "clientId": "client-sp-id", "resourceId": "graph-sp-id",
            "consentType": "Principal", "principalId": "publisher-id",
            "scope": " ".join(sorted(scopes)),
        }

    def test_full_demo_extends_only_missing_chat_in_the_existing_publisher_grant(self):
        existing = self._publisher_grant(consent.FULL_DEMO_SCOPES - {"Chat.Read"})
        other = {**existing, "id": "other-grant", "principalId": "other-user", "scope": "User.Read"}
        result, calls = self._run_grant([existing, other], full_demo=True)
        writes = [call for call in calls if call[0] != "get"]
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0][0], "patch")
        self.assertTrue(writes[0][1].endswith("/oauth2PermissionGrants/grant-id"))
        self.assertEqual(set(writes[0][2]), {"scope"})
        self.assertEqual(set(writes[0][2]["scope"].split()) - set(existing["scope"].split()), {"Chat.Read"})
        self.assertEqual(set(writes[0][2]["scope"].split()), consent.FULL_DEMO_SCOPES)
        self.assertEqual(result["status"], "upgraded")
        self.assertEqual(result["grantId"], existing["id"])
        self.assertEqual(result["consentType"], "Principal")
        current = {**existing, **writes[0][2]}
        result, calls = self._run_grant([current, other], full_demo=True)
        self.assertEqual(result["status"], "already-granted")
        self.assertTrue(all(call[0] == "get" for call in calls))

    def test_full_demo_refuses_other_missing_or_extra_publisher_scopes(self):
        for scopes in (consent.FULL_DEMO_SCOPES - {"Chat.Read", "Mail.Read"},
                       consent.FULL_DEMO_SCOPES - {"Chat.Read"} | {"User.Read.All"}):
            with self.subTest(scopes=scopes):
                calls = []
                with self.assertRaisesRegex(consent.LiveServiceError, "differs"):
                    self._run_grant([self._publisher_grant(scopes)], full_demo=True, calls=calls)
                self.assertTrue(all(call[0] == "get" for call in calls))

    def test_publisher_upgrade_detects_changed_grant_and_failed_readback(self):
        legacy = self._publisher_grant(consent.FULL_DEMO_SCOPES - {"Chat.Read"})
        for phase in ("before-write", "after-write", "changed-id"):
            with self.subTest(phase=phase):
                changed = {**legacy, "scope": "User.Read"}
                reads = [changed] if phase == "before-write" else [legacy, changed]
                if phase == "changed-id":
                    reads = [legacy, {**self._publisher_grant(consent.FULL_DEMO_SCOPES), "id": "different-id"}]
                calls = []
                with self.assertRaises(consent.LiveServiceError):
                    self._run_grant([legacy], full_demo=True, grant_reads=reads, calls=calls)
                self.assertEqual(len([call for call in calls if call[0] == "patch"]),
                                 0 if phase == "before-write" else 1)
                self.assertFalse(any(call[0] == "post" for call in calls))

    def test_creates_only_exact_publisher_grant(self):
        result, calls = self._run_grant()
        posts = [call for call in calls if call[0] == "post"]
        self.assertEqual(len(posts), 1)
        self.assertTrue(posts[0][1].endswith("/oauth2PermissionGrants"))
        body = posts[0][2]
        self.assertEqual(body["consentType"], "Principal")
        self.assertEqual(body["principalId"], "publisher-id")
        self.assertEqual(body["clientId"], "client-sp-id")
        self.assertEqual(set(body["scope"].split()), consent.SCOPES)
        self.assertEqual(result["status"], "granted")

    def test_existing_matching_grant_is_not_duplicated(self):
        existing = {
            "id": "grant-id",
            "clientId": "client-sp-id",
            "resourceId": "graph-sp-id",
            "consentType": "Principal",
            "principalId": "publisher-id",
            "scope": " ".join(sorted(consent.SCOPES)),
        }
        result, calls = self._run_grant([existing])
        self.assertEqual(result["status"], "already-granted")
        self.assertFalse(any(call[0] == "post" for call in calls))

    def test_rejects_wrong_administrator(self):
        with self.assertRaisesRegex(consent.LiveServiceError, "administrator or tenant"):
            self._run_grant(admin="someone-else@example.com")

    def test_rejects_grant_with_different_scopes(self):
        existing = {
            "id": "grant-id",
            "clientId": "client-sp-id",
            "resourceId": "graph-sp-id",
            "consentType": "Principal",
            "principalId": "publisher-id",
            "scope": "User.Read",
        }
        with self.assertRaisesRegex(consent.LiveServiceError, "differs"):
            self._run_grant([existing])

    def test_plan_and_confirmation_do_not_log_in(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "config.json"
            state = root / "state.json"
            config.write_text(json.dumps(self.config))
            state.write_text(json.dumps(self.state))
            base = ["grant", "--config", str(config), "--state", str(state),
                    "--admin-upn", self.admin, "--azure-config-dir", str(root / "auth")]
            with patch("sys.argv", base), patch.object(consent, "_login") as login, \
                    redirect_stdout(StringIO()):
                self.assertEqual(consent.main(), 0)
                login.assert_not_called()
            with patch("sys.argv", base + ["--login", "--apply", "--confirm-tenant", "wrong"]), \
                    patch.object(consent, "_login") as login, redirect_stderr(StringIO()):
                self.assertEqual(consent.main(), 1)
                login.assert_not_called()
                self.assertFalse((root / "auth").exists())


if __name__ == "__main__":
    unittest.main()
