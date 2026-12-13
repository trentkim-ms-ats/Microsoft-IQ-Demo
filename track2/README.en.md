# Track 2 · Work IQ

[한국어](README.md) · **English**

Work IQ connects to Microsoft 365 with a delegated Graph token. The [original workshop package](data/workshop/README.en.md) contains 60 content items: 15 SharePoint DOCX files, 12 OneDrive DOCX files, 15 Outlook EML messages, and 18 Teams threads containing 55 messages.

**Publishing now defaults to `csv-reconciled-v1`.** Archived business narratives contain CSV contradictions in statistics and product/campaign/customer details; publication replaces those assertions with recalculated statements. Access-control labels/sentences were removed from the archive as documented in [Sources](../SOURCES.en.md). Every published document, email and Teams message identifies the version and fictional-scenario boundary. Other roles, dates, trends and causal claims are not verified observations. `DailyTee Cotton` and `ComfyChair Home` are scenario/search aliases; CSV names are `Fashion Item 00002` and `Home Item 00003`.

The [all-track README](../README.en.md) provides the overall setup sequence. **This demo does not implement access-control features or validate access denial/security trimming.** Functional checks use `IQ_WORKIQ_ACCOUNT` (currently AdilE), without a separate ACL account. Underlying Microsoft authentication, permissions, consent and sample sharing remain in effect.

