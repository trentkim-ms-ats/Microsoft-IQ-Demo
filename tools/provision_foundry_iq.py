"""Provision a dedicated Search service and Track 4 knowledge bases.

The default is a read-free plan. Apply in two stages: Search first, then the
knowledge bases after the separate M365 tenant app and federation are ready.
"""

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from uuid import UUID

from tools import azure_demo_auth as auth, foundry_ontology, live_demo

ARM = "https://management.azure.com"
RESOURCE_GROUP_API = "2021-04-01"
SEARCH_API = "2025-05-01"
TAG = "iq-demo-track"
TAG_VALUE = "foundryiq-search"
SUPPORTED_MODELS = {
    "gpt-4o", "gpt-4o-mini", "gpt-4.1", "gpt-4.1-mini", "gpt-4.1-nano",
    "gpt-5", "gpt-5-mini", "gpt-5-nano", "gpt-5.1", "gpt-5.2", "gpt-5.4",
    "gpt-5.4-mini", "gpt-5.4-nano", "gpt-5.5", "gpt-5.6-sol",
    "gpt-5.6-terra", "gpt-5.6-luna", "gpt-6-astra", "gpt-6-sol",
    "gpt-6-luna", "gpt-6.1-sol",
}


def _required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"Set {name}.")
    return value


def _uuid(value, label):
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError) as error:
        raise ValueError(f"{label} must be a UUID.") from error


def _name(name, pattern):
    value = _required(name)
    if not re.fullmatch(pattern, value):
        raise ValueError(f"{name} has an invalid resource name.")
    return value


@dataclass(frozen=True)
class Target:
    subscription: str
    group: str
    search: str
    location: str
    model_subscription: str
    model_group: str
    account: str
    deployment: str
    workspace: str
    ontology: str
    ontology_kb: str
    ontology_source: str
    workiq_kb: str | None
    workiq_source: str | None

    @classmethod
    def from_environment(cls, *, ontology_only=False):
        subscription = _uuid(_required("AZURE_OPENAI_SUBSCRIPTION"), "AZURE_OPENAI_SUBSCRIPTION")
        account_group = _name("AZURE_RESOURCE_GROUP", r"[A-Za-z0-9._()\-]{1,90}")
        group = os.environ.get("IQ_SEARCH_RESOURCE_GROUP", "").strip() or account_group
        if not re.fullmatch(r"[A-Za-z0-9._()\-]{1,90}", group):
            raise ValueError("IQ_SEARCH_RESOURCE_GROUP has an invalid resource name.")
        model_subscription = os.environ.get("IQ_KB_MODEL_SUBSCRIPTION", "").strip() or subscription
        model_group = os.environ.get("IQ_KB_MODEL_RESOURCE_GROUP", "").strip() or account_group
        model_account = os.environ.get("IQ_KB_MODEL_ACCOUNT", "").strip() or _required("AZURE_AI_ACCOUNT_NAME")
        if not re.fullmatch(r"[A-Za-z0-9._()\-]{1,90}", model_group):
            raise ValueError("IQ_KB_MODEL_RESOURCE_GROUP has an invalid resource name.")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", model_account):
            raise ValueError("IQ_KB_MODEL_ACCOUNT has an invalid resource name.")
        target = cls(
            subscription,
            group,
            _name("IQ_SEARCH_NAME", r"[a-z0-9]{2,60}(?:-[a-z0-9]+)*"),
            (os.environ.get("IQ_SEARCH_LOCATION", "").strip() or "eastus").lower(),
            _uuid(model_subscription, "IQ_KB_MODEL_SUBSCRIPTION"),
            model_group,
            model_account,
            _name("IQ_KB_MODEL_DEPLOYMENT", r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}"),
            _uuid(_required("FABRIC_WORKSPACE_ID"), "FABRIC_WORKSPACE_ID"),
            _uuid(_required("FABRIC_ONTOLOGY_ID"), "FABRIC_ONTOLOGY_ID"),
            _name("FOUNDRY_IQ_KNOWLEDGE_BASE", r"[a-z0-9][a-z0-9_-]{0,127}"),
            _name("FOUNDRY_IQ_ONTOLOGY_SOURCE", r"[a-z0-9][a-z0-9_-]{0,127}"),
            None if ontology_only else _name("FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE", r"[a-z0-9][a-z0-9_-]{0,127}"),
            None if ontology_only else _name("FOUNDRY_IQ_WORKIQ_SOURCE", r"[a-z0-9][a-z0-9_-]{0,127}"),
        )
        if len(target.search) > 60:
            raise ValueError("IQ_SEARCH_NAME must be at most 60 characters.")
        if target.location != "eastus":
            raise ValueError("IQ_SEARCH_LOCATION must be eastus, the verified demo region.")
        if target.ontology_kb == target.workiq_kb or target.ontology_source == target.workiq_source:
            raise ValueError("Ontology and Work IQ require different knowledge bases and sources.")
        endpoint = os.environ.get("FOUNDRY_IQ_SEARCH_ENDPOINT", "").strip().rstrip("/")
        if endpoint and endpoint != target.endpoint:
            raise ValueError("FOUNDRY_IQ_SEARCH_ENDPOINT differs from the selected Search service.")
        return target

    @property
    def group_id(self):
        return f"/subscriptions/{self.subscription}/resourceGroups/{self.group}"

    @property
    def search_id(self):
        return f"{self.group_id}/providers/Microsoft.Search/searchServices/{self.search}"

    @property
    def account_id(self):
        return (f"/subscriptions/{self.model_subscription}/resourceGroups/{self.model_group}"
                f"/providers/Microsoft.CognitiveServices/accounts/{self.account}")

    @property
    def endpoint(self):
        return f"https://{self.search}.search.windows.net"

    def plan(self):
        return {
            "subscription": self.subscription, "resourceGroup": self.group,
            "search": self.search, "region": self.location, "sku": "basic",
            "endpoint": self.endpoint, "modelAccount": self.account,
            "modelSubscription": self.model_subscription, "modelResourceGroup": self.model_group,
            "modelDeployment": self.deployment, "workspace": self.workspace,
            "ontology": self.ontology, "ontologyKnowledgeBase": self.ontology_kb,
            "ontologySource": self.ontology_source, "workIQKnowledgeBase": self.workiq_kb,
            "workIQSource": self.workiq_source,
            "costWarning": "Search Basic, model inference, and Work IQ incur charges.",
        }


