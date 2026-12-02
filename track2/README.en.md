# Track 2 · Work IQ

[한국어](README.md) · **English**

Work IQ connects to Microsoft 365 with a delegated Graph token. The [original workshop package](data/workshop/README.en.md) contains 60 content items: 15 SharePoint DOCX files, 12 OneDrive DOCX files, 15 Outlook EML messages, and 18 Teams threads containing 55 messages.

The [all-track README](../README.en.md) provides the publisher-only setup and read-back sequence. The standalone commands below also document optional two-account checks.

## Word document languages

| Source | Korean originals | English editions |
| --- | --- | --- |
| SharePoint (15) | [Korean DOCX](data/workshop/generated/sharepoint/) | [English DOCX](data/documents/en/sharepoint/) |
| OneDrive (12) | [Korean DOCX](data/workshop/generated/onedrive/) | [English DOCX](data/documents/en/onedrive/) |

English editions mirror the original relative paths and use `.en` before `.docx`. They are reading copies, outside the pinned corpus, manifests, publishing targets, and 60-item count. Outlook and Teams remain original source data.

## Prerequisites

Use an isolated Microsoft 365 demo tenant. Before running provisioning, confirm that:

- **Entra administrator:** An account in the target tenant can grant the requested Microsoft Graph delegated permissions. The verified run used a `Global Administrator` for this step. If the administrator and publisher are separate, the publisher does not need that role.
- **Licensed publisher:** The account configured as `publisherUpn` has active **Teams, SharePoint Online, and Exchange Online** service plans. Confirm that the account can use Teams, access the SharePoint document library and its own OneDrive, and open its Exchange Online mailbox for the Outlook samples. A tenant subscription alone does not activate these services for the publisher.
- **App registration and consent:** Register `IQ Workshop Provisioner` as a single-tenant public client in Microsoft Entra ID. An authorized administrator must approve the required Microsoft Graph **delegated permissions for `publisherUpn` only** (`Principal` consent), not for all users in the tenant. App registration alone does not grant consent. After approval, sign in to this app as the publisher to obtain a delegated Graph token.

