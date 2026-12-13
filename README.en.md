# Microsoft IQ demo

[한국어](README.md) · **English**

Verify Fabric IQ, Work IQ, Web IQ and Foundry IQ against real Microsoft services. The default `python3 -m wizard` runs unattended against saved configuration. The original interactive setup and resume workflow remains available as `python3 -m wizard.backup`. Local checks or successful login alone never complete the demo.

| Track | What the demo shows |
| --- | --- |
| [1 · Fabric IQ](track1/README.en.md) | 14 original CSV tables; a 14-entity, 18-relationship Ontology and materialized GraphModel. Fixed SQL Q1–Q5 calculates the metrics; GQL shows example relationships, not aggregates. |
| [2 · Work IQ](track2/README.en.md) | 15 SharePoint documents, 12 OneDrive documents, 15 Outlook messages, and 18 Teams threads (55 messages). Verify publication reads and Microsoft Search including Teams as the configured demo user. |
| [3 · Web IQ](track3/README.en.md) | Foundry Responses API `web_search` on public-only questions: three workshop scenarios and five demo scenarios. |
| [4 · Foundry IQ](track4/README.en.md) | A remote Foundry Prompt Agent uses one five-source KB tool. SQL/GQL join Ontology, Work IQ and Web through native Fabric Data Agents. Default execution uses the approved single tenant; the older direct path is diagnostic-only. |

