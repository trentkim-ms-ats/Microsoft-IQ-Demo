"""Plan/apply scoped query-user reads and explicitly inspect SQL authorization metadata."""

import argparse
import copy
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from tools import azure_demo_auth as auth, fabric_graph, foundry_data_agent, foundry_knowledge, live_demo, run_track4_demo
from track1.workshop import FILES

ROLES = {"Viewer", "Contributor", "Member", "Admin"}
TABLE_READER_ROLE = "IQDemoQueryTablesReader"


def _assignment(value):
    principal = value.get("principal") if isinstance(value, dict) else None
    if not isinstance(principal, dict) or not isinstance(principal.get("type"), str):
        raise live_demo.LiveServiceError("Fabric returned an invalid workspace principal.")
    if not isinstance(value.get("role"), str) or value["role"] not in ROLES:
        raise live_demo.LiveServiceError("Fabric returned an unknown workspace role.")
    try:
        return str(UUID(value["id"])), str(UUID(principal["id"])), principal["type"], value["role"]
    except (KeyError, ValueError, TypeError, AttributeError) as error:
        raise live_demo.LiveServiceError("Fabric returned an invalid workspace role assignment.") from error


def _assignments(url, token):
    root, seen, identities, rows = urlsplit(url), set(), set(), []
    for _ in range(20):
        parsed = urlsplit(url)
        if (
            parsed.scheme != root.scheme or parsed.netloc != root.netloc or parsed.path != root.path
            or parsed.fragment or url in seen
        ):
            raise live_demo.LiveServiceError("Fabric returned an unsafe or repeated role continuation.")
        seen.add(url)
        page = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        if not isinstance(page, dict) or not isinstance(page.get("value"), list) or page.get("nextLink"):
            raise live_demo.LiveServiceError("Fabric returned an invalid or partial workspace role list.")
        for value in page["value"]:
            row = _assignment(value)
            if row[0] in identities or any(row[1:3] == previous[1:3] for previous in rows):
                raise live_demo.LiveServiceError("Fabric returned duplicate workspace role assignments.")
            identities.add(row[0])
            rows.append(row)
        continuation, cursor = page.get("continuationUri"), page.get("continuationToken")
        if (continuation is not None and not isinstance(continuation, str)) or (
            cursor is not None and not isinstance(cursor, str)
        ):
            raise live_demo.LiveServiceError("Fabric returned an invalid workspace role continuation.")
        if not continuation and not cursor:
            return rows
        url = continuation or root._replace(query=urlencode({"continuationToken": cursor})).geturl()
    raise live_demo.LiveServiceError("Workspace role listing exceeded the bounded pagination limit.")


def _role_definition(role):
    value = copy.deepcopy({key: entry for key, entry in role.items() if key not in {"id", "eTag", "etag", "ETag"}})
    value.setdefault("kind", "Policy")
    members = value.get("members")
    if isinstance(members, dict):
        members.setdefault("microsoftEntraMembers", [])
        members.setdefault("fabricItemMembers", [])
    return value


def _table_roles(url, token):
    payload, _, headers = live_demo._json_request(
        url, token=token, no_redirect=True, expected_status=200, with_metadata=True,
    )
    if (
        not isinstance(payload, dict) or not isinstance(payload.get("value"), list)
        or len(payload["value"]) > 100
        or any(payload.get(key) for key in ("continuationToken", "continuationUri", "nextLink", "@odata.nextLink"))
    ):
        raise live_demo.LiveServiceError("OneLake role listing was invalid or partial; no role will be overwritten.")
    roles = {}
    for role in payload["value"]:
        if (
            not isinstance(role, dict) or not isinstance(role.get("name"), str) or not role["name"]
            or role["name"] in roles or not isinstance(role.get("decisionRules"), list)
            or not isinstance(role.get("members"), dict)
        ):
            raise live_demo.LiveServiceError("OneLake returned invalid or duplicate data access roles.")
        roles[role["name"]] = _role_definition(role)
    tag = next((value for key, value in headers.items() if key.lower() == "etag"), None)
    if tag is None:
        return roles, None
    quoted = isinstance(tag, str) and re.fullmatch(r'(?:W/)?"[\x21\x23-\x7e]{1,512}"', tag)
    unquoted = isinstance(tag, str) and re.fullmatch(r'[\x21\x23-\x7e]{1,512}', tag) and (
        tag != "*" and not tag.startswith("W/")
    )
    if not quoted and not unquoted:
        raise live_demo.LiveServiceError("OneLake did not provide a valid concurrency ETag.")
    return roles, tag if tag.startswith(('"', "W/")) else f'"{tag}"'


