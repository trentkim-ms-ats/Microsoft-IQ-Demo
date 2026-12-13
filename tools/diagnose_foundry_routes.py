"""Read existing Foundry routing metadata and bounded, content-free account telemetry."""

import argparse
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from tools import azure_demo_auth as auth, fabric_graph, foundry_agent, foundry_knowledge, live_demo
from tools import diagnose_fabric_caller, provision_fabric_capacity, provision_foundry_iq, run_track4_demo


def queries(target, request_ids=()):
    account = target.resource_id.rsplit("/projects/", 1)[0]
    project = target.resource_id.rsplit("/", 1)[1]
    source = (
        "AzureDiagnostics\n"
        "| where TimeGenerated > ago(12h)\n"
        f"| where _ResourceId =~ '{account}'\n"
        "| extend p=parse_json(properties_s)\n"
        f"| where tostring(p.modelDeploymentName) == '{target.model}' "
        f"or tostring(p.path) startswith '/api/projects/{project}/'\n"
    )
    if request_ids:
        identifiers = [str(UUID(value)) for value in request_ids]
        source += "| where CorrelationId in (" + ",".join(f"'{value}'" for value in identifiers) + ")\n"
    return {
        "requestUsage": source + (
            "| project TimeGenerated, Category, OperationName, CorrelationId, ResultSignature, DurationMs,\n"
            "    Path=tostring(p.path), Model=tostring(p.modelName), ModelVersion=tostring(p.modelVersion),\n"
            "    StreamType=tostring(p.streamType), PromptTokens=tolong(p.promptTokens),\n"
            "    CompletionTokens=tolong(p.completionTokens), GeneratedTokens=tolong(p.generatedTokens),\n"
            "    PromptTokenDetails=p.promptTokens, GeneratedTokenDetails=p.generatedTokens,\n"
            "    FirstTokenMs=tolong(p.timeToFirstTokenMs), LastTokenMs=tolong(p.timeToLastTokenMs)\n"
            "| order by TimeGenerated desc\n| take 500"
        ),
        "availableFields": source + (
            "| summarize arg_max(TimeGenerated, properties_s) by Category, OperationName\n"
            "| project Category, OperationName, Keys=bag_keys(parse_json(properties_s))\n| take 50"
        ),
    }


def _tables(response):
    tables = response.get("tables") if isinstance(response, dict) else None
    if not isinstance(tables, list):
        raise live_demo.LiveServiceError("Telemetry did not return valid tables.")
    if response.get("error"):
        raise live_demo.LiveServiceError("Telemetry returned a partial query error; results are not complete.")
    return tables


def _search_diagnostic_destinations(operator):
    target = provision_foundry_iq.Target.from_environment()
    identity = auth.search_identity(operator)
    token = identity.token(scope="https://management.azure.com/.default", subscription=target.subscription)
    response = live_demo._json_request(
        "https://management.azure.com" + target.search_id
        + "/providers/Microsoft.Insights/diagnosticSettings?api-version=2021-05-01-preview",
        token=token, no_redirect=True, expected_status=200,
    )
    settings = response.get("value") if isinstance(response, dict) else None
    if not isinstance(settings, list) or response.get("nextLink") or any(
        not isinstance(item, dict) or not isinstance(item.get("properties"), dict)
        or not isinstance(item["properties"].get("logs", []), list)
        or any(not isinstance(log, dict) for log in item["properties"].get("logs", []))
        for item in settings
    ):
        raise live_demo.LiveServiceError("Search diagnostic destinations were invalid or incomplete.")
    return {"resourceId": target.search_id, "settings": [
        {"workspaceId": item["properties"].get("workspaceId"),
         "storageConfigured": bool(item["properties"].get("storageAccountId")),
         "eventHubConfigured": bool(item["properties"].get("eventHubAuthorizationRuleId")),
         "logs": [{key: log.get(key) for key in ("category", "categoryGroup", "enabled")}
                  for log in item["properties"].get("logs", [])]}
        for item in settings
    ]}


