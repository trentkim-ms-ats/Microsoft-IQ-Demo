# Track 4 · Foundry IQ

[한국어](README.md) · **English**

Track 4 defaults to **a registered remote Foundry Prompt Agent → `knowledge_base_retrieve` tool → five-source KB → the same agent's answer**. SQL and GQL also pass through native Fabric Data Agent knowledge sources; the local runner does not execute direct SQL/GQL or synthesize with a separate model. The authorized 2026-12-08 `gpt-6.1-sol`/agent-v4 trial recovered all Q1–Q5 final answers. **On 2026-12-09, the user explicitly requested adopting this model/version as the saved `.env` defaults.** Original-query-user Q1 subsequently returned partial Ontology-linked CSV aggregates, but SQL Data Agent execution, Graph relationships and internal business-policy grounding remain unverified; full-demo acceptance is incomplete. The original model/v3 remain in Azure. See [current results](../docs/VALIDATION.en.md).

See the [response contract](contracts.en.md) and [demo metrics and response policy](knowledge/definitions.en.md). The actual remote definition, tool and instructions are in [`tools/foundry_agent.py`](../tools/foundry_agent.py); the [older instruction sample](agent-instructions.en.txt) remains reference-only.

## Foundry agent architecture and usage

```mermaid
flowchart LR
    U["Demo user"] --> C["Track 4 client"]
    C -->|"Pinned name and version · agent_reference"| A["Remote Foundry Prompt Agent"]
    A -->|"Server-side knowledge_base_retrieve"| KB["New five-source Foundry IQ KB · native MCP"]
    KB --> S["SQL Fabric Data Agent"]
    KB --> G["Graph Fabric Data Agent"]
    KB --> O["Fabric Ontology"]
    KB --> W["Work IQ"]
    KB --> E["Public Web"]
    S --> L["Existing Lakehouse · SQL"]
    G --> M["Existing GraphModel · GQL"]
    KB -->|"Native grounding"| A
    A -->|"Same agent's answer JSON"| V["Response/call checks · evidence limitations"]
    V --> R["Human-reviewed answer and private report"]
```

The registered Prompt Agent directly executes **the KB's native MCP endpoint**: `https://<search>.search.windows.net/knowledgebases/<five-source-kb>/mcp?api-version=2026-11-01-preview`. No custom MCP server, App Service, hosting quota or adapter OAuth apps are required. The CLI submits Q1–Q5 as the approved query user, approves only the exact allowed MCP call, and validates/saves returned output. It never retrieves KB evidence or sends `function_call_output`. The same Foundry agent generates the answer.

Native approval uses the **same `conversation`**, as in the [official Prompt Agent example](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/model-context-protocol). Read its items first: if the original approval is stored with matching ID, server, tool and arguments, send only the decision. Replay the validated request with the decision only when a complete read confirms it is absent. The old v3 route returned 400 for a missing request, but new v4 persists it, so unconditional replay is inappropriate. Partial/invalid reads, changed/duplicate approvals and existing decisions stop before execution. Never mix `previous_response_id` with conversation state; retain pinned agent identity and approval checks.

**Foundry UI error `approval responses but weren't passed as input`:** this means the execution input lacks the original MCP request corresponding to the approval decision, not approval denial or Search authorization failure. The repair above changes this repository's CLI request construction, not Foundry Playground's automatic approval handling. A fresh conversation can be retried, but fresh state alone did not resolve it here. Use `python3 -m wizard track4 --scenario Q1` for current reruns. At 2026-12-08 10:33 UTC, the actual query user again completed MCP with matching original-request/approval IDs through the same underlying execution path. Do not copy an approval ID into another conversation or disable `require_approval` as a workaround. That observation concerns the original model/v3. The new model/v4 trial recovered final text, not the missing SQL/internal-source evidence.