def _table_reader_plan(knowledge, operator, token, user, tenant, report):
    foundry_data_agent.verify_target(operator, knowledge.sql_agent)
    artifact = str(UUID(knowledge.sql_agent.artifact))
    root = f"{fabric_graph.FABRIC_API}/v1/workspaces/{knowledge.sql_agent.workspace}"
    item = live_demo._json_request(
        root + f"/lakehouses/{artifact}", token=token, no_redirect=True, expected_status=200,
    )
    if not isinstance(item, dict) or item.get("id") != artifact:
        raise auth.AzureContextError("Fabric did not confirm the SQL agent's existing Lakehouse.")
    url = root + f"/items/{artifact}/dataAccessRoles"
    roles, tag = _table_roles(url, token)
    desired = {
        "name": TABLE_READER_ROLE, "kind": "Policy",
        "decisionRules": [{"effect": "Permit", "permission": [
            {"attributeName": "Path", "attributeValueIncludedIn": ["Tables"]},
            {"attributeName": "Action", "attributeValueIncludedIn": ["Read"]},
        ]}],
        "members": {"microsoftEntraMembers": [{"objectId": user, "tenantId": tenant}]},
    }
    if TABLE_READER_ROLE in roles and roles[TABLE_READER_ROLE] != _role_definition(desired):
        raise live_demo.LiveServiceError("The demo table-reader role already exists with different grants or members.")
    report["oneLakeTables"] = {
        "roleName": TABLE_READER_ROLE, "scope": "Tables only in the SQL agent's existing Lakehouse; not Files.",
        "permission": "Read", "queryUserIdentityConfirmed": True,
        "existingRoleCount": len(roles), "writeAttempted": False, "cloudChanges": False,
        "action": "preserve-existing-table-reader" if TABLE_READER_ROLE in roles else "add-table-reader",
        "concurrencyProtection": ("etag-and-single-role-create-conflict-abort" if tag else
                                  "single-role-create-conflict-abort"),
    }
    return url, roles, tag, desired


def _apply_table_reader(plan, token, report):
    url, before, tag, desired = plan
    result = report["oneLakeTables"]
    if TABLE_READER_ROLE not in before:
        current, current_tag = _table_roles(url, token)
        if current != before or current_tag != tag:
            raise live_demo.LiveServiceError("OneLake roles changed after planning; refusing a stale grant.")
        result.update(writeAttempted=True, cloudChanges=None)
        report.update(writeAttempted=True, cloudChanges=True if report["cloudChanges"] is True else None)
        _, status, _ = live_demo._json_request(
            url + "?preview=true&dataAccessRoleConflictPolicy=Abort", method="POST", token=token,
            body=desired, no_redirect=True, with_metadata=True, allow_empty=True,
            extra_headers={"If-Match": tag} if tag else {},
        )
        if status not in {200, 201}:
            raise live_demo.LiveServiceError("OneLake did not acknowledge a completed table-reader grant.")
        result["cloudChanges"] = report["cloudChanges"] = True
    observed, _ = _table_roles(url, token)
    expected = {**before, TABLE_READER_ROLE: _role_definition(desired)}
    if observed != expected:
        raise live_demo.LiveServiceError(
            "OneLake role readback did not confirm the exact read-only grant and preservation of existing roles."
        )
    result.update(roleAssignmentVerified=True, existingRolesPreserved=True)


def _sql_metadata_plan(knowledge, operator, token, report):
    foundry_data_agent.verify_target(operator, knowledge.sql_agent)
    root = f"{fabric_graph.FABRIC_API}/v1/workspaces/{knowledge.sql_agent.workspace}"
    item = live_demo._json_request(
        root + f"/lakehouses/{knowledge.sql_agent.artifact}", token=token,
        no_redirect=True, expected_status=200,
    )
    if not isinstance(item, dict) or item.get("id") != knowledge.sql_agent.artifact:
        raise auth.AzureContextError("Fabric did not confirm the SQL source Lakehouse for metadata refresh.")
    properties = item.get("properties")
    endpoint = properties.get("sqlEndpointProperties") if isinstance(properties, dict) else None
    try:
        endpoint_id = str(UUID(endpoint["id"]))
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise live_demo.LiveServiceError("The bound Lakehouse did not expose a valid SQL endpoint.") from error
    if endpoint.get("provisioningStatus") != "Success":
        raise live_demo.LiveServiceError("The bound SQL endpoint is not ready for metadata refresh.")
    tables = sorted(f"workshop_{name}" for name in FILES)
    report["sqlMetadataRefresh"] = {
        "status": "planned", "tableCount": len(tables), "recreateTables": False,
        "scope": "Existing SQL source endpoint; selected workshop tables only.",
        "writeAttempted": False,
        "limitation": "Metadata refresh is not proof of security-role synchronization or SQL query recovery.",
    }
    return root + f"/sqlEndpoints/{endpoint_id}/refreshMetadata", tables


