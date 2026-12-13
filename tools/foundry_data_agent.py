"""Native Fabric Data Agent knowledge sources for Track 4 SQL and GQL."""

import base64
import csv
import io
import json
import math
from dataclasses import dataclass
from urllib.parse import urlencode
from uuid import NAMESPACE_URL, uuid5

from tools import azure_demo_auth as auth, fabric_graph, live_demo, metric_contract

SCHEMA_ROOT = "https://developer.microsoft.com/json-schemas/fabric/item/dataAgent/definition"


@dataclass(frozen=True)
class DataAgentTarget:
    source: str
    agent: str
    workspace: str
    artifact: str
    kind: str

    def knowledge_source(self):
        return {
            "name": self.source, "kind": "fabricDataAgent",
            "fabricDataAgentParameters": {"workspaceId": self.workspace, "dataAgentId": self.agent},
        }


def definition(target, display_name):
    """Build both published and draft definitions, with queries but no fixture answers."""
    if target.kind not in {"sql", "graph"} or not isinstance(display_name, str) or not display_name:
        raise ValueError("A named SQL or Graph data source is required.")
    statements = live_demo._fabric_statements() if target.kind == "sql" else fabric_graph.QUERIES
    instructions = (
        "Retrieve existing workshop data only. Never create, change or delete data. "
        "Use the scenario's example query without changing metric definitions. "
        "Return the entire result table as an embedded text/csv or application/json resource "
        "with original column names and values; never round, summarize or truncate the table. "
        "For CSV, represent SQL NULL as an empty cell only in nullable columns. "
        "Do not invent rows when a query fails. "
        + ("SQL is the numerical metric authority." if target.kind == "sql" else
           "GQL rows are relationship examples only, not aggregate metrics; return at most five rows.")
    )
    source = {
        "$schema": f"{SCHEMA_ROOT}/dataSource/1.0.0/schema.json",
        "artifactId": target.artifact, "workspaceId": target.workspace,
        "displayName": display_name, "type": "lakehouse" if target.kind == "sql" else "graph",
        "dataSourceInstructions": instructions,
        "userDescription": f"Workshop {target.kind} evidence for Q1 through Q5.",
    }
    if target.kind == "sql":
        from track1.workshop import FILES

        source["elements"] = [{
            "display_name": "dbo", "type": "lakehouse_tables.schema", "is_selected": True,
            "children": [
                {"display_name": f"workshop_{table}", "type": "lakehouse_tables.table", "is_selected": True}
                for table in FILES
            ],
        }]
    examples = {
        "$schema": f"{SCHEMA_ROOT}/fewShots/1.0.0/schema.json",
        "fewShots": [
            {"id": str(uuid5(NAMESPACE_URL, f"iq-demo/{target.kind}/{scenario}")),
             "question": f"{scenario}: " + live_demo._scenario(scenario)["question"], "query": query}
            for scenario, query in statements.items()
        ],
    }
    stage = {"$schema": f"{SCHEMA_ROOT}/stageConfiguration/1.0.0/schema.json", "aiInstructions": instructions}
    documents = {
        "Files/Config/data_agent.json": {"$schema": f"{SCHEMA_ROOT}/dataAgent/2.1.0/schema.json"},
        "Files/Config/publish_info.json": {
            "$schema": f"{SCHEMA_ROOT}/publishInfo/1.0.0/schema.json",
            "description": f"Published workshop {target.kind} evidence for Track 4.",
        },
    }
    for name in ("draft", "published"):
        root = f"Files/Config/{name}"
        documents[f"{root}/stage_config.json"] = stage
        folder = "lakehouse-workshop" if target.kind == "sql" else "graph-workshop"
        documents[f"{root}/{folder}/datasource.json"] = source
        documents[f"{root}/{folder}/fewshots.json"] = examples
    return {"parts": [
        {"path": path, "payloadType": "InlineBase64",
         "payload": base64.b64encode(json.dumps(body, ensure_ascii=False).encode()).decode()}
        for path, body in documents.items()
    ]}


