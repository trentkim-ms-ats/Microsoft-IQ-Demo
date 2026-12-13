# Microsoft IQ demo deployment plan

Status: Validated

The previously validated Azure scope is preserved below. The current status
applies to the native Track 4 MCP revision, which must be validated separately.

## User-authorized Fabric query-user Viewer registration (2026-12-09)

This is a separately authorized Fabric workspace membership change, not an
expansion of the previously validated Azure deployment or proof of full-demo
recovery. The existing query user was added as Viewer to the saved existing
demo workspace through the no-input wizard. Verified the pinned token's
tenant/object ID, saved workspace, exact role-creation response and complete
role-list readback. A second apply found Viewer and performed no write.
No Contributor/Admin, SQL ACL, OneLake role, consent, capacity or billing
change was made. Existing stronger direct roles are preserved, not modified.

Implementation: tools/provision_fabric_query_access.py, exposed only as the
explicit `python3 -m wizard.dev fabric-query-access` plan and `--apply`
action. Full setup/original interactive wizard is unchanged. Viewer grants
workspace-wide SQL ReadData, not Spark ReadAll, modification or user
management; item-level sharing is the narrower alternative.
See docs/SETUP.en.md#fabric-query-access for prerequisites and boundaries.

Post-grant query-user workspace/SQL Data Agent/Lakehouse metadata changed
from 403/401/401 to readable. Actual native SQL-only Q1 still returned
400 tool_user_error immediately and about nine minutes after registration.
Ordinary original-five-source Q1 also failed with that error. Thus the
metadata-access blocker is corrected, but its earlier interpretation as the
single established SQL cause is not supported. Propagation, further source
policies/user requirements and server-side delegation remain unisolated.
Both SQL-only trials restored/read back all five sources and deleted their
conversations. Preserve fullDemoVerified=false; do not escalate automatically.

Private proof under outputs/dev-wizard/:
registration 20261209T134224358911Z/fabric-query-access/access.json;
idempotence 20261209T134229148759Z/fabric-query-access/access.json;
metadata 20261209T134232782774Z/track4-internals/diagnostic.json;
SQL retry 20261209T135030074567Z/source-trial/trial.json;
ordinary Q1 20261209T134455668338Z/track4/20261209T134455967535Z/demo.json.
Final no-input regression: 36 passed (20261209T135414523749Z).
Final-code idempotent Viewer readback: 20261209T135414952564Z.
Integrity check passed (20261209T135419572794Z); original .env preservation
digest and all three original interactive wizard source hashes are unchanged.

## User-directed default adoption (2026-12-09)

Subsequent SQL-only caller isolation established the query user's Fabric
source-access blocker: query user 400 tool_user_error, operator CSV with
919/1500 successful attributed orders, query user 400 again. Read-only
metadata comparison found operator access but query-user workspace 403 and
SQL Data Agent/Lakehouse 401, with the same tenant/client/delegated scopes.
This identifies a caller-access boundary, not the exact Fabric share/table
ACL or a private service component. Existing definition preflight uses the
Fabric operator and did not verify query-user SQL access.
Every temporary SQL-only membership change was restored/read back to five
sources and conversations deleted. No permission, default caller, model,
capacity or billing change was applied. Operator rows are diagnostic only;
the original query user still needs authorized published-agent/source access.
Full acceptance remains false. See the latest evidence in docs/VALIDATION.en.md.
An additional operator control on the unchanged five-source KB still returned
400 tool_user_error (f88bc40f-ec39-4ed7-8765-746348963b12), with conversation
cleanup confirmed. Thus SQL access is a confirmed blocker, not proof that
changing those permissions alone restores the complete five-source workflow.

The user explicitly requested making the already-verified `gpt-6.1-sol` /
`iq-demo-track4-native` v4 the final saved target. Changed only
AZURE_OPENAI_MODEL and FOUNDRY_AGENT_VERSION in local .env. Existing deployment,
agent v4, project, native KB/connection, identities and roles are reused.
Original gpt-6.2/v3 remain. No provisioning, permission, capacity or billing
scope is added by this switch.

No-input `python3 -m wizard.dev preflight </dev/null` returned ready using
the new defaults; private proof:
`outputs/dev-wizard/20261209T001559032447Z/preflight/20261209T001559365444Z/demo.json`.
Ordinary rechecks now use `python3 -m wizard.dev track4 </dev/null`, not a
same-model trial, which intentionally rejects the current model.
The ordinary full Q1-Q5 run used saved v4 without overrides and returned all
five final answers with MCP execution and no cleanup errors. Proof:
`outputs/dev-wizard/20261209T001731642354Z/track4/20261209T001731900426Z/demo.json`.
Raw grounding still contains only public Web documents (8/10/13/12/19);
remote execution succeeded but source/metric validation is unverified.
Overall status remains incomplete / exit 1, not a recurrent empty answer.
Final-text recovery is distinct from SQL/internal-source acceptance.
Keep acceptanceEligible=false/fullDemoVerified=false until real metric tables,
internal grounding and all five source executions are verified.

## User-approved same-account GPT 6.1 trial (2026-12-08)

The user explicitly requested trying `gpt-6.1-sol`. This is separate from the
unapproved gpt-5.6 topology proposal below; the older validation proof is not
reused as proof of this added model scope.

- Catalog/readiness checks through `python3 -m wizard.dev track4-models`:
  exact model version `2026-09-29`, Responses and Agents support, East US,
  GlobalStandard quota 1000 with zero usage before deployment.
- Explicit `track4-model-trial --model gpt-6.1-sol --model-version 2026-09-29
  --capacity 400 --apply` created/read back only that deployment and a
  model-only agent revision v4 in existing answer account/project
  `iq-answer-fc3fe86f7f` / `iq-track4`.
- Preserved GlobalStandard/400, Microsoft.DefaultV2, NoAutoUpgrade, existing
  gpt-6.2/v1-v3, project, native KB/connection, identities/roles, Fabric
  capacity and billing policies. No alternate project or tracing connection.
- Account and project model-only controls both return actual `OK`.
- Initial Q1 replaying the original approval returned 400. Conversation
  read-back confirmed v4 already persists the original approval. The client
  now verifies persisted approval identity/arguments and sends only the
  decision; it replays the original request only when a complete read shows
  it absent. Approval enforcement and exact original scenario are retained.
- Actual query-user Q1-Q5 each returned the same agent's final answer and
  confirmed MCP execution/conversation deletion. A second full run through
  the corrected ordinary invoker reused deployment/v4 with no cloud writes.
- **Not demo acceptance:** grounding contains public Web documents, not SQL
  aggregates or verified internal-source execution. Answers explicitly
  decline to provide missing metrics. Keep acceptanceEligible=false and
  fullDemoVerified=false; source/metric verification remains open.
- At this trial's timestamp .env still pinned original gpt-6.2/v3. The user
  subsequently requested explicit adoption on 2026-12-09, recorded above.
  The new deployment/v4 are now used by the ordinary no-input track4 command.
- Private ordinary-invoker proof:
  `outputs/dev-wizard/20261208T173457670695Z/model-trial/trial.json`.
  Full regressions: 589 repository tests (6 skipped), 102 wizard tests;
  `outputs/dev-wizard/20261208T173931843159Z/`.

## Native-source isolation (2026-12-08 17:50–18:26 UTC)

No new resources, roles, instrumentation, capacity or billing changes.
Three wizard-driven, ETag-guarded Q1 comparisons temporarily changed only KB
retrieval instructions, low-to-medium effort, or the SQL source description.
Every definition was restored/read back. All three still returned public Web
grounding without SQL/internal evidence before final agent synthesis.

The actual native MCP contract accepts only query_variants. REST forcing
parameters cannot be inserted, and named KB tools are not currently supported
by the documented Foundry Agent Service integration. Automatic Search-user
delegation is documented but not observed on the wire. The separate Work IQ
assertion remains unverified. A placeholder-only structured-header candidate
v5 could not be verified and was abandoned before sending actual tokens,
following structured-input security guidance. Only that exact unpinned
definition/fingerprint was deleted and its absence/default preservation
confirmed; v1-v4 and .env remain unchanged. No token-based structured-input
execution option is retained.

Existing Search diagnostic settings are empty. Existing answer-account logs
expose outer requests, not source selection/authentication/execution spans.
Provider tracing is needed for 28deafc1-6566-41da-8164-5a4f359d48bb and
039a9dbe-3b98-4b48-ae80-df75b35ef78e. This establishes the failing observable
boundary, not a private component root cause or complete repair. Preserve
acceptanceEligible=false/fullDemoVerified=false. Details and private receipts:
docs/VALIDATION.en.md.

## Proposed existing-model recovery: not approved, validated or applied

The following is historical proposal scope. The additional native-source
diagnosis above does not approve it.

Read-only ARM inventory on 2026-12-08 confirmed that the current answer account
has only `gpt-6.2-sol` (2026-11-17, GlobalStandard, capacity 400). There is no
already-deployed compatible alternate model in that account.

The existing Web IQ / Search planning account `iq-web-fc3fe86f7f` in
`rg-iq-demo-web`, in the same approved subscription and tenant, already hosts
`gpt-5.6-sol`. Its ARM metadata currently has `allowProjectManagement=false`,
no account managed identity, and an empty projects list. It therefore is not
an immediately usable alternate agent project.

A possible recovery would preserve the original answer account/deployment,
project and agent v3 while reusing the existing Web/Search model. It would
require enabling project management/account identity, creating a separate
project/identity and native KB connection, assigning project-scoped Foundry
User and Search-service-scoped Search Index Data Reader, and registering a
separate Prompt Agent. The five-source KB and Fabric items would be reused.
No new model deployment, hosting, capacity or billing policy is proposed;
inference/retrieval usage would still be billable.

This is a **model-selection/topology and authorization-scope change**, not
covered by the validation proof below. An explicit approval was requested,
but the user was unavailable; no approval was obtained. No account patch,
project, identity, connection, role, agent or local target change was applied.
Do not treat the active repair objective or this proposal as approval. Before
applying, obtain approval and validate the exact added scope. Only switch
the Track 4 default after real query-user Q1-Q5 answer verification; retain
source-execution limitations and do not weaken acceptance.

## User-directed native agent error repair (2026-12-08)

The user explicitly requested diagnosis and complete repair of the observed
403 and the quoted JSON-format error. Existing native resources, identities,
subscription and region remain unchanged. No Fabric resume/resize, model
deployment, custom hosting, billing-policy or tenant-consent change.