A separate licensed restricted test account is required only for the two-account access checks. Omit it when following the [publisher-only option](#publisher-only-option). The provisioner does not create accounts, assign licenses, or change tenant-wide policies.

In the verified publisher-only run, the account in `track2/provision-config.local.json` served as both administrator and publisher. Its `Global Administrator` role and all three service plans were confirmed, and the app's delegated consent was verified for that account only.

Install the Python dependencies (`python3 -m pip install -r requirements.txt`). App registration and administrator consent also require Azure CLI. The provisioning, publishing, and verification commands can sign in with `--interactive` against the registered app; the resulting tokens stay in memory. No tenant IDs, credentials, generated configs, or publishing receipts are shipped with the demo.

## 1. Provision isolated M365 targets

Follow the [root README](../README.en.md#2-configure-and-sign-in) to configure `.env` and `track2/provision-config.local.json`. Match the JSON `tenantId` and `publisherUpn` to `.env`. Choose the Team name and set `restrictedUpn` only for the two-account checks.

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

For the two-account workflow, supply a short-lived delegated `GRAPH_ACCESS_TOKEN` from an approved app and authorize the restricted user separately for search. Provisioning requires `User.Read`, `User.ReadBasic.All`, `Team.Create`, `Team.ReadBasic.All` (to poll Teams asynchronous operations), `TeamMember.Read.All`, `Channel.Create`, `Channel.ReadBasic.All`, `ChannelMember.ReadWrite.All`, `Files.ReadWrite.All`, and `Sites.ReadWrite.All`. Do not use an application token or a production tenant.

Review the plan first; without `--apply` there are no Graph calls. Confirm that the tenant read from `.env` is the approved target when applying.

```bash
python3 -m tools.run_demo setup m365-targets --with-restricted-user
python3 -m tools.run_demo setup m365-targets --with-restricted-user --apply
```

The script creates a private Team with only the publisher, relies on the Team's default SharePoint Documents library, and creates the three ACL folders in that library and the publisher's OneDrive. It creates seven shared channels; the restricted user is added only to `cs-tier2`, `logistics`, `inventory`, `payments`, and `campaign-ops`. It receives read-only folder shares for `Participants`, not `Leaders` or `Data-Stewards`. The script saves resumable progress in an ignored local state file and writes `track2/publish-config.provisioned.local.json` for the publisher. To deliberately replace an already generated config, use `--overwrite-output` on the standalone `tools.provision_m365` script.

If Team/SharePoint provisioning is still in progress, wait a few minutes and rerun the same command; do not delete the state file. For the two-account checks, sign in as both accounts before publishing and verify direct folder access and channel visibility. SharePoint inheritance or tenant sharing policy can affect effective access, so the script's successful writes alone are not proof of isolation.

### Publisher-only option

When a restricted account is unavailable and access-denial verification is intentionally out of scope, use the launcher's default publisher-only mode. The `restrictedUpn` value is ignored; no restricted user is added or shared with, and no denial is tested. The Team and channels are created for the publisher only. Folder names do not enforce security: check effective permissions and inheritance before uploading content, and do not claim access isolation was validated. State created in this mode cannot be resumed in two-account mode.

Publisher-only mode does not require `User.ReadBasic.All`; all other provisioning scopes above are still required.

```bash
python3 -m tools.run_demo setup m365-targets
python3 -m tools.run_demo setup m365-targets --interactive --apply
```

## 2. Publish the workshop content

Use `--interactive` with the `--full-demo` app, or supply a short-lived delegated `GRAPH_ACCESS_TOKEN` for `publisherUpn`. Publishing requires `User.Read`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`, `Mail.Send`, and `ChannelMessage.Send`.

```bash
python3 -m tools.run_demo setup m365-publish
```

The no-`--apply` command validates the local package and displays the planned writes without contacting Microsoft 365. Review the targets, folder permissions, and counts, then confirm the displayed tenant to authorize publishing:

```bash
python3 -m tools.run_demo setup m365-publish --interactive --apply
```

The publisher uploads documents to their pre-authorized ACL folders, sends all 15 sample emails only to the signed-in publisher's mailbox, and posts each Teams thread in its mapped channel as that publisher. It does not impersonate the sample role names or send mail to the sample recipients. Its ignored state file records publication receipts for the exact tenant, publisher, and targets so an interrupted run can resume. Preserve older receipts without target context; they can be verified read-only, but the publisher refuses to resume writes from them. The publisher backs off on explicit HTTP `429` responses; for an ambiguous failure, check the remote item before retrying to avoid duplicate posts or mail. Email `202 Accepted` means accepted for sending, not delivered or indexed.

## 3. Verify publication and search

After indexing, sign in as the demo publisher in your default browser and verify the saved receipts read-only. `--interactive` uses only the existing session and consent; it stops rather than asking for new permissions.

```bash
python3 -m tools.verify_m365 --interactive
```

The verifier checks the private Team and shared channels, resolves the SharePoint and OneDrive files at their configured paths, checks exact workshop subjects in the publisher's Outlook inbox, and reads recorded Teams threads and replies. It runs Q1–Q5 against the SharePoint, OneDrive, and Outlook Microsoft Search indexes and counts only hits matched to verified samples. Teams keyword matches come from reading the channels directly, **not** the Teams Microsoft Search index. The command exits nonzero if a read-back check fails, a search request fails, or a scenario has no matching published hit across the three tested indexes. A single source can legitimately return no hits. No restricted-user checks are run by this command.

For the separate Graph Search demo, the Teams `chatMessage` query returned HTTP `403` with `ChannelMessage.Read.All` alone. The adapter requires that scope plus `Chat.Read` or `Chat.ReadWrite`. If Teams Microsoft Search is required, review the additional delegated `Chat.Read` approval separately; the publisher and verifier do not request it. Set:

- `TRACK2_SHAREPOINT_SCOPE` and `TRACK2_ONEDRIVE_SCOPE`: KQL restrictions to the approved demo library/folders.
- `TRACK2_OUTLOOK_SCOPE`: a KQL restriction to the demo mail scope.
- `TRACK2_TEAMS_SCOPE`: a KQL restriction to the approved demo channels.

Run a source search with the test user's delegated token:

```bash
python3 -m tools.live_demo --track work --scenario Q1
```

The Graph Search API runs as the token user. Verify the publisher can open expected source URLs. Only for the two-account checks, verify that restricted items are absent from both search and direct access for the restricted user. The query restriction is an additional search filter, not an ACL.

## 4. Search the real content in the integrated demo

The Q1-Q5 Graph Search terms are aligned to the Track1 metrics in [Track4 scenarios](../track4/scenarios.json). The legacy `--track all` command in separate mode skips Graph Search; its same-identity mode can collect Fabric, Graph Search, and public-web evidence, subject to its identity and permission checks. Standalone Track 4 instead implements [native Work IQ retrieval](../track4/README.en.md#cross-tenant-native-work-iq) using a separately authenticated Track 2 user. Cross-tenant retrieval and the combined answer have not yet been verified in the target environment. A source outage is reported; local corpus content is never substituted for service results.

Do not treat M365 narrative as a measurement or proof of causality. Preserve the source link and state its limitations alongside the Track1 metric.

## Current status

The read-only publisher check verified all 60 published items, including 55 Teams messages across 18 threads in seven shared channels. Q1–Q5 returned published items on SharePoint, OneDrive, and Outlook, and each scenario matched messages retrieved directly from the Teams channels. The Teams Microsoft Search index was not verified, and second-user denial testing was intentionally omitted. See the [retrieval results by scenario](../docs/VALIDATION.en.md#track2-publisher-only-read-back-2026-11-23-kst).