def _refresh_sql_metadata(plan, token, report):
    url, tables = plan
    result = report["sqlMetadataRefresh"]
    result.update(status="incomplete", writeAttempted=True)
    report.update(writeAttempted=True, cloudChanges=True if report["cloudChanges"] is True else None)
    payload, status, headers = live_demo._json_request(
        url, method="POST", token=token, no_redirect=True, with_metadata=True,
        body={"recreateTables": False, "tables": [{"schema": "dbo", "tableNames": tables}],
              "timeout": {"timeUnit": "Minutes", "value": 2}},
    )
    if status == 202:
        headers = {key.lower(): value for key, value in headers.items()}
        try:
            operation = str(UUID(headers.get("x-ms-operation-id", "")))
        except (ValueError, TypeError, AttributeError) as error:
            raise live_demo.LiveServiceError("SQL metadata refresh did not return a valid operation ID.") from error
        result["operationId"] = operation
        operation_url = f"{fabric_graph.FABRIC_API}/v1/operations/{operation}"
        retry = headers.get("retry-after", "5")
        delay = min(max(int(retry), 1), 30) if isinstance(retry, str) and retry.isdecimal() else 5
        deadline = time.monotonic() + 150
        while time.monotonic() + delay < deadline:
            time.sleep(delay)
            state = live_demo._json_request(
                operation_url, token=token, no_redirect=True, expected_status=200,
            )
            state_status = state.get("status") if isinstance(state, dict) else None
            if state_status == "Succeeded":
                payload = live_demo._json_request(
                    operation_url + "/result", token=token, no_redirect=True, expected_status=200,
                )
                break
            if state_status not in {"NotStarted", "Running"}:
                raise live_demo.LiveServiceError("SQL metadata refresh failed or returned an invalid operation state.")
        else:
            raise live_demo.LiveServiceError("SQL metadata refresh remains pending; inspect its saved operation ID.")
    elif status != 200:
        raise live_demo.LiveServiceError("SQL metadata refresh was not acknowledged; the write was not retried.")
    report["cloudChanges"] = True
    rows = payload.get("value") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or len(rows) != len(tables) or any(
        not isinstance(row, dict) or not isinstance(row.get("tableName"), str) for row in rows
    ) or {row["tableName"].removeprefix("dbo.") for row in rows} != set(tables):
        raise live_demo.LiveServiceError("SQL metadata refresh returned an invalid or incomplete table result.")
    result["statusCounts"] = {
        value: sum(row.get("status") == value for row in rows) for value in ("Success", "Failure", "NotRun")
    }
    if any(row.get("status") != "Success" for row in rows):
        raise live_demo.LiveServiceError("SQL metadata refresh did not succeed for every selected workshop table.")
    result["status"] = "succeeded"


def _sql_execution_history(cursor, operator, query):
    cursor.execute(
        "SELECT TOP (101) CASE WHEN LOWER(login_name) IN (?, ?) THEN 'queryUser' ELSE 'fabricOperator' END, "
        "CONVERT(varchar(33), submit_time, 126), status, error_code, "
        "CASE WHEN command LIKE '%SUSER_SNAME%' AND command LIKE '%HAS_PERMS_BY_NAME%' "
        "THEN 'authorization-check' WHEN command LIKE '%workshop_orders%' THEN 'order-table-related' "
        "WHEN command LIKE '%HAS_PERMS_BY_NAME%' THEN 'permission-functions' ELSE 'other' END, "
        "distributed_statement_id FROM queryinsights.exec_requests_history "
        "WHERE LOWER(login_name) IN (?, ?, ?, ?) "
        "AND submit_time >= DATEADD(MINUTE, -90, SYSUTCDATETIME()) "
        "ORDER BY submit_time DESC",
        (query.account, "azuread\\" + query.account, operator.account, query.account,
         "azuread\\" + operator.account, "azuread\\" + query.account),
    )
    rows = cursor.fetchall()
    if not isinstance(rows, list) or any(
        len(row) != 6 or row[0] not in {"queryUser", "fabricOperator"}
        or not isinstance(row[1], str)
        or row[2] not in {"Succeeded", "Failed", "Canceled"}
        or row[3] is not None and type(row[3]) is not int
        or row[4] not in {"authorization-check", "order-table-related", "permission-functions", "other"}
        for row in rows
    ):
        raise live_demo.LiveServiceError("SQL execution history returned invalid metadata.")
    return {
        "status": "collected", "windowMinutes": 90, "truncated": len(rows) > 100,
        "events": [{
            "caller": row[0], "submittedAt": row[1], "status": row[2], "errorCode": row[3],
            "statementKind": row[4], "statementId": str(UUID(str(row[5]))),
        } for row in rows[:100]],
        "limitation": "Time-correlated SQL history is not a native per-request trace; no SQL text or business rows were returned.",
    }