Actual separate reproductions, saved in session native validation
`errors-before-fix.json`:
- Query-user conversation creation: HTTP 403, missing
  `Microsoft.CognitiveServices/accounts/AIServices/agents/write`.
  Foundry Agent Consumer grants endpoint interaction, not
  the project Responses/conversation authoring API used here.
- Existing v1, plain Q1, authorized operator, no approved retrieval:
  HTTP 400 invalid_request_error, JSON mode requires `json` in input.
  Agent instructions mentioning JSON do not satisfy this service check.
- Parent Resource Health query returned unsupported/conflicting AuthError;
  platform availability is unestablished, not inferred from provisioning.

Repair scope:
1. Replace native agent legacy `json_object` with ordinary `text` mode plus
   the unchanged JSON instructions and strict client-side `{scenarioId, answer}`
   validation, so plain Q1-Q5 and approval continuations need no artificial
   `json` suffix or changed retrieval query. The attempted strict `json_schema`
   revision was actually rejected at inference by the fixed existing model.
2. Use documented built-in Foundry User for the pinned query user only at
   the existing project. No parent-account/subscription role is granted.
   The existing Consumer assignment is preserved; no permission deletion.
3. Test the exact format/approval flow and provisioner role scope, validate
   Bicep, then create/read-back a new immutable agent version and explicitly
   update the local version pin. Preserve v1 and refuse unrelated drift.
4. Re-run Q1 as the non-admin query user; save native output and any independent
   Fabric/Work IQ failures without fabricating source success.

- [x] Focused code and documentation corrections
- [x] Revised infrastructure validation completed
  - [x] Core Validation: isolated CLI/auth, Bicep compile, ARM validate, what-if
  - [x] Docker / Node runtime: not applicable (Python CLI and managed Prompt Agent)
  - [x] Azure Policy Validation at the unchanged approved subscription
- [x] Project-scoped user role read back and corrected agent v3 pinned
- [x] Actual plain-Q1 request and native MCP approval/execution verified
- [ ] Final answer: blocked by empty project-route model output; not accepted as success

Runtime correction after actual v2 deployment:
- The query-user project role was applied/read back; conversations now return
  HTTP 200, establishing the 403 repair as that user.
- Agent v2 with strict schema was created/read back/pinned, but real plain Q1
  returned HTTP 400: `text.format` of type `json_schema` is not supported
  with model version `gpt-6.2-sol-2026-11-17`.
- Preserve v1 and v2; use a new version with supported ordinary text mode.
  Keep the exact existing instructions, tools and model. The CLI continues to
  reject invalid JSON, additional fields, wrong scenario and non-string/empty
  answers; this is explicitly not a server-enforced schema.
- The upgrade guard accepts only the two exact reviewed legacy formats with
  otherwise unchanged definitions. No inference-time override or model change.
- Receipts: `error-fix-deployment.json`, `error-fix-q1-live.json`,
  `error-fix-q1-raw-diagnostic.json`; no retrieval was approved in these attempts.
- v3 text mode now returns a real native `mcp_approval_request` for exact plain
  Q1. Continuing with only `previous_response_id` after a conversation-backed
  initial response returned HTTP 400: approval requests "weren't passed as input".
  Correct the native continuation to the same conversation, without a previous
  response ID, as in the current official Prompt Agent MCP sample. Preserve the
  exact approved request ID, query and agent/version; adapter flow is unchanged.
  Focused rerun: 36 passed. Receipt:
  `compatible-format-continuation-diagnostic.json`.
- Same-conversation decision alone also failed: actual conversation-item
  read-back contained the user message/tool list but omitted the pending
  approval. Re-sending only the validated original pending request fields
  alongside its matching approval fixes this. No extra tool, changed question,
  local retrieval or synthesized source output is introduced.

### Actual deployment and remaining runtime blocker (2026-12-08 05:35 UTC)

- Guarded upgrade created/read back active v3, pinned `.env` from 2 to 3;
  v1/v2 preserved. `compatible-format-deployment.json` records actual result.
  Query user Foundry User is read back only at the existing project; project
  Search reader remains at the existing Search service. No account/project/
  connection replacement, Fabric capacity or model/billing-policy change.
- Uninstrumented production logic as the real non-admin query user completed
  conversation creation, exact Q1 approval, native MCP tool execution and
  confirmed deletion without HTTP errors. The MCP returned public Web
  documents, not proof of five-source coverage/metrics. Model response then
  contained no answer text, so the client correctly failed instead of passing.
  Complete private raw receipt: `final-production-q1-live.json`.
- Standard CLI metadata preflight is ready:
  `outputs/track4/20261208T053300796054Z/demo.json`.
  Standard Q1 still fails only on missing final answer text:
  `outputs/track4/20261208T053452935726Z/demo.json`.
- Independent model-only project calls as operator and query user both return
  completed / 0 tokens / no answer. Same existing deployment through the
  account Responses and Chat Completions APIs returns OK, with real token
  usage. This isolates an existing-model/project-route compatibility symptom,
  not the repaired query-user 403. Underlying service internals are unknown.
  Receipts: `model-text-diagnostic.json`, `project-operator-model-diagnostic.json`,
  `account-model-diagnostic.json`, `project-model-routing.json`.
- The symptom matches a public report:
  https://learn.microsoft.com/en-in/answers/questions/6082523/gpt-6-2-sol-foundry-project-responses-endpoint-ref
  No unsupported model-capability override, new model, alternate synthesis
  endpoint or local retrieval fallback is used. Recovery needs service/model
  compatibility restoration or separately approved model/topology change.
- Latest ARM capacity read-back is F4 / Active, unlike the earlier Paused
  observation. This session did not resume or resize it. Source execution,
  all Q1-Q5 answers and secure Work IQ assertion forwarding remain unverified.
- Final offline run after the approval fix: 553 repository + 80 wizard tests,
  integrity and diff checks passed. Receipts:
  `final-error-fix-tests.txt`, `final-error-fix-wizard-tests.txt`,
  `final-error-fix-integrity.json`. Generated `infra/main.json` removed.

### Non-deploying recovery experiments (2026-12-08 10:03-10:13 UTC)

- No Azure configuration writes, new agent versions, model deployments, role
  changes, new credentials, capacity changes or `.env` changes. Existing v3
  and the production CLI path remain unchanged; validation status above is
  not advanced by these runtime experiments.
- Fresh/minimal and structured input, default service tier, larger output
  budget, stored/GET and background/polling responses did not restore answers.
  Correct versioned `/openai/responses?api-version=2025-11-15-preview` also
  returned no text. Adding an API-version query to `/openai/v1` was rejected.
- Existing GET agent confirms a live agent-specific stable endpoint, with no
  separate publish operation required. Header `x-agent-version-override: 3`
  verified v3 on actual returned approvals and final native MCP execution.
  Project conversation IDs do not work in the agent-isolated endpoint;
  creating a fresh conversation beneath that endpoint does work.
- Actual query-user Q1 at the stable endpoint completed native MCP, returning
  public Web grounding but no final message/text delta. SSE reported input
  1431 + output 327 (reasoning 128), total 1758; final output contained only
  `mcp_call` and `reasoning`. Request: cdff0c3e-b6e3-457d-8c91-e7a67c580e86.
  Thus stable routing/streaming/state reset are not verified fixes.
- Existing policy-configured AzureDiagnostics was read within the resource
  and a two-hour window. Its matching create_response record reports 200 and
  zero usage, differing from SSE; no inner engine/tool trace is exposed.
  Resource Health returned 409 AuthError, not proof of platform availability.
- Connected-model routing to the same deployment was researched, not
  provisioned: official limitations exclude Foundry IQ, and upstream Responses
  examples require a separate preview/flight. No unsupported override or
  credential-bearing gateway was introduced.
- Private receipts: session `track4-native-validation/recovery-20261208/`.
  Diagnostic stored responses/conversations confirmed deleted. Final answer,
  five-source execution, Q1-Q5 and Work IQ assertion forwarding remain
  unverified. Provider tracing or a separately reviewed compatible-model
  change remains necessary; no unverified workaround was installed.

### Section 7: Error-repair validation proof

Model-compatible revision revalidated 2026-12-08 at 05:21 UTC:
- The same official AZCLI core helper returned OVERALL PASS again, including
  actual ARM validation/what-if; Bicep, policies, target and role scopes unchanged.
- Full offline rerun: 553 repository + 80 wizard tests passed; integrity and
  diff checks passed. Added rejection of fenced/extra-field/non-string answers
  and a guarded upgrade from the exact failed strict-schema revision.
- Receipts: `compatible-format-core-validation.txt`,
  `compatible-format-tests.txt`, `compatible-format-wizard-tests.txt`,
  `compatible-format-integrity.json`.

Actual checks completed 2026-12-08, recorded at 05:15 UTC:
- Official AZCLI `validate-deployment.sh --scope group --resource-group
  rg-iq-demo-answer --subscription 81198031-584b-4f8a-939e-3b61e4f4812f
  --template infra/main.bicep --parameters <session>/main.parameters.json`
  returned OVERALL PASS for CLI, auth, compilation, ARM validation and what-if.
- Exact JSON what-if: 0 resource Deletes; account/project/connection Modify
  entries omit server metadata; two project role Creates have different
  template naming from existing CLI grants. The helper's 13 Delete count
  counts property deltas, not resource deletions. The full template WILL NOT
  be deployed: the approved upgrade only ensures the query-user role and
  creates/reads the agent revision. No account/project/connection PUT occurs.
- Search reader what-if expression is Unsupported; actual live read-back
  confirms project principal `5a3b2c99-dc49-4e78-812a-75e6361f5014` has Search
  Index Data Reader at the exact existing Search service. Static review
  confirms query/operator Foundry User is scoped only to the project and
  Search reader only to the Search service.
- Four inherited policy initiatives were read again with no parameter
  overrides: SQL VM/Arc, relational DB protection, DataProtectionSecurityCenter,
  SecurityCenterBuiltIn. The fresh actual ARM validation returned no policy
  denial. No policy assignment is changed.
- `python -m unittest discover -s tests -q`: 552 passed;
  `python -m unittest discover -s wizard/tests -q`: 80 passed.
  `python3 -m tools.run_demo check` and `git diff --check` passed.
  Node/Docker runtime checks are not applicable: Python CLI plus ordinary
  managed Prompt Agent; no app/runtime/container provisioning.
- Receipts: session `track4-native-validation/error-fix-core-validation.txt`,
  `error-fix-what-if.json`, `error-fix-tests.txt`, `error-fix-wizard-tests.txt`
  and `error-fix-integrity.json`.

## Track 4 native KB MCP revision