def _fabric_source_access(operator):
    """Compare metadata visibility, not SQL execution or effective table permissions."""
    knowledge = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    identities = {
        "fabricOperator": auth.ontology_identity(operator),
        "queryUser": run_track4_demo._agent_query_identity(knowledge.workiq),
    }
    base = fabric_graph.FABRIC_API
    workspace = knowledge.sql_agent.workspace
    resources = {
        "workspace": (f"/v1/workspaces/{workspace}", workspace),
        "sqlDataAgent": (f"/v1/workspaces/{workspace}/dataAgents/{knowledge.sql_agent.agent}",
                         knowledge.sql_agent.agent),
        "lakehouse": (f"/v1/workspaces/{workspace}/lakehouses/{knowledge.sql_agent.artifact}",
                      knowledge.sql_agent.artifact),
    }
    result, claims = {}, {}
    for label, identity in identities.items():
        row = result[label] = {"metadata": {}}
        try:
            token = identity.token(resource=base)
            claim = auth.token_claims(token)
            claims[label] = (claim.get("tid"), claim.get("appid") or claim.get("azp"),
                             tuple(sorted(str(claim.get("scp", "")).split())))
            row["token"] = {"status": "acquired", "delegated": bool(claim.get("scp"))}
        except run_track4_demo.OPERATION_ERRORS as error:
            row["token"] = {"status": "unavailable", "error": str(error)}
            continue
        for name, (path, expected_id) in resources.items():
            try:
                payload = live_demo._json_request(
                    base + path, token=token, no_redirect=True, expected_status=200,
                )
                if not isinstance(payload, dict) or payload.get("id") != expected_id:
                    raise live_demo.LiveServiceError("Fabric metadata did not confirm the requested resource.")
                row["metadata"][name] = {"status": "readable"}
            except run_track4_demo.OPERATION_ERRORS as error:
                row["metadata"][name] = {
                    "status": "unavailable", "httpStatus": getattr(error, "status", None), "error": str(error),
                }
    result["sameTenantClientAndScopes"] = (
        len(claims) == 2 and claims["fabricOperator"] == claims["queryUser"]
        and all(claims["queryUser"])
    )
    result["limitation"] = (
        "Metadata visibility does not prove SQL table read permission, native MCP delegation, "
        "or source execution. No query or permission change was performed."
    )
    return result


def _fabric_ai_settings(operator):
    """Read AI eligibility switches, not arbitrary tenant settings or group members."""
    identity = auth.ontology_identity(operator)
    token = fabric_graph._token(identity)
    knowledge = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    workspace = live_demo._json_request(
        f"{fabric_graph.FABRIC_API}/v1/workspaces/{knowledge.sql_agent.workspace}",
        token=token, no_redirect=True, expected_status=200,
    )
    if not isinstance(workspace, dict) or workspace.get("id") != knowledge.sql_agent.workspace:
        raise live_demo.LiveServiceError("AI settings did not confirm the requested Fabric workspace.")
    capacity = str(UUID(workspace.get("capacityId", "")))
    result = {}
    for label, path in (
        ("tenant", "/v1/admin/tenantsettings"),
        ("capacityOverrides", f"/v1/admin/capacities/{capacity}/delegatedTenantSettingOverrides"),
    ):
        try:
            page = live_demo._json_request(
                fabric_graph.FABRIC_API + path, token=token, no_redirect=True, expected_status=200,
            )
            if (
                not isinstance(page, dict) or not isinstance(page.get("value"), list)
                or page.get("continuationToken") or page.get("continuationUri") or page.get("nextLink")
            ):
                raise live_demo.LiveServiceError("AI settings were invalid or partial; eligibility is unconfirmed.")
            settings = []
            for item in page["value"]:
                if not isinstance(item, dict):
                    raise live_demo.LiveServiceError("AI settings returned an invalid setting.")
                name = item.get("settingName")
                if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,100}", name):
                    raise live_demo.LiveServiceError("AI settings returned an invalid setting name.")
                if not re.search(r"copilot|openai|data.?agent|aiskill|agent.?365|observability",
                                 name + " " + str(item.get("title", "")),
                                 re.IGNORECASE):
                    continue
                groups = [item.get(key, []) for key in ("enabledSecurityGroups", "excludedSecurityGroups")]
                if type(item.get("enabled")) is not bool or any(not isinstance(group, list) for group in groups):
                    raise live_demo.LiveServiceError("AI eligibility returned invalid switch or group information.")
                settings.append({
                    "settingName": name, "enabled": item["enabled"],
                    "enabledGroupCount": len(groups[0]), "excludedGroupCount": len(groups[1]),
                    "delegateToCapacity": item.get("delegateToCapacity"),
                    "delegateToWorkspace": item.get("delegateToWorkspace"),
                })
            result[label] = {"status": "collected", "settings": settings}
        except run_track4_demo.OPERATION_ERRORS as error:
            result[label] = {"status": "unavailable", "error": str(error)}
    result["limitation"] = "Read-only switches do not prove group membership or successful user delegation."
    return result


