# Demo wizard

[한국어](README.md) · **English**

The default unattended wizard uses `python3 -m wizard --plan` to preview and `python3 -m wizard` to verify saved configuration. It requires `.env` and prepared authentication; it does not initialize, sign in, or deploy. `python3 -m wizard.dev` remains a compatibility entry point. Both wizards share a lock.

## Interactive backup wizard

The original interactive setup and saved progress remain available explicitly; no personal JSON file needs to be prepared:

```bash
python3 -m wizard.backup
python3 -m wizard.backup --plan
python3 -m wizard.backup --plan --lang ko
python3 -m wizard.backup --status
python3 -m wizard.backup --m365
python3 -m wizard.backup --resume
python3 -m wizard.backup --resume --relogin
python3 -m wizard.backup --resume --review-billing
python3 -m wizard.backup --resume --review-consent
```

`--lang` applies only to `--plan`: `ko` translates the full flow, four tracks, administrator prerequisites and execution guidance; `en` is the default. Language selection is not saved and does not change the live sign-in/deployment wizard.

Running this checkout's `wizard/__main__.py` by absolute path invokes the default unattended wizard. The backup requires Python 3.10+, macOS/Linux, Azure CLI, and an interactive terminal for real browser sign-in. Its `--plan` describes setup and verification for all four tracks and the manual gates, without writes or service calls; `--status` reads saved local progress, not live service readiness.

The wizard checks runtime imports and an existing root `.venv`. If dependencies are missing, it offers to create `wizard/.state/runtime` and install the declared `requirements.txt` there, only after approval. System Python packages are not changed. Native SQL driver OS dependencies require the [runtime installation instructions](../docs/SETUP.en.md).

On macOS, the wizard automatically discovers the installed Homebrew `openssl@3` prefix, checks both `libssl.3.dylib` and `libcrypto.3.dylib`, and passes `DYLD_LIBRARY_PATH` to runtime probes and setup/verification children, displaying the selected path. **No environment-variable prefix is needed on the wizard command.** Existing nonempty `DYLD_LIBRARY_PATH` settings are preserved; shell/system configuration, `.env`, and progress files are not changed. Failed Homebrew discovery or an incomplete installation stops before setup without automatically installing anything. Macs without Homebrew retain existing library search paths with a notice. Integrated verification and standalone SQL entry points share this helper; follow the runtime instructions for non-Homebrew installations. Linux behavior and SQL TLS verification are unchanged.

## Flow

| Step | Behavior |
| --- | --- |
| Runtime | Check Azure CLI/runtime imports, automatically configure macOS Homebrew OpenSSL paths, and run the existing offline integrity check |
| Identities | Initially pin administrator/existing non-admin query UPNs; automatically reuse/prepare CLI and available app sessions with existing workflow scopes. Unregistered/pending-consent apps are `deferred`. Only identical administrator roles share CLI caches; query/app caches stay separate |
| Topology | New default: the administrator's single M365 tenant. For legacy bindings with the same administrator, login offers a reviewed change plan and requires `MIGRATE <tenant-UUID>` before an external backup and local-only migration. Cloud resources/publications remain intact |
| Workspace | Single tenant: select an enabled administrator-tenant subscription (name/UUID), dedicated group, F2 name, region and new workspace name. Final approval runs provider → group → ready F2 → workspace creation/assignment → Fabric items. Legacy mode selects an existing active capacity-backed workspace |
| Work IQ | Explain initial admin consent; choose a new capped policy, existing dedicated group/policy IDs, or unchanged read-only reuse of the query user's effective policy. Preserve a new group name in private wizard progress |
| Providers | Audit selected A/B/billing subscriptions; require approval and tenant UUID confirmation (Enter keeps the displayed saved UUID) before registering only required providers. Registration does not allocate model quota |
| Deploy/verify | Show targets, subscriptions, eastus, costs, sharing and automatically allowed native consent; choose optional purchased-license assignment; accept deployment approval with Enter or `DEPLOY` and tenant UUID confirmations with Enter to keep the displayed saved UUID; include missing Work IQ activation/consent after billing verification |

