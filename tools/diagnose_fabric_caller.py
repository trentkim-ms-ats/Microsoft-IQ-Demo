"""Read pinned callers' Fabric access metadata without querying or changing data."""

import hashlib
import json
import os
import re
from urllib.parse import urlencode
from uuid import UUID

from tools import azure_demo_auth as auth, fabric_graph, foundry_agent, foundry_data_agent, foundry_knowledge, live_demo
from tools import provision_fabric_query_access, run_track4_demo
from track1.workshop import FILES


def _collection(payload, key):
    if (
        not isinstance(payload, dict) or not isinstance(payload.get(key), list)
        or any(payload.get(name) for name in ("continuationToken", "continuationUri", "nextLink", "@odata.nextLink"))
        or any(not isinstance(item, dict) for item in payload[key])
    ):
        raise live_demo.LiveServiceError("Access metadata was invalid or partial; effective access is unconfirmed.")
    return payload[key]


def _permissions(values):
    if not isinstance(values, list) or any(
        not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,60}", value) for value in values
    ):
        raise live_demo.LiveServiceError("Access metadata returned invalid permission names.")
    return sorted(set(values))


def _item_access(payload, users):
    rows = _collection(payload, "accessDetails")
    result = {label: [] for label in users}
    for row in rows:
        principal, details = row.get("principal"), row.get("itemAccessDetails")
        if not isinstance(principal, dict) or not isinstance(details, dict):
            raise live_demo.LiveServiceError("Item access metadata returned an invalid principal or permission entry.")
        for label, user in users.items():
            if principal.get("id") == user and principal.get("type") == "User":
                result[label].append({
                    "permissions": _permissions(details.get("permissions")),
                    "additionalPermissions": _permissions(details.get("additionalPermissions", [])),
                })
    return {
        "callers": result,
        "otherPrincipalCount": sum(row["principal"].get("id") not in users.values() for row in rows),
        "limitation": "Listed direct entries do not prove complete group inheritance or SQL DENY/RLS/CLS.",
    }


def _roles(payload, users):
    result = []
    for role in _collection(payload, "value"):
        members, rules = role.get("members"), role.get("decisionRules")
        if not isinstance(members, dict) or not isinstance(rules, list) or any(
            not isinstance(rule, dict) for rule in rules
        ):
            raise live_demo.LiveServiceError("OneLake returned invalid role members or rules.")
        direct, inherited = members.get("microsoftEntraMembers", []), members.get("fabricItemMembers", [])
        if not isinstance(direct, list) or not isinstance(inherited, list) or any(
            not isinstance(item, dict) for item in [*direct, *inherited]
        ):
            raise live_demo.LiveServiceError("OneLake returned invalid membership metadata.")
        constraints = [rule.get("constraints", {}) for rule in rules]
        if any(not isinstance(value, dict) for value in constraints):
            raise live_demo.LiveServiceError("OneLake returned invalid constraints.")
        result.append({
            "roleKind": "DefaultReader" if role.get("name") == "DefaultReader" else "other",
            "directCallerMembership": {
                label: any(item.get("objectId") == user for item in direct) for label, user in users.items()
            },
            "inheritedItemAccess": [_permissions(item.get("itemAccess", [])) for item in inherited],
            "ruleCount": len(rules),
            "rowConstraintsPresent": any(bool(value.get("rows")) for value in constraints),
            "columnConstraintsPresent": any(bool(value.get("columns")) for value in constraints),
        })
    return {
        "roles": result,
        "limitation": "Role definitions alone do not establish group membership or the SQL endpoint's access mode.",
    }


def _principal_access(payload):
    tables = {f"workshop_{name}": [] for name in FILES}
    other = 0
    for item in _collection(payload, "value"):
        path, access = item.get("path"), item.get("access")
        if not isinstance(path, str) or not isinstance(access, list):
            raise live_demo.LiveServiceError("OneLake returned invalid effective access.")
        name = path.rstrip("/").rsplit("/", 1)[-1]
        if name not in tables:
            other += 1
            continue
        if item.get("effect") != "Permit" or any(value != "Read" for value in access):
            raise live_demo.LiveServiceError("OneLake returned unsupported effective access semantics.")
        if "columns" in item and not isinstance(item["columns"], list):
            raise live_demo.LiveServiceError("OneLake returned invalid column constraints.")
        tables[name].append({
            "read": "Read" in access, "rowFilterPresent": "rows" in item,
            "columnFilterPresent": "columns" in item,
        })
    return {
        "tables": tables, "otherPathCount": other,
        "limitation": "OneLake security metadata is not SQL execution or proof of the SQL endpoint's access mode.",
    }


