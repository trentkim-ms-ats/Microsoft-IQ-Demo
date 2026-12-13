"""Retrieve Track 1 Ontology evidence from a dedicated Foundry IQ knowledge base."""

import csv
import io
import os
import re
from dataclasses import dataclass
from uuid import UUID

from tools import azure_demo_auth as auth, live_demo

API_VERSION = "2026-11-01-preview"
SEARCH_SCOPE = "https://search.azure.com/.default"


def document_truncation_warning(activity):
    kind = activity.get("type")
    warning = activity.get("warning")
    return (
        isinstance(kind, str) and kind in {"workIQ", "web"}
        and isinstance(warning, str)
        and re.fullmatch(
            r"[1-9][0-9]* retrieved documents? had title or content truncated to fit per-document size limits\.",
            warning,
        ) is not None
    )


@dataclass(frozen=True)
class OntologyTarget:
    endpoint: str
    knowledge_base: str
    source: str
    workspace: str
    ontology: str

    @classmethod
    def from_environment(cls):
        unified = os.environ.get("FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE", "").strip()
        base_key = "FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE" if unified else "FOUNDRY_IQ_KNOWLEDGE_BASE"
        names = (
            "FOUNDRY_IQ_SEARCH_ENDPOINT", base_key,
            "FOUNDRY_IQ_ONTOLOGY_SOURCE", "FABRIC_WORKSPACE_ID", "FABRIC_ONTOLOGY_ID",
        )
        values = {name: os.environ.get(name, "").strip() for name in names}
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise auth.AzureContextError("Set " + ", ".join(missing) + " for Ontology retrieval.")
        endpoint = values["FOUNDRY_IQ_SEARCH_ENDPOINT"].rstrip("/")
        if not re.fullmatch(r"https://[a-z0-9][a-z0-9-]*\.search\.windows\.net", endpoint):
            raise auth.AzureContextError("FOUNDRY_IQ_SEARCH_ENDPOINT must be an Azure AI Search HTTPS endpoint.")
        for name in (base_key, "FOUNDRY_IQ_ONTOLOGY_SOURCE"):
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}", values[name]):
                raise auth.AzureContextError(f"{name} must be a valid lowercase Search resource name.")
        try:
            workspace = str(UUID(values["FABRIC_WORKSPACE_ID"]))
            ontology = str(UUID(values["FABRIC_ONTOLOGY_ID"]))
        except ValueError as error:
            raise auth.AzureContextError("Fabric workspace and ontology IDs must be UUIDs.") from error
        return cls(endpoint, values[base_key],
                   values["FOUNDRY_IQ_ONTOLOGY_SOURCE"], workspace, ontology)

    def url(self, collection, name, suffix=""):
        return f"{self.endpoint}/{collection}('{name}'){suffix}?api-version={API_VERSION}"


def _token(identity):
    if "@" not in identity.account:
        raise auth.AzureContextError("Fabric Ontology retrieval requires a delegated user login, not an application identity.")
    token = identity.token(scope=SEARCH_SCOPE)
    claims = auth.token_claims(token)
    if claims.get("aud") != "https://search.azure.com" or not isinstance(claims.get("scp"), str) or not claims["scp"].strip():
        raise auth.AzureContextError("Fabric Ontology retrieval requires a delegated Azure AI Search user token.")
    return token


def verify_target(identity, target, *, verify_base=True):
    """Verify the explicitly selected KB has only the expected Fabric source."""
    identity = auth.ontology_identity(identity)
    token = _token(identity)
    kb = live_demo._json_request(
        target.url("knowledgebases", target.knowledge_base), token=token,
        no_redirect=True, expected_status=200,
    ) if verify_base else None
    source = live_demo._json_request(
        target.url("knowledgesources", target.source), token=token,
        no_redirect=True, expected_status=200,
    )
    if verify_base and (
        not isinstance(kb, dict) or kb.get("name") != target.knowledge_base
        or not isinstance(kb.get("knowledgeSources"), list)
        or len(kb["knowledgeSources"]) != 1
        or not isinstance(kb["knowledgeSources"][0], dict)
        or kb["knowledgeSources"][0].get("name") != target.source
    ):
        raise auth.AzureContextError("The Track 4 knowledge base must contain only the selected Ontology source.")
    params = source.get("fabricOntologyParameters") if isinstance(source, dict) else None
    if (
        not isinstance(source, dict) or source.get("name") != target.source
        or source.get("kind") != "fabricOntology" or not isinstance(params, dict)
        or str(params.get("workspaceId", "")).lower() != target.workspace
        or str(params.get("ontologyId", "")).lower() != target.ontology
    ):
        raise auth.AzureContextError("The knowledge source does not match the selected Fabric workspace and ontology.")
    return target