Final setup prepares approved Fabric/M365/model/Search/Work IQ resources plus **remote Prompt Agent → native MCP → five-source KB including SQL/Graph Data Agents**, and **all four live-track checks**. After `knowledge`, approved `track4-agent` creates/reuses the project/system identity, minimum roles and native connection under the existing answer account and saves read-back values. No App Service, own MCP server or OAuth apps are created. The old three-source KB stays; direct SQL/GQL is diagnostic-only. Native grounding alone does not complete strict source/metric verification, and Work IQ assertion forwarding remains unverified. See [usage](../track4/README.en.md#foundry-agent-architecture-and-usage). Offline/partial success never completes the wizard.

New managed billing may select an existing or new Azure resource group. Input review reads the exact M365 subscription and RG; approved deployment creates an absent RG in eastus before the new policy and verifies it. HTTP 403 is never treated as missing. Existing-effective policy reuse still prohibits RG/policy/group writes. Initial application trust, admin consent, MFA, Fabric tenant settings and actual CU quota remain separate prerequisites.

**No precreated Fabric resource group/capacity is required.** The pinned administrator session registers `Microsoft.Fabric` in the selected subscription, creates the absent dedicated resource group and Azure F2 with that administrator as capacity admin, verifies Active readiness in Azure and Fabric, then creates/assigns the new workspace. Verified IDs are saved to `.env`; subsequent data, Ontology and Graph setup reload those bindings. Fabric may use a different subscription **in the same administrator tenant**, without moving model/Search or M365 billing targets. Its region is selected separately (`eastus`, `centralus`, etc.); F2 regional availability is checked before creation. Model/Search retain the existing eastus path.

Target selection makes no cloud writes; **only final paid-deployment approval** starts creation. Created IDs and pending requests pin the target for reconciliation. Untagged shared resources such as `rg-iq-fabric/f2fabric` and `iq-workspace` are never overwritten/resized; use dedicated names for the new capacity. CU quota, workspace-creation permission, `Workspace.ReadWrite.All`, Fabric/IQ Preview tenant settings and MFA remain real deployment prerequisites, not bypassed checks.

**Fabric CU quota:** A new F2 requires **at least 2 available CU** in the selected subscription/region's actual `CapacityQuota`. Before creating a group/capacity/workspace, setup reads the Fabric usage API's limit and usage and blocks if insufficient. Listed F2 SKU availability can still accompany zero CU quota. Request a quota increase for the same subscription/region through [Azure Fabric quotas](https://learn.microsoft.com/en-us/fabric/enterprise/fabric-quotas), then use `--resume`. Reusing a verified existing F2 requires no additional 2 CU. The wizard never substitutes another region/SKU/subscription or automatically increases quota.

Azure/M365/Search tenant confirmations for provider registration and deployment show the saved UUID as a `[default]`: **press Enter to keep it unchanged**. Typing a different UUID pauses without modifying the configuration. **Deployment approval defaults to `[DEPLOY]`; pressing Enter approves the displayed targets, costs, Preview risks and selected options.** Use `q` to pause; other approval values are rejected. Settings changed since the previous run still require explicit `REVIEW`, and settings changed during confirmation still block before execution. `REVIEW` and bootstrap `CONSENT ...` must still be typed explicitly.

The wizard automatically allows Work IQ Preview activation and native administrator/query-user consent without separate `[y/N]` questions, displaying the allowed scope. Native consent covers the demo API app's `WorkIQAgent.Ask` (tenant-wide admin consent) and the pinned query user's `access_as_user` (user-specific consent). **The allowed notice is not proof of an actual grant.** After `DEPLOY` and tenant confirmation, setup verifies the approved effective billing policy, adds missing activation/consent, and reuses exact existing configuration. Actual results appear as `created`/`verified` in `apiConsent` and `clientConsent`. Administrator authority and service eligibility remain required; billing failures, disabled services and conflicting existing grants are not bypassed. Provisioning-app bootstrap consent and license assignment retain separate approval. Direct `tools.setup_demo` execution still requires the existing `--enable-workiq --grant-workiq-consent` options.

**Initial app-session preparation:** Single-tenant login automatically runs `login all` instead of an optional refresh question, grouping available apps' existing approved workflow scopes. Unregistered apps and explicit missing-consent responses appear as `deferred` and proceed to reviewed preparation, without ignoring wrong identity/client/policy errors. `m365-session` follows publisher consent before Fabric creation; `workiq-session` follows native app/consent/federation preparation; `query-session` prepares Track 2 query authentication after `--prepare-m365` user consent/sharing review. Failed checkpoints stop and resume at that stage. Apps depending on a not-yet-created Search identity are never reported initially authenticated.

**Legacy Track 2 app reuse:** Approved full setup's `m365-app` stage adds and verifies only `Chat.Read` when every other declaration and setting matches. App/client/service-principal IDs, redirects and other permissions stay unchanged; this stage does not grant consent. The subsequent approved `m365-consent` stage extends the same publisher `Principal` grant ID only when `Chat.Read` is its sole missing scope. Other-user and tenant-wide grants are not changed; other permission differences or detected concurrent changes stop execution. Resume an earlier `m365-app` failure with `python3 -m wizard.backup --resume`, without deleting settings or caches.

**Publisher/query-user SSO recovery:** Subsequent calls first reuse OS-encrypted app/tenant/user caches under `IQ_MSAL_CACHE_DIR` and silent refresh. Noninteractive M365 calls also use prepared caches. Only genuine `login_required` or session/MFA interaction requirements trigger one browser-session reuse attempt, **without forced account selection**. Complete policy-required sign-in/MFA as `IQ_M365_ACCOUNT` for publication and `IQ_WORKIQ_ACCOUNT` for query. Missing consent, denied policy, wrong account/tenant, cancellation and failed recovery are not bypassed; there is no plaintext fallback or administrator-token substitution. Cancel new permissions-consent pages and review them separately. `python3 -m tools.run_demo login apps --silent` never opens a browser, even with wizard flags. Outside the wizard, explicitly permit needed recovery with `tools.run_track4_demo --interactive`, `tools.verify_m365 --interactive`, or integrated `tools.run_demo verify/run --interactive`. CLI sign-in and metadata checks do not prove app authentication.

**M365 verification coverage:** The configured `IQ_WORKIQ_ACCOUNT` (currently AdilE) checks Teams Microsoft Search and SharePoint/OneDrive search. Publication read-back and Outlook search use the publisher mailbox. **Access-control features and access-denial/security-trimming validation are not implemented in this demo.** No additional test account is required; Microsoft's underlying authentication and permissions still apply. Standalone `tools.verify_m365` remains read-only.

**Web IQ response failures:** `responseDiagnostics` records the response ID, status, `incompleteReason`, error code and token usage. `content_filter` stops without retrying or relaxing filters: ask the Foundry administrator to review the response ID and deployment content policy. `max_output_tokens` includes reasoning tokens and does not automatically increase the budget. Only a `failed` response with `server_error`/`rate_limit_exceeded` receives one additional identical attempt, which may incur additional usage charges. Existing HTTP retries and citation gates remain, and `responseAttempts` preserves the history. Diagnostic fields exclude raw error messages, partial answers and reasoning content.

Use `q` at wizard prompts or Ctrl+C to pause. Delegated tool prompts retain their own instructions; use Ctrl+C to stop them. Failure stops progress without rollback/deletion or fallback subscriptions.

## Run only M365 acceptance in the wizard

With existing publication and tenant-bound app/publication receipts, run from the repository root:

```bash
python3 -m wizard.backup --m365
```

This mode does not rerun Fabric, model/Search provisioning, Work IQ billing or Track 4. It preserves full-wizard progress and the failed-stage cursor, saving separate evidence in `wizard/.state/m365-<run ID>.json`.

| Order | Guided action |
| --- | --- |
| 1 · Demo user | Automatically select existing `IQ_WORKIQ_ACCOUNT` (currently AdilE), checking any configured object-ID pin. No additional UPN prompt |
| 2 · Consent | Authenticate the administrator through the existing provisioning app. Display missing `Chat.Read` declaration, publisher scopes and demo-user read scopes; require typed `CONSENT <Track 2 client ID>` for additions |
| 3 · Sample sharing | Authenticate publisher and review existing targets. Only typed `SHARE <demo UPN>` approves all six document folders (three per drive) and all seven shared channels |
| 4 · Actual checks | Save `queryUpn` automatically; check publication reads and Q1–Q5 Microsoft Search including Teams against the service |

The initial provisioning app needs already approved `User.Read`, `Directory.Read.All`, `Application.ReadWrite.All`, `DelegatedPermissionGrant.ReadWrite.All`, and an authorized administrator role. Bootstrap trust and MFA are not bypassed. The Track 2 app must match the full-demo configuration or its **legacy configuration missing only `Chat.Read`**. Other app/redirect/permission conflicts are never automatically repaired. Only pinned-user `Principal` grants are created/extended; existing user scopes and tenant-wide/other-user grants are preserved.

The seven channels are `cs-tier2`, `logistics`, `inventory`, `payments`, `campaign-ops`, `leadership-briefing`, and `data-quality`. Collections `General`, `Leadership`, and `DataQuality` organize content; they are not different access policies. Existing physical folder names `Participants`, `Leaders`, and `Data-Stewards` remain to preserve targets and receipts, but all are shared with the same demo user. Broader existing access is neither rejected nor revoked. No user creation, license purchase, republishing, content edits or receipt resets.

Actual service state and local configuration are reread before consent/sharing writes. On partial failure or lost responses, rerun the same command: existing grants/shares are checked and reused. Index/permission propagation delays and service errors remain `incomplete`; prepared resources alone never establish `verificationPassed` or full-demo success. After reviewing results, continue the full wizard with `python3 -m wizard.backup --resume`.

The full wizard passes `tools.setup_demo --prepare-m365` to guide this preparation before final verification. Direct `tools.setup_demo` users opt in with that flag. All four live tracks must still pass.

## Administrator prerequisites

Use an enabled Azure subscription with approved provisioning/role-assignment permissions, Fabric licensing/capacity/IQ Preview, a licensed M365 Teams/SharePoint/OneDrive/Exchange publisher, and a separate existing non-admin query user. Initial Work IQ activation requires an authorized Global Administrator. Initial password changes and browser sign-in remain human actions. The wizard never purchases subscriptions or licenses; Azure Fabric F2 capacity is created only after final approval of the displayed paid target. Search uses Basic because it has no F2 SKU. Optional assignment accepts an explicitly approved already-purchased SharePoint SKU.

Prepare the **initial provisioning app** in the [Entra admin center](https://entra.microsoft.com/):

1. Create a dedicated single-tenant app registration.
2. Configure Mobile and desktop with the `http://localhost` redirect URI; do not create a client secret.
3. Review and grant these Microsoft Graph **delegated** permissions as an authorized administrator.
4. Enter the application/client ID, not an object ID or the separate Track 2 or later Work IQ API/query app IDs.

The provisioning app uses browser authentication with a registered localhost URI. [`isFallbackPublicClient`](https://learn.microsoft.com/en-us/graph/api/resources/application?view=graph-rest-1.0#properties) is a fallback for flows where the redirect URI cannot determine the client type, so `null`/`false` alone does not block this flow. The consent tool still checks the single tenant, pinned app and registered `publicClient.redirectUris`; it does not enable fallback or change app settings.

| Delegated scopes | Purpose |
| --- | --- |
| `User.Read`, `Directory.Read.All`, `Application.ReadWrite.All` | Provisioning identity/directory/apps |
| `User.ReadWrite.All` | New-user creation or writing license `usageLocation`; not requested for pinned existing AdilE reuse |
| `CopilotCostManagement-Policy.Read.All`, `CopilotCostManagement-UserData.Read.All` | Effective policy/user billing reads, including read-only reuse |
| `CopilotCostManagement-Policy.ReadWrite.All`, `CopilotCostManagement-Assignment.ReadWrite.All` | Only for policy creation/group linking |
| `Group.ReadWrite.All` | Only for a new single-query-user security group |
| `DelegatedPermissionGrant.ReadWrite.All` | Subsequent native consent writes automatically allowed by the wizard |
| `LicenseAssignment.ReadWrite.All` | Only when assigning an approved, already-purchased license SKU |

This bootstrap consent is not silently granted. Saving inputs or adding **API permissions** does not establish actual consent; setup independently checks scopes, administrator, user and billing policy.

### Prepare missing consent with a script

Automation requires an existing isolated M365 administrator Azure CLI session whose client separately has approved `DelegatedPermissionGrant.ReadWrite.All` (or higher `Directory.ReadWrite.All`), plus an authorized Entra directory role. **The recipient app cannot approve its own permissions.** Initial app registration/public-client settings, administrator role/PIM activation, initial trust, MFA and Conditional Access remain administrator gates. Missing authority or expired sign-in stops without starting new bootstrap consent/sign-in.

First **read actual grants and missing scopes** without changing configuration or consent:

```bash
python3 -m wizard.consent --include-native-consent
```

If the app is not yet pinned in `.env`, add `--client-id <UUID>` for the registered public provisioning app. To explicitly prepare consent and continue a stopped wizard:

```bash
python3 -m wizard.backup --resume --review-consent
```

Select the setup options, including optional purchased-license assignment; subsequent native consent is automatically allowed. The review derives scopes from the actual stage helpers and saved billing mode; it displays tenant, administrator, client, `requiredScopes`, `existingAdministratorScopes`, `existingTenantWideScopes`, and **`missingScopes`**. This provisioning-app bootstrap consent is separate: only typing `CONSENT <displayed provisioningClientId>` approves its additions. Existing receipts and the failed-stage cursor are preserved. Deployment approval (Enter or `DEPLOY`) and tenant UUID confirmation remain separate. Do not combine with `--review-billing`. For a historically completed wizard, use the separate command instead.

To apply consent without resuming deployment:

```bash
python3 -m wizard.consent --apply --confirm-tenant <M365-tenant-UUID> --include-native-consent
```

`--include-native-consent` adds authority to record subsequent Work IQ grants; `--include-license-assignment` adds the optional purchased-SKU assignment scope; `--include-group-creation` adds managed billing-group creation scope. Review only selected options. Existing-effective billing does not request new policy/assignment/group write scopes. This command does not assign licenses or create policies, groups, or downstream apps.

Additions are **`Principal` consent for the pinned administrator**, never new tenant-wide consent. Existing tenant-wide/other-user grants remain untouched, and extending the administrator's own grant retains its existing scopes. Application `requiredResourceAccess`/API-permission declarations are not overwritten. Declared permissions and actual grants can therefore differ; inspect the output and Entra **Enterprise applications → the app → Permissions** for actual grants. Do not blindly regrant tenant-wide consent with an incomplete declared-permission list.

State is reread immediately before writing; changed grants/app configuration block the write. Actual grants are verified afterward. Do not edit the same app's consent concurrently through another administrator/tool: Graph scope updates write a merged list, not a global transaction. Failed/ambiguous writes are not immediately retried. Inspect actual state with the read-only command before rerunning; already-satisfied grants are reused. The command shares the checkout's wizard lock and does not save/reset `.env`, progress reports, tokens, or secrets.

**`AADSTS50058` despite administrator login:** Azure CLI caches and provisioning-app sessions are separate. If encrypted-cache refresh still requires policy-mandated interaction, the terminal shows the tenant, administrator, client and unchanged scopes. **The wizard attempts browser-session reuse once without a `[y/N]` question or forced account selection.** Complete required sign-in/MFA as the displayed administrator (`IQ_WORKIQ_ADMIN_ACCOUNT`, otherwise `IQ_M365_ADMIN_ACCOUNT`). Direct tools retain the confirmation question. Recovery authorization remains process-only, never saved to `.env` or progress. Cancel new **permissions-consent** pages and review them separately in Entra or with the explicit preparation command above. Missing consent, denied policy, wrong administrator/tenant, missing scopes and failed recovery are never bypassed. `--silent` cache misses fail without browsers; tokens never enter plaintext storage and existing caches are not cleared.

Successful cached MSAL responses may omit `id_token_claims`. Access-token tenant, Graph audience, issuing client, expiry and required scopes, plus the actual Graph administrator, are still checked; missing ID-token metadata alone does not require sign-in. Present ID-token metadata must also match the tenant. If an older version stopped on this error, update and run `python3 -m wizard.backup --resume` without deleting caches.

For a **new policy**, prepare an enabled **M365-tenant** Azure billing subscription, an existing approved resource group, billing geography such as `UnitedStates` (not Azure region `eastus`), and an explicitly approved positive monthly Copilot Credits limit. If the resource group does not exist, create it in Azure Portal after selecting the M365 tenant and approved billing subscription, then resume. B's Search subscription is not substituted. A credits limit is not a total Azure spending cap.

**Reuse an existing effective policy unchanged:** select **3** at step 4's `Work IQ billing` menu. Graph reads the selected user's actual allowed Work IQ decision and displays the effective policy ID/name, audience, monthly/per-user limits, services and billing target. `All users`, multiple services and `No limit` are supported for read-only reuse, with approval of the displayed scope/costs. **The freshly reviewed policy UUID appears as the `[default]`; press Enter to approve** or type that same UUID. IDs are never hardcoded or substituted from stale settings. A different UUID or `q` stops; changed policy details after confirmation block saving and require review. No new subscription/resource group/monthly limit/dedicated group input or creation is needed.

Approval saves `IQ_WORKIQ_BILLING_MODE=existing-effective`, the policy ID and a SHA-256 of the review in `.env`, including the user and tenant context. Full setup rechecks the live decision at billing and before Work IQ app configuration. Changed policies/targets/audiences/limits block progress. Use `python3 -m wizard.backup --resume --review-billing` to revisit step 4; prior report files remain preserved but cannot establish completion for the new approval. No billing policies, groups, memberships, assignments, limits, existing Azure billing resources or their providers are changed. Other demo provisioning, app consent and real queries still need separate approval and can incur costs.

Unlimited settings remain unlimited, and overlapping policies can give the user a higher limit; reuse does not establish a new spending cap. Choice 2 retains ID reuse for the managed **capped Work IQ-only policy + single-query-user group** path. Missing IDs/HTTP 403 do not establish absence; failures, denials and incomplete decisions never fall back to creation. Reconcile pending writes against the service; never clear reservation IDs to repeat ambiguous creations.

The existing verified eastus recipe and exact model/version/SKU/capacity checks remain unchanged. Unsupported regions, Preview restrictions and quota shortages require administrator/service action, not silent substitutions.

## Files and recovery

All wizard-specific code, documentation, tests, and ignored runtime files live here:

```text
wizard/
  __main__.py
  cli.py
  consent.py              # reviewed, explicitly approved provisioning-client consent
  state.py
  tests/
  README.md
  README.en.md
  .gitignore
  .state/                 # ignored, directory 0700; progress/report files 0600
    progress.json
    wizard.lock
    runtime/              # optional approved virtualenv
    setup-.../setup.json
```

For compatibility, shared configuration remains in root `.env`, existing service/publication receipts keep their established paths, and live evidence remains under existing locations such as `outputs/verification`. Authentication caches stay **outside the checkout**; only identical administrator/tenant CLI roles share a cache in new mode, with other users/apps isolated. Progress contains no tokens, passwords, API keys, or client secrets.

Existing configuration is never reset. Use a fresh checkout/worktree for entirely different accounts. Unset demo process overrides, including `IQ_*`/`AZURE_CONFIG_DIR`, before starting; do not source `.env`.

Resume reconciles the recorded setup receipt and restarts the failed service stage, with fresh deployment approval. Changed `.env` requires `REVIEW` and re-review from login; historical success is not reused for new settings. A second wizard cannot run concurrently.

Older versions that stopped with `Azure CLI did not return JSON` immediately after provider registration tried to parse a successful empty registration response as JSON. The corrected version runs registration without output, then polls a separate query until `Registered`. The request may already have reached Azure: keep caches/progress and use `python3 -m wizard.backup --resume`. Registered providers are reused, and `Registering` providers are waited on without resubmitting registration. Empty/malformed query responses and actual command failures still stop explicitly.

Older versions reporting `Cannot verify the existing Azure CLI profile; sign in separately before running.` at `workiq-auth` could reject a valid `azureProfile.json` containing a UTF-8 BOM. The corrected reader accepts UTF-8 with or without a BOM while preserving tenant, account and enabled-subscription checks. Resume this encoding failure with `python3 -m wizard.backup --resume`; no new login or cache deletion is needed for it. Profile files and authentication caches are not rewritten. Missing files, malformed JSON and actual identity mismatches still block.

Older versions reporting `The live file and local workshop document bodies differ` at `workiq-user` compared published `csv-reconciled-v1` documents with uncorrected originals. Validation now applies the publisher's same correction transform before comparing all five sample bodies. With current-version receipts and documents, use `python3 -m wizard.backup --resume` from the failed stage without republishing or granting more consent. Source documents and receipts remain unchanged. Old/unversioned receipts and genuine corrected-body mismatches still block before sharing; inspect the actual file/target rather than deleting receipts to republish.

Ambiguous workspace creation is recorded before POST. Resume only offers matching tenant/name/capacity for reconciliation, never repeats POST automatically. Ask the Fabric administrator to confirm the actual result if no matching workspace appears. Do not delete progress to retry an ambiguous write.

## No-input development and authorization diagnostics

Use `python3 -m wizard … </dev/null` without altering interactive progress/settings. Pause an input-waiting original wizard with `q` first. `--plan` only prints commands without service calls. Ordinary access commands read actual targets/roles, without writes until `--apply`.

```bash
python3 -m wizard fabric-query-access --onelake-tables </dev/null
python3 -m wizard fabric-query-access --onelake-tables --apply </dev/null
python3 -m wizard fabric-query-access --sql-security-check </dev/null
```

Default authorization remains Viewer-only. `--onelake-tables` adds a Tables-only read role on the single SQL source Lakehouse; `--refresh-sql-metadata --apply` explicitly performs maintenance without recreating tables. `--sql-security-check` inspects both actual callers' SQL permission functions and existing security/history metadata, not business rows or native questions. See [scope/operator prerequisites](../docs/SETUP.en.md#fabric-query-access). Metadata recovery and administrative checks do not complete native SQL or the full demo.

This check also compares SELECT, VIEW DEFINITION and visible column counts for all 14 selected tables. `track4-internals` only initializes/lists tools on the published Fabric MCP, without calling a tool. The separate `track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only-view-definition --sql-probe order-count --apply </dev/null` temporarily grants object-level VIEW DEFINITION, confirms the actual user's permissions, invokes the original native question, then restores temporary VIEW DEFINITION grants/all five sources. Fabric's automatically initialized SQL user/CONNECT can remain afterward. Ordinary execution never runs this control.

`python3 -m wizard fabric-mcp-permissions </dev/null` directly sends the fixed SQL permission diagnostic to the same published Fabric Data Agent as both pinned users. Responses can leave the Fabric boundary; only error indicators and an excerpt restricted to generic allowlisted words, not the original response, are saved. Service-side execution records may be created. This comparison neither proves nor replaces Foundry/Search native execution.

## Development checks

```bash
python3 -m unittest discover -s wizard/tests -q
python3 -m tools.run_demo check
```

These checks do not sign in, register providers, grant consent, enable billing, or provision resources.
