"""Bounded Track 4 protocol probes; never changes deployments or supplies local evidence."""

import argparse
import json
import os
import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from tools import azure_demo_auth as auth, foundry_agent, foundry_knowledge, live_demo, run_track4_demo

VARIANTS = ("approval-tool-choice-none", "explicit-model", "account-agent-reference")
CONTEXT_VARIANTS = {"reasoning-current-turn": "current_turn", "reasoning-all-turns": "all_turns"}
HEADER_NAMES = {"date", "x-request-id", "request-id", "x-ms-request-id", "apim-request-id", "x-ms-region"}
SDK_AGENT_FEATURES = (
    "A2AAgents=V1Preview,WorkflowAgents=V1Preview,DraftAgents=V1Preview,VoiceAgents=V1Preview,"
    "DigitalWorker=V1Preview,GitHubCopilot=V1Preview,Skills=V1Preview,MicrosoftCopilot=V1Preview,"
    "ModelRouterControls=V1Preview"
)


@dataclass(frozen=True)
class DiagnosticTarget(foundry_agent.AgentTarget):
    variant: str = ""
    requests: list = field(default_factory=list, compare=False)
    history: list = field(default_factory=list, compare=False, repr=False)

    def request(self, identity, path, *, method="GET", body=None, status=200):
        body = dict(body) if body is not None else None
        endpoint = self.endpoint
        request_path, request_headers = path, {}
        if self.variant in {"agent-endpoint", "agent-endpoint-sdk-features"} and path.startswith("/openai/v1/"):
            request_path = (
                f"/agents/{self.name}/endpoint/protocols/openai/"
                + path.removeprefix("/openai/v1/") + ("&" if "?" in path else "?") + "api-version=v1"
            )
            request_headers["x-agent-version-override"] = self.version
            if self.variant == "agent-endpoint-sdk-features":
                request_headers["Foundry-Features"] = SDK_AGENT_FEATURES
        if path == "/openai/v1/responses":
            if self.variant in {"agent-endpoint", "agent-endpoint-sdk-features"}:
                body.pop("agent_reference", None)
                body["max_output_tokens"] = 32768
            if self.variant in CONTEXT_VARIANTS:
                body["reasoning"] = {"context": CONTEXT_VARIANTS[self.variant]}
            if self.variant == "approval-tool-choice-none" and isinstance(body.get("input"), list):
                body["tool_choice"] = "none"
            if self.variant in {"explicit-model", "account-agent-reference"}:
                body["model"] = self.model
            if self.variant == "account-agent-reference":
                endpoint = "https://" + urlsplit(self.endpoint).netloc
                body.pop("conversation", None)
            if self.variant == "stateless-history":
                body.pop("conversation", None)
                body["store"] = False
                incoming = body["input"]
                if not self.history:
                    if not isinstance(incoming, str):
                        raise ValueError("Stateless history must start with the original user question.")
                    body["input"] = [{"role": "user", "content": incoming}]
                else:
                    if (
                        not isinstance(incoming, list) or len(incoming) != 2
                        or any(not isinstance(item, dict) for item in incoming)
                        or incoming[0].get("type") != "mcp_approval_request"
                        or incoming[1] != {
                            "type": "mcp_approval_response",
                            "approval_request_id": incoming[0].get("id"), "approve": True,
                        }
                        or not any(isinstance(item, dict) and all(
                            item.get(key) == value for key, value in incoming[0].items()
                        ) for item in self.history)
                    ):
                        raise ValueError("Stateless continuation must match the validated original approval.")
                    body["input"] = [*self.history, incoming[1]]
        row = {
            "startedAt": datetime.now(timezone.utc).isoformat(), "method": method,
            "url": endpoint + request_path, "bodyKeys": sorted(body) if body is not None else [],
            "toolChoice": body.get("tool_choice") if body else None,
            "maxOutputTokens": body.get("max_output_tokens") if body else None,
            "requestHeaders": request_headers,
        }
        if body and isinstance(body.get("input"), list) and any(
            isinstance(item, dict) and item.get("type") == "mcp_approval_response" for item in body["input"]
        ):
            row["approvalRequestReplayed"] = any(
                isinstance(item, dict) and item.get("type") == "mcp_approval_request" for item in body["input"]
            )
        self.requests.append(row)
        try:
            response, http_status, headers = live_demo._json_request(
                endpoint + request_path, method=method, body=body, extra_headers=request_headers,
                token=identity.token(scope="https://ai.azure.com/.default"),
                no_redirect=True, expected_status=status, timeout=180, with_metadata=True,
            )
        except live_demo.LiveServiceError as error:
            row["error"] = str(error)
            row["httpStatus"] = getattr(error, "status", None)
            if isinstance(error, live_demo.LiveHttpError) and error.diagnostics:
                row["httpErrorDiagnostics"] = error.diagnostics
            headers = getattr(error.__cause__, "headers", {}) or {}
            row["headers"] = {key.lower(): value for key, value in headers.items()
                              if key.lower() in HEADER_NAMES}
            if (
                path == "/openai/v1/responses" and method == "POST" and body
                and re.fullmatch(r"conv_[A-Za-z0-9_-]{1,200}", str(body.get("conversation", "")))
                and isinstance(body.get("input"), list)
                and any(isinstance(item, dict) and item.get("type") == "mcp_approval_response"
                        for item in body["input"])
            ):
                try:
                    items = self.request(
                        identity, f"/openai/v1/conversations/{body['conversation']}/items?limit=100",
                    )
                    row["failedConversation"] = _failed_conversation_diagnostics(items)
                except run_track4_demo.OPERATION_ERRORS as inspection_error:
                    row["failedConversation"] = {"status": "unavailable", "error": str(inspection_error)}
            raise
        row.update(
            httpStatus=http_status,
            headers={key.lower(): value for key, value in headers.items() if key.lower() in HEADER_NAMES},
            response=foundry_agent.response_diagnostics(response),
        )
        if method == "DELETE":
            row["cleanupConfirmed"] = isinstance(response, dict) and response.get("deleted") is True
        if self.variant == "stateless-history" and path == "/openai/v1/responses":
            output = response.get("output") if isinstance(response, dict) else None
            if not isinstance(output, list):
                raise live_demo.LiveServiceError("Stateless response did not return a complete output history.")
            self.history[:] = [*body["input"], *output]
        if self.variant == "account-agent-reference" and path == "/openai/v1/responses":
            reference = {"type": "agent_reference", "name": self.name, "version": self.version}
            output = response.get("output", []) if isinstance(response, dict) else []
            if not isinstance(output, list) or not any(
                isinstance(item, dict) and item.get("agent_reference") == reference for item in output
            ):
                raise live_demo.LiveServiceError(
                    "Account Responses did not confirm the pinned registered agent; not an agent recovery."
                )
        return response


