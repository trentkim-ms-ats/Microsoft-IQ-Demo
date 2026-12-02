"""Load and write non-secret demo configuration without overriding the environment."""

import os
import re
import shlex
import stat
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows has no flock; exclusive creation still protects new files.
    fcntl = None


DEFAULT_PATH = Path(__file__).resolve().parents[1] / ".env"
DEFAULT_LAKEHOUSE_NAME = "IQ_Workshop_Lakehouse"

# Only configuration used by the demo is accepted; credentials are deliberately excluded.
CONFIG_KEYS = frozenset({
    "AZURE_CONFIG_DIR",
    "IQ_AZURE_TENANT_ID", "IQ_AZURE_ACCOUNT",
    "IQ_M365_TENANT_ID", "IQ_M365_ACCOUNT", "IQ_M365_AZURE_CONFIG_DIR",
    "IQ_M365_ADMIN_ACCOUNT", "IQ_M365_ADMIN_AZURE_CONFIG_DIR",
    "AZURE_OPENAI_SUBSCRIPTION", "AZURE_RESOURCE_GROUP", "AZURE_AI_ACCOUNT_NAME",
    "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_MODEL",
    "IQ_TRACK3_RESOURCE_GROUP", "IQ_TRACK3_ACCOUNT",
    "FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_NAME", "FABRIC_LAKEHOUSE_ID",
    "FABRIC_ONTOLOGY_ID", "FABRIC_GRAPH_MODEL_ID", "FABRIC_SQL_SERVER", "FABRIC_SQL_DATABASE",
    "FOUNDRY_IQ_SEARCH_ENDPOINT", "FOUNDRY_IQ_KNOWLEDGE_BASE", "FOUNDRY_IQ_ONTOLOGY_SOURCE",
    "FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE", "FOUNDRY_IQ_WORKIQ_SOURCE",
    "IQ_WORKIQ_ACCOUNT", "IQ_WORKIQ_USER_OID", "IQ_WORKIQ_APP_ID", "IQ_WORKIQ_CLIENT_ID",
    "IQ_WORKIQ_PREVIEW_ACK",
    "IQ_SEARCH_RESOURCE_GROUP", "IQ_SEARCH_NAME", "IQ_SEARCH_LOCATION", "IQ_KB_MODEL_DEPLOYMENT",
    "IQ_KB_MODEL_SUBSCRIPTION", "IQ_KB_MODEL_RESOURCE_GROUP", "IQ_KB_MODEL_ACCOUNT",
    "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID", "IQ_SEARCH_PRINCIPAL_ID",
    "IQ_WORKIQ_API_OBJECT_ID", "IQ_WORKIQ_CLIENT_OBJECT_ID", "IQ_WORKIQ_ADMIN_ACCOUNT",
    "IQ_WORKIQ_PROVISIONING_CLIENT_ID", "IQ_WORKIQ_AZURE_CONFIG_DIR",
    "IQ_WORKIQ_BILLING_GROUP_ID", "IQ_WORKIQ_BILLING_POLICY_ID",
    "IQ_WORKIQ_BILLING_CREATE_ID", "IQ_WORKIQ_BILLING_LINK_ID",
    "IQ_WORKIQ_BILLING_SUBSCRIPTION_ID", "IQ_WORKIQ_BILLING_RESOURCE_GROUP",
    "IQ_WORKIQ_BILLING_REGION", "IQ_WORKIQ_MONTHLY_CREDITS",
})
_ASSIGNMENT = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")
_LINE_ASSIGNMENT = re.compile(
    r"^([^\S\r\n]*(?:export[^\S\r\n]+)?([A-Za-z_][A-Za-z0-9_]*)[^\S\r\n]*=)(.*)$"
)
_CREDENTIAL_VALUE = re.compile(
    r"(?:\bbearer\s+|^sk-[A-Za-z0-9_-]{10,}|^eyJ[A-Za-z0-9_-]+\."
    r"[A-Za-z0-9_-]+\.|(?:^|[?&;])(?:sig|accountkey|client_secret|password)=)",
    re.IGNORECASE,
)


class EnvConfigError(ValueError):
    """Local configuration could not be safely read or written."""


def _parse(text):
    values = {}
    for line_number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _ASSIGNMENT.fullmatch(stripped)
        if not match:
            raise EnvConfigError(f"Invalid .env assignment on line {line_number}.")
        key, raw = match.groups()
        try:
            parts = shlex.split(raw, comments=True, posix=True)
        except ValueError:
            raise EnvConfigError(f"Invalid .env value on line {line_number}.") from None
        if len(parts) > 1 or key in values:
            raise EnvConfigError(f"Invalid or duplicate .env assignment on line {line_number}.")
        values[key] = parts[0] if parts else ""
    return values


def _open(path, flags):
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise EnvConfigError(".env must be a regular file.")
    except Exception:
        os.close(fd)
        raise
    return fd


def _read(fd):
    with os.fdopen(os.dup(fd), "r", encoding="utf-8", newline="") as file:
        return file.read()


def _safe_value(value):
    return (
        isinstance(value, str)
        and not any(ord(char) < 32 or ord(char) == 127 for char in value)
        and not _CREDENTIAL_VALUE.search(value)
    )


