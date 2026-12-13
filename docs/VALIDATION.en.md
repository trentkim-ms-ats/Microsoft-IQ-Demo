# Validation status

[한국어](VALIDATION.md) · **English**

The current published SQL Data Agent preflight recognizes JSON file references and explicit order-count results as well as CSV. The records below preserve historical behavior and observations. A subsequent direct MCP call as the query user mentioned CSV, so the earlier block cannot be attributed conclusively to a JSON response.

## Q1 raw-status campaign comparison (2026-12-12 13:47–13:50 UTC)

Without changing or republishing either existing agent, the `q1-raw-campaign` diagnostic explicitly requested the four raw tables, raw payment status and per-campaign aggregation in a SQL-only KB trial. All 60 returned CSV rows matched the 60 Q1 baseline rows separately executed as the same query user from `track1/queries.sql`, including campaign ID/name and order/approved/failed/unknown counts. The agent returned more percentage decimals, so those rates were rounded to two decimal places before comparison; all matched.

Among Query Insights candidates for the query user during the invocation, the 13:48:21 UTC statement (`a42f6406-ddcc-4728-a8b1-94646dd8b68e`, 60 rows) compares raw `workshop_payments.payment_status` with `SUCCESS`, `RETRYSUCCESS` and `FAILED`, and aggregates payment flags by order and distinct campaign/order pairs by campaign. Its expressions differ from the baseline: notably, it does not round the percentage and it uses `DISTINCT` on the campaign list. Time, user and row count are compelling correlation, not a direct Foundry-request-to-SQL-statement link.

This is a **modified diagnostic question in a SQL-only trial**, not proof that the original Q1 or full five-source demo recovered. The shared KB was temporarily changed to SQL-only; restoration of all five sources and conversation deletion were confirmed. The new diagnostic question changes only local code; neither the existing Data Agent nor the Foundry agent was modified or republished. Evidence: `outputs/dev-wizard/20261212T134632859315Z/source-trial/trial.json`, `outputs/dev-wizard/20261212T134958125952Z/q1-review/review.json` (contains SQL text; review before sharing).

## Q1 payment aggregation and Q2 source isolation (2026-12-11 17:25–17:49 UTC)

**Unresolved:** SQL-only Q1 returned zero successfully paid orders out of 1,500. Local source payment rows include 814 `Success`, 444 `RetrySuccess`, 745 `Failed`, and zero `AUTHORIZED`. The Q1 baseline sum of 1,380 campaign-level successful orders is not a global distinct-order count. The generated SQL and its result semantics are not established, so the discrepancy remains unexplained.

An operator's 90-minute Query Insights check found a successful query-user statement near the Q1 run (17:30:32 UTC, statement ID `e0a5fd2f-b53f-4001-9b5e-4191b2fc91ed`) containing `Success` and `RetrySuccess` literals, not `AUTHORIZED`. This record does not confirm the previous hypothesis of a mistaken raw `AUTHORIZED` comparison. The check reports literal presence only, not the SQL text, parameters, predicates, or request correlation; it does not establish that this statement produced Q1. Other statements at 17:06 and 16:45 contained `AUTHORIZED`, also without causal correlation. `python3 -m wizard fabric-query-access --sql-security-check </dev/null` collects this bounded history without exporting SQL text or business rows.

| Q2 query-user control | Observation | Interpretation |
| --- | --- | --- |
| SQL-only, Graph-only, Ontology-only, Web-only | Each returned a response | Individual observations, not multi-source success or metric verification |
| Work IQ-only | Missing `x-ms-query-work-iq-source-authorization` user assertion | Separate confirmed authorization failure; the native client currently does not forward the assertion |
| Four sources without Work IQ | 90-second `GatewayTimeout`, RequestId `016fbd6e-6269-4920-a2b0-903038e145ae` | Missing Work IQ alone is not sufficient to explain the timeout |
| SQL+Graph | 90-second `GatewayTimeout`, RequestId `9aac1d15-6a21-427a-8ba2-a4643e9b3259` | Reproduced with two sources; the slow source or planning stage is unknown |
| Ontology+Web | Answer and Ontology CSV within about 46 seconds | This run responded in time; Web execution and independent metric validation remain unconfirmed |

SQL-only Q4 returned a CSV in about 25 seconds without independent metric validation. These are not repeated measurements or per-source execution traces, nor proof that source combinations themselves are the root cause. Every trial temporarily changed the shared KB, restored all five original sources with `restored-and-verified`, and confirmed conversation deletion. No existing Fabric Data Agent was republished or privilege escalated. Plain-text `knowledge_base_retrieve` errors are now classified as `agentExecutionStatus=failed` separately from response completion.

**Next checks:** (1) Have a Fabric/SQL administrator or Microsoft Support correlate the statement ID and Q1 request/UTC time to the executed SQL, parameters, JOINs, payment predicates and aggregation grain against `track1/queries.sql`; review permissions and retention before handling potentially sensitive SQL. (2) After privacy/cost review, enable Search diagnostics and Foundry tracing and ask Support to correlate the timeout RequestIds to Search planning, per-source calls/latency, retries, downstream errors and Fabric execution IDs. Search currently has no diagnostic destination, so per-source latency is unknown. (3) Validate a supported native user-delegated assertion path and app permissions/consent for Work IQ, then retest that source separately; even after its header issue is fixed, retest the four-source timeout and Q1 independently. (4) Finally rerun the original five-source Q1–Q5 as the query user and independently validate source evidence and baseline SQL metrics.

Evidence under `outputs/dev-wizard/`: `20261211T174302061636Z/fabric-query-access/access.json`, `20261211T172902056467Z/source-trial/trial.json`, `20261211T173519215377Z/source-trial/trial.json`, `20261211T173900806139Z/source-trial/trial.json`, `20261211T174422710186Z/source-trial/trial.json`, `20261211T174721092534Z/source-trial/trial.json`.

## Recheck after table reselection and publication (2026-12-11 from 16:15 UTC)

After the user selected tables and republished in Fabric, the unattended direct order-count probe returned `isError=false` and a CSV reference for both callers. The query-user RequestId is `0dc2f2c4-c6ed-4aec-9053-f5a3606f9ad0` and the operator RequestId is `22e3c1e8-ebb0-49bb-9a36-57709d7e963f`. A CSV reference alone does not establish actual result rows or success through Foundry/Search.

The operator-exported current draft and published definitions both bind the expected Lakehouse, preserve the generated instructions and examples, and select all 14 required `dbo` workshop tables. Unlike the generated definition, their table element trees include Fabric `schema_grouping` metadata and additional unselected elements. This compares the **current definition against generator code**; the actual pre-publication definition was not retained, so it does not establish which UI change or internal service state restored execution.

The previous exact element-list comparison rejected the working definition. Verification now checks the exact selected schema/table set, duplicates, binding, instructions and examples while allowing Fabric's unselected metadata. Metadata preflight alone does not establish execution. Live Track 4 execution first probes the published SQL Data Agent as the query user and stops on a tool error or absent CSV reference. This additional call can incur inference costs; a CSV reference is not SQL row validation and does not replace full-demo acceptance.

