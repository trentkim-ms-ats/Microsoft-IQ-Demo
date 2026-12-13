"""Plan or prepare Track 4 Data Agents, a five-source KB, and a Foundry Prompt Agent."""

import argparse
import copy
import json
import os
import re
import sys
import time
from dataclasses import replace
from types import SimpleNamespace
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from tools import azure_demo_auth as auth, env_config, fabric_graph, foundry_agent, foundry_data_agent
from tools import foundry_knowledge, foundry_ontology, live_demo, provision_foundry_iq as search

DEFAULTS = {
    "FOUNDRY_IQ_SQL_SOURCE": "iq-demo-sql", "FOUNDRY_IQ_GRAPH_SOURCE": "iq-demo-graph",
    "FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE": "iq-demo-agent-kb", "FOUNDRY_AGENT_NAME": "iq-demo-track4-native",
    "FOUNDRY_MCP_CONNECTION": "iq-demo-native-kb", "FOUNDRY_MCP_TRANSPORT": "native",
}


def native_values():
    subscription = str(UUID(os.environ["AZURE_OPENAI_SUBSCRIPTION"]))
    account, group = os.environ["AZURE_AI_ACCOUNT_NAME"], os.environ["AZURE_RESOURCE_GROUP"]
    project = os.environ.get("FOUNDRY_PROJECT_RESOURCE_ID", "").strip() or (
        f"/subscriptions/{subscription}/resourceGroups/{group}/providers/"
        f"Microsoft.CognitiveServices/accounts/{account}/projects/iq-track4"
    )
    return {
        "FOUNDRY_PROJECT_RESOURCE_ID": project,
        "FOUNDRY_PROJECT_ENDPOINT": os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "").strip() or (
            f"https://{account}.services.ai.azure.com/api/projects/{project.rsplit('/', 1)[-1]}"
        ),
    }


def _arm_resource(resource_id, token, *, body=None, api="2025-06-01"):
    url = f"{search.ARM}{resource_id}?api-version={api}"
    existing = search._optional(url, token)
    if existing is not None and body is not None and not search._definition_subset(existing, body):
        raise auth.AzureContextError(f"Existing native MCP resource differs; refusing to overwrite {resource_id}.")
    if existing is None:
        if body is None:
            raise auth.AzureContextError(f"Required native MCP parent resource is missing: {resource_id}.")
        _, status, _ = live_demo._json_request(
            url, token=token, method="PUT", body=body, no_redirect=True, with_metadata=True,
        )
        if status not in {200, 201, 202}:
            raise live_demo.LiveServiceError("Unexpected native resource creation status; inspect the named resource before retrying.")
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        current = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        if not isinstance(current, dict) or str(current.get("id", "")).casefold() != resource_id.casefold():
            raise auth.AzureContextError("Azure returned an invalid or different native resource.")
        props = current.get("properties")
        if not isinstance(props, dict):
            raise auth.AzureContextError("Azure returned invalid native resource properties.")
        state = props.get("provisioningState", "Succeeded")
        if state == "Succeeded":
            if body is not None and not search._definition_subset(current, body):
                raise auth.AzureContextError("Native MCP resource read-back differs from the reviewed configuration.")
            return current
        if state not in {"Creating", "Updating", "Accepted", "Running"}:
            raise live_demo.LiveServiceError(f"Native resource provisioning ended in {state!r}.")
        time.sleep(5)
    raise live_demo.LiveServiceError("Native resource is still pending; resume the same named resource.")


native_connection = foundry_agent.native_connection


def ensure_query_role(identity, target):
    subscription = target.resource_id.split("/")[2]
    scope = SimpleNamespace(subscription=subscription, model_subscription=subscription,
                            account_id=target.resource_id.rsplit("/projects/", 1)[0])
    user = str(UUID(os.environ["IQ_WORKIQ_USER_OID"]))
    search._ensure_role(scope, target.resource_id, user, "Foundry User", "User", identity)


