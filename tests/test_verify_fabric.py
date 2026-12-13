import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from tools import verify_fabric


class VerifyFabricTests(unittest.TestCase):
    def test_help_and_unknown_arguments_do_not_load_configuration_or_call_services(self):
        for arguments, code, stream in (
            (["--help"], 0, redirect_stdout), (["--unknown"], 2, redirect_stderr),
        ):
            with self.subTest(arguments=arguments), patch.object(
                verify_fabric.env_config, "load_env"
            ) as load, patch.object(verify_fabric, "verify") as verify, stream(StringIO()), \
                    self.assertRaises(SystemExit) as result:
                verify_fabric.main(arguments)
            self.assertEqual(result.exception.code, code)
            load.assert_not_called()
            verify.assert_not_called()

    def test_metric_comparison_uses_segment_keys_nulls_and_numeric_precision(self):
        base = {"channel_name": "Web", "customer_tier": "Gold"}
        expected = [
            base | {"return_reason": None, "customers_count": 3, "repeat_customer_pct": 33.33},
            base | {"return_reason": "Other", "customers_count": 2, "repeat_customer_pct": 50.0},
        ]
        actual = [expected[1], expected[0] | {"repeat_customer_pct": Decimal("33.33000000001")}]
        self.assertTrue(verify_fabric._metrics_match("Q5", expected, actual))
        self.assertFalse(verify_fabric._metrics_match("Q5", expected, [actual[0], actual[0]]))
        self.assertFalse(verify_fabric._metrics_match("Q5", expected, [
            actual[0], actual[1] | {"repeat_customer_pct": Decimal("33.34")},
        ]))
        self.assertFalse(verify_fabric._metrics_match("Q5", expected, [
            actual[0], actual[1] | {"return_reason": ""},
        ]))


if __name__ == "__main__":
    unittest.main()