The user requested direct native KB MCP instead of the custom adapter, retaining
the approved existing answer account, project creation and minimum permissions.
MODIFY / AZCLI; no App Service, new OAuth app, user-assigned identity, hosting
plan, capacity/model change, or billing-policy write.

Flow: CLI -> pinned ordinary Foundry Prompt Agent -> native five-source KB MCP
-> attached sources -> same agent's answer -> CLI checks and saved report.
The CLI only submits/approves the exact scenario query; it never retrieves data.

Enable project management/system identity on the existing answer account only
if required; create/reuse its `iq-track4` project with system identity. Grant
that identity Search Index Data Reader at the existing Search service, and the
pinned query user initially received Foundry Agent Consumer at the project
(superseded by the error-repair scope above). Add a
project-only Foundry User grant for the approved operator's agent authoring
(ARM Owner alone did not permit `agents/read`).
Create/reuse a
`ProjectManagedIdentity` / `RemoteTool` connection with Search audience,
Azure metadata and the exact `/knowledgebases/<five-source-kb>/mcp` URL.
The connection stays project-local (`isSharedToAll=false`), matching live
project-scoped ARM read-back; no cross-project sharing is required or enabled.

Native `tools/list` was read successfully using the official MCP SDK without
retrieval. Input is exactly one complete `query_variants` question, <=400
characters; output schema is absent. Existing three-source metadata is not
proof that a new five-source KB or agent exists.

Agent Service's automatic user Search source token is documented. Work IQ
requires a separate customer-app user assertion header; automatic forwarding
is not established. Do not inject tokens into structured inputs, model
messages, saved reports or shared project connection credentials. Verify live
support without claiming all-source success, and preserve explicit failures.

Native grounding is not the adapter's evidence envelope. Remote execution and
strict five-source/metric acceptance are reported separately. Absent execution
records remain unverified, not a Work IQ failure. Membership does not prove
every source ran; native arguments cannot force per-source retrieval options.

- [x] Native code, focused regression and documentation complete
- [x] All infrastructure validation checks pass for the native revision
  - [x] Core Validation (isolated CLI/auth, Bicep build, ARM validate, what-if)
  - [x] Docker Build / Node runtime: N/A; local Python CLI, managed Prompt Agent
  - [x] Azure Policy Validation for inherited policies on the approved subscription
- [x] Reduced project/identity/role/connection preflight validated
- [x] azure-validate workflow complete for this revision
- [x] Agent/source bindings registered and read back
- [x] Actual Q1 attempt saved without fabricated evidence
- [ ] Q1-Q5 execution: blocked by current Fabric capacity Paused state

The custom adapter history below is superseded, not a native deployment blocker.

Validation uses `infra/main.bicep` with a nonsecret current-account parameter
snapshot and `infra/track4-search-reader.bicep`. This mirrors the final state;
actual approved execution remains the guarded Python provisioner, whose parent
account change is a surgical PATCH, not an account/template replacement.
Target remains model/Search subscription `81198031-584b-4f8a-939e-3b61e4f4812f`,
existing answer group/account in East US; existing Search group/service is reused.
The actual account read confirmed AIServices/S0, project management false,
no identity, local auth disabled and public networking enabled. Project list
is still empty; Foundry Agent Consumer role exists.

### Section 7: Native revision validation proof

- Validation completed 2026-12-07; final checks at 04:37:33 UTC: 547 repository
  tests + 80 wizard tests, 627 total, integrity and diff checks passed.
- Isolated operator CLI cache, exact previously approved subscription and
  answer group. The official AZCLI `validate-deployment.sh` returned
  `OVERALL: PASS`: CLI, authentication, Bicep compile, actual ARM validate
  and what-if passed. No deployment occurred during these commands.
- Exact JSON what-if: one account Modify (only `allowProjectManagement`
  false -> true and new SystemAssigned identity), three Creates (project,
  native connection, consumer role), no Deletes. Search reader role is
  Unsupported in what-if because its new project principalId is not yet
  resolvable; static scope/role/principal review passed, and live assignment
  read-back is required. The helper's text counts include property deltas,
  not just resources. No model, capacity, Search SKU or billing change.
- The native auth enum is documented and ARM validation accepted it; published
  Bicep types lag. Only that BCP036 property warning is explicitly suppressed;
  subsequent actual build passed without warning. No `any()` cast or fake auth.
- Four inherited built-in initiatives read: SQL VM/Arc protection, relational
  DB threat protection, SQL Defender and Microsoft cloud security benchmark.
  No assignment parameter overrides were present; benchmark default effects
  were Audit/AuditIfNotExists/Disabled, not Deny. ARM policy validation passed.
- Static roles: project system identity -> existing Search service reader
  `1407120a-92aa-4202-b7e9-c0e197c71c8f`; pinned query user -> project consumer
  `eed3b665-ab3a-47b6-8f48-c9382fb1dad6`. No subscription/workspace admin grants.
- Live authoring correction: operator ARM Owner lacked Foundry `agents/read`
  (403 UserError/ForbiddenError). Dedicated Agent Developer role is unavailable;
  Foundry User `53ca6127-db72-4b80-b1b0-d745d6d5456d` is applied only at the
  project, never to the query user or parent account.
- Native Q1-Q5 exact argument/output/missing-trace/no-local-retrieval tests,
  adapter compatibility and provisioner conflict/idempotence tests passed.
  Full repository 546 + wizard 80 passed before one additional
  connection-readback regression; final affected selectors passed 74.
  Existing `run_demo check` passed. Final full rerun is recorded separately.
- Raw proof is in session `files/track4-native-validation/`: core validation,
  exact what-if JSON, compiled template, test log and integrity output.
- This validates provisioning and implementation, not live source success.
  Work IQ assertion forwarding and strict source/metric evidence remain
  unverified and are not fabricated or bypassed.

### Native deployment and current blocker (2026-12-08)

- Live project `iq-track4` is Succeeded in East US; project system principal
  `5a3b2c99-dc49-4e78-812a-75e6361f5014` is distinct from its parent account.
  Search reader, query-user consumer and operator author roles were read back
  at their exact service/project scopes.
- Native credential-free project-local connection and active Prompt Agent
  `iq-demo-track4-native` version `1` match the reviewed definition. Existing
  model `gpt-6.2-sol` is reused. No additional agent version was needed.
- Five-source KB read-back persisted in session native validation proof.
  SQL Data Agent: `8dd948a4-1ee4-4910-a9ce-dc242222aafb`;
  Graph Data Agent: `434b68a1-5bdc-4227-9919-98cbea17f684`.
  This is source membership evidence, not execution evidence.
- Live compatibility fixes: assignee object-ID lookup avoids Graph replication
  for new managed identities; project connection sharing is false; Fabric source
  folder normalization preserves paired source/content checks; empty version
  lists permit initial creation; exact `tool_names` filter read-back is supported.
- Latest Q1 preflight: `outputs/track4/20261208T045421575070Z/demo.json`.
  Agent verified; Fabric metadata returned 404 CapacityNotActive. No question
  was submitted, no retrieval executed and Q1-Q5 acceptance is not claimed.
- Current ARM capacity read: existing `iqfabricf85e681685`, F4, Paused,
  provisioning Succeeded. This differs from earlier F2/Active snapshots.
  Native setup did not change/resume/resize it or alter billing policy.
  Do not undo another actor's capacity state.
- Work IQ separate assertion forwarding and independent source/metric
  verification remain unresolved. No tokens were injected into prompts,
  structured inputs, shared credentials or saved reports.

## Track 4 server-side retrieval revision - planning

Status for this revision: Blocked at ARM preflight; offline implementation prepared.

The user approved the remote MCP adapter and necessary project, server hosting
and minimum delegated-authentication configuration on 2026-12-07. Evidence or
execution records unavailable from a service must be marked unverified rather
than fabricated. Actual deployment remains gated by validation of this scope.

- Requested flow: CLI submits Q1-Q5 to a registered Foundry agent; the agent
  executes its KB tool remotely, answers, and returns evidence and execution
  records for CLI validation. No client-side KB retrieval fallback.
- Existing answer-account project listing returned an empty `value` on
  2026-12-07. No project was created or selected.
- The native KB MCP tool schema was read without retrieving evidence. Its
  only argument is `query_variants` (one string, maximum 400 characters).
  The documented native MCP result is grounding text, not the Retrieve
  API's separate `activity` and `references` envelope. Do not fabricate those
  records or retrieve them separately on the CLI.
- Selected topology: a registered Prompt Agent using a server-hosted, authenticated
  MCP adapter. The adapter calls the same five-source KB Retrieve API and
  returns checked evidence plus the actual source activity. This is a remote
  tool adapter, not a local CLI callback or five direct source tools.
- Authenticate users through supported Entra/OAuth connections. Never put
  user tokens into structured inputs or static shared project credentials.
  The adapter needs an explicitly approved identity/delegation configuration
  for Fabric and Work IQ, which use different source authorization tokens.
- Preserve existing F2, Basic Search, models, three-source diagnostic KB,
  saved identities and publication/billing settings. New hosting, project
  creation and minimum delegated grants are approved for this revision.
- Recipe: MODIFY / AZCLI, guarded `tools.provision_track4_remote` plus the
  existing Data Agent/KB/agent provisioner. No azd template initialization,
  additional model deployment, capacity upgrade or billing-policy change.
- Exact new hosting: East US in the existing model/Search subscription;
  `rg-iq-demo-track4-fc3fe86f7f`, Linux B1 plan
  `iq-track4-plan-fc3fe86f7f`, Python 3.14 app `iq-track4-fc3fe86f7f`,
  user-assigned managed identity `track4-mcp`. HTTPS-only, TLS 1.2,
  Always On, health `/health`, authenticated Streamable HTTP `/mcp`.
- Foundry: enable project management/system identity if needed on the existing
  answer account, create `iq-track4` under it, preserve its model deployment.
  Register new MCP-only agent `iq-demo-track4-server`, version-pinned.
- Delegation: own-audience API app and separate OAuth client, single tenant;
  adapter app trusts only its managed identity via federated credential.
  Source scopes: Search user_impersonation and existing Work IQ access_as_user.
  Consent grants are Principal-only for the pinned query user, never tenant-wide.
  The existing Work IQ public client is not changed.
- OAuth connection uses documented raw ARM OAuth2 fields and a public client's
  clientId without a secret, per official custom OAuth guidance. Service support,
  redirect read-back and first-use user consent remain live deployment checks.
  No credential is placed in structured inputs or model messages.
