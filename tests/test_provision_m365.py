from contextlib import redirect_stderr, redirect_stdout
from http.client import RemoteDisconnected
from io import StringIO
import base64
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import browser_auth, m365_auth, provision_m365, publish_m365, verify_m365


class ProvisionM365Tests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "tenantId": "demo-tenant",
            "publisherUpn": "publisher@example.com",
            "queryUpn": "adile@example.com",
            "teamDisplayName": "IQ Workshop Demo",
        }

    def test_provisioning_preserves_the_single_demo_user_without_separate_account_setup(self):
        state = {"team": {}, "channels": {}, "folders": {}, "shares": {}}
        profile = {"id": "publisher-id", "userPrincipalName": self.config["publisherUpn"]}
        with (
            patch.object(provision_m365, "_graph_token_claims", return_value=(
                {"tid": self.config["tenantId"]}, provision_m365.REQUIRED_SCOPES,
            )),
            patch.object(provision_m365, "_save_json"),
            patch.object(provision_m365, "_request", return_value=(profile, {}, 200)),
            patch.object(provision_m365, "_ensure_team", return_value="team"),
            patch.object(provision_m365, "_verify_team_owner"),
            patch.object(provision_m365, "_ensure_channel", side_effect=lambda team, name, *args: name),
            patch.object(provision_m365, "_sharepoint_drive", return_value="sp"),
            patch.object(provision_m365, "_drive", return_value="od"),
            patch.object(provision_m365, "_ensure_folder", return_value="folder") as folder,
        ):
            result = provision_m365.provision(self.config, "token", state)
        self.assertEqual(result["queryUpn"], self.config["queryUpn"])
        self.assertEqual(folder.call_count, 6)
        publish_m365._validate_config(result, publish_m365._catalog())

    def test_all_shared_channels_can_include_the_demo_user_and_other_existing_members(self):
        members = [{"userId": "publisher", "roles": ["owner"]}, {"userId": "other", "roles": []}]
        with (
            patch.object(provision_m365, "_collection", side_effect=[
                members, members + [{"userId": "query", "roles": []}],
            ]),
            patch.object(provision_m365, "_request") as request,
        ):
            provision_m365._ensure_query_channel_member("team", "leadership-briefing", "query", "token")
        self.assertIn("query", request.call_args.kwargs["body"]["user@odata.bind"])

    def test_existing_sharepoint_site_user_shares_are_reused_without_duplicate_invitations(self):
        user = {"id": "query", "userPrincipalName": "AdilE@example.com"}
        permission = {"roles": ["write"], "inheritedFrom": {"id": "parent"}, "grantedToV2": {
            "siteUser": {"loginName": "i:0#.f|membership|adile@example.com"},
        }}
        with (
            patch.object(provision_m365, "_collection", return_value=[permission]),
            patch.object(provision_m365, "_request") as request,
        ):
            provision_m365._ensure_read_share("drive", "folder", user, "token")
        request.assert_not_called()

    def test_publisher_sso_does_not_retry_with_an_interactive_consent_prompt(self):
        app = Mock()
        app.acquire_token_interactive.return_value = {"error": "consent_required"}
        msal = types.ModuleType("msal")
        msal.PublicClientApplication = Mock(return_value=app)
        exceptions = types.ModuleType("msal.exceptions")
        exceptions.MsalError = type("MsalError", (Exception,), {})
        oauth = types.ModuleType("msal.oauth2cli.oauth2")
        oauth.BrowserInteractionTimeoutError = type("BrowserInteractionTimeoutError", (Exception,), {})
        config = self.config | {"tenantId": "00000000-0000-0000-0000-000000000001"}
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(sys.modules, {"msal": msal, "msal.exceptions": exceptions, "msal.oauth2cli.oauth2": oauth}),
            redirect_stderr(StringIO()),
        ):
            state = Path(directory) / "app.json"
            state.write_text(json.dumps(config | {"clientId": "00000000-0000-0000-0000-000000000002"}))
            with self.assertRaisesRegex(provision_m365.LiveServiceError, "consent_required"):
                m365_auth.publisher_token(config, {"User.Read"}, interactive=True, existing_consent=True, app_state=state)
        app.acquire_token_interactive.assert_called_once()
        self.assertEqual(app.acquire_token_interactive.call_args.kwargs["prompt"], "none")

    def test_noninteractive_m365_calls_reuse_cache_but_never_recover_misses_or_consent_errors(self):
        config = self.config | {"tenantId": "00000000-0000-0000-0000-000000000001"}
        client = "00000000-0000-0000-0000-000000000002"
        claims = {"aud": "https://graph.microsoft.com", "tid": config["tenantId"], "azp": client, "scp": "User.Read"}
        payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
        token = f"header.{payload}.signature"
        application = Mock()
        application.get_accounts.return_value = [{"username": config["publisherUpn"]}]
        msal = types.ModuleType("msal")
        msal.PublicClientApplication = Mock()
        exceptions = types.ModuleType("msal.exceptions")
        exceptions.MsalError = type("MsalError", (Exception,), {})
        oauth = types.ModuleType("msal.oauth2cli.oauth2")
        oauth.BrowserInteractionTimeoutError = type("BrowserInteractionTimeoutError", (Exception,), {})
        with tempfile.TemporaryDirectory() as directory, \
                patch.dict(sys.modules, {"msal": msal, "msal.exceptions": exceptions, "msal.oauth2cli.oauth2": oauth}), \
                patch.dict(os.environ, {
                    "IQ_MSAL_CACHE_DIR": directory, browser_auth.WIZARD_USER_SIGNIN: "1",
                }, clear=True), \
                patch.object(m365_auth.auth_session, "public_client", return_value=application), \
                patch.object(browser_auth, "recover_signin") as recover, redirect_stderr(StringIO()) as errors:
            state = Path(directory) / "app.json"
            state.write_text(json.dumps(config | {"clientId": client}))
            for result in ({"access_token": token}, None, {"error": "consent_required", "error_codes": [65001]}):
                with self.subTest(result=bool(result and result.get("access_token"))):
                    application.acquire_token_silent_with_error.return_value = result
                    if result and result.get("access_token"):
                        self.assertEqual(m365_auth.publisher_token(
                            config, {"User.Read"}, existing_consent=True, app_state=state,
                        ), token)
                    else:
                        with self.assertRaises(provision_m365.LiveServiceError):
                            m365_auth.publisher_token(config, {"User.Read"}, existing_consent=True, app_state=state)
            self.assertNotIn(token, errors.getvalue())
        application.acquire_token_interactive.assert_not_called()
        recover.assert_not_called()

    def test_publisher_recovers_session_once_and_checks_the_returned_tenant_client_and_scopes(self):
        config = self.config | {"tenantId": "00000000-0000-0000-0000-000000000001"}
        client = "00000000-0000-0000-0000-000000000002"
        application = Mock()
        msal = types.ModuleType("msal")
        msal.PublicClientApplication = Mock(return_value=application)
        exceptions = types.ModuleType("msal.exceptions")
        exceptions.MsalError = type("MsalError", (Exception,), {})
        oauth = types.ModuleType("msal.oauth2cli.oauth2")
        oauth.BrowserInteractionTimeoutError = type("BrowserInteractionTimeoutError", (Exception,), {})
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(sys.modules, {"msal": msal, "msal.exceptions": exceptions, "msal.oauth2cli.oauth2": oauth}),
            patch.dict(os.environ, {browser_auth.WIZARD_USER_SIGNIN: "1"}, clear=True),
            patch.object(browser_auth.sys.stdin, "isatty", return_value=True),
            redirect_stderr(StringIO()) as errors,
        ):
            state = Path(directory) / "app.json"
            state.write_text(json.dumps(config | {"clientId": client}))
            for overrides in ({}, {"tid": client}, {"azp": config["tenantId"]}, {"scp": "Mail.Read"}):
                with self.subTest(overrides=overrides):
                    claims = {
                        "aud": "https://graph.microsoft.com", "tid": config["tenantId"],
                        "azp": client, "scp": "User.Read",
                    } | overrides
                    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
                    token = f"header.{payload}.signature"
                    application.reset_mock()
                    application.acquire_token_interactive.side_effect = [
                        {"error": "login_required"}, {"access_token": token},
                    ]
                    with patch.object(m365_auth, "_json_request", return_value={
                        "id": "publisher", "userPrincipalName": "different@example.test",
                    }) as request:
                        if overrides:
                            with self.assertRaises(provision_m365.LiveServiceError):
                                m365_auth.publisher_token(
                                    config, {"User.Read"}, interactive=True, existing_consent=True, app_state=state,
                                )
                            request.assert_not_called()
                        else:
                            actual = m365_auth.publisher_token(
                                config, {"User.Read"}, interactive=True, existing_consent=True, app_state=state,
                            )
                            self.assertEqual(actual, token)
                            with self.assertRaisesRegex(provision_m365.LiveServiceError, "configured publisherUpn"):
                                m365_auth.publisher_profile(config, actual, {"User.Read"})
                    calls = application.acquire_token_interactive.call_args_list
                    self.assertEqual([call.kwargs["prompt"] for call in calls], ["none", None])
                    for call in calls:
                        self.assertEqual(call.args[0], ["https://graph.microsoft.com/User.Read"])
                        self.assertEqual(call.kwargs["login_hint"], config["publisherUpn"])
                    self.assertNotIn(token, errors.getvalue())

    def test_verifier_retries_index_lag_without_repeating_publication(self):
        indexing = {"Q1": {name: {"status": "no-evidence"} for name in ("SharePoint", "OneDrive", "Outlook", "Teams")}}
        indexed = {"Q1": indexing["Q1"] | {"SharePoint": {"status": "matched"}, "Teams": {"status": "matched"}}}
        with (
            patch.object(verify_m365, "publisher_profile"),
            patch.object(verify_m365, "query_account", return_value=self.config["queryUpn"]),
            patch.object(verify_m365, "query_token", return_value="query"),
            patch.object(verify_m365, "user_profile"),
            patch.object(verify_m365, "_read_documents", return_value=({}, {"SharePoint": {"doc"}, "OneDrive": set()})) as read,
            patch.object(verify_m365, "_read_outlook", return_value=set()),
            patch.object(verify_m365, "_read_teams", return_value=({}, {})),
            patch.object(verify_m365, "_search_scenarios", side_effect=[indexing, indexed]) as search,
            patch.object(verify_m365.time, "sleep"),
            patch.object(publish_m365, "_publish_with_lock") as publish,
        ):
            report = verify_m365.verify(self.config, [], {
                "items": {}, "contentVersion": publish_m365.m365_content.VERSION,
            }, "approved-token", wait_for_index=True)
        self.assertTrue(report["graphSearchSmokePassed"])
        self.assertEqual(report["scenarios"], indexed)
        self.assertEqual(search.call_count, 2)
        read.assert_called_once()
        publish.assert_not_called()

    def test_graph_empty_folder_facet_is_accepted(self):
        state = {"folders": {}}
        with patch.object(provision_m365, "_get_item_by_path",
                          return_value={"id": "folder-id", "folder": {}}), \
                patch.object(provision_m365, "_save_json"):
            result = provision_m365._ensure_folder("drive", "folder", state, "token")
        self.assertEqual(result, "folder-id")

    def test_channel_lookup_follows_graph_pagination_without_top(self):
        state = {"channels": {}}
        first = (
            f"{provision_m365.GRAPH_API}/teams/team-id/channels"
            "?$select=id,displayName,membershipType"
        )
        second = f"{provision_m365.GRAPH_API}/teams/team-id/channels?$skiptoken=next"
        channel = {"id": "channel-id", "displayName": "payments", "membershipType": "shared"}
        with patch.object(provision_m365, "_request", side_effect=[
            ({"value": [], "@odata.nextLink": second}, {}, 200),
            ({"value": [channel]}, {}, 200),
        ]) as request, patch.object(provision_m365, "_save_json"):
            returned = provision_m365._ensure_channel(
                "team-id", "payments", {"id": "publisher-id"}, state, "token"
            )
        self.assertEqual(returned, "channel-id")
        self.assertEqual([call.args[0] for call in request.call_args_list], [first, second])

    def test_graph_disconnect_retries_reads_but_not_writes(self):
        url = f"{provision_m365.GRAPH_API}/teams"
        with patch.object(provision_m365.time, "sleep"), \
                patch.object(provision_m365.urllib.request, "urlopen") as open_url:
            response = open_url.return_value
            response.__enter__.return_value.read.return_value = b'{"value":[]}'
            open_url.side_effect = [RemoteDisconnected(), response]
            self.assertEqual(provision_m365._request(url)[0], {"value": []})
            self.assertEqual(open_url.call_count, 2)
            open_url.reset_mock()
            open_url.side_effect = RemoteDisconnected()
            with self.assertRaisesRegex(provision_m365.LiveServiceError, "disconnected during POST"):
                provision_m365._request(url, method="POST", body={})
            open_url.assert_called_once()

    def test_graph_requests_use_demo_trust_for_provisioning_and_publishing(self):
        for module in (provision_m365, publish_m365):
            with self.subTest(module=module.__name__), \
                    patch.object(module, "create_https_context") as context, \
                    patch.object(module.urllib.request, "urlopen") as open_url:
                open_url.return_value.__enter__.return_value.read.return_value = b'{"value":[]}'
                module._request(f"{module.GRAPH_API}/me")
                self.assertIs(open_url.call_args.kwargs["context"], context.return_value)

    def test_shared_channel_async_target_uses_canonical_channel_id(self):
        operation = f"{provision_m365.GRAPH_API}/teams/team-id/operations/operation-id"
        channel = {"id": "channel-id", "displayName": "payments", "membershipType": "shared"}
        for saved in ({"operationUrl": operation}, {"id": "team-id"}):
            with self.subTest(saved=saved):
                state = {"channels": {"payments": saved}}
                with patch.object(provision_m365.time, "sleep"), \
                        patch.object(provision_m365, "_request") as request, \
                        patch.object(provision_m365, "_save_json"):
                    request.side_effect = (
                        [({"status": "succeeded", "targetResourceId": "team-id"}, {}, 200)]
                        if "operationUrl" in saved else []
                    ) + [({"value": [channel]}, {}, 200)]
                    returned = provision_m365._ensure_channel(
                        "team-id", "payments", {"id": "publisher-id"}, state, "token"
                    )
                self.assertEqual(returned, "channel-id")
                self.assertEqual(state["channels"]["payments"], {"id": "channel-id"})
                self.assertTrue(all(call.kwargs.get("method", "GET") == "GET" for call in request.call_args_list))

    def test_plan_mode_makes_no_graph_requests(self):
        config_path = (
            Path(__file__).resolve().parents[1] / "track2/provision-config.example.json"
        )
        with patch("sys.argv", [
            "provision_m365",
            "--config",
            str(config_path),
        ]), patch.object(provision_m365, "_request") as request:
            output = StringIO()
            with redirect_stdout(output):
                result = provision_m365.main()
        self.assertEqual(result, 0)
        self.assertIn('"mode": "provision-plan"', output.getvalue())
        request.assert_not_called()

    def test_apply_requires_exact_tenant_confirmation_before_graph(self):
        config_path = (
            Path(__file__).resolve().parents[1] / "track2/provision-config.example.json"
        )
        with patch("sys.argv", [
            "provision_m365",
            "--config",
            str(config_path),
            "--apply",
            "--confirm-tenant",
            "wrong-tenant",
        ]), patch.object(provision_m365, "_request") as request:
            errors = StringIO()
            with redirect_stderr(errors):
                result = provision_m365.main()
        self.assertEqual(result, 1)
        self.assertIn("exact tenantId", errors.getvalue())
        request.assert_not_called()

    def test_generated_publisher_config_matches_publishers_expected_shape(self):
        config = provision_m365._build_publish_config(
            self.config,
            "sharepoint-drive",
            "onedrive-drive",
            "team-id",
            {name: f"channel-{name}" for name in provision_m365.CHANNELS},
        )
        self.assertEqual(
            config["sharepoint"]["folders"],
            provision_m365.CONTENT_FOLDERS,
        )
        self.assertEqual(
            config["onedrive"]["folders"],
            provision_m365.CONTENT_FOLDERS,
        )
        self.assertEqual(set(config["teams"]["channels"]), set(provision_m365.CHANNELS))
        self.assertEqual(json.loads(json.dumps(config)), config)
        publish_m365._validate_config(config, publish_m365._catalog())

    def test_graph_async_locations_cannot_change_host(self):
        with self.assertRaisesRegex(provision_m365.LiveServiceError, "unexpected"):
            provision_m365._graph_location(
                "https://attacker.example/teams('team')/operations('op')"
            )
        self.assertEqual(
            provision_m365._graph_location("/teams('team')/operations('op')"),
            f"{provision_m365.GRAPH_API}/teams('team')/operations('op')",
        )


if __name__ == "__main__":
    unittest.main()