def require_dedicated_group(model_group):
    group = _required("IQ_SEARCH_RESOURCE_GROUP").casefold()
    if group in {
        _required("AZURE_RESOURCE_GROUP").casefold(), model_group.casefold(),
        os.environ.get("IQ_TRACK3_RESOURCE_GROUP", "").strip().casefold(),
    }:
        raise ValueError("IQ_SEARCH_RESOURCE_GROUP must be separate from the Foundry model groups.")


def _optional(url, token):
    try:
        return live_demo._json_request(url, token=token, no_redirect=True)
    except live_demo.LiveHttpError as error:
        if error.status == 404:
            return None
        raise


def _arm_url(path, version=SEARCH_API):
    return f"{ARM}{path}?api-version={version}"


def _validate_fabric(identity, target):
    token = identity.token(resource="https://api.fabric.microsoft.com")
    item = live_demo._json_request(
        f"https://api.fabric.microsoft.com/v1/workspaces/{target.workspace}/items/{target.ontology}",
        token=token, no_redirect=True,
    )
    if (item.get("id"), item.get("workspaceId"), item.get("type")) != (
        target.ontology, target.workspace, "Ontology"
    ):
        raise ValueError("Fabric did not confirm the selected workspace and Ontology.")


def _model(identity, target, token):
    identity.verify_cli(target.model_subscription)
    account = live_demo._json_request(
        _arm_url(target.account_id, "2025-06-01"), token=token, no_redirect=True,
    )
    subdomain = (account.get("properties") or {}).get("customSubDomainName")
    if not isinstance(subdomain, str) or not re.fullmatch(r"[a-z0-9-]+", subdomain):
        raise ValueError("The selected model account has no valid Azure OpenAI subdomain.")
    deployment = live_demo._json_request(
        _arm_url(f"{target.account_id}/deployments/{target.deployment}", "2025-06-01"),
        token=token, no_redirect=True,
    )
    props = deployment.get("properties") or {}
    model = props.get("model") or {}
    if (props.get("provisioningState") != "Succeeded" or model.get("format") != "OpenAI"
            or model.get("name") not in SUPPORTED_MODELS):
        raise ValueError("The selected deployment is not ready or is not a supported Search planning model.")
    return {
        "resourceUri": f"https://{subdomain}.openai.azure.com",
        "deploymentId": target.deployment,
        "modelName": model["name"],
    }