def _sql_payment_history(cursor, operator, query):
    cursor.execute(
        "SELECT TOP (101) CASE WHEN LOWER(login_name) IN (?, ?) THEN 'queryUser' ELSE 'fabricOperator' END, "
        "CONVERT(varchar(33), submit_time, 126), status, distributed_statement_id, "
        "CASE WHEN UPPER(command) LIKE '%''AUTHORIZED''%' THEN 1 ELSE 0 END, "
        "CASE WHEN UPPER(command) LIKE '%''SUCCESS''%' THEN 1 ELSE 0 END, "
        "CASE WHEN UPPER(command) LIKE '%''RETRYSUCCESS''%' THEN 1 ELSE 0 END "
        "FROM queryinsights.exec_requests_history "
        "WHERE LOWER(login_name) IN (?, ?, ?, ?) "
        "AND submit_time >= DATEADD(MINUTE, -90, SYSUTCDATETIME()) "
        "AND command LIKE '%workshop_payments%' "
        "AND command NOT LIKE '%queryinsights.exec_requests_history%' "
        "ORDER BY submit_time DESC",
        (query.account, "azuread\\" + query.account, operator.account, query.account,
         "azuread\\" + operator.account, "azuread\\" + query.account),
    )
    rows = cursor.fetchall()
    if not isinstance(rows, list) or any(
        len(row) != 7 or row[0] not in {"queryUser", "fabricOperator"}
        or not isinstance(row[1], str) or row[2] not in {"Succeeded", "Failed", "Canceled"}
        or any(type(value) is not int or value not in (0, 1) for value in row[4:])
        for row in rows
    ):
        raise live_demo.LiveServiceError("SQL payment history returned invalid metadata.")
    return {
        "status": "collected", "windowMinutes": 90, "truncated": len(rows) > 100,
        "events": [{
            "caller": row[0], "submittedAt": row[1], "status": row[2],
            "statementId": str(UUID(str(row[3]))),
            "containsAuthorizedLiteral": bool(row[4]),
            "containsSuccessLiteral": bool(row[5]),
            "containsRetrySuccessLiteral": bool(row[6]),
        } for row in rows[:100]],
        "limitation": (
            "Literal presence does not prove a predicate or identify a native request; "
            "parameterized values and SQL without the table name are not captured."
        ),
    }


def _sql_table_security(cursor):
    cursor.execute(
        "SELECT "
        "(SELECT COUNT_BIG(*) FROM sys.security_predicates AS p "
        "JOIN sys.security_policies AS s ON s.object_id = p.object_id "
        "WHERE s.is_enabled = 1 AND p.target_object_id IN "
        "(OBJECT_ID('dbo.workshop_orders'), OBJECT_ID('dbo.workshop_payments'))), "
        "(SELECT COUNT_BIG(*) FROM sys.database_permissions "
        "WHERE class = 1 AND state = 'D' AND permission_name = 'SELECT' AND major_id IN "
        "(OBJECT_ID('dbo.workshop_orders'), OBJECT_ID('dbo.workshop_payments')))"
    )
    row = cursor.fetchone()
    if row is None or len(row) != 2 or any(type(value) is not int or value < 0 for value in row):
        raise live_demo.LiveServiceError("SQL table-security inspection returned invalid counts.")
    return {
        "status": "collected", "enabledSecurityPredicateCount": row[0], "explicitTableOrColumnSelectDenyCount": row[1],
        "limitation": "SQL catalog metadata for orders/payments only; not SQL mode or native effective-user verification.",
    }


def _sql_source_metadata(cursor):
    tables = sorted(f"workshop_{name}" for name in FILES)
    cursor.execute(
        "SELECT requested.name, "
        "HAS_PERMS_BY_NAME('dbo.' + requested.name, 'OBJECT', 'SELECT'), "
        "HAS_PERMS_BY_NAME('dbo.' + requested.name, 'OBJECT', 'VIEW DEFINITION'), "
        "COUNT(c.column_id) FROM (" +
        " UNION ALL ".join("SELECT CAST(? AS nvarchar(128)) AS name" for _ in tables) +
        ") AS requested LEFT JOIN sys.schemas AS s ON s.name = 'dbo' "
        "LEFT JOIN sys.tables AS t ON t.schema_id = s.schema_id AND t.name = requested.name "
        "LEFT JOIN sys.columns AS c ON c.object_id = t.object_id "
        "GROUP BY requested.name ORDER BY requested.name",
        tuple(tables),
    )
    rows = cursor.fetchall()
    if not isinstance(rows, list) or len(rows) != len(tables) or any(
        len(row) != 4 or row[0] != name or any(value not in (0, 1, None) for value in row[1:3])
        or type(row[3]) is not int or row[3] < 0
        for row, name in zip(rows, tables)
    ):
        raise live_demo.LiveServiceError("Selected-source SQL metadata was invalid or incomplete.")
    return {
        "status": "collected", "tables": [{
            "table": row[0], "canSelect": row[1], "canViewDefinition": row[2], "visibleColumnCount": row[3],
        } for row in rows],
        "limitation": "Catalog visibility/permission functions only; no business rows or native delegated execution.",
    }