def ensure_native_project(identity, target, service, original_env):
    if target.transport != "native":
        verify_project(identity, target)
        return
    subscription = target.resource_id.split("/")[2]
    token = identity.token(scope=f"{search.ARM}/.default", subscription=subscription)
    operator = str(UUID(auth.token_claims(token).get("oid", "")))
    parent = target.resource_id.rsplit("/projects/", 1)[0]
    account = _arm_resource(parent, token)
    patch = {}
    if account["properties"].get("allowProjectManagement") is not True:
        patch["properties"] = {"allowProjectManagement": True}
    if not account.get("identity"):
        patch["identity"] = {"type": "SystemAssigned"}
    if patch:
        _, status, _ = live_demo._json_request(
            f"{search.ARM}{parent}?api-version=2025-06-01",
            method="PATCH", body=patch, token=token, no_redirect=True, with_metadata=True,
        )
        if status not in {200, 202}:
            raise live_demo.LiveServiceError("Unexpected answer account PATCH status; inspect the same account before retrying.")
        account = _arm_resource(parent, token)
    if account["properties"].get("allowProjectManagement") is not True or not account.get("identity"):
        raise auth.AzureContextError("The answer account did not confirm project management and managed identity.")
    project = _arm_resource(target.resource_id, token, body={
        "location": account["location"], "identity": {"type": "SystemAssigned"},
        "properties": {"displayName": "Track 4 native KB agent"},
    })
    managed = project.get("identity")
    if not isinstance(managed, dict) or str(managed.get("tenantId", "")).lower() != identity.tenant:
        raise auth.AzureContextError("The project managed identity does not match the approved tenant.")
    principal = str(UUID(managed.get("principalId", "")))
    search._ensure_role(service, service.search_id, principal, "Search Index Data Reader", "ServicePrincipal", identity)
    scope = SimpleNamespace(subscription=subscription, model_subscription=subscription, account_id=parent)
    ensure_query_role(identity, target)
    search._ensure_role(scope, target.resource_id, operator, "Foundry User", "User", identity)
    connection = _arm_resource(
        f"{target.resource_id}/connections/{target.mcp_connection}", token,
        body=native_connection(target), api="2025-10-01-preview",
    )
    if connection["properties"].get("credentials"):
        raise auth.AzureContextError("The native managed-identity connection must not contain stored credentials.")
    verify_project(identity, target)
    env_config.save_confirmed_defaults({
        "FOUNDRY_PROJECT_RESOURCE_ID": target.resource_id, "FOUNDRY_PROJECT_ENDPOINT": target.endpoint,
        "FOUNDRY_MCP_ENDPOINT": target.mcp_endpoint, "FOUNDRY_MCP_CONNECTION": target.mcp_connection,
        "FOUNDRY_MCP_TRANSPORT": "native",
    }, original_env)


def verify_project(identity, target):
    token = identity.token(scope=f"{search.ARM}/.default", subscription=target.resource_id.split("/")[2])
    project = live_demo._json_request(
        f"{search.ARM}{target.resource_id}?api-version=2025-10-01-preview",
        token=token, no_redirect=True, expected_status=200,
    )
    props = project.get("properties") if isinstance(project, dict) else None
    endpoints = props.get("endpoints") if isinstance(props, dict) else None
    if (
        not isinstance(project, dict) or not isinstance(project.get("id"), str) or not isinstance(props, dict)
        or project["id"].casefold() != target.resource_id.casefold()
        or props.get("provisioningState") != "Succeeded" or not isinstance(endpoints, dict)
        or target.endpoint not in [value.rstrip("/") for value in endpoints.values() if isinstance(value, str)]
    ):
        raise auth.AzureContextError("Azure did not confirm the existing Foundry project and its endpoint.")
    account = target.resource_id.rsplit("/projects/", 1)[0]
    deployment = live_demo._json_request(
        f"{search.ARM}{account}/deployments/{target.model}?api-version=2025-06-01",
        token=token, no_redirect=True, expected_status=200,
    )
    deployment_props = deployment.get("properties") if isinstance(deployment, dict) else None
    if not isinstance(deployment_props, dict) or deployment_props.get("provisioningState") != "Succeeded":
        raise auth.AzureContextError("The answer model is not ready in the selected Foundry project's parent account.")