def _verify_service(target, service):
    props = service.get("properties") or {}
    identity = service.get("identity") or {}
    if (
        service.get("id", "").casefold() != target.search_id.casefold()
        or (service.get("tags") or {}).get(TAG) != TAG_VALUE
        or str(service.get("location", "")).casefold().replace(" ", "") != target.location
        or (service.get("sku") or {}).get("name", "").casefold() != "basic"
        or props.get("disableLocalAuth") is not True
        or str(props.get("provisioningState", "")).casefold() != "succeeded"
        or (props.get("endpoint") or "").rstrip("/").casefold() != target.endpoint
        or "SystemAssigned" not in str(identity.get("type", ""))
    ):
        raise ValueError("Existing Search service differs from the dedicated target; refusing to alter it.")
    principal = _uuid(identity.get("principalId"), "Search managed identity principal ID")
    configured = os.environ.get("IQ_SEARCH_PRINCIPAL_ID", "").strip()
    if configured and _uuid(configured, "IQ_SEARCH_PRINCIPAL_ID") != principal:
        raise ValueError("IQ_SEARCH_PRINCIPAL_ID differs from the selected Search service.")
    return principal


def _ensure_role(target, scope, principal, role, principal_type):
    subscription = target.model_subscription if scope == target.account_id else target.subscription
    scoped = ("--subscription", subscription, "--scope", scope)

    def assigned():
        roles = auth.cli_json(
            "role", "assignment", "list", *scoped,
            "--assignee", principal, "--fill-principal-name", "false",
        )
        return any(
            str(row.get("scope", "")).casefold() == scope.casefold()
            and str(row.get("principalId", "")).casefold() == principal
            and row.get("roleDefinitionName") == role
            and not row.get("condition")
            for row in roles
        )

    if assigned():
        return
    auth.cli_json(
        "role", "assignment", "create", *scoped, "--role", role, "--assignee-object-id", principal,
        "--assignee-principal-type", principal_type,
    )
    # Azure CLI can omit roleDefinitionName from the create response.
    if not assigned():
        raise ValueError(f"Azure did not confirm the {role} role assignment.")


def provision_search(target, identity):
    if "@" not in identity.account:
        raise ValueError("Search provisioning requires the selected Azure user.")
    token = identity.token(scope=f"{ARM}/.default", subscription=target.subscription)
    principal = _uuid(auth.token_claims(token).get("oid"), "Azure user object ID")
    _validate_fabric(identity, target)
    model = _model(identity, target, token)
    group_url = _arm_url(target.group_id, RESOURCE_GROUP_API)
    separate_group = os.environ.get("IQ_SEARCH_RESOURCE_GROUP", "").strip()
    if separate_group and separate_group.casefold() == target.group.casefold():
        if _optional(group_url, token) is None:
            if os.environ.get("IQ_SEARCH_PRINCIPAL_ID", "").strip():
                raise ValueError("A Search principal is already configured but its resource group is missing.")
            if target.group.casefold() in {
                os.environ.get("AZURE_RESOURCE_GROUP", "").strip().casefold(), target.model_group.casefold(),
            }:
                raise ValueError("Set IQ_SEARCH_RESOURCE_GROUP to a separate group before creating it.")
            live_demo._json_request(
                group_url, method="PUT", token=token, no_redirect=True,
                extra_headers={"If-None-Match": "*"}, body={"location": target.location},
                expected_status=201,
            )
    else:
        live_demo._json_request(group_url, token=token, no_redirect=True)
    url = _arm_url(target.search_id)
    service = _optional(url, token)
    if service is None:
        if os.environ.get("IQ_SEARCH_PRINCIPAL_ID", "").strip():
            raise ValueError("A Search principal is already configured but the service does not exist; verify the target.")
        live_demo._json_request(
            url, method="PUT", token=token, no_redirect=True,
            extra_headers={"If-None-Match": "*"},
            body={
                "location": target.location, "sku": {"name": "basic"},
                "identity": {"type": "SystemAssigned"}, "tags": {TAG: TAG_VALUE},
                "properties": {
                    "replicaCount": 1, "partitionCount": 1, "hostingMode": "default",
                    "disableLocalAuth": True,
                },
            },
        )
    for attempt in range(90):
        service = live_demo._json_request(url, token=token, no_redirect=True)
        state = (service.get("properties") or {}).get("provisioningState", "")
        if state.casefold() == "succeeded":
            break
        if state.casefold() in {"failed", "canceled", "deleting"}:
            raise ValueError(f"Search provisioning ended in state {state}.")
        if attempt == 89:
            raise ValueError("Search is still provisioning; rerun the same stage to resume.")
        time.sleep(10)
    managed = _verify_service(target, service)
    _ensure_role(target, target.search_id, principal, "Search Service Contributor", "User")
    _ensure_role(target, target.search_id, principal, "Search Index Data Reader", "User")
    _ensure_role(target, target.account_id, managed, "Cognitive Services OpenAI User", "ServicePrincipal")
    return {"principalId": managed, "endpoint": target.endpoint, "model": model}