def _failed_conversation_diagnostics(payload):
    """Inspect persisted tool errors before cleanup, without exporting conversation contents."""
    if (
        not isinstance(payload, dict) or not isinstance(payload.get("data"), list)
        or payload.get("has_more") is not False
        or any(not isinstance(item, dict) for item in payload["data"])
    ):
        raise live_demo.LiveServiceError("Failed-conversation inspection returned invalid or partial items.")
    types, errors = {}, []
    for item in payload["data"]:
        kind = item.get("type")
        kind = kind if kind in {
            "message", "reasoning", "mcp_list_tools", "mcp_approval_request", "mcp_approval_response", "mcp_call",
        } else "other"
        types[kind] = types.get(kind, 0) + 1
        if kind != "mcp_call":
            continue
        failure = item.get("error")
        if failure is not None:
            details = failure if isinstance(failure, dict) else {"message": str(failure)}
            errors.append(live_demo._http_error_diagnostics(json.dumps({"error": details})))
        output = item.get("output")
        if isinstance(output, str):
            try:
                output = json.loads(output)
            except ValueError:
                output = None
        if isinstance(output, dict) and output.get("isError") is True:
            content = output.get("content")
            for entry in content[:32] if isinstance(content, list) else []:
                if isinstance(entry, dict) and entry.get("type") == "text" and isinstance(entry.get("text"), str):
                    errors.append(live_demo._http_error_diagnostics(
                        json.dumps({"error": {"message": entry["text"]}}),
                    ))
    return {"status": "collected", "itemTypes": types, "toolErrors": errors}