def _operation(operation, token):
    operation = str(UUID(operation))
    url = f"{fabric_graph.FABRIC_API}/v1/operations/{operation}"
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        state = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        if not isinstance(state, dict):
            raise live_demo.LiveServiceError("Invalid Fabric Data Agent creation operation.")
        status = state.get("status")
        if status == "Succeeded":
            return live_demo._json_request(url + "/result", token=token, no_redirect=True, expected_status=200)
        if status not in {"NotStarted", "Running"}:
            raise live_demo.LiveServiceError(f"Fabric Data Agent creation ended with status {status!r}.")
        time.sleep(5)
    raise live_demo.LiveServiceError("Fabric Data Agent creation is still pending; its operation ID is saved for resume.")


def _items(root, token):
    url = root + "/dataAgents"
    items = []
    seen = set()
    for _ in range(100):
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https" or parsed.netloc != "api.fabric.microsoft.com"
            or parsed.path != urlsplit(root + "/dataAgents").path or url in seen
        ):
            raise live_demo.LiveServiceError("Fabric returned an unsafe or repeated Data Agent continuation.")
        seen.add(url)
        page = live_demo._json_request(url, token=token, no_redirect=True, expected_status=200)
        if not isinstance(page, dict) or not isinstance(page.get("value"), list):
            raise live_demo.LiveServiceError("Fabric returned an invalid Data Agent list.")
        if any(not isinstance(item, dict) or not isinstance(item.get("id"), str)
               or not isinstance(item.get("displayName"), str) or item.get("type") != "DataAgent"
               for item in page["value"]):
            raise live_demo.LiveServiceError("Fabric returned an invalid Data Agent list item.")
        items.extend(page["value"])
        url = page.get("continuationUri")
        if not url:
            return items
        if not isinstance(url, str):
            raise live_demo.LiveServiceError("Fabric returned an invalid Data Agent continuation.")
    raise live_demo.LiveServiceError("Fabric Data Agent listing exceeded the bounded pagination limit.")


def _initial_sql_publish(token, root, target, original_env):
    from track1.workshop import FILES

    marker = "FABRIC_SQL_DATA_AGENT_INITIAL_PUBLISH"
    pending = f"pending:{target.agent}"
    inflight = f"inflight:{target.agent}"
    if os.environ.get(marker, "") != pending:
        raise auth.AzureContextError("Initial SQL Data Agent publication state is not pending for this item.")
    source_id, tables = foundry_data_agent.staging_sql_tables(token, target)
    expected = {f"workshop_{name}" for name in FILES}
    if set(tables) != expected:
        raise auth.AzureContextError("Staging does not expose every reviewed workshop table; no selection was changed.")
    selected = {}
    for name, variants in tables.items():
        available = [row for row in variants if row["state"] == "Available"]
        if len(available) != 1:
            raise auth.AzureContextError("A reviewed staging table has no unique available element; no selection was changed.")
        selected[name] = available[0]["id"]

    env_config.write_env_defaults(
        {marker: inflight}, environ=original_env, replace_existing={marker: pending},
    )
    os.environ[marker] = inflight
    endpoint = f"{root}/dataAgents/{target.agent}/staging/datasources/{source_id}/elements"
    for name, identifier in sorted(selected.items()):
        updated = live_demo._json_request(
            endpoint + "?" + urlencode({"id": identifier}), method="PATCH", token=token,
            body={"isSelected": True}, no_redirect=True, expected_status=200,
        )
        if (not isinstance(updated, dict) or updated.get("id") != identifier
                or updated.get("displayName") != name or updated.get("type") != "Table"
                or updated.get("isSelected") is not True or updated.get("state") != "Available"):
            raise live_demo.LiveServiceError("Staging table selection was not confirmed; inspect before retrying.")
    reread_source, reread = foundry_data_agent.staging_sql_tables(token, target)
    if reread_source != source_id or any(
        not any(row["id"] == identifier and row["selected"] and row["state"] == "Available"
                for row in reread.get(name, []))
        for name, identifier in selected.items()
    ):
        raise live_demo.LiveServiceError("Staging table selection changed before publication; inspect before retrying.")
    description = "Published workshop sql evidence for Track 4."
    published = live_demo._json_request(
        f"{root}/dataAgents/{target.agent}/staging/publish", method="POST", token=token,
        body={"publishedDescription": description}, no_redirect=True, expected_status=200,
    )
    if not isinstance(published, dict) or published.get("publishedDescription") != description:
        raise live_demo.LiveServiceError("Data Agent publication was not confirmed; inspect before retrying.")


