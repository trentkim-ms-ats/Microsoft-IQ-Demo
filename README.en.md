# Microsoft IQ demo

[한국어](README.md) · **English**

Use the `python3 -m tools.run_demo` subcommands from the repository root to sign in, configure, and verify the four tracks. The demo uses the original workshop data and queries Microsoft services directly; local checks do not substitute for service results.

| Track | What the demo shows |
| --- | --- |
| [1 · Fabric IQ](track1/README.en.md) | 14 original CSV tables; a 14-entity, 18-relationship Ontology and materialized GraphModel. Fixed SQL Q1–Q5 calculates the metrics; GQL shows example relationships, not aggregates. |
| [2 · Work IQ](track2/README.en.md) | 15 SharePoint documents, 12 OneDrive documents, 15 Outlook messages, and 18 Teams threads (55 messages). Track 2 reads them through delegated Graph Search and direct Teams channel reads. |
| [3 · Web IQ](track3/README.en.md) | Foundry Responses API `web_search` on public-only questions: three workshop scenarios and five demo scenarios. |
| [4 · Foundry IQ](track4/README.en.md) | One answer per scenario with five required sources: Fabric SQL, native Foundry IQ Ontology retrieval, direct GraphModel GQL, native cross-tenant Work IQ retrieval, and public web citations. The runner calls the knowledge bases directly; it does not deploy a remote agent. |