def _targets(*, verify_knowledge=True, model=None, version=None):
    if (model is None) != (version is None):
        raise ValueError("Source diagnostics require both the model and pinned agent version.")
    target = foundry_agent.AgentTarget.from_environment(require_version=version is None)
    if model is not None:
        target = replace(target, model=model, version=version)
    if target.transport != "native":
        raise ValueError("Native Track 4 configuration is required; adapter diagnostics are not run.")
    operator = auth.require_separate_identity()
    foundry_agent.verify_target(operator, target)
    foundry_agent.verify_native_connection(operator, target)
    knowledge = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    if verify_knowledge:
        foundry_knowledge.verify_target(operator, knowledge)
    identity = run_track4_demo._agent_query_identity(knowledge.workiq)
    return target, operator, identity


def _model_control(identity, target, body, label, *, identity_label="operator-diagnostic-only", expect_answer=True):
    row = {"label": label, "identity": identity_label, "requests": target.requests}
    reference = body.get("agent_reference")
    if reference:
        row["pinnedAgentReferenceReturned"] = False
    try:
        response = target.request(identity, "/openai/v1/responses", method="POST", body=body)
        if expect_answer:
            row["expectedAnswerReturned"] = live_demo._response_text(response).strip() == "OK"
        else:
            row["pendingApprovalReturned"] = "mcp_approval_request" in (
                foundry_agent.response_diagnostics(response)["outputTypes"]
            )
        if reference:
            output = response.get("output") if isinstance(response, dict) else None
            row["pinnedAgentReferenceReturned"] = isinstance(output, list) and any(
                isinstance(item, dict) and item.get("agent_reference") == reference for item in output
            )
    except run_track4_demo.OPERATION_ERRORS as error:
        row["error"] = str(error)
    return row


def run_source_contract(model, version, scenario):
    from tools import provision_track4_agent

    candidate, operator, identity = _targets(model=model, version=version)
    provision_track4_agent.verify_project(operator, candidate)
    knowledge = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    token = foundry_knowledge.foundry_ontology._token(auth.search_identity(operator))
    base = live_demo._json_request(
        knowledge.ontology.url("knowledgebases", candidate.knowledge_base),
        token=token, no_redirect=True, expected_status=200,
    )
    report = {
        "mode": "native-kb-source-contract", "status": "incomplete", "acceptanceEligible": False,
        "model": model, "version": version, "scenarioId": scenario, "cloudChanges": False,
        "retrievalExecuted": False, "approvalSubmitted": False, "cleanupConfirmed": False,
        "knowledgeBase": {key: base.get(key) for key in (
            "name", "knowledgeSources", "retrievalReasoningEffort", "outputMode", "retrieveDefaults",
        )}, "knowledgeSources": [],
    }
    for name in knowledge.sources.values():
        source = live_demo._json_request(
            knowledge.ontology.url("knowledgesources", name), token=token,
            no_redirect=True, expected_status=200,
        )
        report["knowledgeSources"].append({key: source.get(key) for key in (
            "name", "kind", "description", "resultsProcessing",
        )})
    observed = DiagnosticTarget(**candidate.__dict__)
    report["requests"] = observed.requests
    conversation = observed.request(identity, "/openai/v1/conversations", method="POST", body={})
    identifier = conversation.get("id") if isinstance(conversation, dict) else None
    if not isinstance(identifier, str) or not re.fullmatch(r"conv_[A-Za-z0-9_-]+", identifier):
        raise live_demo.LiveServiceError("Source inspection did not receive a valid conversation.")
    try:
        initial = observed.request(identity, "/openai/v1/responses", method="POST", body={
            "agent_reference": {"type": "agent_reference", "name": candidate.name, "version": version},
            "conversation": identifier, "input": foundry_agent.native_question(scenario),
            "tool_choice": "required", "parallel_tool_calls": False, "max_output_tokens": 16000,
        })
        if initial.get("status") != "completed" or initial.get("model") != model:
            raise live_demo.LiveServiceError("Source inspection did not confirm the requested model response.")
        output = initial.get("output")
        if not isinstance(output, list):
            raise live_demo.LiveServiceError("Source inspection returned invalid output.")
        report["retrievalExecuted"] = any(
            isinstance(item, dict) and item.get("type") in {"mcp_call", "function_call"} for item in output
        )
        if report["retrievalExecuted"]:
            raise live_demo.LiveServiceError("Unexpected retrieval before source-inspection approval.")
        report["mcpToolContracts"] = [
            {"serverLabel": item.get("server_label"), "tools": item.get("tools")}
            for item in output if isinstance(item, dict) and item.get("type") == "mcp_list_tools"
        ]
        approvals = [item for item in output if isinstance(item, dict) and item.get("type") == "mcp_approval_request"]
        if len(approvals) != 1 or not report["mcpToolContracts"]:
            raise live_demo.LiveServiceError("Source inspection requires one pending approval and its tool contract.")
        foundry_agent._arguments(approvals[0], scenario, native=True)
        report["proposedArguments"] = json.loads(approvals[0]["arguments"])
        report["status"] = "inspected-without-approval"
    except run_track4_demo.OPERATION_ERRORS as error:
        report.update(status="blocked", error=str(error))
    finally:
        deleted = observed.request(identity, f"/openai/v1/conversations/{identifier}", method="DELETE")
        report["cleanupConfirmed"] = isinstance(deleted, dict) and deleted.get("deleted") is True
        if not report["cleanupConfirmed"]:
            report.update(status="blocked", cleanupError="Source-inspection conversation deletion was not confirmed.")
    return report


