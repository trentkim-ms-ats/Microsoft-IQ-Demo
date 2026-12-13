import unittest
from datetime import datetime, timezone
from unittest.mock import Mock

from tools import review_q1_diagnostic as review


class Q1ReviewTests(unittest.TestCase):
    def test_compare_matches_counts_and_rounded_rates(self):
        baseline = [{"campaign_id": "CA1", "campaign_name": "A", "order_count": 3,
                     "approved_orders": 2, "failed_orders": 1, "unknown_orders": 0,
                     "approval_rate_pct": 66.67}]
        actual = [{**baseline[0], "approval_rate_pct": "66.666666666"}]
        self.assertTrue(review.compare(actual, baseline)["matches"])
        actual[0]["approved_orders"] = 1
        self.assertEqual(review.compare(actual, baseline)["differences"][0]["field"], "approved_orders")

    def test_compare_rejects_duplicate_campaigns_and_reports_missing_rows(self):
        row = dict.fromkeys(review.COLUMNS, "1")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            review.compare([row, row], [row])
        self.assertFalse(review.compare([], [row])["matches"])

    def test_history_returns_bounded_sql_and_rejects_sensitive_text(self):
        cursor = Mock()
        cursor.fetchall.return_value = [("2026-12-12T13:48:00", "Succeeded", 1,
                                        "e0a5fd2f-b53f-4001-9b5e-4191b2fc91ed",
                                        31, "SELECT * FROM workshop_payments", None, None, None)]
        now = datetime.now(timezone.utc)
        self.assertIn("workshop_payments", review.history(cursor, "query", now, now)[0]["sql"])
        cursor.fetchall.return_value[0] = (*cursor.fetchall.return_value[0][:5], "SELECT 'password'", None, None, None)
        with self.assertRaisesRegex(ValueError, "sensitive"):
            review.history(cursor, "query", now, now)
