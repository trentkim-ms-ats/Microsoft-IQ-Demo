import contextlib
import io
import json
import unittest
from unittest.mock import patch

from tools import m365_auth, verify_m365


class VerifyM365Tests(unittest.TestCase):
    def test_functional_search_uses_the_workiq_user_and_preserves_the_publisher_mailbox(self):
        config = {"tenantId": "tenant", "publisherUpn": "publisher@example.test", "queryUpn": "AdilE@example.test"}
        scenarios = {"Q1": {name: {"status": "matched"} for name in ("SharePoint", "OneDrive", "Outlook", "Teams")}}
        with (
            patch.dict(m365_auth.os.environ, {}, clear=True),
            patch.object(verify_m365, "publisher_profile"),
            patch.object(verify_m365, "query_token", return_value="demo-user-token"),
            patch.object(verify_m365, "user_profile") as profile,
            patch.object(verify_m365, "_read_documents", return_value=({}, {"SharePoint": set(), "OneDrive": set()})),
            patch.object(verify_m365, "_read_outlook", return_value=set()),
            patch.object(verify_m365, "_read_teams", return_value=({}, {})),
            patch.object(verify_m365, "_search_scenarios", return_value=scenarios) as search,
        ):
            result = verify_m365.verify(
                config, [], {"items": {}, "contentVersion": verify_m365.publisher.m365_content.VERSION}, "publisher-token",
            )
        self.assertTrue(result["verificationPassed"])
        self.assertEqual(result["queryUpn"], "adile@example.test")
        self.assertEqual(search.call_args.args[-1], "demo-user-token")
        self.assertEqual(search.call_args.kwargs["mailbox_token"], "publisher-token")
        profile.assert_called_once_with(
            "tenant", "adile@example.test", "demo-user-token", verify_m365.QUERY_SCOPES, label="demo query user",
        )

    def test_query_token_never_substitutes_the_publisher_token(self):
        config = {"queryUpn": "adile@example.test"}
        with patch.dict(m365_auth.os.environ, {"GRAPH_ACCESS_TOKEN": "publisher"}, clear=True):
            with self.assertRaisesRegex(verify_m365.LiveServiceError, "GRAPH_M365_QUERY_ACCESS_TOKEN"):
                m365_auth.query_token(config, {"User.Read"})
            with patch.dict(m365_auth.os.environ, {"GRAPH_M365_QUERY_ACCESS_TOKEN": "query"}):
                self.assertEqual(m365_auth.query_token(config, {"User.Read"}, interactive=True), "query")
        with self.assertRaisesRegex(verify_m365.LiveServiceError, "differs"):
            m365_auth.query_account(config, {"IQ_WORKIQ_ACCOUNT": "another@example.test"})

    def test_wrong_demo_identity_stops_before_reading_published_resources(self):
        config = {"tenantId": "tenant", "publisherUpn": "publisher@example.test", "queryUpn": "adile@example.test"}
        with (
            patch.dict(m365_auth.os.environ, {}, clear=True),
            patch.object(verify_m365, "publisher_profile"),
            patch.object(verify_m365, "query_token", return_value="query"),
            patch.object(verify_m365, "user_profile", side_effect=verify_m365.LiveServiceError("wrong demo identity")),
            patch.object(verify_m365, "_read_documents") as read,
        ):
            with self.assertRaisesRegex(verify_m365.LiveServiceError, "wrong demo identity"):
                verify_m365.verify(config, [], {"items": {}}, "publisher")
        read.assert_not_called()

    def test_authentication_failure_is_preserved_as_blocked_json_and_stderr(self):
        with (
            patch("sys.argv", ["verify_m365"]),
            patch.object(verify_m365.env_config, "load_env"),
            patch.object(verify_m365.Path, "read_text", return_value="{}"),
            patch.object(verify_m365.publisher, "_catalog", return_value=[]),
            patch.object(verify_m365.publisher, "_validate_config"),
            patch.object(verify_m365.publisher, "_load_state", return_value={"items": {"sample": {}}}),
            patch.object(verify_m365.publisher, "_validate_state_context"),
            patch.object(verify_m365, "publisher_token", side_effect=verify_m365.LiveServiceError("login_required")),
            contextlib.redirect_stdout(io.StringIO()) as stdout,
            contextlib.redirect_stderr(io.StringIO()) as stderr,
        ):
            self.assertEqual(verify_m365.main(), 1)
        self.assertEqual(json.loads(stdout.getvalue()), {"status": "blocked", "error": "login_required"})
        self.assertIn("M365 verification failed: login_required", stderr.getvalue())

    def test_historical_receipts_do_not_establish_corrected_corpus_acceptance(self):
        with (
            patch.object(verify_m365, "publisher_profile"),
            patch.object(verify_m365, "query_account", return_value="adile@example.test"),
            patch.object(verify_m365, "query_token", return_value="query"),
            patch.object(verify_m365, "user_profile"),
            patch.object(verify_m365, "_read_documents", return_value=({}, {"SharePoint": set(), "OneDrive": set()})),
            patch.object(verify_m365, "_read_outlook", return_value=set()),
            patch.object(verify_m365, "_read_teams", return_value=({}, {})),
            patch.object(verify_m365, "_search_scenarios", return_value={}),
        ):
            result = verify_m365.verify({"tenantId": "tenant", "publisherUpn": "publisher@example.test"}, [], {"items": {}}, "token")
        self.assertFalse(result["publicationVerified"])
        self.assertFalse(result["contentVersionVerified"])
        self.assertIn("historical", result["failures"]["contentVersion"])

    def test_search_only_counts_live_published_hits_and_separates_channel_reads(self):
        with (
            patch.object(verify_m365, "_read_json", return_value={"Q1": {"workSearchTerms": ["SummerPush"]}}),
            patch.object(verify_m365, "_graph_search", side_effect=[
                [{"id": "known"}, {"id": "unrelated"}, {"id": "known"}],
                [{"id": "unrelated"}],
                [{"title": "verified subject"}, {"title": "another subject"}],
                [
                    {"id": "root", "channelIdentity": {"teamId": "team", "channelId": "channel"}},
                    {"id": "root", "channelIdentity": {"teamId": "another-team", "channelId": "channel"}},
                ],
            ]) as search,
        ):
            result = verify_m365._search_scenarios(
                {"SharePoint": ["https://example.test/sp"], "OneDrive": ["https://example.test/od"]},
                {"SharePoint": {"known"}, "OneDrive": {"other-known"}},
                {"verified subject"},
                {"TM01": ["summerpush report", "SummerPushX is unrelated"]},
                "query-token",
                config={"teams": {"teamId": "team", "channels": {"payments": "channel"}}},
                receipts={"TM01": {"channel": "payments", "messageIds": ["root"]}},
                mailbox_token="publisher-mailbox-token",
            )["Q1"]
        self.assertIn('path:"https://example.test/sp"', search.call_args_list[0].args[1])
        self.assertEqual([call.args[0] for call in search.call_args_list], [
            "driveItem", "driveItem", "message", "chatMessage",
        ])
        self.assertEqual([call.args[2] for call in search.call_args_list], [
            "query-token", "query-token", "publisher-mailbox-token", "query-token",
        ])
        self.assertEqual(result["SharePoint"]["publishedHits"], 1)
        self.assertEqual(result["OneDrive"]["status"], "no-evidence")
        self.assertEqual(result["Outlook"]["publishedHits"], 1)
        self.assertEqual(result["Teams (direct channel read)"]["publishedMessageHits"], 1)
        self.assertEqual(result["Teams"]["publishedMessageHits"], 1)

    def test_channel_reads_do_not_satisfy_teams_search_or_empty_scenarios(self):
        sources = {name: {"status": "matched"} for name in (
            "SharePoint", "OneDrive", "Outlook", "Teams (direct channel read)",
        )}
        self.assertFalse(verify_m365._search_passed({"Q1": sources | {"Teams": {"status": "no-evidence"}}}))
        self.assertFalse(verify_m365._search_passed({}))

    def test_search_team_alias_requires_exact_query_user_message_readback(self):
        config = {"teams": {"teamId": "team", "channels": {"payments": "channel"}}}
        receipts = {"TM01": {"channel": "payments", "threadId": "root", "messageIds": ["root", "reply"]}}
        threads = {"TM01": ["Parent body", "Reply body"]}
        hit = {"id": "reply", "channelIdentity": {"teamId": "indexed-team", "channelId": "channel"}}
        message = {
            "id": "reply", "channelIdentity": {"teamId": "team", "channelId": "channel"},
            "body": {"contentType": "text", "content": "Reply body"},
            "webUrl": "https://teams.microsoft.com/l/message/channel/reply?groupId=team",
        }
        cache = {}
        with patch.object(verify_m365, "_get", return_value=message) as read:
            matches, reconciliations = verify_m365._teams_search_matches(
                config, receipts, threads, [hit, hit], "query-token", cache,
            )
            again, _ = verify_m365._teams_search_matches(
                config, receipts, threads, [hit], "query-token", cache,
            )
        self.assertEqual(matches, {("team", "channel", "reply")})
        self.assertEqual(again, matches)
        self.assertEqual(reconciliations, [{
            "searchTeamId": "indexed-team", "canonicalTeamId": "team",
            "channelId": "channel", "messageId": "reply",
        }])
        read.assert_called_once_with(
            "teams/team/channels/channel/messages/root/replies/reply",
            "id,channelIdentity,body,deletedDateTime,webUrl", "query-token",
        )

    def test_search_alias_cannot_substitute_wrong_body_identity_or_inaccessible_source(self):
        config = {"teams": {"teamId": "team", "channels": {"payments": "channel"}}}
        receipts = {"TM01": {"channel": "payments", "threadId": "root", "messageIds": ["root"]}}
        threads = {"TM01": ["Published body"]}
        hit = {"id": "root", "channelIdentity": {"teamId": "indexed-team", "channelId": "channel"}}
        message = {
            "id": "root", "channelIdentity": {"teamId": "team", "channelId": "channel"},
            "body": {"contentType": "text", "content": "Published body"}, "webUrl": "https://example.test",
        }
        for change in (
            {"body": {"content": "Other body"}},
            {"channelIdentity": {"teamId": "other-team", "channelId": "channel"}},
            {"id": "other-message"}, {"deletedDateTime": "2026-01-01"}, {"webUrl": None},
            {"body": "malformed"}, {"body": {"content": None}},
            {"channelIdentity": {"teamId": 123, "channelId": "channel"}},
        ):
            with self.subTest(change=change), patch.object(verify_m365, "_get", return_value=message | change):
                with self.assertRaisesRegex(verify_m365.LiveServiceError, "exact current published"):
                    verify_m365._teams_search_matches(config, receipts, threads, [hit], "query", {})
        with patch.object(verify_m365, "_get", side_effect=verify_m365.LiveServiceError("Access denied")):
            with self.assertRaisesRegex(verify_m365.LiveServiceError, "Access denied"):
                verify_m365._teams_search_matches(config, receipts, threads, [hit], "query", {})
        with patch.object(verify_m365, "_get") as read:
            matches, _ = verify_m365._teams_search_matches(
                config, receipts, threads,
                [hit | {"channelIdentity": {"teamId": "indexed-team", "channelId": "other-channel"}}],
                "query", {},
            )
        self.assertEqual(matches, set())
        read.assert_not_called()

    def test_teams_deep_link_is_bound_to_team_channel_and_message(self):
        hit = {"id": "123", "url": "https://teams.microsoft.com/l/message/19%3Ademo/123?groupId=team"}
        self.assertEqual(verify_m365._teams_message_key(hit), ("team", "19:demo", "123"))
        for changed in (
            hit | {"id": "456"},
            hit | {"url": hit["url"].replace("teams.microsoft.com", "untrusted.test")},
        ):
            self.assertIsNone(verify_m365._teams_message_key(changed))

    def test_inbox_does_not_count_send_acceptance_or_duplicate_subjects_as_delivery(self):
        messages = {
            "EM01": {"id": "EM01", "thread": "T", "subject": "Included"},
            "EM02": {"id": "EM02", "thread": "T", "subject": "Duplicate"},
            "EM03": {"id": "EM03", "thread": "T", "subject": "Not delivered"},
        }
        receipts = {key: {"accepted": True} for key in messages}
        items = [{"id": key, "source": "Outlook"} for key in messages]
        unique = verify_m365.publisher.workshop_subject(messages["EM01"])
        duplicate = verify_m365.publisher.workshop_subject(messages["EM02"])
        inbox = [{"id": str(i), "subject": subject, "webLink": "https://example.test/mail"}
                 for i, subject in enumerate([unique, duplicate, duplicate])]
        failures = {}
        with (
            patch.object(verify_m365.publisher, "_messages", return_value=messages),
            patch.object(verify_m365.provision, "_collection", return_value=inbox),
        ):
            self.assertEqual(verify_m365._read_outlook(items, receipts, "token", failures), {unique})
        self.assertEqual(set(failures), {"EM02", "EM03"})

    def test_missing_teams_reply_fails_even_with_complete_local_receipt(self):
        target = {"teams": {"teamId": "team", "channels": {"payments": "channel"}}}
        thread = {"id": "TM01", "channel": "payments", "title": "Example", "messages": [
            ("Lead", "2026-01-01", "Parent"), ("Member", "2026-01-02", "Reply"),
        ]}
        receipt = {"TM01": {"threadId": "root", "messageIds": ["root", "reply"], "channel": "payments"}}
        parent = {"id": "root", "webUrl": "https://example.test/teams", "body": {
            "contentType": "html", "content": "Example<br>[Original role: Lead | 2026-01-01] Parent",
        }}
        failures = {}
        with (
            patch.object(verify_m365.publisher, "_threads", return_value=[thread]),
            patch.object(verify_m365, "_get", return_value={"id": "team", "visibility": "private"}),
            patch.object(verify_m365.provision, "_request", return_value=(parent, {}, 200)),
            patch.object(verify_m365.provision, "_collection", side_effect=[
                [{"id": "channel", "displayName": "payments", "membershipType": "shared"}],
                [],
            ]),
        ):
            channels, threads = verify_m365._read_teams(target, receipt, "token", failures)
        self.assertEqual(channels, {"payments"})
        self.assertEqual(threads, {})
        self.assertIn("missing", failures["TM01"])