For new accounts/checkouts, follow [isolated initialization and state backup/recovery](../docs/SETUP.en.md#scripted-new-account-setup). Never resend mail or Teams content without existing publication receipts. Missing state plus a same-named joined Team blocks duplicate creation. Explicit `--existing-team-id` adoption verifies its name, privacy and publisher ownership; it does not reconstruct publication history.

## Word document languages

Generate the current corrected 54 bilingual Word copies, mail/Teams content and reconciled facts locally. No sign-in or service calls are needed. Output goes to `outputs/m365-content-v1/`, separating Korean publication paths from the `en/` reading copies.

Corrected Korean copies specify `Nanum Gothic` as the East Asian font. Font binaries are not bundled; install that font or use a Korean-capable substitute. PDF renderers must also be able to discover the installed CJK fonts.

```bash
python3 -m tools.m365_content
```

The links below are **archived originals/translations**, not current numeric evidence. Use the command above for corrected copies with the original filenames.

| Source | Korean originals | English editions |
| --- | --- | --- |
| SharePoint (15) | [Korean DOCX](data/workshop/generated/sharepoint/) | [English DOCX](data/documents/en/sharepoint/) |
| OneDrive (12) | [Korean DOCX](data/workshop/generated/onedrive/) | [English DOCX](data/documents/en/onedrive/) |

English editions mirror the original relative paths and use `.en` before `.docx`. Both archived translations and generated corrected English editions are reading-only and excluded from the M365 item count. The publisher corrects Korean Word/mail/Teams content in memory even if the local build command was not run. `tools.run_demo check` checks original integrity as well as unreconciled assertions and bilingual numeric parity in corrected copies.

## Prerequisites

Use an isolated Microsoft 365 demo tenant. Before running provisioning, confirm that:

- **Entra administrator:** An account in the target tenant can grant the requested Microsoft Graph delegated permissions. The verified run used a `Global Administrator` for this step. If the administrator and publisher are separate, the publisher does not need that role.
- **Licensed publisher:** The account configured as `publisherUpn` has active **Teams, SharePoint Online, and Exchange Online** service plans. Confirm that the account can use Teams, access the SharePoint document library and its own OneDrive, and open its Exchange Online mailbox for the Outlook samples. A tenant subscription alone does not activate these services for the publisher.
- **App registration and consent:** Register `IQ Workshop Provisioner` as a single-tenant public client in Microsoft Entra ID. An authorized administrator must approve the required Microsoft Graph **delegated permissions for `publisherUpn` only** (`Principal` consent), not for all users in the tenant. App registration alone does not grant consent. After approval, sign in to this app as the publisher to obtain a delegated Graph token.

Functional checks require the existing demo user's service eligibility and approved read consent. No additional test account is created. M365 target provisioning does not create users, assign licenses or change tenant-wide policies.

In the verified publisher-only run, the account in `track2/provision-config.local.json` served as both administrator and publisher. Its `Global Administrator` role and all three service plans were confirmed, and the app's delegated consent was verified for that account only.

Install the Python dependencies (`python3 -m pip install -r requirements.txt`). App registration and administrator consent also require Azure CLI. The provisioning, publishing, and verification commands can sign in with `--interactive` against the registered app; the resulting tokens stay in memory. No tenant IDs, credentials, generated configs, or publishing receipts are shipped with the demo.

## 1. Provision isolated M365 targets

Follow the [root README](../README.en.md#2-configure-and-sign-in) to configure `.env` and `track2/provision-config.local.json`. Match `tenantId` and `publisherUpn` to `.env` and choose the Team name. Match `queryUpn` to `IQ_WORKIQ_ACCOUNT`, or let the wizard save it automatically.

### Register a delegated Graph app for publisher-only setup

Sign in as the configured publisher, review the local plan, and confirm the displayed M365 tenant when applying. The script registers a single-tenant public client and service principal through Microsoft Graph.

```bash
python3 -m tools.run_demo login m365-publisher
python3 -m tools.run_demo setup m365-app
python3 -m tools.run_demo setup m365-app --apply
```

The launcher uses `--full-demo` to add publishing and search scopes to the publisher-only provisioning scopes and register the `http://localhost` redirect for interactive browser sign-in. IDs are saved in the ignored `track2/entra-app-state.local.json`. Registration does **not** grant consent or create a secret. If an app with the same name already exists, it stops rather than adopting it. To reuse an explicitly identified app, use `--existing-app-object-id` on the standalone `tools.register_m365_app` script; its settings and permissions must exactly match. If a write times out, inspect the tenant before retrying.

Use these commands only to grant new publisher consent. If `IQ_M365_ADMIN_ACCOUNT` is blank, enter the authorized administrator's UPN in the terminal. It is saved to `.env` only after the sign-in matches the tenant and account. Do not use the Entra portal's **Grant admin consent for [tenant]** action, which grants consent tenant-wide.

```bash
python3 -m tools.run_demo login m365-admin
python3 -m tools.run_demo setup m365-consent
python3 -m tools.run_demo setup m365-consent --apply
```

If you used a standalone command to register without `--full-demo`, use the matching consent scope (`python3 -m tools.grant_m365_consent --help`). The admin token must have delegated `DelegatedPermissionGrant.ReadWrite.All` (or `Directory.ReadWrite.All`) and the signed-in administrator must have a supported Entra role. The publisher then uses the registered client ID with an interactive public-client flow to obtain a short-lived token for the required operation. For a tenant switch, preserve the old ignored config and local app/provisioning/publishing state separately, including any generated publishing config. Never use another tenant's state or copy its resource IDs into the new config.

Instead of browser authentication, provide a short-lived approved delegated `GRAPH_ACCESS_TOKEN` in the process environment. Provisioning requires `User.Read`, `Team.Create`, `Team.ReadBasic.All` (for Teams asynchronous operations), `TeamMember.Read.All`, `Channel.Create`, `Channel.ReadBasic.All`, `ChannelMember.ReadWrite.All`, `Files.ReadWrite.All`, and `Sites.ReadWrite.All`. Do not use an application token or a production tenant.

Review the plan first; without `--apply` there are no Graph calls. Confirm that the tenant read from `.env` is the approved target when applying.

```bash
python3 -m tools.run_demo setup m365-targets
python3 -m tools.run_demo setup m365-targets --interactive --apply
```

The script prepares a private Team, its default SharePoint Documents library, the publisher's OneDrive, three content folders per drive and seven shared channels. It saves resumable state and `track2/publish-config.provisioned.local.json`. Deliberate config replacement requires the standalone `--overwrite-output` option. There are no folder-specific access policies; demo-user sharing is prepared after approval in the wizard below.

If Team/SharePoint provisioning is still in progress, wait a few minutes and rerun the same command; do not delete state. Microsoft's existing sharing policies still apply. Successful resource creation is not proof of functional search.

### Content organization and demo user

Collections `General`, `Leadership`, `DataQuality` and the `folders` config organize content only. Physical folder names `Participants`, `Leaders`, `Data-Stewards` remain to preserve targets and receipts, but all folders are shared with the same demo user. There are no tiered allow/deny scenarios.

## 2. Publish the workshop content

Use `--interactive` with the `--full-demo` app, or supply a short-lived delegated `GRAPH_ACCESS_TOKEN` for `publisherUpn`. Publishing requires `User.Read`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`, `Mail.Send`, and `ChannelMessage.Send`.

```bash
python3 -m tools.run_demo setup m365-publish
```

The no-`--apply` command validates the local package and displays the planned writes without contacting Microsoft 365. Review the targets, folder permissions, and counts, then confirm the displayed tenant to authorize publishing:

```bash
python3 -m tools.run_demo setup m365-publish --interactive --apply
```

The publisher uploads documents to configured content folders, sends all 15 sample emails only to its own mailbox, and posts Teams threads as that publisher. It never impersonates sample roles or sends to sample recipients. Exact tenant/publisher/target receipts support resume. Older receipts without target context remain read-only. Explicit HTTP `429` backs off; ambiguous writes require remote reconciliation before retrying. Email `202 Accepted` means send acceptance, not delivery or indexing.

### Migrating existing original publications

Repository edits do not change existing remote content. Resuming writes from unversioned receipts blocks, and read-only verification does not count them as corrected-content acceptance. **Do not delete state to resend.** Preserve and reconcile existing receipts, targets and content first. With the owner's approval, separately correct the existing remote items, or use an isolated configuration in a separate checkout with new dedicated Team/folder targets for the corrected corpus. Separate old publications from the new search scope and reverify permissions/indexing. Automatic overwrite, deletion and mail resend are not supported.

## 3. Verify publication and search

**Recommended: the focused Track 2 wizard.** For existing publication, no manual JSON edits or republishing are needed:

```bash
python3 -m wizard.backup --m365
```

Automatically select existing `IQ_WORKIQ_ACCOUNT` (currently AdilE) → review/approve missing `Chat.Read` declarations and user consent → review/approve all six folders and seven shared channels → run functional checks. No additional UPN prompt. The initial provisioning app requires preapproved administrator authority; bootstrap trust and MFA are not bypassed. No user creation, permission revocation or republishing. See [approvals, resume and results](../wizard/README.en.md#run-only-m365-acceptance-in-the-wizard).

**For standalone read-only verification:**

After indexing, verify the saved receipts read-only. Both explicit `--interactive` and the [full wizard](../wizard/README.en.md) allow one same-app/tenant/scope account-selection or MFA recovery. Sign in as each displayed account. Missing consent stops without new grants, and returned Graph identities and scopes are verified.

The verifier checks the private Team, shared channels, SharePoint/OneDrive files, publisher inbox, and recorded Teams threads/replies. It now runs **Teams `chatMessage` Microsoft Search** alongside the other three indexes for Q1–Q5. Teams hits must match the published team/channel/message IDs. Direct channel reads remain separate and cannot substitute for index evidence. Each scenario requires a Teams index hit and at least one matched published hit across SharePoint/OneDrive/Outlook.

If only a search hit's team ID differs from the current source, its exact channel/message IDs must first match verified publication receipts. The query user then rereads the recorded root/reply route and verifies the current team/channel/message identity, unchanged published body and nondeleted state. Accepted mappings are recorded in `identityReconciliations`. Access errors, body differences and other channels fail; direct reads never create success without a native search hit.

Standalone commands use the configured demo identity:

```bash
python3 -m tools.verify_m365 --interactive
python3 -m tools.run_demo verify --interactive --include-native-workiq
```

`queryUpn` or `IQ_WORKIQ_ACCOUNT` selects the demo user for SharePoint, OneDrive and Teams search. Outlook uses the publisher mailbox containing the samples; `queryUpn` and `mailboxUpn` identify both roles in results. Each token's delegated scopes, tenant and `/me` identity remain checked for correct authentication. Without `--interactive`, provide separate short-lived `GRAPH_ACCESS_TOKEN` and **`GRAPH_M365_QUERY_ACCESS_TOKEN`** only in the process environment, never `.env`, files or chat.

`teamsMicrosoftSearch`, `graphSearchSmokePassed`, `publicationVerified` and `verificationPassed` report functional evidence. Missing consent, indexing delays or service errors exit nonzero, including integrated verification. There is no access-denial, security-trimming or cross-mailbox permission claim.

Teams search requires **`Chat.Read`**. Review/approve existing-app additions in the wizard or prepare them as an administrator. The demo user needs delegated `User.Read`, `Sites.Read.All`, `Files.Read.All`, `ChannelMessage.Read.All`, and `Chat.Read`; publisher consent does not grant this. The read-only verifier creates no consent, shares or users.

The separate Graph Search demo uses the following KQL restrictions:

- `TRACK2_SHAREPOINT_SCOPE` and `TRACK2_ONEDRIVE_SCOPE`: KQL restrictions to the approved demo library/folders.
- `TRACK2_OUTLOOK_SCOPE`: a KQL restriction to the demo mail scope.
- `TRACK2_TEAMS_SCOPE`: a KQL restriction to the approved demo channels.

Run a source search with the test user's delegated token:

```bash
python3 -m tools.live_demo --track work --scenario Q1
```

The Graph Search API runs as the token user. Query scopes locate demo content; they are search filters, not an access-control feature.

## 4. Search the real content in the integrated demo

The Q1-Q5 Graph Search terms are aligned to the Track1 metrics in [Track4 scenarios](../track4/scenarios.json). The legacy `--track all` command in separate mode skips Graph Search; its same-identity mode can collect Fabric, Graph Search, and public-web evidence, subject to its identity and permission checks. Standalone Track 4 instead implements [native Work IQ retrieval](../track4/README.en.md#cross-tenant-native-work-iq) using a separately authenticated Track 2 user. Cross-tenant retrieval and the combined answer have not yet been verified in the target environment. A source outage is reported; local corpus content is never substituted for service results.

Do not treat M365 narrative as a measurement or proof of causality. Preserve the source link and state its limitations alongside the Track1 metric.

## Historical original-publication verification (2026-11-23 KST)

The read-only publisher check verified all 60 published items, including 55 Teams messages across 18 threads in seven shared channels. Q1–Q5 returned published items on SharePoint, OneDrive, and Outlook, and each scenario matched messages retrieved directly from the Teams channels. The Teams Microsoft Search index was not verified, and second-user denial testing was intentionally omitted. See the [retrieval results by scenario](../docs/VALIDATION.en.md#track2-publisher-only-read-back-2026-11-23-kst).