def _public_principal_access(payload):
    tables = {f"workshop_{name}": [] for name in FILES}
    other = 0
    for item in _collection(payload, "value"):
        path, access, effect = item.get("path"), item.get("access"), item.get("effect")
        if (item.get("type") != "ExpandedTable" or not isinstance(path, str)
                or not isinstance(access, list) or any(value != "Read" for value in access)
                or effect not in {"Permit", "Deny"}):
            raise live_demo.LiveServiceError("Public OneLake access response has unsupported semantics.")
        name = path.rstrip("/").rsplit("/", 1)[-1]
        if name not in tables:
            other += 1
            continue
        columns = item.get("columnConstraints")
        rows = item.get("rowsConstraint")
        if (columns is not None and not isinstance(columns, list)
                or rows is not None and not isinstance(rows, str)):
            raise live_demo.LiveServiceError("Public OneLake access response has invalid constraints.")
        tables[name].append({
            "effect": effect, "read": "Read" in access,
            "rowFilterPresent": rows is not None, "columnFilterPresent": columns is not None,
        })
    return {
        "tables": tables, "otherPathCount": other,
        "limitation": "Preview OneLake effective access is not SQL execution or proof of the SQL access mode.",
    }


def _self_eligibility(payload, user):
    if not isinstance(payload, dict) or payload.get("id") != user:
        raise live_demo.LiveServiceError("Eligibility did not confirm the pinned caller.")
    plans = payload.get("assignedPlans")
    if not isinstance(plans, list) or any(not isinstance(item, dict) for item in plans):
        raise live_demo.LiveServiceError("Eligibility did not return valid assigned plans.")
    relevant = []
    for item in plans:
        if re.search(r"power.?bi|fabric", str(item.get("service", "")), re.IGNORECASE):
            state = item.get("capabilityStatus")
            relevant.append(state if state in {"Enabled", "Warning", "Suspended", "Deleted", "LockedOut"} else "other")
    return {
        "accountEnabled": payload.get("accountEnabled") if type(payload.get("accountEnabled")) is bool else None,
        "userType": payload.get("userType") if payload.get("userType") in {"Member", "Guest"} else "unknown",
        "fabricPowerBiPlanStates": sorted(relevant),
        "limitation": "Assigned directory plans do not establish Fabric Free registration or Data Agent eligibility.",
    }


def _sql_token_eligibility(identity, user):
    claims = auth.token_claims(identity.token(scope="https://database.windows.net/.default"))
    if (
        claims.get("tid") != identity.tenant or claims.get("oid") != user or not claims.get("scp")
        or claims.get("aud") not in {
            "https://database.windows.net", "https://database.windows.net/",
            "022907d3-0f1b-48f7-badc-1ba6abab6d66",
        }
    ):
        raise auth.AzureContextError("SQL token eligibility did not confirm the pinned delegated SQL identity.")
    return {
        "audienceKind": "sql", "sameTenantAndCaller": True, "delegated": True,
        "limitation": "Azure CLI token issuance is not a Fabric OBO exchange or SQL execution/access check.",
    }