def _sql_query_principal(cursor, query):
    claims = auth.token_claims(fabric_graph._token(query))
    user = str(UUID(os.environ.get("IQ_WORKIQ_USER_OID", "")))
    if claims.get("tid") != query.tenant or claims.get("oid") != user:
        raise auth.AzureContextError("SQL metadata principal lookup requires the pinned query-user object ID.")
    cursor.execute(
        "SELECT name, type FROM sys.database_principals "
        "WHERE sid = CONVERT(varbinary(16), CONVERT(uniqueidentifier, ?))",
        (user,),
    )
    rows = cursor.fetchall()
    if not isinstance(rows, list) or len(rows) > 1 or any(
        len(row) != 2 or not isinstance(row[0], str) or not row[0] or row[1] != "E" for row in rows
    ):
        raise live_demo.LiveServiceError("SQL did not return an unambiguous external query-user principal.")
    return rows[0][0] if rows else None


def _sql_principal_state(cursor, query):
    principal = _sql_query_principal(cursor, query)
    counts = (0, 0, 0)
    if principal is not None:
        cursor.execute(
            "SELECT (SELECT COUNT(*) FROM sys.database_permissions AS p "
            "JOIN sys.database_principals AS u ON u.principal_id = p.grantee_principal_id WHERE u.name = ?), "
            "(SELECT COUNT(*) FROM sys.database_role_members AS m "
            "JOIN sys.database_principals AS u ON u.principal_id = m.member_principal_id WHERE u.name = ?), "
            "(SELECT COUNT(*) FROM sys.database_permissions AS p "
            "JOIN sys.database_principals AS u ON u.principal_id = p.grantee_principal_id "
            "WHERE u.name = ? AND p.class = 0 AND p.permission_name = 'CONNECT' AND p.state = 'G')",
            (principal, principal, principal),
        )
        counts = cursor.fetchone()
        if counts is None or len(counts) != 3 or any(type(value) is not int or value < 0 for value in counts):
            raise live_demo.LiveServiceError("SQL principal permission/membership counts were invalid.")
    return {
        "status": "collected", "existingExplicitPrincipal": principal is not None,
        "explicitPermissionCount": counts[0], "explicitRoleMembershipCount": counts[1],
        "explicitConnectGrantCount": counts[2],
        "limitation": "Explicit principal/catalog entries only; not inherited item/group permissions or native identity.",
    }


def _sql_metadata_grants(cursor, principal):
    tables = sorted(f"workshop_{name}" for name in FILES)
    cursor.execute(
        "SELECT t.name, p.state FROM sys.database_permissions AS p "
        "JOIN sys.tables AS t ON t.object_id = p.major_id "
        "JOIN sys.schemas AS s ON s.schema_id = t.schema_id "
        "JOIN sys.database_principals AS u ON u.principal_id = p.grantee_principal_id "
        "WHERE u.name = ? AND p.class = 1 "
        "AND p.permission_name = 'VIEW DEFINITION' AND s.name = 'dbo' AND t.name IN (" +
        ", ".join("?" for _ in tables) + ") ORDER BY t.name",
        (principal, *tables),
    )
    rows = cursor.fetchall()
    if not isinstance(rows, list) or len({row[0] for row in rows if len(row) == 2}) != len(rows) or any(
        len(row) != 2 or row[0] not in tables or row[1] not in {"G", "W", "D", "R"} for row in rows
    ):
        raise live_demo.LiveServiceError("SQL metadata-grant state was invalid or ambiguous.")
    return dict(rows)


