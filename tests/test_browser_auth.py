import contextlib
import io
import os
import unittest
from unittest.mock import Mock, patch

from tools import browser_auth, live_demo


class BrowserAuthTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(os.environ, {browser_auth.WIZARD_USER_SIGNIN: "1"}, clear=True))
        self.stack.enter_context(patch.object(browser_auth.sys.stdin, "isatty", return_value=True))
        self.errors = self.stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.client = Mock()
        self.client.acquire_token_interactive.return_value = {"access_token": "memory-only"}
        self.scopes = ["api://pinned-app/access_as_user"]

    def recover(self, result, **kwargs):
        return browser_auth.recover_signin(
            self.client, result, self.scopes, tenant="pinned-tenant", account="query@example.test",
            client_id="pinned-client", label="Work IQ", **kwargs,
        )

    def test_existing_sso_never_reauthenticates(self):
        result = {"access_token": "memory-only"}
        self.assertIs(self.recover(result), result)
        self.client.acquire_token_interactive.assert_not_called()
        self.assertEqual(self.errors.getvalue(), "")

    def test_session_and_mfa_failures_recover_once_with_unchanged_pins_and_scopes(self):
        for result in (
            {"error": "login_required", "error_codes": [50058]},
            {"error": "interaction_required", "error_codes": [50076]},
            {"error": "interaction_required", "error_codes": [50079]},
            {"error": "interaction_required"},
        ):
            with self.subTest(result=result):
                self.client.reset_mock()
                self.assertEqual(self.recover(result), {"access_token": "memory-only"})
                self.client.acquire_token_interactive.assert_called_once_with(
                    self.scopes, login_hint="query@example.test", prompt=None, timeout=180,
                )
        message = self.errors.getvalue()
        self.assertIn("pinned-tenant", message)
        self.assertIn("query@example.test", message)
        self.assertIn("pinned-client", message)
        self.assertIn(self.scopes[0], message)
        self.assertIn("cancel", message)
        self.assertNotIn("memory-only", message)

    def test_no_recovery_outside_the_wizard_or_without_a_terminal(self):
        result = {"error": "login_required"}
        with patch.dict(os.environ, {}, clear=True):
            self.assertIs(self.recover(result), result)
        self.client.acquire_token_interactive.assert_not_called()
        with patch.object(browser_auth.sys.stdin, "isatty", return_value=False), \
                self.assertRaisesRegex(live_demo.LiveServiceError, "interactive terminal"):
            self.recover(result)
        self.client.acquire_token_interactive.assert_not_called()

    def test_explicit_interactive_recovery_needs_a_terminal_but_not_the_wizard(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.recover({"error": "login_required"}, interactive=True), {"access_token": "memory-only"})
            self.client.acquire_token_interactive.assert_called_once_with(
                self.scopes, login_hint="query@example.test", prompt=None, timeout=180,
            )
            self.client.reset_mock()
            with patch.object(browser_auth.sys.stdin, "isatty", return_value=False), \
                    self.assertRaisesRegex(live_demo.LiveServiceError, "run_track4_demo --interactive"):
                self.recover({"error": "login_required"}, interactive=True)
            self.client.acquire_token_interactive.assert_not_called()
            with self.assertRaisesRegex(live_demo.LiveServiceError, "consent_required"):
                self.recover({"error": "consent_required"}, interactive=True)
            self.client.acquire_token_interactive.assert_not_called()

    def test_consent_client_policy_and_unknown_errors_are_never_retried(self):
        for result in (
            {"error": "consent_required"},
            {"error": "interaction_required", "suberror": "consent_required"},
            {"error": "login_required", "error_codes": [50058, 65001]},
            {"error": "login_required", "error_codes": [50058] * 8 + [65001]},
        ):
            with self.subTest(result=result), self.assertRaisesRegex(live_demo.LiveServiceError, "consent_required"):
                self.recover(result)
        for result in (
            {"error": "invalid_client"}, {"error": "access_denied"},
            {"error": "interaction_required", "error_codes": [65004]},
            {"error": "login_required", "error_codes": [53003]}, {},
        ):
            with self.subTest(result=result):
                self.assertIs(self.recover(result), result)
        self.client.acquire_token_interactive.assert_not_called()

    def test_failed_cancelled_or_malformed_recovery_stops_without_another_attempt(self):
        for result in (None, {}, {"error": "access_denied"}, {"error": "consent_required"}):
            with self.subTest(result=result):
                self.client.reset_mock()
                self.client.acquire_token_interactive.return_value = result
                with self.assertRaisesRegex(live_demo.LiveServiceError, "No further"):
                    self.recover({"error": "login_required"})
                self.client.acquire_token_interactive.assert_called_once()
        self.client.reset_mock()
        with self.assertRaisesRegex(live_demo.LiveServiceError, "invalid response"):
            self.recover(None)
        self.client.acquire_token_interactive.assert_not_called()

    def test_failed_recovery_reports_safe_error_codes_and_correlation_not_raw_details(self):
        correlation = "11111111-1111-4111-8111-111111111111"
        self.client.acquire_token_interactive.return_value = {
            "error": "invalid_grant", "error_codes": [65001], "correlation_id": correlation,
            "error_description": "do-not-save",
        }
        with self.assertRaises(live_demo.LiveServiceError) as failure:
            self.recover({"error": "login_required"})
        self.assertIn("invalid_grant", str(failure.exception))
        self.assertIn("AADSTS65001", str(failure.exception))
        self.assertIn(correlation, str(failure.exception))
        self.assertNotIn("do-not-save", str(failure.exception))
        self.client.acquire_token_interactive.assert_called_once()