def _caller_sign_ins(*, start=None, end=None, row_limit=30, operator=None):
    knowledge = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    identities = {"queryUser": run_track4_demo._agent_query_identity(knowledge.workiq)}
    if operator is not None:
        identities["fabricOperator"] = auth.ontology_identity(operator)
    end = end or datetime.now(timezone.utc)
    start = start or end - timedelta(minutes=90)
    if not start < end or end - start > timedelta(minutes=90):
        raise ValueError("Caller audit requires a positive window of at most 90 minutes.")
    if type(row_limit) is not int or not 1 <= row_limit <= 200:
        raise ValueError("Caller audit is limited to 200 rows.")
    since, until = (value.strftime("%Y-%m-%dT%H:%M:%SZ") for value in (start, end))
    result = {}
    for label, identity in identities.items():
        try:
            token = identity.token(scope="https://graph.microsoft.com/.default")
            claims = auth.token_claims(token)
            if claims.get("tid") != identity.tenant:
                raise ValueError("Sign-in inspection requires the pinned tenant.")
            user = str(UUID(claims.get("oid", "")))
            response = live_demo._json_request(
                "https://graph.microsoft.com/beta/auditLogs/signIns?" + urlencode({
                    "$filter": f"userId eq '{user}' and createdDateTime ge {since} "
                               f"and createdDateTime le {until} and "
                               "signInEventTypes/any(t:t eq 'nonInteractiveUser')",
                    "$top": str(row_limit),
                }), token=token, no_redirect=True, expected_status=200,
            )
            entries = response.get("value") if isinstance(response, dict) else None
            if not isinstance(entries, list) or any(
                not isinstance(item, dict) or item.get("userId") != user
                or not isinstance(item.get("status"), dict) or type(item["status"].get("errorCode")) is not int
                for item in entries
            ):
                raise live_demo.LiveServiceError("Caller sign-in metadata was invalid or included another user.")
            events = []
            for item in entries:
                resource = str(item.get("resourceDisplayName", ""))
                if not re.search(
                    r"search|fabric|power bi|azure ai|cognitive|sql|onelake", resource, re.IGNORECASE,
                ) and item["status"]["errorCode"] == 0:
                    continue
                resource_kind = next((name for name, pattern in (
                    ("fabric", r"fabric|power bi"), ("sql", r"sql"), ("onelake", r"onelake"),
                ) if re.search(pattern, resource, re.IGNORECASE)),
                    "ai-search" if re.search(r"search|azure ai|cognitive", resource, re.IGNORECASE) else "other")
                client = str(item.get("appDisplayName", ""))
                client_kind = next((name for name, pattern in (
                    ("azure-cli", r"^Microsoft Azure CLI$"), ("search", r"search"),
                    ("foundry-ai", r"foundry|cognitive|azure ai"), ("fabric", r"fabric|power bi"),
                ) if re.search(pattern, client, re.IGNORECASE)), "other")
                correlation = item.get("correlationId")
                ca_status = item.get("conditionalAccessStatus")
                events.append({
                    "createdAt": item.get("createdDateTime"),
                    "resourceKind": resource_kind, "clientKind": client_kind,
                    "correlationId": str(UUID(correlation)) if correlation else None,
                    "clientApplicationId": str(UUID(item["appId"])) if item.get("appId") else None,
                    "resourceApplicationId": str(UUID(item["resourceId"])) if item.get("resourceId") else None,
                    "conditionalAccessStatus": ca_status if ca_status in {"success", "failure", "notApplied"} else None,
                    "errorCode": item["status"]["errorCode"],
                    "signals": live_demo._http_error_diagnostics(json.dumps({"error": {
                        "message": str(item["status"].get("failureReason", "")),
                    }})),
                })
            result[label] = {"status": "collected", "truncated": bool(response.get("@odata.nextLink")),
                             "events": events}
        except run_track4_demo.OPERATION_ERRORS as error:
            result[label] = {"status": "unavailable", "error": str(error)}
            if isinstance(error, live_demo.LiveHttpError):
                result[label]["httpErrorDiagnostics"] = error.diagnostics
                result[label]["retryAfter"] = error.retry_after
    return {
        "apiVersion": "beta", "windowMinutes": (end - start).total_seconds() / 60,
        "start": since, "end": until, "rowLimitPerCaller": row_limit, "callers": result,
        "limitation": "Time-correlated token issuance is not a source execution trace or proof of the forwarded "
                      "token. Truncated or absent events cannot exclude other delegation failures.",
    }


