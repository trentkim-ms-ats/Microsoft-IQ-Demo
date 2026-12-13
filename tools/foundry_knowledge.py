"""Retrieve source-bound SQL, Graph, Ontology, Work IQ and Web evidence from one KB."""

import json
import os
import re
from dataclasses import dataclass, replace
from uuid import UUID

from tools import azure_demo_auth as auth, foundry_ontology, foundry_workiq, live_demo, provision_foundry_iq, webiq
from tools import foundry_data_agent


def configured(values=None):
    return bool((os.environ if values is None else values).get("FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE", "").strip())


@dataclass(frozen=True)
class KnowledgeTarget:
    ontology: foundry_ontology.OntologyTarget
    workiq: foundry_workiq.WorkIQTarget
    web_source: str
    sql_agent: foundry_data_agent.DataAgentTarget | None = None
    graph_agent: foundry_data_agent.DataAgentTarget | None = None

    @classmethod
    def from_environment(cls, *, include_data_agents=False):
        if not configured():
            raise auth.AzureContextError("Set FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE for one-KB retrieval.")
        ontology = foundry_ontology.OntologyTarget.from_environment()
        workiq = foundry_workiq.WorkIQTarget.from_environment(ontology)
        if include_data_agents:
            base = os.environ.get("FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE", "").strip() or "iq-demo-agent-kb"
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}", base):
                raise auth.AzureContextError("Set a valid FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE.")
            if base == ontology.knowledge_base:
                raise auth.AzureContextError("Use a new five-source agent KB name; preserve the three-source KB.")
            ontology = replace(ontology, knowledge_base=base)
            workiq = replace(workiq, knowledge_base=base)
        web_source = os.environ.get("FOUNDRY_IQ_WEB_SOURCE", "").strip()
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}", web_source):
            raise auth.AzureContextError("Set a valid FOUNDRY_IQ_WEB_SOURCE.")
        if len({ontology.source, workiq.source, web_source}) != 3:
            raise auth.AzureContextError("Work, Fabric and Web knowledge source names must be distinct.")
        agents = []
        if include_data_agents:
            for kind, source_key, agent_key, artifact_key in (
                ("sql", "FOUNDRY_IQ_SQL_SOURCE", "FABRIC_SQL_DATA_AGENT_ID", "FABRIC_LAKEHOUSE_ID"),
                ("graph", "FOUNDRY_IQ_GRAPH_SOURCE", "FABRIC_GRAPH_DATA_AGENT_ID", "FABRIC_GRAPH_MODEL_ID"),
            ):
                name = os.environ.get(source_key, "").strip()
                if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}", name):
                    raise auth.AzureContextError(f"Set a valid {source_key}.")
                try:
                    agent, artifact = (str(UUID(os.environ.get(key, ""))) for key in (agent_key, artifact_key))
                except ValueError as error:
                    raise auth.AzureContextError(f"Set valid {agent_key} and {artifact_key} UUIDs.") from error
                agents.append(foundry_data_agent.DataAgentTarget(name, agent, ontology.workspace, artifact, kind))
            if len({ontology.source, workiq.source, web_source, *(agent.source for agent in agents)}) != 5:
                raise auth.AzureContextError("All five knowledge source names must be distinct.")
            if agents[0].agent == agents[1].agent:
                raise auth.AzureContextError("SQL and GQL require separate source-scoped Data Agents.")
        return cls(ontology, workiq, web_source, *agents)

    @property
    def sources(self):
        sources = {"fabricOntology": self.ontology.source, "workIQ": self.workiq.source, "web": self.web_source}
        if self.sql_agent and self.graph_agent:
            sources.update(fabricSQL=self.sql_agent.source, fabricGraph=self.graph_agent.source)
        return sources

    @staticmethod
    def source_kind(kind):
        return "fabricDataAgent" if kind in {"fabricSQL", "fabricGraph"} else kind


