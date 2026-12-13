"""Use installed macOS OpenSSL libraries without changing persistent settings."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def environment(original, *, output=None):
    if sys.platform != "darwin" or original.get("DYLD_LIBRARY_PATH"):
        return original
    output = sys.stderr if output is None else output
    brew = shutil.which("brew", path=original.get("PATH", os.defpath))
    if not brew:
        print(
            "Homebrew was not found; keeping the SQL driver's existing library search paths. "
            "If OpenSSL cannot be loaded, see docs/SETUP.md for native dependencies.",
            file=output, flush=True,
        )
        return original
    try:
        result = subprocess.run(
            [brew, "--prefix", "openssl@3"], cwd=ROOT, env=original,
            capture_output=True, text=True, timeout=15, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError("Homebrew OpenSSL discovery timed out. Check brew before retrying.") from error
    if result.returncode:
        raise ValueError(
            "Homebrew could not locate openssl@3. Install it with `brew install openssl@3`, "
            "or set DYLD_LIBRARY_PATH to your existing OpenSSL library directory."
        )
    directory = Path(result.stdout.strip()) / "lib"
    if not directory.is_absolute() or not all(
        (directory / name).is_file() for name in ("libssl.3.dylib", "libcrypto.3.dylib")
    ):
        raise ValueError(
            "Homebrew OpenSSL requires an absolute library directory containing both "
            "libssl.3.dylib and libcrypto.3.dylib. Check the openssl@3 installation before retrying."
        )
    print(f"Using installed OpenSSL libraries for SQL processes: {directory}", file=output, flush=True)
    return original | {"DYLD_LIBRARY_PATH": str(directory)}


def run(main, *, enabled=True):
    try:
        if not enabled or any(flag in sys.argv[1:] for flag in ("--help", "-h")):
            return main()
        original = dict(os.environ)
        configured = environment(original)
        if configured != original:
            # dyld must see the path at process startup, before the SQL driver is loaded.
            os.execve(sys.executable, [sys.executable, *sys.orig_argv[1:]], configured)
        return main()
    except (ValueError, OSError) as error:
        print(f"SQL runtime blocked: {error}", file=sys.stderr)
        return 1