def _request_sign_ins(tables, operator=None):
    starts, ends = [], []
    for table in tables:
        columns, rows = table.get("columns"), table.get("rows")
        if not isinstance(columns, list) or not isinstance(rows, list):
            raise ValueError("Request telemetry did not expose a valid time window.")
        names = [column.get("name") for column in columns if isinstance(column, dict)]
        if "TimeGenerated" not in names:
            continue
        index = names.index("TimeGenerated")
        duration_index = names.index("DurationMs") if "DurationMs" in names else None
        for row in rows:
            if not isinstance(row, list) or len(row) <= index or not isinstance(row[index], str):
                raise ValueError("Request telemetry returned an invalid timestamp.")
            timestamp = re.sub(
                r"\.([0-9]+)(?=Z|[+-])", lambda match: "." + match[1][:6].ljust(6, "0"), row[index],
            )
            value = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            if value.tzinfo is None:
                raise ValueError("Request telemetry timestamps must include the timezone.")
            duration = row[duration_index] if duration_index is not None and len(row) > duration_index else None
            if duration is not None and (type(duration) is not int or duration < 0):
                raise ValueError("Request telemetry returned an invalid duration.")
            if duration is not None and duration > 15 * 60 * 1000:
                raise ValueError("Request-scoped audit needs correlated telemetry within one 15-minute window.")
            starts.append(value - timedelta(milliseconds=duration or 0))
            ends.append(value)
    if not starts or max(ends) - min(starts) > timedelta(minutes=15):
        raise ValueError("Request-scoped audit needs correlated telemetry within one 15-minute window.")
    return _caller_sign_ins(start=min(starts) - timedelta(minutes=1),
                            end=max(ends) + timedelta(minutes=1), row_limit=200, operator=operator)