- Roles: managed identity Search Index Data Reader at existing Search;
  query user Foundry Agent Consumer at the new project. Verify the query user's
  existing Fabric artifact/Data Agent access; do not grant workspace admin.
- Pre-deployment prerequisite resolved: Microsoft.Web was registered and
  read back as Registered (nonbillable). The repeated regional quota check
  displayed B1 limit 10, usage 0. Actual ARM validation contradicted it with
  effective limit 0, usage 0, required 1. The displayed quota is not authority
  to deploy. The operator
  has subscription Owner/User Access Administrator and the required existing
  delegated Graph permissions. No new administrator consent is needed for
  provisioning authentication. The non-admin Foundry tenant token is usable.
- Selected Linux B1 retail rate: USD 0.017/hour, about USD 12.41 per 730-hour
  month, excluding existing model/Search/Fabric and usage-based source costs.
  Pricing was read from Azure Retail Prices on 2026-12-07.
- Validation: adapter transport/JWT/OBO tests, Q1-Q5 remote-agent tests proving
  absence of local retrieval, source parsers, provisioner idempotence/package
  guards, dependency resolution, full offline demo/wizard tests and integrity
  check. Packaging excludes .env, caches, local tenant config and reports.
- Gates: approve the changed topology, implement and test it, run
  azure-validate for the new scope, then azure-deploy and live Q1-Q5.

- [ ] All validation checks pass for Track 4 remote MCP scope
  - [ ] Core Validation: isolated CLI/auth, real Bicep build, ARM validate
    and what-if representing the actual new hosting/project/minimum roles.
  - [x] Docker Build / Node runtime: N/A; source ZIP on supported Linux
    Python 3.14, independently returned by App Service runtime listing.
  - [ ] Azure Policy Validation: review current inherited policy definitions.
- [ ] Build/package import and full offline test verification.
- [ ] Static review of minimum identity roles and delegated scopes.
- [ ] Record Section 7 proof and complete the validation workflow.

### Section 7: Current Track 4 validation proof

- Isolated runtime checks pass: 536 repository tests and 80 wizard tests,
  dependency consistency, full demo integrity and diff whitespace checks.
  The actual extracted source ZIP imports the adapter and loads Q1-Q5
  contracts. Its missing transitive Track 1 modules were fixed before any
  deployment. Exact hosted settings are separately checked without CLI caches.
- Native shared validation helper: CLI/authentication and real Bicep
  compilation pass. ARM validation and what-if fail with
  `InternalSubscriptionIsOverQuotaForSku`, B1 actual limit 0, required 1.
  Same-target East US 2 B1 and East US F1 alternatives fail with limit 0.
  No alternative was selected or deployed.
- `az quota show` reports B1 10; the free minimum increment request (10 to
  11 to trigger regional allocation) fails `QuotaNotAvailableForResource`.
  No quota increase, paid capacity or resource creation was confirmed.
  The effective App Service limit needs approval/support before retry.
- Azure MCP server `azure` policy retrieval cannot authenticate: its shared
  CLI grant was revoked (`AADSTS50173`), azd refresh expired (`AADSTS700082`).
  Shared caches were not reset. The separate approved CLI still reads current
  inherited assignments, but final policy review is not marked complete.
- Static identity scopes remain Search Index Data Reader for the adapter
  managed identity at existing Search and Foundry Agent Consumer for the
  pinned query user at the new project. Graph source consent is Principal-only.
  Live readback of these new grants is not claimed.
- Read-only state confirmation after preflight failures: new hosting group
  absent, answer account project listing still empty. No new OAuth app,
  project, agent, role, paid hosting or live Q1-Q5 execution was performed.
  Only necessary nonbillable Microsoft.Web registration was completed.
- The workflow remains at `RunValidation`; it is not complete and the plan
  is not Validated. Do not invoke deployment with this failing scope.

References:
https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-retrieve#review-the-mcp-response
https://learn.microsoft.com/azure/foundry/agents/how-to/structured-inputs
https://learn.microsoft.com/azure/foundry/agents/how-to/mcp-authentication

## Remaining wizard scope — approved configured targets

Fabric recovery below is deployed and independently verified. Re-review the
saved wizard configuration because its old failure receipt references the
previous target. Preserve all identities, publications and the new binding.

Before approving the remaining setup execution, establish the actual state
and exact requests for the unchanged model/Search targets in subscription
`81198031-584b-4f8a-939e-3b61e4f4812f`. Keep the existing imperative deployment
path; do not introduce azd, dummy resources or alternate accounts.

- [x] Re-review saved settings and confirm usable pinned application sessions.
- [x] Inspect actual remaining model/Search requests and current resources.
- [x] Finalize the bounded plan for any remaining Azure writes.
- [x] Complete azure-validate for that scope before deployment approval.
- [ ] Resume remaining setup and native live acceptance, or report an actual
  authentication prerequisite that requires the absent user's interaction.

This is continuation of the user's explicit request to complete the existing
wizard with its current settings, not a new topology or paid-service choice.
The confirmation form was unavailable; no new approval response is claimed.
The previously requested F2/Basic design and unchanged saved targets remain
the authority for execution. Do not approve the final wizard deployment until
the validation workflow below completes.

- Mode/recipe: existing Python CLI application, MODIFY / AZCLI. Keep the
  guarded Python provisioners authoritative. No azd application, container,
  Node application, hosted agent or new Foundry project is introduced.
- New Azure core resources: the dedicated `rg-iq-demo-search-a` group if
  missing, and `iq-search-f85e681685`, East US, Basic, one replica/partition,
  system-assigned identity, local keys disabled, existing ownership tag.
- New required role semantics: pinned administrator's Search Service
  Contributor and Search Index Data Reader at the new Search resource;
  new Search managed identity's Cognitive Services OpenAI User at the
  existing planner account. No broader roles or unrelated IAM changes.
- Existing model deployments independently verified: `gpt-5.6-sol`
  `2026-07-09`, GlobalStandard/400 in `iq-web-fc3fe86f7f`, and
  `gpt-6.2-sol` `2026-11-17`, GlobalStandard/400 in `iq-answer-fc3fe86f7f`.
  Existing account configuration, deployment state, exact version/capacity,
  Track 3 RAI policy and account-scoped user inference roles match.
  No additional model deployment quota or new account is required.
- Azure context: unchanged model/Search subscription
  `ME-M365CPI94840726-hyungilkim-3`
  (`81198031-584b-4f8a-939e-3b61e4f4812f`), East US, pinned tenant/user.
  Do not transfer these targets to the new Fabric subscription.
- Quota: the required isolated `check-quota.sh Microsoft.Search eastus`
  returned no applicable records, not unlimited capacity. Scoped Resource
  Graph found zero existing Basic services in East US; planned total is 1
  against the documented default regional limit 16. Regional allocation is
  still an actual provisioning check, not guaranteed by this count.
  Source: https://learn.microsoft.com/en-us/azure/search/search-limits-quotas-capacity
- Existing Work IQ policy: the live review exactly matches the previously
  approved SHA-256 snapshot. Its actual existing billing instrument is in
  subscription `866dc98c-5f34-40e7-a41c-f7d2bf7947e6`; unused managed-billing
  defaults in the model subscription are not that policy's billing target.
  Keep existing-effective read-only reuse; no policy/group/billing write.
- Provisioning app sessions were reused; no interactive sign-in or default
  credential-cache reset occurred. Missing Foundry validation tooling was
  installed only under the isolated demo tool/config directories, leaving
  the shared azd 1.16.0 installation unchanged.
- Validation templates remain session-only representations of the real
  Search resource and role semantics. Native Azure CLI chooses role
  assignment UUIDs at execution, so hypothetical Bicep role UUIDs are not
  claimed as literal native receipts. They have the same recipient, scope,
  principal type and role. No placeholder principal or dummy resource.
- Functional acceptance remains the existing native four-track/Q1-Q5
  pipeline, including SQL, Ontology, GQL, Work IQ and Web evidence. No
  partial-success shortcut or separate-search fallback is allowed.

Preparation complete: real parameterized Search/IAM validation templates
are in the session's `files/search-validation` directory. They use the exact
native Search creation properties and the minimum declared role semantics.
Pinned application sessions, both existing models and their inference roles
have been functionally read/verified; no application code changed in this
preparation. Node/Docker/hosted-agent/SQL-server provisioning checks are N/A.
This status does not assert that Search or the full live demo is deployed.

- [x] All validation checks pass for remaining Search scope
  - [x] Core Validation: isolated CLI/auth, real Bicep build, ARM validate,
    and what-if at the exact unchanged subscription/region.
  - [x] Docker Build / Node runtime: N/A; no container or Node application.
  - [x] Azure Policy Validation: effective inherited assignments and rules.
- [x] Verify Python build and static minimum role declarations.
- [x] Record current Section 7 proof and complete azure-validate.

## 7. Validation Proof — remaining Search scope

Recorded at `2026-12-05T14:46:05Z`. This applies to the exact new Basic Search
request and its three minimum role semantics, not full demo acceptance.

- Ran the shared `validate-deployment.sh` using the isolated administrator
  CLI, `--scope sub`, `--location eastus`, subscription
  `81198031-584b-4f8a-939e-3b61e4f4812f`, and the real session
  `search-validation/main.bicep` plus `main.parameters.json`.
  CLI/authentication, Bicep compilation, ARM validation and what-if passed.
  Preview: Create 5, Modify 0, Delete 0, including validation modules.
  No Bicep deployment was performed; native guarded Python remains the
  execution path. Dynamic identity role UUIDs are not literal native receipts.
- Ran `python3 -m compileall -q tools wizard track1`; exit 0.
  Docker, Node, container image and hosted-agent checks are not applicable.
- Azure MCP `azure` policy retrieval returned 401: the separate default CLI
  grant is revoked (`AADSTS50173`), azd refresh is expired (`AADSTS700082`),
  and the macOS broker could not run interactively on its thread.
  No shared login/logout or cache reset was performed. Instead the verified
  private CLI fetched current subscription-three assignments with
  `policyAssignments?api-version=2022-06-01&$filter=atScope()`: 11 assignments,
  no continuation page, including inherited management-group policies.
  Their current definitions and underlying deny definitions are preserved
  privately in session `search-validation/policies.json`.
- Applicable deny review found no rule denying this Search/role/group
  request. Classic resource restrictions do not match modern Search;
  VM/AKS/SQL/Key Vault/provisioned-model restrictions target other types.
  West Europe is denied, but the unchanged target is East US. The write-MFA
  default remains Audit; actual authentication challenges must still be
  honored. Security Center's initiative has no default Deny overrides.
  No policy/exemption changes or bypass tags were introduced.
