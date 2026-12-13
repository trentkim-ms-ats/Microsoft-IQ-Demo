import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from wizard import m365

TENANT = "10000000-0000-4000-8000-000000000001"
CLIENT = "10000000-0000-4000-8000-000000000002"
APP = "10000000-0000-4000-8000-000000000003"
PRINCIPAL = "10000000-0000-4000-8000-000000000004"
RESOURCE = "10000000-0000-4000-8000-000000000005"
ADMIN = "10000000-0000-4000-8000-000000000006"
PUBLISHER = "10000000-0000-4000-8000-000000000007"
QUERY = "10000000-0000-4000-8000-000000000008"
UPN = "query@demo.example"


class M365WizardTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.stack.enter_context(patch.object(m365.sys.stdin, "isatty", return_value=True))
        self.stack.enter_context(patch.object(m365.auth, "token_claims", return_value={"azp": ADMIN}))
        self.config = {
            "tenantId": TENANT, "publisherUpn": "publisher@demo.example",
            "sharepoint": {"driveId": "sp", "folders": dict(m365.provision.CONTENT_FOLDERS)},
            "onedrive": {"driveId": "od", "folders": dict(m365.provision.CONTENT_FOLDERS)},
            "teams": {"teamId": TENANT, "channels": {name: name for name in m365.provision.CHANNELS}},
        }
        self.state = {
            "tenantId": TENANT, "publisherUpn": self.config["publisherUpn"],
            "clientId": CLIENT, "applicationObjectId": APP, "servicePrincipalId": PRINCIPAL,
        }
        self.values = {
            "IQ_M365_TENANT_ID": TENANT, "IQ_M365_ACCOUNT": self.config["publisherUpn"],
            "IQ_M365_ADMIN_ACCOUNT": "admin@demo.example", "IQ_WORKIQ_ACCOUNT": UPN,
        }
        self.ids = {scope: f"10000000-0000-4000-8000-{index:012d}"
                    for index, scope in enumerate(sorted(m365.registration.FULL_DEMO_SCOPES), 100)}
        self.app = m365.registration._app_body(self.ids, full_demo=True) | {"id": APP, "appId": CLIENT}
        self.app["requiredResourceAccess"][0]["resourceAccess"] = [
            item for item in self.app["requiredResourceAccess"][0]["resourceAccess"]
            if item["id"] != self.ids["Chat.Read"]
        ][::-1]
        self.grants = [{
            "id": "publisher-grant", "clientId": PRINCIPAL, "resourceId": RESOURCE,
            "consentType": "Principal", "principalId": PUBLISHER,
            "scope": " ".join(sorted(m365.registration.FULL_DEMO_SCOPES - {"Chat.Read"} | {"User.Read.All"})),
        }, {
            "id": "other-grant", "clientId": PRINCIPAL, "resourceId": RESOURCE,
            "consentType": "Principal", "principalId": ADMIN, "scope": "User.Read",
        }]
        self.writes = []
        self.graph = Mock(_token="administrator-token")
        self.graph.request.side_effect = self.request
        self.graph.collection.side_effect = self.collection

    def request(self, method, path, body=None, **options):
        if method == "GET":
            if path.startswith("/applications/"):
                return copy.deepcopy(self.app)
            if path.startswith("/servicePrincipals/"):
                return {"id": PRINCIPAL, "appId": CLIENT, "@odata.context": "context"}
            if path.startswith("/users/"):
                return {"id": PUBLISHER, "userPrincipalName": self.config["publisherUpn"]}
        self.writes.append((method, path, copy.deepcopy(body)))
        if method == "PATCH" and path.startswith("/applications/"):
            self.app.update(copy.deepcopy(body))
            return {}
        if method == "PATCH" and path.startswith("/oauth2PermissionGrants/"):
            next(grant for grant in self.grants if path.endswith(grant["id"])).update(body)
            return {}
        if method == "POST" and path == "/oauth2PermissionGrants":
            grant = body | {"id": "query-grant"}
            self.grants.append(grant)
            return grant
        raise AssertionError((method, path))

    def collection(self, path):
        if path.startswith("/servicePrincipals?"):
            return [{
                "id": RESOURCE, "appId": m365.registration.GRAPH_APP_ID,
                "oauth2PermissionScopes": [{"value": scope, "id": scope_id, "isEnabled": True}
                                          for scope, scope_id in self.ids.items()],
            }]
        if path.startswith("/oauth2PermissionGrants?"):
            return copy.deepcopy(self.grants)
        raise AssertionError(path)

    def review(self):
        return m365.consent_review(self.graph, self.config, self.state, PUBLISHER, QUERY)

    def approve_consent(self):
        reviewed = self.review()
        m365.apply_consent(self.graph, self.config, self.state, PUBLISHER, QUERY, reviewed)

    def local_files(self):
        paths = {
            (m365.env_config, "DEFAULT_PATH"): self.root / ".env",
            (m365.auth, "TRACK2_CONFIG"): self.root / "provision.json",
            (m365.provision, "PUBLISH_CONFIG_PATH"): self.root / "published.json",
            (m365.registration, "STATE_PATH"): self.root / "app.json",
            (m365.publisher, "STATE_PATH"): self.root / "receipts.json",
        }
        for (module, key), path in paths.items():
            self.stack.enter_context(patch.object(module, key, path))
            data = self.config if key in {"TRACK2_CONFIG", "PUBLISH_CONFIG_PATH"} else (
                self.state if key == "STATE_PATH" and module == m365.registration else {}
            )
            path.write_text(json.dumps(data))
        for module, name in ((m365.registration, "app.lock"), (m365.provision, "provision.lock"),
                             (m365.publisher, "publish.lock")):
            self.stack.enter_context(patch.object(module, "LOCK_PATH", self.root / name))
        self.stack.enter_context(patch.object(m365.publisher, "_catalog", return_value=[]))
        self.stack.enter_context(patch.object(m365.publisher, "_validate_config"))
        self.stack.enter_context(patch.object(m365.publisher, "_validate_state_context"))
        self.stack.enter_context(patch.object(m365.publisher, "_load_state", return_value={
            "items": {}, "contentVersion": m365.publisher.m365_content.VERSION,
        }))
        self.stack.enter_context(patch.object(m365.verify_m365, "receipt_failures", return_value={}))
        self.stack.enter_context(patch.object(m365, "_admin", return_value=(self.graph, ADMIN)))
        self.stack.enter_context(patch.object(m365.wi, "_query_user", return_value=QUERY))
        self.stack.enter_context(patch.object(m365.m365_auth, "publisher_token", return_value="publisher-token"))
        self.stack.enter_context(patch.object(m365.m365_auth, "publisher_profile", return_value={"id": PUBLISHER}))
        return {str(path): path.read_bytes() for path in paths.values()}

    def test_explicit_chat_upgrade_and_two_principal_grants_preserve_other_grants_and_existing_scopes(self):
        other = copy.deepcopy(self.grants[1])
        self.approve_consent()
        self.assertEqual(self.review()["addAppScopes"], [])
        self.assertTrue(all(not user["missingScopes"] for user in self.review()["users"]))
        self.assertEqual(self.grants[1], other)
        self.assertIn("User.Read.All", self.grants[0]["scope"].split())
        query = next(grant for grant in self.grants if grant.get("principalId") == QUERY)
        self.assertEqual(set(query["scope"].split()), m365.verify_m365.QUERY_SCOPES)
        self.assertEqual(query["consentType"], "Principal")
        self.assertEqual(len(self.writes), 3)
        self.writes.clear()
        self.approve_consent()
        self.assertEqual(self.writes, [])

    def test_unrelated_app_changes_and_self_approval_block_without_writes(self):
        self.app["publicClient"]["redirectUris"].append("https://unexpected.example")
        with self.assertRaises(m365.provision.LiveServiceError):
            self.review()
        self.assertEqual(self.writes, [])
        with patch.object(m365.auth, "token_claims", return_value={"azp": CLIENT}):
            with self.assertRaisesRegex(ValueError, "own permissions"):
                self.review()

    def test_changed_review_blocks_before_any_grant_or_app_patch(self):
        reviewed = self.review()
        self.grants[1]["scope"] += " Mail.Read"
        with self.assertRaisesRegex(ValueError, "changed during review"):
            m365.apply_consent(self.graph, self.config, self.state, PUBLISHER, QUERY, reviewed)
        self.assertEqual(self.writes, [])

    def test_tenant_wide_consent_is_reused_and_never_edited(self):
        self.grants.append({
            "id": "wide", "clientId": PRINCIPAL, "resourceId": RESOURCE, "consentType": "AllPrincipals",
            "principalId": None, "scope": " ".join(sorted(m365.registration.FULL_DEMO_SCOPES)),
        })
        self.approve_consent()
        self.assertEqual(len(self.writes), 1)
        self.assertTrue(self.writes[0][1].startswith("/applications/"))

    def test_focused_flow_persists_only_query_binding_and_requires_actual_verification(self):
        before = self.local_files()
        sharing = {"addFolderReadAccess": [{"source": "sharepoint", "driveId": "sp", "itemId": "folder"}],
                   "addChannelMembership": ["payments"]}
        ready = sharing | {"addFolderReadAccess": [], "addChannelMembership": []}
        prompt = Mock(side_effect=["CONSENT " + CLIENT, "SHARE " + UPN])
        with patch.object(m365, "sharing_review", side_effect=[sharing, sharing, ready]), \
                patch.object(m365.provision, "_ensure_query_channel_member") as channels, \
                patch.object(m365.provision, "_ensure_read_share") as share, \
                patch.object(m365.verify_m365, "verify", return_value={"verificationPassed": False}) as verify:
            result = m365.run(self.values, prompt=prompt)
        self.assertEqual(result["status"], "incomplete")
        self.assertFalse(result["fullDemoVerified"])
        self.assertTrue(verify.call_args.kwargs["interactive"])
        self.assertTrue(verify.call_args.kwargs["wait_for_index"])
        share.assert_called_once_with("sp", "folder", {"id": QUERY, "userPrincipalName": UPN}, "publisher-token")
        self.assertEqual(channels.call_count, 1)
        for path, content in before.items():
            if Path(path) != m365.provision.PUBLISH_CONFIG_PATH:
                self.assertEqual(Path(path).read_bytes(), content)
        saved = json.loads(m365.provision.PUBLISH_CONFIG_PATH.read_text())
        self.assertEqual(saved, self.config | {"queryUpn": UPN})
        self.assertEqual(m365.provision.PUBLISH_CONFIG_PATH.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("publisher-token", json.dumps(result))
        self.writes.clear()
        with patch.object(m365, "sharing_review", return_value=ready), \
                patch.object(m365.provision, "_ensure_read_share") as share, \
                patch.object(m365.verify_m365, "verify", return_value={"verificationPassed": True}):
            rerun = m365.run(self.values, prompt=Mock(return_value=UPN))
        self.assertEqual(rerun["status"], "succeeded")
        self.assertEqual(self.writes, [])
        share.assert_not_called()

    def test_role_change_before_consent_and_cancelled_sharing_do_not_add_access(self):
        before = self.local_files()
        with patch.object(m365.wi, "_query_user", side_effect=[QUERY, ValueError("user became an admin")]), \
                patch.object(m365, "sharing_review") as sharing:
            with self.assertRaisesRegex(ValueError, "became an admin"):
                m365.run(self.values, prompt=Mock(side_effect=["CONSENT " + CLIENT]))
            sharing.assert_not_called()
        self.assertEqual(self.writes, [])
        with patch.object(m365, "sharing_review", return_value={
            "folders": [], "addFolderReadAccess": [], "addChannelMembership": ["payments"],
        }), patch.object(m365.provision, "_ensure_query_channel_member") as channels:
            with self.assertRaisesRegex(ValueError, "sharing was not approved"):
                m365.run(self.values, prompt=Mock(side_effect=["CONSENT " + CLIENT, "no"]))
            channels.assert_not_called()
        self.assertEqual(m365.provision.PUBLISH_CONFIG_PATH.read_bytes(),
                         before[str(m365.provision.PUBLISH_CONFIG_PATH)])

    def test_cancelled_consent_and_changed_local_configuration_never_write_permissions(self):
        before = self.local_files()
        for mutate in (False, True):
            def answer(label):
                if mutate:
                    m365.auth.TRACK2_CONFIG.write_text('{"changed": true}')
                return "CONSENT " + CLIENT if mutate else "no"
            with self.assertRaisesRegex(ValueError, "changed|not approved"):
                m365.run(self.values, prompt=answer)
            self.assertEqual(self.writes, [])
            m365.auth.TRACK2_CONFIG.write_bytes(before[str(m365.auth.TRACK2_CONFIG)])

    def test_sharing_prepares_every_collection_and_channel_for_the_workiq_user(self):
        def collection(url, token):
            if "/channels?" in url:
                return [{"id": name, "displayName": name, "membershipType": "shared"}
                        for name in m365.provision.CHANNELS]
            if url.endswith("/members"):
                return [{"userId": PUBLISHER, "roles": ["owner"]}, {"userId": ADMIN, "roles": []}]
            return []

        with (
            patch.object(m365.provision, "_request", return_value=({"id": TENANT, "visibility": "private"}, {}, 200)),
            patch.object(m365.provision, "_collection", side_effect=collection),
            patch.object(m365.provision, "_get_item_by_path",
                         side_effect=lambda drive, path, token: {"id": drive + path, "folder": {}}),
        ):
            review = m365.sharing_review(self.config, {"id": QUERY, "userPrincipalName": UPN}, "token")
        self.assertEqual(set(review["addChannelMembership"]), set(m365.provision.CHANNELS))
        self.assertEqual(len(review["addFolderReadAccess"]), 6)

    def test_existing_broader_demo_sharing_does_not_block_functional_preparation(self):
        def collection(url, token):
            if "/channels?" in url:
                return [{"id": name, "displayName": name, "membershipType": "shared"}
                        for name in m365.provision.CHANNELS]
            if url.endswith("/members"):
                return [{"userId": QUERY, "roles": ["owner"]}, {"userId": ADMIN, "roles": []}]
            return [{"roles": ["write"], "inheritedFrom": {"id": "parent"}, "grantedToV2": {"user": {"id": QUERY}}}]

        with (
            patch.object(m365.provision, "_request", return_value=({"id": TENANT, "visibility": "private"}, {}, 200)),
            patch.object(m365.provision, "_collection", side_effect=collection),
            patch.object(m365.provision, "_get_item_by_path",
                         side_effect=lambda drive, path, token: {"id": drive + path, "folder": {}}),
        ):
            review = m365.sharing_review(self.config, {"id": QUERY, "userPrincipalName": UPN}, "token")
        self.assertEqual(review, {"addFolderReadAccess": [], "addChannelMembership": []})