def run(request_ids=()):
    target = foundry_agent.AgentTarget.from_environment()
    identity = auth.require_separate_identity()
    foundry_agent.verify_target(identity, target)
    account = target.resource_id.rsplit("/projects/", 1)[0]
    subscription = account.split("/")[2]
    arm_token = identity.token(scope="https://management.azure.com/.default", subscription=subscription)

    def arm(path):
        return live_demo._json_request(
            "https://management.azure.com" + path, token=arm_token,
            no_redirect=True, expected_status=200,
        )

    report = {
        "mode": "foundry-internal-boundary-diagnostic", "status": "incomplete",
        "projectEndpoint": target.endpoint, "agent": target.name, "version": target.version,
        "model": target.model, "acceptanceEligible": False, "exactInternalComponentConfirmed": False,
        "requestIds": list(request_ids), "collectedAt": datetime.now(timezone.utc).isoformat(),
        "logWindowHours": 12, "logRowLimit": 500, "observations": {},
    }

    def observe(label, operation):
        try:
            result = operation()
            report["observations"][label] = {"status": "collected", "result": result}
            return result
        except run_track4_demo.OPERATION_ERRORS as error:
            report["observations"][label] = {"status": "unavailable", "error": str(error)}
            return None
        except (KeyError, TypeError) as error:
            report["observations"][label] = {"status": "unavailable", "error": f"Invalid service response shape: {error}"}
            return None

    def deployment():
        payload = arm(f"{account}/deployments/{target.model}?api-version=2025-06-01")
        props = payload["properties"]
        return {key: props.get(key) for key in ("model", "capabilities", "provisioningState")}

    def project_deployments():
        payload = target.request(identity, "/deployments?api-version=v1")
        selected = [item for item in payload["value"] if item.get("name") == target.model]
        if len(selected) != 1:
            raise ValueError("Project did not expose exactly one matching deployment.")
        return {key: selected[0].get(key) for key in ("name", "modelName", "modelVersion", "capabilities")}

    observe("accountDeployment", deployment)
    observe("projectDeployment", project_deployments)
    observe("projectConnections", lambda: [
        {"name": item.get("name"), "category": item.get("category"),
         "connectionType": item.get("type")}
        for item in target.request(identity, "/connections?api-version=v1")["value"]
    ])
    observe("searchDiagnosticDestinations", lambda: _search_diagnostic_destinations(identity))
    observe("fabricSourceAccess", lambda: _fabric_source_access(identity))
    observe("fabricAiSettings", lambda: _fabric_ai_settings(identity))
    observe("fabricCallerPolicies", lambda: diagnose_fabric_caller.run(identity))
    if not request_ids:
        observe("callerSignIns", _caller_sign_ins)
    settings = observe("diagnosticDestinations", lambda: [
        {"workspaceId": item["properties"].get("workspaceId"), "logs": [
            {key: log.get(key) for key in ("category", "categoryGroup", "enabled")}
            for log in item["properties"].get("logs", [])
        ]}
        for item in arm(account + "/providers/Microsoft.Insights/diagnosticSettings?api-version=2021-05-01-preview")["value"]
    ])
    for setting in (settings or [])[:2]:
        workspace = setting.get("workspaceId")
        if not workspace:
            continue

        def workspace_metadata():
            if not isinstance(workspace, str) or not re.fullmatch(
                rf"/subscriptions/{re.escape(subscription)}/resourceGroups/[A-Za-z0-9._()\-]+"
                r"/providers/Microsoft\.OperationalInsights/workspaces/[A-Za-z0-9_-]+", workspace, re.IGNORECASE,
            ):
                raise ValueError("Existing log workspace is not within the selected subscription.")
            payload = arm(workspace + "?api-version=2023-09-01")
            return {"resourceId": workspace, "workspaceId": str(UUID(payload["properties"]["customerId"]))}

        metadata = observe("logWorkspace", workspace_metadata)
        if metadata is None:
            continue
        workspace_id = metadata["workspaceId"]
        log_token = identity.token(resource="https://api.loganalytics.io", subscription=subscription)
        for label, query in queries(target, request_ids).items():
            if request_ids and label == "availableFields":
                continue
            print(f"\n{label} KQL:\n```kusto\n{query}\n```", flush=True)
            tables = observe(label, lambda query=query: _tables(live_demo._json_request(
                f"https://api.loganalytics.azure.com/v1/workspaces/{workspace_id}/query",
                method="POST", body={"query": query}, token=log_token,
                no_redirect=True, expected_status=200, timeout=120,
            )))
            if request_ids and label == "requestUsage" and tables is not None:
                observe("requestWindowCallerSignIns", lambda: _request_sign_ins(tables, identity))
        break

    def metrics():
        definitions = arm(account + "/providers/Microsoft.Insights/metricDefinitions?api-version=2018-01-01")
        wanted = {"AzureOpenAIRequests", "ProcessedPromptTokens", "GeneratedTokens"}
        available = {item["name"]["value"]: item for item in definitions["value"]
                     if item["name"]["value"] in wanted}
        if set(available) != wanted:
            raise ValueError("Account does not expose all required request/token metrics.")
        end = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        timespan = f"{(end - timedelta(hours=12)).strftime('%Y-%m-%dT%H:%M:%SZ')}/{end.strftime('%Y-%m-%dT%H:%M:%SZ')}"
        parameters = urlencode({
            "api-version": "2018-01-01", "metricnames": ",".join(sorted(wanted)),
            "timespan": timespan,
            "interval": "PT1H", "aggregation": "Total",
            "$filter": f"ModelDeploymentName eq '{target.model}' and ApiName eq '*'",
        })
        payload = arm(account + "/providers/Microsoft.Insights/metrics?" + parameters)
        if {item["name"]["value"] for item in payload["value"]} != wanted or any(
            item.get("errorCode") not in (None, "Success") for item in payload["value"]
        ):
            raise live_demo.LiveServiceError("Deployment metrics are missing or returned a per-metric error.")
        return {"timespan": timespan, "interval": "PT1H", "definitions": [
            {"name": name, "dimensions": [item["value"] for item in definition.get("dimensions", [])]}
            for name, definition in available.items()
        ], "values": payload["value"],
                "limitation": "Hourly aggregate metrics do not prove an individual request's inner engine execution."}

    observe("deploymentMetrics", metrics)
    return report


