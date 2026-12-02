import unittest
from decimal import Decimal

from tools import verify_fabric


class VerifyFabricTests(unittest.TestCase):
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