def _definition_documents(value):
    if not isinstance(value, dict) or not isinstance(value.get("parts"), list):
        raise live_demo.LiveServiceError("Invalid Data Agent definition.")
    result, folders, seen = {}, {}, set()
    for part in value["parts"]:
        if not isinstance(part, dict) or not isinstance(part.get("path"), str) or part["path"] in seen:
            raise live_demo.LiveServiceError("Invalid or duplicate Data Agent definition part.")
        seen.add(part["path"])
        if part["path"] == ".platform":
            continue
        path = part["path"]
        segments = path.split("/")
        if (
            len(segments) == 5 and segments[:2] == ["Files", "Config"]
            and segments[2] in {"draft", "published"}
            and segments[4] in {"datasource.json", "fewshots.json"}
        ):
            # Fabric renames source folders; each stage must still contain one paired source.
            if folders.setdefault(segments[2], segments[3]) != segments[3]:
                raise live_demo.LiveServiceError("Data Agent stage contains different or additional source folders.")
            path = "/".join([*segments[:3], "<source>", segments[4]])
        if path in result:
            raise live_demo.LiveServiceError("Duplicate logical Data Agent definition part.")
        try:
            if part.get("payloadType") != "InlineBase64":
                raise ValueError("Unsupported payload")
            result[path] = json.loads(base64.b64decode(part["payload"], validate=True))
        except (KeyError, ValueError, TypeError, UnicodeError) as error:
            raise live_demo.LiveServiceError("Data Agent definition could not be decoded.") from error
    return result


def matches_definition(actual, expected):
    from tools.provision_foundry_iq import _definition_subset

    current, wanted = _definition_documents(actual), _definition_documents(expected)
    return current.keys() == wanted.keys() and all(_definition_subset(current[key], value) for key, value in wanted.items())


