import io
import os
import stat
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import env_config, run_track3_daily_briefing, run_track4_demo, run_tracks_3_4

PROVISION_KEYS = (
    "IQ_SEARCH_NAME", "IQ_SEARCH_LOCATION", "IQ_KB_MODEL_DEPLOYMENT",
    "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID", "IQ_SEARCH_PRINCIPAL_ID",
    "IQ_KB_MODEL_SUBSCRIPTION", "IQ_KB_MODEL_RESOURCE_GROUP", "IQ_KB_MODEL_ACCOUNT",
    "IQ_WORKIQ_API_OBJECT_ID", "IQ_WORKIQ_CLIENT_OBJECT_ID", "IQ_WORKIQ_ADMIN_ACCOUNT",
    "IQ_WORKIQ_PROVISIONING_CLIENT_ID", "IQ_WORKIQ_AZURE_CONFIG_DIR",
)


class EnvConfigTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / ".env"

    def test_load_is_optional_and_respects_existing_empty_values(self):
        env = {"IQ_AZURE_ACCOUNT": ""}
        self.assertEqual(env_config.load_env(self.path, environ=env), ())
        self.path.write_text(
            "# comment\nexport IQ_AZURE_ACCOUNT='from file'\n"
            "AZURE_OPENAI_MODEL=\"demo model\" # comment\n"
            "AZURE_OPENAI_API_KEY=private-token\n"
            "OTHER_VARIABLE=ignored\n",
            encoding="utf-8",
        )
        self.assertEqual(env_config.load_env(self.path, environ=env), ("AZURE_OPENAI_MODEL",))
        self.assertEqual(env, {"IQ_AZURE_ACCOUNT": "", "AZURE_OPENAI_MODEL": "demo model"})

    def test_load_is_transactional_and_does_not_evaluate_shell(self):
        env = {}
        self.path.write_text("AZURE_OPENAI_MODEL=valid\ninvalid private-token\n", encoding="utf-8")
        with self.assertRaises(env_config.EnvConfigError) as error:
            env_config.load_env(self.path, environ=env)
        self.assertNotIn("private-token", str(error.exception))
        self.assertEqual(env, {})
        self.path.write_text("AZURE_OPENAI_MODEL='$(touch should-not-exist)'\n", encoding="utf-8")
        env_config.load_env(self.path, environ=env)
        self.assertEqual(env["AZURE_OPENAI_MODEL"], "$(touch should-not-exist)")
        self.assertFalse(Path("should-not-exist").exists())

    def test_duplicate_bad_encoding_and_unreadable_file_report_errors(self):
        for data in (
            b"AZURE_OPENAI_MODEL=one\nAZURE_OPENAI_MODEL=two\n",
            b"AZURE_OPENAI_MODEL='Bearer private-token'\n",
            b"\xff",
        ):
            with self.subTest(data=data):
                self.path.write_bytes(data)
                with self.assertRaises(env_config.EnvConfigError) as error:
                    env_config.load_env(self.path, environ={})
                self.assertNotIn("private-token", str(error.exception))
        with self.assertRaises(env_config.EnvConfigError):
            env_config.load_env(self.path.parent, environ={})

    def test_write_preserves_file_and_environment_and_round_trips(self):
        original = b"# existing\r\nAZURE_OPENAI_MODEL=existing # keep\r\nUNKNOWN=preserved"
        self.path.write_bytes(original)
        env = {"IQ_AZURE_ACCOUNT": ""}
        added = env_config.write_env_defaults({
            "AZURE_OPENAI_MODEL": "replacement",
            "IQ_AZURE_ACCOUNT": "ignored",
            "AZURE_RESOURCE_GROUP": "demo 'group' #1",
        }, self.path, environ=env)
        self.assertEqual(added, ("AZURE_RESOURCE_GROUP",))
        self.assertTrue(self.path.read_bytes().startswith(original + b"\n"))
        self.assertEqual(env, {"IQ_AZURE_ACCOUNT": ""})
        self.assertEqual(env_config.write_env_defaults({
            "AZURE_RESOURCE_GROUP": "replacement",
        }, self.path, environ=env), ())
        loaded = {}
        env_config.load_env(self.path, environ=loaded)
        self.assertEqual(loaded["AZURE_RESOURCE_GROUP"], "demo 'group' #1")
        self.assertEqual(loaded["AZURE_OPENAI_MODEL"], "existing")

    def test_write_refuses_secrets_and_invalid_values_without_touching_file(self):
        original = b"AZURE_OPENAI_MODEL=existing\n"
        self.path.write_bytes(original)
        for values in (
            {"AZURE_OPENAI_API_KEY": "private-token"},
            {"GRAPH_ACCESS_TOKEN": "private-token"},
            {"AZURE_OPENAI_ENDPOINT": "https://example.test/?sig=private-token"},
            {"AZURE_OPENAI_MODEL": "Bearer private-token"},
            {"AZURE_OPENAI_MODEL": "line\ninjection"},
            {"AZURE_OPENAI_MODEL": None},
        ):
            with self.subTest(key=next(iter(values))), self.assertRaises(env_config.EnvConfigError) as error:
                env_config.write_env_defaults(values, self.path, environ={})
            self.assertNotIn("private-token", str(error.exception))
            self.assertEqual(self.path.read_bytes(), original)
        self.path.write_text("bad private-token\n", encoding="utf-8")
        with self.assertRaises(env_config.EnvConfigError):
            env_config.write_env_defaults({"AZURE_OPENAI_MODEL": "demo"}, self.path, environ={})
        self.assertEqual(self.path.read_text(), "bad private-token\n")

    def test_new_file_is_private_and_existing_permissions_are_preserved(self):
        env_config.write_env_defaults({"AZURE_OPENAI_MODEL": "demo"}, self.path, environ={})
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode) & 0o077, 0)
        self.path.chmod(0o640)
        env_config.write_env_defaults({"AZURE_RESOURCE_GROUP": "demo"}, self.path, environ={})
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o640)

    def test_fill_example_after_load_uses_original_environment_snapshot(self):
        example = Path(env_config.__file__).resolve().parents[1] / ".env.example"
        self.path.write_bytes(example.read_bytes())
        example_values = env_config._parse(example.read_text())
        for key in PROVISION_KEYS:
            self.assertIn(key, example_values)
            self.assertEqual(example_values[key], "")
        values = {key: f"demo-{index}" for index, key in enumerate(PROVISION_KEYS)}
        with patch.dict(os.environ, {"IQ_SEARCH_NAME": ""}, clear=True):
            external = os.environ.copy()
            env_config.load_env(self.path)
            self.assertEqual(os.environ["IQ_SEARCH_LOCATION"], "")
            written = env_config.write_env_defaults(
                values, self.path, environ=external, fill_empty=True,
            )
            self.assertEqual(written, PROVISION_KEYS[1:])
            self.assertEqual(os.environ["IQ_SEARCH_LOCATION"], "")
            self.assertEqual(external, {"IQ_SEARCH_NAME": ""})
        contents = self.path.read_text()
        self.assertIn("IQ_SEARCH_NAME=\n", contents)
        self.assertIn("# Legacy dedicated KB names are retained; unified provisioning never overwrites them.\n", contents)
        loaded = {}
        env_config.load_env(self.path, environ=loaded)
        for key in PROVISION_KEYS[1:]:
            self.assertEqual(loaded[key], values[key])

    def test_fill_empty_preserves_comments_newlines_and_nonempty_values(self):
        original = (
            b"# header\r\n"
            b"export IQ_SEARCH_NAME = '' # inline\r\n"
            b'IQ_SEARCH_LOCATION=""# adjacent\r\n'
            b"IQ_KB_MODEL_DEPLOYMENT=   # blank\r\n"
            b"IQ_KB_MODEL_ACCOUNT=existing # retain\r\n"
            b"IQ_SEARCH_PRINCIPAL_ID=  \r\n"
            b"IQ_WORKIQ_FEDERATED_CREDENTIAL_ID=\r\n"
            b"# tail without newline"
        )
        self.path.write_bytes(original)
        self.path.chmod(0o640)
        values = {
            "IQ_SEARCH_NAME": "search #1",
            "IQ_SEARCH_LOCATION": "eastus",
            "IQ_KB_MODEL_DEPLOYMENT": "model",
            "IQ_KB_MODEL_ACCOUNT": "replacement",
            "IQ_SEARCH_PRINCIPAL_ID": "protected-too",
            "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID": "protected",
            "IQ_KB_MODEL_RESOURCE_GROUP": "new-group",
        }
        added = env_config.write_env_defaults(
            values, self.path, environ={
                "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID": "external",
                "IQ_SEARCH_PRINCIPAL_ID": "",
            },
            fill_empty=True,
        )
        self.assertEqual(added, (
            "IQ_SEARCH_NAME", "IQ_SEARCH_LOCATION", "IQ_KB_MODEL_DEPLOYMENT",
            "IQ_KB_MODEL_RESOURCE_GROUP",
        ))
        self.assertEqual(self.path.read_bytes(), (
            b"# header\r\n"
            b"export IQ_SEARCH_NAME = 'search #1' # inline\r\n"
            b"IQ_SEARCH_LOCATION=eastus# adjacent\r\n"
            b"IQ_KB_MODEL_DEPLOYMENT=model   # blank\r\n"
            b"IQ_KB_MODEL_ACCOUNT=existing # retain\r\n"
            b"IQ_SEARCH_PRINCIPAL_ID=  \r\n"
            b"IQ_WORKIQ_FEDERATED_CREDENTIAL_ID=\r\n"
            b"# tail without newline\nIQ_KB_MODEL_RESOURCE_GROUP=new-group\n"
        ))
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o640)
        env = {}
        env_config.load_env(self.path, environ=env)
        self.assertEqual(env["IQ_SEARCH_NAME"], "search #1")
        self.assertEqual(env["IQ_SEARCH_LOCATION"], "eastus")
        self.assertEqual(env["IQ_KB_MODEL_ACCOUNT"], "existing")
        after = self.path.read_bytes()
        self.assertEqual(env_config.write_env_defaults(values, self.path, environ={
            "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID": "external",
            "IQ_SEARCH_PRINCIPAL_ID": "",
        }, fill_empty=True), ())
        self.assertEqual(self.path.read_bytes(), after)

    def test_default_does_not_replace_empty_and_fill_refuses_credentials(self):
        original = b"IQ_SEARCH_NAME= # unchanged\n"
        self.path.write_bytes(original)
        self.assertEqual(env_config.write_env_defaults(
            {"IQ_SEARCH_NAME": "name"}, self.path, environ={},
        ), ())
        for values in (
            {"IQ_SEARCH_NAME": "Bearer private-token"},
            {"AZURE_OPENAI_API_KEY": "private-token"},
        ):
            with self.subTest(values=list(values)), self.assertRaises(env_config.EnvConfigError):
                env_config.write_env_defaults(values, self.path, environ={}, fill_empty=True)
            self.assertEqual(self.path.read_bytes(), original)

    def test_confirmed_write_does_not_fill_either_id_on_conflict(self):
        account = "IQ_WORKIQ_ACCOUNT"
        policy = "IQ_WORKIQ_BILLING_POLICY_ID"
        ids = {"IQ_WORKIQ_BILLING_GROUP_ID": "verified-group", "IQ_WORKIQ_BILLING_POLICY_ID": "verified-policy"}
        expected = ids | {account: "demo@example.com"}
        for key, conflicting in ((account, "other@example.com"), (policy, "other-policy")):
            with self.subTest(key=key):
                original = f"IQ_WORKIQ_BILLING_GROUP_ID=\n{key}={conflicting}\n".encode()
                self.path.write_bytes(original)
                with self.assertRaisesRegex(env_config.EnvConfigError, f"{key}.*no settings were saved"):
                    env_config.write_env_defaults(
                        ids, self.path, environ={}, fill_empty=True, match_existing=expected,
                    )
                self.assertEqual(self.path.read_bytes(), original)

    def test_explicit_replacement_preserves_unrelated_bytes_and_can_clear_a_stale_target(self):
        self.path.write_bytes(
            b"# private\r\nIQ_AZURE_ACCOUNT=keep@example.test\r\n"
            b"IQ_FABRIC_ACCOUNT=old@example.test # selected B\r\nIQ_SEARCH_SUBSCRIPTION=old-subscription\r\n"
        )
        values = {"IQ_FABRIC_ACCOUNT": "new@example.test", "IQ_SEARCH_SUBSCRIPTION": ""}
        previous = {"IQ_FABRIC_ACCOUNT": "old@example.test", "IQ_SEARCH_SUBSCRIPTION": "old-subscription"}
        self.assertEqual(env_config.write_env_defaults(
            values, self.path, environ={}, replace_existing=previous,
        ), tuple(values))
        self.assertEqual(self.path.read_bytes(), (
            b"# private\r\nIQ_AZURE_ACCOUNT=keep@example.test\r\n"
            b"IQ_FABRIC_ACCOUNT=new@example.test # selected B\r\nIQ_SEARCH_SUBSCRIPTION=''\r\n"
        ))

    def test_replacement_refuses_stale_snapshot_and_process_overrides_without_partial_writes(self):
        original = b"IQ_FABRIC_ACCOUNT=old@example.test\nIQ_SEARCH_SUBSCRIPTION=old-subscription\n"
        self.path.write_bytes(original)
        values = {"IQ_FABRIC_ACCOUNT": "new@example.test", "IQ_SEARCH_SUBSCRIPTION": "new-subscription"}
        for previous, overrides in (
            ({"IQ_FABRIC_ACCOUNT": "old@example.test", "IQ_SEARCH_SUBSCRIPTION": "changed"}, {}),
            ({"IQ_FABRIC_ACCOUNT": "old@example.test"}, {"IQ_FABRIC_ACCOUNT": ""}),
        ):
            with self.subTest(previous=previous, overrides=overrides), self.assertRaises(env_config.EnvConfigError):
                env_config.write_env_defaults(values, self.path, environ=overrides, replace_existing=previous)
            self.assertEqual(self.path.read_bytes(), original)

    @unittest.skipUnless(env_config.fcntl is not None, "requires file locking")
    def test_fill_serializes_concurrent_writers(self):
        self.path.write_text("".join(f"{key}= # preserved\n" for key in PROVISION_KEYS))
        barrier = threading.Barrier(len(PROVISION_KEYS))

        def write(key):
            barrier.wait(timeout=10)
            return env_config.write_env_defaults(
                {key: f"value-{key}"}, self.path, environ={}, fill_empty=True,
            )

        with ThreadPoolExecutor(max_workers=len(PROVISION_KEYS)) as pool:
            results = list(pool.map(write, PROVISION_KEYS))
        self.assertEqual(results, [(key,) for key in PROVISION_KEYS])
        values = {}
        env_config.load_env(self.path, environ=values)
        for key in PROVISION_KEYS:
            self.assertEqual(values[key], f"value-{key}")
        self.assertEqual(self.path.read_text().count("# preserved"), len(PROVISION_KEYS))

    def test_fill_restores_contents_on_write_error(self):
        original = b"IQ_SEARCH_NAME= # keep\n"
        self.path.write_bytes(original)
        real_write = env_config._write_contents
        calls = 0

        def fail_once(file, content):
            nonlocal calls
            calls += 1
            if calls == 1:
                file.seek(0)
                file.write(b"damaged")
                raise OSError("write failed")
            return real_write(file, content)

        with patch.object(env_config, "_write_contents", side_effect=fail_once):
            with self.assertRaises(env_config.EnvConfigError):
                env_config.write_env_defaults(
                    {"IQ_SEARCH_NAME": "search"}, self.path, environ={}, fill_empty=True,
                )
        self.assertEqual(self.path.read_bytes(), original)

    @unittest.skipUnless(hasattr(os, "O_NOFOLLOW"), "requires no-follow file opens")
    def test_symlink_is_not_followed(self):
        target = self.path.parent / "target"
        target.write_text("original", encoding="utf-8")
        self.path.symlink_to(target)
        with self.assertRaises(env_config.EnvConfigError):
            env_config.load_env(self.path, environ={})
        with self.assertRaises(env_config.EnvConfigError):
            env_config.write_env_defaults({"AZURE_OPENAI_MODEL": "demo"}, self.path, environ={})
        with self.assertRaises(env_config.EnvConfigError):
            env_config.write_env_defaults(
                {"AZURE_OPENAI_MODEL": "demo"}, self.path, environ={}, fill_empty=True,
            )
        self.assertEqual(target.read_text(), "original")

    def test_entry_points_load_before_running_and_fail_closed_on_invalid_config(self):
        self.path.write_text("AZURE_OPENAI_MODEL=file-model\n", encoding="utf-8")
        with (
            patch.object(env_config, "DEFAULT_PATH", self.path),
            patch.dict(os.environ, {"AZURE_OPENAI_MODEL": "shell-model"}, clear=True),
            patch.object(sys, "argv", ["track4", "--preflight-only"]),
            patch.object(run_track4_demo, "run", return_value={"status": "ready"}) as run,
            patch.object(run_track4_demo, "save_report", return_value=Path("result")),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(run_track4_demo.main(), 0)
            self.assertEqual(os.environ["AZURE_OPENAI_MODEL"], "shell-model")
            run.assert_called_once()

        with (
            patch.object(env_config, "DEFAULT_PATH", self.path),
            patch.dict(os.environ, {}, clear=True),
            patch.object(sys, "argv", ["track4", "--preflight-only"]),
            patch.object(run_track4_demo, "run", return_value={"status": "ready"}),
            patch.object(run_track4_demo, "save_report", return_value=Path("result")),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(run_track4_demo.main(), 0)
            self.assertEqual(os.environ["AZURE_OPENAI_MODEL"], "file-model")

        self.path.write_text("AZURE_OPENAI_MODEL='private-token\n", encoding="utf-8")
        for module, gate in (
            (run_track4_demo, "run"),
            (run_tracks_3_4, "bind_selected_login"),
        ):
            with (
                self.subTest(module=module.__name__),
                patch.object(env_config, "DEFAULT_PATH", self.path),
                patch.object(sys, "argv", ["demo"]),
                patch.object(module, gate) as call,
                redirect_stderr(io.StringIO()) as stderr,
            ):
                self.assertEqual(module.main(), 1)
                call.assert_not_called()
                self.assertIn("blocked", stderr.getvalue().lower())
                self.assertNotIn("private-token", stderr.getvalue())

    def test_sequence_loads_before_selecting_identity(self):
        self.path.write_text("IQ_AZURE_ACCOUNT=file-account\n", encoding="utf-8")
        with (
            patch.object(env_config, "DEFAULT_PATH", self.path),
            patch.dict(os.environ, {}, clear=True),
            patch.object(sys, "argv", ["sequence"]),
            patch.object(run_tracks_3_4, "bind_selected_login",
                         side_effect=lambda: self.assertEqual(os.environ["IQ_AZURE_ACCOUNT"], "file-account")),
            patch.object(run_tracks_3_4.subprocess, "run") as run,
            redirect_stderr(io.StringIO()),
        ):
            run.return_value.returncode = 0
            self.assertEqual(run_tracks_3_4.main(), 0)
            self.assertEqual(run.call_count, 2)

    def test_track3_loads_dotenv_before_running(self):
        self.path.write_text("AZURE_OPENAI_MODEL=file-model\n", encoding="utf-8")
        with (
            patch.object(env_config, "DEFAULT_PATH", self.path),
            patch.dict(os.environ, {}, clear=True),
            patch.object(sys, "argv", ["track3", "--check-config"]),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(run_track3_daily_briefing.main(), 0)
            self.assertEqual(os.environ["AZURE_OPENAI_MODEL"], "file-model")


if __name__ == "__main__":
    unittest.main()
