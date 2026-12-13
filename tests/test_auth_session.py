import contextlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import auth_session, azure_demo_auth as auth

TENANT = "11111111-1111-4111-8111-111111111111"
CLIENT = "22222222-2222-4222-8222-222222222222"
OTHER = "33333333-3333-4333-8333-333333333333"


class AuthSessionTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        directory = Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.root = directory / "encrypted"
        self.stack.enter_context(patch.dict(os.environ, {"IQ_MSAL_CACHE_DIR": str(self.root)}, clear=True))
        self.client = Mock()
        self.client.get_accounts.return_value = []
        self.client.acquire_token_interactive.return_value = {"access_token": "memory-only"}

    def test_encrypted_cache_is_partitioned_by_tenant_client_and_user_and_requests_refresh_tokens(self):
        factory = Mock()
        persistence = Mock(is_encrypted=True)
        with patch("msal_extensions.build_encrypted_persistence", return_value=persistence) as build, \
                patch("msal_extensions.PersistedTokenCache", return_value="encrypted-cache") as cache:
            for tenant, client, account in (
                (TENANT, CLIENT, "user@example.test"), (TENANT, OTHER, "user@example.test"),
                (TENANT, CLIENT, "admin@example.test"), (OTHER, CLIENT, "user@example.test"),
            ):
                auth_session.public_client(factory, client, tenant=tenant, account=account)
                self.assertEqual(factory.call_args.kwargs["token_cache"], "encrypted-cache")
                self.assertNotIn("exclude_scopes", factory.call_args.kwargs)
            self.assertEqual(len({call.args[0] for call in build.call_args_list}), 4)
            for call in build.call_args_list:
                self.assertEqual(Path(call.args[0]).parent, self.root)
                self.assertNotIn("@", Path(call.args[0]).name)
            self.assertEqual(cache.call_count, 4)
        self.assertEqual(self.root.stat().st_mode & 0o777, 0o700)

    def test_legacy_sessions_stay_memory_only_when_encrypted_storage_is_not_configured(self):
        factory = Mock()
        with patch.dict(os.environ, {}, clear=True):
            auth_session.public_client(factory, CLIENT, tenant=TENANT, account="user@example.test")
            factory.assert_called_once_with(
                CLIENT, authority=f"https://login.microsoftonline.com/{TENANT}",
                exclude_scopes=["offline_access"],
            )
            result = auth_session.acquire(self.client, ["scope"], account="user@example.test")
        self.assertEqual(result["access_token"], "memory-only")
        self.client.get_accounts.assert_not_called()
        self.assertFalse(self.root.exists())

    def test_silent_cached_or_refreshed_token_never_opens_browser(self):
        account = {"username": "USER@example.test", "home_account_id": "pinned"}
        self.client.get_accounts.return_value = [account]
        self.client.acquire_token_silent_with_error.return_value = {"access_token": "refreshed"}
        result = auth_session.acquire(self.client, ["approved-scope"], account="user@example.test")
        self.assertEqual(result, {"access_token": "refreshed"})
        self.client.acquire_token_silent_with_error.assert_called_once_with(["approved-scope"], account=account)
        self.client.acquire_token_interactive.assert_not_called()

    def test_silent_only_missing_account_or_scope_reports_login_required_without_browser(self):
        for accounts in ([], [{"username": "user@example.test"}]):
            self.client.get_accounts.return_value = accounts
            self.client.acquire_token_silent_with_error.return_value = None
            result = auth_session.acquire(self.client, ["scope"], account="user@example.test", allow_browser=False)
            self.assertEqual(result, {"error": "login_required"})
        self.client.acquire_token_interactive.assert_not_called()

    def test_refresh_errors_are_passed_to_existing_consent_and_policy_guards_without_sso_retry(self):
        self.client.get_accounts.return_value = [{"username": "user@example.test"}]
        for error in ("consent_required", "interaction_required", "invalid_grant"):
            result = {"error": error}
            self.client.acquire_token_silent_with_error.return_value = result
            self.assertIs(auth_session.acquire(self.client, ["scope"], account="user@example.test"), result)
        self.client.acquire_token_interactive.assert_not_called()

    def test_missing_cached_scope_or_account_uses_one_pinned_sso_attempt(self):
        for accounts in ([], [{"username": "user@example.test"}]):
            self.client.reset_mock()
            self.client.get_accounts.return_value = accounts
            self.client.acquire_token_silent_with_error.return_value = None
            auth_session.acquire(self.client, ["scope"], account="user@example.test")
            self.client.acquire_token_interactive.assert_called_once_with(
                ["scope"], login_hint="user@example.test", prompt="none", timeout=45,
            )

    def test_ambiguous_or_different_cached_accounts_stop(self):
        for accounts in (None, [{"username": "other@example.test"}],
                         [{"username": "user@example.test"}] * 2):
            self.client.get_accounts.return_value = accounts
            with self.assertRaisesRegex(auth.AzureContextError, "pinned account"):
                auth_session.acquire(self.client, ["scope"], account="user@example.test")
        self.client.acquire_token_interactive.assert_not_called()

    def test_unavailable_or_unencrypted_os_storage_never_falls_back_to_plaintext(self):
        for error in (OSError("locked"), RuntimeError("no secret store"), ImportError("no libsecret")):
            with patch("msal_extensions.build_encrypted_persistence", side_effect=error), \
                    self.assertRaisesRegex(auth.AzureContextError, "no plaintext"):
                auth_session.public_client(Mock(), CLIENT, tenant=TENANT, account="user@example.test")
        with patch("msal_extensions.build_encrypted_persistence", return_value=Mock(is_encrypted=False)), \
                self.assertRaisesRegex(auth.AzureContextError, "unencrypted"):
            auth_session.public_client(Mock(), CLIENT, tenant=TENANT, account="user@example.test")

    def test_cache_paths_cannot_overlap_cli_or_checkout_or_use_unsafe_permissions(self):
        for settings in (
            {"IQ_MSAL_CACHE_DIR": str(auth.ROOT / "tokens")},
            {"IQ_MSAL_CACHE_DIR": str(self.root), "AZURE_CONFIG_DIR": str(self.root / "azure")},
        ):
            with patch.dict(os.environ, settings), self.assertRaises(auth.AzureContextError):
                auth_session.public_client(Mock(), CLIENT, tenant=TENANT, account="user@example.test")
        self.root.mkdir(mode=0o755)
        with self.assertRaisesRegex(auth.AzureContextError, "0700"):
            auth_session.public_client(Mock(), CLIENT, tenant=TENANT, account="user@example.test")
        self.root.rmdir()
        target = self.root.with_name("target")
        target.mkdir(mode=0o700)
        self.root.symlink_to(target)
        with self.assertRaisesRegex(auth.AzureContextError, "symbolic"):
            auth_session.public_client(Mock(), CLIENT, tenant=TENANT, account="user@example.test")