def sql_selection_diagnostics(value, target):
    """Summarize exported source selections without retaining source contents."""
    from track1.workshop import FILES

    if target.kind != "sql" or not isinstance(value, dict) or not isinstance(value.get("parts"), list):
        raise live_demo.LiveServiceError("Invalid SQL Data Agent definition.")
    expected_tables = {f"workshop_{name}" for name in FILES}
    stages = {"draft": [], "published": []}
    seen = set()
    for part in value["parts"]:
        if not isinstance(part, dict) or not isinstance(part.get("path"), str) or part["path"] in seen:
            raise live_demo.LiveServiceError("Invalid or duplicate Data Agent definition part.")
        path = part["path"]
        seen.add(path)
        segments = path.split("/")
        if not (len(segments) == 5 and segments[:2] == ["Files", "Config"]
                and segments[2] in stages and segments[4] == "datasource.json"):
            continue
        try:
            if part.get("payloadType") != "InlineBase64":
                raise ValueError("Unsupported payload")
            source = json.loads(base64.b64decode(part["payload"], validate=True))
            if not isinstance(source, dict) or not isinstance(source.get("elements", []), list):
                raise ValueError("Invalid source elements")
        except (KeyError, ValueError, TypeError, UnicodeError) as error:
            raise live_demo.LiveServiceError("Data Agent source could not be decoded.") from error
        selected, seen_tables, selected_tables = set(), [], []
        counts = {"schema": 0, "table": 0, "column": 0, "other": 0, "missingId": 0}
        unexpected_active = 0
        wrong_schema = 0
        active_other_types = set()
        profiles = {}
        fields = set()

        def walk(elements, parents_selected=True, schema=None):
            nonlocal unexpected_active, wrong_schema
            for element in elements:
                if not isinstance(element, dict) or not isinstance(element.get("children", []), list):
                    raise live_demo.LiveServiceError("Invalid Data Agent source element.")
                if not isinstance(element.get("type"), str):
                    raise live_demo.LiveServiceError("Data Agent source element type is missing or invalid.")
                fields.update(set(element) & {"id", "display_name", "type", "is_selected", "children",
                                              "data_type", "description", "index_state"})
                kind = {"lakehouse_tables.schema": "schema", "lakehouse_tables.table": "table",
                        "lakehouse_tables.column": "column"}.get(element.get("type"), "other")
                element_schema = element.get("display_name") if kind == "schema" else schema
                counts[kind] += 1
                counts["missingId"] += not bool(element.get("id"))
                active = parents_selected and element.get("is_selected") is True
                profile = f"{kind}:{'active' if active else 'inactive'}:{'id' if element.get('id') else 'no-id'}"
                profiles[profile] = profiles.get(profile, 0) + 1
                if active and kind == "other" and element.get("type") not in {"lakehouse_tables", "schema_grouping"}:
                    unexpected_active += 1
                    value_type = element.get("type")
                    active_other_types.add(
                        value_type if value_type in {"lakehouse_files", "lakehouse_files.directory",
                                                     "warehouse_tables", "semantic_model", "kusto"}
                        else "missing" if value_type is None else "unrecognized"
                    )
                if kind == "table":
                    name = element.get("display_name")
                    if not isinstance(name, str):
                        raise live_demo.LiveServiceError("Invalid Data Agent table name.")
                    seen_tables.append(name)
                    if active:
                        selected.add(name)
                        selected_tables.append(name)
                        if element_schema != "dbo":
                            wrong_schema += 1
                walk(element.get("children", []), active, element_schema)

        walk(source.get("elements", []))
        stages[segments[2]].append({
            "artifactMatches": source.get("artifactId") == target.artifact,
            "workspaceMatches": source.get("workspaceId") == target.workspace,
            "typeMatches": source.get("type") == "lakehouse",
            "elementCounts": counts, "elementProfiles": profiles, "elementFields": sorted(fields),
            "selectedExpectedTableCount": len(selected & expected_tables),
            "missingExpectedTables": sorted(expected_tables - selected),
            "unexpectedSelectedTableCount": len(selected - expected_tables),
            "selectedTableCount": len(selected_tables), "selectedOutsideDboCount": wrong_schema,
            "unexpectedActiveElementCount": unexpected_active, "activeOtherTypes": sorted(active_other_types),
            "duplicateTableCount": len(seen_tables) - len(set(seen_tables)),
        })
    return {"stages": stages, "expectedTableCount": len(expected_tables),
            "publishInfoPresent": "Files/Config/publish_info.json" in seen}


def definition_comparison(actual, expected):
    """Report only fixed document categories and matching flags, never document values."""
    from tools.provision_foundry_iq import _definition_subset

    current, wanted = _definition_documents(actual), _definition_documents(expected)
    comparisons = {}
    for path, expected_document in wanted.items():
        actual_document = current.get(path)
        name = path.removeprefix("Files/Config/").replace("<source>/", "")
        comparisons[name] = _definition_subset(actual_document, expected_document)
        if path.endswith("/datasource.json") and isinstance(expected_document, dict):
            without_elements = {key: value for key, value in expected_document.items() if key != "elements"}
            comparisons[name + ":without-elements"] = _definition_subset(actual_document, without_elements)
    return {"expectedPartsMatch": comparisons, "extraPartCount": len(current.keys() - wanted.keys())}


