"""Private progress and a single-run lock; never store credentials or commands."""

import json
import os
import re
import stat
from contextlib import contextmanager

from tools import env_config

STEPS = ("login", "topology", "workspace", "workiq", "providers", "deploy")


def _open(path, flags):
    fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("Wizard state must be a regular file.")
    os.fchmod(fd, 0o600)
    return fd


class Journal:
    def __init__(self, directory):
        self.directory = directory
        self.path = directory / "progress.json"
        self.active = False
        self.locked = False
        self.data = {
            "version": 1, "nextStep": "login", "status": "incomplete",
            "configurationDigest": None, "preferences": {}, "workspaceRequest": None,
            "report": None, "resumeFrom": "azure-providers",
        }

    def load(self):
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return False
        with os.fdopen(fd, "r", encoding="utf-8") as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise ValueError("Wizard progress must be a regular file.")
            if env_config.fcntl is not None:
                env_config.fcntl.flock(file.fileno(), env_config.fcntl.LOCK_SH)
            data = json.load(file)
        if (not isinstance(data, dict) or data.keys() != self.data.keys()
                or data.get("version") != 1 or data.get("nextStep") not in (*STEPS, "done")
                or data.get("status") not in ("incomplete", "running", "blocked", "paused", "succeeded")
                or not isinstance(data.get("preferences"), dict)
                or (data.get("configurationDigest") is not None and (
                    not isinstance(data["configurationDigest"], str)
                    or not re.fullmatch(r"[a-f0-9]{64}", data["configurationDigest"])
                ))
                or not isinstance(data.get("resumeFrom"), str)
                or (data.get("workspaceRequest") is not None and not isinstance(data["workspaceRequest"], dict))
                or (data.get("report") is not None and (
                    not isinstance(data["report"], str)
                    or not re.fullmatch(r"wizard/\.state/setup-[a-f0-9]{32}/setup\.json", data["report"])
                ))
                or set(data["preferences"]) - {"billingGroupName"}
                or any(not env_config._safe_value(value) or not 1 <= len(value) <= 120
                       for value in data["preferences"].values())
                or (data["workspaceRequest"] is not None and (
                    data["workspaceRequest"].keys() != {"tenant", "displayName", "capacityId"}
                    or any(not env_config._safe_value(value) for value in data["workspaceRequest"].values())
                ))):
            raise ValueError("Invalid wizard progress; preserve it and inspect wizard/.state/progress.json.")
        self.data = data
        return True

    def save(self):
        fd = _open(self.path, os.O_CREAT | os.O_RDWR)
        with os.fdopen(fd, "r+b", buffering=0) as file:
            env_config.fcntl.flock(file.fileno(), env_config.fcntl.LOCK_EX)
            previous = env_config._read(file.fileno()).encode("utf-8")
            content = (json.dumps(self.data, indent=2) + "\n").encode("utf-8")
            try:
                env_config._write_contents(file, content)
                os.fsync(file.fileno())
            except OSError:
                env_config._write_contents(file, previous)
                raise

    @contextmanager
    def lock(self):
        if env_config.fcntl is None or not hasattr(os, "O_NOFOLLOW"):
            raise ValueError("The wizard requires macOS/Linux file locks and no-follow opens.")
        if self.directory.is_symlink():
            raise ValueError("The private wizard directory must not be a symbolic link.")
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.directory.chmod(0o700)
        with os.fdopen(_open(self.directory / "wizard.lock", os.O_CREAT | os.O_RDWR), "r+b") as lock:
            try:
                env_config.fcntl.flock(lock.fileno(), env_config.fcntl.LOCK_EX | env_config.fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise ValueError("Another wizard is already running in this checkout.") from error
            self.locked = True
            try:
                yield
            finally:
                self.locked = False