- Static role verification: `service.bicep` grants the pinned administrator
  Search Service Contributor for knowledge configuration and Search Index
  Data Reader for retrieval at the Search service only. `planner-access.bicep`
  grants the actual new Search system identity Cognitive Services OpenAI
  User at the existing planner account only. The principal is dynamically
  derived from the new service; there is no fake identity or broad grant.
  These match `tools/provision_foundry_iq.py` operations. Existing user
  inference roles were independently checked before validation.
- Dedicated Search group check returned `ResourceGroupNotFound`, consistent
  with the approved new-group request. Native provisioning must conditionally
  create it and the absent service, then reconcile that same target on retry.
  Actual allocation, role propagation, endpoint and KB acceptance remain
  post-deployment requirements; a successful preview does not prove them.

## 8. Deployment Proof — completed Search and document reconciliation

The same-target wizard resume in
`wizard/.state/setup-22633ad6cdfb403e899d1e670474417e/setup.json`
completed Fabric, reused M365 targets/publications, verified the two existing
models and successfully provisioned the approved Search service.

- Actual Search: `iq-search-f85e681685`, East US, Basic, one replica/partition,
  local auth disabled, exact ownership tag and native endpoint
  https://iq-search-f85e681685.search.windows.net.
- Actual system identity: `17deaf44-6734-407f-b443-e7eaf9887a8e`, pinned tenant.
  Native service provisioning succeeded; endpoint and principal are persisted.
- Live role lists confirmed the administrator's Search Service Contributor
  and Search Index Data Reader at the Search service, and the new system
  identity's Cognitive Services OpenAI User at the planner account. All three
  assignments have the exact expected principal/scope and no condition.
- Native Fabric bindings are persisted: Lakehouse
  `6de6c8f2-ddea-42ca-a73e-9599b608f798`, Ontology
  `6679d6ad-e9c6-4e86-8fca-5dce22582926`, GraphModel
  `072eac87-288c-4bf4-a583-5a63a0c8bc46`, in the verified new workspace.
- `workiq-user` correctly blocked before sharing because old remote document
  labels differed from the user's reviewed removal of access-control text.
  No body comparison was weakened. All 27 existing SharePoint/OneDrive files
  were compared against their exact archive-derived corrected baseline first.
  Only then the approved current source bodies were written with `If-Match`
  concurrency guards to those same file IDs, and all 27 bodies were reread
  and verified. No receipt reset, new files, ACL changes or mail/Teams resend.
  Private evidence: session `files/workshop-label-reconciliation.json`.

The next genuine resume
`wizard/.state/setup-2aebbdc81b754d5b8c859fd91c928258/setup.json`
completed `workiq-user` and read-only existing-policy billing verification.
Search temporarily returned `provisioning` after its earlier successful
creation, with all target fields unchanged. Read-only waiting confirmed
`succeeded` / `running` at `2026-12-05T15:54:17Z`; no resource write was used.
Resource Health returned HTTP 409 `AuthError`, so platform availability remains
unestablished; provisioning success is not substituted for Resource Health.

Resume `wizard/.state/setup-b254ab9bca674751b5a41d0bd6b0edd1/setup.json`
then verified Work IQ activation, billing, both app consents, the exact Search
federation and silent query-session refresh. `knowledge` stopped because native
Web readback omitted `domains: null`, returning `webParameters: {}`. Microsoft
[documents absent domains](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-web)
as unrestricted public-web access. Setup and runtime
now accept only these equivalent nullable-field forms, while retaining
restriction/unknown-setting/malformed-response rejection. Thirty focused tests
passed and the corrected guard verified the actual existing source without
creation or overwrite.

## 9. Live acceptance — incomplete, external capacity pause preserved

The genuine resume in
`wizard/.state/setup-d0459ac0aa5c4b8d9c61fa1eed901e14/setup.json`
completed `knowledge` and `query-session`, then ran all four native tracks.
The actual unified KB was independently read back: exactly
`iq-demo-ontology`, `iq-demo-workiq` and `iq-demo-web`, managed
`gpt-5.6-sol` planner, `low` reasoning and `extractiveData`; all source binding
guards passed. Only the approved query user's six demo folders and seven
shared channels were prepared; cached query sessions were reused.

Actual final aggregate:
`outputs/verification/20261205T160307740217Z/verification.json`.
Wizard exit was 1, status remains blocked and the saved resume cursor is
`verify`. This is not a complete-demo receipt.

- Track 3 succeeded: workshop Q1-Q3 and demo Q1-Q5, with actual saved briefings.
- Track 1 was incomplete and Track 4 blocked: Fabric API returned HTTP 404
  `CapacityNotActive`. ARM confirmed `Succeeded` / `Paused`; native Fabric
  confirmed `Inactive`, with the exact original workspace binding intact.
- Azure activity log confirmed a successful
  `Microsoft.Fabric/capacities/suspend/action` at
  `2026-12-05T15:38:20.5833105Z`, correlation
  `a2f19cdf-f0d9-4b35-8572-8f3826753eac`, by a principal different from the
  pinned operator. The actor's identity/reason could not be resolved from the
  tenant; do not infer a quota failure, a budget policy or user intent.
  The agent did not resume it or override an external control. Explicit
  permission to resume was requested but the user was unavailable.
- Track 2 publication/content-version checks and direct channel reads passed.
  SharePoint and mailbox scenario searches matched, but no current published
  Team message keys matched native Microsoft Search. Native hits reported
  different team IDs; their channel/message identities had not yet been
  reconciled, so the verifier did not count them. Shared OneDrive search also had no published hits. A separate
  native `--wait-for-index` recheck remained incomplete; indexing delay is
  possible, not an established cause. Private recheck evidence:
  session `files/track2-index-recheck.json`.

After approved F2 reactivation and current-Team Search evidence is available,
run `python3 -m wizard --resume`. Require exit 0, all four current native
statuses `succeeded`, and actual Track 4 Q1-Q5 evidence before declaring the
demo complete. No publication reset, repost, fallback or success override
was used. The temporary verified azd archive alone was removed; installed
private tooling, authentication caches and evidence were preserved.

## 10. User-directed continuation — capacity and M365 blockers resolved

The user renewed delegation to resolve the reported blockers and finish the
wizard. The operator manually resumed only the existing approved F2 through
the documented ARM `resume` action. No automatic-resume feature, external
policy override, billing change, replacement resource or SKU change was added.
At `2026-12-05T16:17:24Z`, ARM was `Succeeded` / `Active`; native Fabric and
the unchanged workspace binding were verified. Private evidence:
session `files/fabric-resume-evidence.json`.

Read-only `verify_fabric` then succeeded: all 14 tables matched the local CSV
corpus with zero missing/unexpected rows, and SQL and GQL Q1-Q5 succeeded.
Evidence: session `files/fabric-after-resume-verification.json`.

Further native Teams reads established that all 55 indexed channel/message
IDs matched the existing publication receipts even though Search reported
different team IDs. The recorded root/reply routes returned the same messages
under the current configured team. The verifier now reconciles such hits
using the pinned query user's access: exact current team/channel/message IDs,
nondeleted state and unchanged published body are required. Mappings are
reported as `identityReconciliations`; native Search hits remain mandatory.
Wrong/inaccessible sources, changed bodies and malformed metadata fail.
No Search result or publication receipt is rewritten.

Twenty-eight focused M365 tests passed. Actual `verify_m365 --wait-for-index`
succeeded for Q1-Q5 on SharePoint, OneDrive, publisher Outlook and Teams
Microsoft Search, with publication/content checks passed and no failures.
Evidence: session `files/track2-canonical-search-verification.json`.

The actual wizard was restarted with `--resume` at `verify` against the same
reviewed targets. Its new four-track aggregate, including native unified
Work IQ retrieval and synthesis, is still required before declaring completion.

## 11. Historical native acceptance — overly strict Work IQ citation gate

The actual wizard resume exited 1. Aggregate
`outputs/verification/20261205T162617898921Z/verification.json` reports
Tracks 1, 2 and 3 `succeeded`, Track 4 `incomplete`, with `track4Mode: live`.
The saved journal remains blocked at `verify`; no success receipt was edited.

Native responses revealed per-document title/content-size warnings rather
than retrieval errors. The parser now recognizes only this exact warning
class, preserves it in JSON/Markdown, and still checks source identities,
source data and citations. Unknown warnings, budget failures and errors block.
Native Web reporting also supports the actual citation shape without inventing
a page observation timestamp. Sixty-one focused tests and Python compilation
passed; this is not whole-demo acceptance.

