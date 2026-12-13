"""Read scenario-specific relationships from the Track 1 GraphModel."""

import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlencode
from uuid import UUID

from tools import azure_demo_auth as auth, live_demo
from track1 import materialize_graph

FABRIC_API = "https://api.fabric.microsoft.com"
ROW_LIMIT = 5

QUERIES = {
    "Q1": (
        "MATCH (c:`Campaign`)<-[:`rel_campaign_attribution_campaign`]"
        "-(a:`CampaignAttribution`)-[:`rel_campaign_attribution_order`]->"
        "(o:`Order`)<-[:`rel_payment_order`]-(p:`Payment`) "
        "RETURN c.campaign_id AS `campaign_id`, c.campaign_name AS `campaign_name`, "
        "o.order_id AS `order_id`, p.status AS `payment_status` LIMIT 5"
    ),
    "Q2": (
        "MATCH (s:`Shipment`)-[:`rel_shipment_order`]->(o:`Order`)"
        "<-[:`rel_return_order`]-(r:`Return`) "
        "RETURN s.shipment_id AS `shipment_id`, s.status AS `shipment_status`, "
        "o.order_id AS `order_id`, r.return_reason AS `return_reason` LIMIT 5"
    ),
    "Q3": (
        "MATCH (p:`Promotion`)<-[:`rel_order_promotion_promotion`]"
        "-(op:`OrderPromotion`)-[:`rel_order_promotion_order`]->"
        "(o:`Order`)-[:`rel_order_customer`]->(c:`Customer`) "
        "RETURN p.promotion_id AS `promotion_id`, p.promotion_type AS `promotion_type`, "
        "o.order_id AS `order_id`, c.customer_id AS `customer_id` LIMIT 5"
    ),
    "Q4": (
        "MATCH (i:`InventorySnapshot`)-[:`rel_inventory_snapshot_product`]->"
        "(p:`Product`)<-[:`rel_order_item_product`]-(item:`OrderItem`)"
        "-[:`rel_order_item_order`]->(o:`Order`) "
        "RETURN i.snapshot_id AS `snapshot_id`, p.product_id AS `product_id`, "
        "o.order_id AS `order_id`, i.on_hand_qty AS `on_hand_qty`, "
        "i.reserved_qty AS `reserved_qty` LIMIT 5"
    ),
    "Q5": (
        "MATCH (c:`Customer`)<-[:`rel_return_customer`]-(r:`Return`)"
        "-[:`rel_return_order`]->(o:`Order`)-[:`rel_order_channel`]->(ch:`Channel`) "
        "RETURN r.return_id AS `return_id`, o.order_id AS `order_id`, "
        "c.customer_tier AS `customer_tier`, ch.channel_name AS `channel_name`, "
        "r.return_reason AS `return_reason` LIMIT 5"
    ),
}

EXPECTED_COLUMNS = {
    "Q1": ("campaign_id", "campaign_name", "order_id", "payment_status"),
    "Q2": ("shipment_id", "shipment_status", "order_id", "return_reason"),
    "Q3": ("promotion_id", "promotion_type", "order_id", "customer_id"),
    "Q4": ("snapshot_id", "product_id", "order_id", "on_hand_qty", "reserved_qty"),
    "Q5": ("return_id", "order_id", "customer_tier", "channel_name", "return_reason"),
}
KEY_COLUMNS = {
    "Q1": ("campaign_id", "order_id"),
    "Q2": ("shipment_id", "order_id"),
    "Q3": ("promotion_id", "order_id", "customer_id"),
    "Q4": ("snapshot_id", "product_id", "order_id"),
    "Q5": ("return_id", "order_id"),
}


@dataclass(frozen=True)
class GraphTarget:
    workspace: str
    lakehouse: str
    ontology: str
    graph: str

    @classmethod
    def from_environment(cls):
        names = (
            "FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID",
            "FABRIC_ONTOLOGY_ID", "FABRIC_GRAPH_MODEL_ID",
        )
        values = {name: os.environ.get(name, "").strip() for name in names}
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise auth.AzureContextError("Set " + ", ".join(missing) + " for GraphModel retrieval.")
        try:
            return cls(*(str(UUID(values[name])) for name in names))
        except ValueError as error:
            raise auth.AzureContextError("Fabric workspace and item IDs must be UUIDs.") from error