def _agent_probe(identity, target, scenario, variant, *, history=None):
    diagnostic = DiagnosticTarget(**target.__dict__, variant=variant, history=[] if history is None else history)
    row = {"variant": variant, "status": "failed", "requests": diagnostic.requests}
    try:
        result = foundry_agent.invoke(identity, diagnostic, scenario)
        if result.get("conversationCleanupError"):
            row["error"] = result["conversationCleanupError"]
        else:
            row.update(status="answer-returned-unverified", answerCharacterCount=len(result["answer"]))
    except run_track4_demo.OPERATION_ERRORS as error:
        row["error"] = str(error)
        if isinstance(error, foundry_agent.AgentExecutionError):
            row["failureStage"] = error.diagnostics.get("stage")
    row["cleanupConfirmed"] = bool(
        diagnostic.requests and diagnostic.requests[-1].get("method") == "DELETE"
        and diagnostic.requests[-1].get("httpStatus") == 200
        and diagnostic.requests[-1].get("cleanupConfirmed")
    )
    return row


def run(scenario):
    target, operator, identity = _targets()
    report = {
        "mode": "native-agent-protocol-diagnostic", "status": "incomplete",
        "scenarioId": scenario, "agent": target.name, "version": target.version,
        "model": target.model, "acceptanceEligible": False, "variants": [],
    }
    account = replace(target, endpoint="https://" + urlsplit(target.endpoint).netloc)
    control_body = {"model": target.model, "input": "Reply with exactly OK.", "tools": [],
                    "tool_choice": "none", "max_output_tokens": 256, "store": False}
    report["modelControls"] = []
    for label, destination, body in (
        ("account-model-only", account, control_body),
        ("project-model-only", target, control_body),
        ("account-model-and-agent-reference", account, dict(control_body, agent_reference={
            "type": "agent_reference", "name": target.name, "version": target.version,
        })),
    ):
        diagnostic = DiagnosticTarget(**destination.__dict__)
        report["modelControls"].append(_model_control(operator, diagnostic, body, label))
    for variant in VARIANTS:
        row = _agent_probe(identity, target, scenario, variant)
        report["variants"].append(row)
        # A failed cleanup must not be followed by more remote executions.
        if not row["cleanupConfirmed"]:
            break
    return report


def run_account_route():
    target, operator, identity = _targets(verify_knowledge=False)
    account = replace(target, endpoint="https://" + urlsplit(target.endpoint).netloc)
    report = {
        "mode": "native-agent-account-route-diagnostic", "status": "incomplete",
        "agent": target.name, "version": target.version, "model": target.model,
        "acceptanceEligible": False, "registeredAgentExecutionVerified": False, "modelControls": [],
    }
    body = {"model": target.model, "input": "Reply with exactly OK.",
            "max_output_tokens": 256, "store": False}
    for label, caller in (("operator-diagnostic-only", operator), ("query-user-diagnostic-only", identity)):
        for with_agent in (False, True):
            payload = dict(body, agent_reference={
                "type": "agent_reference", "name": target.name, "version": target.version,
            }) if with_agent else dict(body, tools=[], tool_choice="none")
            diagnostic = DiagnosticTarget(**account.__dict__)
            report["modelControls"].append(_model_control(
                caller, diagnostic, payload, f"account-{'agent-reference' if with_agent else 'model-only'}",
                identity_label=label,
            ))
    return report