def _table_metadata(payload):
    tables = {f"workshop_{name}": [] for name in FILES}
    rows = _collection(payload, "data")
    for row in rows:
        name, kind, format_name = (row.get(key) for key in ("name", "type", "format"))
        if (
            not isinstance(name, str) or not name
            or kind not in {"Managed", "External"}
            or not isinstance(format_name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", format_name)
        ):
            raise live_demo.LiveServiceError("Lakehouse returned invalid table metadata.")
        if name in tables:
            tables[name].append({"type": kind, "format": format_name})
    return {
        "tables": tables, "listedTableCount": len(rows),
        "limitation": "Table metadata visibility is not table read permission or native Data Agent execution.",
    }


def _connection_metadata(payload, bound_server):
    server = payload.get("connectionString") if isinstance(payload, dict) else None
    pattern = r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.datawarehouse\.fabric\.microsoft\.com"
    if not isinstance(server, str) or not re.fullmatch(pattern, server, re.IGNORECASE):
        raise live_demo.LiveServiceError("SQL endpoint returned invalid connection metadata.")
    if not isinstance(bound_server, str) or not re.fullmatch(pattern, bound_server, re.IGNORECASE):
        raise live_demo.LiveServiceError("The bound lakehouse did not expose valid connection metadata.")
    return {
        "matchesBoundLakehouse": server.casefold() == bound_server.casefold(),
        "limitation": "Connection metadata visibility does not establish SQL login, table access or OBO execution.",
    }


def _delta_table_metadata(payload):
    if (
        not isinstance(payload, dict) or payload.get("name") != "workshop_orders"
        or payload.get("schema_name") != "dbo" or payload.get("data_source_format") != "DELTA"
        or not isinstance(payload.get("columns"), list)
        or any(not isinstance(column, dict) for column in payload["columns"])
    ):
        raise live_demo.LiveServiceError("OneLake did not return the requested workshop table metadata.")
    return {
        "tableNameConfirmed": True, "columnCount": len(payload["columns"]),
        "limitation": "OneLake Delta catalog metadata is not a table-row read or proof of the SQL security mode.",
    }


def _endpoint_discovery(payload, workspace, artifact):
    rows = _collection(payload, "items")
    if (
        not isinstance(payload.get("workspace"), dict) or payload["workspace"].get("id") != workspace
        or len(rows) != 1 or rows[0].get("id") != artifact
    ):
        raise live_demo.LiveServiceError("Endpoint discovery did not confirm the pinned workspace and item.")
    engines = rows[0].get("engines")
    if not isinstance(engines, list) or len(engines) > 20 or any(not isinstance(item, dict) for item in engines):
        raise live_demo.LiveServiceError("Endpoint discovery returned invalid engine metadata.")
    result = []
    for engine in engines:
        endpoints = engine.get("endpoints", [])
        if not isinstance(endpoints, list) or any(not isinstance(item, dict) for item in endpoints):
            raise live_demo.LiveServiceError("Endpoint discovery returned invalid connection metadata.")
        property_names = set()
        for endpoint in endpoints:
            properties = endpoint.get("properties")
            if properties is None:
                properties = {}
            if not isinstance(properties, dict) or any(
                not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", key) for key in properties
            ):
                raise live_demo.LiveServiceError("Endpoint discovery returned invalid property names.")
            property_names.update(properties)
        name = engine.get("name")
        result.append({
            "kind": name if name in {"Agent", "SQL Analytics", "Spark", "OneLake"} else "other",
            "published": engine.get("published") if type(engine.get("published")) is bool else None,
            "connectionPropertyNames": sorted(property_names),
        })
    return {
        "bindingConfirmed": True, "engines": result,
        "limitation": "Discovery/publication metadata does not establish query permission; no advertised endpoint was invoked.",
    }


def _safe_error_excerpt(text):
    """Keep only fixed generic diagnostic words; never retain arbitrary response content."""
    allowed = frozenset(
        "a about access agent an and are as at authentication authorization authorized available bad "
        "be been but by call can cannot capacity client code complete completed configuration connection "
        "answer because conversation could data database denied did do does during encountered error "
        "exception execute executing execution failed failure fabric for forbidden from generate generated "
        "generating get got has have in internal invalid invocation invoke is it license may message model no not "
        "obtain obtained output produce produced producing read receive received retrieve retrieved retrieval "
        "occurred of on operation or permission please problem processing query reason reasoning request "
        "respond responding response resource result returned retry role run running send server service "
        "source start status successful successfully the their this time timeout to tool try unable unauthorized "
        "unexpected unexpectedly unknown user was when while with without".split()
    )
    tokens = re.findall(r"[A-Za-z]+|[^A-Za-z\s]+", text[:4000])
    words = []
    for token in tokens[:100]:
        value = token.casefold()
        if value in allowed:
            words.append(value)
        elif not words or words[-1] != "[redacted]":
            words.append("[redacted]")
    return " ".join(words)


def _safe_tool_error_metadata(result):
    """Retain MCP error shape and machine diagnostics without response contents."""
    metadata = {
        "resultFields": sorted(
            name for name in ("content", "structuredContent", "isError", "_meta")
            if name in result
        ),
        "contentBlockTypes": [],
        "structuredContentFields": [],
        "metaDiagnosticFields": [],
        "machineErrorCodes": [],
        "httpStatuses": [],
        "requestIds": [],
    }
    diagnostic_fields = frozenset({
        "error", "innererror", "details", "code", "errorcode", "errortype",
        "httpstatus", "statuscode", "requestid", "correlationid", "activityid", "traceid",
    })

    def scan(value, *, source, depth=0):
        if depth > 5:
            return
        if isinstance(value, dict):
            for name, child in value.items():
                if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,40}", name):
                    continue
                folded = name.casefold()
                if source == "structuredContent" and depth == 0:
                    metadata["structuredContentFields"].append(name)
                if source == "_meta" and folded in diagnostic_fields:
                    metadata["metaDiagnosticFields"].append(folded)
                if folded in {"code", "errorcode", "errortype"} and isinstance(child, str):
                    if re.fullmatch(r"[A-Z][A-Za-z0-9_.-]{1,63}", child):
                        metadata["machineErrorCodes"].append(child)
                elif folded in {"httpstatus", "statuscode"} and type(child) is int and 400 <= child <= 599:
                    metadata["httpStatuses"].append(child)
                elif folded in {"requestid", "correlationid", "activityid", "traceid"} and isinstance(child, str):
                    if re.fullmatch(
                        r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", child,
                    ):
                        metadata["requestIds"].append(child)
                scan(child, source=source, depth=depth + 1)
        elif isinstance(value, list):
            for child in value[:32]:
                scan(child, source=source, depth=depth + 1)

    for block in result.get("content", []) if isinstance(result.get("content"), list) else []:
        if isinstance(block, dict):
            block_type = block.get("type")
            if block_type in {"text", "image", "audio", "resource", "resource_link"}:
                metadata["contentBlockTypes"].append(block_type)
    if isinstance(result.get("structuredContent"), dict):
        scan(result["structuredContent"], source="structuredContent")
    if isinstance(result.get("_meta"), dict):
        scan(result["_meta"], source="_meta")
    metadata["contentBlockTypes"] = sorted(set(metadata["contentBlockTypes"]))
    metadata["structuredContentFields"] = sorted(set(metadata["structuredContentFields"]))
    metadata["metaDiagnosticFields"] = sorted(set(metadata["metaDiagnosticFields"]))
    metadata["machineErrorCodes"] = sorted(set(metadata["machineErrorCodes"]))
    metadata["httpStatuses"] = sorted(set(metadata["httpStatuses"]))
    metadata["requestIds"] = sorted(set(metadata["requestIds"]))
    return metadata


