from contextlib import redirect_stderr, redirect_stdout
import copy
from io import StringIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import register_m365_app as registration


class RegisterM365AppTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "tenantId": "tenant-id",
            "publisherUpn": "publisher@example.com",
            "teamDisplayName": "demo",
        }
        self.scope_ids = {name: f"id-{name}" for name in registration.SCOPES}
        self.graph_sp = {
            "id": "graph-sp",
            "oauth2PermissionScopes": [
                {"value": name, "id": value, "isEnabled": True}
                for name, value in self.scope_ids.items()
            ],
        }
        self.app = {
            **registration._app_body(self.scope_ids),
            "id": "object-id",
            "appId": "client-id",
        }
        self.account = {"tenantId": "tenant-id"}
        self.profile = {"id": "publisher-id", "userPrincipalName": "publisher@example.com"}

    def _legacy_full_demo(self):
        scope_ids = {name: f"id-{name}" for name in registration.FULL_DEMO_SCOPES}
        graph_sp = {
            **self.graph_sp,
            "oauth2PermissionScopes": [
                {"value": name, "id": value, "isEnabled": True}
                for name, value in scope_ids.items()
            ],
        }
        app = {
            **registration._app_body(scope_ids, full_demo=True),
            "id": "object-id",
            "appId": "client-id",
        }
        app["requiredResourceAccess"][0]["resourceAccess"] = [
            item for item in app["requiredResourceAccess"][0]["resourceAccess"]
            if item["id"] != scope_ids["Chat.Read"]
        ][::-1]
        return scope_ids, graph_sp, app

    def test_legacy_full_demo_adds_only_chat_declaration_and_reuses_all_ids(self):
        scope_ids, graph_sp, app = self._legacy_full_demo()
        original = copy.deepcopy(app)
        saved = {
            "tenantId": self.config["tenantId"], "publisherUpn": self.config["publisherUpn"],
            "applicationObjectId": app["id"], "clientId": app["appId"], "servicePrincipalId": "sp-id",
        }
        calls = []

        def graph(method, url, body=None):
            calls.append((method, url, copy.deepcopy(body)))
            if "/me?" in url:
                return self.profile
            if "/servicePrincipals/" in url:
                return {"id": "sp-id", "appId": "client-id"}
            if "/applications/" in url:
                if method == "patch":
                    app.update(copy.deepcopy(body))
                    return None
                return copy.deepcopy(app)
            self.fail(f"Unexpected Graph call: {method} {url}")

        with TemporaryDirectory() as directory, \
                patch.object(registration, "STATE_PATH", Path(directory) / "state.json") as path, \
                patch.object(registration, "_az", return_value=self.account), \
                patch.object(registration, "_graph", side_effect=graph), \
                patch.object(registration, "_list_graph",
                             side_effect=[[graph_sp], [{"id": "sp-id", "appId": "client-id"}]] * 2), \
                redirect_stderr(StringIO()):
            path.write_text(json.dumps(saved))
            self.assertEqual(registration.register(self.config, full_demo=True), saved)
            self.assertEqual(json.loads(path.read_text()), saved)
            self.assertEqual(len([call for call in calls if call[0] == "patch"]), 1)
            registration._validate_app(app, registration._app_body(scope_ids, full_demo=True))
            for key in original.keys() - {"requiredResourceAccess"}:
                self.assertEqual(app[key], original[key])
            before = {(item["id"], item["type"])
                      for item in original["requiredResourceAccess"][0]["resourceAccess"]}
            after = {(item["id"], item["type"]) for item in app["requiredResourceAccess"][0]["resourceAccess"]}
            self.assertEqual(after - before, {(scope_ids["Chat.Read"], "Scope")})
            self.assertFalse(before - after)
            calls.clear()
            self.assertEqual(registration.register(self.config, full_demo=True), saved)
            self.assertTrue(all(call[0] == "get" for call in calls))
        self.assertFalse(any("oauth2PermissionGrants" in url for _, url, _ in calls))

    def test_legacy_upgrade_rejects_other_permission_or_identity_changes_before_writes(self):
        for problem in ("extra-scope", "missing-other-scope", "duplicate", "client-id", "object-id", "principal"):
            with self.subTest(problem=problem):
                scope_ids, graph_sp, app = self._legacy_full_demo()
                access = app["requiredResourceAccess"][0]["resourceAccess"]
                saved = {
                    "tenantId": self.config["tenantId"], "publisherUpn": self.config["publisherUpn"],
                    "applicationObjectId": "object-id", "clientId": "client-id", "servicePrincipalId": "sp-id",
                }
                if problem == "extra-scope":
                    access.append({"id": "unexpected-scope", "type": "Scope"})
                elif problem == "missing-other-scope":
                    access[:] = [item for item in access if item["id"] != scope_ids["Mail.Read"]]
                elif problem == "duplicate":
                    access.append(copy.deepcopy(access[0]))
                elif problem in ("client-id", "object-id"):
                    app["appId" if problem == "client-id" else "id"] = "different-id"
                sp = {"id": "sp-id", "appId": "different-client" if problem == "principal" else "client-id"}
                with TemporaryDirectory() as directory, \
                        patch.object(registration, "STATE_PATH", Path(directory) / "state.json") as path, \
                        patch.object(registration, "_az", return_value=self.account), \
                        patch.object(registration, "_list_graph", return_value=[graph_sp]), \
                        patch.object(registration, "_graph", side_effect=[self.profile, app, sp]) as graph:
                    path.write_text(json.dumps(saved))
                    before = path.read_bytes()
                    with self.assertRaises(registration.LiveServiceError):
                        registration.register(self.config, full_demo=True)
                    self.assertEqual(path.read_bytes(), before)
                    self.assertTrue(all(call.args[0] == "get" for call in graph.call_args_list))

    def test_chat_upgrade_detects_changed_app_and_failed_readback_without_saving_state(self):
        for phase in ("before-write", "after-write"):
            with self.subTest(phase=phase):
                scope_ids, graph_sp, app = self._legacy_full_demo()
                changed = copy.deepcopy(app)
                changed["publicClient"]["redirectUris"].append("https://unexpected.example")
                responses = [self.profile, app, changed] if phase == "before-write" else [
                    self.profile, app, copy.deepcopy(app), None, changed,
                ]
                with TemporaryDirectory() as directory, \
                        patch.object(registration, "STATE_PATH", Path(directory) / "state.json") as path, \
                        patch.object(registration, "_az", return_value=self.account), \
                        patch.object(registration, "_list_graph", return_value=[graph_sp]), \
                        patch.object(registration, "_graph", side_effect=responses) as graph:
                    with self.assertRaises(registration.LiveServiceError):
                        registration.register(self.config, "object-id", full_demo=True)
                    self.assertFalse(path.exists())
                    self.assertEqual(len([call for call in graph.call_args_list if call.args[0] == "patch"]),
                                     0 if phase == "before-write" else 1)

    def test_full_demo_reuse_does_not_replace_saved_service_principal(self):
        scope_ids, graph_sp, _ = self._legacy_full_demo()
        app = {**registration._app_body(scope_ids, full_demo=True), "id": "object-id", "appId": "client-id"}
        saved = {
            "tenantId": self.config["tenantId"], "publisherUpn": self.config["publisherUpn"],
            "applicationObjectId": "object-id", "clientId": "client-id", "servicePrincipalId": "sp-id",
        }
        with TemporaryDirectory() as directory, \
                patch.object(registration, "STATE_PATH", Path(directory) / "state.json") as path, \
                patch.object(registration, "_az", return_value=self.account), \
                patch.object(registration, "_list_graph",
                             side_effect=[[graph_sp], [{"id": "different-sp", "appId": "client-id"}]]), \
                patch.object(registration, "_graph",
                             side_effect=[self.profile, app, {"id": "sp-id", "appId": "client-id"}]) as graph:
            path.write_text(json.dumps(saved))
            before = path.read_bytes()
            with self.assertRaisesRegex(registration.LiveServiceError, "Service principal ID differs"):
                registration.register(self.config, full_demo=True)
            self.assertEqual(path.read_bytes(), before)
            self.assertTrue(all(call.args[0] == "get" for call in graph.call_args_list))

    def test_graph_patch_accepts_no_content_but_still_surfaces_cli_failure(self):
        result = subprocess.CompletedProcess(["az"], 0, stdout="", stderr="")
        with patch.object(registration.subprocess, "run", return_value=result):
            self.assertIsNone(registration._graph("patch", f"{registration.GRAPH_API}/applications/object-id", {}))
            with self.assertRaisesRegex(registration.LiveServiceError, "valid JSON"):
                registration._graph("get", f"{registration.GRAPH_API}/applications/object-id")
        result.returncode = 1
        result.stderr = "Permission denied"
        with patch.object(registration.subprocess, "run", return_value=result):
            with self.assertRaisesRegex(registration.LiveServiceError, "Permission denied"):
                registration._graph("patch", f"{registration.GRAPH_API}/applications/object-id", {})

    def test_creation_saves_state_and_does_not_grant_consent(self):
        calls = []

        def graph(method, url, body=None):
            calls.append((method, url, body))
            if "/me?" in url:
                return self.profile
            if url.endswith("/applications") and method == "post":
                return self.app
            if url.endswith("/servicePrincipals") and method == "post":
                return {"id": "sp-id", "appId": "client-id"}
            self.fail(f"Unexpected Graph call: {method} {url}")

        with TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            with patch.object(registration, "STATE_PATH", path), \
                    patch.object(registration, "_az", return_value=self.account), \
                    patch.object(registration, "_graph", side_effect=graph), \
                    patch.object(registration, "_list_graph", side_effect=[[self.graph_sp], [], []]):
                result = registration.register(self.config)
                self.assertEqual(json.loads(path.read_text()), result)

        posts = [(url, body) for method, url, body in calls if method == "post"]
        self.assertEqual(len(posts), 2)
        self.assertEqual(posts[0][1], registration._app_body(self.scope_ids))
        self.assertEqual(posts[1][1], {"appId": "client-id"})
        self.assertFalse(any("oauth2PermissionGrants" in url for _, url, _ in calls))
        self.assertEqual(result["servicePrincipalId"], "sp-id")

    def test_rejects_mismatched_existing_app_permissions(self):
        wrong = {**self.app, "requiredResourceAccess": []}
        with TemporaryDirectory() as directory:
            with patch.object(registration, "STATE_PATH", Path(directory) / "state.json"), \
                    patch.object(registration, "_az", return_value=self.account), \
                    patch.object(registration, "_list_graph", return_value=[self.graph_sp]), \
                    patch.object(registration, "_graph", side_effect=[self.profile, wrong]):
                with self.assertRaisesRegex(registration.LiveServiceError, "unexpected API resources"):
                    registration.register(self.config, "object-id")

    def test_full_demo_requires_matching_browser_redirect_on_reuse(self):
        scope_ids = {name: f"id-{name}" for name in registration.FULL_DEMO_SCOPES}
        graph_sp = {
            **self.graph_sp,
            "oauth2PermissionScopes": [
                {"value": name, "id": value, "isEnabled": True}
                for name, value in scope_ids.items()
            ],
        }
        app = {
            **registration._app_body(scope_ids, full_demo=True),
            "id": "object-id",
            "appId": "client-id",
        }
        app["publicClient"] = {"redirectUris": ["https://example.com"]}
        with TemporaryDirectory() as directory, \
                patch.object(registration, "STATE_PATH", Path(directory) / "state.json"), \
                patch.object(registration, "_az", return_value=self.account), \
                patch.object(registration, "_list_graph", return_value=[graph_sp]), \
                patch.object(registration, "_graph", side_effect=[self.profile, app]):
            with self.assertRaisesRegex(registration.LiveServiceError, "unexpected public client redirects"):
                registration.register(self.config, "object-id", full_demo=True)

    def test_existing_name_fails_instead_of_creating_duplicate(self):
        with TemporaryDirectory() as directory:
            with patch.object(registration, "STATE_PATH", Path(directory) / "state.json"), \
                    patch.object(registration, "_az", return_value=self.account), \
                    patch.object(registration, "_graph", return_value=self.profile) as graph, \
                    patch.object(registration, "_list_graph", side_effect=[[self.graph_sp], [self.app]]):
                with self.assertRaisesRegex(registration.LiveServiceError, "exists"):
                    registration.register(self.config)
        graph.assert_called_once()

    def test_plan_and_confirmation_do_not_contact_graph(self):
        with TemporaryDirectory() as directory:
            config = Path(directory) / "config.json"
            config.write_text(json.dumps(self.config))
            with patch("sys.argv", ["register", "--config", str(config)]), \
                    patch.object(registration, "_az") as az, redirect_stdout(StringIO()):
                self.assertEqual(registration.main(), 0)
                az.assert_not_called()
            with patch("sys.argv", ["register", "--config", str(config), "--apply",
                                    "--confirm-tenant", "wrong"]), \
                    patch.object(registration, "_az") as az, redirect_stderr(StringIO()):
                self.assertEqual(registration.main(), 1)
                az.assert_not_called()


if __name__ == "__main__":
    unittest.main()
