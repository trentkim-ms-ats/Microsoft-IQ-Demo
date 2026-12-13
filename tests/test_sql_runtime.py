import contextlib
import io
import unittest
from unittest.mock import Mock, patch

from tools import sql_runtime


class SQLRuntimeTests(unittest.TestCase):
    def test_standalone_reexec_preserves_module_arguments_and_original_environment(self):
        original = {"PATH": "/tools", "OTHER": "preserved"}
        configured = original | {"DYLD_LIBRARY_PATH": "/installed/openssl/lib"}
        main = Mock()
        with (
            patch.dict(sql_runtime.os.environ, original, clear=True),
            patch.object(sql_runtime, "environment", return_value=configured),
            patch.object(sql_runtime.sys, "argv", ["verify_fabric"]),
            patch.object(sql_runtime.sys, "orig_argv", ["python3", "-m", "tools.verify_fabric"]),
            patch.object(sql_runtime.os, "execve", side_effect=SystemExit(0)) as execute,
            self.assertRaises(SystemExit),
        ):
            sql_runtime.run(main)
        execute.assert_called_once_with(
            sql_runtime.sys.executable, [sql_runtime.sys.executable, "-m", "tools.verify_fabric"], configured,
        )
        main.assert_not_called()
        self.assertNotIn("DYLD_LIBRARY_PATH", original)

    def test_configured_process_runs_without_reexec_and_discovery_failure_stops_execution(self):
        main = Mock(return_value=7)
        with (
            patch.object(sql_runtime, "environment", side_effect=lambda values: values),
            patch.object(sql_runtime.sys, "argv", ["demo"]),
            patch.object(sql_runtime.os, "execve") as execute,
        ):
            self.assertEqual(sql_runtime.run(main), 7)
        execute.assert_not_called()
        main.reset_mock()
        with (
            patch.object(sql_runtime, "environment", side_effect=ValueError("incomplete OpenSSL")),
            patch.object(sql_runtime.sys, "argv", ["demo"]),
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            self.assertEqual(sql_runtime.run(main), 1)
        main.assert_not_called()
        self.assertIn("incomplete OpenSSL", errors.getvalue())

    def test_help_and_metadata_only_modes_do_not_discover_native_libraries(self):
        with patch.object(sql_runtime, "environment") as discover:
            for arguments, enabled in ((["demo", "--help"], True), (["demo", "--preflight-only"], False)):
                with patch.object(sql_runtime.sys, "argv", arguments):
                    self.assertEqual(sql_runtime.run(lambda: 0, enabled=enabled), 0)
        discover.assert_not_called()