def run_parameter_alternatives():
    target, operator, identity = _targets(verify_knowledge=False)
    account = replace(target, endpoint="https://" + urlsplit(target.endpoint).netloc)
    reference = {"type": "agent_reference", "name": target.name, "version": target.version}
    body = {"input": "Reply with exactly OK.", "max_output_tokens": 32768, "store": False}
    model_body = dict(body, model=target.model, tools=[], tool_choice="none")
    report = {
        "mode": "native-agent-parameter-alternatives", "status": "incomplete",
        "agent": target.name, "version": target.version, "model": target.model,
        "acceptanceEligible": False, "registeredAgentExecutionVerified": False, "controls": [],
        "sdkBinding": "agent_name selects an agent endpoint, not an account request-body parameter.",
        "extraBody": "SDK extra_body merges agent_reference at the JSON root; it is not a server-side wrapper.",
    }
    for label, destination, payload in (
        ("account-reference-without-model", account, dict(body, agent_reference=reference)),
        ("account-reference-with-model", account, dict(body, model=target.model, agent_reference=reference)),
        ("project-model-32768-budget", target, model_body),
        ("account-model-low-effort", account, dict(model_body, reasoning={"effort": "low"})),
        ("project-model-low-effort", target, dict(model_body, reasoning={"effort": "low"})),
    ):
        diagnostic = DiagnosticTarget(**destination.__dict__)
        report["controls"].append(_model_control(operator, diagnostic, payload, label))
    for variant in ("agent-endpoint", "agent-endpoint-sdk-features"):
        diagnostic = DiagnosticTarget(**target.__dict__, variant=variant)
        row = _model_control(identity, diagnostic, {
            "input": [{"role": "user", "content": foundry_agent.native_question("Q1")}],
            "store": False, "max_output_tokens": 32768, "tool_choice": "required", "parallel_tool_calls": False,
        }, variant, identity_label="query-user-diagnostic-only", expect_answer=False)
        row["approvalSubmitted"] = False
        report["controls"].append(row)
        if "mcp_call" in row["requests"][-1].get("response", {}).get("outputTypes", []):
            row["error"] = "Unexpected MCP execution without an approval; further probes were stopped."
            break
    return report


def run_agent_completion(scenario):
    target, _, identity = _targets()
    return {
        "mode": "native-agent-sdk-completion-diagnostic", "status": "incomplete",
        "scenarioId": scenario, "agent": target.name, "version": target.version, "model": target.model,
        "acceptanceEligible": False, "variants": [
            _agent_probe(identity, target, scenario, "agent-endpoint-sdk-features"),
        ],
    }


def run_reasoning_contexts(scenario):
    target, operator, identity = _targets()
    report = {
        "mode": "native-agent-reasoning-context-diagnostic", "status": "incomplete",
        "scenarioId": scenario, "agent": target.name, "version": target.version, "model": target.model,
        "acceptanceEligible": False, "modelControls": [], "variants": [],
    }
    account = replace(target, endpoint="https://" + urlsplit(target.endpoint).netloc)
    body = {"model": target.model, "input": "Reply with exactly OK.", "tools": [],
            "tool_choice": "none", "max_output_tokens": 1024, "store": False}
    for variant, context in CONTEXT_VARIANTS.items():
        project_control = None
        for label, destination in (("account", account), ("project", target)):
            diagnostic = DiagnosticTarget(**destination.__dict__, variant=variant)
            row = _model_control(operator, diagnostic, body, f"{label}-{context}")
            row["reasoningContext"] = context
            report["modelControls"].append(row)
            if label == "project":
                project_control = row
        if project_control["requests"][-1].get("httpStatus") != 200:
            report["variants"].append({
                "variant": variant, "status": "not-run",
                "reason": "Project model control rejected this context; no MCP execution was started.",
            })
            continue
        row = _agent_probe(identity, target, scenario, variant)
        report["variants"].append(row)
        if not row["cleanupConfirmed"]:
            break
    return report