def ensure_data_agents(identity, graph, original_env):
    fabric = auth.ontology_identity(identity)
    token = fabric.token(resource=fabric_graph.FABRIC_API)
    root = f"{fabric_graph.FABRIC_API}/v1/workspaces/{graph.workspace}"
    targets = []
    for kind, artifact, source_key, id_key in (
        ("sql", graph.lakehouse, "FOUNDRY_IQ_SQL_SOURCE", "FABRIC_SQL_DATA_AGENT_ID"),
        ("graph", graph.graph, "FOUNDRY_IQ_GRAPH_SOURCE", "FABRIC_GRAPH_DATA_AGENT_ID"),
    ):
        operation_key = id_key.replace("_ID", "_OPERATION_ID")
        marker_key = "FABRIC_SQL_DATA_AGENT_INITIAL_PUBLISH"
        agent_id = os.environ.get(id_key, "").strip()
        pending = os.environ.get(operation_key, "").strip()
        created = False
        if kind == "sql" and not agent_id and os.environ.get(marker_key, "").strip():
            raise auth.AzureContextError("Initial SQL publication state has no pinned agent; inspect before creating another.")
        display_name = f"IQ_Demo_Track4_{kind}_DataAgent"
        provisional = foundry_data_agent.DataAgentTarget(
            os.environ[source_key], agent_id, graph.workspace, artifact, kind,
        )
        artifact_item = live_demo._json_request(
            f"{root}/items/{artifact}", token=token, no_redirect=True, expected_status=200,
        )
        if (
            not isinstance(artifact_item, dict) or artifact_item.get("id") != artifact
            or artifact_item.get("workspaceId") != graph.workspace
            or artifact_item.get("type") != ("Lakehouse" if kind == "sql" else "GraphModel")
        ):
            raise auth.AzureContextError("The Data Agent source artifact was not confirmed.")
        expected = foundry_data_agent.definition(provisional, artifact_item.get("displayName"))
        if not agent_id:
            if pending:
                item = _operation(pending, token)
                created = True
            else:
                matches = [item for item in _items(root, token)
                           if isinstance(item, dict) and item.get("displayName") == display_name]
                if len(matches) > 1:
                    raise auth.AzureContextError("More than one Data Agent has the reserved demo name.")
                if matches:
                    item = matches[0]
                else:
                    item, status, headers = live_demo._json_request(
                        root + "/dataAgents", method="POST", token=token, no_redirect=True,
                        body={"displayName": display_name, "description": f"Track 4 {kind} knowledge source.",
                              "definition": expected}, with_metadata=True,
                    )
                    if status == 202:
                        operation = str(UUID({key.lower(): value for key, value in headers.items()}.get("x-ms-operation-id", "")))
                        env_config.save_confirmed_defaults({operation_key: operation}, original_env)
                        pending = operation
                        item = _operation(operation, token)
                    elif status != 201:
                        raise live_demo.LiveServiceError(f"Fabric Data Agent create returned HTTP {status}; no retry was issued.")
                    created = True
            if not isinstance(item, dict) or item.get("type") != "DataAgent" or item.get("workspaceId") != graph.workspace:
                raise live_demo.LiveServiceError("Fabric did not return the created Data Agent identity.")
            agent_id = str(UUID(item.get("id", "")))
            settings = {id_key: agent_id}
            if kind == "sql" and created:
                settings[marker_key] = f"pending:{agent_id}"
            env_config.save_confirmed_defaults(settings, original_env)
        target = replace(provisional, agent=agent_id)
        marker = os.environ.get(marker_key, "").strip() if kind == "sql" else ""
        if marker and marker != f"pending:{agent_id}":
            raise auth.AzureContextError(
                "Initial SQL Data Agent publication is uncertain or belongs to another item; inspect before retrying."
            )
        current = fabric_graph._read_definition(f"{root}/dataAgents/{agent_id}/getDefinition", token)
        if not isinstance(current, dict) or not (
            foundry_data_agent.matches_sql_definition(current.get("definition"), expected, target)
            if kind == "sql" else foundry_data_agent.matches_definition(current.get("definition"), expected)
        ):
            raise auth.AzureContextError("Existing Data Agent definition differs; refusing to overwrite it.")
        if marker:
            _initial_sql_publish(token, root, target, original_env)
        foundry_data_agent.verify_target(identity, target)
        if marker:
            inflight = f"inflight:{agent_id}"
            env_config.write_env_defaults(
                {marker_key: ""}, environ=original_env, replace_existing={marker_key: inflight},
            )
            os.environ[marker_key] = ""
        if pending:
            env_config.write_env_defaults(
                {operation_key: ""}, environ=original_env, replace_existing={operation_key: pending},
            )
            os.environ[operation_key] = ""
        targets.append(target)
    return targets