def _token(identity):
    if "@" not in identity.account:
        raise auth.AzureContextError("GraphModel retrieval requires a delegated Fabric user login.")
    token = identity.token(resource=FABRIC_API)
    claims = auth.token_claims(token)
    scopes = claims.get("scp")
    if (
        str(claims.get("aud", "")).rstrip("/") != FABRIC_API
        or not isinstance(scopes, str)
        or not ({"Workspace.Read.All", "Workspace.ReadWrite.All", "user_impersonation"} & set(scopes.split()))
    ):
        raise auth.AzureContextError("The Fabric token lacks the GraphModel delegated workspace scope.")
    return token


def _read_definition(url, token):
    response, status, headers = live_demo._json_request(
        url, method="POST", token=token, no_redirect=True, with_metadata=True,
    )
    if status == 200:
        return response
    if status != 202:
        raise live_demo.LiveServiceError(f"Fabric definition request returned HTTP {status}.")
    headers = {key.lower(): value for key, value in headers.items()}
    try:
        operation = str(UUID(headers.get("x-ms-operation-id", "")))
    except (AttributeError, ValueError) as error:
        raise live_demo.LiveServiceError("Fabric did not return a valid definition operation ID.") from error
    retry = headers.get("retry-after", "5")
    delay = min(max(int(retry), 1), 30) if isinstance(retry, str) and retry.isdecimal() else 5
    operation_url = f"{FABRIC_API}/v1/operations/{operation}"
    deadline = time.monotonic() + 120
    while time.monotonic() + delay < deadline:
        time.sleep(delay)
        state = live_demo._json_request(
            operation_url, token=token, no_redirect=True, expected_status=200,
        )
        if not isinstance(state, dict):
            raise live_demo.LiveServiceError("Fabric returned an invalid definition operation state.")
        if state.get("status") == "Succeeded":
            return live_demo._json_request(
                f"{operation_url}/result", token=token, no_redirect=True, expected_status=200,
            )
        if state.get("status") in ("Failed", "Canceled"):
            raise live_demo.LiveServiceError(f"Fabric definition operation {state['status']}.")
        if state.get("status") not in ("NotStarted", "Running"):
            raise live_demo.LiveServiceError("Fabric returned an unknown definition operation state.")
    raise live_demo.LiveServiceError("Fabric definition operation exceeded the demo timeout.")


def verify_target(identity, target):
    """Verify that the GraphModel is the Track 1 projection for the chosen Ontology and Lakehouse."""
    identity = auth.fabric_identity(identity)
    token = _token(identity)
    root = f"{FABRIC_API}/v1/workspaces/{target.workspace}"
    ontology = live_demo._json_request(
        f"{root}/ontologies/{target.ontology}", token=token, no_redirect=True, expected_status=200,
    )
    graph = live_demo._json_request(
        f"{root}/graphModels/{target.graph}", token=token, no_redirect=True, expected_status=200,
    )
    lakehouse = live_demo._json_request(
        f"{root}/lakehouses/{target.lakehouse}", token=token, no_redirect=True, expected_status=200,
    )
    if (
        not isinstance(ontology, dict) or ontology.get("id") != target.ontology
        or ontology.get("workspaceId") != target.workspace
        or ontology.get("type") != "Ontology"
        or not isinstance(ontology.get("displayName"), str) or not ontology["displayName"]
        or not isinstance(graph, dict) or graph.get("id") != target.graph
        or graph.get("workspaceId") != target.workspace or graph.get("type") != "GraphModel"
        or graph.get("displayName")
        != f"{ontology['displayName']}_graph_{target.ontology.replace('-', '')}"
        or not isinstance(lakehouse, dict) or lakehouse.get("id") != target.lakehouse
        or lakehouse.get("workspaceId") != target.workspace or lakehouse.get("type") != "Lakehouse"
        or not isinstance(lakehouse.get("displayName"), str) or not lakehouse["displayName"]
    ):
        raise auth.AzureContextError("The selected GraphModel is not linked to the selected Ontology.")
    ontology_definition = _read_definition(
        f"{root}/ontologies/{target.ontology}/getDefinition", token,
    )
    try:
        materialize_graph._verify_ontology_definition(
            target.workspace, target.ontology, target.lakehouse, lakehouse["displayName"], token,
            definition_response=ontology_definition,
        )
    except (KeyError, TypeError, ValueError, RuntimeError) as error:
        raise live_demo.LiveServiceError("Ontology binding does not match the selected Track 1 Lakehouse.") from error
    response = _read_definition(f"{root}/graphModels/{target.graph}/getDefinition?format=json", token)
    definition = response.get("definition") if isinstance(response, dict) else None
    if not isinstance(definition, dict):
        raise live_demo.LiveServiceError("GraphModel did not return a readable projection.")
    try:
        expected, _ = materialize_graph._build_projection(
            workspace_id=target.workspace, lakehouse_id=target.lakehouse,
            ontology_display_name=ontology["displayName"],
            graph_model_name=graph["displayName"], current_definition=definition,
        )
        matches = materialize_graph._same_projection(
            materialize_graph._decode_parts(definition), expected,
        )
    except (KeyError, TypeError, ValueError, RuntimeError) as error:
        raise live_demo.LiveServiceError("GraphModel projection could not be verified.") from error
    if not matches:
        raise auth.AzureContextError("GraphModel projection does not match the selected Track 1 Lakehouse.")
    return target