def sql_metadata_trial(knowledge, operator, query, operation, report):
    """Temporarily compare object-level metadata access through the original native invocation."""
    try:
        import mssql_python
    except ImportError as error:
        raise live_demo.LiveServiceError("Install the existing SQL dependencies before this metadata trial.") from error
    if (
        operator.tenant != query.tenant or operator.account == query.account
        or knowledge.sql_agent.artifact != str(UUID(os.environ.get("FABRIC_LAKEHOUSE_ID", "")))
    ):
        raise auth.AzureContextError("SQL metadata trials require distinct pinned users and the saved source Lakehouse.")
    foundry_data_agent.verify_target(operator, knowledge.sql_agent)
    server, database = run_track4_demo._fabric_ready(operator)
    result = report["sqlMetadataTrial"] = {
        "status": "incomplete", "permission": "VIEW DEFINITION",
        "tableCount": len(FILES), "businessRowsReadLocally": False, "writeAttempted": False,
        "rollbackStatus": "not-needed",
        "limitation": "Temporary VIEW DEFINITION only; Fabric can retain its auto-created SQL principal/CONNECT after revocation.",
    }

    def connect(identity):
        return mssql_python.connect(
            f"Server={server};Database={database};Encrypt=yes;TrustServerCertificate=no;",
            timeout=30, token_provider=identity, autocommit=True,
        )

    def checked_cursor(connection, identity):
        cursor = connection.cursor()
        cursor.execute("SELECT SUSER_SNAME(), DB_NAME()")
        row = cursor.fetchone()
        if row is None or len(row) != 2 or live_demo._normalize_identity(row[0]) != identity.account or row[1] != database:
            raise auth.AzureContextError("SQL metadata trial did not confirm the pinned identity and database.")
        return cursor

    try:
        with connect(operator) as connection:
            result["stage"] = "operator-identity"
            cursor = checked_cursor(connection, operator)
            result["stage"] = "query-principal"
            principal = _sql_query_principal(cursor, query)
            result["explicitPrincipalExistedBefore"] = principal is not None
            name = principal or query.account
            result["stage"] = "principal-name-collision-check"
            cursor.execute("SELECT COUNT(*) FROM sys.database_principals WHERE name = ?", (name,))
            named = cursor.fetchone()
            if named is None or len(named) != 1 or named[0] != (1 if principal else 0):
                raise auth.AzureContextError("A different SQL principal already uses the query-user name.")
            result["stage"] = "existing-metadata-grants"
            if _sql_metadata_grants(cursor, name):
                raise live_demo.LiveServiceError("Existing explicit metadata permissions must not be overwritten by this trial.")
            with connect(query) as query_connection:
                result["stage"] = "query-user-before"
                before = _sql_source_metadata(checked_cursor(query_connection, query))
            if any(row["canSelect"] != 1 or row["canViewDefinition"] != 0 for row in before["tables"]):
                raise live_demo.LiveServiceError("This trial requires existing table SELECT and no effective VIEW DEFINITION.")
            quoted = "[" + name.replace("]", "]]") + "]"
            tables = sorted(f"workshop_{key}" for key in FILES)
            try:
                result["stage"] = "grant-metadata"
                result.update(writeAttempted=True, rollbackStatus="pending")
                report["cloudChanges"] = True
                cursor.execute("\n".join(
                    f"GRANT VIEW DEFINITION ON OBJECT::[dbo].[{table}] TO {quoted};" for table in tables
                ))
                if _sql_query_principal(cursor, query) != name or _sql_metadata_grants(cursor, name) != dict.fromkeys(tables, "G"):
                    raise live_demo.LiveServiceError("SQL did not confirm the exact pinned principal and metadata-only grants.")
                with connect(query) as query_connection:
                    result["stage"] = "query-user-grant-readback"
                    after = _sql_source_metadata(checked_cursor(query_connection, query))
                result["actualQueryUserMetadataGrantEffective"] = all(
                    row["canViewDefinition"] == 1 for row in after["tables"]
                )
                if not result["actualQueryUserMetadataGrantEffective"]:
                    raise live_demo.LiveServiceError("The SQL metadata grant did not become effective for the actual query user.")
                result["stage"] = "native-invocation"
                value = operation()
                result["status"] = "collected"
                return value
            finally:
                observed = _sql_metadata_grants(cursor, name)
                if any(state != "G" for state in observed.values()):
                    result["rollbackStatus"] = "blocked-concurrent-permission-change"
                    raise live_demo.LiveServiceError("Metadata grant state changed; refusing to revoke unrelated permissions.")
                if observed:
                    cursor.execute("\n".join(
                        f"REVOKE VIEW DEFINITION ON OBJECT::[dbo].[{table}] FROM {quoted};" for table in sorted(observed)
                    ))
                if _sql_metadata_grants(cursor, name):
                    raise live_demo.LiveServiceError("SQL metadata-grant rollback could not be verified.")
                result["rollbackStatus"] = "restored-and-verified"
                result["explicitPrincipalExistsAfter"] = _sql_query_principal(cursor, query) is not None
    except mssql_python.Error as error:
        message = str(error)
        result["sqlError"] = {
            "sqlStates": sorted(set(re.findall(r"\[([A-Z0-9]{5})\]", message))),
            "nativeErrorCodes": sorted(set(re.findall(r"\(([0-9]{3,8})\)", message))),
            "indicators": [label for label, pattern in (
                ("unsupported", r"not supported|unsupported"),
                ("permission-denied", r"denied|not authorized"),
                ("syntax", r"syntax|incorrect"),
                ("collation", r"collation"),
                ("identity-resolution", r"principal|user.+not.+found"),
            ) if re.search(pattern, message, re.IGNORECASE)],
        }
        raise live_demo.LiveServiceError(
            f"SQL metadata trial failed at {result['stage']}; native error codes: " +
            ", ".join(result["sqlError"]["nativeErrorCodes"])
        ) from error