The project connection uses `ProjectManagedIdentity`, `RemoteTool`, audience `https://search.azure.com/` and `metadata.ApiType=Azure`, without cross-project sharing (`isSharedToAll=false`). The project identity receives **Search Index Data Reader at the existing Search service**; the query user and operator receive **Foundry User only at this project**. The project Conversations/Responses API actually requires `agents/write`, so endpoint-invocation Foundry Agent Consumer alone returns 403. Foundry User also permits project-local agent authoring; no subscription, parent-account or directory administrator role is granted. ARM Owner alone does not confer Foundry data-plane access either. With an incoming user Foundry token, [Agent Service supplies a separate Search source-user token](https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect#pass-per-user-authorization-tokens-to-foundry-iq). Operation authentication and source permission enforcement are separate.

**Work IQ authentication boundary:** [Work IQ needs a customer-app-audience user assertion](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq#enforce-permissions-at-query-time) in `x-ms-query-work-iq-source-authorization`; a Search token cannot replace it. This native CLI does not forward that assertion, and automatic support is unverified. Token-in-structured-input examples conflict with the [explicit credentials warning](https://learn.microsoft.com/azure/foundry/agents/how-to/structured-inputs), so this implementation does not use them. No tokens enter model messages, shared connection credentials, `.env` or reports.

The separate `python3 -m wizard track4-direct --scenario Q1 </dev/null` uses existing sign-in and consent to query Work IQ alone, then the original five sources directly from the KB. It validates the same non-admin user's Search token and Work IQ assertion, sends them in separate headers, and checks source activity and evidence. It does not modify the KB or agent. This is not an Agent/MCP call or an agent-generated answer and does not establish full-demo acceptance or access to original documents. Missing sign-in, consent, or permissions blocks execution.

`FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE` contains Ontology, Work IQ, Web and two distinct native `fabricDataAgent` sources. The SQL Data Agent publishes only the existing Lakehouse; the Graph Data Agent publishes only the existing GraphModel. The old three-source `FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE` is preserved and cannot share the new KB's name.

1. Complete Track 1, Search planner and Work IQ prerequisites; validate the changed project/minimum-role scope. Preserve F2, Search, models, the Work IQ public client and billing.
2. `provision_track4_agent --apply` enables project management/system identity on the existing answer account if needed, then creates/read-backs `iq-track4`, minimum roles, native connection, two Data Agents, five-source KB and agent. Conflicting resources are not overwritten. Only confirmed IDs and pending Fabric operation IDs are saved as nonsecret configuration.
3. Verify **the approved non-admin query user's** Foundry sign-in and selected Fabric artifact/Data Agent access. If workspace-wide reads are authorized, plan with `python3 -m wizard fabric-query-access </dev/null`, then add `--apply` to register that existing user as Viewer. See [scope, prerequisites and item-sharing alternatives](../docs/SETUP.en.md#fabric-query-access). No administrator substitution, MFA or consent bypass is attempted. Work IQ assertion forwarding remains a separate live check.
4. Run metadata preflight, Q1 and all scenarios. Before live execution, an order-count diagnostic calls the published SQL Data Agent as the query user and blocks on a tool error, an error message, or missing recognizable result evidence. It accepts CSV or JSON result-file references, a structured `order_count` row, or an explicit text value; other forms may still be unrecognized. This additional call can incur inference costs. Returned evidence does not prove SQL results or Foundry/Search success; metadata preflight does not run the diagnostic.

When creating a new SQL agent, the script selects the 14 available staging table IDs and invokes the official Publish API. This new-creation path is tested with mocked APIs and still needs live verification with a newly created agent. Uncertain writes stop rather than retrying. Existing agents are not overwritten or automatically republished. If the check fails, compare both callers with `python3 -m wizard fabric-mcp-permissions --sql-probe order-count </dev/null`.

```bash
python3 -m tools.provision_track4_agent
# After reviewing and validating the changed deployment scope:
python3 -m tools.provision_track4_agent --apply --confirm-tenant "$APPROVED_M365_TENANT_ID"
python3 -m wizard preflight
python3 -m wizard track4 --scenario Q1
python3 -m wizard track4
python3 -m wizard track4-diagnose
python3 -m wizard track4-sources --model gpt-6.1-sol --agent-version 4
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant medium
```

Source trials plan read-only; only explicit `--apply` performs a temporary update, same-agent Q1 and ETag-guarded restoration. `--source-variant sql-only` temporarily isolates the existing SQL source; `sql-only-operator` changes only its caller to the operator as a diagnostic control. `graph-only`/`graph-only-operator` perform equivalent controls with the existing Graph source. All restore the original five sources and never replace the default caller. Initial controls found both query-user failure and Lakehouse metadata 401. **After authorized Viewer registration on 2026-12-09, metadata recovered but SQL-only and original five-source Q1 still returned `400 tool_user_error`. After the user restarted capacity, SQL again failed for query user → returned real operator rows → failed for query user; Graph likewise failed for the query user but returned real operator rows.** Neither role registration, restart nor operator success establishes SQL/full-demo recovery.

`ontology-only`, `workiq-only`, `web-only`, `without-workiq`, `sql-graph`, and `ontology-web` are diagnostic source subsets. Select an existing question with e.g. `--scenario Q2`. Applying a trial temporarily changes the shared KB and can affect other callers. Check `rollbackStatus` after every run; if concurrent changes block restoration, inspect the saved before/proposed definitions. A subset response is not five-source acceptance.

`--source-variant instructions --scenario Q2` temporarily changes only the KB retrieval instructions to prioritize SQL for numeric metrics and avoid unnecessary source fan-out. It distinguishes Ontology `ticket_orders` from SQL `complaint_orders`. It does not change the agent definition or prove that all five sources succeeded; inspect the remote result and `rollbackStatus`.

Source diagnostics strictly verify the version supplied by `--agent-version` first, not the saved default. Ordinary runs still use the saved `FOUNDRY_AGENT_VERSION`. A mismatch stops execution and reports field names and known approval-policy conflicts, not instruction or tool contents. Do not bypass the check by changing the version number.

Review the separate user-friendly candidate locally with `python3 -m tools.provision_track4_agent --preview-json-markdown`. It keeps JSON `scenarioId` and `answer`, requests Markdown only inside `answer`, and retains the citation, Q2 metric and tool-approval rules. The command creates no version and changes no pin. Only after a separate version is registered and verified, explicitly select both its `FOUNDRY_AGENT_VERSION` and `FOUNDRY_AGENT_INSTRUCTION_PROFILE=json-markdown`; strict definition verification remains in force. Publishing and provisioning this profile are currently disabled. The default `legacy` profile preserves the existing v7 definition.

The v6 definition observed on 2026-12-12 has `require_approval=never`; the current runner requires `always` to validate the request before tool execution. Its instructions also lack the Q2 complaint-metric distinction. Matching it alone would bypass pre-execution checks. `tools.provision_track4_agent --repair-agent-from 6 --apply --confirm-tenant <tenant-id>` checks the reviewed v6 definition, project, and connection, creates or reuses the approval-required agent with reviewed Q2 instructions, and compare-and-swaps the saved `.env` pin only after readback. Roles, Fabric Data Agents, the KB and old versions are unchanged. If creation is unconfirmed, inspect the existing version list before retrying.

For SQL-only Q1 trials, `--sql-probe` sends one reviewed read-only diagnostic question instead of the business question. `order-count` requests order-table `COUNT_BIG(*)`; `sql-permissions` requests the current caller's order/payment `SELECT` permissions and `db_datareader` membership; `onelake-role-count` requests the SQL catalog count of `OLS_` security roles. All use **the same registered agent, native KB MCP and SQL Data Agent**, never local SQL or separate synthesis. Exact model-generated SQL is not guaranteed; zero roles alone does not determine the SQL access mode. Q1 metric validation is inapplicable, diagnostic exit `1`/`acceptanceEligible=false` remain, and the original five-source KB is ETag-restored without changing the registered agent definition/version.

```bash
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only --sql-probe order-count --apply </dev/null
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only --sql-probe sql-permissions --apply </dev/null
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only-operator --sql-probe onelake-role-count --apply </dev/null
```

Use `sql-only-operator` for equivalent operator controls of the first two questions too. Other sources, Q2–Q5, adapters and arbitrary questions are rejected. Ordinary execution retains the original Q1–Q5 questions.

Use `--sql-probe q1-raw-campaign` to test Q1 with raw payment status and campaign-level aggregation. After restoration, `python3 -m wizard q1-review --trial-report <source-trial/trial.json> </dev/null` compares every campaign and metric with the query user's baseline SQL and reads payment-related SQL history for that user's trial window. Results are saved in the private output directory. Review SQL for sensitive literals before sharing; user/time correlation alone does not prove a direct link between the Foundry request and a SQL statement. This diagnostic is not five-source acceptance.

`sql-only-agent-endpoint` compares the same query user, registered v4 agent and existing SQL source through `/agents/<name>/endpoint/protocols/openai/`, using a fresh conversation and `x-agent-version-override`, then restores the original five sources. The existing diagnostic implementation uses a 32,768 output budget versus the ordinary 16,000, so this is not a strictly route-only comparison. It does not change the production route.

```bash
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only-agent-endpoint --sql-probe order-count --apply </dev/null
```

`sql-only-view-definition` temporarily grants the actual query user VIEW DEFINITION on only the 14 selected workshop tables, then invokes the same native question. It requires existing SELECT with no effective VIEW DEFINITION and refuses to overwrite explicit permissions. Actual-caller grant readback precedes invocation; temporary VIEW DEFINITION grants and all five KB sources are restored afterward. Fabric may retain its automatically initialized SQL user/CONNECT. The operator needs SQL grant authority; the production route/query-user Write permissions remain unchanged.

```bash
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only-view-definition --sql-probe order-count --apply </dev/null
```

**December 10 remediation:** an [explicit Tables-only read role](../docs/SETUP.en.md#fabric-query-access) recovered the query-user inventory from **zero to 27 tables**, and order metadata from **403 to ten columns**. SQL-only `order-count`/`sql-permissions` still return `400`; agent-endpoint `order-count` fails identically. All 14 SQL metadata refreshes succeeded; actual query-user SQL login and order/payment SELECT `1/1` were confirmed, but these are **administrative authorization checks, not native SQL success**. Both tables have zero enabled SQL security predicates/explicit SELECT DENYs. The remaining boundary is caller-dependent native source preparation/delegated execution, without exposed effective identity/downstream rejection. Do not equate this with blanket missing SELECT or escalate to Write/Admin. See [current validation status](../docs/VALIDATION.en.md) for receipts and limitations.

`onelake-role-count` is not a guaranteed SQL-mode API. The current follow-up returned an explicit statement that system-catalog querying was not executed, so the initial zero is not used to determine mode. HTTP 200, final explanation and a source link alone do not establish SQL execution.

`python3 -m wizard track4-internals </dev/null` reads operator/query-user metadata, workspace/item ACLs including GraphModel, OneLake roles/effective access, account eligibility, relevant AI settings and existing logs; each caller reads only their own noninteractive Entra events. Default audit scope is 90 minutes/30 rows; an existing `--request-id` derives a maximum 15-minute telemetry span, pads one minute each side and bounds collection to 200 rows, skipping the redundant recent audit. It also checks each caller's SQL token eligibility without injecting tokens into SQL/the model or executing SQL. Settings/permissions are unchanged. Raw policies, usernames, IP/device data, tokens and error sentences are excluded. Failed/partial collections never become successful authorization results.

This read-only diagnostic also compares each caller's complete Lakehouse table inventory, exact endpoint connection binding, order-table OneLake Delta catalog metadata, and Data Agent publication/endpoint discovery. It also initializes/lists tools on the published Fabric MCP as each actual caller, without a tool call or business query. Private names, addresses, column names and tool descriptions are excluded from summaries. Data Agent definition export is compared too, but [that API itself requires both Read and Write](https://learn.microsoft.com/rest/api/fabric/dataagent/items/get-data-agent-definition). Query-user export denial therefore neither proves published-query denial nor justifies Write. Lakehouse `ReadAll` and Data Agent `ReadAll` apply to different items.

The **post-restart comparison before the additional read grant** confirmed exact Lakehouse–SQL endpoint binding and query-user `ReadData`. Missing Lakehouse `ReadAll` was then a hypothesis dependent on unknown User/Delegated identity mode. Native SQL still fails after the Tables-only grant above, so that absence is not used as a sole explanation. Query-user GraphModel `Read` versus operator `Execute` remains a concrete difference, not a proven sole cause of its 400 or SQL failure without a grant counterfactual. The earlier complete request-window audit observed two operator SQL issuances versus six query-user Fabric issuances. Actual-user SQL login/SELECT subsequently succeeded, but cached tokens/audit aggregation still prevent never-reached-SQL or universally-successful-OBO claims. See [current validation status](../docs/VALIDATION.en.md) for the latest grant and remaining provider-trace requirements.

The final ordinary five-source Q1 returned Ontology-linked CSV `1500,919,0.613,581,0` and a Graph explanation of node-type `Campaign` access failure. Returned numbers were not relabeled as SQL Data Agent success; the following query-user SQL-only call still failed. The same original question does not guarantee identical server-generated SQL/GQL.

**Repairing an existing output-format error:** Native answers use ordinary `text` mode with instructions to return only the two-field JSON; the CLI strictly checks actual JSON, fields and scenario. This is not a service-enforced output schema. The current project Responses route rejects `json_schema`, although the same model supports it through the account route; `json_object` requires a `json` keyword in plain-question/approval input. Neither mode is used, so Q1–Q5 input stays unchanged. Explicitly upgrade from the exact current version while preserving it. This example assumes `.env` pins `1`; use `2` in both commands when that is the current pin:

```bash
python3 -m tools.provision_track4_agent --upgrade-agent-from 1
# After reviewing/validating the plan, specify that same version:
python3 -m tools.provision_track4_agent --apply --upgrade-agent-from 1 \
  --confirm-tenant "$APPROVED_M365_TENANT_ID"
```

This mode requires the previous definition to match except for a reviewed legacy output format, creates/reuses a new version, and grants the project-scoped query-user role. It verifies the new version before compare-and-swap of the old `.env` pin; old versions are not deleted. Process environment overrides of `FOUNDRY_AGENT_VERSION` are refused. No Fabric item query, capacity resume or source change is performed. Select the new version and start a new conversation in Playground too. JSON input/output-format errors are HTTP 400, separate from the user's authorization HTTP 403.

Full setup/wizard runs the same `track4-agent` preparation after `knowledge`; no separate hosting step exists. The new default name is `iq-demo-track4-native`, preserving old function/adapter agents. Other defaults are `iq-demo-agent-kb`, `iq-demo-sql`, `iq-demo-graph` and `iq-demo-native-kb`. `FOUNDRY_MCP_TRANSPORT=native` is the default; the endpoint is derived from the pinned Search service, KB and API version. Another KB or App Service endpoint is rejected. Confirmed agent version, Data Agent IDs and project/connection values are persisted.

`tools.provision_track4_remote`, `tools.track4_mcp_server` and `track4/mcp/requirements.txt` remain only for the **explicit `FOUNDRY_MCP_TRANSPORT=adapter` alternative**. Native setup/run never calls them or creates App Service.

**Data Agent boundary:** this uses [F2 or higher](https://learn.microsoft.com/fabric/data-science/how-to-create-data-agent) and [Graph sources in preview](https://learn.microsoft.com/fabric/data-science/data-agent-add-datasources). Examples/instructions do not prove the exact SQL/GQL ran. Native MCP takes `{"query_variants":["Q1: <complete question>"]}` with one string, maximum 400 characters. Rewriting, truncation, extra arguments and duplicate calls are rejected. Retrieve API `alwaysQuerySource`/`failOnError` options cannot be added to this MCP input. Five attached sources do not prove all five executed.

Native MCP grounding does not guarantee full Retrieve API `activity`/`references` or the adapter's `modelEvidence` envelope. The native agent returns `{"scenarioId":"Q1","answer":"..."}`. The CLI checks shape/scenario and approval/response chaining and preserves actual grounding/call IDs. It never reconstructs source tables from prose or claims exact metric checks without them. Existing strict SQL-value/verbatim-excerpt validators remain in explicit diagnostic/adapter paths.

`--legacy-direct` retains the old direct SQL/GQL path only for diagnostics, with `acceptanceEligible: false`; it cannot complete the whole demo. Missing new configuration never triggers fallback. Old `--provision` and `--prepare-knowledge` switches require this explicit diagnostic mode.

Reports distinguish `agentResponseStatus`, `agentExecutionStatus`, `nativeGroundingStatus`, `evidenceValidation` and `metricValidation`. A completed native answer does not prove source-level acceptance: results remain **unverified**, `acceptanceEligible: false`, not a Fabric/Work IQ failure. Actual tool errors and cleanup failures remain failures. No local retrieval fills gaps. Conversation deletion does not guarantee individual-item deletion; review Foundry retention.

Failed answer validation now preserves `agentDiagnostics`: failure stage, conversation/approval IDs, each response ID, output types, model and integer usage counters. This summary excludes prompts, tool contents, encrypted reasoning and tokens. `track4-diagnose` narrowly compares approval-time tool selection, explicit model selection and registered-agent support on the account route, without changing production routes or permissions. Operator-only inference controls never replace query-user agent execution; diagnostic exit `1` does not mean demo success.

If a diagnostic/source-trial Responses continuation fails after approval, persisted conversation items are inspected before deletion. Only item-type counts and allowlisted tool-error codes, statuses and fixed signals are retained. Inspection failure never masks the original error or cleanup. A missing persisted `mcp_call` does not prove the source was never called.

## Native MCP implementation and deployment status

Current `.env` pins `gpt-6.1-sol` and remote `iq-demo-track4-native` **v4** in the existing answer account; ordinary `python3 -m wizard track4 </dev/null` uses this target. It reuses the same five-source KB, connection, query user and roles. Query-user 403, JSON-input 400 and approval-state handling were repaired; Q1–Q5 final text returned with the new model and some Ontology-linked aggregates subsequently appeared. **SQL-source execution, Graph relationships, internal business-policy grounding and per-source validation remain incomplete.** Adopting the defaults changed only two local configuration values, without creating a deployment/agent or changing capacity/billing. Original `gpt-6.2-sol`/v3 are preserved; their project Responses empty-answer defect is not claimed repaired. See [current validation status](../docs/VALIDATION.en.md).

Original-model/v3 recovery actually exercised API versions, input shape, token budget, storage/polling/background and **the existing agent-specific stable endpoint**. With version 3 pinned by header and a fresh conversation under that endpoint, actual query-user Q1 completed MCP but returned only `mcp_call` and `reasoning` (1,431 input + 327 output tokens, no answer). No new publishing step was missing; switching to this endpoint is not a verified fix. The production CLI remains unchanged and diagnostic state was cleaned up. Alternative outcomes, existing AzureDiagnostics queries and support request IDs are preserved in [Validation status](../docs/VALIDATION.en.md).

The previous App Service B1 `InternalSubscriptionIsOverQuotaForSku`/limit-0 rejection is **historical adapter deployment evidence**, not a native prerequisite. Native MCP needs no App Service quota increase. Existing models, F2, Search and billing policies are preserved.

## Previous source execution status (2026-12-06 UTC)

The December 5 receipt classified valid Work IQ text as `no-evidence` because structured citation metadata was absent, preventing synthesis. That was an overly strict validator condition, not evidence of a Work IQ service failure. The isolated Q1 at 12:58:39 UTC on December 6 returned HTTP 200, successful Work IQ activity, one reference, 10,648 text characters and 24 Markdown links including duplicates. Source-bound, nonempty text now yields `succeeded`, with `citationMetadataStatus: not-provided` recorded separately. `[workiq-N]` cites returned text, not proof of original-document citation flags.

The December 6 aggregate's GQL Q1–Q5 `429 CapacityLimitExceeded` and unified KB `502` for the required Ontology source are separate blockers. Historical failure receipts are not retroactively marked successful, and ARM `Active` does not establish restored queries. See [Validation status](../docs/VALIDATION.en.md) for receipts and resume conditions.

Only the exact native per-document title/content-size warning is nonblocking and preserved in JSON/Markdown. Other warnings, actual errors, empty evidence and missing final excerpt citations still block. Supplied structured Work IQ citations retain their filtering/HTTPS checks; absence alone is not failure. Native Web citations can lack a page observation timestamp; reporting does not invent one.

## Historical A/B blocker (2026-12-04 UTC)

This diagnosis predates the single-tenant migration and is not the current blocker.

Q1 successfully queried SQL, native Ontology, direct GQL and public web, but Work IQ prevented synthesis. A native Work IQ-only reproduction as AdilE at 14:15 UTC exposed **`AADSTS700236`** inside the `502` response. Exchange from B's system-assigned Search identity to A's single-tenant Work IQ app is rejected. User sign-in and knowledge-base metadata do not verify that exchange.

The runner reports source error codes and safe request IDs instead of free-form error bodies, tokens or prompts. `workiq-auth` plans/audits block this tenant combination; apply also stops after ARM verification and before Graph writes. Retaining B's Fabric/Ontology requires a supported path, such as a separate Work IQ Search service in A, but additional billable-resource approval and retrieval-path separation are **not completed**. Sign-in or re-consent alone is not evidence that the 502 is fixed.

See [Validation status](../docs/VALIDATION.en.md) for evidence, subsequent SSO status and report locations. After the approved topology is ready, run `python3 -m tools.run_track4_demo --interactive` and verify all five sources and synthesis for Q1–Q5. No access-control demo or separate restricted-user tests are included.

## Scenario guide

| Scenario | Business question and source boundaries |
| --- | --- |
| Q1 | Compare campaign-attributed orders with payment success records. Retries count as success, and unknowns remain in the denominator; this is not initial approval or conversion. |
| Q2 | Compare returns and Complaint tickets for delayed vs. other orders with shipment records. GQL illustrates shipment–order–return links; it does not establish cause. |
| Q3 | Compare promotion-type net-to-gross and the share of orders placed by repeat customers. The share is order-weighted; existing M365 documents can contain conflicting proxy values and must not override SQL. |
| Q4 | Compare cancellation and inquiry rates for orders with products ever appearing in stockout snapshots. The snapshots are not aligned to order dates; GQL examples are not stockout-filtered. |
| Q5 | Compare repeat customers within channel, tier, and return-reason segments. GQL shows individual return relationships; SQL measures overall purchase history, not post-return purchasing. |

Use the full definitions in [Track 1](../track1/README.en.md#metric-definitions-and-caveats) and the limitations in [scenarios.json](scenarios.json). Existing Track 2 materials are independently authored workshop narratives, not verified metric outputs; compare their claims with the current SQL query result.

## Work IQ demo user

After Track 2 publication, run the plan to see the isolated tenant's query user UPN and unused SharePoint seats. When the query user UPN and object ID are empty, the default `demo` UPN comes from the tenant's initial `onmicrosoft.com` domain. The plan uses the existing `m365-admin` CLI cache or an already approved, process-only `WORKIQ_ADMIN_GRAPH_TOKEN`. Creating a user requires an [approved delegated Graph scope for user creation](https://learn.microsoft.com/graph/api/user-post-users#permissions) and the corresponding admin role. It does not request new sign-in or consent.

```bash
python3 -m tools.run_demo setup workiq-user
# Use the plan's reviewed tenant UUID and query user UPN in the two variables below.
python3 -m tools.run_demo setup workiq-user --apply \
  --confirm-tenant "$APPROVED_M365_TENANT_ID" --confirm-user "$APPROVED_WORKIQ_QUERY_UPN" --share-samples
python3 -m tools.run_demo setup workiq-user --share-samples
```

Apply verifies an enabled `Member` with no directory roles before pinning `IQ_WORKIQ_ACCOUNT` and `IQ_WORKIQ_USER_OID` in `.env`. Repeat runs reuse the pinned account and never reset its password. They stop if the UPN is taken by an unpinned account or the pinned object is missing. On POSIX, the temporary password is handed off only in `~/.iq-workshop-workiq/demo-<tenant-id>.txt` (directory `0700`, file `0600`). Sign in as `demo`, change the password and complete any required MFA, then delete the file. Only its path, not its contents, is printed. If the creation result is uncertain, inspect the tenant first. The script never overwrites the handoff or automatically recreates the user.

**Switch to an existing query user:** In **Entra ID → Users** in the isolated M365 tenant, verify the approved enabled non-admin `Member`'s sign-in UPN and object ID. Update `IQ_WORKIQ_ACCOUNT` and `IQ_WORKIQ_USER_OID` together in `.env`. Run `workiq-user` to verify that both match the existing cloud-only account, and use that UPN for `--confirm-user` above. This path does not create an account or reset a password. Recheck the new user's SharePoint license and file access, Work IQ billing assignment, and `access_as_user` consent. Sign in through Microsoft's browser page, never with a password in a command or `.env`.

`--share-samples` uses the existing publisher browser session (`prompt=none`) or an approved `GRAPH_ACCESS_TOKEN`. It checks the publication receipt, live path, and Word body for each Participants SharePoint file: `SP10`, `SP06`, `SP08`, `SP07`, and `SP09` for Q1–Q5, respectively. It grants the selected user read access only to those files. It does not grant site-wide, folder-level, Teams, mailbox, or administrator access or send invitations by email. Reruns verify existing grants and write only the missing grants; without `--apply`, the command is read-only. Reconcile any uncertain result with the read-only command before applying and do not replay an existing grant. Omit `--share-samples` to prepare just the account.

Internal users also need a [SharePoint license](https://learn.microsoft.com/office365/servicedescriptions/sharepoint-online-service-description/sharepoint-online-service-description). To assign an approved unused seat, add `--license-sku "$APPROVED_SHAREPOINT_SKU_ID" --usage-location "$APPROVED_USAGE_LOCATION"` to the apply command. Use the SKU UUID from the plan and an approved two-letter country code such as `KR`. This enables SharePoint only on an existing seat; it does not buy or move seats or modify an existing assignment. File permission read-back is not proof of document access or a successful native Work IQ query.

**Historical verification (2026-12-01):** At that time, the non-admin query user's SharePoint license and five file read grants were verified; billing reads returned `403`, and Preview/apps/consents were unconfigured. Setup and live retrieval have since progressed. Do not treat this history as the current blocker; use the single-tenant execution status above.

## Work IQ billing

`workiq-billing` uses the [Microsoft Graph Cost Management beta API](https://learn.microsoft.com/microsoft-365/copilot/extensibility/api/admin-settings/cost-management/overview). Use a private static security group in the isolated M365 tenant. Its only direct member must be the query user pinned by `IQ_WORKIQ_ACCOUNT` and `IQ_WORKIQ_USER_OID`; the group cannot be mail-enabled or role-assignable. The script does not create groups or change membership.

Instead of copying UUIDs, use the existing admin session to look up IDs and save them in `.env`. Choose the command that fits. When passing names, use the exact display names of reviewed resources.

```bash
# Resolve the current effective policy and its single assigned group.
python3 -m tools.run_demo setup workiq-billing --discover-ids

# Look up a reviewed existing policy and group by exact names before assignment.
python3 -m tools.run_demo setup workiq-billing --discover-ids \
  --billing-group-name "$APPROVED_WORKIQ_GROUP_NAME" --billing-policy-name "$APPROVED_WORKIQ_POLICY_NAME"

# Find only the existing group before creating a new policy. No Copilot billing API calls.
python3 -m tools.run_demo setup workiq-billing --discover-ids group \
  --billing-group-name "$APPROVED_WORKIQ_GROUP_NAME"
```

Discovery only reads from Graph. `status: ready` means the requested `savedIds` were verified and saved to `.env` without overwriting existing values. Duplicate names, multiple assigned groups, extra members, conflicting pins, or a required read returning `403` prevent saving. Check `effectiveBilling` separately: it is `unverified` when only the pair of IDs is confirmed and `not-checked` in group-only mode.

Full discovery uses existing delegated `User.Read`, `Directory.Read.All`, `CopilotCostManagement-UserData.Read.All`, `CopilotCostManagement-Policy.Read.All`, and `CopilotCostManagement-Assignment.Read.All` (the corresponding `ReadWrite.All` scopes also allow policy and assignment reads). It uses the existing isolated M365 admin CLI session or an already approved, process-only `WORKIQ_ADMIN_GRAPH_TOKEN`. It never prompts for sign-in or consent or falls back to saving only the group when full discovery fails.

| Mode | Approved settings |
| --- | --- |
| Reuse an existing policy | Review `IQ_WORKIQ_BILLING_GROUP_ID` and `IQ_WORKIQ_BILLING_POLICY_ID` saved by discovery, or pin the approved UUIDs directly. The policy must be a selected-groups policy that enables only Work IQ, has a finite monthly cap, and has a provisioned pay-as-you-go resource. A policy with a different group audience is not modified. |
| Create a policy | Leave the policy ID blank and set all of `IQ_WORKIQ_BILLING_SUBSCRIPTION_ID`, `IQ_WORKIQ_BILLING_RESOURCE_GROUP`, `IQ_WORKIQ_BILLING_REGION`, and `IQ_WORKIQ_MONTHLY_CREDITS`. The isolated M365 admin CLI session must see the exact existing enabled subscription and resource group in the same tenant. Use a billing-geography key (e.g. `UnitedStates`), not an ARM region (e.g. `eastus`). The approved positive whole-credit cap applies to both the policy and each user and resets monthly in UTC. |

Read-only mode checks the query user and effective billing using the current `m365-admin` CLI session or process-only `WORKIQ_ADMIN_GRAPH_TOKEN`. Apply requires preapproved delegated `User.Read`, `Directory.Read.All`, `CopilotCostManagement-UserData.Read.All`, `CopilotCostManagement-Assignment.ReadWrite.All`, and either `CopilotCostManagement-Policy.Read.All` for reuse or `CopilotCostManagement-Policy.ReadWrite.All` for creation. Creation also requires a Billing or Global Administrator. Apply uses the existing admin CLI session, an already approved token, or preconsented `IQ_WORKIQ_PROVISIONING_CLIENT_ID` with existing browser SSO (`prompt=none`). It does not request consent.

```bash
python3 -m tools.run_demo setup workiq-billing
# Use the approved isolated M365 tenant UUID and pinned query user's UPN.
python3 -m tools.run_demo setup workiq-billing --apply \
  --confirm-tenant "$APPROVED_M365_TENANT_ID" --confirm-user "$APPROVED_WORKIQ_QUERY_UPN" \
  --ack-preview-and-billing
```

The new policy starts `disabled` without an audience. The group is linked only after Microsoft provisions the billing resource on the approved target. No subscription or resource group is created. In billing audit or apply mode, `ready` means Graph confirmed the user's Work IQ consumption allowance and a ready policy and billing instrument. A `403`, an unevaluated balance, another effective policy, or an exhausted limit is not a missing assignment.

Keep the policy ID and non-secret write-attempt IDs (`IQ_WORKIQ_BILLING_CREATE_ID`, `IQ_WORKIQ_BILLING_LINK_ID`) in the ignored `.env`. Rerun with the same settings to read back pending provisioning or assignment. If a write is uncertain, do not clear its attempt ID or replay it via another route. Inspect the policy (named `IQ Workshop Work IQ` followed by the user's object ID without hyphens) and its group audience in M365. If creation is confirmed but the ID was not saved, pin the reviewed policy ID to resume.

This stage does not activate Preview or grant app consent. Graph beta has no documented **Auto-apply new services** field; check that it is off in [M365 admin center → Copilot → Cost Management → Configuration](https://learn.microsoft.com/en-us/copilot/implement/usage-based-billing-copilot-credits-setup). If setting up the first policy in the portal, use **Customize setup configuration**, not default **All users** activation. Select only the approved group and **Work IQ API for custom apps and agents**.

## Automatic Search and knowledge base setup

Use the [post-login run](../README.en.md#post-login-run) with existing services and permissions. The [one-time setup](../README.en.md#3-set-up-one-stage-at-a-time) below reads `.env` and asks you to verify the displayed tenant before applying. Keep `IQ_SEARCH_RESOURCE_GROUP` separate from the Foundry model stacks. `IQ_KB_MODEL_*` selects a ready [supported planning model](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base#supported-models), which can be in a different Foundry account from the answer model.

**To retain web/final-answer models and M365 in A while placing Fabric, Search, and its planner in B**, first review the [A/B split settings and limitations](../docs/SETUP.en.md#split-search-tenant). `search-model` prepares B's planner; `search`/`knowledge` confirm B's tenant. This alone does not make Work IQ work: the previous path federating B's identity to A's single-tenant app failed live with `AADSTS700236` and is blocked on reapply.

1. Review the offline plan. After approving the Basic-tier cost, create or reuse the dedicated Search service:

   ```bash
   python3 -m tools.run_demo setup search
   python3 -m tools.run_demo setup search --apply
   ```

   The script checks the Fabric Ontology and existing planning deployment, creates a Basic Search service with a system identity and keyless data access, and assigns the Azure user Search roles and the Search identity model access. It only reuses a matching tagged service; it never replaces a different one. It reads back the role assignments at their exact resource scopes before writing the Search endpoint and managed identity ID to `.env`. If setup stops after creating the service, rerun with the same settings to reuse it. The Azure user needs creation and role-assignment permissions. Search Basic and model use incur charges.

2. Prepare the [demo user](#work-iq-demo-user) and [billing assignment](#work-iq-billing), then check the remaining Work IQ settings in the **configured Track 2 tenant**, which may be the Azure/Fabric tenant. The audit never launches a sign-in or consent prompt. You can check policy visibility, the Work IQ service principal, and apps with the demo names before selecting a query user.

   ```bash
   python3 -m tools.run_demo setup workiq-auth --check-existing
   python3 -m tools.run_demo setup workiq-auth --apply --ack-preview-and-billing
   ```

   The audit uses the current `m365-admin` CLI cache or an already approved `WORKIQ_ADMIN_GRAPH_TOKEN`. Graph billing reads need `CopilotCostManagement-Policy.Read.All` and `CopilotCostManagement-UserData.Read.All` for the user check. A `403` means policy state was not verified. Audit exit code `2` indicates missing or unverified prerequisites, not that a new policy is needed.

   Apply checks that the pinned user can consume Work IQ, the effective policy is enabled, and its Azure billing resource is provisioned. It needs already approved `User.Read`, `Directory.Read.All`, `Application.ReadWrite.All`, and the billing read scopes, using either the configured provisioning app and existing administrator browser SSO (`prompt=none`) or a `WORKIQ_ADMIN_GRAPH_TOKEN` for the same tenant and administrator. Provide the token only in the process environment, never in `.env`.

   If the Work IQ service principal is missing, the M365 tenant's Global Administrator can add `--enable-workiq` after reviewing Preview and billing risks. If user assignment is missing, you can also link an **existing approved policy and group**. Set `APPROVED_WORKIQ_POLICY_ID` and `APPROVED_WORKIQ_GROUP_ID` to their approved UUIDs; omit both flags if the user already has an effective assignment.

   ```bash
   python3 -m tools.run_demo setup workiq-auth --apply --ack-preview-and-billing --enable-workiq \
     --assign-billing-policy "$APPROVED_WORKIQ_POLICY_ID" --billing-group "$APPROVED_WORKIQ_GROUP_ID"
   ```

   Linking a group requires preapproved `CopilotCostManagement-Assignment.ReadWrite.All` and can activate charges. The group's members are the billing audience; do not add other members. App setup does not proceed until effective user billing is confirmed. Use the separate [`workiq-billing` stage](#work-iq-billing) if you need to create a policy.

   Apply reuses matching apps and federation and prepares missing ones, but does not grant consent by default. Run each grant below only if separately approved. Set `APPROVED_M365_TENANT_ID` to the approved tenant UUID and `APPROVED_WORKIQ_QUERY_UPN` to the approved UPN matching `IQ_WORKIQ_ACCOUNT`. These writes need preapproved `DelegatedPermissionGrant.ReadWrite.All` and an appropriate administrator role. Admin consent for `WorkIQAgent.Ask` is tenant-wide and **not** the Track 2 publisher-only consent.

   ```bash
   python3 -m tools.provision_workiq_auth --apply --confirm-tenant "$APPROVED_M365_TENANT_ID" \
     --ack-preview-and-billing --grant-admin-consent --confirm-admin-consent-tenant "$APPROVED_M365_TENANT_ID"
   python3 -m tools.provision_workiq_auth --apply --confirm-tenant "$APPROVED_M365_TENANT_ID" \
     --ack-preview-and-billing --grant-user-consent --confirm-user "$APPROVED_WORKIQ_QUERY_UPN"
   ```

   The script records only non-secret app, user, and federation IDs in `.env`. Completed setup is not evidence that retrieval succeeded.

3. After M365 setup and explicit risk review, set `IQ_WORKIQ_PREVIEW_ACK=acknowledged`. New single-tenant initialization/reviewed wizard migration selects `FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE` and `FOUNDRY_IQ_WEB_SOURCE`: setup creates three sources and one new KB. Only legacy configurations with a blank unified name retain two single-source KBs:

   ```bash
   python3 -m tools.run_demo setup knowledge
   python3 -m tools.run_demo setup knowledge --apply
   ```

   Existing mismatched definitions are not overwritten. If a stage is interrupted, fix the reported blocker and rerun it with the same settings; role propagation can take several minutes. Creating definitions does **not** prove successful Ontology/Work IQ retrieval, source permissions, or model invocation. Complete the preflight below, then run the scenarios to verify them.

## Configure the sources

### Fabric SQL, Ontology, and GraphModel

1. Select the existing Track 1 workspace, Lakehouse, Ontology, and materialized GraphModel. Set `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID`, `FABRIC_ONTOLOGY_ID`, and `FABRIC_GRAPH_MODEL_ID`. The Fabric **user** (the Azure user by default) needs SQL read access and Fabric Graph workspace access. [Fabric-only sign-in](../docs/SETUP.en.md#separate-fabric-login) preserves Azure/M365 authentication. Preflight checks the Ontology-to-Lakehouse binding and the GraphModel projection; GQL runs only during scenario execution.
2. Prepare Search in a [supported region](https://learn.microsoft.com/azure/search/search-region-support), in the same tenant as Fabric and M365. Connect the [Fabric Ontology source](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-fabric-ontology), Work IQ and Web to the same unified KB with a supported model and retrieval reasoning. Ontology remains preview; the source-only KB requirement applies only to the legacy separated path.
3. Give the Fabric user permission to read the Search knowledge base/source definitions, retrieve from Search, and access the Fabric data. If different from the Azure operator, approve and grant that user's additional permissions separately. Different Fabric/Search tenants cannot be fixed by sign-in alone; full setup stops before writes. For an Azure OpenAI model using Search managed identity, grant the Search identity model access as described in the [knowledge-base prerequisites](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base#prerequisites).
4. Set `FOUNDRY_IQ_SEARCH_ENDPOINT` to the HTTPS `*.search.windows.net` endpoint, `FOUNDRY_IQ_KNOWLEDGE_BASE` to the Ontology knowledge base, and `FOUNDRY_IQ_ONTOLOGY_SOURCE` to its source name.

<a name="cross-tenant-native-work-iq"></a>

### Native Work IQ tenant constraints

In a single tenant, set `IQ_AZURE_TENANT_ID` and `IQ_M365_TENANT_ID` to the same UUID. The Azure operator, publisher, and admin may share an account, but the query user remains a separate non-admin and all four login caches stay isolated. App/federation/consent/billing setup below is still required. Account-context isolation is supported, but native Work IQ with this single-tenant app and another tenant's Search identity fails and is blocked on apply.

Work IQ is public preview. Microsoft warns that the knowledge source can use **action capabilities**, incur charges, and process data outside the Azure compliance boundary. The fixed retrieval prompts do not enforce a read-only service boundary or restrict results to workshop folders. Before enabling it, review tenant policy, data handling, billing, and permissions with the authorized owners; use an isolated demo user with access only to appropriate synthetic content.

1. In the Track 2 Microsoft 365 tenant, enable Work IQ and its Copilot Studio usage-based billing plan, and assign the querying user. Configure the customer-owned Work IQ API app with `api://<app-id>/access_as_user`, `WorkIQAgent.Ask`, and required administrator consent. This consent is separate from the existing publisher-only Microsoft Graph consent.
2. Configure the Search managed identity and its federated credential on the Work IQ app **in the same tenant**. Setting `entraAppAuthentication.tenantId` does not bypass Entra's trust restrictions. The issuer must remain the actual Search tenant's v2.0 issuer. Configure a public client permitted to request `access_as_user`, including `http://localhost` for [interactive desktop sign-in](https://learn.microsoft.com/entra/identity-platform/scenario-desktop-app-registration). Follow the [official Work IQ setup](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq).
3. Prepare Work IQ, Ontology and Web on the **same Search service** without overwriting older definitions. Then apply `track4-agent` to connect two Data Agent sources to the new five-source KB and register the remote agent. The KB adapter carries both source authorization headers and requires all five native activities. A second Work IQ-only KB and direct SQL/GQL remain explicit legacy diagnostics only.

   Native Web returns summarized structured `sourceData`, not verbatim page text. Each Web citation is bound to its own returned grounding and safe URL. Code/local tests do not prove live A retrieval: the saved B configuration remains unchanged until approved migration/deployment, followed by actual Q1–Q5 verification.

   Unrestricted Web parameters can be returned as `{"domains": null}` or `{}` when Search omits the null field. Setup and runtime accept only these equivalent forms; actual domain restrictions, unknown Web parameters and malformed responses remain rejected. Existing sources are not overwritten.
4. Set the following values outside source control:

| Setting | Meaning |
| --- | --- |
| `FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_WORKIQ_SOURCE` | Names of the dedicated Work IQ knowledge base and source |
| `IQ_WORKIQ_APP_ID`, `IQ_WORKIQ_CLIENT_ID` | Work IQ API app client ID and the public client app ID |
| `IQ_WORKIQ_USER_OID` | Object ID of the intended user **in the Track 2 tenant**, not the Azure user's ID |
| `IQ_M365_TENANT_ID` | Track 2 tenant ID; optional when `track2/provision-config.local.json` supplies it |
| `IQ_WORKIQ_ACCOUNT` | Sign-in UPN of the approved non-admin querying user. Required for post-login setup. |
| `IQ_WORKIQ_PREVIEW_ACK=acknowledged` | Explicit confirmation that Preview governance, billing, data handling, and action risks were reviewed |

Before running scenarios, sign in to your default browser as the configured Microsoft 365 querying user. MSAL obtains an `access_as_user` token from that session; missing SSO or consent blocks the run rather than asking for new permissions. The token must match the configured tenant, user object ID, app, client, scope, and expiry; it stays in memory. The report distinguishes the pinned user object ID from the sign-in hint. Do not share a user's token or reuse their evidence for another user.

The [full wizard](../wizard/README.en.md) detects missing query-user SSO when authentication is needed after app/consent preparation, and automatically opens account selection/MFA once with the same `access_as_user` scope. This works for fresh runs and `--resume`. For standalone Track 4 runs, explicitly allow the same recovery with `--interactive`. A real terminal is required; omitting the option preserves existing-SSO-only behavior. Authenticate yourself as `IQ_WORKIQ_ACCOUNT`; administrator, publisher or Azure CLI sessions cannot replace this identity. Missing consent, a different user, invalid tokens, cancellation or failed recovery stops the run. Cancel NEW permissions-consent pages and review them separately. No new consent or persistent token cache is created, so later runs may need sign-in again depending on browser-session state.

## Run Q1–Q5

After completing [environment setup](../docs/SETUP.en.md), check the existing resources:

```bash
python3 -m tools.run_track4_demo --preflight-only
python3 -m tools.run_track4_demo --scenario Q1
python3 -m tools.run_track4_demo
```

For `Work IQ SSO failed: login_required`, run the following in the same terminal and complete account selection/MFA as the displayed query user. It runs only Q1 without creating resources or granting permissions:

```bash
python3 -m tools.run_track4_demo --scenario Q1 --interactive
```

In a live-run report, `preflight.workIQAuthentication.status=ready` confirms query-user authentication. A later Work IQ `/retrieve` HTTP error or missing evidence can still fail the scenario; distinguish successful authentication from a successful complete scenario.

Successful Work IQ activity with linked, nonempty passages yields source status `succeeded` even without structured citation metadata. `citationMetadataStatus` records availability, not independent original-document verification or whole-demo acceptance. Inline links are not converted into citation flags that the service did not return.

Preflight reads resource definitions only; it does not authenticate the Work IQ user or prove SQL/GQL retrieval, Work IQ access, Web Search, or inference. A successful scenario requires evidence from all five sources in the current run and a completed answer with valid `[sql-Qn]`, `[ontology-N]`, `[graph-1]`, `[workiq-N]`, and `[WEB-Qn-NN]` citations. An error, partial retrieval, empty result, or missing citation prevents success.

If you need a new Foundry answer deployment, set the dedicated group and account in `.env`. The setup stage also reads the subscription from `.env`. Run the scenarios above once the deployment is ready.

```bash
python3 -m tools.run_demo setup track4-model
python3 -m tools.run_demo setup track4-model --apply
```

This setup stage provisions or reuses the dedicated account and account-scoped inference role. It does not create Search resources, change Fabric/M365 permissions, or grant consent. Azure model, Search, and Work IQ usage may be billed.

Review `outputs/track4/<UTC-run-id>/demo.json` and `demo.md` for agent name/version, the GQL example template and its trace limitation, graph rows, Ontology/Work IQ activity/reference IDs, links and citations. These private reports may contain sensitive evidence; restrict access and do not commit them. At most five GQL examples are not approved aggregate metrics.

The older `tools.live_demo --track all --scenario Q1` remains a separate legacy SQL/Graph Search/Web flow with its existing identity and status rules.