def staging_sql_tables(token, target):
    """Read the SQL staging schema; retain identifiers only in memory."""
    from track1.workshop import FILES

    if target.kind != "sql":
        raise ValueError("A SQL Data Agent is required.")
    root = f"{fabric_graph.FABRIC_API}/v1/workspaces/{target.workspace}/dataAgents/{target.agent}/staging/datasources"

    def pages(url, parameters=None):
        rows, continuation, seen = [], None, set()
        for _ in range(20):
            query = dict(parameters or {})
            if continuation:
                query["continuationToken"] = continuation
            payload = live_demo._json_request(
                url + ("?" + urlencode(query) if query else ""), token=token, no_redirect=True, expected_status=200,
            )
            if not isinstance(payload, dict) or not isinstance(payload.get("value"), list):
                raise live_demo.LiveServiceError("Invalid Data Agent staging collection.")
            rows.extend(payload["value"])
            if len(rows) > 1000:
                raise live_demo.LiveServiceError("Data Agent staging collection exceeds the safe limit.")
            continuation = payload.get("continuationToken")
            if not continuation:
                return rows
            if not isinstance(continuation, str) or len(continuation) > 4096 or continuation in seen:
                raise live_demo.LiveServiceError("Invalid Data Agent staging continuation.")
            seen.add(continuation)
        raise live_demo.LiveServiceError("Data Agent staging pagination exceeds the safe limit.")

    sources = pages(root)
    if len(sources) != 1 or not isinstance(sources[0], dict):
        raise live_demo.LiveServiceError("SQL Data Agent must have exactly one staging source.")
    source = sources[0]
    reference = source.get("itemReference") if source.get("type") == "FabricItem" else source.get("lakehouseReference")
    if (source.get("type") not in {"FabricItem", "LakehouseTables"} or not isinstance(reference, dict)
            or reference.get("referenceType") != "ById" or reference.get("itemId") != target.artifact
            or reference.get("workspaceId") != target.workspace
            or (source.get("type") == "FabricItem" and source.get("fabricItemType") != "Lakehouse")):
        raise live_demo.LiveServiceError("Staging SQL source does not match the reviewed Lakehouse.")
    from uuid import UUID
    try:
        source_id = str(UUID(source.get("id", "")))
    except (ValueError, TypeError, AttributeError) as error:
        raise live_demo.LiveServiceError("Invalid staging datasource identity.") from error
    url = f"{root}/{source_id}/elements"
    expected = {f"workshop_{name}" for name in FILES}
    tables, seen = {}, set()
    queue = [(None, None, 0)]
    while queue:
        parent, schema, depth = queue.pop(0)
        if depth > 5 or len(seen) > 500:
            raise live_demo.LiveServiceError("Data Agent staging schema exceeds the safe traversal limit.")
        for item in pages(url, {"rootId": parent} if parent is not None else None):
            if not isinstance(item, dict):
                raise live_demo.LiveServiceError("Invalid Data Agent staging element.")
            identifier, kind = item.get("id"), item.get("type")
            if (not isinstance(identifier, str) or not identifier or len(identifier) > 2048
                    or identifier in seen or not isinstance(kind, str)
                    or type(item.get("isSelected")) is not bool or type(item.get("hasSubElements")) is not bool):
                raise live_demo.LiveServiceError("Invalid or duplicate Data Agent staging element.")
            seen.add(identifier)
            if len(seen) > 500:
                raise live_demo.LiveServiceError("Data Agent staging schema exceeds the safe traversal limit.")
            current_schema = item.get("displayName") if kind == "Schema" else schema
            if kind == "Table" and current_schema == "dbo" and item.get("displayName") in expected:
                name = item["displayName"]
                tables.setdefault(name, []).append(
                    {"id": identifier, "selected": item["isSelected"], "state": item.get("state")}
                )
            if item["hasSubElements"] and kind in {"Root", "Schemas", "Schema", "Tables"}:
                queue.append((identifier, current_schema, depth + 1))
    return source_id, tables