def _definition_subset(actual, expected):
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and _definition_subset(actual[key], value) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return isinstance(actual, list) and len(actual) == len(expected) and all(
            _definition_subset(item, wanted) for item, wanted in zip(actual, expected)
        )
    return actual == expected


def _ensure_definition(endpoint, collection, body, token):
    url = f"{endpoint}/{collection}('{body['name']}')?api-version={foundry_ontology.API_VERSION}"
    existing = _optional(url, token)
    created = existing is None
    if created:
        live_demo._json_request(
            url, method="PUT", token=token, body=body, no_redirect=True,
            extra_headers={"If-None-Match": "*", "Prefer": "return=representation"},
        )
        existing = live_demo._json_request(url, token=token, no_redirect=True)
    if not _definition_subset(existing, body):
        raise ValueError(f"Existing {collection} definition {body['name']} differs; refusing to overwrite it.")
    if collection == "knowledgebases":
        parameters = existing["models"][0]["azureOpenAIParameters"]
        if (
            parameters.get("apiKey") or parameters.get("authIdentity")
            or existing.get("tools") or existing.get("retrievalInstructions")
            or existing.get("answerInstructions") or existing.get("corsOptions")
        ):
            raise ValueError(f"Knowledge base {body['name']} has unexpected credentials, instructions, tools, or CORS settings.")
    return created


def _ontology_source(target):
    return {
        "name": target.ontology_source, "kind": "fabricOntology",
        "fabricOntologyParameters": {"workspaceId": target.workspace, "ontologyId": target.ontology},
    }


def _workiq_source(source_name, tenant, app_id, credential_id):
    return {
        "name": source_name, "kind": "workIQ",
        "workIQParameters": {"entraAppAuthentication": {
            "applicationId": _uuid(app_id, "Work IQ app ID"),
            "federatedCredentialId": _uuid(credential_id, "Work IQ federated credential ID"),
            "tenantId": _uuid(tenant, "Work IQ tenant ID"),
        }},
    }


def _knowledge_base(kb, source, model):
    return {
        "name": kb, "knowledgeSources": [{"name": source["name"]}],
        "models": [{"kind": "azureOpenAI", "azureOpenAIParameters": model}],
        "retrievalReasoningEffort": {"kind": "low"}, "outputMode": "extractiveData",
    }


def knowledge_definitions(target, model, tenant, app_id, credential_id):
    if not (target.workiq_kb and target.workiq_source):
        raise ValueError("Set the separate Work IQ knowledge base and source names.")
    ontology = _ontology_source(target)
    workiq = _workiq_source(target.workiq_source, tenant, app_id, credential_id)
    return [ontology, workiq], [
        _knowledge_base(target.ontology_kb, ontology, model),
        _knowledge_base(target.workiq_kb, workiq, model),
    ]