def verify_target(identity, target):
    search = auth.search_identity(identity)
    fabric = auth.ontology_identity(identity)
    if search.tenant != fabric.tenant or search.tenant != target.workiq.tenant:
        raise auth.AzureContextError("Unified knowledge requires Fabric, Search and M365 in the same tenant.")
    token = foundry_ontology._token(search)
    base = live_demo._json_request(
        target.ontology.url("knowledgebases", target.ontology.knowledge_base), token=token,
        no_redirect=True, expected_status=200,
    )
    sources = base.get("knowledgeSources") if isinstance(base, dict) else None
    if (
        not isinstance(base, dict) or base.get("name") != target.ontology.knowledge_base
        or not isinstance(sources, list) or len(sources) != len(target.sources)
        or any(not isinstance(source, dict) or not isinstance(source.get("name"), str) for source in sources)
        or {source.get("name") for source in sources} != set(target.sources.values())
        or base.get("outputMode") != "extractiveData"
        or base.get("tools") or base.get("retrievalInstructions") or base.get("answerInstructions")
    ):
        raise auth.AzureContextError("The unified KB must contain exactly the selected knowledge sources.")
    foundry_ontology.verify_target(identity, target.ontology, verify_base=False)
    foundry_workiq.verify_target(identity, target.workiq, verify_base=False)
    source = live_demo._json_request(
        target.ontology.url("knowledgesources", target.web_source), token=token,
        no_redirect=True, expected_status=200,
    )
    if (
        not isinstance(source, dict) or source.get("name") != target.web_source
        or source.get("kind") != "web"
        or not provision_foundry_iq.unrestricted_web_parameters(source.get("webParameters"))
    ):
        raise auth.AzureContextError("The native Web knowledge source differs from the reviewed public-web configuration.")
    for agent in (target.sql_agent, target.graph_agent):
        if agent:
            source = live_demo._json_request(
                target.ontology.url("knowledgesources", agent.source), token=token,
                no_redirect=True, expected_status=200,
            )
            if not provision_foundry_iq._definition_subset(source, agent.knowledge_source()):
                raise auth.AzureContextError("The native Data Agent knowledge source differs from the reviewed binding.")
            foundry_data_agent.verify_target(identity, agent)
    return target


def _project(response, target):
    if (
        not isinstance(response, dict) or not isinstance(response.get("activity"), list)
        or not isinstance(response.get("references"), list)
    ):
        raise live_demo.LiveServiceError("Foundry IQ returned an invalid unified retrieval response.")
    activities, references, ids, reference_ids = {}, {}, set(), set()
    for kind in target.sources:
        activities[kind], references[kind] = [], []
    activity_kinds = {}
    by_name = {name: kind for kind, name in target.sources.items()}
    for activity in response["activity"]:
        if (
            not isinstance(activity, dict) or type(activity.get("id")) is not int
            or activity["id"] in ids
        ):
            raise live_demo.LiveServiceError("Unified retrieval returned an ambiguous activity ID.")
        if activity.get("error") or (
            activity.get("warning") and not foundry_ontology.document_truncation_warning(activity)
        ):
            raise live_demo.LiveServiceError("Unified retrieval reported a blocking activity error or warning.")
        ids.add(activity["id"])
        kind = activity.get("type")
        if not isinstance(kind, str):
            raise live_demo.LiveServiceError("Unified retrieval returned an invalid activity type.")
        if kind in {target.source_kind(key) for key in target.sources}:
            source_name = activity.get("knowledgeSourceName")
            logical_kind = by_name.get(source_name) if isinstance(source_name, str) else None
            if logical_kind is None or target.source_kind(logical_kind) != kind:
                raise live_demo.LiveServiceError("Unified retrieval queried an unexpected knowledge source.")
            activities[logical_kind].append(activity)
            activity_kinds[activity["id"]] = logical_kind
        elif kind not in {"modelQueryPlanning", "modelWebSummarization", "modelAnswerSynthesis", "agenticReasoning"}:
            raise live_demo.LiveServiceError("Unified retrieval returned an unexpected activity type.")
    if any(not rows for rows in activities.values()):
        raise live_demo.LiveServiceError("Unified retrieval must report activity for every required knowledge source.")
    for ref in response["references"]:
        if (
            not isinstance(ref, dict) or not isinstance(ref.get("id"), str) or not ref["id"].strip()
            or ref["id"] in reference_ids or not isinstance(ref.get("type"), str)
            or type(ref.get("activitySource")) is not int
            or ref["activitySource"] not in activity_kinds
            or target.source_kind(activity_kinds[ref["activitySource"]]) != ref["type"]
        ):
            raise live_demo.LiveServiceError("Unified retrieval returned an ambiguous or misattributed reference.")
        reference_ids.add(ref["id"])
        references[activity_kinds[ref["activitySource"]]].append(ref)
    return {kind: {"activity": activities[kind], "references": references[kind]} for kind in target.sources}