def _has_data_rows(value):
    try:
        rows = sum(
            1 for row in csv.reader(io.StringIO(value, newline=""), strict=True)
            if any(cell.strip() for cell in row)
        )
        return rows >= 2
    except csv.Error as error:
        raise live_demo.LiveServiceError("Foundry IQ returned invalid Ontology CSV data.") from error


def retrieve(identity, target, question):
    """Collect and validate source-bound Ontology activity and references."""
    identity = auth.ontology_identity(identity)
    token = _token(identity)
    response = live_demo._json_request(
        target.url("knowledgebases", target.knowledge_base, "/retrieve"),
        method="POST", token=token, no_redirect=True, expected_status=200, timeout=130,
        extra_headers={"x-ms-query-source-authorization": token},
        body={
            "messages": [{"role": "user", "content": [{"type": "text", "text": question}]}],
            "retrievalReasoningEffort": {"kind": "low"},
            "outputMode": "extractiveData",
            "includeActivity": True,
            "maxRuntimeInSeconds": 120,
            "knowledgeSourceParams": [{
                "kind": "fabricOntology",
                "knowledgeSourceName": target.source,
                "alwaysQuerySource": True,
                "failOnError": True,
                "includeReferences": True,
                "includeReferenceSourceData": True,
            }],
        },
    )
    return parse_response(response, target, question, identity)


def parse_response(response, target, question, identity):
    """Validate Fabric grounding, including projections from a mixed response."""
    if not isinstance(response, dict) or not isinstance(response.get("activity"), list) or not isinstance(response.get("references"), list):
        raise live_demo.LiveServiceError("Foundry IQ returned an invalid Ontology retrieval response.")
    activities = [
        item for item in response["activity"]
        if isinstance(item, dict) and item.get("type") == "fabricOntology"
        and item.get("knowledgeSourceName") == target.source
    ]
    if not activities:
        raise live_demo.LiveServiceError("Foundry IQ did not report activity for the selected Ontology source.")
    if any(
        item.get("error") or item.get("warning")
        for item in response["activity"] if isinstance(item, dict)
    ):
        raise live_demo.LiveServiceError("Foundry IQ reported a retrieval activity error or warning.")
    activity_ids = {item.get("id") for item in activities if type(item.get("id")) is int}
    if len(activity_ids) != len(activities):
        raise live_demo.LiveServiceError("Foundry IQ returned invalid Ontology activity IDs.")

    references = []
    for ref in response["references"]:
        if not isinstance(ref, dict) or ref.get("type") != "fabricOntology":
            raise live_demo.LiveServiceError("Foundry IQ returned an unexpected knowledge source reference.")
        data = ref.get("sourceData")
        if (
            type(ref.get("activitySource")) is not int or ref.get("activitySource") not in activity_ids
            or str(ref.get("workspaceId", "")).lower() != target.workspace
            or str(ref.get("ontologyId", "")).lower() != target.ontology
            or not isinstance(ref.get("id"), str) or not ref["id"].strip()
            or not isinstance(data, dict)
            or not isinstance(data.get("fabricAnswer"), str)
            or not isinstance(data.get("fabricRawData"), str)
        ):
            raise live_demo.LiveServiceError("Foundry IQ returned an unverified Ontology reference.")
        if data["fabricAnswer"].strip() and _has_data_rows(data["fabricRawData"]):
            references.append({
                "citationId": f"ontology-{len(references) + 1}",
                "id": ref["id"],
                "activitySource": ref["activitySource"],
                "workspaceId": target.workspace,
                "ontologyId": target.ontology,
                "sourceData": data,
            })
    return {
        "status": "succeeded" if references else "no-evidence",
        "query": question,
        "knowledgeBase": target.knowledge_base,
        "knowledgeSource": target.source,
        "identity": identity.account,
        "activity": activities,
        "references": references,
    }