def load_env(path=None, *, environ=None):
    """Load allowlisted settings from path into environ only where the key is absent.

    Missing files are optional. Invalid or unreadable files raise EnvConfigError,
    without changing environ. No shell expansion or credential loading is performed.
    """
    path = DEFAULT_PATH if path is None else Path(path)
    environ = os.environ if environ is None else environ
    try:
        try:
            fd = _open(path, os.O_RDONLY)
        except FileNotFoundError:
            return ()
        with os.fdopen(fd, "rb") as file:
            if fcntl is not None:
                fcntl.flock(file.fileno(), fcntl.LOCK_SH)
            text = file.read().decode("utf-8")
        values = _parse(text)
        if any(not _safe_value(value) for key, value in values.items() if key in CONFIG_KEYS):
            raise EnvConfigError(".env contains an unsafe configuration value.")
    except (OSError, UnicodeError) as error:
        raise EnvConfigError("Cannot safely read .env.") from error
    added = []
    for key, value in values.items():
        if key in CONFIG_KEYS and key not in environ:
            environ[key] = value
            added.append(key)
    return tuple(added)


def _comment_start(raw):
    quote = None
    escaped = False
    for index, char in enumerate(raw):
        if escaped:
            escaped = False
        elif char == "\\" and quote != "'":
            escaped = True
        elif quote:
            if char == quote:
                quote = None
        elif char in ("'", '"'):
            quote = char
        elif char == "#":
            return index
    return len(raw)


def _fill_empty(text, replacements):
    lines = []
    for line in text.splitlines(keepends=True):
        content = line.rstrip("\r\n")
        ending = line[len(content):]
        match = _LINE_ASSIGNMENT.fullmatch(content)
        if not match or match.group(2) not in replacements:
            lines.append(line)
            continue
        prefix, key, raw = match.groups()
        comment_index = _comment_start(raw)
        value, comment = raw[:comment_index], raw[comment_index:]
        quoted = shlex.quote(replacements[key])
        if value.strip():
            left = value[:len(value) - len(value.lstrip())]
            right = value[len(value.rstrip()):]
            value = left + quoted + right
        else:
            value = quoted + value
        lines.append(prefix + value + comment + ending)
    return "".join(lines)


def _write_contents(file, content):
    file.seek(0)
    remaining = memoryview(content)
    while remaining:
        written = file.write(remaining)
        if not written:
            raise OSError("Incomplete .env write")
        remaining = remaining[written:]
    file.truncate()


def write_env_defaults(values, path=None, *, environ=None, fill_empty=False, match_existing=None):
    """Write allowlisted non-secret settings; return the names written.

    Existing nonempty file values and all environment variables, including empty
    values, win. Empty file values also win unless fill_empty is true. Pass a
    snapshot taken before load_env as environ to distinguish process variables.
    If match_existing is set, abort the entire write if any of those settings
    have a different nonempty value under the file lock. Never pass credentials
    as values. This function does not modify environ.
    """
    path = DEFAULT_PATH if path is None else Path(path)
    environ = os.environ if environ is None else environ
    for key, value in values.items():
        if key not in CONFIG_KEYS or not _safe_value(value):
            raise EnvConfigError("Only non-secret allowlisted settings with single-line values can be written.")
    if (fill_empty or match_existing is not None) and (fcntl is None or not hasattr(os, "O_NOFOLLOW")):
        raise EnvConfigError("Updating confirmed settings requires safe file locking and no-follow opens.")
    try:
        fd = _open(path, os.O_RDWR | os.O_CREAT)
        with os.fdopen(fd, "r+b", buffering=0) as file:
            if fcntl is not None:
                fcntl.flock(file.fileno(), fcntl.LOCK_EX)
            text = _read(file.fileno())
            existing = _parse(text)
            for key, value in (match_existing or {}).items():
                if existing.get(key) and existing[key].casefold() != value.casefold():
                    raise EnvConfigError(f"{key} conflicts with the verified configuration; no settings were saved.")
            added = tuple(
                key for key, value in values.items()
                if key not in environ and (
                    key not in existing or (fill_empty and existing[key] == "" and value != "")
                )
            )
            if added and fill_empty:
                replacements = {key: values[key] for key in added if key in existing}
                content = _fill_empty(text, replacements)
                missing = [key for key in added if key not in existing]
                if missing:
                    prefix = "" if not content or content.endswith(("\n", "\r")) else "\n"
                    content += prefix + "".join(f"{key}={shlex.quote(values[key])}\n" for key in missing)
                try:
                    _write_contents(file, content.encode("utf-8"))
                except OSError:
                    _write_contents(file, text.encode("utf-8"))
                    raise
            elif added:
                prefix = "" if not text or text.endswith(("\n", "\r")) else "\n"
                content = prefix + "".join(f"{key}={shlex.quote(values[key])}\n" for key in added)
                file.seek(0, os.SEEK_END)
                file.write(content.encode("utf-8"))
                file.flush()
        return added
    except (OSError, UnicodeError) as error:
        raise EnvConfigError("Cannot safely write .env.") from error


def save_confirmed_defaults(values, original_env):
    """Persist verified settings and make them available to later steps in this process."""
    write_env_defaults(values, environ=original_env, fill_empty=True)
    effective = dict(original_env)
    load_env(environ=effective)
    for key, value in values.items():
        if effective.get(key, "").casefold() != value.casefold():
            raise EnvConfigError(f"{key} conflicts with the confirmed target or was not saved; check .env and overrides.")
    os.environ.update({key: effective[key] for key in values})