def run_capacity_history():
    target = provision_fabric_capacity.Target.from_environment()
    identity = auth.require_fabric_identity()
    token = identity.token(scope="https://management.azure.com/.default", subscription=target.subscription)
    end = datetime.now(timezone.utc)
    start = end - timedelta(hours=24)
    report = {
        "mode": "fabric-capacity-history-diagnostic", "status": "incomplete",
        "resourceId": target.resource_id, "collectedAt": end.isoformat(), "cloudChanges": False,
        "acceptanceEligible": False, "observations": {},
    }

    def get(path):
        return live_demo._json_request(
            "https://management.azure.com" + path, token=token, no_redirect=True, expected_status=200,
        )

    def state():
        item = get(target.resource_id + "?api-version=" + provision_fabric_capacity.API_VERSION)
        if str(item.get("id", "")).casefold() != target.resource_id.casefold():
            raise ValueError("Azure returned a different capacity resource.")
        return {"sku": item["sku"]["name"], "state": item["properties"]["state"],
                "provisioningState": item["properties"].get("provisioningState")}

    def health():
        item = get(target.resource_id +
                   "/providers/Microsoft.ResourceHealth/availabilityStatuses/current?api-version=2025-05-01")
        return {key: item["properties"].get(key) for key in ("availabilityState", "reasonType", "occurredTime")}

    def activity():
        path = f"/subscriptions/{target.subscription}/providers/Microsoft.Insights/eventtypes/management/values"
        parameters = urlencode({
            "api-version": "2015-04-01",
            "$filter": f"eventTimestamp ge '{start.strftime('%Y-%m-%dT%H:%M:%SZ')}' "
                       f"and eventTimestamp le '{end.strftime('%Y-%m-%dT%H:%M:%SZ')}' "
                       f"and resourceUri eq '{target.resource_id}'",
        })
        url, seen, events = "https://management.azure.com" + path + "?" + parameters, set(), []
        while url:
            parsed = urlsplit(url)
            if (
                parsed.scheme != "https" or parsed.netloc != "management.azure.com"
                or parsed.path.casefold() != path.casefold() or parsed.fragment or url in seen or len(seen) >= 10
            ):
                raise ValueError("Capacity activity pagination was invalid or exceeded the ten-page bound.")
            seen.add(url)
            payload = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
            if not isinstance(payload, dict) or not isinstance(payload.get("value"), list):
                raise ValueError("Azure did not return valid capacity activity events.")
            for item in payload["value"]:
                if str(item.get("resourceId", "")).casefold() != target.resource_id.casefold():
                    raise ValueError("Activity query returned an event outside the selected capacity.")
                claims = item.get("claims") or {}
                caller = item.get("caller") or claims.get("http://schemas.xmlsoap.org/ws/2005/05/identity/claims/upn")
                events.append({
                    "timestamp": item.get("eventTimestamp"), "operation": item.get("operationName", {}).get("value"),
                    "status": item.get("status", {}).get("value"), "subStatus": item.get("subStatus", {}).get("value"),
                    "correlationId": item.get("correlationId"), "operationId": item.get("operationId"),
                    "callerMatchesPinnedOperator": caller.casefold() == identity.account.casefold()
                    if isinstance(caller, str) else None,
                    "identityType": claims.get("idtyp"), "clientApplicationId": claims.get("appid"),
                })
            url = payload.get("nextLink")
            if url is not None and not isinstance(url, str):
                raise ValueError("Azure returned an invalid activity continuation link.")
        return {"start": start.isoformat(), "end": end.isoformat(), "events": events, "complete": True}

    def suspension_actor():
        events = report["observations"]["activity"]["result"]["events"]
        suspensions = sorted((item for item in events if
                              str(item["operation"]).casefold() == "microsoft.fabric/capacities/suspend/action"
                              and item["status"] == "Succeeded"), key=lambda item: item["timestamp"], reverse=True)
        if not suspensions or suspensions[0]["identityType"] != "app":
            raise ValueError("No successful application suspension was found in the selected activity window.")
        app_id = str(UUID(suspensions[0]["clientApplicationId"]))
        item = live_demo._json_request(
            f"https://graph.microsoft.com/v1.0/servicePrincipals(appId='{app_id}')?"
            + urlencode({"$select": "appId,displayName,servicePrincipalType"}),
            token=identity.token(scope="https://graph.microsoft.com/.default"),
            no_redirect=True, expected_status=200,
        )
        if item.get("appId") != app_id:
            raise ValueError("Directory lookup returned a different application.")
        return {key: item.get(key) for key in ("appId", "displayName", "servicePrincipalType")}

    for label, operation in (("resourceHealth", health), ("capacityState", state), ("activity", activity),
                             ("suspensionActor", suspension_actor)):
        try:
            report["observations"][label] = {"status": "collected", "result": operation()}
        except (*run_track4_demo.OPERATION_ERRORS, KeyError, TypeError) as error:
            report["observations"][label] = {"status": "unavailable", "error": str(error)}
    return report