def _web_response(response, target, scenario, spec):
    citations, pages = [], set()
    for ref in response["references"]:
        page = webiq.citation_identity(ref.get("url"), spec["allowedDomains"])
        data = ref.get("sourceData")
        if (
            page is None or not isinstance(ref.get("title"), str) or not ref["title"].strip()
            or not isinstance(data, dict) or not data
        ):
            raise live_demo.LiveServiceError("Native Web retrieval returned an unsafe citation or missing source grounding.")
        if page in pages:
            continue
        pages.add(page)
        # Web sourceData is an extensible grounding object, not verbatim article text.
        text = json.dumps(data, ensure_ascii=False, sort_keys=True)
        citations.append({
            "id": f"WEB-{scenario}-{len(citations) + 1:02d}", "referenceId": ref["id"],
            "activitySource": ref["activitySource"], "url": ref["url"], "title": ref["title"],
            "sourceData": data, "text": text,
        })
    return {
        "status": "succeeded" if len(citations) >= spec["minimumCitations"] else "no-evidence",
        "scenarioId": scenario, "topic": spec["topic"], "query": spec["query"],
        "knowledgeBase": target.ontology.knowledge_base, "knowledgeSource": target.web_source,
        "retrievalMode": "native-knowledge-base", "activity": response["activity"],
        "citations": citations, "answer": "\n\n".join(ref["text"] for ref in citations),
        "scope": spec["scope"], "boundary": spec["boundary"],
    }


def retrieval_request(target, scenario, spec, *, max_runtime=90):
    question = (
        "Retrieve existing workshop evidence only; do not create, send or change anything.\n"
        "Fabric Ontology: " + live_demo._scenario(scenario)["ontologyQuery"] + "\n"
        "Work IQ: " + foundry_workiq.QUESTIONS[scenario] + "\n"
        "Public Web background only: " + spec["query"] + "\n"
        "Keep public background separate from enterprise observations. "
        "Do not send retrieved enterprise content, identifiers or metrics to web search."
    )
    if target.sql_agent and target.graph_agent:
        question += (
            f"\nScenario {scenario}. SQL Data Agent: run the complete registered workshop SQL metric query "
            "and return every row and original column as an embedded JSON or CSV table, without rounding.\n"
            "Graph Data Agent: run the registered scenario GQL relationship example query and return "
            "its original columns and at most five rows as an embedded JSON or CSV table."
        )
    return {
        "messages": [{"role": "user", "content": [{"type": "text", "text": question}]}],
        "retrievalReasoningEffort": {"kind": "low"}, "outputMode": "extractiveData",
        "includeActivity": True, "maxRuntimeInSeconds": max_runtime,
        "knowledgeSourceParams": [
            {"kind": target.source_kind(kind), "knowledgeSourceName": name, "alwaysQuerySource": True,
             "failOnError": True, "includeReferences": True, "includeReferenceSourceData": True}
            for kind, name in target.sources.items()
        ],
    }


def parse_response(response, target, scenario, spec, fabric_identity):
    """Validate source-bound results without performing transport or authentication."""
    projected = _project(response, target)
    result = {
        "ontology": foundry_ontology.parse_response(
            projected["fabricOntology"], target.ontology,
            live_demo._scenario(scenario)["ontologyQuery"], fabric_identity,
        ),
        "workIQ": foundry_workiq.parse_response(projected["workIQ"], target.workiq, scenario),
        "web": _web_response(projected["web"], target, scenario, spec),
    }
    for key, kind, agent in (
        ("fabric", "fabricSQL", target.sql_agent), ("graph", "fabricGraph", target.graph_agent),
    ):
        if agent:
            result[key] = foundry_data_agent.parse_response(
                projected[kind], agent, scenario, target.ontology.knowledge_base,
            )
    return result


def retrieve(identity, target, assertion, scenario, spec):
    """Client-side diagnostic transport; the default agent CLI never calls this."""
    foundry_workiq._validate_assertion(assertion, target.workiq)
    search, fabric = auth.search_identity(identity), auth.ontology_identity(identity)
    if search.tenant != fabric.tenant or search.tenant != target.workiq.tenant:
        raise auth.AzureContextError("Unified retrieval cannot exchange tokens across tenants.")
    response = live_demo._json_request(
        target.ontology.url("knowledgebases", target.ontology.knowledge_base, "/retrieve"),
        method="POST", token=foundry_ontology._token(search), no_redirect=True, expected_status=200, timeout=130,
        extra_headers={
            "x-ms-query-source-authorization": foundry_ontology._token(fabric),
            "x-ms-query-work-iq-source-authorization": assertion,
        },
        body=retrieval_request(target, scenario, spec, max_runtime=120),
    )
    return parse_response(response, target, scenario, spec, fabric)
