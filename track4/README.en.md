# Track 4 · Foundry IQ

[한국어](README.md) · **English**

Track 4 combines Fabric SQL metrics, native Foundry IQ Fabric Ontology retrieval, direct GraphModel GQL, native cross-tenant Work IQ retrieval, and public Web Search in one answer. It calls the knowledge bases directly and does not create a remote Foundry agent or depend on a Track 3 report. Direct GraphModel queries and Q1 native Ontology retrieval have been verified. The five-source scenarios with native Work IQ have not.

See the [response contract](contracts.en.md), [sample agent instructions](agent-instructions.en.txt), and [demo metrics and response policy](knowledge/definitions.en.md). The instructions file is a reference; it does not change the standalone runner's prompts or output language.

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

**Isolated demo tenant verification (2026-12-01):** The existing non-admin query user's active SharePoint license and all five file read grants were verified. The existing Graph authorization returned `403` for policy and user billing reads. Preview enablement and the separate apps and consents were not in place, so native Q1–Q5 were not run.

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

1. Review the offline plan. After approving the Basic-tier cost, create or reuse the dedicated Search service:

   ```bash
   python3 -m tools.run_demo setup search
   python3 -m tools.run_demo setup search --apply
   ```

   The script checks the Fabric Ontology and existing planning deployment, creates a Basic Search service with a system identity and keyless data access, and assigns the Azure user Search roles and the Search identity model access. It only reuses a matching tagged service; it never replaces a different one. It reads back the role assignments at their exact resource scopes before writing the Search endpoint and managed identity ID to `.env`. If setup stops after creating the service, rerun with the same settings to reuse it. The Azure user needs creation and role-assignment permissions. Search Basic and model use incur charges.

2. Prepare the [demo user](#work-iq-demo-user) and [billing assignment](#work-iq-billing), then check the remaining Work IQ settings in the **separate Track 2 tenant**. The audit never launches a sign-in or consent prompt. You can check policy visibility, the Work IQ service principal, and apps with the demo names before selecting a query user.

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

3. After the M365 setup and explicit risk review, set `IQ_WORKIQ_PREVIEW_ACK=acknowledged` in `.env`. Review and then create or verify the two single-source knowledge bases:

   ```bash
   python3 -m tools.run_demo setup knowledge
   python3 -m tools.run_demo setup knowledge --apply
   ```

   Existing mismatched definitions are not overwritten. If a stage is interrupted, fix the reported blocker and rerun it with the same settings; role propagation can take several minutes. Creating definitions does **not** prove successful Ontology/Work IQ retrieval, source permissions, or model invocation. Complete the preflight below, then run the scenarios to verify them.

## Configure the sources

### Fabric SQL, Ontology, and GraphModel

1. Select the existing Track 1 workspace, Lakehouse, Ontology, and materialized GraphModel. Set `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID`, `FABRIC_ONTOLOGY_ID`, and `FABRIC_GRAPH_MODEL_ID`. The selected Azure **user** needs SQL read access and Fabric Graph workspace access. Preflight checks the Ontology-to-Lakehouse binding and the GraphModel projection; GQL runs only during scenario execution.
2. Prepare an Azure AI Search service in a [supported agentic retrieval region](https://learn.microsoft.com/azure/search/search-region-support), in the same Entra tenant as the Fabric workspace. Configure a [Fabric Ontology knowledge source](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-fabric-ontology) and a dedicated knowledge base containing **only that source**. Configure a supported model and retrieval reasoning. Ontology retrieval is public preview.
3. Give the Azure demo user permission to read the Search knowledge base/source definitions, retrieve from Search, and access the Fabric data. For an Azure OpenAI model using Search managed identity, grant the Search identity model access as described in the [knowledge-base prerequisites](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base#prerequisites).
4. Set `FOUNDRY_IQ_SEARCH_ENDPOINT` to the HTTPS `*.search.windows.net` endpoint, `FOUNDRY_IQ_KNOWLEDGE_BASE` to the Ontology knowledge base, and `FOUNDRY_IQ_ONTOLOGY_SOURCE` to its source name.

### Cross-tenant native Work IQ

Work IQ is public preview. Microsoft warns that the knowledge source can use **action capabilities**, incur charges, and process data outside the Azure compliance boundary. The fixed retrieval prompts do not enforce a read-only service boundary or restrict results to workshop folders. Before enabling it, review tenant policy, data handling, billing, and permissions with the authorized owners; use an isolated demo user with access only to appropriate synthetic content.

1. In the Track 2 Microsoft 365 tenant, enable Work IQ and its Copilot Studio usage-based billing plan, and assign the querying user. Configure the customer-owned Work IQ API app with `api://<app-id>/access_as_user`, `WorkIQAgent.Ask`, and required administrator consent. This consent is separate from the existing publisher-only Microsoft Graph consent.
2. Configure the Search service managed identity and its federated credential on the Work IQ app. For this cross-tenant setup, the Work IQ knowledge source's `entraAppAuthentication.tenantId` must be the Track 2 app tenant. Configure a public client app permitted to request `access_as_user`, including the `http://localhost` redirect for [interactive desktop sign-in](https://learn.microsoft.com/entra/identity-platform/scenario-desktop-app-registration). Follow the [official Work IQ setup](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq).
3. On the **same Search service** as the Ontology source, configure a second knowledge base containing **only the Work IQ source**, using the automation above or a supported REST API or SDK. Give each knowledge base a supported model for `low` retrieval reasoning and give the Search identity model access. The demo runner checks source kind, app ID, tenant, and federated credential ID; resource creation is a separate explicit setup step.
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

## Run Q1–Q5

After completing [environment setup](../docs/SETUP.en.md), check the existing resources:

```bash
python3 -m tools.run_track4_demo --preflight-only
python3 -m tools.run_track4_demo --scenario Q1
python3 -m tools.run_track4_demo
```

Preflight reads resource definitions only; it does not authenticate the Work IQ user or prove SQL/GQL retrieval, Work IQ access, Web Search, or inference. A successful scenario requires evidence from all five sources in the current run and a completed answer with valid `[sql-Qn]`, `[ontology-N]`, `[graph-1]`, `[workiq-N]`, and `[WEB-Qn-NN]` citations. An error, partial retrieval, empty result, or missing citation prevents success.

If you need a new Foundry answer deployment, set the dedicated group and account in `.env`. The setup stage also reads the subscription from `.env`. Run the scenarios above once the deployment is ready.

```bash
python3 -m tools.run_demo setup track4-model
python3 -m tools.run_demo setup track4-model --apply
```

This setup stage provisions or reuses the dedicated account and account-scoped inference role. It does not create Search resources, change Fabric/M365 permissions, or grant consent. Azure model, Search, and Work IQ usage may be billed.

Review `outputs/track4/<UTC-run-id>/demo.json` and `demo.md` for the actual GQL, graph rows, Ontology and Work IQ activity/reference IDs, source links, citations, and limitations. These private local reports may contain sensitive evidence; restrict access and do not commit them. Ontology retrieval alone does not prove a GQL query, and GQL's five example rows are not approved aggregate metrics.

The older `tools.live_demo --track all --scenario Q1` remains a separate legacy SQL/Graph Search/Web flow with its existing identity and status rules.