Korean is the default for documentation; `.en` before the extension identifies the English editions. Switch languages at the top of each guide. The [Fabric notebooks](track1/README.en.md#notebook-languages) and [Track 2 Word samples](track2/README.en.md#word-document-languages) are also available in both languages.

## 1. Check the repository

```bash
python3 -m tools.run_demo check
python3 -m unittest discover -s tests
```

These checks do not require Azure sign-in or packages from `requirements.txt`. `check` verifies the 14 CSV hashes and 23,009 rows, calculates local Q1–Q5 reference results, and checks the Korean and English Fabric notebooks, the original 53-file Microsoft 365 package and manifests, the 27 English Word copies, scenario catalogs, the `.env` template, and local Markdown links. The [source revision and redistribution caveat](SOURCES.en.md) apply to the bundled workshop assets.

## 2. Configure and sign in

- **Runtime:** Use Python 3.10+ and Azure CLI. Run setup on macOS or Linux so `.env` updates can use file locking.
- **Azure and Fabric:** Use an active Azure subscription and an approved Fabric workspace. The workspace must be assigned to a supported capacity and have IQ Preview enabled.
- **Microsoft 365:** Use a **separate, isolated Microsoft 365 demo tenant**. The publisher account must be licensed for Teams, SharePoint/OneDrive, and Exchange Online.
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
| `IQ_AZURE_TENANT_ID` | The Microsoft Entra **tenant ID (UUID)** for the directory that holds the Fabric workspace and Azure subscription. Find it on the Entra ID overview. It must differ from the M365 tenant below. |
| `IQ_AZURE_ACCOUNT` | The Azure demo user's sign-in UPN for Tracks 1, 3, and 4 (for example `azure-demo@contoso.example`). Sign in to Azure CLI as this user; do not enter a display name or object ID. |
| `AZURE_CONFIG_DIR` | An absolute local path for that user's Azure CLI login cache (for example `/Users/demo/.azure-iq-demo`). Choose a directory outside the repo, separate from the default and M365 caches. |
| `AZURE_OPENAI_SUBSCRIPTION` | The active **subscription ID (UUID)** under **Subscriptions** in the Azure portal. Despite its name, it selects the subscription both for the Foundry models and for the Search service created by the `search` stage. Do not enter the tenant or Fabric workspace ID. |

### Track 2 · Microsoft 365 publisher and administrator

| Setting | What to enter |
| --- | --- |
| `IQ_M365_TENANT_ID` | The Microsoft 365 demo tenant's Entra **tenant ID (UUID)**. Copy the same value to `tenantId` in `track2/provision-config.local.json`. |
| `IQ_M365_ACCOUNT` | The sign-in UPN of the publisher licensed for Teams, SharePoint/OneDrive, and Exchange Online. Copy it to `publisherUpn` in the local JSON file. |
| `IQ_M365_AZURE_CONFIG_DIR` (optional) | The publisher cache for `m365-app`. Leave blank to use `.azure-iq-m365-publisher` in your home directory. To override it, use an absolute path separate from `AZURE_CONFIG_DIR`. |
| `IQ_M365_ADMIN_ACCOUNT` | The sign-in UPN of an M365 administrator authorized to grant new publisher-only delegated Graph consent. If unset, running `login m365-admin` in a terminal prompts for the UPN and saves it to `.env` after verifying the sign-in. |
| `IQ_M365_ADMIN_AZURE_CONFIG_DIR` (optional) | The administrator cache for `m365-consent`. Leave blank to use `.azure-iq-m365-admin` in your home directory. To override it, use an absolute path separate from the Azure demo and M365 publisher caches. |

Set `teamDisplayName` in `track2/provision-config.local.json` to the private Team name for publishing the samples. Set `restrictedUpn` only for the [separate two-account access test](track2/README.en.md#publisher-only-option).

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

Use Search in the **same Azure/Entra tenant** as Fabric. Configure two separate knowledge bases, each with a single source: one for Ontology and one for Work IQ. Select the planning model independently of the answer model.

| Setting | What to enter |
| --- | --- |
| `IQ_SEARCH_RESOURCE_GROUP` | A resource group dedicated to Search (for example `rg-iq-search-demo`). It must differ from the Track 3, Track 4, and planning model groups. |
| `IQ_SEARCH_NAME` | A globally unique Search service name (for example `iq-search-example`). Use lowercase letters, digits, and hyphens, not a URL. |
| `IQ_SEARCH_LOCATION` | `eastus` is the region supported by the automation and the default when blank. |
| `IQ_KB_MODEL_DEPLOYMENT` | The **deployment name** of a ready [supported planning model](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base#supported-models). For example, use the Track 3 model if it is deployed as `gpt-5.6-sol`. |
| `IQ_KB_MODEL_SUBSCRIPTION`, `IQ_KB_MODEL_RESOURCE_GROUP`, `IQ_KB_MODEL_ACCOUNT` | The subscription ID, resource group name, and Foundry resource name that actually host the planning deployment. When blank, each defaults to `AZURE_OPENAI_SUBSCRIPTION`, `AZURE_RESOURCE_GROUP`, and `AZURE_AI_ACCOUNT_NAME`, respectively. For a separate Track 3 deployment, check `subscription`, `resourceGroup`, `account`, and `deployment` in its target file. |
| `FOUNDRY_IQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_ONTOLOGY_SOURCE` | Names for the **Fabric Ontology** knowledge base and source (for example `fabric-ontology-kb` and `fabric-ontology-source`). |
| `FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_WORKIQ_SOURCE` | Names for the **Work IQ** knowledge base and source on the same Search service (for example `work-iq-kb` and `work-iq-source`). Use different names from the Ontology pair. |
| `FOUNDRY_IQ_SEARCH_ENDPOINT` | The HTTPS endpoint from the Search resource overview (for example `https://iq-search-example.search.windows.net`). Do not include a knowledge-base path or API key. |
| `IQ_SEARCH_PRINCIPAL_ID` | The **principal (object) ID** under **Identity → System assigned** on the Search resource. It is used for Work IQ federation, not a Foundry application ID. |

Choose all four knowledge-base and source names before planning the `search` stage. For reuse, copy the actual names from the existing Search knowledge-base and source lists. For a new service, leave the endpoint and principal ID blank; applying the `search` stage fills them. An existing service must match the configuration required by the setup stage below.

### Track 4 · Cross-tenant native Work IQ

These users and apps belong to the **separate M365 demo tenant**. Once the Search managed identity is ready, follow [native Work IQ setup](track4/README.en.md#cross-tenant-native-work-iq) to confirm enablement, billing, user assignment, and app consent separately. The Track 2 Graph app consent does not substitute for this.

| Setting | What to enter |
| --- | --- |
| `IQ_WORKIQ_ACCOUNT` | Sign-in UPN of the **non-admin demo querying user** assigned to Work IQ and permitted to read the samples. Set it explicitly for post-login setup. |
| `IQ_WORKIQ_ADMIN_ACCOUNT`, `IQ_WORKIQ_AZURE_CONFIG_DIR` (optional) | The UPN and absolute local cache path if using a different M365 administrator or cache for Work IQ. Leave blank to use the existing `m365-admin` settings. |
| `IQ_WORKIQ_PROVISIONING_CLIENT_ID` | **Client ID of an existing provisioning app** with the approved delegated Graph scopes. Apply uses this app with existing administrator browser SSO, or an already approved `WORKIQ_ADMIN_GRAPH_TOKEN` provided only through the process environment. This is not the Track 2 app or the Work IQ query client below. |
| `IQ_WORKIQ_USER_OID` | The querying user's **object ID** from the Entra user list in the M365 tenant, not the Azure user's object ID or a UPN. |
| `IQ_WORKIQ_BILLING_GROUP_ID`, `IQ_WORKIQ_BILLING_POLICY_ID` | The approved single-user security group and policy IDs for [billing automation](track4/README.en.md#work-iq-billing). `setup workiq-billing --discover-ids` saves verified existing IDs. A newly created policy ID is also saved. |
| `IQ_WORKIQ_BILLING_SUBSCRIPTION_ID`, `IQ_WORKIQ_BILLING_RESOURCE_GROUP`, `IQ_WORKIQ_BILLING_REGION`, `IQ_WORKIQ_MONTHLY_CREDITS` | The approved subscription, resource group, billing-geography key, and monthly Copilot Credits cap for a new policy. No values are inherited from Foundry or Search. |
| `IQ_WORKIQ_APP_ID`, `IQ_WORKIQ_CLIENT_ID` | The **application (client) IDs** of the Work IQ API app that exposes `access_as_user` and the public client app used for user sign-in, respectively. |
| `IQ_WORKIQ_API_OBJECT_ID`, `IQ_WORKIQ_CLIENT_OBJECT_ID` | The **app registration object IDs** for the same two apps, not the client IDs or the enterprise application's service principal ID. |
| `IQ_WORKIQ_FEDERATED_CREDENTIAL_ID` | The **ID** of the federated credential on the Work IQ API app that trusts the Search system identity. It is not the credential name or Search principal ID. |
| `IQ_WORKIQ_PREVIEW_ACK` | Enter `acknowledged` only after reviewing Preview billing, governance, data handling, and action risks. This does not enable Work IQ or grant consent. |

To create `demo`, leave the user UPN and object ID blank. [`workiq-user`](track4/README.en.md#work-iq-demo-user) records both after verification. To use an existing query user, set both values from the isolated M365 tenant. Do not put the user's password in `.env`. The subsequent `workiq-auth` stage records app and federation IDs. To reuse apps, find their client and object IDs under **Entra ID → App registrations → the app's overview** in the same M365 tenant.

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

Both M365 profiles use the same isolated demo tenant, but keep separate accounts and login caches.

- **`m365-publisher` (`IQ_M365_ACCOUNT`)**: The demo publisher, licensed for Teams, SharePoint/OneDrive, and Exchange Online. `setup m365-app` uses this CLI sign-in to register the app. Sample content is published and verified with the publisher's permissions.
- **`m365-admin` (`IQ_M365_ADMIN_ACCOUNT`)**: The administrator who runs `setup m365-consent` to grant delegated Microsoft Graph permissions **to the publisher only**. This account does not publish content, and the consent is neither tenant-wide nor valid for Track 4 native Work IQ.

`login` does not register apps or grant permissions. For non-interactive admin sign-in, set `IQ_M365_ADMIN_ACCOUNT` in advance. If you reuse the app and consent, skip both M365 CLI sign-ins. Sign in as the **demo-tenant publisher** in your default browser, or provide an approved short-lived delegated `GRAPH_ACCESS_TOKEN` in the process environment only. Track 4 uses a separate browser session for its approved querying user. Azure CLI sign-in alone does not supply either app's delegated token.

The scenarios use those verified identities and do not switch to a different subscription or fall back to another user. See [runtime troubleshooting](docs/SETUP.en.md#runtime) for macOS OpenSSL and trusted CA bundles.

<a name="post-login-run"></a>

## 3. Run setup and verification after sign-in

Review the targets, effective folder and channel access, and usage charges, then run from the repository root with `.env` and the local Track 2 config set to the approved targets:

```bash
python3 -m tools.run_demo run --apply --m365-sso
```

`--apply` authorizes writes to the reviewed targets without another tenant confirmation prompt. `--m365-sso` uses the publisher's existing browser session. Omit it if you supply an already approved `GRAPH_ACCESS_TOKEN` in the environment. Track 4 uses the existing Work IQ user session. Both apps use `prompt=none`: missing sign-in or consent blocks the affected track without falling back to a flow that can request new permissions.

| Track | Automated after sign-in | Prerequisites |
| --- | --- | --- |
| 1 · Fabric IQ | Deploys and runs the Notebook with all 14 CSVs and materializes the Ontology/GraphModel if the item IDs are missing. Otherwise verifies the existing data without redeploying. | Existing Fabric capacity and workspace, enabled IQ features, and access for the selected account |
| 2 · Work IQ | Uses the approved app to prepare publisher-only targets and publish samples without completed receipts. Reads and searches the existing 60 items without republishing. After new publication, it retries pending search indexing up to three times. | Publisher licenses, registered app with preapproved delegated scopes, and reviewed target access. Does not share with a restricted or external user. |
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
| 4 | `search` | Needs the Fabric Ontology and ready planning deployment. Creates or reuses the dedicated Search group and Basic service, configures scoped roles, and fills the endpoint and system identity in `.env`. |
| 5 | `workiq-user` | Creates the non-admin `demo` account in the isolated M365 tenant or reuses the pinned identity. Opt in to five SharePoint file read grants or assignment of an existing approved seat. |
| 6 | `workiq-billing` | Checks effective billing for the query user. `--discover-ids` reads and saves existing group and policy IDs locally. Separate apply approval allows policy reuse or creation and links the approved single-user group. |
| 7 | `workiq-auth` | `--check-existing` audits billing, query-user assignment, activation, and app consent in the **M365** tenant. Apply verifies effective user billing before preparing the apps and Search federation. Activation, policy group linking, and consent writes each require explicit opt-in. |
| 8 | `knowledge` | After Work IQ enablement, billing, assignment, and consent are confirmed, creates or verifies two single-source knowledge bases on the Search service: Ontology and Work IQ. |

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
```

Review the `workiq-user` plan's tenant and UPN, then run the [demo user apply command](track4/README.en.md#work-iq-demo-user). `--share-samples` with `--apply` grants read access only to the five Q1–Q5 files. Without `--apply` it just checks those permissions. File grants do not replace a SharePoint license or Work IQ billing assignment.

Read-only `workiq-billing` and `workiq-auth --check-existing` use the isolated M365 admin session without requiring Azure subscription-list access. A billing-read `403` leaves policy state unknown; it is not evidence that no policy exists. Use the [billing apply command](track4/README.en.md#work-iq-billing) to create or assign a policy and the [Work IQ auth setup](track4/README.en.md#automatic-search-and-knowledge-base-setup) for missing Preview activation or separate app consent. `workiq-auth` itself does not create spending policies.

Track 2 publisher consent does **not** substitute for `WorkIQAgent.Ask` or `access_as_user`. Set `IQ_WORKIQ_PREVIEW_ACK=acknowledged` only after reviewing activation, billing, assignment, consent, and Preview risks. The setting does not prove eligibility. Work IQ Preview may perform actions and process data outside the Azure compliance boundary; a prompt cannot enforce read-only behavior or restrict the service to workshop folders.

Preserve the ignored Track 2 configs, app/provisioning state, and publication receipts by tenant. Setup does not overwrite existing publisher config or resume writes from legacy unbound receipts. If a cloud operation fails or times out, inspect state before retrying against the same approved target. Do not republish to validate existing content.

<a name="4-verify-live-and-review-the-evidence"></a>

## 4. Verify and review the evidence

```bash
# Verify Tracks 1–3 and check Track 4 metadata only.
python3 -m tools.run_demo verify --m365-sso

# After native Work IQ Preview approval and knowledge-base setup: all five evidence sources for Q1–Q5.
python3 -m tools.run_demo verify --m365-sso --include-native-workiq
```

`verify` does not provision, publish, or change permissions. Track 1 compares every raw SQL table row (including duplicates and nulls) with the original CSVs, compares metric values on all five queries, and runs all five GQL queries. Track 2 verifies existing publication and Q1–Q5 search for the pinned publisher. It does not test the Teams Search index or restricted-user denial; those are separate checks. Track 3 uses its dedicated target file by default; `--track3-config PATH` selects another approved file, or `--shared-foundry` explicitly selects the `.env` deployment. Track 4's `ready` means metadata only. Full verification with `--include-native-workiq` uses the existing Work IQ user session and requires evidence and valid citations from all five sources on every scenario. Public web queries never receive Fabric rows, M365 content, or internal identifiers.

Both commands write per-track results and `verification.json` under `outputs/verification/<UTC-run-id>/`. `run` adds setup status. Follow the report reference in `track4.json` for Search definition checks and Work IQ blockers. Independent tracks still run when one is blocked; a blocked, incomplete, or metadata-only run exits nonzero. Keep reports private and review original citations and permissions before presenting.

**Latest verification (2026-11-30 UTC):** `run --apply --m365-sso` **passed Tracks 1–3** in the approved environment. Track 4 reused the approved Search Basic service, created the Ontology source and knowledge base, retrieved one native Ontology reference with data rows for Q1, and received a completed answer-model inference response. The five-source Q1–Q5 scenarios did not run because Work IQ billing, Preview enablement, the querying user, and separate app consent were not configured in the isolated M365 tenant. No new permissions were requested or granted. The aggregate result was `incomplete` (exit code `1`).

The private report is `outputs/verification/20261130T165343747867Z/verification.json`. This verifies the approved environment, not a rebuild in an empty tenant. See the [per-track results](docs/VALIDATION.en.md#post-login-verification), [presentation runbook](docs/DEMO.en.md), and [integration design](docs/FOUR_IQ_INTEGRATION.en.md).

**Work IQ setup recheck (2026-12-01 KST):** `--check-existing` returned `blocked` (exit code `2`). The existing administrator session received `403` on the policy read, so policy existence is unknown. The audit found neither the Work IQ service principal nor apps matching the demo names, and no query user was selected. No tenant settings or `.env` values were changed.

**AlexW billing automation audit (2026-12-01 KST):** The new `workiq-billing` stage verified the pinned AlexW account, but the existing admin session received `403` on the user billing read (exit code `2`). No approved single-user group and existing policy ID or new billing target and monthly cap were configured. No policy was created or assigned, no consent was granted, and Preview was not enabled. Private report: `outputs/verification/20261201T043047282173Z/workiq-billing-audit.json`.

`workiq-billing --discover-ids` with the same session also received `403` on a billing read and did not save either ID. Neither `.env` nor the tenant was changed. Private report: `outputs/verification/20261201T045807158574Z/workiq-billing-discovery.json`.