def _sql_security_check(knowledge, operator, query, report):
    try:
        import mssql_python
    except ImportError as error:
        raise live_demo.LiveServiceError("Install the existing requirements.txt dependencies for SQL security checks.") from error
    if knowledge.sql_agent.artifact != str(UUID(os.environ.get("FABRIC_LAKEHOUSE_ID", ""))):
        raise auth.AzureContextError("SQL security checks require the exact SQL Data Agent's Lakehouse.")
    foundry_data_agent.verify_target(operator, knowledge.sql_agent)
    server, database = run_track4_demo._fabric_ready(operator)
    checks = report["sqlSecurityCheck"] = {
        "businessRowsRead": False, "permissionsChanged": False, "callers": {},
        "limitation": "Direct authorization metadata only; not native OBO, business SQL or a replacement for either native check.",
    }
    statement = (
        "SELECT SUSER_SNAME(), DB_NAME(), "
        "HAS_PERMS_BY_NAME('dbo.workshop_orders', 'OBJECT', 'SELECT'), "
        "HAS_PERMS_BY_NAME('dbo.workshop_payments', 'OBJECT', 'SELECT'), "
        "IS_ROLEMEMBER('db_datareader')"
    )
    for label, identity in (("fabricOperator", operator), ("queryUser", query)):
        try:
            with mssql_python.connect(
                f"Server={server};Database={database};Encrypt=yes;TrustServerCertificate=no;",
                timeout=30, token_provider=identity,
            ) as connection:
                cursor = connection.cursor()
                cursor.execute(statement)
                row = cursor.fetchone()
                if (
                    row is None or len(row) != 5
                    or live_demo._normalize_identity(row[0]) != identity.account
                    or row[1] != database
                    or any(value not in (0, 1, None) for value in row[2:])
                ):
                    raise auth.AzureContextError("SQL security checks did not confirm the pinned caller/database and permissions.")
                checks["callers"][label] = {
                    "status": "collected", "identityAndDatabaseConfirmed": True,
                    "canSelectOrders": row[2], "canSelectPayments": row[3], "isDatareader": row[4],
                }
                checks["callers"][label]["selectedSourceMetadata"] = _sql_source_metadata(cursor)
                if label == "fabricOperator":
                    for key, inspect in (
                        ("executionHistory", lambda: _sql_execution_history(cursor, operator, query)),
                        ("paymentStatementHistory", lambda: _sql_payment_history(cursor, operator, query)),
                        ("tableSecurity", lambda: _sql_table_security(cursor)),
                        ("metadataPrincipal", lambda: _sql_principal_state(cursor, query)),
                    ):
                        try:
                            checks[key] = inspect()
                        except mssql_python.Error as error:
                            checks[key] = {
                                "status": "unavailable", "error": "Existing SQL security-context metadata could not be collected.",
                                "nativeErrorCodes": sorted(set(re.findall(r"\(([0-9]{3,8})\)", str(error)))),
                            }
        except mssql_python.Error as error:
            message = str(error)
            checks["callers"][label] = {
                "status": "unavailable", "error": "SQL login or authorization metadata check failed.",
                "sqlStates": sorted(set(re.findall(r"\[([A-Z0-9]{5})\]", message))),
                "nativeErrorCodes": sorted(set(re.findall(r"\(([0-9]{3,8})\)", message))),
                "permissionDenied": bool(re.search(r"denied|login failed|not authorized", message, re.IGNORECASE)),
            }
    if any(value["status"] != "collected" for value in checks["callers"].values()):
        raise live_demo.LiveServiceError("SQL authorization metadata is unavailable for one or more pinned callers.")
    if any(checks.get(key, {}).get("status") != "collected" for key in (
        "executionHistory", "tableSecurity", "metadataPrincipal",
    )):
        raise live_demo.LiveServiceError("SQL permission functions returned, but security-context collection is incomplete.")


