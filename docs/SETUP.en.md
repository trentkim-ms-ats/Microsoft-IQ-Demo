# Demo environment setup

[한국어](SETUP.md) · **English**

Use the [repository README](../README.en.md) for the ordered setup and verification commands. This page documents access requirements and troubleshooting. The demo has no offline-simulation mode: present results only from the current Fabric, Microsoft 365, or Foundry invocation.

**Guided full setup:** run `python3 -m wizard.backup` from the repository root for sign-in through deployment/live verification, or `python3 -m wizard.backup --resume` to continue. Dedicated implementation, tests, documentation and manual approval instructions live in the [CLI wizard folder](../wizard/README.en.md).

<a name="fabric-query-access"></a>

## Fabric read access for the existing query user

Foundry project roles and Search managed-identity permissions do not grant Fabric data access. **Workspace membership is not the only option:** share the published Data Agent and Lakehouse/required tables individually when narrower access is needed. This demo uses multiple sources in one dedicated workspace, so an explicitly authorized helper grants the existing query user **Viewer, the lowest workspace role**.

The [official workspace role matrix](https://learn.microsoft.com/fabric/fundamentals/roles-workspaces) gives Viewer SQL analytics endpoint **ReadData**, but not Spark/OneLake **ReadAll**, item modification/deletion, Notebook execution or user management. It covers **all current/future workspace items**, broader than individual item sharing. It does not bypass RLS/CLS, source policies, separate Graph/OneLake permissions, licensing or capacity requirements. For narrower access, review [Data Agent and underlying-source sharing](https://learn.microsoft.com/fabric/data-science/data-agent-sharing). **Default behavior remains Viewer-only**: OneLake roles and SQL metadata change only with the explicit options below. No option changes SQL GRANT/REVOKE/DENY or access mode.

Saved `FABRIC_WORKSPACE_ID`, `IQ_WORKIQ_USER_OID`, `IQ_WORKIQ_ACCOUNT` and separate sign-in caches must match the intended demo. The operator needs **Member or Admin** in that workspace and the [add-role API's](https://learn.microsoft.com/rest/api/fabric/core/workspaces/add-workspace-role-assignment) `Workspace.ReadWrite.All` or existing legacy CLI delegated authorization. No new consent, sign-in or administrator role is acquired automatically.

```bash
# Inspect saved target/current direct role without writes
python3 -m wizard fabric-query-access </dev/null
# Add Viewer for that one authorized existing user and read roles back
python3 -m wizard fabric-query-access --apply </dev/null
# Recheck user source metadata and original five-source Q1
python3 -m wizard track4-internals </dev/null
python3 -m wizard track4 --scenario Q1 </dev/null
```

Implementation: `tools/provision_fabric_query_access.py`. It matches the signed-in query token's tenant/object ID to saved settings, verifies the exact workspace and reads all role-list pages before POSTing `principal.type=User`, `role=Viewer` only when no direct role exists. Existing Viewer/stronger roles are preserved; reruns neither duplicate nor upgrade/downgrade assignments. It does not remove inherited group access or minimize all effective permissions. It verifies both the creation response and role-list readback, without automatically retrying uncertain writes. Rerunning starts with the actual role list. Private results go to `outputs/dev-wizard/<run>/fabric-query-access/access.json`, excluding tokens and other users' role lists.

### Optional OneLake table reads and SQL administrative diagnostics

If Viewer still sees zero OneLake tables or order Delta metadata returns 403, plan/apply the **separately authorized read scope**. `--onelake-tables` grants `Read` only on the entire **`Tables` path (current/future tables) of the one Lakehouse** already bound to the SQL Data Agent. It adds no `Files`, item `ReadAll`, Write or Contributor/Admin. `IQDemoQueryTablesReader` contains only the pinned query user; existing `DefaultReader` and other roles are preserved.

```bash
# Plan table access, then explicitly apply the approved role
python3 -m wizard fabric-query-access --onelake-tables </dev/null
python3 -m wizard fabric-query-access --onelake-tables --apply </dev/null
# Optional maintenance plan/apply: only 14 workshop tables on the bound SQL endpoint
python3 -m wizard fabric-query-access --refresh-sql-metadata </dev/null
python3 -m wizard fabric-query-access --refresh-sql-metadata --apply </dev/null
# Read-only administrative inspection: no --apply; not a native-question fallback
python3 -m wizard fabric-query-access --sql-security-check </dev/null
```

Table grants use the [single-role API](https://learn.microsoft.com/rest/api/fabric/core/onelake-data-access-security/create-or-update-single-data-access-role) with `preview=true`, conflict policy `Abort` and the supplied ETag. They never replace the whole role set; a same-named role with different grants/members blocks execution. Exact role/preservation readback is required; reruns reuse it without writes. The successful read grant is persistent, not deleted after a trial. The operator needs permission to manage that OneLake security role.

`--refresh-sql-metadata` runs the supported [SQL endpoint metadata refresh](https://learn.microsoft.com/rest/api/fabric/sqlendpoint/items/refresh-sql-endpoint-metadata) with `recreateTables=false`. It validates the existing bound endpoint and all 14 table outcomes, including long-running operations. The operator needs that API's Contributor-or-higher item access and `Item.ReadWrite.All` or existing legacy delegated authorization. **It does not grant those management rights to the query user.** Refresh requires explicit selection each time; it does not prove security-role synchronization or native SQL recovery.

`--sql-security-check` uses the existing SQL driver and each actual caller's separate SQL token for `SUSER_SNAME`, `DB_NAME`, order/payment `HAS_PERMS_BY_NAME` and `IS_ROLEMEMBER`. It also compares SELECT, VIEW DEFINITION and visible catalog column counts for all 14 selected workshop tables. The operator reads enabled SQL security-predicate/explicit SELECT DENY counts for orders/payments, whether an explicit SQL principal matches the pinned query-user OID, and existing Query Insights **execution metadata**, restricted to two callers, 90 minutes and 100 rows. [Execution history](https://learn.microsoft.com/sql/relational-databases/system-views/queryinsights-exec-requests-history-transact-sql?view=fabric) needs Contributor-or-higher access and may be delayed. No SQL text, usernames or business rows are exported; no SQL policy changes occur. This is **direct administrative authorization inspection only**, not business SQL retrieval, native OBO verification or missing-answer supplementation. Failed collections remain explicitly incomplete.

`track4-internals` also compares both actual callers' [published Fabric MCP](https://learn.microsoft.com/fabric/data-science/data-agent-mcp-server) `initialize` → `notifications/initialized` → `tools/list`. It never calls a business tool and records only tool counts/metadata hashes, not descriptions or session credentials. Published-runtime entry does not prove Search OBO or SQL execution.

The separate `track4-source-trial --source-variant sql-only-view-definition --apply` is an **explicit temporary SQL permission-change control**. Using [SQL object permissions](https://learn.microsoft.com/fabric/data-warehouse/sql-granular-permissions), it grants VIEW DEFINITION only on the existing 14 tables to the pinned user, verifies the actual user's permission functions, then invokes the original native question. It revokes those temporary grants and restores/verifies the five-source KB after success or failure. Existing explicit permissions/name collisions are never overwritten. The operator needs SQL grant authority; no query-user Write or role is added. **Fabric's automatically initialized SQL user/CONNECT can remain after VIEW DEFINITION revocation.** Inspect the principal/explicit-permission/CONNECT/role counts in `--sql-security-check` for residual state. Ordinary execution/security inspection never runs this control automatically.

The original interactive wizard/full-setup authorization scope is unchanged: run this **explicit step after workspace/source preparation and before Track 4 verification**. Both wizard entry points share a lock; pause an input-waiting original wizard with `q` first. `.env`, existing progress, model, KB, capacity and billing remain unchanged.

**Verification:** role registration/metadata success is not SQL success. `track4-internals` is diagnostic-only and can exit `1` even after collecting its observations. Require real SQL tables in the actual query user's MCP result before claiming source recovery; full acceptance also requires internal grounding/metric validation. Propagation can be delayed, but do not assume every remaining error is propagation or escalate to Contributor. See [current validation status](VALIDATION.en.md) for actual application and remaining failures.

<a name="scripted-new-account-setup"></a>

## Scripted new-account setup

Start in a clean worktree with Azure CLI installed. Run all commands from an interactive terminal at the repository root. Do not manually put passwords or tokens into files or chat.

### 1. Save private settings from actual sign-in

**Recommended for new single-tenant environments:** initially sign in as the administrator (Azure/Fabric/M365 provisioning and publication), then the existing non-admin query user. Replace the UPNs below with accounts in the same tenant. The current demo uses `AdilE@M365CPI94840726.onmicrosoft.com`; do not create another validation account.

```bash
python3 -m tools.demo_environment init --login --single-tenant --name iq-demo \
  --admin-upn "admin@<tenant>.onmicrosoft.com" \
  --query-upn "AdilE@<tenant>.onmicrosoft.com"
python3 -m tools.run_demo login all
python3 -m wizard.backup
```

Only roles with the **identical tenant and administrator account** may share a CLI cache; the query user stays separate. Single-tenant wizard login automatically runs `login all`, reusing valid CLI sessions and preparing available administrator, Track 2 publisher/query and native Work IQ apps with their **existing approved workflow scopes**. Unregistered apps and explicit missing-consent responses appear as `deferred`, never authenticated. New apps receive session checkpoints immediately after approved registration/consent: publisher before Fabric creation, native Work IQ after app/federation preparation, and Track 2 query after reviewed user consent/sample sharing. These later checkpoints stop on authentication failures and support stage-specific resume.

Application/user/tenant-specific MSAL sessions use **OS-encrypted storage (macOS Keychain/Linux secret service)** under `IQ_MSAL_CACHE_DIR`, with silent refresh first. Prepared caches also serve noninteractive M365 calls. `python3 -m tools.run_demo login apps --silent` checks app sessions without browsers, new consent or cloud changes; select a profile with, for example, `--app publisher`. Missing sessions or policy-required interaction fail explicitly, without browser recovery even when wizard auto-sign-in flags are set. Missing or locked encryption stops without plaintext fallback. Never share refresh tokens across apps or between administrator and AdilE.

One CLI login cannot replace every app's initial authentication/consent. Initial per-app trust, MFA, Conditional Access, changed consent, expiry or revocation can require interaction. Permanent sign-in is not guaranteed. Tokens never enter `.env`, ordinary JSON or reports.

Single-tenant initialization saves an Azure F2 target and dedicated workspace name, allowing full planning before a workspace UUID exists. Initial execution orders **providers → authentication reuse → M365 app/publisher consent/session → `fabric-capacity` → Fabric items**. Fabric uses **F2** on `Microsoft.Fabric/capacities`; Search uses **Basic** on `Microsoft.Search/searchServices`. **There is no Search F2 SKU.** F2 and Search can charge while idle and are created only after final target/cost approval. Regional SKU availability is not CU quota or Preview eligibility. The automation never resizes/resumes a capacity, substitutes a trial or moves an existing workspace.

If an existing full-demo app failed at `m365-app` solely because `Chat.Read` was missing, use `python3 -m wizard.backup --resume`. Approved full setup verifies existing IDs, redirects and other permissions before adding only that declaration; actual publisher consent remains the subsequent `m365-consent` stage. That stage extends the same `Principal` grant ID only for the exact legacy publisher grant missing `Chat.Read`. Other grants/settings are preserved; other permission differences or detected concurrent changes stop execution. No app recreation, configuration deletion or cache reset is needed.

In the wizard's Fabric step, select an actual enabled administrator-tenant subscription by **name/UUID**, then enter the dedicated resource group, new F2 name, Fabric region and new workspace name. Final approval automatically creates the group/capacity, verifies readiness and assigns the new workspace; portal precreation is unnecessary. Fabric's subscription/region may differ from model/Search but its tenant must match. Existing model/Search and M365 billing bindings stay unchanged. Created IDs or uncertain operations pin the same target for reconciliation; use separate names rather than overwriting shared capacities.

**Migrate an existing A/B environment:** do not delete `.env` or reinitialize. First inspect the read-only local plan:

```bash
python3 -m tools.single_tenant --subscription "<approved existing A subscription UUID>" \
  --admin-upn "admin@<tenant>.onmicrosoft.com" \
  --query-upn "AdilE@<tenant>.onmicrosoft.com"
```

Append `--apply --confirm-tenant "<M365 tenant UUID>"` to the same command to verify the administrator, create an external mode-`0600` snapshot and change **local bindings only**, not deploy resources. Existing M365 publication config, app IDs, billing policy, publication receipts, wizard progress, B resources and old caches are preserved. Only B Fabric item/Search/selected-federation bindings are cleared for the new A names. A distinct credential name **adds** the new Search federation without replacing B's credential. Pending billing/workspace writes, process overrides and concurrent changes block migration. The snapshot supports manual reconciliation; no automatic restore or cloud rollback occurs.

Then run `login all` and `python3 -m wizard.backup --resume`, typing `REVIEW` to re-review changed configuration. Wizard login also offers this backed-up local migration for the same administrator, after reviewing changes and typing `MIGRATE <tenant-UUID>`. Initialization/migration prepares the existing Work/Fabric/Web KB; `track4-agent` adds a new five-source KB with SQL/Graph Data Agents and the remote agent. Historical progress, sign-in and local tests do not prove deployment or retrieval for the new stack.

### Legacy separate-profile initialization

Use the following only to retain the legacy multi-profile flow. **No hand-written JSON file is needed.** It signs in Azure, M365 publisher, M365 admin, then the **Track 4 Work IQ query user**:

```bash
python3 -m tools.demo_environment init --login --name iq-demo
```

Choose the intended new account in each browser login. **For a single-tenant demo, select the same tenant for Azure/Fabric and M365.** The Azure operator, publisher, and admin may share an account with the required permissions/licenses. If multiple subscriptions or tenants are shown, choose the approved numbered entry. Admin and query-user logins use the publisher's M365 tenant; all four caches remain separate. Existing multi-tenant configurations remain supported.

If an earlier attempt failed with `The M365 tenant must differ from the Azure/Fabric tenant`, rerun the initialization command. That attempt saved no configuration and the retry creates fresh caches. `IQ_AZURE_TENANT_ID` and `IQ_M365_TENANT_ID` can now store the same UUID.

Prepare an **existing sign-in-ready non-admin query user** in the publisher/admin's M365 tenant. It must differ from the publisher and admin. Both UPN and token object IDs are compared so an alias of those accounts cannot be saved as the query user.

The script compares the selected CLI profile with the user and tenant in a freshly issued token. After all four logins it displays UPNs, tenant IDs, the Azure subscription, and the query-user object ID. Answer `y` to save verified non-secret settings into gitignored `.env` and `track2/provision-config.local.json`, both mode `0600`. `IQ_WORKIQ_ACCOUNT` and `IQ_WORKIQ_USER_OID` are filled automatically; manual entry and repeating the three profile-login commands are unnecessary.

Four dedicated caches are created under `~/.cache/microsoft-iq-demo/iq-demo-<random>/`; the default `~/.azure` cache is never reused. The query cache uses `IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR`, not the admin override `IQ_WORKIQ_AZURE_CONFIG_DIR`. Optionally pass `--cache-root` with an unused external path. Passwords/tokens are not written to configuration; Azure CLI manages its authentication cache separately. This step does not create cloud resources, grant consent, activate billing, or establish non-admin eligibility/licensing. Setup checks directory roles separately.

**This login establishes the query user's identity only.** After app registration, consent, and billing, native Work IQ still obtains its app-audience token through separate browser authentication. The CLI query cache is not substituted for that token or reported as completed native Work IQ authentication. If the query account does not exist yet, have an administrator prepare it first or use advanced JSON initialization followed by `workiq-user` creation.

Cancellation or login failure saves no demo configuration. Dedicated caches remain at the path reported in the error; they are not deleted or substituted with another account's cache. Retry without `--cache-root` to create a fresh path. Existing `.env` or local state blocks overwriting: back it up and use a clean worktree. Unset old demo process variables as well.

The earlier `/private/path/new-account.json` file-not-found error does not apply to `--login`; this mode does not read a settings JSON file.

<a name="separate-fabric-login"></a>

### Sign in with a different account for Fabric only

This section and the B split below are for legacy configurations with blank `IQ_DEPLOYMENT_MODE`. In `single-tenant` mode, use the initialization/migration path above rather than switching to a different tenant/account.

With an existing `.env`, do not initialize again. This command preserves the Azure subscription/account and M365 publisher, administrator, and query-user settings:

```bash
python3 -m tools.demo_environment login-fabric
```

It opens browser sign-in in a fresh dedicated cache and verifies actual Fabric API access. It lists accessible **capacity-backed shared workspaces** and confirms saving only `IQ_FABRIC_TENANT_ID`, `IQ_FABRIC_ACCOUNT`, `IQ_FABRIC_AZURE_CONFIG_DIR`, and the selected `FABRIC_WORKSPACE_ID`. Without a suitable workspace, you may save the identity alone; **My workspace is never selected automatically.** It does not create or purchase a workspace/capacity. Existing workspace/item IDs that cannot be verified with the new account block saving rather than being replaced.

Set all three `IQ_FABRIC_*` values together. Leaving all three empty preserves the existing Azure authentication behavior. Fabric REST, OneLake, SQL, and GraphModel use the dedicated Fabric cache. Foundry and Azure management retain the Azure cache unless the Search split below is enabled. To refresh an already saved Fabric login, run `python3 -m tools.run_demo login fabric`.

To **replace the saved B account with another account**, while no Fabric/Search resource IDs are saved:

```bash
python3 -m tools.demo_environment login-fabric --replace
```

Sign in with the different account in a fresh dedicated cache. The tool verifies Fabric access and, in A/B split mode, lists actual enabled Azure subscriptions in the new B tenant through ARM. Without one, the Search subscription remains blank and deployment stays blocked. Review the displayed B identity/subscription and answer `y` to save. A/M365 settings and the old B cache remain intact. Cancellation, authentication failure, or concurrent configuration changes preserve the original settings. Existing workspace/item/Search IDs block automatic replacement rather than implicitly moving resources.

**Tenant constraint:** Track 1 can use a different Fabric tenant, but native Track 4 Ontology requires Fabric and Search in the same tenant. Full setup stops before resource writes when they differ. A different Fabric user in the same tenant also needs Search definition-read and retrieval permissions. Subscription/Search relocation and additional role grants are not automatic.

<a name="split-search-tenant"></a>

### Put only Fabric, Search, and its planning model in tenant B

**Current Work IQ limitation (2026-12-04):** this split supports Fabric SQL/GQL/native Ontology, but direct federation from B's system-assigned Search identity to A's single-tenant Work IQ app failed live with `AADSTS700236`. `workiq-auth` plans/audits block it; apply stops before Graph writes. Preserving B while adding separate Work IQ Search in A requires additional cost approval and endpoint/authentication/provisioning separation, none yet applied. These settings alone do not complete five-source acceptance. See the [current diagnosis](VALIDATION.en.md).

**Keep the Track 3 web model, Track 4 final-answer model, and M365 in A; place Fabric, Azure AI Search, and its planning model in B.** Complete Fabric-only sign-in above, then add these `.env` settings. Preserve existing `AZURE_*`, `IQ_TRACK3_*`, and M365 identities/caches.

```dotenv
IQ_SEARCH_USE_FABRIC_IDENTITY=true
IQ_SEARCH_SUBSCRIPTION=<actual enabled Azure subscription UUID in B>
IQ_KB_MODEL_RESOURCE_GROUP=rg-iq-demo-planner
IQ_KB_MODEL_ACCOUNT=<unique Foundry account name for B planning>
IQ_KB_MODEL_DEPLOYMENT=gpt-5.6-sol
```

Leave `IQ_KB_MODEL_SUBSCRIPTION` blank to use the Search subscription. Split mode never substitutes A's subscription or model group/account for missing B inputs. The B Fabric user needs deployment and role-assignment access to an **actual enabled subscription owned by B**. The `N/A(tenant level account)` entry from `az login --allow-no-subscriptions` is not a subscription, and a Fabric Trial does not provide an Azure subscription. No subscription purchase or A subscription directory transfer is automatic.

Full setup adds `search-model` before Search only in split mode. It checks the existing recipe's pinned model/version/capacity in `eastus`; missing quota stops setup without substituting another model. To inspect or apply that stage separately:

```bash
python3 -m tools.run_demo setup search-model
python3 -m tools.run_demo setup search-model --apply --confirm-tenant "<B tenant UUID>"
```

Full `tools.setup_demo --apply` additionally requires **`--confirm-search-tenant "<B tenant UUID>"`** alongside the A/M365 confirmations. Per-stage `--confirm-tenant` is also B for `search-model`, `search`, and `knowledge`. Their ARM, role, and Search calls use B's cache; web/final-answer calls keep A's cache. When Work IQ apps/users/billing remain in M365 A, adding B's issuer federation alone does not work; resolve the limitation above first. A capacity-backed shared workspace in B is still required; My workspace is never selected automatically.

### 2. Supply deployment inputs that login cannot establish

```bash
nano .env
```

Keep the verified identity settings and fill these approved inputs. The recipe uses `eastus`; other regions need capability verification.

| Setting | Separate approval or verification |
| --- | --- |
| `FABRIC_WORKSPACE_ID` | Actual Fabric workspace UUID with approved capacity; login never guesses a deployment workspace |
| `IQ_WORKIQ_PROVISIONING_CLIENT_ID` | Client UUID of the provisioning application with the M365 admin's required delegated scopes already consented |
| `IQ_WORKIQ_ACCOUNT`, `IQ_WORKIQ_USER_OID` | Saved automatically by `--login`; supply separately only with advanced JSON initialization. New creation is restricted to `demo@...onmicrosoft.com` in the verified initial domain; another existing user also needs a pinned object ID |

For noninteractive initialization from an existing approved JSON file, use `init --settings <actual-existing-absolute-JSON-path> --name iq-demo`. This alternative does not sign in: run `tools.run_demo login azure`, `login m365-publisher`, and `login m365-admin` afterward. `--settings` and `--login` are mutually exclusive.

<a name="demo-prerequisites"></a>

### 3. Azure provider and Work IQ prerequisites

**Providers are registered per subscription.** Inspect the configured A model, Search/planner, and optional M365 billing subscriptions using their own isolated profiles:

```bash
python3 -m tools.setup_demo --azure-prereqs
```

After reviewing the targets, register only their required providers. Use the actual tenant UUIDs from the setup plan's `context`. Split mode needs B's `--confirm-search-tenant`; a configured billing subscription also needs `--confirm-m365-tenant`.

```bash
python3 -m tools.setup_demo --azure-prereqs --apply --register-providers \
  --confirm-azure-tenant "<A tenant UUID>" \
  --confirm-search-tenant "<B Fabric/Search tenant UUID>" \
  --confirm-m365-tenant "<M365 tenant UUID>"
```

The allowlist is `Microsoft.CognitiveServices`/`Microsoft.Quota` for model subscriptions, `Microsoft.Search` for Search, and `Microsoft.PowerPlatform` for the specified billing subscription. Existing Fabric capacity does not require provisioning ARM capacity, so this step does not arbitrarily register `Microsoft.Fabric`. Registration requires subscription Owner/Contributor or the corresponding `register/action`. Already registered providers are reused, pending registrations are not resubmitted, and bounded timeouts/permission errors stop execution for review.

**Registration does not allocate model quota or deploy resources.** Model stages still check the exact model/version/SKU/region/capacity before creation. If capacity remains unavailable, request the matching subscription/`eastus`/model/SKU increase in [Azure My quotas](https://portal.azure.com/#blade/Microsoft_Azure_Capacity/QuotaMenuBlade/myQuotas). If `az quota` does not support that provider, use its Cognitive Services model/usage APIs and official limits; an empty result or “No Limit” is not unlimited capacity. The recipe never silently substitutes models or regions.

**Work IQ automation:** with supported same-tenant Search/Work IQ apps and approved inputs, the runner creates/reuses a private single-user group and capped Work IQ-only policy, or read-only revalidates an approved existing effective policy; it then verifies effective billing, enables Work IQ, configures API/client apps and Search federation, and applies only explicitly permitted consent. The A-app/B-identity combination is blocked. Billing targets and the monthly credits limit cannot be guessed.

An M365 administrator first prepares an **interactive provisioning app**, separate from the Work IQ API/query apps created later:

1. In [Microsoft Entra admin center](https://entra.microsoft.com/), select **App registrations → New registration** and create a dedicated single-tenant demo app.
2. Under **Authentication → Add a platform → Mobile and desktop applications**, register `http://localhost`. Use a public client; do not create a client secret.
3. Under **API permissions → Microsoft Graph → Delegated permissions**, add the reviewed scopes below, then have an authorized administrator **Grant admin consent**. Do not blanket-consent the built-in Azure CLI or a production app.
4. Copy **Overview → Application (client) ID** as `IQ_WORKIQ_PROVISIONING_CLIENT_ID`.

If the provisioning app reports `AADSTS50058` after administrator CLI login, follow the [wizard's administrator SSO recovery guidance](../wizard/README.en.md). The interactive wizard attempts existing browser-session reuse once with the same targets/scopes, without a confirmation question or **forced account selection**. Complete policy-required sign-in/MFA yourself. Direct tool execution retains terminal confirmation. Missing consent, denied policies and unknown errors are never bypassed by sign-in retries.

| Operation | Preconsented Graph delegated scopes |
| --- | --- |
| App configuration and directory/user checks | `User.Read`, `Directory.Read.All`, `Application.ReadWrite.All` |
| Existing effective policy/user billing reads | `CopilotCostManagement-Policy.Read.All`, `CopilotCostManagement-UserData.Read.All` |
| Only for policy creation/group linking | `CopilotCostManagement-Policy.ReadWrite.All`, `CopilotCostManagement-Assignment.ReadWrite.All` |
| Only when creating a group | `Group.ReadWrite.All` |
| Only with `--grant-workiq-consent` | `DelegatedPermissionGrant.ReadWrite.All` |

**For a new policy only**, prepare an approved Azure subscription/resource group in the M365 tenant, a supported billing geography, and an approved positive monthly Copilot Credits limit:

If the approved resource group does not exist, first create it in Azure Portal under **the approved M365-tenant subscription → Resource groups → Create**. Do not substitute B's Search subscription or an arbitrary billing target.

```bash
python3 -m tools.provision_workiq_billing --configure
```

The wizard asks for the client ID, **M365-owned** billing subscription/existing resource group, billing geography key (for example `UnitedStates`, not `eastus`), monthly credits, and an existing security group ID or reviewed new-group name. It verifies the subscription/resource group through the M365 admin cache, then confirms saving only non-secret `.env` inputs. A new group name is included in the suggested next command; preserve that command. The wizard does not enable Work IQ, grant consent, or write billing objects. Existing policies/pending writes block overwrites, and actual app authorization/service eligibility is checked separately during apply.

Use `python3 -m tools.provision_workiq_billing --discover-ids` for existing capped dedicated-group/policy IDs. **To reuse an effective policy unchanged, including all-users/unlimited policies, choose 3 at step 4 of `python3 -m wizard.backup`.** It reads the actual query user's allowed decision, policy, billing target, audience and limits; press Enter to approve the freshly reviewed policy UUID shown as the default, or type that same UUID. A different UUID/cancellation stops; changed policy details after confirmation block saving. It saves the policy ID/review hash and only revalidates them during setup, without creating/changing billing groups, policies, assignments, limits or existing Azure billing resources. This mode needs no new billing coordinates/dedicated group and rejects `--create-billing-group`. Once approved, `python3 -m tools.provision_workiq_billing` rechecks it read-only.

A 403 means insufficient access, not absence. Pending writes, denials, incomplete decisions and post-approval changes block progress without falling back to creation. Unlimited settings/overlapping higher limits remain in effect; reuse does not establish a new cap. An administrator must approve policy/limit, licenses, available credits, governance, and the Global Administrator's one-time Work IQ activation. The script cannot bypass them. Initial activation and admin/query-user consent require the full runner's `--enable-workiq --grant-workiq-consent`.

References: [provider registration](https://learn.microsoft.com/azure/azure-resource-manager/management/resource-providers-and-types), [Work IQ activation/billing prerequisites](https://learn.microsoft.com/microsoft-365/copilot/extensibility/work-iq/enable-work-iq), [native source app/consent setup](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq).

### 4. Inspect the complete setup plan

```bash
python3 -m tools.setup_demo --create-billing-group "IQ demo query billing"
```

The command above illustrates managed billing; omit `--create-billing-group` for existing-effective reuse. Fill every `missingSettings` entry in `.env`. Apply later changes there rather than rerunning initialization, which protects existing state. Without a pinned approved policy, provide `IQ_WORKIQ_BILLING_SUBSCRIPTION_ID`, `IQ_WORKIQ_BILLING_RESOURCE_GROUP`, `IQ_WORKIQ_BILLING_REGION`, and `IQ_WORKIQ_MONTHLY_CREDITS` from `.env.example`. Monthly credits are not an overall Azure spending cap. The billing subscription must belong to the **M365 tenant**. In single-tenant mode it may reuse the approved Azure/Fabric subscription, but the admin cache must independently verify subscription/resource-group access. In multi-tenant mode an Azure/Fabric subscription in the other tenant cannot serve as this target. In managed mode without `--create-billing-group`, provide a reviewed `IQ_WORKIQ_BILLING_GROUP_ID`. Explicit group creation needs preconsented `Group.ReadWrite.All`; a name collision or uncertain earlier creation blocks automatic retry.

Review the plan, spending, Preview data handling, and permissions before applying. For a single tenant, supply the **same tenant UUID** to both confirmation options. App consent, licensing, billing, and Search managed-identity federation are still required:

```bash
python3 -m tools.setup_demo --apply --register-providers \
  --confirm-azure-tenant "<Azure tenant UUID>" \
  --confirm-m365-tenant "<M365 tenant UUID>" \
  --ack-costs --ack-preview-and-billing \
  --create-billing-group "IQ demo query billing" \
  --enable-workiq --grant-workiq-consent
```

The final two flags explicitly permit Preview activation and native Work IQ admin/query-user consent; omit them if already configured. In split mode also pass `--confirm-search-tenant "<B tenant UUID>"`. Apply records the acknowledged Preview setting in `.env`. Single-tenant stages prepare authentication and M365 app/publisher consent/session before Fabric, then targets/publication, models, Search, query user/billing/Work IQ auth and `workiq-session`, knowledge definitions, `query-session`, and live verification. `--prepare-m365` reviews query consent/sharing immediately before `query-session`. Legacy split ordering is unchanged. The first failure records a resume stage in `outputs/setup/<UTC>/setup.json`. Reconcile the cause, then use the same approval options with `--from-stage <resumeFrom>`. Preserve publication receipts to avoid duplicate sends.

**External prerequisites:** Fabric capacity/workspace and feature eligibility, purchased licenses, a provisioned publisher mailbox/OneDrive, a preconsented provisioning client, and approved M365 billing resources/credits/admin privileges. The new query user must receive the initial password through the private handoff file and personally complete password change and browser sign-in. If authentication pauses setup, resume with `--from-stage workiq-auth` after that step. `--license-sku <UUID> --usage-location <CC>` assigns an already purchased approved SharePoint SKU to that user. The tool does not buy licenses, bypass MFA or broaden production-user access. Azure F2 creation in new single-tenant mode requires separate final cost approval. Permission propagation and search indexing delays remain failures until readiness is verified.

### State preservation, recovery, and cleanup

Stop other setup writers before taking a private external backup. It contains **unencrypted operational metadata and publication receipts**, not authentication caches; do not commit or share it.

```bash
python3 -m tools.demo_environment backup --output "$HOME/.config/microsoft-iq-demo/iq-state.json"
python3 -m tools.demo_environment restore --input "$HOME/.config/microsoft-iq-demo/iq-state.json" \
  --confirm-azure-tenant "<Azure tenant UUID>" --confirm-m365-tenant "<M365 tenant UUID>"
python3 -m tools.run_demo verify --m365-sso --include-native-workiq
python3 -m tools.demo_environment inventory
```

Restore checks approved tenants/publisher, checksums, and allowlisted paths without overwriting conflicting state. On another host review the external absolute cache paths and sign in all three accounts again, then verify live resources **before any write**. Missing state plus a same-named joined Team blocks creation. Adopt only an explicitly reviewed private publisher-only Team using `setup m365-targets --apply --confirm-tenant <UUID> --interactive --existing-team-id <UUID>` or the same Team option on the full runner. Adoption does not recover mail/thread receipts; do not republish without them.

`inventory` prints recorded resource/app/consent/user/license/billing/content identifiers and a cleanup checklist. Ownership is unverified and nothing is deleted. Reconcile against live resources and approve removal of each demo-owned item separately.

## Runtime

```bash
python3 -m pip install -r requirements.txt
```

The SQL endpoint account needs read access to the Lakehouse tables. Standalone legacy setup can use `Authentication=ActiveDirectoryDefault`; the separate demo setup below binds SQL authentication to the dedicated Fabric user when configured, otherwise the selected Azure CLI account. Local CSV tests do not require packages from `requirements.txt`.

On macOS, the [CLI wizard](../wizard/README.en.md), `tools.run_demo verify/run`, `tools.verify_fabric`, `tools.run_track4_demo`, and SQL modes of `tools.live_demo` share discovery of installed Homebrew `openssl@3` and validation of both libraries. Integrated runs pass the path to children; standalone SQL processes re-execute the same Python and arguments once before loading the driver. No environment-variable prefix is needed; existing nonempty `DYLD_LIBRARY_PATH` settings are preserved. Nothing is installed automatically and system/shell/`.env` settings are unchanged. Help and Track 4 metadata-only checks do not require this native setup.

Only specify an approved library directory explicitly when using a non-Homebrew installation or overriding an existing path:

```bash
DYLD_LIBRARY_PATH="$(brew --prefix openssl@3)/lib" python3 -m tools.verify_fabric
```

Apply `DYLD_LIBRARY_PATH` only to the command that needs it.

HTTPS requests to the Fabric API, OneLake, and Track 2's Microsoft Graph add `certifi` public CAs to Python's default trust store. Install the packages above with the same `python3` that runs the demo so it can verify public certificates even if Python has no default CA file. If your organization uses a private CA, such as for an HTTPS proxy, set `SSL_CERT_FILE` to an approved PEM CA bundle. This explicit setting takes precedence; TLS verification stays enabled.

<a name="separate-azure-identity-for-tracks-1-3-and-4"></a>

## Pinned Azure context for Tracks 1, 3, and 4

For a single-tenant demo, Fabric IQ, Web IQ, Foundry IQ, and Track 2 M365 share one Entra tenant. Set `IQ_AZURE_TENANT_ID` and `IQ_M365_TENANT_ID` to the same UUID. The Azure operator, publisher, and admin may share an account, but the non-admin query user remains separate. Set `IQ_AZURE_ACCOUNT` to the sign-in UPN (or federated application client ID for CI). Keep `AZURE_CONFIG_DIR` outside the repository and separate from the normal CLI cache. Only `single-tenant` mode permits identical administrator roles to share it; query-user and per-app encrypted sessions remain separate. Existing separate-tenant configurations remain supported with their pinned contexts.

The all-track launcher and Track 1, 3, and 4 entry points load non-secret settings from the repository's ignored `.env`. Create it from `.env.example` with the README's private-file settings; process environment variables take precedence, including empty values. Enter absolute paths rather than literal `$HOME` in `.env`. The provisioning scripts fill only missing or empty generated settings and never save access tokens, API keys, passwords, or client secrets. See [Track 4 setup](../track4/README.en.md#automatic-search-and-knowledge-base-setup) for the explicit, billable provisioning stages and separate M365 consent.

Track 4 can access Track 2 only through an explicitly configured native Work IQ source and a separately authenticated Track 2 user. [`workiq-user`](../track4/README.en.md#work-iq-demo-user) prepares an isolated non-admin account and optionally grants access to the approved sample files. The temporary password is stored only in a private handoff outside the repository. [Subsequent setup](../track4/README.en.md#automatic-search-and-knowledge-base-setup) audits existing settings; `workiq-billing` creates or links a policy only with reviewed billing coordinates and explicit apply confirmations. Cross-tenant retrieval has not yet been verified.

```bash
python3 -m tools.run_demo login azure
```

The scripts compare the target against `track2/provision-config.local.json`. Where that file is absent, set `IQ_M365_TENANT_ID` and (for a user sign-in) `IQ_M365_ACCOUNT` to the Track 2 tenant UUID and publisher UPN. Keep these values out of Git. Shared tenants/operators are allowed, but mismatched Azure login/tokens, conflicting publisher state, and inactive Foundry subscriptions are rejected.

Set the Fabric target variables to the Lakehouse in the selected Fabric tenant. When using an existing Foundry deployment, set `AZURE_OPENAI_SUBSCRIPTION`, `AZURE_RESOURCE_GROUP`, and `AZURE_AI_ACCOUNT_NAME`; the configured Azure OpenAI endpoint must match that resource in the enabled subscription. Do not supply a Foundry API key or bearer override in this mode. Standalone Track 4 requires Fabric SQL, Ontology, GQL, native Work IQ, and public web evidence; it does not use the legacy Microsoft Graph Search adapter.

### Track 3 and Track 4 settings

The all-track `setup track3-model` stage creates the dedicated WebIQ resource group and deployment. The all-track verifier uses its local target file by default; the standalone Track 3 briefing requires `--provisioned-config` to select it. It does not change the Track 4 target.

After signing into the pinned Azure profile, set these values in `.env` or the process environment:

| Setting | Target and access |
| --- | --- |
| `AZURE_OPENAI_SUBSCRIPTION`, `AZURE_RESOURCE_GROUP`, `AZURE_AI_ACCOUNT_NAME` | Explicitly selected, enabled Azure subscription and approved Foundry account. The identity needs Azure read access to the account and deployment metadata. |
| `AZURE_OPENAI_MODEL`, optional `AZURE_OPENAI_ENDPOINT` | A ready deployment with Responses and Web Search support. The standalone Track 3 and Track 4 runners derive the endpoint from the configured account if omitted; an explicitly configured URL must match that account. The identity needs Entra inference access. |
| `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID` (Tracks 1 and 4) | IDs of the Lakehouse loaded with the 14 original Track 1 CSVs. The identity needs Fabric REST read access to the Lakehouse and `SELECT` access through its SQL analytics endpoint. |
| `FABRIC_ONTOLOGY_ID`, `FABRIC_GRAPH_MODEL_ID` (Tracks 1 and 4) | Existing Ontology and materialized GraphModel. Default Track 4 uses native Data Agent KB sources; direct fixed GQL remains in Track 1/diagnostics only. |
| `FOUNDRY_IQ_SEARCH_ENDPOINT`, `FOUNDRY_IQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_ONTOLOGY_SOURCE` (Track 4 only) | Existing Search service and dedicated Ontology knowledge base/source; see [Track 4 setup](../track4/README.en.md#configure-the-sources). Search must share the Fabric workspace tenant. The Azure user needs Fabric access and Search definition-read and retrieval permissions. |
| `FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_WORKIQ_SOURCE` (Track 4 only) | Separate single-source Work IQ knowledge base on the same Search service. |
| `FOUNDRY_PROJECT_ENDPOINT`, `FOUNDRY_PROJECT_RESOURCE_ID` (Track 4 only) | Approved `track4-agent` apply creates/reuses `iq-track4`, system identity and minimum roles under the existing answer account, saving read-back values. Follow [setup/usage](../track4/README.en.md#foundry-agent-architecture-and-usage). |
| `FOUNDRY_MCP_TRANSPORT`, `FOUNDRY_MCP_ENDPOINT`, `FOUNDRY_MCP_CONNECTION` | Default `native`: five-source KB MCP with `ProjectManagedIdentity`; no App Service or OAuth apps. `IQ_TRACK4_*` is only for the explicit adapter alternative. Automatic Work IQ assertion forwarding is unverified. |
| `FOUNDRY_AGENT_NAME`, `FOUNDRY_AGENT_VERSION`, `FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE` | Remote Prompt Agent and a five-source KB distinct from the old three-source KB. `track4-agent` persists the verified version and two `FABRIC_*_DATA_AGENT_ID` values. |
| `IQ_WORKIQ_APP_ID`, `IQ_WORKIQ_CLIENT_ID`, `IQ_WORKIQ_USER_OID`, `IQ_WORKIQ_PREVIEW_ACK` (Track 4 only) | Work IQ API and public-client app IDs, intended M365 user's object ID, and explicit `acknowledged` Preview review. For automated setup, pin the approved query user's UPN in `IQ_WORKIQ_ACCOUNT`; see [single/multi-tenant setup](../track4/README.en.md#cross-tenant-native-work-iq). |

Track 3 needs only the Foundry configuration; it does not connect to Fabric. Default Track 4 retrieves Data Agents bound to the existing Lakehouse/GraphModel through the KB without a direct SQL client. `FABRIC_SQL_SERVER` and `FABRIC_SQL_DATABASE` remain inputs to the standalone SQL CLI, not the Track 4 runner. For a [new Track 4 answer deployment](../track4/README.en.md#run-q1q5), use the `setup track4-model` stage. It reads the subscription and dedicated resource group and account from `.env` and requires provisioning and account-scoped role assignment permissions. Normal scenario execution does not create deployments or change roles. No mode selects a replacement subscription: the owner must [reactivate a disabled subscription](https://learn.microsoft.com/azure/cost-management-billing/manage/subscription-disabled) or approve a replacement.

## Service settings

| Track | Environment/config | Required access |
| --- | --- | --- |
| FabricIQ | `FABRIC_SQL_SERVER`, `FABRIC_SQL_DATABASE` | Entra identity with SQL endpoint read access |
| WorkIQ search | `GRAPH_ACCESS_TOKEN`; `TRACK2_SHAREPOINT_SCOPE`, `TRACK2_ONEDRIVE_SCOPE`, `TRACK2_OUTLOOK_SCOPE`, `TRACK2_TEAMS_SCOPE` | Short-lived delegated token and source Graph read permissions; no demo access-control feature |
| Track 4 native Work IQ | Dedicated Search knowledge base/source and `IQ_WORKIQ_*` settings above | Separate Track 2 user, Work IQ enablement/billing, app consent, and managed-identity federation; no Graph token substitution |
| WorkIQ provisioning | `--interactive` (publisher-only) or `GRAPH_ACCESS_TOKEN`; local `track2/provision-config.local.json` | Delegated `User.Read`, `Team.Create`, `Team.ReadBasic.All`, `TeamMember.Read.All`, `Channel.Create`, `Channel.ReadBasic.All`, `ChannelMember.ReadWrite.All`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`; two-account setup also needs `User.ReadBasic.All` |
| WorkIQ publishing | `--interactive` or `GRAPH_ACCESS_TOKEN`; generated `track2/publish-config.provisioned.local.json` | Delegated `User.Read`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`, `Mail.Send`, `ChannelMessage.Send`; publisher-only consent |
| WorkIQ verification | `--interactive` or publisher/demo-user tokens; config, receipts and `IQ_WORKIQ_ACCOUNT` or `queryUpn` | Publisher delegated `User.Read`, `Team.ReadBasic.All`, `Channel.ReadBasic.All`, `ChannelMessage.Read.All`, `Sites.Read.All`, `Files.Read.All`, `Mail.Read`, `Chat.Read`; see Track 2 for demo-user read scopes |
| WebIQ / FoundryIQ | Approved deployment target and isolated Azure CLI sign-in; the all-track verifier does not accept a key or bearer override | Access to the approved deployment, Responses API, and Web Search tool availability |

Use minimum needed Graph search scopes: SharePoint `Sites.Read.All`, OneDrive `Files.Read.All`, Outlook `Mail.Read`, and Teams `ChannelMessage.Read.All` plus `Chat.Read` (or `Chat.ReadWrite`). Administrators review existing app/publisher scope additions and configured demo-user (currently AdilE) read consent; verification grants neither. See [functional checks and user preparation](../track2/README.en.md#3-verify-publication-and-search). Missing delegated permissions or query scopes mark a source unavailable; user tokens are never elevated to application access.

## Track2 prerequisites

In the isolated demo tenant, verify that `publisherUpn` has active Teams, SharePoint Online (including working OneDrive access), and Exchange Online service plans and an accessible mailbox. Register the single-tenant `IQ Workshop Provisioner` public client and have an authorized Entra administrator grant Microsoft Graph delegated consent **to `publisherUpn` only**, not tenant-wide. The verified run used a `Global Administrator` for consent; the publisher does not require that role when a separate administrator grants consent. See the [Track2 prerequisites](../track2/README.en.md#prerequisites) and the registration and consent commands in the Track2 guide.

## M365 target safety

Preserve ignored local state by tenant and inspect existing apps before reuse. `python3 -m tools.run_demo setup m365-targets` prints an offline plan. Add `--interactive --apply` and approve the tenant to prepare a private Team, its SharePoint Documents library, publisher OneDrive, three content folders per drive and seven shared channels. Progress supports resume. No additional test account is used.

The provisioner does not change tenant-wide sharing policies, remove existing permissions, create or license accounts, or prove effective access. Verify direct folder access and channel visibility as both users before publishing; inherited SharePoint permissions and tenant policies must be checked in the target service. The generated publisher config is `track2/publish-config.provisioned.local.json`; the publisher then uploads content to those configured targets.

After target creation, `python3 -m wizard.backup --m365` reviews required consent and all sample folder/channel shares for the configured demo user. Access-control features, access denial and security trimming are neither implemented nor validated. Existing Microsoft authentication/permissions remain; existing sharing is not revoked.

The publisher sends all 15 workshop emails to the signed-in publisher's own mailbox; sample role names are displayed as text, never impersonated. It posts Teams threads as the signed-in user to configured channels. Review the write plan with `python3 -m tools.run_demo setup m365-publish`, then add `--apply` and confirm the displayed tenant. Do not use production or shared mailboxes.

## Operational controls

- Assign a tenant owner, demo operator, budget owner, and cleanup owner.
- Use synthetic workshop content only; do not add customer data or internal records.
- Keep the publisher's ignored `.local.json` config and `publish_state.local.json` state file out of Git and backups shared outside the team.
- Check sample search functionality as the configured demo user before connecting Foundry.
- Stop if a source is unsupported or access cannot be verified. The legacy Graph Search flow requires its token user to match Fabric; standalone Track 4 instead pins a separately authenticated M365 user's tenant and object ID and never assumes the two accounts are the same person.
- Retire short-lived tokens after the demo. Check email retention and remove only resources created for this demo.

## Official references

- [Fabric Lakehouse SQL analytics endpoint](https://learn.microsoft.com/en-us/fabric/data-engineering/lakehouse-sql-analytics-endpoint)
- [Microsoft Graph Search API](https://learn.microsoft.com/graph/search-concept-overview)
- [Microsoft Graph permissions reference](https://learn.microsoft.com/graph/permissions-reference)
- [Microsoft Graph create Team](https://learn.microsoft.com/graph/api/team-post?view=graph-rest-1.0)
- [Microsoft Graph register an application](https://learn.microsoft.com/graph/api/application-post-applications?view=graph-rest-1.0)
- [Microsoft Graph grant delegated permissions for a specific user](https://learn.microsoft.com/graph/api/oauth2permissiongrant-post?view=graph-rest-1.0)
- [Microsoft Graph create channel](https://learn.microsoft.com/graph/api/channel-post?view=graph-rest-1.0)
- [Microsoft Graph get channel filesFolder](https://learn.microsoft.com/graph/api/channel-get-filesfolder?view=graph-rest-1.0)
- [Microsoft Graph create folder](https://learn.microsoft.com/graph/api/driveitem-post-children?view=graph-rest-1.0)
- [Microsoft Graph share a drive item](https://learn.microsoft.com/graph/api/driveitem-invite?view=graph-rest-1.0)
- [mssql-python Entra authentication](https://learn.microsoft.com/sql/connect/python/mssql-python/entra-authentication?view=sql-server-ver17)
- [Foundry Responses API Web Search](https://learn.microsoft.com/azure/foundry/openai/how-to/web-search)