def _require_legacy_profile(target):
    if target.instruction_profile != "legacy":
        raise auth.AzureContextError("The json-markdown profile is local preview only; provisioning is disabled.")


def ensure_agent(identity, target, *, allow_new_version=False, change_report=None):
    _require_legacy_profile(target)
    if target.version:
        foundry_agent.verify_target(identity, target)
        return target.version
    existing = search._optional(
        target.endpoint + f"/agents/{target.name}/versions?api-version=v1",
        identity.token(scope="https://ai.azure.com/.default"),
    )
    versions, version = [], None
    if existing is not None:
        versions = existing.get("data") if isinstance(existing, dict) else None
        if not isinstance(versions, list):
            raise live_demo.LiveServiceError("Foundry returned an invalid agent version list.")
        if existing.get("has_more") is True or existing.get("nextLink"):
            raise live_demo.LiveServiceError("Foundry version listing is partial; pin a reviewed version explicitly.")
        if versions:
            matches = [item for item in versions if isinstance(item, dict) and foundry_agent.matches_definition(item.get("definition"), target.definition)
                       and item.get("status") == "active" and item.get("draft") is not True]
            if not matches and not allow_new_version:
                raise auth.AzureContextError("Existing agent has a different definition; choose a new agent name or a reviewed version.")
            if matches:
                version = matches[0].get("version")
    if version is None:
        if change_report is not None:
            change_report["cloudChanges"] = True
        created = target.request(identity, f"/agents/{target.name}/versions?api-version=v1", method="POST",
                                 body={"definition": target.definition, "metadata": {"iq-demo-definition": target.fingerprint}},
                                 status=200)
        version = created.get("version") if isinstance(created, dict) else None
        if change_report is not None:
            change_report["createdAgentVersion"] = version
    if not isinstance(version, str) or not version.isdecimal():
        raise live_demo.LiveServiceError("Foundry did not return a numeric agent version.")
    foundry_agent.verify_target(identity, replace(target, version=version))
    return version


def upgrade_native_agent(identity, original_env, previous_version):
    target = foundry_agent.AgentTarget.from_environment()
    _require_legacy_profile(target)
    if (
        target.transport != "native" or target.version != previous_version
        or "FOUNDRY_AGENT_VERSION" in original_env
    ):
        raise auth.AzureContextError("Native upgrade requires the exact current .env version and no process version override.")
    current = target.request(identity, f"/agents/{target.name}/versions/{previous_version}?api-version=v1")
    legacy_formats = [
        {"type": "json_object"},
        {
            "type": "json_schema", "name": "track4_answer", "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "scenarioId": {"type": "string", "enum": [f"Q{i}" for i in range(1, 6)]},
                    "answer": {"type": "string"},
                },
                "required": ["scenarioId", "answer"], "additionalProperties": False,
            },
        },
    ]
    if (
        not isinstance(current, dict) or current.get("name") != target.name
        or current.get("version") != previous_version or current.get("status") != "active"
        or current.get("draft") is True
        or not any(foundry_agent.matches_definition(
            current.get("definition"), {**target.definition, "text": {"format": output_format}},
        ) for output_format in legacy_formats)
    ):
        raise auth.AzureContextError("The pinned agent differs from the reviewed output-format version; no upgrade or role change was applied.")
    verify_project(identity, target)
    foundry_agent.verify_native_connection(identity, target)
    ensure_query_role(identity, target)
    version = ensure_agent(identity, replace(target, version=""), allow_new_version=True)
    env_config.write_env_defaults(
        {"FOUNDRY_AGENT_VERSION": version}, environ=original_env,
        replace_existing={"FOUNDRY_AGENT_VERSION": previous_version},
    )
    env_config.save_confirmed_defaults({"FOUNDRY_AGENT_VERSION": version}, original_env)
    return {"agent": target.name, "version": version, "previousVersion": previous_version,
            "transport": "native", "responseFormat": "text", "queryRole": "Foundry User",
            "roleScope": target.resource_id, "retrievalExecuted": False, "inferenceExecuted": False}


