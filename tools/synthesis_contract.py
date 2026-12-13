"""Render only SQL-checked metrics and verbatim, explicitly attributed evidence."""

import json
import math
from decimal import Decimal

INSTRUCTIONS = """
Return one JSON object, without Markdown fences, with exactly these fields:
{"metricRows": [{"rowIndex": 0, "values": {"every SQL column": "its exact value"}}],
 "observations": [{"citationId": "ontology-1", "quote": "verbatim excerpt"}]}
Select at least one complete SQL row; include every column unchanged in values.
Select one or more excerpts from EACH of Ontology, GraphModel, Work IQ and Web.
Use citationId from the supplied excerptCatalog and copy a contiguous excerpt from
its text exactly (1-1200 characters). Do not write narrative, causal conclusions,
new calculations, translated quotations or additional fields. The application
will render the answer and metric limitations, not model-written prose.
"""


def catalog(evidence):
    entries = {}
    for ref in evidence["ontology"]["references"]:
        entries[ref["citationId"]] = {"source": "ontology", "text": ref["sourceData"]["fabricAnswer"]}
    graph = evidence["graph"]
    entries[graph["citationId"]] = {
        "source": "graph", "text": json.dumps(graph["rows"], ensure_ascii=False, default=str),
    }
    for ref in evidence["workIQ"]["references"]:
        entries[ref["citationId"]] = {"source": "workiq", "text": ref["text"]}
    for ref in evidence["web"]["citations"]:
        entries[ref["id"]] = {"source": "WEB", "text": ref.get("text", evidence["web"]["answer"])}
    return entries


def render(text, evidence):
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError("Foundry synthesis must return the structured grounding contract.") from error
    if not isinstance(payload, dict) or set(payload) != {"metricRows", "observations"}:
        raise ValueError("Foundry synthesis returned unexpected fields.")
    metrics, observations = payload["metricRows"], payload["observations"]
    if not isinstance(metrics, list) or not metrics or not isinstance(observations, list):
        raise ValueError("Foundry synthesis requires SQL rows and source excerpts.")
    actual_rows = evidence["fabric"]["rows"]
    lines = [evidence["question"], "", f"SQL [{evidence['fabric']['citationId']}]"]
    selected = set()
    for claim in metrics:
        if not isinstance(claim, dict) or set(claim) != {"rowIndex", "values"}:
            raise ValueError("Invalid SQL row selection.")
        index, values = claim["rowIndex"], claim["values"]
        if type(index) is not int or not 0 <= index < len(actual_rows) or index in selected:
            raise ValueError("SQL row selection is out of range or duplicated.")
        row = actual_rows[index]
        if not isinstance(values, dict) or values.keys() != row.keys():
            raise ValueError("SQL metric columns differ from the retrieved row.")
        for column, actual in row.items():
            received = values[column]
            if isinstance(actual, (int, float, Decimal)) and not isinstance(actual, bool):
                matches = type(received) in (int, float) and math.isclose(
                    actual, received, rel_tol=0, abs_tol=1e-8,
                )
            else:
                matches = type(received) is type(actual) and received == actual
            if not matches:
                raise ValueError(f"Unverified SQL metric value in column {column}.")
        selected.add(index)
        lines.append(json.dumps(row, ensure_ascii=False, default=str))
    excerpts = catalog(evidence)
    sources = set()
    lines.extend(["", "Source excerpts (not independently verified SQL metrics or causal conclusions):"])
    for observation in observations:
        if not isinstance(observation, dict) or set(observation) != {"citationId", "quote"}:
            raise ValueError("Invalid evidence excerpt.")
        citation, quote = observation["citationId"], observation["quote"]
        if not isinstance(citation, str) or citation not in excerpts:
            raise ValueError("Foundry answer cited unknown evidence IDs.")
        entry = excerpts[citation]
        if not isinstance(quote, str) or not quote.strip() or len(quote) > 1200 or quote not in entry["text"]:
            raise ValueError("Foundry answer did not quote the cited source verbatim.")
        sources.add(entry["source"])
        lines.extend(["", f"[{citation}]", *["    " + line for line in quote.splitlines()]])
    for source in ("ontology", "graph", "workiq", "WEB"):
        if source not in sources:
            raise ValueError(f"Foundry answer did not cite valid {source} evidence.")
    if evidence["workIQ"].get("citationMetadataStatus") in {"not-provided", "partial"}:
        lines.extend([
            "", "Work IQ excerpt IDs cite the returned Work IQ text. Original-document citation "
            "metadata was not supplied for every reference; inline links do not establish citation flags.",
        ])
    lines.extend(["", evidence["limitations"], "", "Human review required: check original sources and conflicts before presentation."])
    return "\n".join(lines), payload