def run_stateless_history(scenario):
    target, _, identity = _targets()
    report = {
        "mode": "native-agent-stateless-history-diagnostic", "status": "incomplete",
        "scenarioId": scenario, "agent": target.name, "version": target.version, "model": target.model,
        "acceptanceEligible": False, "variants": [],
    }
    history = []
    row = _agent_probe(identity, target, scenario, "stateless-history", history=history)
    report["variants"].append(row)
    if (
        not row["cleanupConfirmed"] or row.get("failureStage") != "answer-validation"
        or row.get("error") != "Foundry Responses API returned no answer text."
    ):
        return report
    diagnostic = DiagnosticTarget(**target.__dict__)
    answer_turn = {"variant": "stateless-answer-turn", "status": "failed", "requests": diagnostic.requests}
    report["variants"].append(answer_turn)
    try:
        final = diagnostic.request(identity, "/openai/v1/responses", method="POST", body={
            "agent_reference": {"type": "agent_reference", "name": target.name, "version": target.version},
            "store": False,
            "input": [*history, {"role": "user", "content": (
                "Return the final JSON answer for the original question using the completed native KB retrieval. "
                "Do not call tools again."
            )}],
            "tool_choice": "none", "parallel_tool_calls": False, "max_output_tokens": 16000,
        })
        if (
            not isinstance(final, dict) or final.get("status") != "completed"
            or not isinstance(final.get("output"), list)
            or any(not isinstance(item, dict) or item.get("type") not in {"message", "reasoning"}
                   for item in final["output"])
        ):
            raise live_demo.LiveServiceError("Stateless answer turn did not complete without another tool call.")
        result = foundry_agent._native_result(final, scenario, None)
        answer_turn.update(status="answer-returned-unverified", answerCharacterCount=len(result["answer"]))
    except run_track4_demo.OPERATION_ERRORS as error:
        answer_turn["error"] = str(error)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=run_track4_demo.SCENARIOS, default="Q1")
    parser.add_argument("--output-dir", type=Path, required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--reasoning-contexts", action="store_true",
                       help="Compare documented current_turn/all_turns modes without model or role changes.")
    modes.add_argument("--stateless-history", action="store_true",
                       help="Replay complete native-agent history opaquely with store=false.")
    modes.add_argument("--account-route", action="store_true",
                       help="Compare account model inference and pinned agent references for both existing identities.")
    modes.add_argument("--parameter-alternatives", action="store_true",
                       help="Compare documented selectors, agent endpoints and reasoning completion controls.")
    modes.add_argument("--agent-completion", action="store_true",
                       help="Try one SDK-equivalent agent endpoint execution with a 32768-token output ceiling.")
    modes.add_argument("--source-contract", action="store_true",
                       help="Inspect a verified existing model/agent's native MCP schema without approving retrieval.")
    parser.add_argument("--model")
    parser.add_argument("--agent-version")
    args = parser.parse_args(argv)
    if args.source_contract:
        if (not args.model or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", args.model)
                or not args.agent_version or not re.fullmatch(r"[0-9]{1,12}", args.agent_version)):
            parser.error("--source-contract requires an explicit --model and numeric --agent-version.")
    elif args.model is not None or args.agent_version is not None:
        parser.error("--model and --agent-version require --source-contract.")
    args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        operation = run_agent_completion if args.agent_completion else (
            run_reasoning_contexts if args.reasoning_contexts else (
                run_stateless_history if args.stateless_history else run
            )
        )
        report = run_source_contract(args.model, args.agent_version, args.scenario) if args.source_contract else (
            run_parameter_alternatives() if args.parameter_alternatives else (
            run_account_route() if args.account_route else operation(args.scenario)
        ))
    except run_track4_demo.OPERATION_ERRORS as error:
        report = {"status": "blocked", "acceptanceEligible": False, "error": str(error)}
    path = args.output_dir / "diagnostic.json"
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(json.dumps({"status": report["status"], "acceptanceEligible": False, "report": str(path)}))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