def run(*, apply, report, onelake_tables=False, refresh_sql_metadata=False, sql_security_check=False):
    knowledge = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    workspace = str(UUID(knowledge.sql_agent.workspace))
    if workspace != str(UUID(os.environ.get("FABRIC_WORKSPACE_ID", ""))):
        raise auth.AzureContextError("The SQL source does not use the saved Fabric workspace.")
    operator = auth.require_fabric_identity()
    query = run_track4_demo._agent_query_identity(knowledge.workiq)
    if operator.tenant != query.tenant or operator.account == query.account:
        raise auth.AzureContextError("Fabric access requires distinct pinned users in the same tenant.")
    query_token = fabric_graph._token(query)
    claims = auth.token_claims(query_token)
    try:
        user = str(UUID(os.environ.get("IQ_WORKIQ_USER_OID", "")))
    except ValueError as error:
        raise auth.AzureContextError("Set the verified IQ_WORKIQ_USER_OID before granting workspace access.") from error
    if claims.get("tid") != operator.tenant or claims.get("oid") != user:
        raise auth.AzureContextError("The signed-in query user does not match the saved tenant and object ID.")
    token = fabric_graph._token(operator)
    root = f"{fabric_graph.FABRIC_API}/v1/workspaces/{workspace}"
    item = live_demo._json_request(root, token=token, no_redirect=True, expected_status=200)
    if not isinstance(item, dict) or item.get("id") != workspace or item.get("type") != "Workspace":
        raise live_demo.LiveServiceError("Fabric did not confirm the saved workspace.")
    url = root + "/roleAssignments"
    existing = next((row for row in _assignments(url, token) if row[1:3] == (user, "User")), None)
    report.update(
        workspaceId=workspace, queryUserIdentityConfirmed=True, requestedRole="Viewer",
        existingRole=existing[3] if existing else None,
        scope="All items in the saved demo workspace; SQL ReadData, not Spark ReadAll or write access.",
        action="preserve-existing-role" if existing else "add-workspace-viewer",
    )
    table_plan = _table_reader_plan(
        knowledge, operator, token, user, operator.tenant, report,
    ) if onelake_tables else None
    refresh_plan = _sql_metadata_plan(knowledge, operator, token, report) if refresh_sql_metadata else None
    if sql_security_check:
        _sql_security_check(knowledge, operator, query, report)
    if not apply:
        report["status"] = "planned"
        return
    if existing is None:
        report.update(writeAttempted=True, cloudChanges=None)
        created = live_demo._json_request(
            url, method="POST", token=token, no_redirect=True, expected_status=201,
            body={"principal": {"id": user, "type": "User"}, "role": "Viewer"},
        )
        report["cloudChanges"] = True
        row = _assignment(created)
        if row[1:] != (user, "User", "Viewer"):
            raise live_demo.LiveServiceError("Fabric did not confirm the exact requested Viewer assignment.")
    observed = next((row for row in _assignments(url, token) if row[1:3] == (user, "User")), None)
    if observed is None or observed[3] != (existing[3] if existing else "Viewer"):
        raise live_demo.LiveServiceError("Workspace role readback did not confirm the expected assignment.")
    if table_plan is not None:
        _apply_table_reader(table_plan, token, report)
    if refresh_plan is not None:
        _refresh_sql_metadata(refresh_plan, token, report)
    report.update(status="succeeded", roleAssignmentVerified=True, confirmedRole=observed[3])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="Apply missing Viewer, explicitly selected Tables reads and/or selected metadata refresh.")
    parser.add_argument("--onelake-tables", action="store_true",
                        help="Also grant this user Read on Tables only in the existing SQL source Lakehouse.")
    parser.add_argument("--refresh-sql-metadata", action="store_true",
                        help="Refresh selected workshop SQL metadata without recreating tables or changing security mode.")
    parser.add_argument("--sql-security-check", action="store_true",
                        help="Inspect pinned SQL identities/permissions and existing security/history metadata; no business rows.")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {
        "mode": "fabric-query-user-access", "status": "blocked", "cloudChanges": False,
        "writeAttempted": False, "acceptanceEligible": False, "fullDemoVerified": False,
    }
    try:
        run(apply=args.apply, report=report, onelake_tables=args.onelake_tables,
            refresh_sql_metadata=args.refresh_sql_metadata, sql_security_check=args.sql_security_check)
    except run_track4_demo.OPERATION_ERRORS as error:
        report.update(status="blocked", error=str(error))
    path = args.output_dir / "access.json"
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(json.dumps({"status": report["status"], "cloudChanges": report["cloudChanges"],
                      "fullDemoVerified": False, "report": str(path)}))
    return 0 if report["status"] in {"planned", "succeeded"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