def retrieve(identity, target, scenario):
    """Execute only the registered read-only query and retain its verified rows."""
    identity = auth.fabric_identity(identity)
    if scenario not in QUERIES:
        raise ValueError(f"Unknown GraphModel scenario: {scenario}")
    token = _token(identity)
    query = QUERIES[scenario]
    root = f"{FABRIC_API}/v1/workspaces/{target.workspace}/graphModels/{target.graph}/executeQuery"
    deadline = time.monotonic() + 120
    continuation = None
    rows = []
    columns = None
    pages = 0
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or pages >= 30:
            raise live_demo.LiveServiceError("GraphModel query did not finish within the demo timeout.")
        params = {"beta": "true"}
        if continuation:
            params["continuationToken"] = continuation
        response = live_demo._json_request(
            f"{root}?{urlencode(params)}", method="POST", token=token,
            body={"query": query}, no_redirect=True, expected_status=200, timeout=min(130, remaining),
        )
        pages += 1
        if not isinstance(response, dict) or not isinstance(response.get("status"), dict):
            raise live_demo.LiveServiceError("GraphModel returned an invalid query response.")
        status = response["status"].get("code")
        result = response.get("result")
        if status not in ("00000", "02000") or not isinstance(result, dict) or result.get("kind") != "TABLE":
            raise live_demo.LiveServiceError(f"GraphModel query failed with status {status!r}.")
        if response.get("additionalStatuses"):
            raise live_demo.LiveServiceError("GraphModel returned a warning or truncated query result.")
        batch, metadata = result.get("data"), result.get("columns")
        if not isinstance(batch, list) or not isinstance(metadata, list):
            raise live_demo.LiveServiceError("GraphModel did not return a valid result table.")
        continuation = result.get("nextPage")
        if continuation is not None and (not isinstance(continuation, str) or not continuation):
            raise live_demo.LiveServiceError("GraphModel returned an invalid continuation token.")
        if batch:
            names = tuple(item.get("name") for item in metadata if isinstance(item, dict))
            if names != EXPECTED_COLUMNS[scenario] or (columns is not None and names != columns):
                raise live_demo.LiveServiceError("GraphModel returned unexpected result columns.")
            if any(
                not isinstance(row, dict) or set(row) != set(names)
                or any(row.get(key) is None or row.get(key) == "" for key in KEY_COLUMNS[scenario])
                for row in batch
            ):
                raise live_demo.LiveServiceError("GraphModel returned an invalid relationship row.")
            columns = names
            rows.extend(batch)
            if len(rows) > ROW_LIMIT:
                raise live_demo.LiveServiceError("GraphModel returned more rows than the fixed query permits.")
        if not continuation:
            break
        time.sleep(1)
    return {
        "status": "succeeded" if rows and status == "00000" else "no-evidence",
        "scenarioId": scenario,
        "citationId": "graph-1",
        "workspaceId": target.workspace,
        "graphModelId": target.graph,
        "query": query,
        "columns": list(columns or EXPECTED_COLUMNS[scenario]),
        "rows": rows,
        "pages": pages,
        "retrievedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "identity": identity.account,
    }