def repair_native_agent(identity, original_env, source_version, report):
    target = foundry_agent.AgentTarget.from_environment()
    _require_legacy_profile(target)
    if target.transport != "native" or "FOUNDRY_AGENT_VERSION" in original_env:
        raise auth.AzureContextError("Repair requires the saved native version pin without a process override.")
    source = replace(target, version=source_version)
    expected = copy.deepcopy(target.definition)
    expected["instructions"] = foundry_agent.INSTRUCTIONS.replace(foundry_agent.Q2_METRIC_INSTRUCTIONS, "")
    expected["tools"][0]["require_approval"] = "never"
    actual = source.request(identity, f"/agents/{source.name}/versions/{source.version}?api-version=v1")
    if (
        not isinstance(actual, dict) or actual.get("name") != source.name
        or actual.get("version") != source.version or actual.get("status") != "active"
        or actual.get("draft") is True
        or not foundry_agent.matches_definition(actual.get("definition"), expected)
    ):
        raise auth.AzureContextError("Source agent differs from the reviewed native repair baseline; no changes made.")
    verify_project(identity, target)
    foundry_agent.verify_native_connection(identity, target)
    report.update(sourceVersion=source_version, previousVersion=target.version,
                  agent=target.name, cloudChanges=False, localConfigurationChanged=False)
    version = ensure_agent(identity, replace(target, version=""), allow_new_version=True, change_report=report)
    report["verifiedAgentVersion"] = version
    env_config.write_env_defaults(
        {"FOUNDRY_AGENT_VERSION": version}, environ=original_env,
        replace_existing={"FOUNDRY_AGENT_VERSION": target.version},
    )
    report["localConfigurationChanged"] = True
    return {"agent": target.name, "version": version, "sourceVersion": source_version,
            "previousVersion": target.version, "retrievalExecuted": False, "inferenceExecuted": False}


