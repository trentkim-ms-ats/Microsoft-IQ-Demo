import base64
import copy
import csv
import io
import json
import unittest
from dataclasses import replace
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from tests import test_foundry_knowledge as unified
from tests.test_foundry_workiq import assertion
from tools import fabric_graph, foundry_data_agent as data_agent, foundry_knowledge as knowledge
from tools import live_demo, metric_contract

TARGET, SPEC, mixed_response = unified.TARGET, unified.SPEC, unified.mixed_response

SQL = data_agent.DataAgentTarget("demo-sql", "00000000-0000-0000-0000-000000000011",
                                TARGET.ontology.workspace, "00000000-0000-0000-0000-000000000013", "sql")
GRAPH = replace(SQL, source="demo-graph", agent="00000000-0000-0000-0000-000000000012", kind="graph")
FIVE = replace(TARGET, sql_agent=SQL, graph_agent=GRAPH)


def graph_rows(scenario, count=1):
    return [{
        key: index + 1 if key in {"on_hand_qty", "reserved_qty"} else f"{key}-{index}"
        for key in fabric_graph.EXPECTED_COLUMNS[scenario]
    } for index in range(count)]


def native_reference(target, scenario, rows, *, csv_table=False):
    if csv_table:
        stream = io.StringIO()
        writer = csv.DictWriter(stream, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
        content, mime = stream.getvalue(), "text/csv"
    else:
        content, mime = json.dumps(rows), "application/json"
    return {
        "type": "fabricDataAgent", "id": target.source, "activitySource": 11 if target.kind == "sql" else 12,
        "workspaceId": target.workspace, "dataAgentId": target.agent,
        "sourceData": {"fabricAnswer": "Untrusted narrative, not a result table",
                       "fabricEmbeddedResources": [{"title": scenario, "mimeType": mime, "content": content}]},
    }


def response(scenario="Q1", csv_table=False):
    payload = mixed_response()
    for target, rows in ((SQL, metric_contract.expected_metrics()[scenario]), (GRAPH, graph_rows(scenario))):
        ref = native_reference(target, scenario, rows, csv_table=csv_table)
        payload["activity"].append({"id": ref["activitySource"], "type": "fabricDataAgent",
                                    "knowledgeSourceName": target.source})
        payload["references"].append(ref)
    return payload


class DataAgentKnowledgeTests(unittest.TestCase):
    setUp = unified.UnifiedKnowledgeTests.setUp

    def test_five_sources_use_one_native_kb_request_with_distinct_dataagent_identity(self):
        for csv_table in (False, True):
            with self.subTest(csv_table=csv_table), patch.object(live_demo, "_json_request", return_value=response(csv_table=csv_table)) as request:
                result = knowledge.retrieve(self.identity, FIVE, assertion(), "Q1", SPEC)
            self.assertEqual(set(result), {"fabric", "graph", "ontology", "workIQ", "web"})
            self.assertEqual(len(result["fabric"]["rows"]), 60)
            self.assertEqual(result["fabric"]["dataAgentId"], SQL.agent)
            self.assertEqual(result["graph"]["dataAgentId"], GRAPH.agent)
            self.assertEqual(result["graph"]["queryProvenance"], "data-agent-template-not-execution-trace")
            self.assertEqual(len(request.call_args.kwargs["body"]["knowledgeSourceParams"]), 5)

    def test_same_native_type_cannot_swap_sources_activities_or_identity(self):
        for mutation in ("swap-name", "wrong-agent", "wrong-workspace", "bad-source-name", "wrong-activity"):
            payload = response()
            if mutation == "swap-name":
                payload["activity"][-1]["knowledgeSourceName"] = SQL.source
            elif mutation == "wrong-agent":
                payload["references"][-1]["dataAgentId"] = SQL.agent
            elif mutation == "wrong-workspace":
                payload["references"][-1]["workspaceId"] = "other-workspace"
            elif mutation == "bad-source-name":
                payload["activity"][-1]["knowledgeSourceName"] = []
            else:
                payload["references"][-1]["activitySource"] = 11
            with self.subTest(mutation=mutation), patch.object(live_demo, "_json_request", return_value=payload):
                with self.assertRaises(live_demo.LiveServiceError):
                    knowledge.retrieve(self.identity, FIVE, assertion(), "Q1", SPEC)


class DataAgentTableTests(unittest.TestCase):
    def parse(self, target, scenario, rows, csv_table=False):
        ref = native_reference(target, scenario, rows, csv_table=csv_table)
        return data_agent.parse_response({"references": [ref], "activity": []}, target, scenario, "demo-kb")

    def test_all_sql_tables_require_complete_immutable_metrics(self):
        for scenario, count in zip(("Q1", "Q2", "Q3", "Q4", "Q5"), (60, 2, 4, 2, 81)):
            rows = metric_contract.expected_metrics()[scenario]
            for csv_table in (False, True):
                with self.subTest(scenario=scenario, csv=csv_table):
                    self.assertEqual(len(self.parse(SQL, scenario, rows, csv_table)["rows"]), count)
            for corruption in ("truncated", "duplicate", "wrong-value", "extra-column", "bool", "nan"):
                bad = copy.deepcopy(rows)
                if corruption == "truncated":
                    bad.pop()
                elif corruption == "duplicate":
                    bad[-1] = copy.deepcopy(bad[0])
                elif corruption == "extra-column":
                    bad[0]["invented"] = "x"
                else:
                    numeric = next(key for key, value in bad[0].items() if type(value) in {int, float})
                    bad[0][numeric] = True if corruption == "bool" else float("nan") if corruption == "nan" else -123
                with self.subTest(scenario=scenario, corruption=corruption), self.assertRaises((ValueError, live_demo.LiveServiceError)):
                    self.parse(SQL, scenario, bad)

    def test_graph_tables_are_bounded_typed_and_not_query_execution_traces(self):
        for scenario in ("Q1", "Q2", "Q3", "Q4", "Q5"):
            for csv_table in (False, True):
                with self.subTest(scenario=scenario, csv=csv_table):
                    result = self.parse(GRAPH, scenario, graph_rows(scenario, 5), csv_table)
                    self.assertEqual(len(result["rows"]), 5)
                    self.assertEqual(result["queryProvenance"], "data-agent-template-not-execution-trace")
                    self.assertNotIn("queryId", result)
            for mutation in ("too-many", "duplicate", "object", "float-quantity"):
                if mutation == "float-quantity" and scenario != "Q4":
                    continue
                rows = graph_rows(scenario, 6 if mutation == "too-many" else 2)
                if mutation == "duplicate":
                    rows[-1] = copy.deepcopy(rows[0])
                elif mutation == "object":
                    key = next(key for key in rows[0] if key not in {"on_hand_qty", "reserved_qty"})
                    rows[0][key] = {"nested": "unsafe"}
                elif mutation == "float-quantity":
                    rows[0]["on_hand_qty"] = 1.25
                with self.subTest(scenario=scenario, mutation=mutation), self.assertRaises(live_demo.LiveServiceError):
                    self.parse(GRAPH, scenario, rows)

    def test_no_prose_fixture_or_ambiguous_table_fallback(self):
        for mutation in ("prose", "missing", "duplicate", "malformed"):
            ref = native_reference(SQL, "Q1", metric_contract.expected_metrics()["Q1"])
            resources = ref["sourceData"]["fabricEmbeddedResources"]
            if mutation == "prose":
                resources[0]["mimeType"] = "text/plain"
            elif mutation == "missing":
                ref["sourceData"].pop("fabricEmbeddedResources")
            elif mutation == "duplicate":
                resources.append(copy.deepcopy(resources[0]))
            else:
                resources[0]["content"] = "{"
            with self.subTest(mutation=mutation), self.assertRaises(live_demo.LiveServiceError):
                data_agent.parse_response({"references": [ref], "activity": []}, SQL, "Q1", "demo-kb")

    def test_definitions_read_back_with_json_format_changes_but_not_different_artifacts(self):
        expected = data_agent.definition(SQL, "Workshop")
        reformatted = copy.deepcopy(expected)
        for part in reformatted["parts"]:
            document = json.loads(base64.b64decode(part["payload"]))
            part["payload"] = base64.b64encode(json.dumps(document, indent=4).encode()).decode()
        self.assertTrue(data_agent.matches_definition(reformatted, expected))
        source = next(part for part in reformatted["parts"] if part["path"].endswith("published/lakehouse-workshop/datasource.json"))
        document = json.loads(base64.b64decode(source["payload"]))
        document["artifactId"] = "another-lakehouse"
        source["payload"] = base64.b64encode(json.dumps(document).encode()).decode()
        self.assertFalse(data_agent.matches_definition(reformatted, expected))

    def test_fabric_normalized_source_folders_require_one_paired_source_per_stage(self):
        for target in (SQL, GRAPH):
            expected = data_agent.definition(target, "Workshop")
            normalized = copy.deepcopy(expected)
            for part in normalized["parts"]:
                part["path"] = part["path"].replace("-workshop/", "-Workshop/")
            with self.subTest(kind=target.kind):
                self.assertTrue(data_agent.matches_definition(normalized, expected))
                bad = copy.deepcopy(normalized)
                next(part for part in bad["parts"] if "/published/" in part["path"]
                     and part["path"].endswith("/fewshots.json"))["path"] = "Files/Config/published/other/fewshots.json"
                with self.assertRaises(live_demo.LiveServiceError):
                    data_agent.matches_definition(bad, expected)
                bad = copy.deepcopy(normalized)
                extra = copy.deepcopy(next(part for part in bad["parts"]
                                           if "/published/" in part["path"] and part["path"].endswith("/datasource.json")))
                extra["path"] = "Files/Config/published/other/datasource.json"
                bad["parts"].append(extra)
                with self.assertRaises(live_demo.LiveServiceError):
                    data_agent.matches_definition(bad, expected)

    def test_sql_selection_diagnostic_checks_both_stages_and_parent_selection(self):
        value = data_agent.definition(SQL, "Workshop")
        result = data_agent.sql_selection_diagnostics(value, SQL)
        for stage in ("draft", "published"):
            source = result["stages"][stage][0]
            self.assertEqual(source["selectedExpectedTableCount"], result["expectedTableCount"])
            self.assertEqual(source["missingExpectedTables"], [])
        part = next(p for p in value["parts"] if "/published/" in p["path"] and p["path"].endswith("/datasource.json"))
        body = json.loads(base64.b64decode(part["payload"]))
        body["elements"][0]["is_selected"] = False
        part["payload"] = base64.b64encode(json.dumps(body).encode()).decode()
        result = data_agent.sql_selection_diagnostics(value, SQL)
        self.assertEqual(result["stages"]["published"][0]["selectedExpectedTableCount"], 0)
        self.assertEqual(len(result["stages"]["published"][0]["missingExpectedTables"]), result["expectedTableCount"])
        self.assertEqual(result["stages"]["draft"][0]["selectedExpectedTableCount"], result["expectedTableCount"])

    def test_sql_definition_accepts_metadata_tree_but_rejects_selection_drift(self):
        expected = data_agent.definition(SQL, "Workshop")

        def mutate(value, change):
            part = next(p for p in value["parts"] if "/published/" in p["path"] and p["path"].endswith("/datasource.json"))
            body = json.loads(base64.b64decode(part["payload"]))
            change(body)
            part["payload"] = base64.b64encode(json.dumps(body).encode()).decode()

        normalized = copy.deepcopy(expected)
        def add_metadata(body):
            inactive = copy.deepcopy(body["elements"][0])
            inactive["is_selected"] = False
            inactive["id"] = "metadata-id"
            body["elements"].insert(0, {"type": "schema_grouping", "is_selected": True,
                                       "id": "root-id", "children": [inactive]})
            body["elements"][1]["children"].reverse()
        mutate(normalized, add_metadata)
        self.assertFalse(data_agent.matches_definition(normalized, expected))
        self.assertTrue(data_agent.matches_sql_definition(normalized, expected, SQL))
        changes = (
            lambda b: b["elements"][1]["children"].pop(),
            lambda b: b["elements"][1]["children"].append(copy.deepcopy(b["elements"][1]["children"][0])),
            lambda b: b["elements"][1].update(display_name="other_schema"),
            lambda b: b["elements"][1]["children"][0].update(display_name="private_table"),
            lambda b: b["elements"].append({"type": "lakehouse_files", "is_selected": True}),
            lambda b: b.update(dataSourceInstructions="different"),
        )
        for change in changes:
            bad = copy.deepcopy(normalized)
            mutate(bad, change)
            with self.subTest(change=change):
                self.assertFalse(data_agent.matches_sql_definition(bad, expected, SQL))

    def test_staging_tables_use_bound_source_and_safe_paginated_schema(self):
        source_id = "00000000-0000-0000-0000-000000000022"
        def element(identifier, name, kind, children, selected=False):
            return {"id": identifier, "displayName": name, "type": kind, "hasSubElements": children,
                    "isSelected": selected, "state": "Available"}

        def request(url, **kwargs):
            self.assertTrue(kwargs["no_redirect"])
            if url.endswith("/staging/datasources"):
                return {"value": [{"id": source_id, "type": "FabricItem", "fabricItemType": "Lakehouse", "itemReference": {
                    "referenceType": "ById", "itemId": SQL.artifact, "workspaceId": SQL.workspace,
                }}]}
            params = parse_qs(urlsplit(url).query)
            parent = params.get("rootId", [None])[0]
            nodes = {
                None: [element("schemas", "Schemas", "Schemas", True)],
                "schemas": [element("dbo", "dbo", "Schema", True)],
                "dbo": [element("tables", "Tables", "Tables", True)],
                "tables": [element("orders/+=", "workshop_orders", "Table", False, True)],
            }
            return {"value": nodes[parent]}

        with patch.object(live_demo, "_json_request", side_effect=request) as calls:
            actual_source, result = data_agent.staging_sql_tables("token", SQL)
        self.assertEqual(actual_source, source_id)
        self.assertEqual(result["workshop_orders"], [{"id": "orders/+=", "selected": True, "state": "Available"}])
        self.assertEqual(calls.call_count, 5)