The actual corrected Q1 run at `2026-12-05T17:09:17Z` persisted both reports:
`outputs/track4/20261205T170917377298Z/demo.json` and `demo.md`.
SQL, Ontology, GQL and native Web succeeded. Work IQ returned native text but
no `application/vnd.ms-workiq-reference` citation data. The then-current
validator recorded `no-evidence` and did not attempt synthesis. Treating the
[documented citation example](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq#work-iq-specific-response-fields)
as mandatory for every successful response was overly strict; section 14
records the correction without changing the historical receipts.

Read-only diagnostics tried shorter questions, request-local no-rerank,
the compatible `2026-08-01-preview` contract with a larger output budget,
and Work IQ-only isolation in the same KB. None returned structured citation
parts. Diagnostic source exclusions were request-local, never persisted or
used as acceptance. The internal service cause is unestablished. Native
responses are preserved privately in session `files/unified-q1-*.json` and
`files/workiq-citation-isolation.json`; no new permissions, accounts, fallback
queries, KBs or billing settings were introduced.

Final pinned ARM read confirmed Central US F2 `Succeeded / Active`.
Active-capacity charges continue. All existing receipts and encrypted sessions
are preserved. After recovering actual service failures, re-run the wizard
and require every Q1-Q5 source and synthesis plus exit 0. Missing optional
Work IQ citation metadata alone is no longer a recovery prerequisite.

## 12. Continued native diagnosis (2026-12-06)

Aggregate `outputs/verification/20261206T062041918764Z/verification.json`
is incomplete: Tracks 2/3 passed, SQL and table comparisons passed, but all
direct GQL scenarios returned `429 CapacityLimitExceeded`, and unified
retrieval returned `502`. Pinned ARM readback still reports F2
`Succeeded / Active`; this does not establish workload availability. Three
fixed read-only Q1 queries, separated by 30-second cooldowns, reproduced the
same `429` without `Retry-After`. Fabric capacity platform metrics are
unsupported by Azure Monitor; workload-level overload attribution remains
unestablished. No capacity pause/resume, SKU upgrade or policy change was used.

Request-local Work IQ isolation additionally tried documented `minimal`
semantic intents and SSE. The actual SSE stream ended with
`response.completed`, status 200, and a Work IQ reference containing text
but no native citation part. Private evidence:
session `files/workiq-minimal-native-response.json` and
`files/workiq-sse-native-response.txt`. Stored source/KB definitions and strict
five-source acceptance remained unchanged; neither diagnostic is acceptance.

The actual wizard resume persisted
`wizard/.state/setup-d209ce2723d1491eb29eba87c3dfffe0/setup.json`, exited 1
and remains blocked at `verify`. All five Track 4 scenarios ran and were
blocked; synthesis was not attempted. A separately captured native error
identifies the mandatory `iq-demo-ontology` Fabric Ontology connection failure
as the reason for that request's `502`. Its underlying cause and relationship
to Graph `429` are not established. Private response:
session `files/unified-q1-current-error-response.json`.

## 13. Ontology 502 repair investigation (2026-12-06)

Readback verified the unchanged source/workspace/Ontology/Graph binding and
same-tenant delegated Search-audience OBO tokens. Supported `low` retrieval
isolated to Ontology still returned 502; `minimal` is unsupported for this
source and was not applied to production. Direct native Ontology MCP returned
JSON-RPC `RequestBlocked` inside HTTP 200, with `Retry-After: 120`. A
three-minute no-Fabric-request cooldown did not restore native discovery.
This is a Fabric-side upstream failure observation, not successful discovery
or proof of the specific workload responsible for the restriction.

Only the demo workspace was visible on the approved F2; its Notebook and Graph
jobs were completed, with no running jobs found. The child Eventhouse has
`minimumConsumptionUnits: 0`; no always-on change was warranted. The existing
Capacity Metrics semantic model has no row for this new F2, so no overload
attribution was invented. Current tenant policies and resource bindings were
preserved.

The documented existing-F2 pause/resume recovery would immediately bill
cumulative overages and smoothed CU usage. Approval was requested because
the settlement amount is unknown; the user was unavailable. No unapproved
pause/resume, SKU upgrade, policy change or KB rewrite was performed.

Final strict three-source unified retrieval at `2026-12-06T09:25:18Z`
still returned 502, request ID `563d0bdb-e94f-4904-a406-08360c8b76ad`.
Private evidence is in session `files/ontology-502-*.json` and
`files/ontology-native-mcp-*.json`. Repair remains blocked; native successful
retrieval is required before declaring this connection restored.

## 14. User-directed Work IQ success classification correction (2026-12-06)

Native Q1 at `2026-12-06T12:58:39Z` returned HTTP 200, successful Work IQ
activity, one reference, 10,648 text characters and 24 Markdown links
including duplicates. Request ID: `9b69d70d-dc11-4383-9a86-06e5868b2d0b`.
Both reference inclusion options were enabled; the response had one text
part and no structured citation part. Private original request/response:
session `files/workiq-current-20261206T125839Z-{request,response}.json`.

`tools.foundry_workiq` now retains source-bound, nonempty text as `succeeded`
and records `citationMetadataStatus` separately as `provided`, `partial`,
or `not-provided`. The optional SDK `source_data` dictionary and documented
citation example do not establish mandatory citation parts in every valid
response. No missing citation flags or original-document metadata are
fabricated. Supplied citations keep existing filtering/safe-link checks;
explicit restrictions cannot be bypassed using inline links.

Unified and legacy Track 4 synthesis can cite the retained Work IQ text via
its local excerpt ID. Reports and final excerpts disclose the missing
original-document citation metadata. Empty evidence, actual source errors,
invalid identity/provenance, and missing final excerpt citations still block.
Saved-response replay is not a new service query or whole-demo acceptance.
No cloud resources, permissions, billing settings, old verification receipts,
or wizard progress are changed. Fabric GQL/Ontology recovery remains separate.

## User-directed Fabric reprovisioning (2026-12-05)

### Continued native setup and timeout reconciliation

The reviewed wizard ran with the unchanged optional selections, exact tenant
confirmations and final DEPLOY approval. It reused the F2 with no cloud change.
Native receipt: `wizard/.state/setup-6dababa267ec46fb9ded8d62881fa6eb/setup.json`.
The Fabric stage later stopped on a socket read timeout, not an observed
Notebook or graph-refresh failure. Before any retry, native readback confirmed:

- Notebook `11c3d050-7947-47d5-b605-ca115aeaed1f` Completed at
  `2026-12-05T15:00:59.1313798`, with Q1-Q5 passed, exact local hashes,
  generation-2 Ontology, 14 OneLake bindings and 27 standardized properties.
- Graph refresh `d013e116-5926-4c6e-b6db-eefd92a1ff5b` Completed at
  `2026-12-05T15:04:36.5432692`, with no failure reason.
- Native `materialize_graph.run(..., verify_only=True)` passed without
  another Notebook/refresh submission: exact unchanged projection, 14 nodes,
  18 edges, 14 sources, Product count 1200 and order/customer edge count 2003.

Added bounded timeout retries only for Fabric GET reads, explicit request
context on exhaustion and an ambiguous-operation warning for POST timeouts.
Writes are never automatically replayed. Nineteen focused Fabric tests,
Python compilation and whitespace checks passed. Actual item IDs were read
back, not guessed; remaining wizard execution is still required to persist
its final bindings and full native acceptance.

The user explicitly requested a new allocation in
`ME-M365CPI94840726-hyungilkim-1`
(`866dc98c-5f34-40e7-a41c-f7d2bf7947e6`) and permitted other regions if needed.
Read-only checks confirmed the user's deletion of `rg-iq-fabric/f2fabric`
and its group (both 404). East US still has 0 CU; Central US now has limit
512 and usage 0. The selected identity has effective subscription management
permissions including `*`; this is not a missing management-write permission.

Change only the Fabric subscription and region to the approved subscription
and Central US. Keep the dedicated new capacity/workspace names, identities,
private caches, M365 publications and unrelated Search/model/billing targets.
Do not adopt old workspace bindings, delete other resources or allocate a
second capacity if an earlier write has already created the selected target.

Validation scope for this recovery is the exact new Fabric resource group
and F2 request, not certification of all remaining demo services. The existing
Python/REST provisioning path stays authoritative. A real, parameterized
Bicep representation of those same resources is kept only in session files
for the AZCLI compiler/ARM validation/what-if checks; it is not dummy
infrastructure or a replacement application deployment system.

- [x] All validation checks pass
  - [x] Core Validation: pinned CLI/auth, Bicep build, ARM validate and what-if
    using the exact recovery target and the session validation template.
  - [x] Docker/Node runtime: not applicable; no container or Node application
    manifests exist in this repository or the recovery template.
  - [x] Azure Policy Validation for the approved subscription and target.
- [x] Verify Python build and static role/administrator declarations.
- [x] Record Section 7 validation proof and complete azure-validate.
- [x] Execute the existing guarded Fabric stage through azure-deploy.
- [x] Verify actual F2 readiness, quota usage and persisted workspace binding.

## 7. Validation Proof — approved Fabric recovery

Recorded at `2026-12-05T14:02:01Z`. This proof applies only to the newly approved
Fabric group/F2 request and its existing guarded provisioning code. It does
not certify deployment or live acceptance of remaining Search/model/IQ stages.

- Configuration changed only `IQ_FABRIC_SUBSCRIPTION` and `IQ_FABRIC_LOCATION`;
  identities, unrelated targets, publication receipts and the wizard journal
  were preserved. No pending/deployed Fabric binding was replaced.
- Native preflight confirmed Registered provider, offered F2, and Central US
  limit 512, usage 0, available 512 CU for the new target; required quota is 2.
- Installed the missing Bicep validator only into the isolated demo CLI cache.
  No default CLI/azd login, logout or credential-cache reset was performed.
- Ran the AZCLI recipe's `validate-deployment.sh` with `--scope sub`,
  `--subscription 866dc98c-5f34-40e7-a41c-f7d2bf7947e6`,
  `--location centralus`, the exact session `fabric-validation/main.bicep`
  and private `main.parameters.json`. CLI/auth/build/ARM validate/what-if all
  passed; preview was Create 3, Modify 0, Delete 0. The third preview resource
  is the Bicep nested deployment, not an additional paid capacity.
- Ran `python3 -m unittest tests.test_provision_fabric_capacity
  wizard.tests.test_wizard`: 71 passed. Compiled `tools/run_demo.py`,
  `tools/provision_fabric_capacity.py`, `tools/env_config.py` and `wizard/cli.py`.
  No Docker/Node runtime checks apply.
- Azure MCP `azure` policy lookup failed with 401: its separate default CLI
  grant is revoked (`AADSTS50173`), and its azd refresh token is inactive/
  expired (`AADSTS700082`). The valid pinned demo CLI/ARM session retrieved
  11 effective assignments including inherited policies and their definitions,
  plus nine underlying deny definitions. No MCP failure was marked successful.
- Reviewed actual applicable policy rules: the creation-block rule targets
  classic resources, not modern Fabric; the deny initiative targets unrelated
  resource types/SKUs. West Europe is denied and is not a fallback candidate.
  The write-MFA assignment's effective default is Audit, not Deny; actual
  authentication challenges must still be honored. No policy/exemption changes
  or governance-bypass tags were introduced.
- Static role review: the real Bicep request declares only the pinned user as
  Fabric capacity administrator, matching the Python request. There is no
  managed service identity or new Azure RBAC assignment in this recovery.
  Existing management permissions were independently confirmed; Fabric
  workspace/data-plane readiness remains an actual post-provisioning check.

## 8. Deployment Proof — completed Fabric recovery

Verified at `2026-12-05T14:12:27Z`. The user-selected subscription's Central US
allocation succeeded. No second region, policy exception, replacement SKU
or default authentication-cache reset was necessary.

- Executed `python3 -m tools.run_demo setup fabric-capacity --apply
  --confirm-tenant 4772eb75-b236-4a1c-b9b6-8ca7672d47ae` through the
  agent-owned terminal; stage status `succeeded`, process exit 0.
- Created the dedicated `rg-iq-demo-fabric/iqfabricf85e681685` in subscription
  `866dc98c-5f34-40e7-a41c-f7d2bf7947e6`, Central US, F2/Fabric.
  Actual ARM state is `Succeeded` / `Active`; the ownership tag and exact
  pinned capacity administrator were independently verified.
- Native Fabric capacity ID: `31f4d162-9e14-4ab4-9401-41eaeb75bd55`.
  Workspace `IQ Demo f85e681685`:
  `0fd47c26-00b3-413d-960e-1421bf141366`. Its actual `capacityId` matches the
  new capacity, and the pinned user's workspace role is `Admin`.
- Both IDs are persisted in the authoritative local settings; the pending
  workspace reservation is cleared. The unrelated Search subscription was
  preserved. A second `setup fabric-capacity --check-existing` returned
  `ready` with `cloudChanges: false`, not another allocation.
- Current native Central US quota: limit 512 CU, usage 2, available 510.
  East US's 0-CU quota, not a subscription-wide Fabric prohibition, caused
  the earlier failure. Generic quota-service rejection did not establish
  that the native Fabric capacity API or other eligible regions were blocked.
- Live role verification found the pinned identity's inherited subscription
  and management-group `Owner` assignments and management-group
  `User Access Administrator`. No role assignment was created or changed.
- Azure Resource Health returned HTTP 422 `UnsupportedResourceType`
  (request ID `e624c8d2-c001-409d-b0e1-8c9d8783d763`). Platform Resource
  Health availability is therefore unestablished; it was not inferred from
  provisioning success. Actual ARM and Fabric workspace readiness passed.
- Workspace: https://app.fabric.microsoft.com/groups/0fd47c26-00b3-413d-960e-1421bf141366/list
- Capacity: https://portal.azure.com/#resource/subscriptions/866dc98c-5f34-40e7-a41c-f7d2bf7947e6/resourceGroups/rg-iq-demo-fabric/providers/Microsoft.Fabric/capacities/iqfabricf85e681685/overview

This completes the Fabric allocation recovery only. It does not establish
completion of the remaining wizard stages, unified Knowledge Base or live
four-track acceptance. F2 remains billable while active.

## Autonomous completion of the current wizard (2026-12-05)

The user explicitly requested execution of the existing wizard through all
four live tracks, repairing failures and resuming the same approved targets.
Keep the current tenant, identities, F2/Basic SKUs, region, effective billing
policy and publication receipts. Do not adopt shared resources, reset caches,
disable MFA, loosen evidence requirements or mark partial execution complete.
Use the OS external default browser for login and Portal authentication,
as explicitly requested; do not use the app's embedded browser for sign-in.

- [x] Verify the current configuration and native predeployment checks.
- [x] Capture the Fabric creation error without exposing credentials, repair
  its cause and reconcile the existing dedicated capacity target.
- [ ] Resume the wizard through the remaining stages and repair related errors.
- [ ] Verify persisted live acceptance for all four tracks and Q1-Q5.

The existing deployment path is imperative Python/REST, not an azd/Bicep/
Terraform application. The initial standard AZCLI validation recipe had an
unresolved template prerequisite. Section 7 resolves that prerequisite only
for the exact Fabric recovery scope, with a real session-only template;
it does not validate remaining Search/model deployments. Existing native
runtime, configuration, billing, permission, provider and service checks
remain mandatory.

The resumed wizard completed `m365-app`, `m365-consent` and `m365-session`
and stopped at the unchanged `fabric-capacity` target. Sanitized ARM diagnostics
preserve the actual Azure failure: East US regional Fabric quota is 0 CU,
usage is 0 CU, and the requested F2 needs 2 CU. SKU availability and successful
ARM template validation do not establish sufficient CU quota.

The Fabric provider was refreshed and verified Registered; the native regional
usage API still returned 0/0 CU. Generic quota listing returned
`ServiceUnavailable`; the narrowly scoped 2-CU CLI increase request returned
`QuotaNotAvailableForResource`. No successful quota increase or approved
request has been established. The Portal fallback was opened using macOS
`open` in the external default browser. The external computer-use CLI is
unavailable (`orca: command not found`); no further embedded-browser sign-in
is permitted. Portal sign-in/quota submission needs the user's interaction.
Existing pinned CLI authentication remains usable without another CLI login.
Fabric provider metadata exposes capacities and regional usages, but no
documented native quota-write resource/operation was discovered.
No alternate subscription, region, SKU or shared capacity was adopted.

New-capacity setup now validates the native `CapacityQuota` CU limit and usage
before any group/capacity/workspace write. It requires at least 2 available CU,
rejects missing/duplicate/malformed quota responses without assuming an
unlimited quota, and requires no additional quota when reconciling the verified
existing F2. The earlier ARM diagnostics change passed 159 targeted regressions;
the combined diagnostics/capacity suite passed 43 tests after adding quota
regressions. Compilation and whitespace checks passed.

Actual read-only preflight reproduced the zero-CU blocker with three ARM reads,
zero cloud writes and all 88 checked configuration/publication/progress files
unchanged. Remaining deployment and live acceptance are still incomplete;
retain the saved journal and resume only after the same target has sufficient
quota. Password/MFA and external quota approval cannot be bypassed.

The user identified existing `rg-iq-fabric/f2fabric` in subscription
`866dc98c-5f34-40e7-a41c-f7d2bf7947e6`. Scoped Resource Graph and a current ARM
read confirmed F2, Central US, Succeeded and Active; the pinned administrator
is a capacity administrator. It lacks the current demo ownership tag.
The wizard instead targets a new `rg-iq-demo-fabric/iqfabricf85e681685` in
subscription `81198031-584b-4f8a-939e-3b61e4f4812f`, East US, whose quota
remains 0 CU. Existing capacity in another subscription/region does not supply
quota to that new target. No capacity or configuration was changed.
Explicit target approval and a non-mutating existing-capacity reuse path are
needed before adopting `f2fabric`; the current creation path must not silently
remove its ownership protection.

Additional read-only regional comparison rules out a whole-subscription
Fabric quota exclusion: both subscriptions are Enabled with the same
`Internal_2014-09-01` policies and spending limit Off. Both have an East US
CU limit of 0 and a Central US limit of 512. The current new-capacity
subscription has Central US usage 0; the existing-capacity subscription has
Central US usage 3. Azure does not expose why the East US limit was assigned 0.

The same new dedicated F2 target in the current subscription passed a
prospective Central US SKU/quota preflight: F2 offered, 512 available CU,
2 required, three ARM reads and zero cloud writes. All 88 checked protected
files were unchanged; the persisted region is still East US.
Changing only the Fabric region to Central US is therefore an alternative
to quota escalation or adopting the existing capacity. It needs explicit
region review before execution; no subscription/identity/ownership changes
are required for that option.

## Legacy Track 2 permission declaration upgrade (2026-12-05)

User-directed fix for `m365-app`: reuse a verified legacy full-demo app whose
only missing permission declaration is `Chat.Read`. Add that declaration
without changing app IDs, existing scopes, redirects or actual consent.
Reject unrelated drift and recheck the application before and after the write.
Reuse the existing guided M365 permission-review logic rather than weakening
the strict application validator.

- [x] Implement the narrowly scoped upgrade and focused regressions.
- [x] Extend only the exact legacy publisher grant at the separately approved
  `m365-consent` stage, preserving grant IDs and all other grants.
- [x] Update bilingual guidance and verify the existing A app is reusable.

The registration and guided M365 flow share the same strict legacy-app review.
Existing object/client/service-principal bindings are checked before upgrading;
only the missing declaration is patched, with a fresh prewrite read and full
readback validation. Publisher consent separately permits only the exact
legacy grant missing `Chat.Read`, retaining its `Principal` audience and ID.
Unrelated permission changes and detected concurrent changes remain failures.

All 146 targeted registration/consent/guided-M365/wizard/single-tenant/setup
regressions passed using Python 3.10, including idempotence, wrong IDs,
unexpected/duplicate permissions, changed reviews and failed readback.
Offline integrity, compilation and whitespace checks passed.

Live A registration added only the missing `Chat.Read` declaration and verified
the existing app. A second guarded registration verified reuse with five Graph
reads and zero Graph writes. All 89 protected settings/progress/publication
files and app bindings remained unchanged; no browser sign-in or cache reset
was needed. Actual publisher/other-user/tenant-wide grants were unchanged.
The publisher's missing `Chat.Read` consent remains for the separately approved
wizard stage. The preserved journal still resumes at `m365-app`; this fix does
not deploy F2/Search or establish full-demo acceptance.

## Existing-policy confirmation default (2026-12-05)

User-directed wizard change: show the freshly reviewed effective policy UUID
as the confirmation default, allowing Enter to approve that displayed policy.
Never hardcode a policy ID or approve unattended; preserve wrong-ID rejection,
cancellation, read-only policy reuse and the post-confirmation change check.

- [x] Add the current policy UUID default and focused confirmation regressions.
- [x] Update bilingual approval guidance and verify no saved demo state changes.

All 86 targeted wizard/billing tests passed, including default approval using
the current review rather than a stale saved ID, explicit-ID approval,
cancellation/wrong-ID rejection and changed-policy rejection after Enter.
Offline integrity, compilation and whitespace checks passed. Korean offline
planning preserved all nine current configuration/publication/progress files.
No live policy, consent or resource changes were executed.

## Cached administrator token validation fix (2026-12-05)

User-directed authentication fix: MSAL cached access-token responses may omit
`id_token_claims`. Do not treat that omission as a tenant mismatch. Preserve
access-token tenant/audience/expiry/scopes and Graph administrator checks, and
continue rejecting conflicting identity metadata. No cache reset, browser
login, permission grant or resource deployment is required.

- [x] Fix optional ID-token metadata handling and add focused regressions.
- [x] Verify cached administrator readiness without interaction and preserve
  current settings, publication receipts and wizard progress.

The focused regression reproduced the original missing-ID-claims failure
before the fix. All 185 targeted authentication/consent/billing/wizard tests
passed afterward, including rejection of wrong tenant/audience/client,
expired or insufficient-scope tokens and conflicting Graph/ID-token identity.
Offline integrity, compilation and whitespace checks passed.

Using the user's Python 3.10 interpreter, `login apps --silent --app
administrator` returned `ready` with no browser or cloud writes. Nine current
configuration/publication/progress files were unchanged. This fixes the
administrator checkpoint; it does not establish readiness of other apps or
complete the remaining deployment gates.

## Korean wizard plan option (2026-12-05)

User-directed CLI-only change: add an explicit Korean option for `--plan`.
Translate the full flow, all four tracks, manual gates and final instructions.
Preserve English defaults, API/permission identifiers and offline/read-only
planning. Language selection must not change the live wizard or saved settings.

- [x] Add the plan language option and complete Korean text.
- [x] Document Korean and default English usage in bilingual READMEs.
- [x] Verify both languages, invalid options and unchanged demo state.

All 53 targeted wizard CLI tests passed, including complete Korean output,
English equivalence, no-state-I/O and invalid language/mode rejection.
Offline integrity, compilation and whitespace checks passed. Actual default,
English and Korean plan commands left all nine demo state files unchanged.

## Complete four-track wizard plan output (2026-12-05)

User-directed CLI-only change: `python3 -m wizard --plan` must describe setup
and verification for Fabric IQ, Work IQ, Web IQ and Foundry IQ, not only Track 2.
Keep planning offline and read-only; do not alter provisioning or approval gates.

- [x] Add all four track descriptions and distinguish `--m365`-only execution.
- [x] Update directly related bilingual start instructions.
- [x] Verify complete output and preserve the existing no-I/O plan contract.

All 75 wizard regressions passed, including the four-track output and no-state
creation checks. Offline integrity, compilation and whitespace checks passed.
The exact `python3 -m wizard --plan` command displayed all four descriptions;
nine current configuration/publication/progress files were unchanged.

## Reducing repeated authentication (2026-12-05)

User-directed MODIFY of the existing single-tenant wizard and delegated
authentication helpers. Consolidate available app authentication early, reuse
encrypted app sessions and silent refresh, and avoid forced account-selection
prompts. New app registration/consent must remain behind reviewed permission
gates; MFA, Conditional Access and consent are never bypassed.

- [x] Inspect actual initial-login, app-preparation and token-recovery paths.
- [x] Implement early app-session preparation and resumable silent-first reuse.
- [x] Remove unnecessary interactive prompts without weakening identity checks.
- [x] Verify focused/full regressions and update bilingual wizard guidance.

No resource purchases, tenant policy changes, new backups or credential exports
are part of this request. Existing A settings, pinned principals and publication
state remain authoritative.

Implementation decisions: initialize available app sessions with the complete
existing workflow scopes at initial login; allow cached M365 tokens in
noninteractive calls; remove forced account selection from genuine sign-in
recovery. Single-tenant setup prepares the M365 app/publisher session before
Fabric purchases, initializes native Work IQ immediately after its approved
app/federation stage, and initializes the query session after reviewed M365
preparation. New Work IQ federation still depends on the new Search identity;
do not invent an initial ready state before those prerequisites exist.
Initial warmup defers only unregistered apps and explicit missing-consent
responses, reporting partial readiness; post-registration session checkpoints
remain strict. Wrong identities/clients, denied policy and unknown failures
are never deferred or retried as ordinary sign-in. Silent-only calls suppress
browser recovery even with wizard auto-sign-in flags.

## Scope and recipe

Use the existing Python/Azure CLI/REST automation to configure all four demo
tracks in the administrator's A tenant. Saved configuration was migrated to A
on 2026-12-05. Do not introduce unrelated azd, Bicep, Terraform, Docker or Node.js
infrastructure. Only synthetic workshop content is published.

Current local configuration is applied; new A resource deployment and native
unified retrieval are not complete. Paid resource creation, consent and tenant
settings retain their reviewed approval gates. No separate access-control demo
or access-denial validation is implemented.

## Azure and account context

| Setting | Current target |
| --- | --- |
| Azure, Fabric, Search and M365 tenant | `4772eb75-b236-4a1c-b9b6-8ca7672d47ae` |
| Administrator and publisher | `admin@M365CPI94840726.onmicrosoft.com` |
| Functional query user | `AdilE@M365CPI94840726.onmicrosoft.com` |
| Query user object ID | `ff21a4c4-370c-4df3-9cc9-77005a6987f4` |
| Model and Search subscription | `81198031-584b-4f8a-939e-3b61e4f4812f` |
| User-approved new Fabric subscription | `866dc98c-5f34-40e7-a41c-f7d2bf7947e6` |
| Model/Search recipe location | `eastus` |
| User-approved Fabric fallback region | `centralus` |

Administrator CLI roles share the original private A cache; AdilE uses a
separate cache. Both cached CLI identities were verified without browser login.
App-specific delegated tokens use OS-encrypted, tenant/client/account-partitioned
MSAL caches. App registration/consent can require first authentication later
in setup; MFA, Conditional Access and session expiry can require interaction.
Initial account entry does not guarantee that every app is already authenticated.

## Resource targets

| Component | Current configuration |
| --- | --- |
| Search | `rg-iq-demo-search-a` / `iq-search-f85e681685`, Basic |
| New Azure Fabric capacity | `rg-iq-demo-fabric` / `iqfabricf85e681685`, F2 |
| New Fabric workspace | `IQ Demo f85e681685` |
| Knowledge planning model | Existing A `rg-iq-demo-web` / `iq-web-fc3fe86f7f`, `gpt-5.6-sol` |
| Answer model | Existing A `rg-iq-demo-answer` / `iq-answer-fc3fe86f7f`, `gpt-6.2-sol` |
| Unified Knowledge Base | `iq-demo-unified-kb` |
| Knowledge Sources | `iq-demo-ontology`, `iq-demo-workiq`, `iq-demo-web` |
| Work IQ billing | Reuse the reviewed existing effective A policy |

Search does not have an F2 SKU. The existing shared A Fabric F2 in subscription
`866dc98c-5f34-40e7-a41c-f7d2bf7947e6`, `rg-iq-fabric/f2fabric`, and workspace
`eb7f3972-ca53-44ac-890a-b2206e6fab08` are not modified or automatically adopted.
The wizard may select another enabled Fabric subscription in the same A tenant.

Superseded Fabric item IDs, Search endpoint, managed identity and federation
credential ID are cleared. New verified IDs must be persisted by provisioning;
old IDs must never be relabeled as A resources. Existing A M365 publications,
application registrations, model bindings and effective billing remain intact.

## Implemented automation

- One native KB retrieve call per scenario queries Work/Fabric/Web with both
  delegated source-authorization headers. Current SQL and direct GraphModel GQL
  remain complementary evidence.
- Strict source/activity/reference attribution, unique IDs, per-reference Web
  grounding and citations are checked. Missing/error evidence blocks synthesis
  without a separate-search fallback. All native evidence must pass before
  paid Foundry model creation in unified provisioning mode.
- Reviewed wizard target selection provisions Azure Fabric F2, waits for
  readiness, then creates/assigns a new workspace before Fabric items.
- New managed billing may create a reviewed missing resource group; existing
  effective billing is read-only. Pinned AdilE reuse omits unnecessary user-write
  scopes except for explicitly approved license-related usageLocation changes.
- Source prompts do not intentionally send enterprise evidence to public Web,
  but this is not a service-enforced DLP or read-only guarantee.

## Validation proof

- Latest full regressions: 468 core and 75 wizard tests passed (543 total).
- Authentication/session/setup subset: 187 tests passed, including cached
  noninteractive calls, strict consent/identity/policy boundaries and resume.
- Dependency consistency, offline integrity, wizard plan, compilation and
  whitespace checks passed. These do not establish live retrieval success.
- All active provisioning targets select A; the unified setup plan has no
  missing configuration inputs. Current wizard state starts from A login/provider
  review with the current configuration digest and no old active setup report.
- Azure validation remains incomplete: the AZCLI validation recipe requires
  absent `infra/main.bicep` and does not cover this imperative Python/REST recipe.
  Do not add a dummy template or set status to Validated without completing
  the required validation workflow. Node.js/container checks are not applicable.
- Read-only `login apps --silent` was run separately for administrator,
  publisher, query and native Work IQ. None had a usable prepared app session;
  each reported initial sign-in or policy-required interaction, without a
  browser. This does not establish missing consent or completed app login.
- Nine current configuration/publication/progress files were fingerprinted
  before and after the full checks and silent probes; all remained unchanged.
  No policy, consent, resource or publication writes were performed.

### Azure recipe validation checklist

- [ ] All validation checks pass
  - [ ] 1. Core Validation (CLI, auth, build, validate, what-if) — blocked by
    this imperative recipe's absent `infra/main.bicep`.
  - [x] 2. Docker Build (if containerized) — not applicable; no Dockerfile,
    Node.js manifest or container application is present.
  - [ ] 3. Azure Policy Validation — not performed for this code-only change.

## Remaining deployment gates

1. Confirm actual A provider registration, deployment/role-assignment permissions,
   Fabric Preview eligibility/CU quota and exact model capacity.
2. Complete required first app trust, administrator/user consent and MFA without
   bypassing tenant policies.
3. Review new Search Basic/Fabric F2 charges and final deployment targets.
4. Provision the new A targets, populate verified resource bindings and complete
   live Q1-Q5 unified retrieval and synthesis. Continue through the required
   Azure validation/deployment workflow; no live success is claimed yet.

## Local artifact retention

At the user's request on 2026-12-05, existing demo configuration snapshots,
obsolete session reports, inactive wizard runs, diagnostic outputs, rendering
previews and unused extension scratch files were deleted. No replacement
backup was created.

Retain current `.env`, app/publish/provisioning state, private login caches,
`wizard/.state/progress.json`, actual `outputs/m365-content-v1` publication
content and conversation attachments. Current configuration and required files
were verified unchanged during cleanup. No cloud resources were deleted.

## Track 4 remote-agent addendum — implementation only (2026-12-06)

- Replace default direct SQL/GQL and local model synthesis with a registered,
  version-pinned Foundry Prompt Agent and one client-executed authenticated KB
  function tool. Return checked tool output to that same remote conversation.
- Publish two source-scoped native Fabric Data Agents over the existing
  Lakehouse and GraphModel. Register two native `fabricDataAgent` Search
  sources and a new five-source KB; retain existing Ontology/Work IQ/Web
  sources and the old three-source KB.
- Use an existing project under the approved answer account. The plan reports
  missing `FOUNDRY_PROJECT_ENDPOINT` and `FOUNDRY_PROJECT_RESOURCE_ID`; full
  setup requires them before writes. Never create a project, model, capacity,
  billing policy or role grant as an implicit fallback.
- Implementation checks passed: 525 repository tests, 80 wizard tests,
  package/document validation, compilation, whitespace and 16 native
  definition parts against the official Microsoft JSON schemas.
- This addendum is not Azure-validated or deployed. Do not infer real agent
  registration, Data Agent query compatibility or live Q1–Q5 success from
  mocked tests. Keep the existing Fabric/Ontology blockers separate.
- Data Agent query examples are templates, not exact execution traces;
  enforce complete SQL metric reconciliation and bounded typed Graph rows.
- Follow the applicable Azure validation/deployment workflow for any later
  live resource preparation. No deployment approval or successful inference
  is claimed here.
