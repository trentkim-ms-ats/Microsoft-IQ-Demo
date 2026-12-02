import ast
import json
import sqlite3
import tempfile
import unittest
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from unittest.mock import patch

from track1 import workshop
from track1 import load_fabric


class WorkshopTests(unittest.TestCase):
    def test_tampered_data_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            workshop.verify("channels", b"not the workshop dataset")

    def test_missing_data_is_not_silently_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                workshop.analyze(Path(directory))

    def test_download_does_not_overwrite_existing_modified_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "channels.csv"
            path.write_bytes(b"modified")
            with patch.object(workshop, "urlopen") as fetch:
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    workshop.download(Path(directory))
                fetch.assert_not_called()
            self.assertEqual(path.read_bytes(), b"modified")

    def test_fabric_manifest_matches_download_manifest(self):
        self.assertEqual(load_fabric.ROWS, {name: count for name, (_, count) in workshop.FILES.items()})
        self.assertEqual(load_fabric.SHA256, {name: digest for name, (digest, _) in workshop.FILES.items()})

    def test_korean_fabric_notebook_has_readable_multiline_sql(self):
        path = Path(__file__).resolve().parents[1] / "track1/IQ_Workshop_Track1_KO.ipynb"
        notebook = json.loads(path.read_text(encoding="utf-8"))
        markdown = "\n".join(
            "\n".join(cell["source"])
            for cell in notebook["cells"]
            if cell["cell_type"] == "markdown"
        )
        self.assertIn("원본 14개 CSV", markdown)
        query_cells = [
            cell for cell in notebook["cells"]
            if cell["cell_type"] == "code" and any("sql_q" in line for line in cell["source"])
        ]
        self.assertEqual(len(query_cells), 5)
        for cell in query_cells:
            tree = ast.parse("".join(cell["source"]))
            query_assignment = next(
                node for node in tree.body
                if isinstance(node, ast.Assign)
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id.startswith("sql_q")
            )
            query = ast.literal_eval(query_assignment.value)
            self.assertIn("\n", query)
            self.assertIn("Q", query.splitlines()[0])

    def test_fractional_rates_are_averaged_as_nonintegers_in_sql_and_notebook(self):
        sql = (workshop.ROOT / "track1/queries.sql").read_text(encoding="utf-8")
        notebook = json.loads((workshop.ROOT / "track1/IQ_Workshop_Track1_KO.ipynb").read_text(encoding="utf-8"))
        notebook_source = "\n".join("".join(cell["source"]) for cell in notebook["cells"])
        self.assertEqual(sql.count("AVG(rc.is_repeat * 1.0)"), 2)
        self.assertEqual(notebook_source.count("AVG(rc.is_repeat * 1.0)"), 2)

    def test_notebook_q4_does_not_double_round_the_cancellation_rate(self):
        class FixedScaleAverage:
            def __init__(self):
                self.total = Decimal(0)
                self.count = 0

            def step(self, value):
                if value is not None:
                    self.total += Decimal(str(value))
                    self.count += 1

            def finalize(self):
                if self.count:
                    return float((self.total / self.count).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP))

        with sqlite3.connect(":memory:") as connection:
            # Spark's AVG over the original scale-1 decimal rounded the ratio to five places.
            connection.create_aggregate("AVG", 1, FixedScaleAverage)
            connection.executescript("""
                CREATE TABLE workshop_orders (order_id INT, order_status TEXT);
                CREATE TABLE workshop_order_items (order_id INT, product_id TEXT);
                CREATE TABLE workshop_inventory_snapshots (product_id TEXT, on_hand_qty INT, reserved_qty INT);
                CREATE TABLE workshop_support_tickets (order_id INT);
                INSERT INTO workshop_inventory_snapshots VALUES ('P1', 0, 0);
            """)
            connection.executemany("INSERT INTO workshop_orders VALUES (?, ?)", (
                (i, "Cancelled" if i < 61 else "Complete") for i in range(356)
            ))
            connection.executemany("INSERT INTO workshop_order_items VALUES (?, 'P1')", (
                (i,) for i in range(356)
            ))
            for suffix in ("", ".en"):
                with self.subTest(notebook=suffix or "ko"):
                    notebook = json.loads((workshop.ROOT / f"track1/IQ_Workshop_Track1_KO{suffix}.ipynb").read_bytes())
                    cell = next(cell for cell in notebook["cells"] if "".join(cell["source"]).startswith("sql_q4 = "))
                    query = ast.literal_eval(ast.parse("".join(cell["source"])).body[0].value)
                    self.assertEqual(connection.execute(query).fetchall(), [(1, 356, 17.13, 0.0)])

    @unittest.skipUnless(
        all((workshop.DATA / f"{name}.csv").is_file() for name in workshop.FILES),
        "download original workshop data first",
    )
    def test_original_dataset_results(self):
        result = workshop.analyze()
        self.assertEqual([len(result[f"Q{i}"]) for i in range(1, 6)], [60, 2, 4, 2, 81])
        for campaign in result["Q1"]:
            self.assertEqual(campaign["order_count"], campaign["approved_orders"]
                             + campaign["failed_orders"] + campaign["unknown_orders"])
        q2 = result["Q2"]
        self.assertEqual([row["orders_count"] for row in q2], [1337, 666])
        self.assertGreater(q2[1]["return_rate_pct"], q2[0]["return_rate_pct"])
        self.assertGreater(q2[1]["complaint_rate_pct"], q2[0]["complaint_rate_pct"])
        q3 = {row["promotion_type"]: row for row in result["Q3"]}
        self.assertLess(q3["Percent"]["net_to_gross"], q3["Bundle"]["net_to_gross"])
        self.assertLess(q3["Percent"]["repeat_customer_pct"], q3["Bundle"]["repeat_customer_pct"])
        self.assertAlmostEqual(q3["Percent"]["repeat_customer_pct"], 28.5)
        q4 = result["Q4"]
        self.assertGreater(q4[1]["cancellation_rate_pct"], q4[0]["cancellation_rate_pct"])
        self.assertAlmostEqual(q4[1]["cancellation_rate_pct"], 17.13)
        self.assertGreater(q4[1]["tickets_per_order"], q4[0]["tickets_per_order"])
        self.assertTrue(any(row["return_reason"] is None for row in result["Q5"]))
        self.assertTrue(any(0 < row["repeat_customer_pct"] < 100 for row in result["Q5"]))


if __name__ == "__main__":
    unittest.main()
