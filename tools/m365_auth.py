"""Get pinned delegated Graph tokens, optionally reusing OS-encrypted sessions."""

import json
import os
import re
import sys
from pathlib import Path
from uuid import UUID

from tools import auth_session, browser_auth
from tools.live_demo import GRAPH_API, ROOT, LiveServiceError, _graph_token_claims, _json_request

APP_STATE_PATH = ROOT / "track2/entra-app-state.local.json"


def publisher_profile(config, token, required_scopes):
    return user_profile(config["tenantId"], config["publisherUpn"], token, required_scopes, label="publisherUpn")


def user_profile(tenant, account, token, required_scopes, *, label="user UPN"):
    claims, scopes = _graph_token_claims(token)
    if (claims.get("tid") or "").casefold() != tenant.casefold():
        raise LiveServiceError("The Graph token is from a different tenant.")
    missing = required_scopes - scopes
    if missing:
        raise LiveServiceError("Graph token lacks delegated scopes: " + ", ".join(sorted(missing)))
    profile = _json_request(f"{GRAPH_API}/me?$select=id,userPrincipalName,mail", token=token)
    if (
        not profile.get("id")
        or (profile.get("userPrincipalName") or "").casefold() != account.casefold()
    ):
        raise LiveServiceError(f"Sign in with the configured {label}; no operation was run.")
    return profile


def publisher_token(config, scopes, *, interactive=False, existing_consent=False, app_state=APP_STATE_PATH):
    return _user_token(
        config, scopes, config["publisherUpn"], "Publisher", "GRAPH_ACCESS_TOKEN",
        interactive=interactive, existing_consent=existing_consent, app_state=app_state,
    )


def query_account(config, values=None):
    values = os.environ if values is None else values
    configured = config.get("queryUpn", "")
    account = values.get("IQ_WORKIQ_ACCOUNT", "")
    if not isinstance(configured, str) or not isinstance(account, str):
        raise LiveServiceError("The configured M365 demo user's UPN must be a string.")
    configured, account = configured.strip(), account.strip()
    if configured and account and configured.casefold() != account.casefold():
        raise LiveServiceError("queryUpn differs from IQ_WORKIQ_ACCOUNT; review the configured demo user.")
    account = configured or account
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", account):
        raise LiveServiceError("Set IQ_WORKIQ_ACCOUNT or queryUpn to the existing M365 demo user's UPN.")
    return account.casefold()


def query_token(config, scopes, *, interactive=False):
    return _user_token(
        config, scopes, query_account(config), "Demo query user", "GRAPH_M365_QUERY_ACCESS_TOKEN",
        interactive=interactive and not os.environ.get("GRAPH_M365_QUERY_ACCESS_TOKEN"),
        existing_consent=True, app_state=APP_STATE_PATH,
    )


def _user_token(config, scopes, account, label, token_env, *, interactive, existing_consent, app_state):
    if not interactive:
        token = os.environ.get(token_env)
        if token:
            return token
        if not os.environ.get("IQ_MSAL_CACHE_DIR", "").strip():
            raise LiveServiceError(f"Use --interactive with preapproved consent or set an approved delegated {token_env}.")

    app = json.loads(Path(app_state).read_text(encoding="utf-8"))
    if (
        not isinstance(app, dict)
        or app.get("tenantId") != config["tenantId"]
        or (app.get("publisherUpn") or "").casefold() != config["publisherUpn"].casefold()
    ):
        raise LiveServiceError("The Entra app state belongs to a different tenant or publisher.")
    try:
        tenant = str(UUID(config["tenantId"]))
        client_id = str(UUID(app.get("clientId", "")))
    except (AttributeError, ValueError) as error:
        raise LiveServiceError("The Entra state must have valid tenant and client IDs.") from error
    try:
        from msal import PublicClientApplication
        from msal.exceptions import MsalError
        from msal.oauth2cli.oauth2 import BrowserInteractionTimeoutError
        from requests.exceptions import RequestException
    except ImportError as error:
        raise LiveServiceError("Install MSAL with `python3 -m pip install -r requirements.txt`.") from error

    message = "Reusing the encrypted delegated session without opening a browser." if not interactive else (
        f"Using the existing {label.lower()} browser session without a consent prompt."
        if existing_consent else f"Opening Microsoft sign-in for the configured {label.lower()}."
    )
    print(message, file=sys.stderr, flush=True)
    requested = [f"https://graph.microsoft.com/{scope}" for scope in sorted(scopes)]
    try:
        client = auth_session.public_client(PublicClientApplication, client_id, tenant=tenant, account=account)
        result = auth_session.acquire(
            client, requested, account=account,
            prompt="none" if existing_consent else None,
            timeout=45 if existing_consent else 180,
            allow_browser=interactive,
        )
        if existing_consent:
            browser_auth.require_existing_consent(result, label=label)
            if interactive:
                result = browser_auth.recover_signin(
                    client, result, requested, tenant=tenant, account=account,
                    client_id=client_id, label=label, interactive=interactive,
                    command="python3 -m tools.verify_m365 --interactive",
                )
    except BrowserInteractionTimeoutError:
        raise LiveServiceError("Microsoft browser sign-in timed out without a token.") from None
    except (MsalError, RequestException):
        raise LiveServiceError(f"Microsoft sign-in failed for the registered {label.lower()} app.") from None
    token = result.get("access_token") if isinstance(result, dict) else None
    if not isinstance(token, str) or not token:
        error = result.get("error", "no token") if isinstance(result, dict) else "invalid response"
        if not interactive:
            raise LiveServiceError(
                f"{label} cached authentication failed: {error}. Prepare the approved app session with "
                "`python3 -m tools.run_demo login apps`; no browser or consent prompt was opened."
            )
        if existing_consent:
            raise LiveServiceError(
                f"{label} SSO failed: {error}. "
                "An existing browser session and approved delegated scopes are required; no prompt was requested."
            )
        raise LiveServiceError(f"Microsoft sign-in failed: {error}.")
    claims, granted = _graph_token_claims(token)
    if (claims.get("azp") or claims.get("appid")) != client_id:
        raise LiveServiceError("The Graph token was not issued to IQ Workshop Provisioner.")
    token_tenant = claims.get("tid")
    if not isinstance(token_tenant, str) or token_tenant.casefold() != tenant.casefold() or not scopes.issubset(granted):
        raise LiveServiceError(f"The {label.lower()} token does not match the pinned tenant and approved Graph scopes.")
    return token
