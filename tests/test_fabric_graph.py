import base64
import json
import os
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from tools import azure_demo_auth as auth, fabric_graph as graph, live_demo
from track1 import materialize_graph

WORKSPACE = "00000000-0000-0000-0000-000000000001"
LAKEHOUSE = "00000000-0000-0000-0000-000000000002"
ONTOLOGY = "00000000-0000-0000-0000-000000000003"
GRAPH = "00000000-0000-0000-0000-000000000004"
OPERATION = "00000000-0000-0000-0000-000000000005"
TARGET = graph.GraphTarget(WORKSPACE, LAKEHOUSE, ONTOLOGY, GRAPH)


def token(**overrides):
    claims = {"aud": graph.FABRIC_API, "scp": "user_impersonation"}
    claims.update(overrides)
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{payload}.signature"


def table(scenario, rows=None, status="00000", next_page=None):
    names = graph.EXPECTED_COLUMNS[scenario]
    return {
        "status": {"code": status},
        "result": {
            "kind": "TABLE",
            "columns": [{"name": name} for name in names] if rows else [],
            "data": rows or [],
            **({"nextPage": next_page} if next_page else {}),
        },
    }


class FabricGraphTests(unittest.TestCase):
    def setUp(self):
        self.identity = Mock(account="azure@example.com")
        self.identity.token.return_value = token()

    def test_gql_uses_separate_fabric_identity_and_reports_the_actual_user(self):
        fabric = Mock(account="fabric@example.test")
        fabric.token.return_value = token()
        rows = [{"campaign_id": "C1", "campaign_name": "Demo", "order_id": "O1", "payment_status": "Paid"}]
        with patch.object(auth, "fabric_identity", return_value=fabric), patch.object(
            live_demo, "_json_request", return_value=table("Q1", rows)
        ) as request:
            result = graph.retrieve(self.identity, TARGET, "Q1")
        self.identity.token.assert_not_called()
        self.assertEqual(request.call_args.kwargs["token"], fabric.token.return_value)
        self.assertEqual(result["identity"], "fabric@example.test")

    def test_target_requires_explicit_fabric_item_ids(self):
        values = {
            "FABRIC_WORKSPACE_ID": WORKSPACE, "FABRIC_LAKEHOUSE_ID": LAKEHOUSE,
            "FABRIC_ONTOLOGY_ID": ONTOLOGY, "FABRIC_GRAPH_MODEL_ID": GRAPH,
        }
        with patch.dict(os.environ, values, clear=True):
            self.assertEqual(graph.GraphTarget.from_environment(), TARGET)
            with patch.dict(os.environ, {"FABRIC_GRAPH_MODEL_ID": "not-a-uuid"}):
                with self.assertRaisesRegex(auth.AzureContextError, "UUID"):
                    graph.GraphTarget.from_environment()

    def test_preflight_validates_ontology_and_graph_projection(self):
        ontology = {"id": ONTOLOGY, "type": "Ontology", "workspaceId": WORKSPACE, "displayName": "Shop"}
        graph_item = {
            "id": GRAPH, "type": "GraphModel", "workspaceId": WORKSPACE,
            "displayName": f"Shop_graph_{ONTOLOGY.replace('-', '')}",
        }
        lakehouse = {"id": LAKEHOUSE, "type": "Lakehouse", "workspaceId": WORKSPACE, "displayName": "Lake"}
        definition, _ = materialize_graph._build_projection(
            workspace_id=WORKSPACE, lakehouse_id=LAKEHOUSE,
            ontology_display_name="Shop", graph_model_name=graph_item["displayName"],
            current_definition={"parts": []},
        )
        with (
            patch.object(live_demo, "_json_request", side_effect=[ontology, graph_item, lakehouse]),
            patch.object(graph, "_read_definition", side_effect=[{"definition": {}}, {"definition": definition}]),
            patch.object(materialize_graph, "_verify_ontology_definition") as verify_ontology,
        ):
            self.assertEqual(graph.verify_target(self.identity, TARGET), TARGET)
            self.assertEqual(verify_ontology.call_args.kwargs["definition_response"], {"definition": {}})
        graph_item["displayName"] = "unrelated"
        with patch.object(live_demo, "_json_request", side_effect=[ontology, graph_item, lakehouse]):
            with self.assertRaisesRegex(auth.AzureContextError, "not linked"):
                graph.verify_target(self.identity, TARGET)
        graph_item["displayName"] = f"Shop_graph_{ONTOLOGY.replace('-', '')}"
        with (
            patch.object(live_demo, "_json_request", side_effect=[ontology, graph_item, lakehouse]),
            patch.object(graph, "_read_definition", side_effect=[{"definition": {}}, {"definition": {"parts": []}}]),
            patch.object(materialize_graph, "_verify_ontology_definition"),
        ):
            with self.assertRaisesRegex(auth.AzureContextError, "projection does not match"):
                graph.verify_target(self.identity, TARGET)

    def test_long_running_definition_uses_canonical_fabric_operation_host(self):
        with (
            patch.object(live_demo, "_json_request", side_effect=[
                (None, 202, {
                    "x-ms-operation-id": OPERATION,
                    "Location": "https://untrusted.example/receive-token", "Retry-After": "1",
                }),
                {"status": "Succeeded"},
                {"definition": {"parts": []}},
            ]) as request,
            patch.object(graph.time, "sleep"),
        ):
            result = graph._read_definition("https://api.fabric.microsoft.com/v1/item/getDefinition", "token")
        self.assertEqual(result, {"definition": {"parts": []}})
        self.assertEqual(request.call_args_list[1].args[0], f"{graph.FABRIC_API}/v1/operations/{OPERATION}")
        self.assertEqual(request.call_args_list[2].args[0], f"{graph.FABRIC_API}/v1/operations/{OPERATION}/result")
        self.assertTrue(all(call.kwargs["no_redirect"] for call in request.call_args_list))

    def test_fixed_query_and_continuation_are_source_bound(self):
        row = dict(zip(graph.EXPECTED_COLUMNS["Q1"], ("campaign", "name", "order", "AUTHORIZED")))
        with (
            patch.object(live_demo, "_json_request", side_effect=[
                table("Q1", status="02000", next_page="opaque/+=="),
                table("Q1", rows=[row]),
            ]) as request,
            patch.object(graph.time, "sleep"),
        ):
            result = graph.retrieve(self.identity, TARGET, "Q1")
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["rows"], [row])
        self.assertEqual(result["citationId"], "graph-1")
        self.assertEqual(result["pages"], 2)
        self.assertEqual(parse_qs(urlsplit(request.call_args.args[0]).query)["continuationToken"], ["opaque/+=="])
        self.assertTrue(all(call.kwargs["body"] == {"query": graph.QUERIES["Q1"]} for call in request.call_args_list))
        self.assertTrue(all(call.kwargs["no_redirect"] and call.kwargs["expected_status"] == 200
                            for call in request.call_args_list))
        with self.assertRaisesRegex(ValueError, "Unknown"):
            graph.retrieve(self.identity, TARGET, "DELETE FROM graph")

    def test_query_errors_warnings_and_invalid_rows_never_succeed(self):
        row = dict(zip(graph.EXPECTED_COLUMNS["Q1"], ("campaign", "name", "order", "AUTHORIZED")))
        warning = table("Q1", rows=[row])
        warning["additionalStatuses"] = [{"code": "01000"}]
        bad_column = table("Q1", rows=[row])
        bad_column["result"]["columns"][0]["name"] = "other"
        no_key = table("Q1", rows=[{**row, "order_id": None}])
        failed = table("Q1", status="42000")
        for response in (warning, bad_column, no_key, failed):
            with self.subTest(response=response), patch.object(live_demo, "_json_request", return_value=response):
                with self.assertRaises(live_demo.LiveServiceError):
                    graph.retrieve(self.identity, TARGET, "Q1")
        with patch.object(live_demo, "_json_request", return_value=table("Q1", status="02000")):
            self.assertEqual(graph.retrieve(self.identity, TARGET, "Q1")["status"], "no-evidence")

    def test_return_example_includes_nullable_return_reason(self):
        row = {
            "return_id": "return", "order_id": "order", "customer_tier": "Gold",
            "channel_name": "Mobile", "return_reason": None,
        }
        with patch.object(live_demo, "_json_request", return_value=table("Q5", rows=[row])):
            result = graph.retrieve(self.identity, TARGET, "Q5")
        self.assertIn("return_reason", result["columns"])
        self.assertIsNone(result["rows"][0]["return_reason"])

    def test_graph_requires_fabric_delegated_token(self):
        for claims in ({"aud": "https://other.invalid"}, {"scp": ""}, {"scp": "Other.Scope"}):
            with self.subTest(claims=claims):
                self.identity.token.return_value = token(**claims)
                with self.assertRaises(auth.AzureContextError):
                    graph.retrieve(self.identity, TARGET, "Q1")
        self.identity.account = "00000000-0000-0000-0000-000000000006"
        with self.assertRaisesRegex(auth.AzureContextError, "delegated"):
            graph.retrieve(self.identity, TARGET, "Q1")


if __name__ == "__main__":
    unittest.main()
