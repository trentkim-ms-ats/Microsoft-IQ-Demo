"""Reuse OS-encrypted delegated sessions without sharing tokens between apps."""

import hashlib
import os
import stat
from pathlib import Path
from uuid import UUID

from tools import azure_demo_auth as auth


def _cache_root():
    value = os.environ.get("IQ_MSAL_CACHE_DIR", "").strip()
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise auth.AzureContextError("IQ_MSAL_CACHE_DIR must be an absolute private directory.")
    resolved = path.resolve()
    blocked = [auth.ROOT.resolve(), (Path.home() / ".azure").resolve()]
    for key in auth.CACHE_PROFILES:
        if os.environ.get(key, "").strip():
            blocked.append(Path(os.environ[key]).expanduser().resolve())
    if any(resolved.is_relative_to(other) or other.is_relative_to(resolved) for other in blocked):
        raise auth.AzureContextError("Keep the encrypted MSAL cache outside the checkout and all CLI caches.")
    if path != resolved:
        raise auth.AzureContextError("The encrypted MSAL cache must not use symbolic links.")
    if not hasattr(os, "getuid"):
        raise auth.AzureContextError("This demo's private encrypted cache currently requires macOS or Linux.")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.stat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise auth.AzureContextError("The encrypted MSAL cache directory must be owned by you with mode 0700.")
    return path


def public_client(factory, client_id, *, tenant, account):
    root = _cache_root()
    options = {"exclude_scopes": ["offline_access"]}
    if root is not None:
        try:
            from msal_extensions import PersistedTokenCache, build_encrypted_persistence
        except ImportError as error:
            raise auth.AzureContextError("Install the declared msal-extensions dependency for encrypted login reuse.") from error
        tenant, client_id = str(UUID(tenant)), str(UUID(client_id))
        digest = hashlib.sha256(f"{tenant}\n{client_id}\n{account.casefold()}".encode()).hexdigest()
        location = root / digest
        if location.is_symlink() or location.with_suffix(".lockfile").is_symlink():
            raise auth.AzureContextError("Encrypted cache files must not be symbolic links.")
        try:
            persistence = build_encrypted_persistence(str(location))
        except (OSError, RuntimeError, ImportError) as error:
            raise auth.AzureContextError(
                "OS-encrypted authentication storage is unavailable. Unlock/configure Keychain or the OS secret "
                "store; no plaintext token cache was created."
            ) from error
        if not persistence.is_encrypted:
            raise auth.AzureContextError("Refusing an unencrypted delegated token cache.")
        options = {"token_cache": PersistedTokenCache(persistence)}
    return factory(client_id, authority=f"https://login.microsoftonline.com/{tenant}", **options)


def acquire(client, scopes, *, account, prompt="none", timeout=45, allow_browser=True):
    if os.environ.get("IQ_MSAL_CACHE_DIR", "").strip():
        accounts = client.get_accounts(username=account)
        if not isinstance(accounts, list) or any(
            not isinstance(item, dict) or str(item.get("username", "")).casefold() != account.casefold()
            for item in accounts
        ) or len(accounts) > 1:
            raise auth.AzureContextError("The encrypted cache did not resolve exactly the pinned account.")
        if accounts:
            result = client.acquire_token_silent_with_error(scopes, account=accounts[0])
            if result is not None:
                return result
    if not allow_browser:
        return {"error": "login_required"}
    return client.acquire_token_interactive(scopes, login_hint=account, prompt=prompt, timeout=timeout)