def workiq_tenant(identity):
    if os.environ.get("IQ_WORKIQ_PREVIEW_ACK") != "acknowledged":
        raise ValueError("Review Work IQ Preview governance and set IQ_WORKIQ_PREVIEW_ACK=acknowledged.")
    tenant = _uuid(_required("IQ_M365_TENANT_ID"), "IQ_M365_TENANT_ID")
    if tenant == identity.tenant:
        raise ValueError("Work IQ must use the separately configured Microsoft 365 tenant.")
    return tenant


def verify_knowledge_service(target, identity):
    """Verify an existing Search service and planning deployment without changing roles."""
    arm_token = identity.token(scope=f"{ARM}/.default", subscription=target.subscription)
    _validate_fabric(identity, target)
    model = _model(identity, target, arm_token)
    service = live_demo._json_request(_arm_url(target.search_id), token=arm_token, no_redirect=True)
    principal = _verify_service(target, service)
    if _uuid(service["identity"].get("tenantId"), "Search managed identity tenant") != identity.tenant:
        raise ValueError("The Search managed identity is not in the Azure demo tenant.")
    return principal, model


def _ensure_pair(target, identity, source, base):
    token = foundry_ontology._token(identity)
    created_source = _ensure_definition(target.endpoint, "knowledgesources", source, token)
    created_base = _ensure_definition(target.endpoint, "knowledgebases", base, token)
    return "applied" if created_source or created_base else "reused"


def ensure_ontology(target, identity, model):
    source = _ontology_source(target)
    return _ensure_pair(target, identity, source, _knowledge_base(target.ontology_kb, source, model))


def ensure_workiq(target, identity, model, approved_app, credential_id):
    tenant = workiq_tenant(identity)
    if approved_app.tenant != tenant or approved_app.endpoint != target.endpoint:
        raise ValueError("The approved Work IQ app must match the selected M365 tenant and Search target.")
    if approved_app.knowledge_base == target.ontology_kb or approved_app.source == target.ontology_source:
        raise ValueError("Work IQ requires a separate knowledge base and source from Ontology.")
    source = _workiq_source(approved_app.source, tenant, approved_app.app_id, credential_id)
    return _ensure_pair(target, identity, source, _knowledge_base(approved_app.knowledge_base, source, model))


def provision_knowledge(target, identity):
    tenant = workiq_tenant(identity)
    app_id = _required("IQ_WORKIQ_APP_ID")
    credential_id = _required("IQ_WORKIQ_FEDERATED_CREDENTIAL_ID")
    _, model = verify_knowledge_service(target, identity)
    sources, bases = knowledge_definitions(
        target, model, tenant, app_id, credential_id,
    )
    search_token = foundry_ontology._token(identity)
    for body in sources:
        _ensure_definition(target.endpoint, "knowledgesources", body, search_token)
    for body in bases:
        _ensure_definition(target.endpoint, "knowledgebases", body, search_token)
    return {"endpoint": target.endpoint, "knowledgeBases": [base["name"] for base in bases]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("search", "knowledge"), required=True)
    parser.add_argument("--apply", action="store_true", help="Apply this stage; may create billable resources.")
    parser.add_argument("--confirm-tenant", help="Exact Azure tenant UUID; required for --apply.")
    args = parser.parse_args(argv)
    try:
        from tools import env_config
        original_env = dict(os.environ)
        env_config.load_env()
        target = Target.from_environment()
        result = {"mode": "plan", "stage": args.stage, "target": target.plan()}
        if args.apply:
            identity = auth.require_separate_identity()
            if args.confirm_tenant != identity.tenant:
                raise ValueError("Pass --confirm-tenant with the exact Azure tenant ID.")
            if args.stage == "search":
                details = provision_search(target, identity)
                written = env_config.write_env_defaults(
                    {"FOUNDRY_IQ_SEARCH_ENDPOINT": details["endpoint"],
                     "IQ_SEARCH_PRINCIPAL_ID": details["principalId"]},
                    environ=original_env, fill_empty=True,
                )
            else:
                details = provision_knowledge(target, identity)
                written = ()
            result.update(mode="applied", details=details, envUpdated=list(written))
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, OSError, live_demo.LiveServiceError) as error:
        print(f"Foundry IQ provisioning failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