def matches_sql_definition(actual, expected, target):
    """Compare selected tables semantically while retaining all other definition checks."""
    from tools.provision_foundry_iq import _definition_subset

    current, wanted = _definition_documents(actual), _definition_documents(expected)
    if current.keys() != wanted.keys():
        return False
    for path, document in wanted.items():
        if path.endswith("/datasource.json") and isinstance(document, dict):
            document = {key: value for key, value in document.items() if key != "elements"}
        if not _definition_subset(current[path], document):
            return False
    summary = sql_selection_diagnostics(actual, target)
    for sources in summary["stages"].values():
        if len(sources) != 1:
            return False
        source = sources[0]
        if (not source["artifactMatches"] or not source["workspaceMatches"] or not source["typeMatches"]
                or source["missingExpectedTables"] or source["unexpectedSelectedTableCount"]
                or source["selectedOutsideDboCount"] or source["unexpectedActiveElementCount"]
                or source["selectedTableCount"] != summary["expectedTableCount"]):
            return False
    return True


def verify_target(identity, target):
    fabric = auth.ontology_identity(identity)
    token = fabric.token(resource=fabric_graph.FABRIC_API)
    root = f"{fabric_graph.FABRIC_API}/v1/workspaces/{target.workspace}"
    item = live_demo._json_request(
        f"{root}/dataAgents/{target.agent}", token=token, no_redirect=True, expected_status=200,
    )
    if (
        not isinstance(item, dict) or item.get("id") != target.agent
        or item.get("workspaceId") != target.workspace or item.get("type") != "DataAgent"
    ):
        raise auth.AzureContextError("Fabric did not confirm the selected Data Agent.")
    payload = fabric_graph._read_definition(f"{root}/dataAgents/{target.agent}/getDefinition", token)
    definition_value = payload.get("definition") if isinstance(payload, dict) else None
    parts = definition_value.get("parts") if isinstance(definition_value, dict) else None
    if not isinstance(parts, list):
        raise live_demo.LiveServiceError("Fabric returned an invalid Data Agent definition collection.")
    published = []
    for part in parts:
        if not isinstance(part, dict) or not isinstance(part.get("path"), str):
            raise live_demo.LiveServiceError("Fabric returned an invalid Data Agent definition.")
        if part["path"].startswith("Files/Config/published/") and part["path"].endswith("/datasource.json"):
            try:
                if part.get("payloadType") != "InlineBase64":
                    raise ValueError("Unsupported payload")
                published.append(json.loads(base64.b64decode(part["payload"], validate=True)))
            except (KeyError, ValueError, TypeError, UnicodeError) as error:
                raise live_demo.LiveServiceError("Data Agent published source could not be decoded.") from error
    expected_type = "lakehouse" if target.kind == "sql" else "graph"
    if (
        len(published) != 1 or not isinstance(published[0], dict)
        or published[0].get("artifactId") != target.artifact
        or published[0].get("workspaceId") != target.workspace
        or published[0].get("type") != expected_type
    ):
        raise auth.AzureContextError("Data Agent must publish only the selected Lakehouse or GraphModel.")
    expected = definition(target, published[0].get("displayName"))
    matches = matches_sql_definition if target.kind == "sql" else None
    if not (matches(definition_value, expected, target) if matches else matches_definition(definition_value, expected)):
        raise auth.AzureContextError("Data Agent examples or instructions differ from the reviewed definition.")
    return target


