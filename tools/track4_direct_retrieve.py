"""Verify Work IQ and five-source retrieval using the approved query user."""

import argparse
import json
import sys
import time
from datetime import datetime, timezone

from tools import azure_demo_auth as auth, env_config, foundry_knowledge, foundry_ontology, foundry_workiq, live_demo, run_track4_demo, webiq


def _query_token(identity, target):
    if identity.account.casefold() != target.account.casefold() or identity.tenant != target.tenant:
        raise auth.AzureContextError("Search and Work IQ must use the same configured query user and tenant.")
    token = foundry_ontology._token(identity)
    claims = auth.token_claims(token)
    if (
        str(claims.get("oid", "")).lower() != target.user_oid
        or str(claims.get("tid", "")).lower() != target.tenant
        or not isinstance(claims.get("exp"), (int, float))
        or claims["exp"] <= time.time() + 150
    ):
        raise auth.AzureContextError("Search token does not match the query user, tenant, or required lifetime.")
    return token


def retrieve(identity, target, assertion, scenario, spec, *, workiq_only=False):
    """Keep both user credentials in memory and return validated source evidence."""
    foundry_workiq._validate_assertion(assertion, target.workiq)
    token = _query_token(identity, target.workiq)
    request = foundry_knowledge.retrieval_request(target, scenario, spec, max_runtime=120)
    if workiq_only:
        request["messages"][0]["content"][0]["text"] = foundry_workiq.QUESTIONS[scenario]
        request["knowledgeSourceParams"] = [
            item for item in request["knowledgeSourceParams"] if item["kind"] == "workIQ"
        ]
    response = live_demo._json_request(
        target.ontology.url("knowledgebases", target.ontology.knowledge_base, "/retrieve"),
        method="POST", token=token, no_redirect=True, expected_status=200, timeout=130,
        extra_headers={
            "x-ms-query-source-authorization": token,
            "x-ms-query-work-iq-source-authorization": assertion,
        },
        body=request,
    )
    if workiq_only:
        return {"workIQ": foundry_workiq.parse_response(response, target.workiq, scenario)}
    return foundry_knowledge.parse_response(response, target, scenario, spec, identity)


def summarize(results):
    summary = {}
    for source, result in results.items():
        row = {"status": result["status"]}
        if source == "workIQ":
            row.update(
                activityCount=len(result["activity"]),
                referenceCount=len(result["references"]),
                citationMetadataStatus=result["citationMetadataStatus"],
                originalAccess="not-verified",
            )
        summary[source] = row
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=run_track4_demo.SCENARIOS, default="Q1")
    parser.add_argument("--scope", choices=("workiq", "five"), required=True)
    args = parser.parse_args(argv)
    try:
        env_config.load_env()
        operator = auth.require_separate_identity()
        target = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
        foundry_knowledge.verify_target(operator, target)
        identity = run_track4_demo._agent_query_identity(target.workiq)
        assertion = foundry_workiq.acquire_assertion(target.workiq, silent_only=True)
        specs = webiq.load_specs("demo", datetime.now(timezone.utc), 7)
        results = retrieve(identity, target, assertion, args.scenario, specs[args.scenario],
                           workiq_only=args.scope == "workiq")
        sources = summarize(results)
        success = all(row["status"] == "succeeded" for row in sources.values())
        print(json.dumps({
            "status": "succeeded" if success else "incomplete",
            "route": "direct-retrieve", "scenario": args.scenario, "scope": args.scope,
            "agentVersion": "not-used", "queryUser": target.workiq.account,
            "knowledgeBase": target.ontology.knowledge_base, "sources": sources,
            "fullDemoVerified": False,
        }))
        return 0 if success else 1
    except (live_demo.LiveServiceError, OSError, ValueError) as error:
        print(f"Direct retrieval blocked: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