Korean is the default for documentation; `.en` before the extension identifies the English editions. Switch languages at the top of each guide. The [Fabric notebooks](track1/README.en.md#notebook-languages) and [Track 2 Word samples](track2/README.en.md#word-document-languages) are also available in both languages.

**Demo scope:** This demo does not implement access-control features or validate access denial/security trimming. Functional checks use `IQ_WORKIQ_ACCOUNT` (**AdilE** in the current environment), without a separate ACL account. Underlying Microsoft authentication, permissions, required consent and sample sharing still apply.

**Content corrections:** M365 publishing uses CSV-reconciled `csv-reconciled-v1`. Run `python3 -m tools.m365_content` to generate corrected bilingual Word and mail/Teams copies locally. Pinned originals remain archival; do not treat their incorrect figures as facts. Existing publications are not automatically changed. Follow [corrected-content migration and receipt preservation](track2/README.en.md#migrating-existing-original-publications).

## Default wizard quick start

```bash
python3 -m wizard --plan       # Show the sequence without service calls
python3 -m wizard              # Run unattended verification with saved configuration
python3 -m wizard check        # Offline checks only
```

The default wizard does not initialize accounts, sign in, deploy, or resume a prior deployment. It needs `.env` and prepared authentication and stops when prerequisites are missing. `python3 -m wizard.dev` remains an alias for the unattended wizard. Live verification can incur charges.

## Interactive backup wizard: initial setup

For different accounts, start in a **fresh checkout/worktree**. Use Python 3.10+, Azure CLI, macOS/Linux, and an interactive terminal with browser sign-in. Review the manual prerequisites below, then run from the repository root:

```bash
python3 -m wizard.backup --plan    # Show all four tracks' setup/verification scope and manual gates; no login, writes or service calls
python3 -m wizard.backup --plan --lang ko  # Show the complete plan in Korean
python3 -m wizard.backup           # Start with real account sign-in
```

`--lang` is available only with `--plan`. English is the default; use `--lang en` to select it explicitly.

The wizard verifies actual signed-in identities, tenants and subscriptions, then saves private `.env` and initial Track 2 configuration. No initial JSON or token file is needed. Existing configuration is reviewed and reused, never reset automatically. Missing Python dependencies can be installed into a dedicated virtual environment only after approval. Installed Homebrew OpenSSL paths on macOS are discovered automatically for wizard, integrated verification and standalone SQL entry points; native packages and system settings are not changed.

**Costs and Preview:** Applying setup can change Azure Fabric F2, Foundry model, Search and M365 resources and permissions. F2, model inference, web search, Work IQ and Search Basic can incur charges; F2 and Search Basic can also charge while idle. Work IQ Preview can perform actions and process data outside the Azure compliance boundary. A query prompt cannot enforce read-only behavior or restrict the service to workshop folders.

## Default unattended wizard: commands

The default entry point **`python3 -m wizard`** does not change the backup wizard's progress or resume cursor. The default sequence is **offline integrity → repository/wizard regression suites → Track 4 metadata preflight → live verification of all four tracks**. It reuses `.env`, current process configuration overrides and existing local targets.

```bash
python3 -m wizard                         # Full development verification with saved defaults; no input
python3 -m wizard --plan                  # Display commands only; no files, sign-in or service calls
python3 -m wizard check                   # Offline integrity only
python3 -m wizard test                    # Both regression suites without cloud calls
python3 -m wizard test --test tests.test_foundry_agent --test wizard.tests.test_dev
python3 -m wizard preflight               # Metadata only
python3 -m wizard track3 --scenario Q3     # Repeat demo Q3 against the saved Web IQ target
python3 -m wizard track3                  # All Web IQ workshop/demo scenarios
python3 -m wizard track4 --scenario Q1     # Repeat only Q1 against the saved agent
python3 -m wizard track4                  # Q1-Q5 against the saved agent
python3 -m wizard track4-diagnose          # Q1 protocol alternatives and account/project route controls
python3 -m wizard track4-reasoning         # Compare the two documented reasoning.context modes
python3 -m wizard track4-replay            # Replay the same agent's complete history without stored state
python3 -m wizard track4-internals         # Read existing model metadata/logs/metrics without new inference
python3 -m wizard fabric-query-access      # Plan workspace Viewer registration for the saved query user
python3 -m wizard track4-account           # Compare account model/agent-reference calls for both identities
python3 -m wizard track4-parameters        # Compare documented agent URL binding, 32768 tokens and reasoning options
python3 -m wizard track4-completion        # Diagnose Q1 approval/final response on the SDK-equivalent agent URL
python3 -m wizard track4-models --model gpt-6.1-sol # Read the saved answer account's catalog/deployments/quota
python3 -m wizard track4-sources --model gpt-6.1-sol --agent-version 4 # Inspect the actual MCP contract without retrieval approval
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant medium # Read-only source-trial plan
python3 -m wizard capacity-diagnose        # Read Fabric state, 24-hour pause/resume history and suspension app
python3 -m wizard verify                  # All-track live verification without repeating offline checks
```

Use this entry point for subsequent development checks, regressions and scenario reruns. Saved account settings are passed only to live operations; offline checks use test fixtures isolated from real account settings and Graph tokens. Ordinary actions never select accounts/subscriptions/billing or deploy, republish, grant consent or change capacity. Only explicitly authorized model/source trials and **Viewer registration of the one saved query user in the existing Fabric workspace** use an `--apply` exception. **Verification can incur model/search usage charges.** Child processes receive closed standard input with automatic browser sign-in disabled. Existing sessions may refresh silently; missing settings, expired authentication, MFA or new consent stop the run instead of prompting or inventing defaults. Existing Python environments are reused; packages are never installed automatically.

`track4-diagnose` compares only fixed protocol alternatives. Operator-only `OK` inference controls are distinguished from actual query-user agent execution; operator answers never become demo evidence. It changes no deployment, role or production route and records request IDs, output types and usage rather than prompts or tool contents. Diagnostics never count as demo acceptance: exit code is `1`, with `acceptanceEligible=false`.

`track4-reasoning` preserves those boundaries and compares documented `reasoning.context=current_turn/all_turns` on account/project routes. A mode rejected by the project control never starts an MCP execution. Encrypted reasoning is never decoded or substituted for an answer.

`track4-replay` uses the same query user and pinned agent with `store=false` and complete input/output replay. Original approvals, tool results and encrypted reasoning are passed through unchanged, never logged. Only after validated MCP execution, a missing answer and confirmed conversation cleanup does it try one tools-disabled answer turn with the same history. It adds no local retrieval, separate model synthesis or resource changes; diagnostics are not demo acceptance.

`track4-internals` reads current deployment/connection metadata, already-configured logs/metrics in the same subscription, and existing Search diagnostic destinations. It also compares Fabric operator/query-user metadata access to the existing workspace, SQL Data Agent and Lakehouse. Metadata visibility does not prove SQL execution or effective table permissions; no tokens/personal identifiers are exported. It limits content-free request metadata to the last 12 hours, selected account/deployment/project and 500 rows; repeat `--request-id <UUID>` up to 20 times to compare known requests only. It preserves executed KQL and original token counters. No new inference, instrumentation or permission changes are performed; private service components remain unconfirmed. Exit `1`, `acceptanceEligible=false`.

`fabric-query-access` plans read-only by default. Only `python3 -m wizard fabric-query-access --apply </dev/null` registers the saved query user as **Viewer** in the existing Fabric workspace. It matches the signed-in token's tenant/object ID, adds only an absent direct role and reads it back. Existing roles are neither upgraded nor downgraded; reruns perform no duplicate writes. Viewer covers workspace-wide SQL reads, not modification, Spark execution or user management. It is broader than item-level sharing and is not silently added to full setup. See [prerequisites, scope and verification](docs/SETUP.en.md#fabric-query-access). Role registration is not source-query success; `fullDemoVerified=false`.

`track4-account` distinguishes the operator and existing query user, comparing a fixed `OK` account Responses request with model-only and pinned-agent-reference bodies for each. It uses `store=false`, with no conversation creation, MCP approval, KB execution, separate synthesis or permission changes. Because it does not execute the KB, it is independent of Fabric capacity preflight while retaining existing agent/connection and identity checks. Model-only answers or ignored agent references never count as agent recovery: exit `1`, `acceptanceEligible=false`.

`track4-parameters` bounds comparisons to account references with/without a model, a 32768-token ceiling, `reasoning.effort=low`, and the documented SDK's URL-based agent binding and feature headers. URL binding pins the saved version with `x-agent-version-override` and submits no MCP approval. `track4-completion --scenario Q1` uses that URL, version, headers and ceiling for one validated approval/final-response execution, then deletes the conversation. Conversation creation, responses and deletion must share the same agent URL scope. A `reasoning` item is neither an answer nor an in-progress state; diagnostics distinguish overall `status` and `incomplete_details.reason`, recording safe parameter names, status and usage rather than content. Neither diagnostic counts as demo acceptance.

`capacity-diagnose` uses the pinned Fabric subscription/identity to read current SKU/state, Resource Health and up to ten pages of capacity-scoped Activity Log for the last 24 hours. For the latest successful app-based suspension, it additionally looks up only that application's directory name/type, without recording raw claims or user accounts. Unsupported Health and read-permission errors remain explicit. It changes no suspension, resume, size, policy or billing setting, and collection is not demo acceptance.

This wizard **rechecks the current environment**, rather than automatically resuming stale deployment steps. Apart from explicit model/source trials and the saved-workspace Viewer grant, use the original wizard for initial setup or approval changes. Configuration drift stops further stages, and each invocation starts fresh rather than reusing a failed run as success. The two wizards share an execution lock: pause an input-waiting original wizard with `q` first.

Private results/stdout are saved under Git-ignored `outputs/dev-wizard/<UTC>/`. The report's `fullDemoVerified` becomes `true` only when all four live tracks pass. A test-only, metadata-only or Q1-only success never completes the demo; a missing Track 4 final answer remains a failure.

`track4-model-trial` requires an exact candidate model/version and the existing GlobalStandard capacity. It plans read-only unless `--apply` is added **after authorization for that model's deployment/inference costs**. It creates/reuses only that deployment and a model-only agent revision in the existing answer account/project, preserving the original model/version, content filter, KB, connection, roles, Fabric capacity and billing policies. Operator `OK` controls remain separate from non-admin Q1; Q2–Q5 run only after Q1 succeeds and cleanup is confirmed. A trial itself never changes `.env`; actual answers/grounding are saved privately in `model-trial/trial.json`. **On 2026-12-09 the user explicitly requested adopting `gpt-6.1-sol`/agent v4, now the saved defaults.** Recheck with `python3 -m wizard track4 </dev/null`; the model-change trial rejects the already-selected model. Recovered Q1–Q5 final text still lacks SQL/internal evidence, so the demo remains unaccepted: exit `1`, `acceptanceEligible=false`. See [validation status](docs/VALIDATION.en.md).

`track4-sources` inspects the selected existing model/version's actual MCP schema and proposed arguments, then **deletes the conversation without approving retrieval**. There is no local KB query. `track4-source-trial` plans read-only; after authorization, `--apply` temporarily changes `instructions` (KB routing), `medium` (effort), `sql-description` (source description), or isolates the existing SQL source with `sql-only`, then compares same-agent Q1. `sql-only-operator` changes only that SQL-only trial's caller to the operator as a **diagnostic control**; `five-source-operator` rechecks the original five-source KB and invokes as operator without configuration writes. Neither replaces the ordinary demo/query user. Original definitions are saved privately; ETag-guarded update/restore/readback refuses concurrent overwrites. SQL-only restores all five original sources. Source binding definitions, model, roles, capacity and `.env` stay unchanged. `discard-header-trial` only deletes an exact abandoned, unpinned header-trial definition/fingerprint. Diagnostics remain exit `1`, `acceptanceEligible=false`. **SQL-only query-user failure → operator SQL rows → query-user failure** isolates a Fabric user-access blocker; see [evidence and required minimum access](docs/VALIDATION.en.md). No permissions were changed.

## Wizard flow

| Order | Automated work | Operator action |
| --- | --- | --- |
| 0 · Runtime | Check Azure CLI, Python packages, OpenSSL and offline integrity | Install tools/native dependencies; approve a dedicated Python environment if needed |
| 1 · Identities | Initially verify the administrator and existing Work IQ query user; reuse their sessions | Complete initial login/MFA. Only identical administrator roles share a CLI cache |
| 2 · Topology | New environments default to one administrator M365 tenant for Azure, Fabric, Search and models | Select that tenant and an approved enabled subscription; preserve legacy split settings until explicitly migrated |
| 3 · Fabric workspace | Plan Azure F2 capacity/workspace, then create/reuse on approved apply | Approve the paid F2 target and establish Preview eligibility. No My workspace, automatic resizing or workspace moves |
| 4 · Work IQ billing | Select a new capped policy, existing dedicated policy, or unchanged effective policy; validate/save inputs | Prepare initial provisioning app/consent; approve billing target and cap or effective policy |
| 5 · Providers | Check and, after approval, register only required providers in selected subscriptions | Confirm targets. Provider registration does not grant model quota |
| 6 · Apply and verify | Run the pipeline below and prepare the configured M365 demo user; save results and the failed stage | Review targets, costs, permissions and Preview risks; approve demo-user consent/sharing and complete required login/MFA |

Final setup runs **approved Azure F2/workspace → Fabric items → M365 apps/consent/content → models → Search → Work IQ user/sharing/billing/consent/federation → one KB with Work/Fabric/Web Sources → all-track live verification**. Fresh initialization/migration selects unified retrieval; only legacy settings retain two KBs. Existing definitions/B resources remain intact. New Track 3 deployments use `Microsoft.Default`; policy mismatches block reuse.

In `single-tenant` mode, identical administrator roles share a CLI cache; the query user's cache remains separate. M365 functional checks and Work IQ queries use the same `IQ_WORKIQ_ACCOUNT` (currently AdilE). Separate OS-encrypted per-app sessions refresh silently; initial trust, MFA or policy expiry may still require authentication. Do not delete existing A/B configuration; use the [reviewed migration command](docs/SETUP.en.md#1-save-private-settings-from-actual-sign-in) to plan, back up and re-review it.

## Manual prerequisites and approvals

| Item | Human preparation or decision | Automation boundary |
| --- | --- | --- |
| Runtime | Python, Azure CLI and native SQL OS dependencies | Installed OpenSSL discovery is automatic; OS packages and Azure CLI are not installed |
| Azure permissions/quota | Enabled subscriptions, provisioning/role-assignment authority, PIM if needed, and `eastus` model/version/SKU/capacity eligibility | No subscription purchase, PIM activation, quota increases or fallback regions/models |
| Fabric | F2 regional offering/CU quota, licenses, IQ Preview and capacity/workspace creation rights | Creates/reuses only approved Azure F2 and shared workspace. Search uses Basic, not F2. Preview eligibility is not automatically granted |
| M365 accounts/licenses | Publisher Teams, SharePoint/OneDrive and Exchange Online access with initialized mailbox/OneDrive; a separate non-admin query user | No subscription/license purchases; only optional approved assignment of an already-purchased SharePoint seat |
| Sign-in | Account selection, initial password changes, MFA and Conditional Access | One recovery login can open with unchanged approved scopes; the person completes authentication |
| Initial provisioning app | M365 administrator prepares a dedicated single-tenant public app, `http://localhost` redirect and initial Graph consent | Missing grants can be explicitly added through a separately approved admin client; no self-approval or bootstrap-trust bypass |
| Work IQ billing/Preview | Global Administrator authority; approved billing subscription/geography/cap or existing effective policy | Approved setup can create an absent RG for a new managed policy. Effective-policy reuse creates no RG or new spending cap |
| M365 functional checks | Configured demo user (currently AdilE), service eligibility and login/MFA | Wizard reviews `Chat.Read`, user-specific consent and all demo folder/channel shares; no additional test account |
| Final approval/reconciliation | Review displayed targets, costs and permissions; reconcile ambiguous cloud writes | Enter approves displayed deployment/saved tenant UUID/freshly reviewed effective policy UUID defaults. Type `REVIEW` and initial `CONSENT ...` explicitly. No arbitrary rollback/deletion |

See [wizard administrator prerequisites](wizard/README.en.md#administrator-prerequisites) for provisioning-app bootstrap and scoped consent, and [Track 2 verification](track2/README.en.md#3-verify-publication-and-search) for demo-user preparation and `Chat.Read`. Publisher consent does not approve the demo user's Graph access or native Work IQ apps.

**Guided M365 completion:** With existing publication receipts, run `python3 -m wizard.backup --m365` for **configured AdilE identity → reviewed consent → reviewed sharing of all demo folders/channels → actual publication and Teams Search checks** only. The wizard saves `queryUpn` without manual JSON edits or another account prompt. Missing `Chat.Read` declarations and pinned-user grants can be explicitly added; initial administrator-client authority remains required. Full-wizard `--resume` guides the same preparation. See the [focused flow](wizard/README.en.md#run-only-m365-acceptance-in-the-wizard).

## Resume and completion criteria

```bash
python3 -m wizard.backup --status                   # Saved progress; not live service readiness
python3 -m wizard.backup --m365                     # Prepare/verify Track 2 only; preserve full-wizard progress
python3 -m wizard.backup --resume                   # Resume the failed stage after fixing its cause
python3 -m wizard.backup --resume --relogin         # Refresh saved operator CLI sign-ins
python3 -m wizard.backup --resume --review-consent  # Review missing bootstrap consent, then resume
python3 -m wizard.backup --resume --review-billing  # Re-review saved billing policy/targets
```

Pause with `q` or Ctrl+C. Preserve `.env`, authentication caches, `wizard/.state`, and Track 2 app/provisioning/publication receipts. Do not delete state to bypass a blocker or republish for verification. Reconcile ambiguous service writes before resuming; a billing-read 403 does not mean “no policy.”

| Evidence | Meaning |
| --- | --- |
| `wizard/.state/progress.json` | Wizard progress/failure cursor; `--status` reads this saved record |
| `wizard/.state/setup-<run ID>/setup.json` | Setup-stage outcomes and `resumeFrom`; earlier resumed `not-run` stages were skipped in that invocation, not failed |
| `outputs/verification/<UTC run ID>/verification.json` | Actual four-track results and individual report paths |
| `succeeded` / `incomplete` / `blocked` | All required checks in all four tracks must pass. Login, metadata `ready`, or a subset of successful queries is not completion |

Track 1 requires all 14 tables and SQL/GQL Q1–Q5; Track 2 requires publication reads and demo-user Search including Teams; Track 3 requires all workshop/demo web-search and citation checks; Track 4 requires SQL, Ontology, GQL, Work IQ, public-web evidence and a final answer for every Q1–Q5 scenario. **Missing required consent or a Work IQ service failure leaves verification incomplete.** Outlook checks use the publisher mailbox containing the samples.

See the [wizard guide](wizard/README.en.md), [setup/recovery guide](docs/SETUP.en.md), [presentation runbook](docs/DEMO.en.md), [validation history](docs/VALIDATION.en.md), and [integration design](docs/FOUR_IQ_INTEGRATION.en.md). Historical results do not establish success for the current accounts or deployment.

## Advanced: manual configuration and individual commands

The wizard does not require the following files to be authored up front. Use these references to adjust individual stages or inspect the automation. `tools.setup_demo` is the approved full-setup runner; `tools.run_demo run` operates on existing services/permissions rather than replacing the wizard.

<details>
<summary>.env settings, login profiles, stage-by-stage apply and individual verification commands</summary>

## 1. Check the repository

```bash
python3 -m tools.run_demo check
python3 -m unittest discover -s tests
```

These checks do not require Azure sign-in or packages from `requirements.txt`. `check` verifies the 14 CSV hashes and 23,009 rows, calculates local Q1–Q5 reference results, and checks the Korean and English Fabric notebooks, the original 53-file Microsoft 365 package and manifests, the 27 English Word copies, numeric parity across 54 corrected bilingual copies and absence of known unreconciled assertions, scenario catalogs, the `.env` template, and local Markdown links. The [source revision and redistribution caveat](SOURCES.en.md) apply to the bundled workshop assets.

## 2. Configure and sign in

- **Runtime:** Use Python 3.10+ and Azure CLI. Run setup on macOS or Linux so `.env` updates can use file locking.
- **Azure and Fabric:** Use an active Azure subscription and an approved Fabric workspace. The workspace must be assigned to a supported capacity and have IQ Preview enabled.
- **Microsoft 365:** Use an isolated synthetic-content demo environment. **All tracks may share the Azure/Fabric tenant**; existing separate-tenant configurations remain supported. The publisher needs Teams, SharePoint/OneDrive, and Exchange Online licenses. The Work IQ query user must remain a separate non-admin.
- **Before enabling Search or Work IQ:** Review Preview requirements, access permissions, and usage costs.
- **Demo scope:** Use only workshop data and dedicated demo accounts.

```bash
python3 -m pip install -r requirements.txt
(
  set -e
  umask 077
  test -e .env || cp -n .env.example .env
  test -e track2/provision-config.local.json ||
    cp -n track2/provision-config.example.json track2/provision-config.local.json
)
```

Deleting `.env` does not remove existing Microsoft service resources or the local Track 2 publishing state. When reusing an approved target, enter only the required values in the new `.env`.

Fill in the ignored `.env`; do not source it as shell code. Existing process variables take precedence, even when empty. Use absolute paths for CLI caches, outside the repository and distinct from the default `~/.azure`. The `.env` loader does not expand `$HOME`. Do not put access tokens, API keys, passwords, or client secrets in `.env`, JSON files, reports, or Git.

Keep the keys in [`.env.example`](.env.example) and replace example names and paths with values from your approved demo environment. For new resources, leave **generated values** blank in `.env`; do not export empty overrides in your shell. Planning does not save values. The applicable setup stage fills them when applied.

### Azure/Fabric sign-in and subscription

| Setting | What to enter |
| --- | --- |
| `IQ_AZURE_TENANT_ID` | The Microsoft Entra **tenant ID (UUID)** for the Azure subscription. Fabric uses it by default. In a single-tenant setup, use the same value as `IQ_M365_TENANT_ID` below. |
| `IQ_AZURE_ACCOUNT` | The Azure/Foundry operator and default Fabric user's sign-in UPN (for example `azure-demo@contoso.example`). Sign in to Azure CLI as this user; do not enter a display name or object ID. |
| `AZURE_CONFIG_DIR` | An absolute local path for that user's Azure CLI login cache (for example `/Users/demo/.azure-iq-demo`). Choose a directory outside the repo, separate from the default and M365 caches. |
| `AZURE_OPENAI_SUBSCRIPTION` | The active **subscription ID (UUID)** under **Subscriptions** in the Azure portal. Selects web/final-answer models and the default Search subscription. Override Search separately with `IQ_SEARCH_SUBSCRIPTION`. Do not enter the tenant or Fabric workspace ID. |
| `IQ_FABRIC_TENANT_ID`, `IQ_FABRIC_ACCOUNT`, `IQ_FABRIC_AZURE_CONFIG_DIR` (optional) | Saved by [Fabric-only sign-in](docs/SETUP.en.md#separate-fabric-login). Set all three together; Azure/M365 identities stay unchanged. A different Fabric tenant supports Track 1, but Track 4 Ontology requires Search in the same tenant. |
| `IQ_SEARCH_USE_FABRIC_IDENTITY`, `IQ_SEARCH_SUBSCRIPTION` (optional) | For the [A/B split](docs/SETUP.en.md#split-search-tenant), set `true` and B's actual enabled subscription UUID. Search and its planner use the Fabric B login; web/final-answer models stay in A. Blank/`false` preserves Azure authentication. |

### Track 2 · Microsoft 365 publisher and administrator

| Setting | What to enter |
| --- | --- |
| `IQ_M365_TENANT_ID` | The Microsoft 365 demo tenant's Entra **tenant ID (UUID)**. Copy the same value to `tenantId` in `track2/provision-config.local.json`. |
| `IQ_M365_ACCOUNT` | The sign-in UPN of the publisher licensed for Teams, SharePoint/OneDrive, and Exchange Online. Copy it to `publisherUpn` in the local JSON file. |
| `IQ_M365_AZURE_CONFIG_DIR` (optional) | Publisher cache for `m365-app`. Legacy blank values use `.azure-iq-m365-publisher`. New single-tenant mode shares `AZURE_CONFIG_DIR` only for the identical administrator. |
| `IQ_M365_ADMIN_ACCOUNT` | The sign-in UPN of an M365 administrator authorized to grant new publisher-only delegated Graph consent. If unset, running `login m365-admin` in a terminal prompts for the UPN and saves it to `.env` after verifying the sign-in. |
| `IQ_M365_ADMIN_AZURE_CONFIG_DIR` (optional) | Administrator cache for `m365-consent`. Legacy blank values use `.azure-iq-m365-admin`. New single-tenant mode shares `AZURE_CONFIG_DIR` only for the identical administrator. |

Set `teamDisplayName` in `track2/provision-config.local.json` to the private Team name for publishing samples. Set `queryUpn` to match `IQ_WORKIQ_ACCOUNT`, or let the [focused wizard](wizard/README.en.md#run-only-m365-acceptance-in-the-wizard) save it automatically and prepare consent/sharing.

### Track 1 · Fabric workspace and items

| Setting | What to enter |
| --- | --- |
| `FABRIC_WORKSPACE_ID` | The **ID (UUID)** of the existing Fabric workspace. For example, look for the UUID immediately after `/groups/` in its URL. Do not enter the workspace name or capacity ID. |
| `FABRIC_LAKEHOUSE_NAME` | The Lakehouse name for the `fabric` stage. Defaults to `IQ_Workshop_Lakehouse` when blank. |
| `FABRIC_LAKEHOUSE_ID` | The **Lakehouse item ID** for the target containing the 14 original CSV tables. It is not the SQL analytics endpoint ID. |
| `FABRIC_ONTOLOGY_ID` | The **Ontology item ID** bound to that Lakehouse. |
| `FABRIC_GRAPH_MODEL_ID` | The **GraphModel item ID** materialized from that Ontology. It is distinct from the Ontology ID. |
| `FABRIC_SQL_SERVER`, `FABRIC_SQL_DATABASE` (optional) | The SQL analytics endpoint hostname and database name, used only to [run an individual SQL query](track1/README.en.md#query-fabric-sql). The all-track verifier and Track 4 do not need them. |

To reuse a setup, enter the actual item IDs from the same workspace. On first setup, leave the three item IDs blank; applying the `fabric` stage fills them. See [Fabric setup](track1/FABRIC_SETUP.en.md) for setup permissions and [Track 4 sources](track4/README.en.md#configure-the-sources) for read permissions.

### Tracks 3–4 · Foundry model deployments

| Setting | What to enter |
| --- | --- |
| `IQ_TRACK3_RESOURCE_GROUP` | The resource group name for a new dedicated `track3-model` deployment (for example `rg-iq-web-demo`). It must differ from the Track 4 group. |
| `IQ_TRACK3_ACCOUNT` | The name of the Track 3 Foundry resource to create in that group, not a project name or URL. |
| `AZURE_RESOURCE_GROUP` | The resource group name for the Track 4 **answer model**. Choose a separate dedicated group when using `track4-model` to create it. |
| `AZURE_AI_ACCOUNT_NAME` | The Foundry resource name in that group. For reuse, copy the name from the Azure resource overview. |
| `AZURE_OPENAI_MODEL` | The **deployment name** that supports Responses and Web Search. For reuse, copy the name from the Foundry deployment list. A model family name or version alone does not identify a deployment. |
| `AZURE_OPENAI_ENDPOINT` (optional) | The HTTPS Responses endpoint for the same account (for example `https://iq-answer-example.openai.azure.com/openai/v1`). When reusing a deployment, leaving this blank resolves the default endpoint from the selected Azure resource. |

Reuse an existing Track 3 deployment through `track3/foundry.provisioned.local.json` without setting `IQ_TRACK3_*` again. For a new Track 4 deployment, choose the group and account names, then leave `AZURE_OPENAI_MODEL` and `AZURE_OPENAI_ENDPOINT` blank; applying the `track4-model` stage fills them.

### Track 4 · Azure AI Search and knowledge bases

Use Search, Fabric and M365 in the **same tenant**. Preserve the old `FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE` and add SQL/Graph Data Agents to a new `FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE`. Default Track 4 uses a remote Foundry Prompt Agent's KB tool; direct SQL/GQL is diagnostic-only. See [agent architecture and usage](track4/README.en.md#foundry-agent-architecture-and-usage).

| Setting | What to enter |
| --- | --- |
| `IQ_SEARCH_RESOURCE_GROUP` | A resource group dedicated to Search (for example `rg-iq-search-demo`). It must differ from the Track 3, Track 4, and planning model groups. |
| `IQ_SEARCH_NAME` | A globally unique Search service name (for example `iq-search-example`). Use lowercase letters, digits, and hyphens, not a URL. |
| `IQ_SEARCH_LOCATION` | `eastus` is the region supported by the automation and the default when blank. |
| `IQ_KB_MODEL_DEPLOYMENT` | The **deployment name** of a ready [supported planning model](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base#supported-models). For example, use the Track 3 model if it is deployed as `gpt-5.6-sol`. |
| `IQ_KB_MODEL_SUBSCRIPTION`, `IQ_KB_MODEL_RESOURCE_GROUP`, `IQ_KB_MODEL_ACCOUNT` | The planning deployment's subscription ID, group, and Foundry account. Subscription defaults to the selected Search subscription. Legacy mode defaults blank group/account to `AZURE_RESOURCE_GROUP`/`AZURE_AI_ACCOUNT_NAME`; **split mode requires B's explicit dedicated group/account**. Reuse a ready Track 3 deployment only when it shares Search's tenant. |
| `FOUNDRY_IQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_ONTOLOGY_SOURCE` | Names for the **Fabric Ontology** knowledge base and source (for example `fabric-ontology-kb` and `fabric-ontology-source`). |
| `FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_WORKIQ_SOURCE` | Names for the **Work IQ** knowledge base and source on the same Search service (for example `work-iq-kb` and `work-iq-source`). Use different names from the Ontology pair. |
| `FOUNDRY_IQ_SEARCH_ENDPOINT` | The HTTPS endpoint from the Search resource overview (for example `https://iq-search-example.search.windows.net`). Do not include a knowledge-base path or API key. |
| `IQ_SEARCH_PRINCIPAL_ID` | The **principal (object) ID** under **Identity → System assigned** on the Search resource. It is used for Work IQ federation, not a Foundry application ID. |
| `FOUNDRY_PROJECT_ENDPOINT`, `FOUNDRY_PROJECT_RESOURCE_ID` | Project endpoint/full ARM ID under the approved answer account; approved [track4-agent preparation](track4/README.en.md#foundry-agent-architecture-and-usage) creates/reuses it and saves read-back values. |
| `FOUNDRY_AGENT_NAME`, `FOUNDRY_AGENT_VERSION`, `FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE` | Defaults `iq-demo-track4-native` and `iq-demo-agent-kb`; `track4-agent` pins the version from actual service read-back. |
| `FOUNDRY_MCP_TRANSPORT`, `FOUNDRY_MCP_ENDPOINT`, `FOUNDRY_MCP_CONNECTION` | Default `native`: KB native MCP and project managed-identity connection. No App Service, own server or OAuth apps; no CLI retrieval. `IQ_TRACK4_*` is only for the explicit adapter alternative. |
| `FOUNDRY_IQ_SQL_SOURCE`, `FOUNDRY_IQ_GRAPH_SOURCE`, `FABRIC_SQL_DATA_AGENT_ID`, `FABRIC_GRAPH_DATA_AGENT_ID` | Distinct native Data Agent sources using the existing Lakehouse and GraphModel; preparation saves source names and verified item IDs. |

Choose all four knowledge-base and source names before planning the `search` stage. For reuse, copy the actual names from the existing Search knowledge-base and source lists. For a new service, leave the endpoint and principal ID blank; applying the `search` stage fills them. An existing service must match the configuration required by the setup stage below.

### Track 4 · Single/multi-tenant native Work IQ

These users and apps belong to the **configured M365 demo tenant**, which may be the Azure/Fabric tenant. Once the Search managed identity is ready, follow [native Work IQ setup](track4/README.en.md#cross-tenant-native-work-iq) to confirm enablement, billing, user assignment, and app consent separately. The Track 2 Graph app consent does not substitute for this.

| Setting | What to enter |
| --- | --- |
| `IQ_WORKIQ_ACCOUNT` | Sign-in UPN of the **non-admin demo querying user** assigned to Work IQ and permitted to read samples. Initial sign-in saves the object ID; new single-tenant mode uses the second user's login. |
| `IQ_WORKIQ_ADMIN_ACCOUNT`, `IQ_WORKIQ_AZURE_CONFIG_DIR` (optional) | The UPN and absolute local cache path if using a different M365 administrator or cache for Work IQ. Leave blank to use the existing `m365-admin` settings. |
| `IQ_WORKIQ_PROVISIONING_CLIENT_ID` | **Client ID of an existing provisioning app** with the approved delegated Graph scopes. Apply uses this app with existing administrator browser SSO, or an already approved `WORKIQ_ADMIN_GRAPH_TOKEN` provided only through the process environment. This is not the Track 2 app or the Work IQ query client below. |
| `IQ_WORKIQ_USER_OID` | The querying user's **object ID** from the Entra user list in the M365 tenant, not the Azure user's object ID or a UPN. |
| `IQ_WORKIQ_BILLING_GROUP_ID`, `IQ_WORKIQ_BILLING_POLICY_ID` | The approved single-user security group and policy IDs for [billing automation](track4/README.en.md#work-iq-billing). `setup workiq-billing --discover-ids` saves verified existing IDs. A newly created policy ID is also saved. |
| `IQ_WORKIQ_BILLING_SUBSCRIPTION_ID`, `IQ_WORKIQ_BILLING_RESOURCE_GROUP`, `IQ_WORKIQ_BILLING_REGION`, `IQ_WORKIQ_MONTHLY_CREDITS` | The approved subscription, resource group, billing-geography key, and monthly Copilot Credits cap for a new policy. No values are inherited from Foundry or Search. |
| `IQ_WORKIQ_APP_ID`, `IQ_WORKIQ_CLIENT_ID` | The **application (client) IDs** of the Work IQ API app that exposes `access_as_user` and the public client app used for user sign-in, respectively. |
| `IQ_WORKIQ_API_OBJECT_ID`, `IQ_WORKIQ_CLIENT_OBJECT_ID` | The **app registration object IDs** for the same two apps, not the client IDs or the enterprise application's service principal ID. |
| `IQ_WORKIQ_FEDERATED_CREDENTIAL_ID` | The **ID** of the federated credential on the Work IQ API app that trusts the Search system identity. It is not the credential name or Search principal ID. |
| `IQ_WORKIQ_PREVIEW_ACK` | Enter `acknowledged` only after reviewing Preview billing, governance, data handling, and action risks. This does not enable Work IQ or grant consent. |

The wizard records the existing separate non-admin query user's UPN and object ID at sign-in. The advanced standalone [`workiq-user`](track4/README.en.md#work-iq-demo-user) path can prepare the default `demo` account with the guide's separate approvals. For reuse, specify both verified IDs. Do not put the user's password in `.env`. The subsequent `workiq-auth` stage records app and federation IDs.

### Sign in with dedicated caches

The commands use the `.env` settings, create a missing cache directory, and verify the signed-in tenant and account. No need to retype IDs or paths or source `.env`.

```bash
python3 -m tools.run_demo login azure
```

Use the corresponding M365 sign-in to register a Track 2 app or when you need an admin cache for publisher consent or Track 4 demo user setup.

```bash
# To register a new app
python3 -m tools.run_demo login m365-publisher

# To grant publisher consent or prepare the Work IQ demo user
python3 -m tools.run_demo login m365-admin
```

Both M365 profiles use the same demo tenant. Legacy mode isolates role caches; `single-tenant` shares only the exact same administrator/tenant. Keep the Work IQ query user a separate non-admin with its own cache. Use `python3 -m tools.run_demo login all` to initialize/reuse all available app sessions in the new mode.

- **`m365-publisher` (`IQ_M365_ACCOUNT`)**: The demo publisher, licensed for Teams, SharePoint/OneDrive, and Exchange Online. `setup m365-app` uses this CLI sign-in to register the app. Sample content is published and verified with the publisher's permissions.
- **`m365-admin` (`IQ_M365_ADMIN_ACCOUNT`)**: The administrator who runs `setup m365-consent` to grant delegated Microsoft Graph permissions **to the publisher only**. This account does not publish content, and the consent is neither tenant-wide nor valid for Track 4 native Work IQ.

`login` does not register apps or grant permissions. For non-interactive admin sign-in, set `IQ_M365_ADMIN_ACCOUNT` in advance. If you reuse the app and consent, skip both M365 CLI sign-ins. Sign in as the **demo-tenant publisher** in your default browser, or provide an approved short-lived delegated `GRAPH_ACCESS_TOKEN` in the process environment only. Track 4 uses a separate browser session for its approved querying user. Azure CLI sign-in alone does not supply either app's delegated token.

The scenarios use those verified identities and do not switch to a different subscription or fall back to another user. See [runtime troubleshooting](docs/SETUP.en.md#runtime) for macOS OpenSSL and trusted CA bundles.

<a name="post-login-run"></a>

## 3. Run setup and verification after sign-in

Review the targets, effective folder and channel access, and usage charges, then run from the repository root with `.env` and the local Track 2 config set to the approved targets:

```bash
python3 -m tools.run_demo run --apply --interactive
```

`--apply` authorizes writes to the reviewed targets without another tenant confirmation prompt. `--interactive` permits SSO and one login/MFA recovery for the publisher and configured demo/Work IQ user with unchanged approved scopes. Missing consent blocks without granting permissions. When using approved short-lived Graph tokens instead of browser authentication, keep publisher and demo-user tokens separate.

| Track | Automated after sign-in | Prerequisites |
| --- | --- | --- |
| 1 · Fabric IQ | Deploys and runs the Notebook with all 14 CSVs and materializes the Ontology/GraphModel if the item IDs are missing. Otherwise verifies the existing data without redeploying. | Existing Fabric capacity and workspace, enabled IQ features, and access for the selected account |
| 2 · Work IQ | Uses the approved app to prepare targets and publish samples without completed receipts. Reads/searches existing 60 items without republishing, retrying new-publication indexing up to three times. | Publisher licenses, registered app, delegated consent and reviewed targets. The wizard prepares demo-user consent/sharing after approval. |
| 3 · Web IQ | Reuses the dedicated Foundry deployment and runs public web search and citation checks for three workshop and five demo scenarios. | Existing deployment and inference access |
| 4 · Foundry IQ | Checks existing Search and the planning model, and creates or reuses the Ontology source/base. With the separate Work IQ app, federation, and existing user consent, it prepares the Work IQ definitions and runs the five-source Q1–Q5 scenarios. When Work IQ is blocked, it can probe Ontology separately without passing Track 4. | Approved Search Basic and existing roles, planning and answer deployments, and [Work IQ enablement, billing and user assignment](https://learn.microsoft.com/microsoft-365/copilot/extensibility/work-iq/enable-work-iq) plus separate app consent in the isolated M365 tenant |

`run` does not change Azure roles, Entra grants, or user licenses, and does not create billable Search services, Foundry accounts, or model deployments. Search Basic charges while idle; existing Fabric capacity, model use, and Work IQ queries can also incur charges. Signing in to an empty tenant is not approval for billing or tenant permissions.

The default `run` does not change billing settings. Opt in only after reviewing the [billing prerequisites](track4/README.en.md#work-iq-billing). Set the variables to the approved isolated M365 tenant UUID and pinned query user's UPN.

```bash
python3 -m tools.run_demo run --apply --m365-sso --apply-workiq-billing \
  --confirm-tenant "$APPROVED_M365_TENANT_ID" --confirm-user "$APPROVED_WORKIQ_QUERY_UPN" \
  --ack-preview-and-billing
```

The opt-in records a separate `workiq-billing.json` after Tracks 1–3. If effective billing cannot be verified, Track 4 checks metadata only and the overall run is `incomplete`. This option does not enable Work IQ Preview or grant app consent.

<a name="3-set-up-one-stage-at-a-time"></a>

### One-time approvals and stage-by-stage setup

Run `python3 -m tools.run_demo setup --help` to list the stage names and options without signing in or configuring `.env`. Choose one stage at a time from the table below. Skip stages whose approved resources and local state already exist.

| Order | Stage(s) | Result and prerequisites |
| --- | --- | --- |
| 1 | `fabric` | Uses the existing approved workspace. Uploads the 14 inputs and runtime files, deploys and runs the Notebook, verifies the Ontology, materializes the GraphModel, and fills the item IDs in `.env`. |
| 2 | `m365-app` → `m365-consent` → `m365-targets` → `m365-publish` | Registers the public client, grants approved **publisher-only** delegated Graph consent, creates the private Team and storage targets, and publishes 60 samples. For targets and publishing use `--interactive` with the publisher, or provide an approved short-lived `GRAPH_ACCESS_TOKEN` in the process environment. Check effective folder/channel access before publishing. |
| 3 | `track3-model` / `track4-model` | Optional if reusing deployments. Creates the selected keyless Foundry stack with scoped inference access and quota checks. Track 3 saves an ignored target file; Track 4 fills its `.env` target settings. Each dedicated deployment needs its own resource group. |
| 4 | `search-model` | A/B split mode only: prepares the pinned planner in B's dedicated Foundry group/account without changing A's model settings. |
| 4 | `search` | Needs the Fabric Ontology and ready planning deployment. Creates or reuses the dedicated Search group and Basic service, configures scoped roles, and fills the endpoint and system identity in `.env`. |
| 5 | `workiq-user` | Creates the non-admin `demo` account in the isolated M365 tenant or reuses the pinned identity. Opt in to five SharePoint file read grants or assignment of an existing approved seat. |
| 6 | `workiq-billing` | Checks effective billing for the query user. `--discover-ids` reads and saves existing group and policy IDs locally. Separate apply approval allows policy reuse or creation and links the approved single-user group. |
| 7 | `workiq-auth` | `--check-existing` audits billing, query-user assignment, activation, and app consent in the **M365** tenant. Apply verifies effective user billing before preparing the apps and Search federation. Activation, policy group linking, and consent writes each require explicit opt-in. |
| 8 | `knowledge` | After billing/apps/consent/federation are ready, creates or verifies one new KB containing Fabric Ontology, Work IQ and Web sources. Legacy configurations alone retain two source-only KBs. |

After configuring the environment and signing in, use a stage name such as `fabric` to preview its plan. Without `--apply`, setup does not write to services. The Fabric plan reads the selected workspace.

```bash
python3 -m tools.run_demo setup fabric
```

Review the targets, recipients, permissions, and charges before applying only the stages you need, one at a time. `--apply` reads the stage's tenant from `.env` and displays it. Verify the target and answer `y` to continue. For non-interactive use, `--apply` still requires the independently verified exact UUID in `--confirm-tenant`.

```bash
python3 -m tools.run_demo setup fabric --apply
python3 -m tools.run_demo setup m365-app --apply
python3 -m tools.run_demo setup m365-consent --apply
python3 -m tools.run_demo setup m365-targets --apply --interactive
python3 -m tools.run_demo setup m365-publish --apply --interactive
python3 -m tools.run_demo setup track3-model --apply
python3 -m tools.run_demo setup track4-model --apply
python3 -m tools.run_demo setup search --apply
python3 -m tools.run_demo setup workiq-user
python3 -m tools.run_demo setup workiq-billing
python3 -m tools.run_demo setup workiq-billing --discover-ids
python3 -m tools.run_demo setup workiq-auth --check-existing
python3 -m tools.run_demo setup workiq-auth --apply --ack-preview-and-billing
python3 -m tools.run_demo setup knowledge --apply
python3 -m tools.run_demo setup track4-agent --apply --confirm-tenant "$APPROVED_M365_TENANT_ID"
```

Review the `workiq-user` plan's tenant and UPN, then run the [demo user apply command](track4/README.en.md#work-iq-demo-user). `--share-samples` with `--apply` grants read access only to the five Q1–Q5 files. Without `--apply` it just checks those permissions. File grants do not replace a SharePoint license or Work IQ billing assignment.

Read-only `workiq-billing` and `workiq-auth --check-existing` use the isolated M365 admin session without requiring Azure subscription-list access. A billing-read `403` leaves policy state unknown; it is not evidence that no policy exists. Use the [billing apply command](track4/README.en.md#work-iq-billing) to create or assign a policy and the [Work IQ auth setup](track4/README.en.md#automatic-search-and-knowledge-base-setup) for missing Preview activation or separate app consent. `workiq-auth` itself does not create spending policies.

Track 2 publisher consent does **not** substitute for `WorkIQAgent.Ask` or `access_as_user`. Set `IQ_WORKIQ_PREVIEW_ACK=acknowledged` only after reviewing activation, billing, assignment, consent, and Preview risks. The setting does not prove eligibility. Work IQ Preview may perform actions and process data outside the Azure compliance boundary; a prompt cannot enforce read-only behavior or restrict the service to workshop folders.

Preserve the ignored Track 2 configs, app/provisioning state, and publication receipts by tenant. Setup does not overwrite existing publisher config or resume writes from legacy unbound receipts. If a cloud operation fails or times out, inspect state before retrying against the same approved target. Do not republish to validate existing content.

<a name="4-verify-live-and-review-the-evidence"></a>

## 4. Verify and review the evidence

```bash
# Verify Tracks 1–3 and check Track 4 metadata only; this does not establish overall success.
python3 -m tools.run_demo verify --interactive

# After native Work IQ Preview approval and knowledge-base setup: all five evidence sources for Q1–Q5.
python3 -m tools.run_demo verify --interactive --include-native-workiq
```

`verify` does not provision, publish, or change permissions. Track 1 compares every raw SQL table row (including duplicates and nulls) with the original CSVs, compares metric values on all five queries, and runs all five GQL queries. Track 2 checks publication and configured demo-user Search including Teams; Outlook uses the publisher mailbox. Track 3 uses its dedicated target file by default; `--track3-config PATH` selects another approved file, or `--shared-foundry` explicitly selects the `.env` deployment. Track 4's `ready` means metadata only; `--include-native-workiq` requires all five sources and valid citations for every scenario. Public web queries never receive Fabric rows, M365 content, or internal identifiers.

Both commands write per-track results and `verification.json` under `outputs/verification/<UTC-run-id>/`. `run` adds setup status. Follow the report reference in `track4.json` for Search definition checks and Work IQ blockers. Independent tracks still run when one is blocked; a blocked, incomplete, or metadata-only run exits nonzero. Keep reports private and review original citations and permissions before presenting.

See [validation history](docs/VALIDATION.en.md#post-login-verification) for earlier runs. Those records reflect their own accounts, policies and verification scope, not a rebuild or successful execution of today's stricter verification.

</details>