The old creation code inserted draft/published definition files directly but did not call the [staging element-selection API](https://learn.microsoft.com/rest/api/fabric/dataagent/staging/update-datasource-element) or [publish API](https://learn.microsoft.com/rest/api/fabric/dataagent/items/publish-data-agent). The current staging read also found a selected available entry and an unavailable duplicate for each of the 14 tables. This is a useful diagnostic lead, but without the previous state it does not prove the failure's cause.

For newly created SQL Data Agents only, the script now selects the 14 actual available staging table IDs and calls the official Publish API. Existing agents are never automatically republished. Intermediate state is persisted; uncertain writes stop rather than being blindly retried. **The new-creation path is tested with mocked APIs, not a live newly created agent.** No privileges were elevated; new environments still require actual query-user and full native execution verification.

Evidence: `outputs/dev-wizard/20261211T161520187417Z/fabric-mcp-permissions/diagnostic.json`, `outputs/dev-wizard/20261211T163017263609Z/track4-internals/diagnostic.json`, `outputs/dev-wizard/20261211T164946435686Z/track4-internals/diagnostic.json`, `outputs/dev-wizard/20261211T163255487856Z/preflight`.

A subsequent live five-source Q1 passed the new direct query-user diagnostic with a CSV reference, but native `knowledge_base_retrieve` returned `GatewayTimeout` at its 90-second limit (RequestId `05ebf366-af75-42a5-8151-86f9084ba7f0`). Despite response completion, source and metric validation remain `unverified`, so Q1 is not reported as successful. The timeout alone does not identify the SQL Data Agent as its cause. Evidence: `outputs/dev-wizard/20261211T163548723609Z/track4`.

On the Q1 retry, the direct order diagnostic again passed and the native response completed, but the SQL Data Agent-linked CSV had 60 rows and contained `retry_orders` and `missing_payment_orders` instead of the contract's `failed_orders` and `unknown_orders`. Its `approved_orders` sum was 0 versus 1380 in the workshop Q1 baseline. Since the executed SQL and equivalent semantics cannot be independently established, the cause remains unknown and Q1 metric validation remains `unverified`. A separate direct `sql-permissions` probe returned `isError=false` but no CSV reference for the query user; the operator call was unavailable with HTTP 500, so success for that question is not established for either caller. Evidence: `outputs/dev-wizard/20261211T164249467099Z/track4`, `outputs/dev-wizard/20261211T163957385347Z/fabric-mcp-permissions/diagnostic.json`.

## API response and delayed log investigation (2026-12-10, 14:41–14:49 UTC)

- The direct published Fabric order-count control started at 14:41:56 UTC again returned `isError=true` for the query user and `isError=false` with a CSV reference for the operator. Their Fabric RequestIds are `cf9152d6-79cd-48e2-83ca-338230583ec6` and `29ec2a80-5c04-493e-a8b9-f2e2f2957042`, respectively. Safe inspection of `_meta`, `structuredContent`, and error text exposed no downstream error code or execution identity.
- The original five-source native Q1's post-approval Foundry `create_response` logged `400` at 14:39:01 UTC after approximately 96.7 seconds, with model input/output 0/0. The project POST with Foundry RequestId `d9c916d0-53ce-4d69-8330-361a0ba516c1` also returned 400. The preceding approval request returned 200, but these logs do not identify the failing internal source or underlying rejection.
- Including request `DurationMs` expanded the sign-in audit to 14:36:24–14:40:01 UTC. The query user had 18 relevant successful events, including 15 targeting Fabric, of which two were classified as Search clients. All had error code 0 and conditional access status success. Temporal coincidence alone does not establish this request's forwarded token or execution identity. Operator audit inspection was unavailable due to Graph `401 InvalidAuthenticationToken`. The earlier absence of events in the completion-centered two-minute window does not apply to the entire request.
- After ingestion delay, the 90-minute Query Insights recheck returned 59 rows filtered to the two users, `truncated=false`. An operator order-related statement succeeded at 14:42:15 UTC and a query-user permission check succeeded at 14:43:48. Without a request-ID-to-statement-ID correlation, and given possible other identities and ingestion delays, SQL reachability or failure for a particular Fabric call remains unproven.

**Support handoff:** Provide the failed/successful Fabric RequestIds and Foundry RequestId, UTC times, same-question caller contrast, and direct SQL SELECT checks. Ask Microsoft to correlate the actual execution identity, source preparation, token delegation and downstream SQL errors in service-side traces. Search currently has no diagnostic destinations and no Foundry project App Insights connection was found. Assess privacy, region and cost before deciding whether to enable further tracing. No admin/write grants or SQL access-mode changes were made; root cause and recovery remain unconfirmed.

Evidence: `outputs/dev-wizard/20261210T144156633933Z/fabric-mcp-permissions/diagnostic.json`, `outputs/dev-wizard/20261210T144801378899Z/track4-internals/diagnostic.json`, `outputs/dev-wizard/20261210T144927875541Z/fabric-query-access/access.json`.

## Unattended recheck: direct Fabric and original Q1 (2026-12-10, 14:33–14:39 UTC)

The default `python3 -m wizard` compared two fixed questions against the same published SQL Data Agent using both actual callers. For both, the query user received MCP `isError=true`, while the operator received `isError=false` and a CSV reference. A direct-call CSV reference alone does not establish SQL execution or result values. The error `structuredContent` had `artifactName` and `deepLinkUrl` fields but no allowlisted downstream error code, HTTP status or request ID; neither response text nor field values were retained.

| Question | Query-user Fabric RequestId | Operator Fabric RequestId |
| --- | --- | --- |
| SQL permissions | `386816b9-3a02-40b1-9873-eb71d4475237` | `1a2c3026-7ea2-4d33-a508-bb10d4f3dac8` |
| Order count | `7fcc4f64-649f-4b41-807b-b4e165acc0ce` | `57500fae-1a1f-4b57-8c63-994aa9adc4dd` |

Immediately afterward, administrative SQL checks using each actual user's token returned SELECT=1 on orders/payments and `db_datareader=0` for both. The inspected tables had zero active security predicates and zero explicit table/column SELECT DENY entries. Query Insights filtered to those caller names over the previous 90 minutes was empty around 14:34 UTC; ingestion delay and lack of identity/request-ID correlation mean this does not prove SQL was not reached.

The original five-source native Q1 passed preflight but failed after approval with `400 tool_user_error`. That alone does not prove its underlying SQL cause matches the direct Fabric failure. No configuration or permissions were changed; SQL and full-demo recovery remain unconfirmed.

Evidence: `outputs/dev-wizard/20261210T143342974579Z/fabric-mcp-permissions/diagnostic.json`, `outputs/dev-wizard/20261210T143422626817Z/fabric-mcp-permissions/diagnostic.json`, `outputs/dev-wizard/20261210T143453531610Z/fabric-query-access/access.json`, `outputs/dev-wizard/20261210T143541312859Z/track4/20261210T143541599457Z/demo.json`. Recheck Query Insights after sufficient ingestion delay; if the downstream error remains unavailable, ask Microsoft Support to correlate execution identity and the internal rejection using the direct request IDs and UTC times.

## Current root-cause sequence

The confirmed finding so far is a failing direct published Fabric MCP tool call for the query user and a successful operator call. Successful MCP initialization/tool listing does not prove SQL execution; reproducing without Search does not prove that the native Foundry/Search path has the same underlying cause. Therefore, do not add roles, change SQL mode, or enable telemetry collection; branch on evidence at each boundary:

| Order | Evidence from the same no-input wizard | Branch and next step |
| --- | --- | --- |
| 1. Data Agent input | Same published MCP and actual users; run `sql-permissions`, then `order-count`. Do not retain response text; keep MCP error shape, structured error code, and Fabric RequestId only. | If initialize/tools/list fails, investigate caller authentication/published runtime. If only the query user's tool call fails, distinguish source preparation/delegated execution from downstream SQL rejection. |
| 2. SQL reachability | Query Activity/Query Insights after each call: submitter, status, and safe correlation metadata; recheck after ingestion delay. | If a failed row and effective execution identity are present, investigate that SQL rejection. No row alone does not establish that SQL was never reached. |
| 3. Result return | Correlate SQL success with MCP result by time and RequestId. | If SQL succeeds but the tool call fails, investigate Data Agent result serialization/return. |
| 4. Foundry/Search isolation | Keep separate request IDs/times for direct Fabric MCP and native Foundry requests, using the same caller distinction. | If direct calls succeed but native fails, prioritize Search→Fabric delegation. Even if both reproduce a caller difference, the shared cause remains unknown without downstream tracing. |
| 5. Change | Apply the smallest change only after a specific downstream rejection is confirmed, then rerun the same fixed question. | Do not grant Admin/write, switch modes, restart capacity, or enable collection without evidence and approval. |

The diagnostics now retain only MCP `structuredContent` field names and safe error codes, HTTP statuses, and UUID request IDs. `fabric-mcp-permissions --sql-probe order-count` selects the order-count control for both callers. Focused regression tests pass. A shared wizard lock initially blocked the live rerun; see the unattended recheck above for the subsequent results.

## Additional Fabric and Foundry observability investigation (2026-12-10, 04:44–04:48 UTC)

A no-input wizard comparison again returned `isError=true` for the query user and `isError=false` with a CSV reference for the operator. The safely redacted query-user excerpt is `the data agent run failed [redacted] a result [redacted]`; it is not the original text. No recognized downstream authentication, permission or SQL indicator or AADSTS code was exposed; **the precise cause and SQL reachability remain unknown**. Fabric request IDs: query user `74ea2ec0-0b20-44cc-817b-4403527c0308`; operator `bc6997a1-cbaa-4935-918f-2c515b95bbc3`. Receipt `outputs/dev-wizard/20261210T044518557465Z/fabric-mcp-permissions/diagnostic.json` retains only a redacted excerpt, not the response.

Read-only inspection observed Fabric tenant `AllowA365Observability=false`, no capacity overrides, `MicrosoftFoundryTelemetry=true`, no App Insights connection in the Foundry project connection list, and zero Search diagnostic destinations. Exact mapping of the API setting name to the documented Agent 365 switch and effective ingestion require confirmation. Graph `/me` returned `401 InvalidAuthenticationToken` for both users; Agent 365 license and audit access remain unverified. No settings or licenses were changed. Evidence: `outputs/dev-wizard/20261210T044541490762Z/track4-internals/diagnostic.json`.

SQL history recheck (`outputs/dev-wizard/20261210T044951902885Z/fabric-query-access/access.json`) observed an operator order-related success at 04:45:37 UTC, but no query-user entry in the recent direct-call window. This is only temporal correlation, not request-ID linkage; ingestion delay prevents concluding that the user never reached SQL.

Additional avenues:

1. **Microsoft Support:** correlate the direct Fabric IDs above with the native failures and operator success below, including UTC, same source/question and user difference; investigate execution identity, source preparation and downstream SQL errors.
2. **Fabric Agent 365:** [Official guidance](https://learn.microsoft.com/fabric/data-science/fabric-data-agent-agent-365-observability) requires the tenant switch, a supported newly created agent, assigned license, and Purview/Defender permissions. Search Purview `AIInvokeAgent`/`AIExecuteTool` records for `ConversationId`/`TraceId`, then correlate `InvokeAgent`/`ExecuteToolBySDK` parent spans and error fields in Defender `CloudAppEvents`. Existing agents may not be supported in the initial release; collection may include customer/personal data and cross geographic boundaries. No settings or agents were created without approval.
3. **Foundry traces:** [Fabric–Foundry observability](https://learn.microsoft.com/fabric/data-science/fabric-data-agent-foundry-observability) requires an Application Insights project connection and read access. It can expose future agent/tool spans, but forwarding through this Search KB path is unverified and retrospective collection must not be assumed. Review ingestion costs and regional boundaries before enabling it.
4. **SQL history and mode:** [Query Activity](https://learn.microsoft.com/fabric/data-warehouse/query-activity) can show submitter, status and SQL execution, but logs can lag by up to 15 minutes; absence does not prove SQL was never reached. The [documented mode check](https://learn.microsoft.com/fabric/onelake/security/troubleshoot-onelake-security-for-sql-analytics-endpoints) is Security → View data access mode in the endpoint. The current read-only automation did not determine the mode; no UI interaction or mode switch was performed.

## Direct published Fabric MCP control and effective-access API (2026-12-10, 04:37–04:39 UTC)

**The query-user tool failure also reproduces directly against Fabric Data Agent MCP, without Search.** Two runs used the same published SQL Data Agent and `sql-permissions` diagnostic with each actual caller's token. Both query-user calls returned MCP `isError=true`; both operator calls returned `isError=false` and text mentioning a CSV reference. The error is an MCP result field, not HTTP 400; a CSV mention alone does not establish SQL execution or values. The second query-user error had no recognized authentication, permission-denial, SQL, source, license, capacity, delegation, timeout or AADSTS indicators. Raw error and response text were not stored, so the downstream cause remains unknown.

| Direct call | Query-user Fabric RequestId | Operator Fabric RequestId |
| --- | --- | --- |
| First control | `b1ac6927-f373-44e7-93fd-1f53f9c76691` | `0cacf695-32a3-45fd-aa2b-cbfc62f6a742` |
| Second control | `9197b9aa-add4-4a66-9fe3-012419aec7fe` | `946bb57c-5f43-4de6-bd5c-cf5544f85ece` |

The direct path bypasses Foundry and Search **only to isolate the fault**; it does not replace the demo or its results. It weakens a Search-only explanation but does not prove that native failures share the same internal cause, identify Search→Fabric's delegated identity, or prove SQL was reached. Provide these direct IDs and the native failure/success IDs below to Microsoft Support for caller-specific Fabric source preparation, execution and downstream rejection correlation.

The [documented OneLake effective-access preview API](https://learn.microsoft.com/rest/api/fabric/core/onelake-data-access-security/get-principal-access-records) returned `404 EntityNotFound` for both callers' own tokens; this does not prove denied access or absent policies. Actual SQL endpoint User/Delegated identity mode remains unknown. The [documented procedure](https://learn.microsoft.com/fabric/onelake/security/troubleshoot-onelake-security-for-sql-analytics-endpoints) uses Security → View data access mode in the endpoint. Neither mode switching nor capacity restart was performed.

The no-input `python3 -m wizard.dev fabric-mcp-permissions </dev/null` sends only the pinned diagnostic. Responses can leave the Fabric boundary; their content is not retained. It does not change configuration or establish demo acceptance, though service-side execution records may be created. Receipts: `outputs/dev-wizard/20261210T043737307726Z/fabric-mcp-permissions/diagnostic.json`, `outputs/dev-wizard/20261210T043819584095Z/fabric-mcp-permissions/diagnostic.json`; effective-access `404`: `outputs/dev-wizard/20261210T043450143985Z/track4-internals/diagnostic.json`. Rechecked SQL SELECT and table inventory remained unchanged.

## Latest follow-up: published runtime, all selected tables and temporary SQL metadata permissions (2026-12-10, 02:53–03:24 UTC)

**Native SQL remains unresolved.** Checked published Fabric MCP entry, authorization for every selected source table, and an actual temporary VIEW DEFINITION grant. All runs used the no-input wizard, actual query user, registered v4 agent, `gpt-6.1-sol` and existing sources. No local business SQL or direct Data Agent business-query bypass was used.

| Additional control | Observation | Interpretation |
| --- | --- | --- |
| Published Fabric MCP initialization/tool listing | Both actual callers succeed; protocol `2025-06-18`, one tool and identical metadata hash | Published-runtime entry works; not a business tool call, Search OBO or SQL execution |
| Administrative SQL metadata for all 14 selected workshop tables | SELECT=1 for both callers; matching visible column counts for every table | No observed blanket SELECT/column-list gap on another selected table |
| VIEW DEFINITION difference | Operator=1 on all 14; query user=0 on all 14 | A difference, not automatically the native failure's cause |
| Temporary object-level VIEW DEFINITION on those 14 tables | Confirmed effective=1 as the actual query user, but both native count/permission questions still return `400 tool_user_error` | This grant did not provide immediate recovery; native effective identity/cache state remain unknown |
| Fresh operator native count | HTTP 200, same SQL Data Agent-linked CSV `order_count=2003` and final answer | Not an all-caller service/source outage at that time; not full-demo acceptance |

Both metadata-permission controls confirmed revocation, original-five-source `restored-and-verified`, and conversation deletion. Subsequent actual-user checks return SELECT=1, VIEW DEFINITION=0 on all 14 tables, with unchanged column visibility. A write-free rerun preserves exactly two OneLake read roles and workspace Viewer. **Fabric's SQL user and one explicit CONNECT permission, automatically initialized by the first GRANT, remain.** Total explicit permissions=1 matches CONNECT=1; explicit role memberships=0. This is not a permission-free principal or full principal-state rollback. SELECT availability is unchanged. No SQL-mode, Write/Admin, capacity, consent, license or ingestion-setting change occurred.

| Post-approval request start (UTC) | Result | `apim-request-id` |
| --- | --- | --- |
| 03:11:26, query-user count with VIEW DEFINITION effective | 400 | `6709a150-745c-419c-93e0-e63aa8ee4674` |
| 03:14:12, query-user permission question with the same temporary grant | 400 | `08aa7c8a-1bb9-4aed-aa79-b9f60f25aede` |
| 03:16:17, operator count on the existing SQL source | 200/CSV 2003 | `4ed1327b-6b99-4e2a-a4a0-757b98603b5d` |

Existing correlated logs show the failed requests taking approximately 8.6/6.6 seconds with model input/output 0/0, versus operator 200 after approximately 21.0 seconds with 1,200/27. Failed conversations expose no downstream tool error. A successful query-user Search→Fabric token issuance is also observed in the window, but does not prove the forwarded token, complete OBO or SQL execution. Initial approval requests are separate; approval requests were not replayed. Query-user published MCP initialization/tool-list Fabric `RequestId`s are `8aaa746f-536f-496f-842a-86804aba36c1` / `91fccdec-19b0-4c12-962f-e9b433a255fa`.

**The blocker remains inside caller-dependent native source preparation/delegated execution for those failed request IDs.** Published-item entry, all-table SELECT/catalog visibility and this metadata grant did not explain or recover the failure. Identifying a specific Microsoft defect/downstream rejection requires provider-side Search→Fabric Data Agent→SQL effective-user, preparation-failure and downstream request/error tracing. Current project connection inventory contains one RemoteTool and exposes no App Insights connection; Search has zero diagnostic destinations. [Official Fabric operational observability](https://learn.microsoft.com/fabric/data-science/fabric-data-agent-foundry-observability) needs a separate App Insights connection, with transitive span forwarding through this Search KB path unverified. No unapproved ingestion/cost/region-boundary change was enabled or represented as a fix.

Updated reproducible automation and documentation. Replaced an unsupported/syntax-error `USER_ID(?)` administrative lookup with catalog joins before conducting the successful grant control; that diagnostic compatibility issue is separate from native SQL 400. Private receipts under `outputs/dev-wizard/`: published MCP `20261210T025626764477Z/track4-internals/diagnostic.json`; initial all-table comparison `20261210T025940442289Z/fabric-query-access/access.json`; three native controls in table order `20261210T030935623437Z/`, `20261210T031225963490Z/`, `20261210T031428642758Z/`, each `source-trial/trial.json`; write-free role preservation `20261210T031945575085Z/fabric-query-access/access.json`; latest request correlation/published MCP `20261210T032050063741Z/track4-internals/diagnostic.json`; residual SQL principal/CONNECT `20261210T032356027270Z/fabric-query-access/access.json`. All 197 focused regressions passed in `20261210T032355329725Z/`; this does not establish native recovery.

Final no-input integrity (`20261210T032731858946Z/`) and `git diff --check` passed. Verified KB restoration for all five current-request trials, including two pre-grant aborts, deletion of every created conversation, and revocation for both executed VIEW DEFINITION controls. Original three interactive-wizard source SHA-256 values, the full saved-configuration digest including `.env` relative to request start, and `gpt-6.1-sol`/v4 pins are unchanged. The automatically initialized SQL principal/CONNECT is the separately documented residual exception. **Only the two metadata checks out of the four requested checks remain recovered.**

## Earlier recovery: two table-access checks recovered; two native SQL checks unresolved (2026-12-10, since 01:13 UTC)

**Applied the authorized read role and recovered the query-user table inventory and order metadata. Both native SQL questions still return `400 tool_user_error`. Neither all-four recovery nor Track 4 completion is claimed.**

Every application/check used no-input `python3 -m wizard.dev … </dev/null`. Preserved the same registered v4 agent, `gpt-6.1-sol`, query user, existing SQL Data Agent and connection. F4 was `Active`/provisioning `Succeeded`, but Resource Health returned unsupported-resource-type 422; platform `Available` remains unestablished.

| Requested check | Query user before → after | Operator control | Current result |
| --- | --- | --- | --- |
| Lakehouse table inventory | Zero → **27** | 27 | Recovered |
| Exact order-table OneLake metadata | 403 → **ten columns** | Ten columns | Recovered |
| Native `order-count` question | 400 → **same 400** | SQL Data Agent-linked CSV `order_count=2003` and final answer | Unresolved |
| Native `sql-permissions` question | 400 → **same 400** | Earlier CSV `1,1,0` and final answer | Unresolved |

### Applied remedy and unsuccessful alternatives

1. **Persistent OneLake read role:** added `IQDemoQueryTablesReader` on the existing SQL source Lakehouse. Only the pinned query user receives `Read` on the entire `Tables` path; existing `DefaultReader` and workspace Viewer remain. No `Files`, item `ReadAll` or Write/Admin. Verified single-role conflict `Abort`, ETag and readback; reruns preserve exactly two roles without duplicates/writes. Actual caller APIs immediately returned 27 tables/ten columns. **Missing OneLake read access was causal for these two metadata symptoms, but insufficient to explain native SQL 400.**
2. **Post-propagation retry:** query-user `order-count` still failed immediately and approximately 18 minutes after the grant. Refreshed all 14 workshop tables on the bound SQL endpoint with `recreateTables=false`; all succeeded. Both native questions still failed; the operator count again returned 2003. Refresh success does not prove security-role synchronization or a SQL-mode change.
3. **Actual-caller SQL administrative authorization inspection:** each caller's own token logged into the exact SQL server/database and confirmed the expected identity. **Both return orders SELECT=1, payments SELECT=1, `db_datareader` membership=0.** Both tables have zero enabled SQL security predicates and zero explicit table/column SELECT DENYs. These are direct administrative permission-function/catalog checks only: no business rows or replacement native answers. Both native questions still failed after successful actual-user SQL login, so simple first-login initialization did not recover them.
4. **Same agent-specific endpoint:** `sql-only-agent-endpoint` pinned v4 by header and ran actual query-user `order-count` in a fresh conversation, again failing after approval. Its output budget also differs, 16,000→32,768, so this is not strictly route-only isolation; neither change demonstrated recovery. The production route/default model/version remain unchanged.

### Remaining causal boundary and limitations

**Blanket SQL-login failure, missing orders/payments SELECT, enabled SQL RLS predicates or explicit SELECT DENYs on those tables do not fit current observations.** The unresolved boundary is caller-dependent **Foundry native MCP → Search source preparation/OBO → Fabric Data Agent → SQL delegated execution context**. Actual native effective identity, generated SQL and downstream rejection remain unexposed; no specific provider defect or single precise cause is established.

Added existing Query Insights metadata restricted to two callers, 90 minutes and 100 rows. It records actual query-user administrative authorization success and order-related operator success within the native-success window. The latest collection is not truncated and observes no query-user order-related execution. **History can lag, and text-based classification can include administrative statements. Absence does not prove never reaching SQL; time correlation is not a native per-request linkage.** Raw SQL, usernames and business rows are not exported.

Actual User/Delegated identity mode remains unknown. No mode switch, new consent/license/billing/capacity changes, observability ingestion or query-user Write/Contributor/Admin escalation occurred. [Official sharing requirements](https://learn.microsoft.com/fabric/data-science/data-agent-sharing) require Lakehouse Read plus applicable table access, not Write for queries. Definition-export 401/security-role-list 403 are management API boundaries, not failure of the recovered table reads or justification for Write.

Final correlation of the latest three requests (`20261210T015558886081Z/track4-internals/diagnostic.json`) confirms the difference in existing logs. Agent-endpoint query-user count/ordinary permission question take approximately 36.5/9.4 seconds, returning 400 with model input/output 0/0; operator count takes approximately 17.2 seconds, returning 200 with 1,200/27. These counters describe post-approval requests, not their separate initial approval requests. Search has zero diagnostic destinations, and this collection still exposes no exact internal rejection. Existing logs were read; no ingestion settings were added.

The public error does not identify a safe next fix. Provider-side Search→Data Agent→SQL effective-user, token-exchange and source-preparation/SQL rejection traces are needed for the IDs below. Operator substitution and local business SQL are not used to conceal the blocker.

| Key execution (UTC) | Result | `apim-request-id` |
| --- | --- | --- |
| 01:35:15, post-refresh query-user count | 400 | `dacaec69-e289-4eaf-959f-1131e61c2079` |
| 01:36:43, post-refresh query-user permission question | 400 | `254a9cf3-e018-4161-b843-4c77beb334fc` |
| 01:38:08, operator count on the same SQL source | 200/CSV 2003 | `cc628883-8a78-4189-bb82-3d3342f49963` |
| 01:43:16, query-user count after confirmed SQL login | 400 | `395e9234-a4c0-4eda-9651-1d238c1f02e5` |
| 01:44:43, query-user permission question after login | 400 | `1b9f7b5c-3bc0-4310-b768-af2f7de568d8` |
| 01:51:30, query-user count through pinned v4 endpoint | 400 | `618d71b0-ed82-45f7-be05-2f8183c9f83a` |

All source trials for this request confirmed original-five-source `restored-and-verified` and conversation deletion. The successful read role persists. `.env`, interactive wizard progress, original questions and agent definition remain unchanged. `acceptanceEligible=false`/diagnostic exit `1` preserve native incompleteness. [Setup](SETUP.en.md#fabric-query-access) separates default Viewer-only behavior from the three explicit options.

Private receipts under `outputs/dev-wizard/`: grant `20261210T011307699130Z/fabric-query-access/access.json`; recovered metadata `20261210T011353685464Z/track4-internals/diagnostic.json`; refresh `20261210T013246302583Z/fabric-query-access/access.json`; actual-caller authorization, SQL security/history and final write-free role readback `20261210T015456991259Z/fabric-query-access/access.json`. Source receipts for the table above respectively: `20261210T013403277153Z/`, `20261210T013531672255Z/`, `20261210T013657749750Z/`, `20261210T014159296209Z/`, `20261210T014331597371Z/`, `20261210T015017699750Z/`, each `source-trial/trial.json`. All 173 focused regressions passed in `20261210T015456110686Z/`; implementation safety is not native SQL recovery.

Final no-input integrity checks (`20261210T020035519449Z/`) and `git diff --check` passed. Reconfirmed KB restoration/conversation deletion for all nine current-request source trials, original three interactive-wizard source SHA-256 values, preserved `.env` digest excluding two selection keys, and `gpt-6.1-sol`/v4 pins. **Only two of the four requested checks are recovered; the remaining two are blocked on the service-side traces above.**

## Earlier: OneLake table-access denial and minimal native SQL controls (2026-12-10 00:27–00:56 UTC)

**Actual API results now establish a query-user OneLake table-access difference. Even simple order-count and SQL-permission questions return 400 for the query user versus SQL Data Agent-linked CSV for the operator. The precise bridge from OneLake denial to native SQL 400, and the effectiveness of a remedy, remain unconfirmed. No permission was changed and SQL recovery is not claimed.**

After the user directed continued no-input execution, gracefully paused the original interactive wizard with Ctrl-C while it was waiting at an optional prompt with no child operation. It confirmed preserved resources/caches and released the checkout lock; no lock-file deletion or deployment interruption occurred. All subsequent live diagnostics, remote invocations and tests used `python3 -m wizard.dev … </dev/null`. The existing v4 agent, `gpt-6.1-sol`, query user and connection were preserved; only source isolation was temporary. F4 read back as `Active`, but Resource Health returned unsupported-resource-type 422, not platform `Available`.

### Observed permission boundaries

| Read-only comparison | Operator | Query user | Interpretation |
| --- | --- | --- | --- |
| Lakehouse detail and exact SQL endpoint connection metadata | Readable, matching binding | Readable, same matching binding | Not complete item invisibility or diagnosis of a different endpoint |
| Complete Lakehouse table inventory | HTTP 200, 27 tables including all 14 Managed Delta workshop tables | HTTP 200, **zero tables** | Item visibility differs from table visibility; partial results were not converted to success |
| Exact `dbo.workshop_orders` OneLake Delta catalog metadata | HTTP 200, ten columns | **HTTP 403 Forbidden** | Actual OneLake metadata denial, not a row read or SQL-login test |
| SQL Data Agent endpoint discovery | Same item, `Agent.published=true` | Same item, `Agent.published=true` | Missing publication or complete published-item invisibility is insufficient; query authorization is not proven |
| Lakehouse endpoint discovery | SQL Analytics properties `DatabaseName`, `Port` | Same | This response does not expose actual User/Delegated identity mode |
| SQL Data Agent definition export | Nine parts | HTTP 401 | **Excluded as SQL causal evidence because of the API requirements below** |

The query user is workspace `Viewer`, with Lakehouse `Read`/`ViewOutput` but no `ReadAll`, while **the exact SQL endpoint grants `Read`/`ReadData`**. Data Agent-item `ReadAll` does not replace Lakehouse `ReadAll`. The sole OneLake `DefaultReader` role inherits item access through `ReadAll`. This establishes actual OneLake metadata denial beyond an ACL difference, without proving effective SQL access or where native source preparation rejects the user.

[Data Agent definition export](https://learn.microsoft.com/rest/api/fabric/dataagent/items/get-data-agent-definition) requires **both Read and Write**. Conversely, [published Data Agent sharing](https://learn.microsoft.com/fabric/data-science/data-agent-sharing) requires Lakehouse Read and applicable table access, not Write for queries. A read-only user's export 401 therefore is neither the native SQL cause nor justification for **Write/Contributor**.

### Simplified questions through the same native architecture

Questions came from a fixed diagnostic allowlist, approved only when matching the original request exactly. Preserved registered remote agent → existing KB MCP → existing SQL Data Agent → same-agent final answer. **Identical generated SQL and SQL-engine execution traces were not obtained.**

| Diagnostic/caller | Actual return | Post-approval `apim-request-id` |
| --- | --- | --- |
| `order-count`, query user | HTTP 400 `tool_user_error`; no SQL rows/final answer | `984aa7c9-5e03-4f03-9b0b-d1a605a1664c` |
| `order-count`, operator | HTTP 200, SQL Data Agent-linked CSV `order_count=2003` and final answer | `aebf50f4-c51e-4db3-b4a9-44dd4e438982` |
| `sql-permissions`, query user | Same HTTP 400 | `d47152ce-2359-4bce-a34e-981e80e9e914` |
| `sql-permissions`, operator | HTTP 200, CSV `can_select_orders=1, can_select_payments=1, is_datareader=0` | `84baea3d-4ffa-4d38-a209-d6e3434ab318` |
| `onelake-role-count`, initial operator control | HTTP 200, CSV `onelake_security_role_count=0`; no independent execution verification | `b6a88799-114f-4d41-ad61-6a66e31479c6` |
| `onelake-role-count`, case-normalized operator control | HTTP 200, but source explicitly says the system catalog is unsupported and **the query was not executed**; no count/original SQL error | `0a086e6b-52ee-444e-bfb9-408dfcba06fe` |

Caller differences persist for simple counts and permission functions, weakening an explanation limited to complex Q1 joins/calculation. The operator's `1,1,0` describes **the operator**, not query-user permissions. SELECT-allowed values alongside zero `db_datareader` membership do not establish that literal role membership is required for every caller.

The catalog-role controls attempted to distinguish SQL access modes. The first zero had a case-sensitive-collation prefix-comparison limitation; normalizing with `UPPER(name)` removed that ambiguity, but the follow-up source refused execution. **The first zero is not evidence of Delegated identity mode**, and the later HTTP 200 is not counted as successful SQL execution. Native query-generation/execution-record uncertainty remains explicit.

For the first four controls, request telemetry records failed post-approval calls after approximately 14.4/12.1 seconds with input/output tokens 0/0, versus operator success after approximately 29.2/19.2 seconds. Every original approval was persisted and only the decision was sent (`approvalRequestReplayed=false`). Failed conversations expose no downstream rejection code. These observations do not locate the exact internal Fabric/SQL failure stage.

Own-user audit for **00:34:21–00:45:16 UTC**, covering those four requests, contains query-user Fabric 12/AI-Search one and operator Fabric 27/SQL three/AI-Search two events, both `truncated=false`. Every observed event has `errorCode=0` and successful conditional access. No query-user SQL issuance appears, but token caching, aggregation/delay and lack of per-request spans prevent never-reached-SQL or universally-successful-OBO claims. The later two role-count controls are outside this audit window.

### Current conclusion and remaining discriminators

**The investigation now narrows below workspace registration to Lakehouse/OneLake table access and native source preparation/SQL execution.** OneLake order-table metadata denial is established; treating it as the sole native SQL 400 cause is still a hypothesis.

- **If SQL uses User identity mode:** OneLake table permissions and security-role synchronization apply. An authorized temporary order-table read role → same native `order-count` → restoration/readback is a direct discriminator. Blanket Lakehouse `ReadAll` or workspace Contributor is unnecessary escalation.
- **If SQL uses Delegated identity mode:** missing end-user OneLake access alone cannot explain SQL table denial. Separate effective SQL DENY/policy beyond existing `ReadData` from Data Agent metadata preparation/delegation. No specific SQL DENY has been found.
- **Actual mode/downstream rejection:** inspect **Security → View data access mode** per [official SQL OneLake troubleshooting](https://learn.microsoft.com/fabric/onelake/security/troubleshoot-onelake-security-for-sql-analytics-endpoints), or obtain provider-side Search → Data Agent → SQL effective-user/rejection traces for the successful/failed IDs above. No silent mode switch or MetadataSync was used as diagnosis.

Authorization for a scoped temporary OneLake read-grant counterfactual was unavailable, so it was not performed. No new role, consent, license, observability ingestion, SQL mode or capacity change occurred. **SQL recovery and the full demo remain incomplete**; further discrimination is blocked on grant authorization or currently unexposed service-side evidence.

All six source trials confirmed `restored-and-verified` for the original five-source KB and conversation deletion, with `localConfigurationChanged=false`, `acceptanceEligible=false`. Diagnostic exit `1` preserves incompleteness. Added three allowlisted questions and metadata comparisons to no-input automation and bilingual Track 4 documentation without changing ordinary Q1–Q5 or the registered agent definition.

Private receipts under `outputs/dev-wizard/`: capacity `20261210T002703634395Z/`; metadata/four-request audit `20261210T004441592372Z/track4-internals/diagnostic.json`; the six source trials respectively `20261210T003253763925Z/`, `20261210T003607467910Z/`, `20261210T003756569802Z/`, `20261210T004108116246Z/`, `20261210T004924234971Z/`, `20261210T005412458954Z/`, each `source-trial/trial.json`.

All 126 final focused regressions passed (`20261210T005920813500Z/`), as did no-input integrity checks (`20261210T005821672729Z/`). Confirmed preservation of the three original interactive wizard source SHA-256 values, `.env` digest excluding two default-selection keys, and `gpt-6.1-sol`/v4 pins. Implementation checks are not SQL/full-demo recovery.

## Earlier: SQL caller-cause reanalysis and then-blocked additional execution (2026-12-10)

**Cross-checked configuration across all 12 existing SQL-only receipts: all nine query-user calls returned HTTP 400; all three operator calls returned actual CSV and final answers.** This reanalyzes saved results; it is not a new December 10 SQL execution.

| Saved SQL-only scope | Query user | Operator |
| --- | --- | --- |
| All December 9 controls | Nine of nine `400 tool_user_error` | Three of three HTTP 200, SQL Data Agent-linked CSV and final text |
| Subset after Viewer registration | Six of six same 400 | Two of two same success |

All 12 use `gpt-6.1-sol`/v4 and Q1. Their **actual SQL-only KB definitions normalize to the same SHA-256, `3acdf60a737ddbbfeee37c6fbf0a6e872f7c2b9d22cc8f9b700a73989c951228`**, excluding ETag/null fields. Post-approval request field sets match, and all send only the decision for the persisted original request (`approvalRequestReplayed=false`). Every receipt confirms `restored-and-verified` and conversation deletion. Current saved configuration also uses the same operator login hint/tenant for Foundry controls and Fabric ACL/audit collection; this does not prove the entire historical forwarded-token chain.

**Clarified interpretation:** [Official SQL OneLake troubleshooting](https://learn.microsoft.com/fabric/onelake/security/troubleshoot-onelake-security-for-sql-analytics-endpoints#user-cant-query-a-table-in-user-identity-mode) documents different data-access evaluation for Admin/Member/Contributor versus Viewer. **Operator Admin success establishes that data/services can respond on that path, not that Viewer effective data permissions are sufficient.** It does not establish that Contributor is required or justify escalation.

The remaining candidates are conditional:

- **If SQL uses User identity mode:** missing query-user Lakehouse `ReadAll` and the sole `DefaultReader` role's `ReadAll` condition fit the symptom. OneLake table access or its security synchronization is a concrete candidate. The actual mode is unknown; that condition cannot be omitted when discussing causality.
- **If SQL uses Delegated identity mode:** missing end-user OneLake `ReadAll` cannot explain it. Beyond confirmed endpoint `Read`/`ReadData`, inspect effective SQL permissions/policy evaluation or caller-dependent Data Agent source preparation, delegation and execution. There is no evidence yet of a specific SQL policy existing or rejecting the call.
- **Native delegated execution:** own-user SQL token issuance and Fabric authentication succeed, without proving Search/Data Agent SQL OBO. Operator SQL issuance versus only failed-user Fabric events in the saved audit supports investigating this boundary, but cached tokens/audit aggregation prevent a never-reached-SQL conclusion.

Operator CSV grounding links to the actual SQL Data Agent item. Numeric grounding in the ordinary query-user five-source response instead links to **Ontology** and is not relabeled as SQL Data Agent success. **Identical questions, KB and model do not prove identical server-generated SQL**; no execution trace fully excludes nondeterministic query-generation differences.

**Actual additional-execution blocker:** `python3 -m wizard.dev capacity-diagnose </dev/null` was refused before service calls: `Another wizard is already running in this checkout.` Read-only process inspection confirms the original `python -m wizard` is active in the same checkout. No authorization to exit it gracefully with `q` was obtained. No process interruption, terminal input, lock deletion or service calls through another path were attempted. No fresh capacity state, SQL mode, permission readback or native comparison is claimed. Only this evidence interpretation was updated; code, configuration and permissions were unchanged.

Once the lock is released, initial read-only discriminators are each caller's [Lakehouse table metadata](https://learn.microsoft.com/rest/api/fabric/lakehouse/tables/list-tables) and [exact SQL endpoint connection metadata](https://learn.microsoft.com/rest/api/fabric/sqlendpoint/items/get-connection-string). Success still would not prove effective table read/OBO. Actual SQL security mode and effective-user/downstream-rejection traces for the request IDs below remain necessary. No role grant, consent, mode switch or local direct SQL was performed.

## Earlier: SQL/Graph caller and execution comparison after restart (2026-12-09 17:02–17:36 UTC)

**Restarting did not resolve the caller-dependent error. GraphModel execution permissions differ, while the query user's exact SQL endpoint `ReadData` and own SQL token issuance are confirmed. The detailed SQL rejection remains unconfirmed.** The user restarted existing F4; readback showed `Active` and successful resume at 17:00:33 UTC. This investigation changed no capacity, schedule, billing or permissions.

Kept the same remote v4 agent, `gpt-6.1-sol`, original Q1 and native KB MCP, temporarily isolating existing sources. All executions used the no-input development wizard. No local SQL/GQL/KB retrieval or separate synthesis was used.

| Source/caller | Actual post-restart result | Final `apim-request-id` |
| --- | --- | --- |
| SQL-only, query user before control | HTTP 400 `tool_user_error` after approval; no SQL rows/final answer | `8e1cdd48-9dfd-4de8-b26b-a0661b7c6a13` |
| SQL-only, operator | Actual CSV, 919 / 1,500 ≈ 61.27%, and same-agent final answer | `23e04335-a781-4c0f-af25-addce6375140` |
| SQL-only, query user after control | Same post-approval HTTP 400; still no SQL rows | `727291fd-c98c-405f-852c-2d418da748b9` |
| Graph-only, query user | Same post-approval HTTP 400 `tool_user_error` | `6fa78ab6-7c56-4ab0-8767-6acbdb53a2fe` |
| Graph-only, operator | Five actual Graph CSV rows and same-agent final explanation | `4e9df40b-9f1a-4e73-8664-8a76e5857228` |
| SQL-only, query user after the five-source check below | Same post-approval HTTP 400, even after own SQL token acquisition | `9a16fc14-a066-4650-b80f-2f6ad29b3a6d` |

Operator SQL values prove real data can be returned, not independent validation of campaign-level Q1. Five Graph examples are not population aggregates. **All six isolation trials ETag-restored/read back the original five sources and confirmed conversation deletion.** The SQL caller difference persists more than two hours after Viewer registration and after capacity restart; simple sharing propagation within that interval or a shared incomplete restart is insufficient to explain it. Not every caching/propagation effect is excluded.

**The original five-source path also made partial progress.** Ordinary `track4 --scenario Q1`, started at 17:29 as the original query user, returned final text and two grounding documents. The first is **CSV linked to the Ontology item**, with `total_orders=1500`, `orders_with_authorized_payment=919`, supplied ratio `0.613`, 581 orders with payments but no authorization and zero without a payment record. It is not confirmed as SQL Data Agent output; a link alone does not prove downstream execution. The Graph Data Agent-linked document explains **query failure accessing node type `Campaign`**. The final answer also acknowledges that the suggested business rule is not verified against original internal policy documents. Thus “no internal data is returned” is no longer accurate, but SQL-source recovery, Graph relationship validation and Work IQ business grounding remain incomplete. The immediately subsequent SQL-only call produced the final 400 above.

Ordinary Q1 has `agentExecutionStatus=succeeded`, `agentResponseStatus=completed`, `nativeGroundingStatus=provided`, but metric/source validation remains `unverified`. Final response ID: `resp_04e849d20267f20f006b19906a9b94819087cd9dde30d57d81`. An unchanged original question does not guarantee identical Data Agent-generated SQL/GQL; these comparisons alone do not prove one permission is the sole cause of 400.

**Newly narrowed authorization/delegation boundaries:**

| Check | Conclusion and remaining limit |
| --- | --- |
| Exact SQL endpoint binding | Active Lakehouse detail and inventory agree: `bindingConfirmed=true`. Query-user `Read` + `ReadData` exist on that exact endpoint, resolving the earlier suspended-capacity binding uncertainty |
| OneLake policy | Missing query-user Lakehouse `ReadAll` and the `DefaultReader` condition remain. Actual SQL User identity/Delegated identity mode is still unknown, so this is not a confirmed SQL cause |
| GraphModel execution | Query user has `Read` only; operator includes `Execute`. [Official sharing guidance](https://learn.microsoft.com/fabric/graph/share-graph-manage-permissions) distinguishes structure viewing through `Read` from query/algorithm execution through `Execute`. A concrete execution-permission deficiency, but no grant counterfactual was performed; not a proven sole cause of this 400 or of SQL failure |
| Account eligibility | Both users are enabled `Member`s with an `Enabled` Fabric/Power BI-related plan, resolving the earlier operator Graph profile 401. Fabric initialization and every eligibility requirement remain unproven |
| SQL token eligibility | Both users acquire Azure CLI SQL tokens with their pinned tenant/object ID, SQL audience and delegated scope. The query account is not universally unable to acquire SQL-target tokens. No token was injected into SQL or the agent; this is not a Fabric OBO or effective SQL-access test |
| Own-user Entra audit during native requests | Complete bounded results below show operator Fabric → SQL issuance, versus only Fabric events for the query user. Observed progression differs, without proving SQL was never contacted |

**Complete bounded audit:** each user read only their own noninteractive events for **17:07:51–17:11:17 UTC**, derived from the operator success/query-user failure (maximum 200 rows, both `truncated=false`). Query user: six Fabric events. Operator: 18 Fabric, two SQL, two AI/Search events. **Every observed event has `errorCode=0` and successful conditional access.** Operator SQL issuance at 17:08:25/17:08:34 UTC has correlation IDs `17a65338-d56b-45a1-854e-a22374cc2987` / `cd124e15-27dd-4eab-ade6-5f8afee4ffdc`. No query-user SQL event appeared in this window. A shared unidentified client app appears for both callers; its presence alone is not causal.

This is time-correlated authentication evidence, not individual Search → Data Agent → SQL spans. Cached tokens and audit aggregation/delay can conceal fresh issuance, so **neither “the query user never reached SQL” nor “all OBO succeeded” follows.** Failed conversations still contain only the original message, tool listing and approval request, without the source rejection.

**Next evidence needed for confirmation:** actual SQL security mode/data policies, or provider traces of the effective user and downstream rejection for the successful/failed IDs above. Even a temporary minimum demo-table OneLake read-role grant/restore requires authorization and was not performed. Graph sharing currently has no supported programmatic sharing API; no invented grant endpoint is used. Also investigated [Fabric invocation/tool auditing through Agent 365](https://learn.microsoft.com/fabric/data-science/fabric-data-agent-agent-365-observability), but neither existing Graph token has `ThreatHunting.Read.All`, so that advanced-hunting path was not executed. No new consent, license or observability collection was enabled; documented existing-agent and Graph/Ontology tool-tracing limitations also apply.

Diagnostic automation now supports Graph-only caller controls, GraphModel ACLs, both callers' own historical audit and SQL token eligibility. Fixed a separate Python 3.10 diagnostic parsing bug for variable fractional audit timestamps such as `.35Z`; it did not cause native `tool_user_error`. Summary diagnostics exclude raw prompts, policies, usernames and tokens.

Private receipts under `outputs/dev-wizard/`: capacity `20261209T170233191986Z/`; exact endpoint binding `20261209T170324081821Z/track4-internals/diagnostic.json`; initial SQL trials `20261209T170401913991Z/`, `20261209T170702848059Z/`, `20261209T170855643953Z/`; Graph trials `20261209T171322036708Z/`, `20261209T171655237021Z/`, each `source-trial/trial.json`; Graph ACLs `20261209T171845083267Z/track4-internals/diagnostic.json`; complete dual audit `20261209T172021773110Z/track4-internals/diagnostic.json`; final SQL-token/audit-permission check `20261209T172808865520Z/track4-internals/diagnostic.json`; original five-source partial answer `20261209T172946661014Z/track4/20261209T172947148621Z/demo.json`; final SQL-only failure/restoration `20261209T173428671316Z/source-trial/trial.json`.

All 185 focused no-input regressions passed (`20261209T172807759390Z/`). Original query user, five sources and `gpt-6.1-sol`/v4 remain selected. **Detailed cause and full-demo recovery remain unresolved**, `fullDemoVerified=false`.

No-input integrity checks also passed (`20261209T173232405457Z/`). The three original interactive wizard source SHA-256 values, `.env` digest excluding two default-selection keys and `gpt-6.1-sol`/v4 selections remain preserved.

## Earlier: source ACL, OneLake policy and delegation comparison (2026-12-09 16:38–16:49 UTC)

**The concrete difference is missing Lakehouse `ReadAll` for the query user, not missing SQL endpoint `ReadData`. Whether that difference caused the original SQL error is still unconfirmed.** All collection used the no-input development wizard's `track4-internals`, comparing source ACLs, OneLake roles, user eligibility and delegated logs from the original failure window. No data query, grant, consent or security-mode change was performed.

| Hypothesis tested | Actual observation and interpretation |
| --- | --- |
| Missing Viewer registration | Operator Admin and query-user Viewer reconfirmed. Simple workspace non-registration does not explain the current symptom |
| Missing SQL Data Agent read access | Query user has `Read` and additional `ReadAll`. Data Agent access is separate from the connected Lakehouse's data permissions |
| Missing SQL endpoint `ReadData` | The workspace's single SQL endpoint lists query-user `Read` + `ReadData`. Capacity suspension prevented reconfirming the exact saved Lakehouse-to-endpoint binding (`bindingConfirmed=false`) |
| OneLake data-read policy difference | Operator has Lakehouse `ReadAll`; query user has only `Read`. The sole `DefaultReader` role requires virtual membership through `ReadAll`, without direct query-user membership. Concrete permission difference, but not a proven SQL cause until the security mode is known |
| User-specific row/column filtering | The listed OneLake roles contain only `DefaultReader`, without row/column constraints. This does not exclude SQL `DENY`, RLS, CLS or Purview policies |
| Disabled account, external Guest or suspended relevant plan | Query user is enabled, `Member`, with an `Enabled` Fabric/Power BI-related plan. Fabric Free initialization and all Data Agent eligibility requirements remain unverified. Operator Graph profile comparison failed with 401 |
| Token issuance or conditional-access block | Eight Fabric-target noninteractive events in the original 14:31:40–14:37:53 UTC window all show `errorCode=0`, `conditionalAccessStatus=success`. Contrary evidence to blanket rejection at those observed Fabric authentication hops, not proof of the forwarded token or SQL execution |
| Propagation delay alone | The SQL rerun more than two hours after Viewer assignment stopped at the capacity precheck. No claim that the same SQL error was reproduced beyond that interval |
| Server-side delegated execution | The post-approval failure boundary remains, but response/conversation/account logs expose neither the effective Search → Data Agent → SQL user nor the source rejection. They cannot finally distinguish ACL failure from a service defect |

**Security-mode-dependent interpretation:** [SQL endpoint OneLake security](https://learn.microsoft.com/fabric/onelake/security/sql-analytics-endpoint-onelake-security) documents that **User identity** mode enforces OneLake roles, making the `ReadAll`/table-role difference a strong candidate. **Delegated identity** mode instead requires checking SQL permissions/policies; missing `ReadAll` alone does not explain failure. The actual mode remains unknown. Do not switch a workspace-wide query-affecting mode or grant broad `ReadAll`/Contributor/Admin merely for diagnosis. See also [DefaultReader semantics](https://learn.microsoft.com/fabric/onelake/security/data-access-control-model) and [Data Agent sharing requirements](https://learn.microsoft.com/fabric/data-science/data-agent-sharing).

**Additional experiment limits:** the OneLake effective-access API returned HTTP 400 for both target users, not a query-user-specific denial. Query-user 403 when listing OneLake roles is a policy-management metadata restriction, not direct proof of SQL read denial. The first 30-row historical audit was `truncated=true`; expanding to at most 200 rows failed with Graph HTTP 429. No absence-based delegation-success claim or automatic retry was made.

**A new capacity suspension now blocks further active comparisons.** Existing F4 is `Paused`; Activity Log records an **application-identity `suspend/action` success at 15:41:02 UTC**. This does not retroactively explain the 14:32 caller difference while capacity was Active. Lakehouse detail now returns 404 `CapacityNotActive`, blocking endpoint binding verification and active native SQL controls. The suspending application's friendly identity/purpose remains unknown. No F4 resume approval was obtained; capacity, schedules and billing remain unchanged. Resource Health returns 422 `UnsupportedResourceType`, leaving platform availability unestablished.

**Next discriminator:** after approval to resume existing F4, confirm exact endpoint binding and security mode. For User identity, inspect the minimum required OneLake table-read role; for Delegated identity, inspect SQL policies. Use the failed/successful request IDs in the previous section below for provider tracing of the effective user and source rejection. Any authorized correction must be verified with the same original query user, agent v4 and Q1 through native SQL, then all five original sources. No particular permission is declared causal or repaired yet.

Automation integrates `tools/diagnose_fabric_caller.py` into existing `track4-internals`. It verifies both saved identities and the saved query-user object ID. Admin ACL reports retain only the two callers' permissions; role reports retain kinds, membership booleans and row/column-constraint presence. Partial collections/failures remain `unavailable`; raw policies, usernames and tokens are excluded. With `--request-id`, the audit derives a maximum 15-minute span from correlated telemetry, pads one minute each side and bounds collection to 200 rows; the default remains 90 minutes/30 rows.

Private receipts under `outputs/dev-wizard/`: current capacity `20261209T163802172359Z/capacity-diagnostic/diagnostic.json`; ACLs, OneLake, eligibility and original-window token/CA successes `20261209T164718130421Z/track4-internals/diagnostic.json`; expanded audit Graph 429 `20261209T164912649214Z/track4-internals/diagnostic.json`. Original five sources, query user, `gpt-6.1-sol`/v4, connections, `.env` and interactive wizard remain unchanged; `fullDemoVerified=false`.

All 181 final focused no-input regressions passed (`20261209T165422048582Z/`), alongside integrity checks (`20261209T165422799297Z/`). The three original interactive wizard source SHA-256 values, `.env` digest excluding the two default-selection keys, and `gpt-6.1-sol`/v4 selections remain preserved. This validates diagnostic automation, not native SQL recovery.

## Earlier: caller-dependent `400 tool_user_error` reconfirmed (2026-12-09 14:30–14:45 UTC)

**The confirmed failure boundary is approved native SQL tool execution → returned result; the exact underlying rejection remains unconfirmed.** After Viewer registration, the same remote v4 agent, `gpt-6.1-sol`, original Q1 and SQL-only configuration still fail for the query user but return actual CSV and the same agent's final answer for the operator. This does not support empty SQL data, a shared model/question/tool-schema defect, or the final model discarding a supplied table. The comparison alone cannot distinguish user-specific source authorization from server-side delegated execution.

| Current evidence | Observation and limit |
| --- | --- |
| Query-user SQL-only | HTTP 400 after approval, `invalid_request_error` / `tool_user_error`; only fixed signal `tool-invocation-error`. No source 401/403/502 or AADSTS code is exposed |
| Operator, same SQL-only path | Actual CSV, 919 / 1,500 ≈ 61.27%, and final answer. Not acceptance of campaign-level Q1 or all five sources |
| Complete failed-conversation readback before deletion | One each of `message`, `mcp_list_tools`, `mcp_approval_request`; no persisted `mcp_call` or source error. This does not prove Fabric received no request |
| Both users' Fabric metadata | Workspace, SQL Data Agent and Lakehouse readable; not proof of effective table/OneLake access or SQL execution |
| Capacity at that time | F4 `Active`, provisioning `Succeeded`. Resource Health returns 422 `UnsupportedResourceType`, not platform `Available` |
| Relevant Fabric AI tenant switches | `EnableAOAI=true`, no enabled/excluded security groups; capacity overrides empty. No query-user-only Copilot group restriction was found |
| Query user's own noninteractive Entra logs | Six successful Fabric token-issuance events (`errorCode=0`) at 14:32:31–14:32:40 UTC overlap the failed request. No proof of a missing token/consent; time correlation is not a forwarded-token or source-execution trace |
| Existing account logs | Failed continuation: HTTP 400, zero input/output tokens. Successful operator continuation: HTTP 200, 1,289 input/354 output tokens. No source-specific error; Search diagnostic settings remain `settings:[]` |

The [documented beta noninteractive sign-in filter](https://learn.microsoft.com/graph/api/signin-list?view=graph-rest-beta) reads only the **saved query user's own events, last 90 minutes, at most 30 rows**. Reports keep timestamps, resource/client categories, correlation IDs and numeric codes, not raw usernames, IP/device/policy data or error sentences. Current results have `truncated=true`; absence of a failure does not establish complete delegation success. An earlier v1.0 filter request's 400 was a diagnostic API-contract issue, not the native tool failure. An operator Graph audit 401 is not treated as the SQL cause either. No new consent or audit permission was requested.

**Remaining boundary:** query-user-specific source data policies/user requirements, or native services' delegated execution. Distinguishing them requires **service-side traces** for Search → Fabric Data Agent → SQL/OneLake and the effective user context of the requests below. Available logs do not establish a particular ACL, license, conditional-access rule, propagation delay or private component; no privilege escalation was applied.

| Provider correlation | UTC time | Final `apim-request-id` |
| --- | --- | --- |
| Query-user failure | Request started 14:32:27, error around 14:32:40 | `94feacba-7409-4483-a34e-044f5bcaf602` |
| Successful operator control | Request started 14:34:38, completed around 14:35:27 | `b2e24bf0-7530-4734-8201-fb38899da8c2` |

Both SQL-only trials confirmed restoration and conversation deletion. Default caller, v4, all five sources, connections, `.env` and original interactive wizard remain unchanged. No additional permission, capacity, consent or billing change occurred. Diagnostics retain `acceptanceEligible=false`, `fullDemoVerified=false`; `track4-internals` exits 1 because exact cause/demo acceptance remain unestablished.

Private receipts under `outputs/dev-wizard/`: capacity `20261209T143052021034Z/capacity-diagnostic/diagnostic.json`; query user `20261209T143111575609Z/source-trial/trial.json`; operator `20261209T143322869328Z/source-trial/trial.json`; switches, correlated logs and noninteractive token audit `20261209T144421968892Z/track4-internals/diagnostic.json`. Failed-response diagnostics inspect persisted errors before deletion, preserve the original exception, and never export raw prompts, tool contents or credentials.

All 108 final focused no-input regressions passed (`20261209T144721018609Z/`), alongside integrity (`20261209T144721512193Z/`) and diff checks. The three original interactive wizard source SHA-256 values and `.env` digest excluding the two default-selection keys still match. These checks verify diagnostics/configuration preservation, not source recovery.

**Verify after service-side correction:** `python3 -m wizard.dev track4 --scenario Q1 </dev/null` must return actual SQL aggregates/internal grounding and the same agent's final answer as the original query user with all five original sources. SQL-only operator success or HTTP 200 alone is insufficient.

## Earlier: query-user Viewer registered; SQL execution still fails (2026-12-09 13:42–13:54 UTC)

The user explicitly authorized registering the existing query user in the existing Fabric workspace. **Added Viewer for that one user and confirmed it by listing assignments again.** Reapplying returned `existingRole=Viewer`, `writeAttempted=false`, `cloudChanges=false`: no duplicate write. Verified operator/query-user tenant/identity and the saved workspace. No Contributor/Admin, SQL ACL, OneLake role, consent, capacity or billing change was applied.

New commands: `python3 -m wizard.dev fabric-query-access </dev/null` for a read-only plan; `python3 -m wizard.dev fabric-query-access --apply </dev/null` for explicit registration. See [prerequisites, scope and sharing alternatives](SETUP.en.md#fabric-query-access). Viewer is the lowest workspace role and includes SQL ReadData across this dedicated workspace; it is broader than sharing individual items. Foundry/Search roles do not replace Fabric access.

| Actual post-grant check | Result |
| --- | --- |
| Workspace role | Exact existing query user confirmed as `Viewer` by role-list readback |
| Same command reapplied | Preserved Viewer, no additional write |
| Query-user workspace/SQL Data Agent/Lakehouse metadata | Previous 403/401/401 → all three `readable` |
| Same query user, model/v4 and original Q1, SQL-only | HTTP 400 after approval, `invalid_request_error` / `tool_user_error`; no SQL rows/final answer |
| Ordinary original five-source Q1 | Same post-approval `400 tool_user_error`; SQL/final-answer recovery unconfirmed |
| Identical SQL-only retry approximately nine minutes after registration | Same HTTP 400; still no SQL rows |

**Role registration and metadata visibility are fixed; SQL execution is not proven fixed.** The original metadata denial was real, but treating it as the single confirmed SQL cause was too strong. Current observations cannot distinguish propagation, additional source policies/user requirements, and server-side delegation/execution. [Lakehouse sharing guidance](https://learn.microsoft.com/fabric/data-engineering/lakehouse-sharing) notes that sharing changes can take up to two hours to propagate; that does not establish propagation as this error's cause. No automatic privilege escalation or default operator substitution was attempted.

Both SQL-only runs **ETag-restored/read back all five original sources and confirmed conversation deletion**. Ordinary Q1 recorded no cleanup error either. `.env`, default query user, `gpt-6.1-sol`/v4, connections and the original interactive wizard remain unchanged; `fullDemoVerified=false`. Recheck with `python3 -m wizard.dev track4 --scenario Q1 </dev/null`, requiring **real SQL aggregates/internal grounding**, not merely the absence of an error.

Private receipts under `outputs/dev-wizard/`: registration `20261209T134224358911Z/fabric-query-access/access.json`; idempotent reapplication `20261209T134229148759Z/fabric-query-access/access.json`; metadata `20261209T134232782774Z/track4-internals/diagnostic.json`; initial SQL-only `20261209T134319354659Z/source-trial/trial.json` (final `apim-request-id=d9af1466-7518-4943-b4e2-1791529d4c19`); ordinary Q1 `20261209T134455668338Z/track4/20261209T134455967535Z/demo.json`; SQL-only retry `20261209T135030074567Z/source-trial/trial.json` (final `apim-request-id=0cb097f8-482c-4494-82e0-ec99db317f93`).

All 36 final focused no-input access/wizard regressions passed (`20261209T135414523749Z/`), as did integrity checks (`20261209T135419572794Z/`). Reapplying the final code again confirmed existing Viewer without writes (`20261209T135414952564Z/fabric-query-access/access.json`). The preserved `.env` digest and all three original interactive wizard source SHA-256 values match. An uncertain write is preserved as `cloudChanges=null`, without claiming success or automatically retrying. These checks verify authorization automation, not source-query success.

## Earlier diagnosis: SQL-only caller comparison and Fabric access denial (2026-12-09 08:31–08:54 UTC)

**SQL-only execution differed by caller, and the actual query user's Fabric metadata access was denied.** As the newer Viewer result above shows, SQL still fails after registration, so this comparison alone does not establish a single SQL cause. SQL is not empty, and v4 is not discarding a supplied table. Kept the same `gpt-6.1-sol`/remote agent v4, native MCP and original Q1, temporarily isolated the existing SQL source, and compared **query user → operator → query user**. The operator received SQL CSV; the surrounding query-user calls failed after approval with `400 tool_user_error`. No local SQL/KB retrieval or separate synthesis was used.

| SQL-only caller, same agent and question | Observed result | Final `apim-request-id` |
| --- | --- | --- |
| Query user before operator control | HTTP 400 after approval, `invalid_request_error` / `tool_user_error` | `15119387-6230-4a17-981b-17cadc0f8f42` |
| Operator, diagnostic only | MCP CSV + same-agent final text: 919 successful orders / 1,500 attributed orders, approximately 61.27% | `7d840763-6ba7-47a2-b4e9-9f5ee7421a5a` |
| Query user after operator control | HTTP 400 at the same stage, same error codes | `85744756-e1de-46b6-ae7a-e4cb05bdbda3` |

A separate **read-only metadata comparison** let the operator read the workspace, existing SQL Data Agent and Lakehouse, while the actual query user received **403 `InsufficientPrivileges`, 401 `Unauthorized`, and 401 `Unauthorized`**, respectively. Both acquired delegated tokens with the same tenant, CLI client and scopes. The report exports no personal identifiers, tokens or configuration bodies. Data Agent detail-read denial alone does not establish missing query permission: query-only sharing may intentionally hide details. The evidence here combines **Lakehouse read denial with the native-path caller crossover**.

[Fabric sharing guidance](https://learn.microsoft.com/fabric/data-science/data-agent-sharing) requires access to the **published Data Agent plus Lakehouse item Read and applicable table permissions**. Insufficient underlying permissions can cause errors or empty results. Project `Foundry User` and the project identity's `Search Index Data Reader` do not replace Fabric access. Existing `foundry_data_agent.verify_target` checks definitions/publication using the **Fabric operator** selected by `auth.ontology_identity`; its `ready` never established that the actual query user could obtain SQL data.

Ordinary five-source execution could therefore return Web documents without SQL metrics, leaving the final agent unable to calculate. SQL-only removed the Web alternative and exposed the caller-dependent blocker. However, **the original five-source request's SQL subcall error was not directly observed**. Existing logs cannot identify the exact missing Fabric share, table ACL or user policy, or the private delegation/error-handling component. This result is not extended to Ontology, Graph or Work IQ.

**Contrary evidence is preserved:** a subsequent operator call against the original five-source KB, **without configuration writes**, failed after approval with `400 tool_user_error` (`apim-request-id=f88bc40f-ec39-4ed7-8765-746348963b12`; conversation deletion confirmed). Finding the SQL caller-access problem therefore does **not prove that fixing those permissions alone will restore all five sources**. The additional source/combination blocker is not isolated; SQL-only operator success does not replace full-KB acceptance.

The operator's rows prove **the source can return actual data**, not acceptance of campaign-level Q1 aggregates, internal business evidence or independent metric validation. Neither the default caller nor permissions changed. Every SQL-only update was ETag-restored/read back to the original five sources; conversation deletion was confirmed. Saved v4, query user, roles, capacity and `.env` are preserved. `acceptanceEligible=false`, `fullDemoVerified=false`.

**Recovery and verification:** review and authorize the query user's least-privilege access to the published SQL Data Agent and connected Lakehouse/required tables. Broad administrator roles or replacing the query user with the operator are unnecessary. Then run `python3 -m wizard.dev track4 </dev/null` as the **original query user with all five original sources** and require real SQL tables/internal grounding. This request is diagnosis; no permission change was applied.

Private receipts under `outputs/dev-wizard/`: current ordinary Q1 `20261209T083112155707Z/`; initial SQL-only failure `20261209T083513431084Z/source-trial/trial.json`; before/after query-user controls `20261209T083753478492Z/source-trial/trial.json`, `20261209T084501003374Z/source-trial/trial.json`; operator `20261209T084157929241Z/source-trial/trial.json`; metadata comparison `20261209T084104197362Z/track4-internals/diagnostic.json`; unchanged five-source operator control `20261209T085130388593Z/source-trial/trial.json`. Nested HTTP diagnostics export only codes, statuses and allowlisted signals, never raw messages, prompts or credentials.

Final no-input regression passed 609 repository tests (six skipped) and 104 wizard tests (`20261209T085558752421Z/`). Integrity (`20261209T085613261486Z/`) and diff checks passed; the `.env` digest excluding the two default-selection keys and all three original interactive wizard source SHA-256 values are preserved. These checks verify diagnostics, cleanup and configuration preservation, not demo recovery.

## User-directed GPT 6.1 / v4 defaults (2026-12-09 UTC)

Changed only **`AZURE_OPENAI_MODEL=gpt-6.1-sol` and `FOUNDRY_AGENT_VERSION=4`** in `.env`. The same `iq-demo-track4-native`, `native` transport, five-source KB, connection, query user and roles remain. This selects the already-verified deployment/v4; it creates no cloud resource, deployment, agent version or role and changes no capacity/billing. Original `gpt-6.2-sol`/v3 are preserved. Adopting recovered final-text behavior is the user's explicit decision, not internal-source acceptance.

After the switch, no-input `python3 -m wizard.dev preflight </dev/null` checked the saved model/agent, KB and connection and returned `ready`. Private receipt: `outputs/dev-wizard/20261209T001559032447Z/preflight/20261209T001559365444Z/demo.json`. The original interactive wizard was waiting for an optional Team UUID and was safely paused with `q`, without changing its sources or cloud configuration.

Then **ordinary `python3 -m wizard.dev track4 </dev/null`, without model/agent overrides, confirmed v4 MCP execution and a `completed` final answer for all Q1–Q5**. No conversation cleanup errors were recorded. Overall `remoteExecutionStatus=succeeded` and `agentResponseStatus=completed`, but source/metric validation remains `unverified`: **`status=incomplete`, exit `1`**. This does not mean the empty-answer defect recurred. Actual answers/grounding: `outputs/dev-wizard/20261209T001731642354Z/track4/20261209T001731900426Z/demo.json`.

### What missing SQL/internal grounding means

This ordinary Q1–Q5 execution again returned **MCP execution and the remote v4 agent's final answer for every question, but its raw tool grounding contained only observed public Web documents**. Q1–Q5 document counts were **8, 10, 13, 12 and 19**; counts do not prove internal-source execution. This is not an observed case of the final model omitting SQL tables supplied to it. Q1 explicitly explains that SQL aggregates and numerator/denominator values were not supplied. The following compares missing results against the original scenario contract, not the final answer's generic calculation suggestions.

| Question | Required SQL/internal evidence | Missing result and interpretation limits |
| --- | --- | --- |
| Q1 campaign payment success | Unique attributed orders, orders with `Success` or `RetrySuccess`, their ratio; internal incident/retry records | No campaign aggregate table or internal operations evidence. Unconfirmed payments stay in the denominator; this is neither first-attempt approval nor retry-success rate |
| Q2 delivery delay vs returns/complaints | Delayed/non-delayed groups among orders with shipping records, return and `Complaint`-ticket order rates; internal delivery/CS records | No two-group comparison or internal explanation. Do not count `InTransit` as delayed or use Graph examples as aggregate rates/causal proof |
| Q3 promotion discount effect/repeat-customer orders | Promotion net-to-gross and order-weighted repeat-customer ratio classified from complete order history; internal promotion reviews | Neither SQL aggregate nor internal decision evidence returned. Net-to-gross is not cost margin; repeat-customer share is not post-promotion repeat rate |
| Q4 stockout-product orders vs cancellation/contact | Orders with items, grouped by products having any availability snapshot at or below zero, cancellation rates and contact volume; internal inventory/CS records | No group counts/rates or internal response evidence. Snapshots do not establish inventory at order time or a causal stockout effect |
| Q5 channel/tier/return-reason repeat customers | Deduplicated customers with matching return records per segment and repeat-customer ratios using complete history; internal return/VOC records | No segment customer counts/ratios or internal excerpts. Customers may span segments; do not invent missing tiers/reasons |

Raw grounding had a top-level `documents` key. Items contained `content`, `id`, `knowledgeSourceIndex`, `metadata`, `title` and `url`. Actual URLs were public, `content` was short public-search/title-like material, and some `title` values were URLs. Metadata `"application/json"` is not a SQL aggregate table. All indexes being `0` does not establish a mapping to the first configured source, Ontology. No SQL tables, internal Graph/Ontology relationship grounding or Work IQ original text were observed. Missing REST Retrieve `activity`/`references` arrays alone do not prove MCP serialization failure.

That run alone established the missing-grounding boundary as **native KB source selection/authentication/execution/result transformation → returned MCP grounding**. The later SQL-only caller comparison at the top of this document isolates the SQL query user's access blocker. Other sources' selection, authorization, execution and transformation remain unobserved, and existing logs lack source spans.

**Recheck:** `python3 -m wizard.dev track4 </dev/null`. Since v4 is now the saved default, do not pass the same model to `track4-model-trial`. Expected evidence is final text **plus correctly defined real SQL aggregates, internal grounding and five-source execution proof**. Keep `acceptanceEligible=false`, `fullDemoVerified=false` until then.

Post-switch no-input integrity passed (`20261209T002245055700Z/`). The SHA-256 of `.env` excluding the two changed keys, and all three original interactive wizard source SHA-256 values, match their pre-switch values.

## Native KB source boundary and recovery attempts (2026-12-08 17:50–18:26 UTC)

**Full recovery is still blocked.** Separately from restored `gpt-6.1-sol`/v4 final messages, **the raw MCP grounding itself lacks SQL/internal evidence**. There is no evidence that the final model discarded a returned SQL table or that CLI extraction lost it. The confirmed boundary is **native KB MCP source processing → returned grounding**; selection, delegated authorization, source execution and result transformation inside that boundary remain unobserved.

The actual agent-advertised tool is `knowledge_base_retrieve(query_variants: string[])`, with `additionalProperties:false`. The complete original Q1 is preserved. REST Retrieve's `knowledgeSourceParams`, `alwaysQuerySource` and `failOnError` cannot be appended to this MCP input. [Named native KB tools](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-configure-tools) add separate tools, but [current Foundry Agent Service integration guidance](https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect) explicitly supports only built-in `knowledge_base_retrieve`; no unsupported tool switch was applied.

| Same query user, v4 agent and Q1 comparison | Observed result |
| --- | --- |
| KB `retrievalInstructions` explicitly requiring all five sources | Public Web grounding only; no SQL evidence |
| KB `low` → `medium` | `mcp_call` + final `message`; still no SQL/internal evidence |
| Describe internal analytics in the SQL source's empty description | `mcp_call` + final `message`; public Web documents only |

All three updates were ETag-guarded and **restored to the original definitions with readback verification**. Conversation deletion was confirmed. Source bindings, model, roles, capacity, billing, `.env` and original wizard were preserved. Unsupported Fabric Data Agent `minimal` effort was never executed. Document `knowledgeSourceIndex:0` is not treated as proof that the KB's first configured source, Ontology, ran. That mapping is unconfirmed; public URLs and returned contents identify the observed material.

**Authorization hypotheses are not wire evidence.** Project managed identity authenticates the Search operation, while [Foundry documents automatic propagation of a separate Search user token](https://learn.microsoft.com/azure/foundry/agents/how-to/configure-user-delegation). Managed-identity configuration alone therefore does not prove a missing Fabric user token. Work IQ requires its separate app-audience assertion, whose automatic propagation is unverified. Header candidate v5 registered placeholders only; GET/list returned `headers:{}`, preventing definition confirmation. Whether this represents omitted secrets or dropped headers is unknown. Unlike the connection sample, [structured-input security guidance](https://learn.microsoft.com/azure/foundry/agents/how-to/structured-inputs) warns against tokens/credentials, so **the path was stopped and its execution code removed before transmitting actual tokens**. Exact fingerprint/definition and default-preservation checks allowed deletion of only abandoned v5; v1–v4 remain.

Existing telemetry was inspected too. **The Search service actually has `settings:[]` diagnostic settings**. No instrumentation, resources or roles were added. Existing answer-account logs show both requests' HTTP 200 and outer metadata, not source selection, delegated-token handling, Fabric/Work IQ subcalls or grounding transformation. The evidence cannot establish a particular source's 401/403/502 or name a faulty private component.

Final-response `apim-request-id` values for provider correlation: medium **`28deafc1-6566-41da-8164-5a4f359d48bb`**; SQL-description trial **`039a9dbe-3b98-4b48-ae80-df75b35ef78e`**. Server-side source selection, delegation, subcall/error and returned-result traces for those requests are needed. Private receipts under `outputs/dev-wizard/`: contract `20261208T175035453671Z/source-diagnostic/diagnostic.json`; instructions `20261208T175727470743Z/source-trial/trial.json`; medium `20261208T181321205500Z/source-trial/trial.json`; SQL description `20261208T182001489068Z/source-trial/trial.json`; v5 cleanup `20261208T181303514564Z/source-trial/trial.json`; existing logs `20261208T182517842670Z/track4-internals/diagnostic.json`.

**Verify after a service-side correction:** now run `python3 -m wizard.dev track4 </dev/null` to reuse the preserved deployment/v4. Expected evidence is **real SQL aggregate tables, internal grounding and execution proof for all five sources**, not just final text. The user explicitly requested default adoption on 2026-12-09; this is not full-demo acceptance, and `acceptanceEligible=false`, `fullDemoVerified=false` remain.

Final no-input regression passed 601 repository tests (six skipped) and 104 wizard tests (`20261208T182915277871Z/`). Integrity (`20261208T182929373586Z/`), metadata preflight (`20261208T182930582866Z/`) and diff checks passed; configuration digest, `.env` and all three original wizard source SHA-256 values match. This verifies diagnostics/rollback code and configuration preservation, not the blocked source execution.

## Authorized GPT 6.1 trial recovers final answers (2026-12-08 17:15–17:39 UTC)

Following the user's explicit `gpt-6.1-sol` request, created/read back deployment version `2026-09-29`, GlobalStandard/400, `NoAutoUpgrade` in the **same answer account and `iq-track4` project**. Checked catalog Responses/Agents support and quota first, preserving `Microsoft.DefaultV2`. Remote **agent v4 changes only v3's model field**. The original `gpt-6.2-sol`, v1–v3, KB, connection, roles, Fabric capacity and billing policies remain unchanged. Every execution used the no-input `python3 -m wizard.dev`.

The operator's identical `OK` control returned **message/OK, input 11/output 5 on both account and project APIs**. The old model's project model-only empty-output symptom therefore does not reproduce with the new model. This does not identify a particular private routing/transformation component responsible for the original defect.

Initial non-admin Q1 returned 400 when replaying the original approval. No safe detail code survived, so no exact provider error text is asserted. Fresh conversation item read-back confirmed the approval was already stored. After validating its ID, server, tool and arguments, sending **only the matching approval decision returned MCP execution and a final answer**. Moved this handling into ordinary `foundry_agent.invoke`: replay the original request only when absent; reject failed/partial read-back, changed/duplicate approvals and already-recorded decisions before execution. Approval remains enabled, questions unchanged, and conversation state is not mixed with `previous_response_id`. No local retrieval or separate synthesis was added. Nested MCP `isError` is also checked before missing final text can obscure it.

As the actual query user, **all Q1–Q5 returned `completed`, `mcp_call` + `message`, model `gpt-6.1-sol`, a final answer from the same remote v4 agent, and confirmed conversation deletion**. Rechecked all five through the corrected ordinary invoker, not just a diagnostic-only transformation. This retry reused the deployment/v4 and recorded `cloudChanges=false`.

| Ordinary invoker final response | `apim-request-id` |
| --- | --- |
| Q1 | `88373e44-865d-4274-ba1c-5445940b5cd1` |
| Q2 | `d86fcba4-5c69-480a-ad3a-dbcafc7d23b1` |
| Q3 | `d796066f-e786-4738-9fc3-8296b7fb4519` |
| Q4 | `e1d29ff3-5682-4672-9970-05dc4c8cc4c3` |
| Q5 | `c8f4bf1f-61b6-4bc2-989c-4f2c86937dff` |

**Internal-source evidence remains unresolved.** Returned grounding contains public Web documents, without SQL aggregates or execution evidence for Graph, Ontology or Work IQ. All five answers explicitly decline to calculate the requested metrics without the data. Q1 says SQL aggregates/order-payment data were not supplied. Absence is not classified as a source failure, and public background is not used to invent values. `answerRecovered=true` means recovered text/agent execution, not a fully answered business question; `acceptanceEligible=false`, `fullDemoVerified=false` and exit `1` remain.

**At the time of this trial the original model/v3 `.env` defaults were preserved.** The user subsequently requested default adoption on 2026-12-09, so ordinary `wizard.dev track4` now uses the new model/v4. This does not claim repair of the original model's project Responses defect.

Private receipts: catalog `outputs/dev-wizard/20261208T171541391458Z/model-inventory/diagnostic.json`; initial 400 `20261208T172239171430Z/model-trial/trial.json`; first five recovered answers `20261208T172613864920Z/model-trial/trial.json`; ordinary-invoker recheck **`20261208T173457670695Z/model-trial/trial.json`**. Original answers/grounding remain in these private trial reports, without authentication tokens.

Full offline regression passed 589 repository tests (six skipped) and 102 wizard tests (`outputs/dev-wizard/20261208T173931843159Z/`). Integrity (`20261208T174237561654Z/`) and diff checks also passed; configuration digest, `.env` and all three original wizard entry/state source hashes are preserved. The following sections predate this model trial.

## Track 4 native MCP: live registration and current execution state (2026-12-08)

Created/read back `iq-track4` under the existing answer account, its system-assigned identity, project-local connection `iq-demo-native-kb`, and remote Prompt Agent **`iq-demo-track4-native` version `3`**, pinned in `.env`. Versions 1 and 2 are preserved. The agent is `active`, using the existing `gpt-6.2-sol` and only the native MCP tool of `iq-demo-agent-kb`. Actual read-back confirms five bindings: Ontology, Work IQ, Web, SQL Data Agent and Graph Data Agent. No local KB retrieval, custom MCP server or App Service is used.

Reproduced the query-user Conversations API 403 as missing `Microsoft.CognitiveServices/accounts/AIServices/agents/write`. The Consumer role's endpoint-invocation permission does not cover this project authoring API. Added **Foundry User at this project only** and verified conversation creation returned 200 as that user. No subscription, parent-account or directory administrator role was added. The operator also uses project-only Foundry User; the project identity has Search Index Data Reader at the existing Search service. The connection stores no credentials and has `isSharedToAll=false`.

The quoted `json` error was **HTTP 400**, not 403: v1's `json_object` requires it in input. Strict-schema v2 also returned 400 because the project Responses route rejects `json_schema`. The additional comparison below confirms the same model supports that format through the account route, so this is not attributed to an inherent model limitation. Version 3 uses ordinary `text`, preserves JSON instructions and strictly validates the two fields, scenario and string in the CLI. No model deployment changed. A further missing-approval 400 was repaired by including the validated original pending request alongside its decision in the same conversation: that pending item was not stored automatically.

**Final answers remain incomplete.** At 05:31 UTC, actual non-admin Q1 completed conversation creation, exact tool approval, server-side MCP execution and conversation deletion without HTTP errors. The tool returned public Web documents, but the model returned no final answer text. This is not five-source or metric success. Standard CLI Q1 failed the same way: `outputs/track4/20261208T053452935726Z/demo.json`. Metadata-only readiness receipt: `outputs/track4/20261208T053300796054Z/demo.json`.

An independent `Reply with OK only.` diagnostic returned `completed`, zero tokens and no answer through the project Responses API for both operator and query user. **The same deployment's account Responses/Chat Completions APIs returned actual OK answers.** Account inference was diagnostic only, never an answer-synthesis fallback. The blocker remains while preserving the existing model and server-side agent architecture.

The 04:54 UTC `404 CapacityNotActive` / F4 Paused receipt (`outputs/track4/20261208T045421575070Z/demo.json`) is historical. **At 05:32 UTC capacity was F4 / Active** and standard preflight passed. This work did not resize, resume or change capacity state/billing policy. Per-source execution and automatic Work IQ assertion forwarding remain unverified, not Work IQ failure. Final offline checks passed: 553 repository tests, 80 wizard tests, integrity and diff checks.

### Isolating the project Responses route (2026-12-08 07:03–07:04 UTC)

Without agents, KBs, tools or conversations, compared the **same hostname, operator, `https://ai.azure.com` token, deployment and request body**. Only the account `/openai/v1/responses` versus project `/api/projects/iq-track4/openai/v1/responses` path changed. This matches the official [project SDK's default path and authentication](https://learn.microsoft.com/python/api/azure-ai-projects/azure.ai.projects.aiprojectclient?view=azure-python#get-openai-client). Streaming below adds only `stream: true`; Chat Completions uses its corresponding message shape.

| Call | Actual HTTP/result | Reported tokens |
| --- | --- | --- |
| Account Responses | 200, `completed`, `OK` | 11 input + 5 output = 16 |
| Project Responses | 200, `completed`, empty `output` | 0 |
| Account Responses streaming | 200, `OK` in `output_text.delta` | 16 |
| Project Responses streaming | 200, reasoning item only, no text delta | 11 input + 16 output = 27 |
| Same-project Chat Completions | 200, `OK` | 11 input + 4 output = 15 |

Capability validation also differs. `reasoning: {"effort":"low"}` returns 200/OK through the account route but `unsupported_parameter` 400 through project Responses. Identical strict `json_schema` returns 200/`{"answer":"OK"}` through the account route, versus a model-version unsupported-format 400 through the project route. ARM deployment/catalogue reports `responses=true`, `agentsV2=true` and `GenerallyAvailable`; the project deployment list exposes only `chat_completion=true`. The schemas differ, so missing list fields alone do not prove an internal capability registration gap.

**The confirmed failing boundary is project-scoped Responses, not the whole project or the model itself.** Model capability registration/validation mismatch and response adaptation/aggregation incompatibility are likely, but service tracing is needed to identify the internal component omitting text/usage. Project streaming reports 27 tokens, so non-streaming zero usage proves neither absent inference nor a free call. Raw HTTP/SSE has no answer text and no filter block, excluding CLI text extraction, source retrieval and permission errors as explanations for this reproduction. Listed project connections contain only RemoteTool, with no Application Insights/Azure Monitor connection; internal traces were unavailable.

The [same-version capability rejection report](https://learn.microsoft.com/en-us/answers/questions/6082523/gpt-6-2-sol-foundry-project-responses-endpoint-ref) and [empty-output/zero-token comparison](https://github.com/orgs/microsoft-foundry/discussions/485) corroborate this behavior. These are independent user reports, not engineering confirmation of this resource's internal cause or a fix rollout. Service-side model capability registration and Responses processing need investigation. No model, agent, role, capacity or billing configuration changed.

Private session receipts `track4-native-validation/route-*.json` preserve request bodies, UTC timestamps, responses and request IDs. Account/project baseline `apim-request-id` values are `974cf159-f889-4af1-a8b0-5d24af29cf48` / `0c4759f1-1828-4edf-a077-16554fe79b93`. Authentication tokens were not saved; opaque encrypted reasoning was not interpreted. These model-only diagnostics are not whole-demo Q1–Q5 success.

### Recovery alternatives and remaining blocker (2026-12-08 10:03–10:13 UTC)

Actually exercised the following alternatives without changing the existing model/deployment, agent v3, permissions, capacity or billing. **None restored final answers; the production CLI route remains unchanged.**

| Alternative | Actual result |
| --- | --- |
| Fresh minimal request, structured message input, `service_tier=default`, 8,192 output-token budget | Project Responses returned 200 without answers, reporting zero usage |
| Explicit API version | `api-version` on `/openai/v1/responses` returned 400. The separate `/openai/responses?api-version=2025-11-15-preview` route returned 200 with reasoning only, no answer |
| Store then GET; background execution and polling | Persisted/retrieved completed responses still had empty output and zero usage. Diagnostic stored responses were deleted |
| Existing agent-specific stable endpoint | `x-agent-version-override: 3` returned an actual v3 approval. A fresh non-admin conversation completed MCP execution but still returned no final answer |
| Approval/conversation continuity | `previous_response_id` alone returned missing-original-approval 400. Replaying the original request as operator returned `tool_user_error` 400. The actual query user succeeded with an agent-isolated conversation, still without answer text |
| Agent request overrides | Diagnostic `instructions` override was rejected with 400. A separate `tool_choice=none` request still returned an approval request, so it is not counted as successful tool-free inference |
| Account API with only `agent_reference` | Returned missing-model-deployment 400. Working account-level inference was not substituted for the saved remote agent |

The [documented stable endpoint](https://learn.microsoft.com/azure/foundry/agents/how-to/configure-agent) is `/agents/iq-demo-track4-native/endpoint/protocols/openai/responses?api-version=v1`. It **already existed without a separate publish step or Agent Application**, confirmed through GET agent's `agent_endpoint`. Reusing a project conversation ID there returned `conversation_not_found`; a fresh conversation created under the same agent endpoint's `/conversations` worked. This establishes a diagnostic state-scope distinction, not answer recovery.

At 10:09:56 UTC, the actual query user's approved exact Q1 SSE contained a completed `mcp_call` and public Web documents, but no `output_text.delta` or final message. Its completed response reported **1,431** input and **327** output tokens (**128** reasoning), **1,758** total; output items were only `mcp_call` and `reasoning`. Response ID: `resp_033b59e83199ae0f006b17d7951a748190bda8c3ab053a21c8`; `apim-request-id`: **`cdff0c3e-b6e3-457d-8c91-e7a67c580e86`**. Streaming, fresh state and the agent-specific endpoint therefore do not resolve this, and it is not just a zero-usage symptom. Tool documents do not prove all five sources or metrics executed.

The project still has no Application Insights connection, but the parent account has **existing policy-configured AzureDiagnostics**. Read only this resource's recent two-hour request metadata and matching IDs. The same request's `create_response` log records HTTP 200 and 0/0 tokens, differing from SSE usage. Available logs expose path, status, timing and usage metadata, not internal engine errors or missing final text; the exact internal cause remains unestablished. Resource Health returned 409 `AuthError`, leaving platform availability unestablished. No provider registration, diagnostic setting or role changed.

Also reviewed [connecting the same deployment as a connected model](https://learn.microsoft.com/azure/foundry/agents/how-to/connected-models), whose official limitations exclude Foundry IQ. The upstream Responses [official sample](https://github.com/microsoft-foundry/foundry-samples/tree/main/samples/python/foundry-models/connected-models) additionally requires a Preview/feature flight. Without establishing support here, no connection, secret or gateway was added and no support restriction bypassed. There is no verified recovery under the current constraints; Microsoft needs the request ID above to trace model capability validation and response processing. No alternate-model change was applied.

Private `track4-native-validation/recovery-20261208/*.json` preserves each request, SSE, log query and cleanup receipt. Diagnostic stored responses and conversations were confirmed deleted; authentication tokens were not saved. With Q1's final answer unresolved, these results are not Q1–Q5 or whole-demo success.

**Recheck after the user's approval error (10:33–10:34 UTC):** the original conversation/client request for reported ID `mcpr_0b9b1a79266ea572006b17dc5acf888190bbf20e340108d6f4` was not obtained. The CLI repair is not a repair to Foundry UI code. Re-ran current `foundry_agent.invoke` with the actual query user, unchanged v3 and a fresh conversation: the original `mcp_approval_request` and matching `mcp_approval_response` were included in the same input/conversation, and the linked MCP completed. No missing-approval 400 occurred, but final output still contained only `mcp_call` and `reasoning`, failing with `Foundry Responses API returned no answer text.` Conversation deletion was confirmed; `.env` and the definition fingerprint were unchanged. Private receipt: `track4-native-validation/reported-approval-cli-recheck-20261208T103417Z.json`. This does not claim the user's original invocation recovered; approval requirements were not disabled.

### No-input wizard Q1–Q5 recheck (2026-12-08 14:30–14:49 UTC)

Re-executed every question with `python3 -m wizard.dev track4`. Both the 14:30 UTC baseline and the instrumented 14:45–14:49 UTC run **failed all five questions for missing final answers**. Each latest execution passed exact approval/request-link validation and returned `mcp_call`, but no assistant message. Q3 also returned `reasoning`; the others returned only `mcp_call`. Final responses all reported zero usage, which does not establish absent inference or no billing given earlier SSE observations. This does not prove execution of all five sources or metric calculation.

The new `python3 -m wizard.dev track4-diagnose` narrowly compares protocol alternatives without changing the production route, model, agent definition or roles. Operator-only inference controls are separate from actual query-user scenarios. Diagnostic runs retain `acceptanceEligible=false` and exit `1`.

| Additional comparison | Actual result |
| --- | --- |
| Explicit `tool_choice=none` on the second, approval-continuation request | MCP item only, no final answer |
| Same `model` explicitly supplied alongside the pinned `agent_reference` | MCP item only, no final answer |
| Same model/body as operator through account versus project routes | Account returned `OK`, 16 tokens. Project returned reasoning only, no answer, zero reported usage |
| Add `agent_reference` to the operator's account control | `400 unknown_parameter`; working model inference could not replace the registered agent |
| Actual query user, account route with model and agent reference | `401 PermissionDenied`; no role expansion or operator-answer substitution |

Account/project model-control `apim-request-id` values are `f115f42d-7691-43ba-b315-e3f354af39dc` / **`d835e416-e6f8-4c56-bb47-9b913f4c3d68`**. The project response is `resp_0368bdd6a5c7c63e016b1817dfba6487d18c33bed9aad967d4`. The rejected account agent reference has request ID `c7c5a4ca-beb0-4589-82b0-dd63e70aeadc`. Service engineering tracing is still needed for the exact internal cause; no client recovery is verified while preserving this model and registered-agent requirement. Alternate-model workarounds in public reports were neither applied without approval nor claimed verified in this environment.

**Failure-evidence loss is repaired.** `AgentExecutionError` and each failed scenario's `agentDiagnostics` now retain failure stage, conversation/approval IDs, initial/final response IDs, output types, model and integer usage counters. They exclude prompts, grounding, encrypted reasoning and credentials. All five failed at `answer-validation`; reports and the wizard's `fullDemoVerified` remain failed/`false`. Model, roles, capacity, billing, `.env` and the three original wizard entry/state source hashes were unchanged.

Private receipts:
- Original Q1–Q5 baseline: `outputs/dev-wizard/20261208T143026505289Z/track4/20261208T143026806567Z/demo.json`
- Protocol/route controls and confirmed conversation cleanup: `outputs/dev-wizard/20261208T144344493828Z/track4-diagnostic/diagnostic.json`
- Instrumented Q1–Q5: `outputs/dev-wizard/20261208T144556998703Z/track4/20261208T144557289545Z/demo.json`

**Additional existing-model inventory:** the current answer account contains only `gpt-6.2-sol`. The existing Web IQ/Search planning account in the same tenant/subscription has `gpt-5.6-sol`, but no projects, project management enabled or account managed identity, so it is not an immediately usable agent target. Reuse would avoid a new model deployment but require a new project, minimum permissions and an explicit model-selection/topology change. Approval was requested, but the user was unavailable and no approval was obtained. No Azure write or default-target change occurred. The [deployment plan](../.azure/deployment-plan.md) records this separately as **unapproved and unvalidated**, not a recovery. Actual answer recovery remains blocked.

### Additional documented reasoning-context controls (2026-12-08 15:03 UTC)

Without a new model or project, compared the [documented `reasoning.context` modes](https://learn.microsoft.com/azure/foundry/openai/how-to/reasoning#preserve-reasoning-across-calls). `python3 -m wizard.dev track4-reasoning` sent account/project controls using the same model, operator and `OK` request for each mode.

| Mode | Account Responses | Project Responses |
| --- | --- | --- |
| `current_turn` | 200, `OK`, 16 tokens, matching effective mode | 400 `unsupported_parameter` |
| `all_turns` | 200, `OK`, 16 tokens, matching effective mode | 400 `unsupported_parameter` |

Both project controls rejected the option, so actual Q1/MCP execution in those modes was not started. Context selection therefore could not recover continuity here. This further demonstrates route-dependent capability validation, not the precise internal cause. Actual Q1–Q5 status remains the earlier five failures; unexecuted questions are not called successful. The documented required v1 route is already in use; no speculative API-version string was tried.

Project `apim-request-id` values: `3d7cbd7a-632f-4616-ad2d-00cb3cc9d71e` / `5dd3dac0-32a5-478d-b43a-5f8aa577c1ef`. Private receipt: `outputs/dev-wizard/20261208T150204236684Z/track4-diagnostic/diagnostic.json`. No setting, role, model or agent version changed; encrypted reasoning was not interpreted.

### Complete stateless history replay (2026-12-08 15:15–15:16 UTC)

Tested the [documented complete-history replay](https://learn.microsoft.com/azure/foundry/openai/how-to/reasoning#preserve-reasoning-without-stored-responses) through `python3 -m wizard.dev track4-replay --scenario Q1`. Kept the actual query user and existing agent v3, set `store=false`, and replayed the original question and every returned output item unchanged. Only the matching decision was appended after the existing approval validation. Requests did not depend on conversation/previous-response state; tool output and encrypted reasoning were neither altered, decoded nor saved in the report.

- The initial response returned `mcp_list_tools` and `mcp_approval_request`, with 1,128 tokens.
- Complete history plus approval still returned only `mcp_call` and `reasoning`, no final answer, and zero reported usage. The MCP result does not prove execution of all five sources.
- After confirmed conversation deletion, sent one `tool_choice=none` answer turn to the same agent with the complete history including its actual tool result. It returned another `mcp_approval_request` instead of an answer and was rejected. No further approval or retrieval was executed.

Approval-continuation/extra-answer `apim-request-id` values: `daac5542-7055-4ba2-95d8-393df1762798` / `f21b7d91-8ec6-4f3d-a754-da488560435f`. Private receipt: `outputs/dev-wizard/20261208T151453969857Z/track4-diagnostic/diagnostic.json`. The original interactive wizard was holding the lock while awaiting input; it was safely paused with `q` in its terminal before using only the new wizard. Saved configuration and original wizard source SHA-256 values were preserved. Simple history replay did not recover answers; the earlier five actual Q1–Q5 failures and incomplete outcome remain unchanged.

Subsequent full implementation checks through the new wizard passed: 564 repository tests (six skipped), 96 wizard tests, integrity and diff checks. Receipts: `outputs/dev-wizard/20261208T151814809775Z/` and `20261208T151829468463Z/`. These are not service recovery. Approval for the exact existing-model recovery scope was requested again, but the user was unavailable; no approval was obtained and no model, project, role or default target was changed.

### Request-correlated internal failure boundary (2026-12-08 15:48–15:51 UTC)

Used `python3 -m wizard.dev track4-internals` to read current deployment/connection metadata, existing policy logs and account metrics, with no new inference or Azure configuration writes. The initial 12-hour query reached its 500-row cap and was not treated as a complete aggregate. A subsequent `--request-id` query selected eight previously executed control/agent requests and returned **21 related rows**. Every usage row recorded the same `gpt-6.2-sol` / `2026-11-17`. This is recorded model identity, not proof of the hidden backend actually selected.

| Existing execution | Raw HTTP/SSE tokens (input/output) | Same-ID usage log (prompt/generated) | Actual answer |
| --- | --- | --- | --- |
| Account Responses JSON | 11 / 5 | `[11]` / `[5]` | `OK` |
| Project Responses JSON | 0 / 0 | `[0]` / `[0]` | None |
| Account Responses SSE | 11 / 5 | `[11]` / `[5]` | `OK` |
| Project Responses SSE | 11 / 16 | `[0]` / `[0]` | Reasoning only, no text delta |
| Stable-agent Q1 approval SSE | 1,431 / 327 | `[0]` / `[0]` | MCP and reasoning only |
| Project Chat Completions | 11 / 4 | `[11]` / `[4]` | `OK` |
| Stateless Q1 approval | 0 / 0 | `[0]` / `[0]` | MCP and reasoning only |
| Extra answer turn | 1,090 / 64 | `[1090]` / `[64]` | New approval instead of an answer |

`RequestResponse` counters were scalars; `AzureOpenAIRequestUsage` counters were arrays. Initial `tolong()` nulls were failed array conversions, not proof of absent usage. Preserving the arrays showed actual `[0]` counters for failed project calls. **The discrepancy between wire SSE usage and governance usage logs is confirmed for the same request IDs**, specifically project SSE `43ef7346-5e8a-4f73-8813-f61a03effbcc` and agent SSE `cdff0c3e-b6e3-457d-8c91-e7a67c580e86`. Account SSE control: `e6b895e1-25a1-4a81-af0f-28a82a76383c`; project Chat control: `5d0de085-d893-4e86-b327-d6ff70ffeca1`.

The exposed service operations differ: account Responses is **`create-response`**, failing project Responses is **`create_response`**, and the project entry operation is `Projects_Wildcard_Post`. Working project Chat uses `Projects_OpenAI_ChatCompletions_Create`. Project JSON request `d835e416-e6f8-4c56-bb47-9b913f4c3d68`, for example, has `create_response` HTTP 200, a same-ID usage row and 624ms first-token / 1,682ms last-token timings, but no final text. **Operation names and timings are observed metadata, not direct proof of completed inner inference or generated raw answer text.**

The identifiable boundary is therefore **missing answers and inconsistent usage reporting in the project's `create_response` processing path**. Model-wide unavailability, project-wide authentication, CLI parsing or MCP alone cannot explain the same tool-free symptom. These internal hypotheses remain distinguishable only with provider-side evidence:

- Capability validation/registration: ARM reports `responses/agentsV2=true` while the project list exposes only `chat_completion=true`. Different list schemas do not establish an incorrect registry. Actual route-dependent option rejection is a separately confirmed symptom.
- Request conversion/internal model routing: logs identify the same deployment/version, but expose neither selected backend ID nor transformed model input/provider request. Wrong internal routing or input conversion is not fully excluded.
- Result conversion/response and usage aggregation: message/text events are already absent from external SSE, and usage channels disagree, implicating compatibility in this path. Without raw backend messages, no specific serializer is proven to have discarded an already-generated answer.

The current project connection API uses `type=RemoteTool`, not `category`, and lists only the existing KB connection. Account policy logs are not an internal GenAI span tree. Available fields lack backend IDs, raw provider output and inter-service spans. Establishing a private module/method or precise loss point requires Microsoft-side `create_response` traces correlated to these IDs. No instrumentation, role change or support ticket was created.

The read-only metric collector's UTC-offset serialization caused a 400; canonical `Z` timestamps fixed it and the retry succeeded. The 12-hour aggregate contains 100 requests, 36,249 processed prompt tokens and 1,882 generated tokens across API groups. Aggregates do not prove an individual failed request's inference/billing or recovery. Actual Q1–Q5 answer failures remain unchanged; `exactInternalComponentConfirmed=false`, `acceptanceEligible=false`.

Private receipts: initial field schema `outputs/dev-wizard/20261208T154853923755Z/track4-internals/diagnostic.json`; eight-request correlation and successful metrics `outputs/dev-wizard/20261208T155110428611Z/track4-internals/diagnostic.json`. Both runs exit `1`, separating collection from demo success.

Subsequent full regression through the new wizard passed 570 repository tests (six skipped), 97 wizard tests, integrity and diff checks. Receipts: `outputs/dev-wizard/20261208T155440992543Z/` and `20261208T155455172827Z/`. `.env`, the three original wizard entry/state source hashes and configuration digest remain unchanged; full demo success remains `false`.

### Retried account Responses as an alternate route (2026-12-08 16:33 UTC / 12-09 01:33 KST)

Retried the user-proposed account Responses API through the new `python3 -m wizard.dev track4-account` entry point. Used the existing answer account's `/openai/v1/responses`, the same `gpt-6.2-sol`, and fixed `Reply with exactly OK.` input, distinguishing model-only and pinned-v3-agent-reference requests for the operator and actual query user. All requests used `store=false`; agent-reference requests did not override registered tools with `tools=[]` or `tool_choice=none`.

| Identity / account request | Actual result | `apim-request-id` |
| --- | --- | --- |
| Operator / model only | 200, `completed`, `OK`, input 11 / output 5 | `373e2b62-1416-479d-89ee-744f43ac1904` |
| Operator / model + v3 `agent_reference` | 400 `unknown_parameter` | `9eed6abb-324c-4952-a841-0c9168d862d7` |
| Query user / model only | 401 `PermissionDenied` | `e575e520-8fa4-4921-acdc-b5bffce55454` |
| Query user / model + v3 `agent_reference` | 401 `PermissionDenied` | `06a90c9e-3f51-42cb-830e-1b9e9832ef6d` |

**Account model inference works, but this address failed as an alternate route to the existing registered agent.** Expanding the query user's permissions would not demonstrably fix the operator control's rejected agent reference, so no roles were added. Model-only success was not called MCP/Q1–Q5 success, and no tool result was synthesized through separate account inference. A model answer that ignored an agent reference would not qualify as agent recovery either.

The initial attempt stopped before account inference at the shared KB preflight's Fabric `404 CapacityNotActive` (`outputs/dev-wizard/20261208T163234897641Z/track4-diagnostic/diagnostic.json`). Only this diagnostic, which does not execute the KB, was separated from Fabric capacity verification, retaining existing agent/connection and identity checks before the four calls above. Normal MCP/Q1–Q5 diagnostics retain KB verification. No capacity resume/resize, billing or resource setting changed. Safely paused the input-waiting original wizard with `q` in its terminal before using only the new wizard.

Live account receipt: `outputs/dev-wizard/20261208T163320506156Z/track4-diagnostic/diagnostic.json`. Recorded `registeredAgentExecutionVerified=false`, `acceptanceEligible=false`, wizard `fullDemoVerified=false` and exit `1`. Prompt/tool bodies and authentication tokens were not saved in the receipt. Passed 53 related regression tests (`outputs/dev-wizard/20261208T163320081716Z/`), integrity (`20261208T163442479076Z/`) and diff checks. Saved configuration digest, `.env` and the three original wizard entry/state source hashes were preserved.

### Documented selectors and reasoning completion (2026-12-08 16:53–16:59 UTC)

`python3 -m wizard.dev track4-parameters` compared [documented agent URL binding](https://learn.microsoft.com/azure/foundry/agents/quickstarts/prompt-agent) and model completion options, not guessed aliases. Python SDK `agent_name` selects the client base URL; it is not a request-body field. SDK `extra_body` merges fields into the JSON root and is not another server-side selector. Also compared feature headers from current SDK source (azure-sdk-for-python commit `ab5115ef7f0eeb8c5a301955b9cebf12c08997fd`).

| Request | Actual result |
| --- | --- |
| Account `agent_reference`, no model | 400 without a safely retained detail code; no particular missing field established |
| Account model + `agent_reference` | 400 `unknown_parameter; parameter=agent_reference`, confirming the rejected field |
| Project model only, `max_output_tokens=32768` | 200 `completed`, no output; not `incomplete / max_output_tokens` |
| Account model + 32768 tokens + `reasoning.effort=low` | 200 `completed`, `OK`, input 11 / output 5 |
| Same project `reasoning.effort=low` | 400 `unsupported_parameter; parameter=reasoning.effort` |
| Version-pinned agent URL, without/with SDK feature headers | Both 200 with tool list/MCP approval request; no approval submitted, so selector acceptance is not final-answer recovery |

A `reasoning` item does not establish that inference is still running. Following the [model documentation](https://learn.microsoft.com/azure/foundry/openai/how-to/reasoning), increased the combined reasoning/visible-output ceiling from 16000 to **32768**, but the project model-only control still terminated `completed` with empty output. Previous SSE usage also did not show budget exhaustion. Rejected reasoning options were not applied to the production route, and neither options nor headers were claimed as a recovery.

Then `python3 -m wizard.dev track4-completion --scenario Q1` tried the actual query user, agent v3 and server-side native KB MCP through the final response. The first attempt mixed a project-scoped conversation with an agent-scoped URL, causing `conversation_not_found` in the new diagnostic; deletion was confirmed. After correcting the diagnostic to use the **same agent URL for conversation creation, responses and deletion**, the retry completed approval/MCP response processing, but again returned `completed` with only `mcp_call` and `reasoning`, failing final-answer validation. Both responses used the 32768 ceiling, and conversation deletion was confirmed. Waiting for reasoning or increasing the ceiling did not recover an answer; this does not establish all five sources executed or identify a private Foundry module.

Key `apim-request-id` values: account reference rejection `5e4d53af-a3ad-43cf-9ec2-d159e37c303d`; project 32768 control `9a552283-bacd-40e2-8c56-468edb148737`; project effort rejection `252fc921-ce7b-48d2-bf19-b7053248fbef`; corrected agent Q1 approval continuation `4df052af-a4ae-4641-ae86-29c18ac65a95`. Private receipts: `outputs/dev-wizard/20261208T165334435535Z/track4-diagnostic/diagnostic.json`; first completion attempt `20261208T165635014709Z/track4-diagnostic/diagnostic.json`; corrected retry `20261208T165810017619Z/track4-diagnostic/diagnostic.json`. All retain `acceptanceEligible=false` and incomplete full-demo status.

### Actual Fabric CapacityNotActive suspension actor (2026-12-08 16:53–16:56 UTC)

`python3 -m wizard.dev capacity-diagnose` read the capacity in the separately pinned Fabric subscription. Its Activity Log contains these successful operations.

| UTC | KST | Actual operation / actor |
| --- | --- | --- |
| Dec 8 05:01:27 | Dec 8 14:01:27 | `resume/action` using the pinned operator account |
| Dec 8 15:37:19 | Dec 9 00:37:19 | `suspend/action` using an application; directory lookup identifies the tenant governance automation application |
| Dec 8 16:40:45 | Dec 9 01:40:45 | `resume/action` using the pinned operator account |

An actual suspension therefore preceded the 16:32 UTC `CapacityNotActive` error. This is not evidence that Fabric spontaneously paused due to idleness, and local wizard `q` does not suspend Azure capacity. The app's precise policy, schedule or decision condition remains unconfirmed by Activity Log. **This diagnostic executed no suspend/resume operation**; the capacity was already F4 `Active / Succeeded` when inspected. Resource Health returned 422 `UnsupportedResourceType`, so platform Health is not established.

Raw claims and user accounts were not retained; reports contain application ID/type, operator-match boolean, operation timestamps and correlation IDs. The private receipt, including the directory application name/type, is `outputs/dev-wizard/20261208T165628184553Z/capacity-diagnostic/diagnostic.json`. Suspension/latest-resume correlation IDs: `189e5dbd-dfb7-4dfa-9035-c42a5253711d` / `7219e039-669c-4a7a-b53d-308c7a1b2058`. The separate Foundry final-answer failure remains in the retry above despite current capacity availability.

Full offline regression through the no-input wizard passed 579 repository tests (six skipped) and 100 wizard tests, plus integrity/diff checks. Receipts: `outputs/dev-wizard/20261208T170108490082Z/` and `20261208T170122911777Z/`. Saved configuration and the original interactive wizard entry/state source hashes remain unchanged; this is implementation verification, not Track 4 recovery.

## Historical function-tool redesign: implementation checks (2026-12-06)

The following predates the native MCP replacement. Use the section above and [Track 4 usage](../track4/README.en.md#foundry-agent-architecture-and-usage) for current registration and architecture.

Default execution now uses a remote Foundry Prompt Agent's `knowledge_base_retrieve` function and a new five-source KB. SQL/Graph pass through separate native Fabric Data Agents bound to one existing Lakehouse/GraphModel each. The old three-source KB and historical failure receipts remain intact; direct SQL/GQL and separate model synthesis require explicit `--legacy-direct` diagnostics.

**Pre-execution checks:** 525 repository tests and 80 wizard tests (605 total), the actual `python3 -m tools.run_demo check`, compilation and `git diff --check` passed. Eight definition parts per SQL/Graph Data Agent were validated against public Microsoft JSON schemas. Checks cover pinned agent versions and same-conversation tool output, unauthorized/duplicate tools, attribution of two same-type sources, complete Q1–Q5 SQL counts/values, Graph types/uniqueness/bounds, evidence preservation on failure, HTTP 200 agent creation, Fabric 201/202 operation persistence/resume, idempotence/conflicts and pre-write missing-input rejection. Valid Work IQ text with optional citation metadata remains successful.

These are implementation checks using mocked service responses, not proof of agent registration, Data Agent execution or live Q1–Q5 success. The read-only preparation plan reports missing `FOUNDRY_PROJECT_ENDPOINT` and `FOUNDRY_PROJECT_RESOURCE_ID`. No project, model, capacity, billing or role was created; existing Fabric `429`/Ontology `502` blockers are not claimed repaired. Full setup blocks before applying when required existing-project settings are absent. See [architecture and usage](../track4/README.en.md#foundry-agent-architecture-and-usage).

Data Agents generate queries using examples: `queryTemplate` is not labeled as the exact executed SQL/GQL. Reports record `data-agent-template-not-execution-trace` and validate returned tables. Actual deployment, service compatibility, permissions and capacity still require separate verification.

## Historical single-tenant status (live execution, 2026-12-06 UTC)

The actual resumed wizard's latest aggregate, `outputs/verification/20261206T062041918764Z/verification.json`, is **incomplete**, with exit code 1 and resume cursor `verify`. Tracks 2 and 3 passed. Track 1 passed SQL and all 14 table comparisons, but GQL Q1–Q5 returned `429 CapacityLimitExceeded`; all Track 4 scenarios were blocked by unified KB `502`, without synthesis. The unchanged F2 is `Succeeded / Active` in ARM, which does not establish query availability. Three read-only GQL attempts with 30-second cooldowns returned the same `429`, without `Retry-After`. Azure Monitor does not support this capacity's platform metrics, so the responsible workload remains unestablished. No SKU, capacity, policy, or pause/resume workaround was applied.

Additional diagnostics used `minimal` semantic intents and the documented SSE transport in the unchanged KB. SSE returned an actual `response.completed` event with status `200` and Work IQ reference text, without structured citation data. This is not classified as a Work IQ retrieval failure. Neither diagnostic changed the stored KB or counted Work IQ-only retrieval as whole-demo acceptance. A separately captured native `502` identified a Fabric Ontology connection failure for required source `iq-demo-ontology`. Its internal cause and causal relationship to `429` remain unestablished. Reverification requires Fabric/Ontology query recovery and actual evidence plus successful synthesis for every Q1–Q5.

**Work IQ classification correction (2026-12-06):** The native isolated Q1 at 12:58:39 UTC (21:58:39 KST) returned HTTP 200, successful Work IQ activity, one reference, 10,648 text characters and 24 Markdown links including duplicates. Request ID: `9b69d70d-dc11-4383-9a86-06e5868b2d0b`; both reference inclusion options were `true`. Treating the [documented citation example](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq#work-iq-specific-response-fields) as mandatory for every valid response made the previous `no-evidence` condition overly strict. The validator now preserves source-bound, nonempty text as `succeeded` and separately records structured citation availability as `citationMetadataStatus`. This response is `not-provided`, without fabricating citation flags or source-link metadata. Reprocessing saved evidence is neither a new service query nor whole-demo acceptance; historical wizard/verification receipts remain unchanged. See the [response contract](../track4/contracts.en.md).

**Additional Ontology diagnosis (09:25 UTC):** Live source/workspace/Ontology/Graph bindings, the same tenant, and delegated OBO tokens with audience `https://search.azure.com` were verified. An isolated supported `low` query still returned `502`. Direct native Ontology MCP, without Search, returned HTTP 200 with a JSON-RPC `RequestBlocked` error and `Retry-After: 120`, including after three minutes with no Fabric requests. The final unchanged three-source unified query also returned `502`, request ID `563d0bdb-e94f-4904-a406-08360c8b76ad`. This is not a restored connection. Ontology does not support `minimal`; the production `low` setting remained unchanged.

No Notebook/Graph jobs were running. The child Eventhouse has `minimumConsumptionUnits: 0`, so always-on configuration is not an established cause. The existing Capacity Metrics model has no row for this new F2, leaving workload-level overload attribution unresolved. [Pausing/resuming the existing capacity](https://learn.microsoft.com/fabric/enterprise/pause-resume) is a capacity-throttling recovery option, but immediately settles cumulative overages and smoothed CU usage. This action was not performed without approval while its settlement amount is unknown. KB, SKU, permissions and tenant policies remain unchanged.

## Previous single-tenant verification (2026-12-05 UTC)

The actual wizard was restarted with `--resume`. **Tracks 1–3 passed; the whole demo remains incomplete.** The same-tenant F2, Basic Search, Work IQ and unified KB are configured. The remaining gate differs from the former cross-tenant token-exchange failure.

| Area | Actual result |
| --- | --- |
| Track 1 · Fabric IQ | All 14 CSV tables / 23,009 rows matched SQL, with zero missing/unexpected rows. SQL/GQL Q1–Q5 passed |
| Track 2 · Work IQ | Publication/content-version checks passed. All Q1–Q5 matched native SharePoint, OneDrive, Outlook and Teams Microsoft Search. Differing Teams container IDs were reconciled by query-user readback of recorded messages |
| Track 3 · Web IQ | Workshop Q1–Q3 and demo Q1–Q5 web retrieval/citations passed |
| Track 4 · Foundry IQ | Unified KB/authentication preflight passed. After corrections, Q1 passed SQL, Ontology, GQL and native Web. The then-current validator recorded valid Work IQ text as `no-evidence` and skipped synthesis; that overly strict classification is now corrected |
| Cost/preservation | Approved Central US F2 is `Succeeded / Active` and incurs active-capacity charges. Publication receipts, apps, encrypted sessions and effective billing policy preserved |

The aggregate is `incomplete` at `outputs/verification/20261205T162617898921Z/verification.json`; wizard exit was 1 and its resume cursor is `verify`. The actual Q1 recheck after warning/reporting corrections is in `outputs/track4/20261205T170917377298Z/demo.json` and `demo.md`. Independent Q1 evidence does not turn the aggregate into a success receipt.

**Historical classification versus the current rule:** Native Work IQ returned text and source links, but no structured `application/vnd.ms-workiq-reference` data. Shorter queries, no-rerank, a compatible preview and isolation did not change its availability; the internal reason remains unestablished. The [SDK contract](https://learn.microsoft.com/python/api/azure-search-documents/azure.search.documents.knowledgebases.models.knowledgebaseworkiqreference?view=azure-python-preview) defines `source_data` as an optional dictionary, so missing example metadata alone is not claimed to be service failure. Source-bound passage excerpts now count as Work IQ evidence, distinct from independent original-document citation verification. Explicitly filtered or unsafe structured citations retain existing rejection checks and cannot be bypassed using Markdown links.

Only the exact native per-document title/content-size warning is retained as nonblocking, with source grounding/citation checks unchanged and warnings preserved in JSON/Markdown. Errors, unknown warnings and exhausted budgets still block. Native Web reporting does not invent a page observation timestamp.

## Historical A/B diagnosis (2026-12-04 UTC)

The following live diagnosis predates the single-tenant migration. It is neither the current blocker nor whole-demo acceptance.

| Area | Last observation and outstanding prerequisites |
| --- | --- |
| Azure/M365 A | Existing models, apps, consent and billing configuration preserved. Admin Graph re-audit stopped with `401 InvalidAuthenticationToken / TokenCreatedWithOutdatedPolicies`; sign-in needs renewal |
| Fabric/Search B | Selected B subscription and Lakehouse/GraphModel/Ontology metadata verified. At 08:43 UTC, Q1 returned 60 SQL rows, five direct GQL rows and one native Ontology reference |
| B Search/planner | Existing Basic service is running. Resource Health reported `Available`; no diagnostic settings exist. Platform availability does not establish successful Work IQ token exchange |
| Native Work IQ | Q1 reproduced after AdilE sign-in at 14:15 UTC: `502`, with **`AADSTS700236`** in source activity. Exchange from B's Search identity to A's single-tenant app was rejected |
| M365 content/scope | Preserved 60 publication receipts and target IDs. No republishing or direct document read-back in this diagnosis. No access-control demo feature, denial tests or search-trimming tests |
| Whole demo | Five-source Q1–Q5 synthesis/citation acceptance remains incomplete. Work IQ is neither skipped nor replaced with Graph results |

The 08:43 UTC four-source successes and Work IQ failure are in `outputs/track4/20261204T084351634523Z/demo.json`. The 14:15 UTC source error/request ID and Resource Health evidence are preserved in `outputs/track4-diagnostics/20261204T141507Z/diagnosis.json`. A normal invocation at 14:20 UTC stopped before scenarios with `login_required` (`outputs/track4/20261204T142021962962Z/demo.json`); this later SSO failure does not establish resolution of the reproduced token-exchange error.

**Remaining approval/implementation:** this automation uses a single-tenant Work IQ app and a system-assigned Search identity. Their cross-tenant combination is blocked in planning/auditing and, on apply, after ARM identity verification but before Graph writes. Preserving B's Fabric/Ontology while adding a separate Work IQ Search service in A requires additional Basic cost approval and separate endpoint/authentication/provisioning paths; **none has been applied**. Simply moving Search to A would also violate the Fabric/Search same-tenant constraint. Re-consent, substituting an issuer tenant ID, adding secrets or switching subjects are not workarounds. See the [Entra federation restrictions](https://learn.microsoft.com/entra/workload-id/workload-identity-federation-config-app-trust-managed-identity).

Once the approved retrieval topology is ready, verify in an interactive terminal with `python3 -m tools.run_track4_demo --interactive`. Acceptance requires **all five sources and `synthesisStatus: succeeded` for every Q1–Q5 scenario**.

## Repository check history

Hash/original-file comparisons and test counts below describe their dated historical revisions. Subsequent removal of the access-control demo changed documents/content; do not treat the current package as byte-identical to upstream. Use [Sources](../SOURCES.en.md) for its current provenance and modifications.

The 2026-12-03 audit corrections preserve original hashes while adding CSV-derived facts and corrected bilingual Word numeric checks. A/B and single-tenant login guidance and the official link were corrected; `verify_fabric --help` now exits before loading configuration or calling services. Old publication receipts neither establish corrected-content success nor trigger automatic resend. These checks are not live-deployment evidence.

After these corrections, both the default Python and virtual environment passed **355 core/additional + 25 wizard tests, 380 total** each. Coverage includes reconciled figures, exports, publication payloads, old-receipt blocking and offline help. Original hashes, dependency consistency, local documentation links and whitespace checks also passed.

All 54 corrected Word files passed OOXML schema checks and were converted to PDF with LibreOffice. Explicit local renderer font discovery resolved missing Korean glyphs. All 54 version notices and body paragraphs matched extracted PDF text; Korean text extraction and representative Korean/English page previews were checked. This is not manual visual inspection of every page or validation in Microsoft Word itself.

### Historical local implementation checks

The CLI wizard changes pass **346 existing + 25 wizard tests, 371 total**, in each local interpreter. Dedicated `wizard/` regressions cover fresh initialization, A/B routing/no A fallback, apply approval/cancellation, shared-workspace creation and no duplicate POST after ambiguous responses, private progress/concurrency locks, changed-configuration review, service-stage resume, and incomplete final verification. Offline plan/status/direct-file entry points, compilation, integrity/links across 36 Markdown files, ignored private outputs and whitespace checks also pass. Service responses are mocked; this work did not change current `.env`, authentication caches or live resources, or deploy through the wizard. Remote CI and full new-environment live acceptance remain unexecuted.

The preceding provider/Work IQ prerequisite changes passed **346 offline tests** in each interpreter, covering isolated A/B/billing caches, registration opt-in/idempotency/bounded waits, and billing-input validation/cancellation/existing-policy/concurrent-change guards. Read-only checks at that time showed A CognitiveServices/Quota and B Quota unregistered, while B Search/CognitiveServices were registered. Work IQ activation/apps were missing and the query user was ready; billing reads returned 403 and remained unverified. Additional live-target confirmation was unavailable, so no registration, activation, consent, or billing writes were performed.

The earlier B-account replacement run added nine regressions: **335 tests passed** in each interpreter. Coverage includes exact previous-value matching, unchanged A/M365 bytes, cancellation/concurrent-change/deployed-target blocking, fresh login, and actual B-tenant subscription selection with safe pagination. The 326-test baseline and previous B service findings below predate replacement; they do not establish the new B account's readiness.

**B replacement subsequently completed** through real browser authentication and the user's terminal subscription/save confirmations. Independent checks verified Fabric access and the selected actual Azure subscription's matching tenant/Enabled state. A/M365 and unrelated configuration bytes, publication state, and old caches were preserved. New B exposes two active FTL64 capacities and one active PP3 capacity, but no capacity-backed shared workspace. The updated setup plan no longer lacks a B subscription; the shared workspace and Work IQ billing/consent prerequisites remain unresolved. No resources, capacity purchases, or consent grants were created.

The hardening pass passed **326 offline regression tests** with both the default Python and isolated virtual environment, covering full SQL contracts, value/verbatim-excerpt grounding, web completion/response IDs, CLI failures, Outlook links, isolated initialization, backup/restore, Team adoption, billing-group creation, and fail-fast setup. Login-first initialization uses mocked CLI responses to check account/subscription selection, token user/tenant matching, cancellation, non-overwrite, and credential-free configuration. Single-tenant regressions cover shared-operator initialization/backup/restore/all-track execution, separate non-admin query identity, Work IQ apps/issuer/federation, billing-policy reuse, source creation, and explicit/omitted same-tenant `tenantId`. Dedicated Fabric coverage checks isolated cache/token/SQL/GQL identities, shared-workspace selection, personal-workspace exclusion, cancellation without saving, relogin/backup context, and Fabric/Search tenant-mismatch rejection. Wrong tenants/query identities and directory roles still block, and existing multi-tenant coverage remains. These tests do not establish live new-account sign-in or service success. `requirements.txt` constrains transitive dependencies through `requirements.lock`; installation, dependency consistency, and actual SDK imports were checked in an isolated virtual environment. PR CI now includes Python 3.10–3.12 offline checks and a separate dependency-install smoke job. Remote CI has not run yet.

**Previous-B history:** split regressions covered B Search/planner caches, subscriptions and roles, no fallback to A for missing B inputs, unchanged A web/answer targets, the M365 user assertion, B federation issuer, separate B apply confirmation, and backup/restore. At that time, private `.env` saved the split opt-in and dedicated B planner targets while preserving unrelated bytes/permissions. The **previous B** had an empty ARM subscription list, so `IQ_SEARCH_SUBSCRIPTION` was left unset. Subsequent account replacement and actual subscription selection resolved that issue. The CLI's `N/A(tenant level account)` is not an Azure subscription.

**Previous-Fabric observation:** the earlier B exposed API/Trial capacity and only a personal workspace; actual Azure subscription access was unresolved then. This is not the replacement B's status. Use the current table above for remaining conditions. Dated service results below also belong to earlier approved environments, not new-environment success or full live acceptance of the strengthened response contract.

The local test suite validates source data integrity, Fabric deployment helpers, and service adapter contracts. These checks do not contact Microsoft services or establish that a demo run succeeded.

```bash
python3 -m tools.run_demo check
python3 -m unittest discover -s tests
python3 -m unittest discover -s wizard/tests
```

All **67 scoped files** matched the pinned upstream revision in [Sources](../SOURCES.en.md) byte-for-byte, with no missing or extra files: 14 Track 1 CSVs (23,009 data rows) and 53 Track 2 content-definition and generated files. The local check also covers the four Korean and English Track 1 notebooks, the original 60-item Track 2 corpus and manifests, the 27 English Word copies, scenario coverage, the `.env.example` schema, and local Markdown links and anchors. English Word copies are outside the publishing scope.

The Fabric, M365 app, M365 targets, M365 publish, Track 4 model, Search, and knowledge-base plans passed without applying changes. The Search and knowledge-base plans used a temporary resource-group override. The M365 consent, new Track 3 model, and Work IQ auth plans reported missing CLI cache, resource group, and admin settings, respectively. Existing M365 and Track 3 resources were reused for verification. A plan is not evidence that new resources can be deployed with the selected permissions, capacity, or billing configuration.

<a name="live-acceptance-gates"></a>

## Acceptance criteria

<a name="post-login-verification"></a>

### Post-login verification on approved resources (2026-11-30 UTC)

`python3 -m tools.run_demo run --apply --m365-sso` checked all four tracks in order without a confirmation prompt or a new permission request. The aggregate result was **`incomplete` (exit code `1`)**. The private report is `outputs/verification/20261130T165343747867Z/verification.json`.

| Track | Result from this run |
| --- | --- |
| 1 · Fabric IQ | **Passed.** Reused the existing items. All 14 original CSVs matched Lakehouse SQL, including duplicates and nulls (23,009 rows, zero mismatches). SQL Q1–Q5 matched the reference values and counts of `60 / 2 / 4 / 2 / 81`; each GraphModel GQL query returned five relationship rows. |
| 2 · Work IQ | **Passed.** Reused publisher SSO and read back 60 samples without republishing (15 SharePoint, 12 OneDrive, 15 Outlook, and 18 Teams threads containing 55 messages). Q1–Q5 matched in SharePoint, OneDrive, and Outlook search and in direct Teams channel reads. The Teams search index was not tested. |
| 3 · Web IQ | **Passed.** All three workshop and five demo scenarios passed the public web search and citation checks on the existing Foundry deployment. Accepted distinct citations: workshop `4 / 2 / 6`, demo `7 / 6 / 9 / 7 / 5`. |
| 4 · Foundry IQ | **Partially verified; track blocked.** Reused the approved Search Basic service and planning model, created and read back the Ontology source and single-source knowledge base, retrieved one native Ontology reference with data rows for Q1, and received a completed inference response from the answer model. Native Work IQ authentication and the five-source Q1–Q5 synthesis did not run. Follow the detailed report reference in `track4.json`. |

The isolated M365 administrator could see no enabled Azure subscription and only one active billing agreement, a legacy MOSP agreement. The Graph spending-policy read returned HTTP `403`, so policy existence was not verified. Work IQ Preview acknowledgement and querying-user and app settings were also absent. Track 4 remains blocked until the approved billing target, user assignment, Preview enablement, and separate consent are in place. This run verified reuse of approved resources and creation of Ontology definitions, not an empty-tenant rebuild.

### Verification after rebuilding `.env` (2026-11-30 UTC)

Setup followed the README starting without a `.env` file. It created a fresh Lakehouse, Ontology, and GraphModel in the approved Fabric workspace and saved their IDs to `.env`. The existing M365 app, publisher consent, published items, and Foundry models were verified and reused. Spark double-rounded the Q4 cancellation rate to `17.14%`; both notebooks now divide the cancellation count by the order count before rounding once to `17.13%`. Track 2's Graph provisioning and publishing clients now use the same verified CA configuration as the other demo requests.

`python3 -m tools.run_demo verify --m365-interactive --include-native-workiq` returned **`incomplete` (exit code `1`)**. The private report is `outputs/verification/20261130T155932943372Z/verification.json`.

| Track | Result from this run |
| --- | --- |
| 1 · Fabric IQ | All 14 original CSVs matched Lakehouse SQL, including duplicates and nulls (23,009 rows, zero mismatches). SQL Q1–Q5 matched the reference values and counts of `60 / 2 / 4 / 2 / 81` rows. The Ontology's 14 Lakehouse bindings and the GraphModel's 14 node types and 18 edge types passed verification. Each GQL scenario returned five relationship rows. |
| 2 · Work IQ | Read-back verified all 60 items without republishing (15 SharePoint, 12 OneDrive, 15 Outlook, and 18 Teams threads containing 55 messages). Q1–Q5 matched in all three Graph indexes and in direct Teams channel reads. The Teams search index was not tested. |
| 3 · Web IQ | All three workshop and five demo scenarios passed the web search and citation checks. Accepted distinct citations: workshop `4 / 4 / 8`, demo `8 / 6 / 9 / 7 / 6`. |
| 4 · Foundry IQ | **Blocked.** Fabric, GraphModel, and answer-model metadata checks passed. The Search and knowledge-base plans were checked against the new Ontology and the `gpt-5.6-sol` planning deployment, but no Search service was created. Work IQ user sign-in and Q1–Q5 did not run. |

At the time, Search Basic approval and [native Work IQ setup](../track4/README.en.md#automatic-search-and-knowledge-base-setup) were outstanding. The later verification above used the approved Search Basic service. Existing publisher-only Graph consent does not meet the native Work IQ requirements.

### Previous verification (2026-11-29 UTC)

`python3 -m tools.run_demo verify --m365-interactive` exercised all four stages and exited `1`. The private aggregate report at `outputs/verification/20261129T154041740775Z/verification.json` preserves the first attempts. The targeted rechecks below are separate evidence and do not change that report's `incomplete` status.

| Track | Verified result |
| --- | --- |
| 1 · Fabric IQ | All 14 Lakehouse SQL tables matched the original CSVs, including duplicate rows and nulls (23,009 rows, zero mismatches). Fixed SQL Q1–Q5 returned `60 / 2 / 4 / 2 / 81` rows with metric values matching the local reference. The existing Ontology binding and 14-node-type, 18-edge-type GraphModel projection passed, and each GQL query returned five relationship rows. The first run lost its SQL connection on Q5; `track1-recheck.json` records the successful full Track 1 recheck with separate metric sessions. Neither the Ontology UI nor every graph row was audited. |
| 2 · Work IQ | Delegated read-back verified all 60 published items: 15 SharePoint files, 12 OneDrive files, 15 Outlook samples in the publisher's inbox, and 18 Teams threads (55 messages across seven shared channels). Q1–Q5 found relevant results in all three tested Graph indexes and in direct channel reads, without failures. Teams Microsoft Search was not tested. This is not native Work IQ retrieval. |
| 3 · Web IQ | All eight public scenarios passed the web search and citation gate across the aggregate run and a targeted recheck. Accepted distinct citations: workshop `3 / 4 / 7`, demo `9 / 8 / 6 / 5 / 7`. Workshop Q2 initially returned two out-of-policy citations and its answer was withheld. After constraining the prompt to the exact official hosts, the Q2 recheck returned four accepted citations and none rejected. The gate was not relaxed. Review the cited material itself before presenting. |
| 4 · Foundry IQ | **Blocked at metadata preflight.** Identity, catalog, Lakehouse, GraphModel, and Foundry deployment checks were `ready`, but `FOUNDRY_IQ_SEARCH_ENDPOINT` was unset and a read-only inventory found no visible Azure AI Search service in the selected subscription. Work IQ preflight and user sign-in did not run. Neither native retrieval path nor any five-source answer was exercised. |

The verification did not provision resources, republish samples, grant consent, or enable Preview. To complete Track 4, follow the [approved Search, Work IQ, and knowledge-base setup](../README.en.md#3-set-up-one-stage-at-a-time), then run `python3 -m tools.run_demo verify --m365-interactive --include-native-workiq` and inspect Q1–Q5 against the [current five-source contract](../track4/contracts.en.md). Historical SQL + Web results below do not satisfy that contract.

### Ordered run review (2026-11-23 UTC)

The 14 original Track 1 files passed the local manifest checks, the Track 2 publisher-only provision and publishing plans validated without writes, and both WebIQ catalogs passed configuration checks. `materialize_graph.py --verify-only` read the existing Ontology and GraphModel definition and executed both GQL smoke queries without a refresh. It reported the graph type and counts above; nine Decimal properties are represented as source strings in the graph only. Eligibility/UI state and every other graph row were not checked by this command.

The historical Track 4 metadata preflight passed with the dedicated login, the previously verified target and a trusted CA bundle; it did not include the new Ontology knowledge base checks. An initial invocation without identity settings was blocked as designed; another without the CA bundle failed TLS verification. The existing-target runner accepts the validated same-account `services.ai.azure.com` endpoint, as the provisioned path already did. Metadata readiness alone does not establish SQL execution, inference, Ontology retrieval, or current citation quality.

A fresh ordered run using `--track3-provisioned-config track3/foundry.provisioned.local.json` passed all three workshop and five demo WebIQ scenarios. Its reports are under `outputs/track3/20261123T150032011814Z-{workshop,demo}/`; human source review is still required. The 53 bundled Track 2 source files were also compared byte-for-byte with the archived source revision with no differences or extra files in those source directories.

The same ordered run subsequently passed all five Track 4 scenarios on the previously provisioned dedicated target using its existing-target path. Fabric returned `60 / 2 / 4 / 2 / 81` rows, each scenario had accepted web evidence and a completed synthesis response, and WorkIQ was skipped. The fresh report is `outputs/track4/20261123T150638052912Z/demo.json`. This rerun did not revalidate Track 2 or prove a native Foundry IQ connector; the earlier Track 2 read-back below remains historical.

### Dedicated Track 4 deployment and demo (2026-11-23 UTC)

`python3 -m tools.run_track4_demo --provision "$AZURE_OPENAI_SUBSCRIPTION"` verified the existing workshop Lakehouse with the selected Azure account before creating a separate, keyless Foundry account in `rg-iq-foundryiq` (East US). ARM confirmed `gpt-6.2-sol` version `2026-11-17` in `Succeeded`, with `GlobalStandard`, 400 capacity units, and no automatic version upgrade. The signed-in user received inference access only at the new account scope. The existing Lakehouse and other deployments were not modified.

The full run exited `0`. The inference smoke test and all five synthesis requests returned completed responses with IDs. Q1–Q5 returned `60 / 2 / 4 / 2 / 81` Fabric rows and `4 / 6 / 6 / 6 / 5` distinct accepted web citations, respectively. Raw JSON and the Markdown report were saved locally under `outputs/track4/20261123T062117571901Z/`. No prior report or Track 2 data was read. These checks establish that the pipeline works, not that every generated interpretation or citation is presentation-ready.

A second invocation with `--scenario Q1` also completed. The deployment ETag, model version, and capacity were unchanged after provisioning was reapplied.

### Dedicated Track 3 deployment (2026-11-23 UTC)

`tools.provision_track3_foundry --apply` created `rg-iq-webiq` and `iq-webiq-a9737323` in `eastus` under the existing Azure subscription, and deployed `gpt-5.6-sol` version `2026-07-09` (`GlobalStandard`). Azure confirmed the account and deployment were `Succeeded`, local key authentication was disabled, and the signed-in user had `Cognitive Services OpenAI User` on the new account. A plain Responses request completed. Briefing requests hit HTTP 429 at the initial allocation of 100 capacity units, so only the new deployment was increased to 400, which is now the provisioner default. The previous `trentkim-foundry-resource` deployment kept its 500 units.

Reapplying at 400 capacity units reused the resources and account-scoped role. Running the briefing with `--provisioned-config track3/foundry.provisioned.local.json --profile all` exited `0`; all eight scenarios returned a response ID, a completed web search, and valid citations. Reports are under `outputs/track3/20261123T014006763222Z-workshop/` (Q1–Q3: 4, 4, 4 distinct citations) and `outputs/track3/20261123T014006763222Z-demo/` (Q1–Q5: 8, 9, 7, 7, 5 distinct citations).

### Track 3 rerun on the shared Foundry account (2026-11-23 UTC)

ARM confirmed the existing subscription was `Enabled` and the approved `gpt-5.6-sol` deployment was `Succeeded`. Plain inference initially returned `401 PermissionDenied`; the selected user only had `Owner`, which has no inference data actions. `Cognitive Services OpenAI User` was assigned at the Foundry account scope. A plain Responses request then completed on the same resource's `services.ai.azure.com` endpoint; the `openai.azure.com` endpoint had still returned 401 at the time of that comparison. The standalone runner now accepts the explicitly configured Foundry endpoint only if its subdomain matches the selected resource.

The first search returned out-of-policy citations in workshop Q2 and Q3, and those answers were withheld. The runner now includes the exact hostname policy in the workshop prompt in addition to the search filter and validator. The citation gate was not relaxed. A subsequent `--profile all` run completed both profiles in one invocation (exit `0`).

| Profile | Distinct accepted citations by scenario | Successful report directory |
| --- | --- | --- |
| Workshop | Q1: 4, Q2: 2, Q3: 6 | `outputs/track3/20261123T003115277099Z-workshop/` |
| Demo | Q1: 6, Q2: 8, Q3: 7, Q4: 7, Q5: 7 | `outputs/track3/20261123T003115277099Z-demo/` |

Every listed scenario returned a response ID and at least one completed Web Search call. A successful citation gate confirms retrieval, not that an incident occurred. For example, the workshop payment-provider run cited official status pages but marked the incident check inconclusive. No cached result was used, and Tracks 2 and 4 were not run.

### Ordered Track 3 and Track 4 run (2026-11-22 UTC)

`python3 -m tools.run_tracks_3_4` reused the selected dedicated Azure CLI login. It ran Track 3 before Track 4, and both returned `blocked` without making model requests. Azure Resource Manager confirmed the selected subscription was `Disabled`, with no enabled subscription in the dedicated profile. Track 4 also received HTTP 401 for the previous demo Lakehouse. The same token could list Fabric workspaces, but that workspace was not among the ones visible to this login. No substitute results or access changes were made. Restore the selected subscription and verify read access to the prepared Lakehouse before rerunning.

### Historical combined run (2026-11-22 UTC)

The former `tools.run_track34_demo` command returned `blocked` (exit `1`) and wrote JSON and Markdown reports under `outputs/track34/`. It has been replaced by the [standalone Track 3 and Track 4 commands](DEMO.en.md#verification-commands). The catalogs passed, but the dedicated login profile was not configured, so the batch did not query the services. A separate Azure Resource Manager read confirmed that the prior Foundry subscription was `Disabled`.

An independent read-only check against the existing Fabric demo Lakehouse used the historical Fabric account, distinct from Track 2. It exposed an unsupported `Connection Timeout` connection-string keyword; the SQL adapter now sets its login timeout through the driver's `timeout` argument. With the [macOS OpenSSL setup](SETUP.en.md#runtime), all five Lakehouse queries returned the expected row counts. This checks Fabric input only; no WebIQ citations or Foundry synthesis were produced. Track 2 was not accessed or modified.

### Track2 publisher-only read-back (2026-11-23 KST)

`python3 -m tools.verify_m365 --interactive` matched the following published samples. The Teams columns count keyword matches in the recorded messages retrieved directly from the configured channels, not results from the Teams search index.

| Scenario | SharePoint | OneDrive | Outlook | Teams threads | Teams messages |
| --- | ---: | ---: | ---: | ---: | ---: |
| Q1 | 9 | 7 | 7 | 6 | 6 |
| Q2 | 9 | 7 | 8 | 4 | 4 |
| Q3 | 6 | 3 | 2 | 1 | 2 |
| Q4 | 6 | 5 | 7 | 5 | 7 |
| Q5 | 6 | 4 | 5 | 3 | 4 |

This run did not recreate the tenant deployment, repost samples, or grant new permissions. The registration, consent, provisioning, and publisher plan commands were checked separately without writes.

## Required tests before presentation

1. Run each Q1-Q5 Fabric query against the real Lakehouse SQL endpoint and compare row counts and measures with the intended definitions.
2. Verify Graph token `aud`, `scp`, tenant and signed-in user, then check each source's search functionality as the configured demo user.
3. Verify Outlook send acceptance and delivery in the publisher's mailbox. Verify SharePoint/OneDrive upload URLs and Teams thread/message IDs. Confirm no write landed outside the configured demo locations.
4. Open citations from Web Search and review retrieval time, source scope, geography, and whether it applies to the question.
5. Run Q1–Q5 with the configured Ontology and Work IQ knowledge bases and inspect activity, reference IDs, passages, Work IQ `citationMetadataStatus` and supplied citation links, signed-in users, and final excerpt citations. Compare SQL metrics and fixed GQL relationships with independent expected results.
6. Confirm valid Work IQ text without structured citation metadata retains `succeeded` and `not-provided`. Missing/expired assertions, unavailable sources, partial responses, empty evidence and missing final excerpt citations still block. Any missing SQL, Ontology, GQL, Work IQ, or web evidence prevents synthesis; stale/local substitutes are not allowed. Test identity mismatch separately for the legacy M365 flow. Access-control features and denial/security-trimming validation are outside the current demo scope.

## Prior environment notes

Previous session notes recorded successful Fabric table loading/query comparison and Graph-token permission/network limitations. They are historical and do not establish current service availability, current content state, or Graph eligibility. The original unsupported-source binding was replaced with direct OneLake bindings, and the Graph API checks above succeeded; the Ontology UI's current eligibility/materialization display has not been independently verified by this review.