def _order_count_row(value):
    if isinstance(value, dict):
        return (set(value) == {"order_count"} and type(value["order_count"]) is int
                and value["order_count"] >= 0)
    return isinstance(value, list) and len(value) == 1 and _order_count_row(value[0])


def _order_count_text(text):
    number = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?![\d.,])"
    return bool(re.search(
        rf"\border_count\b\s*(?:[:=]|\bis\b)\s*{number}"
        rf"|^\s*\|\s*order_count\s*\|\s*\n\s*\|\s*:?-+:?\s*\|\s*\n\s*\|\s*{number}\s*\|",
        text, re.I | re.M,
    ))


def _published_runtime(identity, target, *, diagnostic_probe=None):
    """Discover capabilities; only the explicit diagnostic may call the published tool."""
    url = (
        f"{fabric_graph.FABRIC_API}/v1/mcp/workspaces/{str(UUID(target.workspace))}"
        f"/dataagents/{str(UUID(target.agent))}/agent"
    )
    token = fabric_graph._token(identity)
    headers = {"Accept": "application/json, text/event-stream"}

    def request(body, identifier, *, stream=False):
        payload, _, response_headers = live_demo._json_request(
            url, method="POST", token=token, body=body, extra_headers=headers,
            no_redirect=True, with_metadata=True, expected_status=200,
            **({"event_stream_response_id": identifier, "timeout": 180} if stream else {}),
        )
        if (
            not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0"
            or payload.get("id") != identifier or not isinstance(payload.get("result"), dict)
            or "error" in payload
        ):
            error = live_demo.LiveServiceError("Published MCP capability discovery returned an invalid or error response.")
            if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
                raise live_demo.LiveServiceError(
                    "Published MCP capability discovery failed: " +
                    live_demo._safe_http_error_detail(json.dumps(payload))
                ) from error
            raise error
        return payload["result"], {key.lower(): value for key, value in response_headers.items()}

    result = {
        "status": "incomplete", "dataToolCalled": False,
        "limitation": "Published runtime handshake/tool metadata only; not Search OBO, source preparation or SQL execution.",
    }
    def request_ids(values):
        return {key: value for key, value in values.items()
                if key in {"request-id", "x-ms-request-id", "requestid", "activity-id"}
                and isinstance(value, str)
                and re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value)}

    initialized, received = request({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": "iq-demo-access-diagnostic", "version": "1"}},
    }, 1)
    protocol = initialized.get("protocolVersion")
    if protocol not in {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}:
        raise live_demo.LiveServiceError("Published MCP returned an unsupported protocol version.")
    result["initializeRequestIds"] = request_ids(received)
    headers["MCP-Protocol-Version"] = protocol
    session = received.get("mcp-session-id")
    if session is not None:
        if not isinstance(session, str) or not re.fullmatch(r"[\x21-\x7e]{1,512}", session):
            raise live_demo.LiveServiceError("Published MCP returned an invalid session header.")
        headers["Mcp-Session-Id"] = session
    try:
        live_demo._json_request(
            url, method="POST", token=token, body={"jsonrpc": "2.0", "method": "notifications/initialized"},
            extra_headers=headers, no_redirect=True, expected_status=202, with_metadata=True,
        )
        listed, received = request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, 2)
        tools = listed.get("tools")
        if (
            not isinstance(tools, list) or len(tools) != 1 or listed.get("nextCursor")
            or not isinstance(tools[0], dict) or not isinstance(tools[0].get("name"), str)
            or not isinstance(tools[0].get("inputSchema"), dict)
        ):
            raise live_demo.LiveServiceError("Published MCP did not expose one complete data-agent tool.")
        result.update(
            status="collected", protocolVersion=protocol, toolCount=1,
            toolMetadataSha256=hashlib.sha256(json.dumps(tools, sort_keys=True).encode()).hexdigest(),
            toolsListRequestIds=request_ids(received),
        )
        if diagnostic_probe is not None:
            if diagnostic_probe not in foundry_agent.SQL_DIAGNOSTICS:
                raise ValueError("Published MCP diagnostic question is not allowlisted.")
            schema = tools[0]["inputSchema"]
            properties, required = schema.get("properties"), schema.get("required", [])
            if (not isinstance(properties, dict) or len(properties) != 1
                    or not isinstance(required, list)):
                raise live_demo.LiveServiceError("Published MCP question schema was not safely identifiable.")
            name, definition = next(iter(properties.items()))
            if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,100}", name)
                    or not isinstance(definition, dict) or definition.get("type") != "string"
                    or any(key != name for key in required)):
                raise live_demo.LiveServiceError("Published MCP question schema was not safely identifiable.")
            called, received = request({
                "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {"name": tools[0]["name"],
                           "arguments": {name: foundry_agent.SQL_DIAGNOSTICS[diagnostic_probe]}},
            }, 3, stream=True)
            content = called.get("content")
            if (not isinstance(content, list) or type(called.get("isError", False)) is not bool
                    or any(not isinstance(item, dict) for item in content)):
                raise live_demo.LiveServiceError("Published MCP tool returned an invalid response.")
            text = "\n".join(item["text"] for item in content
                             if item.get("type") == "text" and isinstance(item.get("text"), str))
            error_indicators = {
                name for name, pattern in {
                    "permission-denied": r"\b(?:forbidden|unauthorized|access denied|permission denied|not authorized)\b",
                    "authentication": r"\b(?:unauthenticated|authentication|invalid.?token|AADSTS\d+)\b",
                    "license": r"\b(?:licen[cs]e|unlicensed)\b",
                    "capacity": r"\bcapacity\b",
                    "timeout": r"\b(?:timeout|timed out)\b",
                    "delegation": r"\b(?:delegation|delegated|on.behalf.of)\b",
                    "data-source": r"\b(?:data source|datasource)\b",
                    "sql": r"\b(?:sql|database)\b",
                    "tool": r"\b(?:tool|mcp)\b",
                }.items() if re.search(pattern, text, re.I)
            }
            codes = sorted(set(re.findall(r"\bAADSTS\d{4,9}\b", text)))
            try:
                text_json = json.loads(text)
            except ValueError:
                text_json = None
            result.update(
                dataToolCalled=True, toolIsError=called.get("isError", False),
                textBlockCount=sum(item.get("type") == "text" for item in content),
                possibleErrorMention=bool(re.search(
                    r"\b(?:error|failed|denied|forbidden|unauthorized|unauthenticated|unable|cannot|"
                    r"could not|timeout|timed out|no (?:results?|data|file|csv|json))\b", text, re.I,
                )),
                csvReferenceMention=bool(re.search(r"\b(?:csv|\.csv)\b", text, re.I)),
                jsonReferenceMention=bool(re.search(r"\S+\.json(?=$|[\s?#)\],\"'])", text, re.I)),
                orderCountRowPresent=diagnostic_probe == "order-count" and (
                    _order_count_row(text_json) or _order_count_row(called.get("structuredContent"))
                ),
                orderCountTextPresent=diagnostic_probe == "order-count" and _order_count_text(text),
                errorIndicators=sorted(error_indicators), entraErrorCodes=codes,
                redactedErrorExcerpt=_safe_error_excerpt(text) if called.get("isError", False) else None,
                structuredError=_safe_tool_error_metadata(called) if called.get("isError", False) else None,
                jsonErrorDiagnostics=live_demo._http_error_diagnostics(text) if called.get("isError", False) else None,
                toolCallRequestIds=request_ids(received),
                limitation="Direct Fabric diagnostic only; response text is not retained and SQL execution and Search OBO are not established.",
            )
    finally:
        if session is not None:
            try:
                _, status, _ = live_demo._json_request(
                    url, method="DELETE", token=token, extra_headers=headers,
                    no_redirect=True, with_metadata=True, allow_empty=True,
                )
                if status not in {200, 202, 204}:
                    raise live_demo.LiveServiceError("Published MCP session termination was not acknowledged.")
                result["sessionCleanup"] = "confirmed"
            except live_demo.LiveHttpError as error:
                if error.status != 405:
                    raise
                result["sessionCleanup"] = "server-does-not-support-termination"
    return result