def model_inventory(model):
    target = foundry_agent.AgentTarget.from_environment()
    identity = auth.require_separate_identity()
    foundry_agent.verify_target(identity, target)
    foundry_agent.verify_native_connection(identity, target)
    account = target.resource_id.rsplit("/projects/", 1)[0]
    subscription, group, name = account.split("/")[2], account.split("/")[4], account.rsplit("/", 1)[1]
    token = identity.token(scope="https://management.azure.com/.default", subscription=subscription)
    resource = live_demo._json_request(
        "https://management.azure.com" + account + "?api-version=2025-06-01",
        token=token, no_redirect=True, expected_status=200,
    )
    if str(resource.get("id", "")).casefold() != account.casefold() or not resource.get("location"):
        raise ValueError("Azure did not confirm the pinned answer account and its region.")
    models = identity.cli("cognitiveservices", "account", "list-models", "--name", name,
                          "--resource-group", group, "--subscription", subscription)
    deployments = identity.cli("cognitiveservices", "account", "deployment", "list", "--name", name,
                               "--resource-group", group, "--subscription", subscription)
    usages = identity.cli("cognitiveservices", "usage", "list", "--location", resource["location"],
                         "--subscription", subscription)
    if any(not isinstance(items, list) or any(not isinstance(item, dict) for item in items)
           for items in (models, deployments, usages)):
        raise ValueError("Azure returned an invalid model, deployment or quota collection.")
    available = [
        {key: item.get(key) for key in
         ("format", "name", "version", "isDefaultVersion", "lifecycleStatus", "capabilities", "skus")}
        for item in models if item.get("name") == model and item.get("format") == "OpenAI"
    ]
    return {
        "mode": "track4-model-inventory", "status": "incomplete", "acceptanceEligible": False, "cloudChanges": False,
        "accountId": account, "projectEndpoint": target.endpoint, "location": resource["location"],
        "requestedModel": model, "originalModel": target.model, "originalAgentVersion": target.version,
        "availableModels": available,
        "existingDeployments": [{
            "name": item.get("name"), "model": item.get("properties", {}).get("model"),
            "sku": item.get("sku"), "provisioningState": item.get("properties", {}).get("provisioningState"),
            "raiPolicyName": item.get("properties", {}).get("raiPolicyName"),
        } for item in deployments if item.get("name") in {model, target.model}
          or item.get("properties", {}).get("model", {}).get("name") in {model, target.model}],
        "quota": [{key: item.get(key) for key in ("name", "currentValue", "limit", "unit")}
                  for item in usages if model.casefold() in str(item.get("name", {}).get("value", "")).casefold()],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--request-id", type=UUID, action="append", default=[],
                        help="Restrict existing telemetry to a known correlation ID; repeat up to 20 times.")
    parser.add_argument("--capacity-history", action="store_true",
                        help="Read the pinned Fabric capacity state and its last 24 hours of activity, without resuming.")
    parser.add_argument("--model-inventory", metavar="MODEL",
                        help="Read the requested model's catalog, existing deployments and quota in the pinned answer account.")
    parser.add_argument("--published-sql-permissions", action="store_true",
                        help="Compare one direct published Fabric MCP SQL diagnostic as both pinned users.")
    parser.add_argument("--sql-probe", choices=foundry_agent.SQL_DIAGNOSTICS, default="sql-permissions",
                        help="With --published-sql-permissions, select an allowlisted read-only question.")
    args = parser.parse_args(argv)
    if len(args.request_id) > 20:
        parser.error("At most 20 request IDs may be queried.")
    if sum(bool(value) for value in (args.capacity_history, args.model_inventory,
                                     args.request_id, args.published_sql_permissions)) > 1:
        parser.error("Capacity, model inventory and request-ID diagnostics cannot be combined.")
    if args.sql_probe != "sql-permissions" and not args.published_sql_permissions:
        parser.error("--sql-probe requires --published-sql-permissions.")
    if args.model_inventory and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", args.model_inventory):
        parser.error("--model-inventory requires a model identifier.")
    args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        report = diagnose_fabric_caller.published_sql_permissions_probe(
            auth.require_separate_identity(), diagnostic=args.sql_probe,
        ) \
            if args.published_sql_permissions else model_inventory(args.model_inventory) if args.model_inventory else (
            run_capacity_history() if args.capacity_history else run(tuple(str(value) for value in args.request_id))
        )
    except run_track4_demo.OPERATION_ERRORS as error:
        report = {"status": "blocked", "acceptanceEligible": False,
                  "exactInternalComponentConfirmed": False, "error": str(error)}
    path = args.output_dir / "diagnostic.json"
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(json.dumps({"status": report["status"], "acceptanceEligible": False, "report": str(path)}))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