def _table(resources, columns, numeric, nullable=()):
    candidates = []
    for resource in resources:
        if not isinstance(resource, dict):
            raise live_demo.LiveServiceError("Data Agent returned an invalid embedded resource.")
        mime, content = resource.get("mimeType"), resource.get("content")
        if mime not in {"application/json", "text/csv"}:
            continue
        if not isinstance(content, str):
            raise live_demo.LiveServiceError("Data Agent table content must be text.")
        try:
            if mime == "application/json":
                rows = json.loads(content)
                if not isinstance(rows, list) or not rows or any(
                    not isinstance(row, dict) or set(row) != set(columns) for row in rows
                ):
                    raise ValueError("Unexpected JSON result columns")
            else:
                reader = csv.DictReader(io.StringIO(content), strict=True)
                if not reader.fieldnames or len(set(reader.fieldnames)) != len(columns) or set(reader.fieldnames) != set(columns):
                    raise ValueError("Unexpected CSV result columns")
                rows = list(reader)
                if not rows or any(set(row) != set(columns) or any(value is None for value in row.values()) for row in rows):
                    raise ValueError("Missing CSV values")
                for row in rows:
                    for column, kind in numeric.items():
                        row[column] = int(row[column]) if kind is int else float(row[column])
                    for column in nullable:
                        if row[column] == "":
                            row[column] = None
            if any(
                isinstance(row[column], bool) or not isinstance(row[column], (int, float))
                or not math.isfinite(row[column])
                for row in rows for column in numeric
            ):
                raise ValueError("Invalid numeric table value")
            candidates.append(rows)
        except (ValueError, TypeError, csv.Error) as error:
            raise live_demo.LiveServiceError("Data Agent did not supply the complete, unmodified scenario table.") from error
    if len(candidates) != 1:
        raise live_demo.LiveServiceError("Data Agent must supply exactly one structured scenario table, not answer prose.")
    return candidates[0]


def parse_response(response, target, scenario, knowledge_base):
    """Validate native references; never reconstruct tables from model-written prose."""
    references = response["references"]
    if len(references) != 1:
        raise live_demo.LiveServiceError("A scenario requires one unambiguous Data Agent table reference.")
    ref = references[0]
    data = ref.get("sourceData")
    if (
        ref.get("workspaceId") != target.workspace or ref.get("dataAgentId") != target.agent
        or not isinstance(data, dict) or not isinstance(data.get("fabricEmbeddedResources"), list)
    ):
        raise live_demo.LiveServiceError("Data Agent reference is missing native source identity or embedded resources.")
    if target.kind == "sql":
        expected_rows = metric_contract.expected_metrics()[scenario]
        expected = expected_rows[0]
        numeric = {key: type(value) for key, value in expected.items() if type(value) in {int, float}}
        nullable = {key for key in expected if any(row[key] is None for row in expected_rows)}
        rows = _table(data["fabricEmbeddedResources"], tuple(expected), numeric, nullable)
        result = metric_contract.validate(scenario, {"status": "succeeded", "queryId": scenario, "rows": rows})
        result["citationId"] = f"sql-{scenario}"
    else:
        columns = fabric_graph.EXPECTED_COLUMNS[scenario]
        rows = _table(data["fabricEmbeddedResources"], columns,
                      {"on_hand_qty": int, "reserved_qty": int} if scenario == "Q4" else {})
        numeric = {"on_hand_qty", "reserved_qty"} if scenario == "Q4" else set()
        if len(rows) > fabric_graph.ROW_LIMIT or any(
            not isinstance(row[key], str) or not row[key].strip()
            for row in rows for key in columns if key not in numeric
        ) or any(type(row[key]) is not int for row in rows for key in numeric):
            raise live_demo.LiveServiceError("Data Agent returned invalid or excessive relationship examples.")
        keys = [tuple(row[key] for key in fabric_graph.KEY_COLUMNS[scenario]) for row in rows]
        if len(set(keys)) != len(keys):
            raise live_demo.LiveServiceError("Data Agent returned duplicate relationship examples.")
        result = {
            "status": "succeeded", "scenarioId": scenario, "citationId": "graph-1",
            "graphModelId": target.artifact, "columns": list(columns), "rows": rows,
        }
    return result | {
        "workspaceId": target.workspace, "dataAgentId": target.agent,
        "knowledgeBase": knowledge_base, "knowledgeSource": target.source,
        "retrievalMode": "native-knowledge-base-data-agent",
        "referenceId": ref["id"], "activitySource": ref["activitySource"],
        "activity": response["activity"], "sourceData": data,
        "queryTemplate": (live_demo._fabric_statements() if target.kind == "sql" else fabric_graph.QUERIES)[scenario],
        "queryProvenance": "data-agent-template-not-execution-trace",
    }