def published_sql_permissions_probe(operator, diagnostic="sql-permissions"):
    if diagnostic not in foundry_agent.SQL_DIAGNOSTICS:
        raise ValueError("Published MCP diagnostic question is not allowlisted.")
    knowledge = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    identities = {
        "queryUser": run_track4_demo._agent_query_identity(knowledge.workiq),
        "fabricOperator": auth.ontology_identity(operator),
    }
    users = {}
    for label, identity in identities.items():
        claims = auth.token_claims(fabric_graph._token(identity))
        if claims.get("tid") != identity.tenant or not claims.get("scp"):
            raise auth.AzureContextError("Published diagnostic requires pinned delegated user identities.")
        users[label] = str(UUID(claims.get("oid", "")))
    if users["queryUser"] != str(UUID(os.environ.get("IQ_WORKIQ_USER_OID", ""))) or (
        users["queryUser"] == users["fabricOperator"]
    ):
        raise auth.AzureContextError("Published diagnostic requires distinct pinned users.")
    observations = {}
    for label, identity in identities.items():
        try:
            observations[label] = _published_runtime(identity, knowledge.sql_agent, diagnostic_probe=diagnostic)
        except run_track4_demo.OPERATION_ERRORS as error:
            observations[label] = {"status": "unavailable", "error": str(error)}
            if isinstance(error, live_demo.LiveHttpError):
                observations[label].update(httpStatus=error.status, httpErrorDiagnostics=error.diagnostics)
    return {
        "mode": "published-fabric-sql-diagnostic", "diagnostic": diagnostic, "status": "incomplete",
        "acceptanceEligible": False, "cloudConfigurationChanged": False, "observations": observations,
        "limitation": "Direct MCP comparison bypasses Foundry and Search; it is not the native demo or proof of its execution identity.",
    }


