import copy
import json
import unittest
from unittest.mock import Mock, patch

from tools import live_demo, metric_contract, run_track4_demo, synthesis_contract
from test_track4_demo import graph_evidence, ontology_evidence, workiq_evidence


class GroundingContractTests(unittest.TestCase):
    def test_sql_schema_values_duplicates_and_counts_are_checked_in_both_paths(self):
        baseline = metric_contract.expected_metrics()["Q1"]
        mutations = [
            [{"wrong": -1}] * len(baseline),
            [{**baseline[0], "approval_rate_pct": 999}, *baseline[1:]],
            [baseline[0]] * len(baseline),
            baseline[:-1],
        ]
        for rows in mutations:
            with self.subTest(rows=len(rows)):
                fabric = {"queryId": "Q1", "status": "succeeded", "rows": rows}
                with patch.object(live_demo, "_fabric_query", return_value=fabric):
                    with self.assertRaises(ValueError):
                        run_track4_demo._read_fixture(Mock(), ("server", "db"), "Q1")
                    result = live_demo.run_separate(
                        "Q1", azure=Mock(), fabric_target=("server", "db"),
                        web={"scenarioId": "Q1", "status": "succeeded", "citations": [{"id": "WEB-Q1-01"}]},
                        model="model", respond=Mock(),
                        ontology_result={"status": "succeeded", "data": ontology_evidence()},
                        graph_result={"status": "succeeded", "data": graph_evidence("Q1")},
                        workiq_result={"status": "succeeded", "data": workiq_evidence("Q1")},
                    )
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(result["synthesisStatus"], "not-run")

    def test_only_exact_metric_rows_and_source_quotations_are_rendered(self):
        evidence = {
            "question": "Q1", "limitations": "Not a causal comparison.",
            "fabric": {"citationId": "sql-Q1", "rows": metric_contract.expected_metrics()["Q1"]},
            "ontology": ontology_evidence(), "graph": graph_evidence("Q1"), "workIQ": workiq_evidence("Q1"),
            "web": {"answer": "Public background only.", "citations": [{"id": "WEB-Q1-01"}]},
        }
        payload = {
            "metricRows": [{"rowIndex": 0, "values": evidence["fabric"]["rows"][0]}],
            "observations": [
                {"citationId": key, "quote": value["text"]}
                for key, value in synthesis_contract.catalog(evidence).items()
            ],
        }
        answer, _ = synthesis_contract.render(json.dumps(payload), evidence)
        self.assertIn("[sql-Q1]", answer)
        self.assertIn("Not a causal comparison.", answer)
        cases = []
        wrong = copy.deepcopy(payload)
        wrong["metricRows"][0]["values"]["approval_rate_pct"] = 999
        cases.append(wrong)
        wrong = copy.deepcopy(payload)
        wrong["observations"][0]["quote"] = "Returns caused cancellation."
        cases.append(wrong)
        cases.append({**payload, "summary": "Approval rate is 999%."})
        for wrong in cases:
            with self.assertRaises(ValueError):
                synthesis_contract.render(json.dumps(wrong), evidence)


if __name__ == "__main__":
    unittest.main()
