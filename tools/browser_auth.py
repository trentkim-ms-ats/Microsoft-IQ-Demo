"""Recover preapproved delegated browser sessions with explicit authorization."""

import os
import re
import sys

from tools.live_demo import LiveServiceError

WIZARD_USER_SIGNIN = "IQ_WIZARD_AUTO_USER_SIGNIN"


class ConsentRequiredError(LiveServiceError):
    """An app needs reviewed consent before its session can be prepared."""


def _failure_details(result):
    if not isinstance(result, dict):
        return "invalid_response", [], "invalid response"
    codes = result.get("error_codes")
    codes = [code for code in codes if type(code) is int] if isinstance(codes, list) else []
    error = result.get("error")
    error = error if isinstance(error, str) and re.fullmatch(r"[a-z_]{1,80}", error) else "no token"
    detail = ", ".join(f"AADSTS{code}" for code in codes[:8]) or error
    correlation = result.get("correlation_id")
    if isinstance(correlation, str) and re.fullmatch(r"[0-9a-fA-F-]{36}", correlation):
        detail += f"; correlation ID: {correlation}"
    return error, codes, detail


def require_existing_consent(result, *, label):
    if not isinstance(result, dict) or result.get("access_token"):
        return
    error, codes, detail = _failure_details(result)
    if error == "consent_required" or result.get("suberror") == "consent_required" or 65001 in codes:
        raise ConsentRequiredError(
            f"{label} SSO failed: consent_required ({detail}). Review the pinned app's permissions "
            "in Entra and grant approved consent separately; no sign-in/consent retry was started."
        )


def recover_signin(client, result, scopes, *, tenant, account, client_id, label, interactive=False, command=None):
    """Retry session/MFA failures once, never a missing-consent or client error."""
    if not isinstance(result, dict):
        raise LiveServiceError(f"{label} authentication returned an invalid response.")
    if result.get("access_token"):
        return result
    require_existing_consent(result, label=label)
    error, codes, detail = _failure_details(result)
    needs_signin = (
        error in {"login_required", "interaction_required"}
        and all(code in {50058, 50076, 50079} for code in codes)
    )
    if not needs_signin or not (interactive or os.environ.get(WIZARD_USER_SIGNIN) == "1"):
        return result
    if not sys.stdin.isatty():
        command = command or (
            "python3 -m tools.run_track4_demo --interactive" if interactive else "python3 -m wizard.backup --resume"
        )
        raise LiveServiceError(
            f"{label} SSO failed: {error} ({detail}). Run `{command}` "
            "in an interactive terminal to complete account selection/MFA."
        )
    print(
        f"{label} browser SSO is unavailable ({detail}); Azure CLI login is separate.\n"
        f"Tenant: {tenant}\nAccount: {account}\nClient: {client_id}\n"
        f"Already approved scopes: {', '.join(scopes)}\n"
        "Reusing Microsoft browser sign-in where possible; MFA is requested only if required. "
        "Complete sign-in/MFA as the displayed account. If a NEW permissions-consent page appears, "
        "cancel it and have the administrator review initial consent separately in Entra.",
        file=sys.stderr, flush=True,
    )
    result = client.acquire_token_interactive(
        scopes, login_hint=account, prompt=None, timeout=180,
    )
    if not isinstance(result, dict) or not isinstance(result.get("access_token"), str) or not result["access_token"]:
        error, _, detail = _failure_details(result)
        raise LiveServiceError(
            f"{label} interactive sign-in failed: {error} ({detail}); check the selected account and preapproved "
            "app permissions in Entra. No further sign-in/consent retry was started."
        )
    return result