def run(operator):
    knowledge = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    identities = {
        "fabricOperator": auth.ontology_identity(operator),
        "queryUser": run_track4_demo._agent_query_identity(knowledge.workiq),
    }
    users, tokens, observations = {}, {}, {}

    def observe(label, operation):
        try:
            observations[label] = {"status": "collected", "result": operation()}
        except run_track4_demo.OPERATION_ERRORS as error:
            row = observations[label] = {"status": "unavailable", "error": str(error)}
            if isinstance(error, live_demo.LiveHttpError):
                row.update(httpStatus=error.status, httpErrorDiagnostics=error.diagnostics)

    for label, identity in identities.items():
        token = identity.token(resource=fabric_graph.FABRIC_API)
        claims = auth.token_claims(token)
        if claims.get("tid") != identity.tenant or not claims.get("scp"):
            raise auth.AzureContextError("Caller policy inspection requires the pinned delegated tenant identity.")
        users[label], tokens[label] = str(UUID(claims.get("oid", ""))), token
    if users["fabricOperator"] == users["queryUser"]:
        raise auth.AzureContextError("Caller policy inspection requires distinct pinned users.")
    if users["queryUser"] != str(UUID(os.environ.get("IQ_WORKIQ_USER_OID", ""))):
        raise auth.AzureContextError("Caller policy inspection requires the saved query-user object ID.")

    base = f"{fabric_graph.FABRIC_API}/v1/workspaces/{knowledge.sql_agent.workspace}"
    operator_token = tokens["fabricOperator"]

    def get(path, token=operator_token):
        return live_demo._json_request(path, token=token, no_redirect=True, expected_status=200)

    def workspace_roles():
        rows = provision_fabric_query_access._assignments(base + "/roleAssignments", operator_token)
        return {label: [row[3] for row in rows if row[1:3] == (user, "User")] for label, user in users.items()}

    observe("workspaceRoles", workspace_roles)
    items = {
        "sqlDataAgent": knowledge.sql_agent.agent, "lakehouse": knowledge.sql_agent.artifact,
        "graphDataAgent": knowledge.graph_agent.agent, "graphModel": knowledge.graph_agent.artifact,
    }

    bound_servers = {}
    lakehouse_names = {}

    def lakehouse_metadata(label="fabricOperator"):
        payload = get(base + f"/lakehouses/{knowledge.sql_agent.artifact}", tokens[label])
        if not isinstance(payload, dict) or payload.get("id") != knowledge.sql_agent.artifact:
            raise live_demo.LiveServiceError("Policy metadata did not confirm the requested lakehouse.")
        lakehouse_names[label] = payload.get("displayName")
        properties = payload.get("properties")
        endpoint = properties.get("sqlEndpointProperties") if isinstance(properties, dict) else None
        if not isinstance(endpoint, dict):
            raise live_demo.LiveServiceError("Lakehouse metadata did not expose a SQL endpoint.")
        identifier = str(UUID(endpoint.get("id", "")))
        if label == "fabricOperator":
            items["sqlEndpoint"] = identifier
        elif identifier != items.get("sqlEndpoint"):
            raise live_demo.LiveServiceError("Caller metadata did not confirm the same bound SQL endpoint.")
        bound_servers[label] = endpoint.get("connectionString")
        return {
            "sqlEndpointProvisioningStatus": endpoint.get("provisioningStatus"),
            "sensitivityLabelPresent": bool(payload.get("sensitivityLabel")),
            "sqlEndpointBindingConfirmed": True,
        }

    observe("lakehouseMetadata", lakehouse_metadata)
    def staging_selection():
        from track1.workshop import FILES

        _, tables = foundry_data_agent.staging_sql_tables(operator_token, knowledge.sql_agent)
        expected = {f"workshop_{name}" for name in FILES}
        return {
            "expectedTableCount": len(expected), "foundTableCount": len(tables),
            "selectedAvailableCount": sum(
                any(row["selected"] and row["state"] == "Available" for row in variants)
                for variants in tables.values()
            ),
            "duplicateTableCount": sum(len(variants) > 1 for variants in tables.values()),
            "selectedVariantCounts": sorted({sum(row["selected"] for row in variants) for variants in tables.values()}),
            "availableVariantCounts": sorted({sum(row["state"] == "Available" for row in variants)
                                               for variants in tables.values()}),
            "missingExpectedTables": sorted(expected - tables.keys()),
            "states": sorted({row["state"] if row["state"] in {
                "Available", "NotAvailable", "AccessDenied", "AccessDeniedOap", "DatasourceNotFound", "SchemaUnavailable",
            } else "unrecognized" for variants in tables.values() for row in variants}),
            "limitation": "Staging metadata only; not publication or query execution.",
        }

    observe("sqlStagingSelection", staging_selection)
    for label, item in items.items():
        observe(label + "Access", lambda item=item: _item_access(get(
            f"{fabric_graph.FABRIC_API}/v1/admin/workspaces/{knowledge.sql_agent.workspace}/items/{item}/users",
        ), users))

    def endpoint_access():
        endpoints = _collection(get(base + "/sqlEndpoints"), "value")
        if len(endpoints) > 5 or any(
            item.get("type") != "SQLEndpoint" or item.get("workspaceId") != knowledge.sql_agent.workspace
            for item in endpoints
        ):
            raise live_demo.LiveServiceError("SQL endpoint inventory was invalid or exceeded the five-item bound.")
        return [
            {"endpointId": str(UUID(item.get("id", ""))),
             "bindingConfirmed": item.get("id") == items.get("sqlEndpoint"),
             "sensitivityLabelPresent": bool(item.get("sensitivityLabel")),
             "access": _item_access(get(
                 f"{fabric_graph.FABRIC_API}/v1/admin/workspaces/{knowledge.sql_agent.workspace}"
                 f"/items/{str(UUID(item.get('id', '')))}/users",
             ), users)}
            for item in endpoints
        ]

    observe("workspaceSqlEndpointAccess", endpoint_access)
    definitions = {}

    def source_definition(label):
        payload = fabric_graph._read_definition(
            base + f"/dataAgents/{knowledge.sql_agent.agent}/getDefinition", tokens[label],
        )
        value = payload.get("definition") if isinstance(payload, dict) else None
        expected = value if label == "fabricOperator" else definitions.get("fabricOperator")
        if expected is None or not foundry_data_agent.matches_definition(value, expected):
            raise live_demo.LiveServiceError("Caller did not expose the same valid SQL Data Agent definition.")
        definitions[label] = value
        generated = foundry_data_agent.definition(knowledge.sql_agent, lakehouse_names.get("fabricOperator"))
        return {
            "matchesOperatorDefinition": True, "partCount": len(value["parts"]),
            "sqlSelection": foundry_data_agent.sql_selection_diagnostics(value, knowledge.sql_agent),
            "matchesGeneratedDefinition": foundry_data_agent.matches_definition(value, generated),
            "matchesReviewedSelection": foundry_data_agent.matches_sql_definition(value, generated, knowledge.sql_agent),
            "generatedComparison": foundry_data_agent.definition_comparison(value, generated),
            "limitation": "Definition visibility is not published-agent query permission or successful execution.",
        }

    def delta_metadata(label):
        token = identities[label].token(scope="https://storage.azure.com/.default")
        return _delta_table_metadata(get(
            f"https://onelake.table.fabric.microsoft.com/delta/{knowledge.sql_agent.workspace}"
            f"/{knowledge.sql_agent.artifact}/api/2.1/unity-catalog/tables/"
            f"{knowledge.sql_agent.artifact}.dbo.workshop_orders", token,
        ))

    def discovery_metadata(label, artifact):
        token = identities[label].token(scope="https://storage.azure.com/.default")
        return _endpoint_discovery(get(
            f"https://onelake.table.fabric.microsoft.com/api/v2/{knowledge.sql_agent.workspace}/{artifact}/endpoints",
            token,
        ), knowledge.sql_agent.workspace, artifact)

    for label, token in tokens.items():
        if label != "fabricOperator":
            observe(label + "LakehouseMetadata", lambda label=label: lakehouse_metadata(label))
        observe(label + "LakehouseTables", lambda token=token: _table_metadata(get(
            base + f"/lakehouses/{knowledge.sql_agent.artifact}/tables?maxResults=100", token,
        )))
        if "sqlEndpoint" in items:
            observe(label + "SqlConnectionMetadata", lambda token=token, label=label: _connection_metadata(
                get(base + f"/sqlEndpoints/{items['sqlEndpoint']}/connectionString", token),
                bound_servers.get(label),
            ))
        definition_label = label + "SqlDataAgentDefinitionExport"
        observe(definition_label, lambda label=label: source_definition(label))
        observations[definition_label]["limitation"] = (
            "Definition export requires Data Agent Read and Write; denial does not prove published-query denial "
            "and is not a reason to grant Write."
        )
        observe(label + "OneLakeOrderTableMetadata", lambda label=label: delta_metadata(label))
        for kind, artifact in (("SqlDataAgent", knowledge.sql_agent.agent), ("Lakehouse", knowledge.sql_agent.artifact)):
            observe(label + kind + "EndpointDiscovery", lambda label=label, artifact=artifact: discovery_metadata(
                label, artifact,
            ))
        observe(label + "SqlPublishedRuntime", lambda label=label: _published_runtime(
            identities[label], knowledge.sql_agent,
        ))
        observe(label + "OneLakeRoles", lambda token=token: _roles(get(
            base + f"/items/{knowledge.sql_agent.artifact}/dataAccessRoles", token,
        ), users))

    def effective_access(user):
        token = identities["fabricOperator"].token(scope="https://storage.azure.com/.default")
        return _principal_access(live_demo._json_request(
            f"https://onelake.dfs.fabric.microsoft.com/v1.0/workspaces/{knowledge.sql_agent.workspace}"
            f"/artifacts/{knowledge.sql_agent.artifact}/securityPolicy/principalAccess",
            token=token, method="GET", body={"aadObjectId": user, "inputPath": "Tables", "maxResults": 100},
            no_redirect=True, expected_status=200,
        ))

    def eligibility(label, user):
        token = identities[label].token(scope="https://graph.microsoft.com/.default")
        result = _self_eligibility(get(
            "https://graph.microsoft.com/v1.0/me?" + urlencode({
                "$select": "id,accountEnabled,userType,assignedPlans",
            }), token,
        ), user)
        result["agent365HuntingScopePresent"] = (
            "ThreatHunting.Read.All" in str(auth.token_claims(token).get("scp", "")).split()
        )
        return result

    for label, user in users.items():
        observe(label + "SqlTokenEligibility", lambda label=label, user=user: _sql_token_eligibility(
            identities[label], user,
        ))
        observe(label + "OneLakeEffectiveAccess", lambda user=user: effective_access(user))
        observe(label + "PublicOneLakeEffectiveAccess", lambda label=label, user=user: _public_principal_access(get(
            base + f"/items/{knowledge.sql_agent.artifact}/principalDataAccessRecords?" + urlencode({
                "principalId": user, "rootPath": "Tables", "expandTables": "true", "pageSize": 1000,
            }), tokens[label],
        )))
        observe(label + "Eligibility", lambda label=label, user=user: eligibility(label, user))
    return {
        "cloudChanges": False, "dataQueryExecuted": False, "observations": observations,
        "limitation": "No SQL/KB query, grant, consent, mode switch, capacity or user registration change was made.",
    }