def prepare(identity, original_env):
    if (os.environ.get("FOUNDRY_AGENT_INSTRUCTION_PROFILE", "").strip() or "legacy") != "legacy":
        raise auth.AzureContextError("The json-markdown profile is local preview only; provisioning is disabled.")
    if (os.environ.get("FOUNDRY_MCP_TRANSPORT", "").strip() or "native") == "native":
        for key, value in native_values().items():
            if not os.environ.get(key, "").strip():
                os.environ[key] = value
    target = foundry_agent.AgentTarget.from_environment(require_version=False)
    generated = (*DEFAULTS, "FOUNDRY_AGENT_VERSION", "FABRIC_SQL_DATA_AGENT_ID", "FABRIC_GRAPH_DATA_AGENT_ID",
                 "FABRIC_SQL_DATA_AGENT_OPERATION_ID", "FABRIC_GRAPH_DATA_AGENT_OPERATION_ID",
                 "FABRIC_SQL_DATA_AGENT_INITIAL_PUBLISH",
                 "FOUNDRY_PROJECT_ENDPOINT", "FOUNDRY_PROJECT_RESOURCE_ID", "FOUNDRY_MCP_ENDPOINT")
    if any(key in original_env and not original_env[key].strip() for key in generated):
        raise env_config.EnvConfigError("Unset empty process overrides for generated agent settings before applying.")
    previous_knowledge = foundry_knowledge.KnowledgeTarget.from_environment()
    names = [os.environ.get(key, "").strip() or DEFAULTS[key] for key in ("FOUNDRY_IQ_SQL_SOURCE", "FOUNDRY_IQ_GRAPH_SOURCE")]
    if (any(not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}", name) for name in names)
            or len({*previous_knowledge.sources.values(), *names}) != 5
            or target.knowledge_base == previous_knowledge.ontology.knowledge_base):
        raise auth.AzureContextError("Use five distinct source names and a new KB name; preserve the original unified KB.")
    if auth.ontology_identity(identity).tenant != identity.tenant or auth.search_identity(identity).tenant != identity.tenant:
        raise auth.AzureContextError("Agent, Fabric, Search and Work IQ must use the approved single tenant.")
    graph = fabric_graph.verify_target(identity, fabric_graph.GraphTarget.from_environment())
    service = search.Target.from_environment()
    _, model = search.verify_knowledge_service(service, identity)
    app_id = os.environ.get("IQ_WORKIQ_APP_ID", "").strip()
    credential_id = os.environ.get("IQ_WORKIQ_FEDERATED_CREDENTIAL_ID", "").strip()
    if not app_id or not credential_id:
        raise auth.AzureContextError("Prepare the existing Work IQ app and federated credential before Data Agent creation.")
    sources, _ = search.knowledge_definitions(service, model, search.workiq_tenant(identity), app_id, credential_id)
    ensure_native_project(identity, target, service, original_env)
    env_config.save_confirmed_defaults(
        {key: os.environ.get(key, "").strip() or value for key, value in DEFAULTS.items()}, original_env,
    )
    data_agents = ensure_data_agents(identity, graph, original_env)
    sources += [agent.knowledge_source() for agent in data_agents]
    base = search._knowledge_base(target.knowledge_base, sources[0], model)
    base["knowledgeSources"] = [{"name": source["name"]} for source in sources]
    token = foundry_ontology._token(auth.search_identity(identity))
    for source in sources:
        search._ensure_definition(service.endpoint, "knowledgesources", source, token)
    search._ensure_definition(service.endpoint, "knowledgebases", base, token)
    knowledge = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    foundry_knowledge.verify_target(identity, knowledge)
    version = ensure_agent(identity, target)
    env_config.save_confirmed_defaults({"FOUNDRY_AGENT_VERSION": version}, original_env)
    return {"agent": target.name, "version": version, "knowledgeBase": target.knowledge_base,
            "sources": knowledge.sources, "mcpEndpoint": target.mcp_endpoint, "transport": target.transport,
            "workIQUserAssertion": "not-forwarded-by-this-native-client",
            "retrievalExecuted": False, "inferenceExecuted": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Prepare the approved native project, minimum roles, connection, five-source KB and agent; no hosting or model/capacity changes.")
    parser.add_argument("--confirm-tenant", help="Exact configured Azure/Fabric/Search/M365 tenant, required with --apply.")
    parser.add_argument("--upgrade-agent-from", metavar="VERSION",
                        help="Upgrade only the pinned native output-format agent and project-scoped query permission; preserve Fabric sources and old versions.")
    parser.add_argument("--repair-agent-from", metavar="VERSION",
                        help="Create/reuse the reviewed approval-required native agent and update its saved pin; no role or Fabric changes.")
    parser.add_argument("--preview-json-markdown", action="store_true",
                        help="Print the local candidate definition only; do not contact Foundry or change any pin.")
    args = parser.parse_args(argv)
    repair_report = {}
    try:
        original_env = dict(os.environ)
        env_config.load_env()
        if args.preview_json_markdown:
            if args.apply or args.repair_agent_from or args.upgrade_agent_from or args.confirm_tenant:
                raise ValueError("--preview-json-markdown is offline only and cannot be combined with apply, upgrade, repair or tenant confirmation.")
            target = foundry_agent.AgentTarget.from_environment(require_version=False)
            if target.transport != "native":
                raise ValueError("--preview-json-markdown requires native transport.")
            candidate = replace(target, instruction_profile="json-markdown")
            print(json.dumps({"mode": "local-preview", "cloudChanges": False, "localConfigurationChanged": False,
                              "instructionProfile": candidate.instruction_profile,
                              "definitionFingerprint": candidate.fingerprint, "definition": candidate.definition}, indent=2))
            return 0
        if args.apply and (os.environ.get("FOUNDRY_AGENT_INSTRUCTION_PROFILE", "").strip() or "legacy") != "legacy":
            raise ValueError("The json-markdown profile is local preview only; no provisioning or pin changes are available.")
        if args.upgrade_agent_from and not re.fullmatch(r"[0-9]{1,12}", args.upgrade_agent_from):
            raise ValueError("--upgrade-agent-from requires the exact numeric current version.")
        if args.repair_agent_from and (
            args.upgrade_agent_from or not re.fullmatch(r"[0-9]{1,12}", args.repair_agent_from)
        ):
            raise ValueError("--repair-agent-from requires one numeric version and cannot be combined with upgrade.")
        if not args.apply:
            if args.repair_agent_from:
                print(json.dumps({"mode": "plan", "cloudChanges": False, "repairAgentFrom": args.repair_agent_from,
                                  "steps": ["verify-reviewed-source-project-and-connection",
                                            "create-or-reuse-reviewed-approval-required-agent",
                                            "verify-and-compare-and-swap-local-version-pin"],
                                  "notChanged": ["roles", "Fabric Data Agents", "knowledge base", "old versions"]}, indent=2))
                return 0
            if args.upgrade_agent_from:
                print(json.dumps({
                    "mode": "plan", "cloudChanges": False, "upgradeAgentFrom": args.upgrade_agent_from,
                    "steps": ["verify-pinned-legacy-definition-project-and-connection",
                              "ensure-project-scoped-query-user-role", "create-or-reuse-model-compatible-agent-version",
                              "verify-and-compare-and-swap-local-version-pin"],
                    "notChanged": ["Fabric capacity", "knowledge sources", "model deployment", "billing policy", "old agent versions"],
                }, indent=2))
                return 0
            missing = [key for key in ("AZURE_OPENAI_SUBSCRIPTION", "AZURE_RESOURCE_GROUP", "AZURE_AI_ACCOUNT_NAME", "FOUNDRY_IQ_SEARCH_ENDPOINT")
                       if not os.environ.get(key, "").strip()]
            print(json.dumps({
                "mode": "plan", "cloudChanges": False, "missingSettings": missing,
                "agent": os.environ.get("FOUNDRY_AGENT_NAME") or DEFAULTS["FOUNDRY_AGENT_NAME"],
                "model": os.environ.get("AZURE_OPENAI_MODEL", ""),
                "transport": os.environ.get("FOUNDRY_MCP_TRANSPORT") or "native",
                "steps": ["verify-existing-model-and-sources", "prepare-project-identity-and-native-connection",
                          "publish-sql-and-graph-data-agents",
                          "create-five-source-kb", "create-or-reuse-prompt-agent-version"],
                "newResources": ["Foundry project if absent", "project system identity", "project/search-scoped role assignments",
                                 "native managed-identity connection", "two Fabric DataAgent items",
                                 "two Search knowledge sources", "one Search knowledge base", "one Foundry Prompt Agent"],
                "notCreated": ["App Service", "custom MCP server", "OAuth applications",
                               "model deployment", "capacity", "billing policy"],
                "workIQUserAssertion": "not-forwarded-by-this-native-client; live support must be verified",
                "liveValidation": "not-run",
            }, indent=2))
            return 0
        identity = auth.require_separate_identity()
        if args.confirm_tenant != identity.tenant or os.environ.get("IQ_M365_TENANT_ID") != identity.tenant:
            raise auth.AzureContextError("Apply requires the exact approved single-tenant --confirm-tenant.")
        result = (
            repair_native_agent(identity, original_env, args.repair_agent_from, repair_report)
            if args.repair_agent_from else
            upgrade_native_agent(identity, original_env, args.upgrade_agent_from)
            if args.upgrade_agent_from else prepare(identity, original_env)
        )
        print(json.dumps({"mode": "applied", **result}, indent=2))
        return 0
    except (ValueError, OSError, live_demo.LiveServiceError) as error:
        print(f"Track 4 agent preparation blocked: {error}", file=sys.stderr)
        if repair_report:
            print(json.dumps({"mode": "repair-incomplete", **repair_report}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
