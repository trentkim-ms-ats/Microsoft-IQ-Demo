# Demo environment setup

[한국어](SETUP.md) · **English**

Use the [repository README](../README.en.md) for the ordered setup and verification commands. This page documents access requirements and troubleshooting. The demo has no offline-simulation mode: present results only from the current Fabric, Microsoft 365, or Foundry invocation.

## Runtime

```bash
python3 -m pip install -r requirements.txt
```

The SQL endpoint account needs read access to the Lakehouse tables. Standalone legacy setup can use `Authentication=ActiveDirectoryDefault`; the separate demo setup below binds SQL authentication to the selected Azure CLI account. Local CSV tests do not require packages from `requirements.txt`.

On macOS, if `mssql-python` reports that it cannot load OpenSSL even though it is installed, expose the installed library directory to the Python process. The latest verification used Homebrew's `openssl@3`:

```bash
DYLD_LIBRARY_PATH="$(brew --prefix openssl@3)/lib" python3 -m tools.verify_fabric
```

Apply `DYLD_LIBRARY_PATH` only to the command that needs it.

HTTPS requests to the Fabric API, OneLake, and Track 2's Microsoft Graph add `certifi` public CAs to Python's default trust store. Install the packages above with the same `python3` that runs the demo so it can verify public certificates even if Python has no default CA file. If your organization uses a private CA, such as for an HTTPS proxy, set `SSL_CERT_FILE` to an approved PEM CA bundle. This explicit setting takes precedence; TLS verification stays enabled.

## Separate Azure identity for Tracks 1, 3, and 4

Track 2 remains in its Microsoft 365 tenant. Run FabricIQ, WebIQ, and FoundryIQ with a different Azure account and Entra tenant. Set `IQ_AZURE_TENANT_ID` to that tenant UUID and `IQ_AZURE_ACCOUNT` to its sign-in UPN (or its federated application client ID for CI). Set `AZURE_CONFIG_DIR` to a dedicated directory outside the repository, distinct from your normal Azure CLI and Track 2 caches.

The all-track launcher and Track 1, 3, and 4 entry points load non-secret settings from the repository's ignored `.env`. Create it from `.env.example` with the README's private-file settings; process environment variables take precedence, including empty values. Enter absolute paths rather than literal `$HOME` in `.env`. The provisioning scripts fill only missing or empty generated settings and never save access tokens, API keys, passwords, or client secrets. See [Track 4 setup](../track4/README.en.md#automatic-search-and-knowledge-base-setup) for the explicit, billable provisioning stages and separate M365 consent.

Track 4 can access Track 2 only through an explicitly configured native Work IQ source and a separately authenticated Track 2 user. [`workiq-user`](../track4/README.en.md#work-iq-demo-user) prepares an isolated non-admin account and optionally grants access to the approved sample files. The temporary password is stored only in a private handoff outside the repository. [Subsequent setup](../track4/README.en.md#automatic-search-and-knowledge-base-setup) audits existing settings and applies only approved policy linking, activation, and consent; it does not create billing policies. Cross-tenant retrieval has not yet been verified.

```bash
python3 -m tools.run_demo login azure
```

The scripts compare the target against `track2/provision-config.local.json`. Where that file is absent, set `IQ_M365_TENANT_ID` and (for a user sign-in) `IQ_M365_ACCOUNT` to the Track 2 tenant UUID and publisher UPN. Keep these values out of Git. The checks reject the same tenant or publisher, a mismatched Azure login or token, and an inactive Foundry subscription.

Set the Fabric target variables to the Lakehouse in the selected Azure demo tenant. When using an existing Foundry deployment, set `AZURE_OPENAI_SUBSCRIPTION`, `AZURE_RESOURCE_GROUP`, and `AZURE_AI_ACCOUNT_NAME`; the configured Azure OpenAI endpoint must match that resource in the enabled subscription. Do not supply a Foundry API key or bearer override in this mode. Standalone Track 4 requires Fabric SQL, Ontology, GQL, native cross-tenant Work IQ, and public web evidence; it does not use the legacy Microsoft Graph Search adapter.

### Track 3 and Track 4 settings

The all-track `setup track3-model` stage creates the dedicated WebIQ resource group and deployment. The all-track verifier uses its local target file by default; the standalone Track 3 briefing requires `--provisioned-config` to select it. It does not change the Track 4 target.

After the separate login, set these values in `.env` or the process environment:

| Setting | Target and access |
| --- | --- |
| `AZURE_OPENAI_SUBSCRIPTION`, `AZURE_RESOURCE_GROUP`, `AZURE_AI_ACCOUNT_NAME` | Explicitly selected, enabled Azure subscription and approved Foundry account. The identity needs Azure read access to the account and deployment metadata. |
| `AZURE_OPENAI_MODEL`, optional `AZURE_OPENAI_ENDPOINT` | A ready deployment with Responses and Web Search support. The standalone Track 3 and Track 4 runners derive the endpoint from the configured account if omitted; an explicitly configured URL must match that account. The identity needs Entra inference access. |
| `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID` (Tracks 1 and 4) | IDs of the Lakehouse loaded with the 14 original Track 1 CSVs. The identity needs Fabric REST read access to the Lakehouse and `SELECT` access through its SQL analytics endpoint. |
| `FABRIC_ONTOLOGY_ID`, `FABRIC_GRAPH_MODEL_ID` (Tracks 1 and 4) | Existing Track 1 Ontology and materialized GraphModel. Preflight verifies their Lakehouse binding and projection; running the scenarios executes fixed read-only GQL. |
| `FOUNDRY_IQ_SEARCH_ENDPOINT`, `FOUNDRY_IQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_ONTOLOGY_SOURCE` (Track 4 only) | Existing Search service and dedicated Ontology knowledge base/source; see [Track 4 setup](../track4/README.en.md#configure-the-sources). Search must share the Fabric workspace tenant. The Azure user needs Fabric access and Search definition-read and retrieval permissions. |
| `FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_WORKIQ_SOURCE` (Track 4 only) | Separate single-source Work IQ knowledge base on the same Search service. |
| `IQ_WORKIQ_APP_ID`, `IQ_WORKIQ_CLIENT_ID`, `IQ_WORKIQ_USER_OID`, `IQ_WORKIQ_PREVIEW_ACK` (Track 4 only) | Work IQ API and public-client app IDs, intended M365 user's object ID, and explicit `acknowledged` Preview review. For automated setup, pin the approved query user's UPN in `IQ_WORKIQ_ACCOUNT`; see [cross-tenant setup](../track4/README.en.md#cross-tenant-native-work-iq). |

Track 3 needs only the Foundry configuration; it does not connect to Fabric. Track 4 resolves its SQL target from the selected Lakehouse metadata. `FABRIC_SQL_SERVER` and `FABRIC_SQL_DATABASE` remain inputs to the standalone SQL CLI, not the Track 4 runner. For a [new Track 4 answer deployment](../track4/README.en.md#run-q1q5), use the `setup track4-model` stage. It reads the subscription and dedicated resource group and account from `.env` and requires provisioning and account-scoped role assignment permissions. Normal scenario execution does not create deployments or change roles. No mode selects a replacement subscription: the owner must [reactivate a disabled subscription](https://learn.microsoft.com/azure/cost-management-billing/manage/subscription-disabled) or approve a replacement.

## Service settings

| Track | Environment/config | Required access |
| --- | --- | --- |
| FabricIQ | `FABRIC_SQL_SERVER`, `FABRIC_SQL_DATABASE` | Entra identity with SQL endpoint read access |
| WorkIQ search | `GRAPH_ACCESS_TOKEN`; `TRACK2_SHAREPOINT_SCOPE`, `TRACK2_ONEDRIVE_SCOPE`, `TRACK2_OUTLOOK_SCOPE`, `TRACK2_TEAMS_SCOPE` | Short-lived delegated token; source-specific Graph read permission and source ACL |
| Track 4 native Work IQ | Dedicated Search knowledge base/source and `IQ_WORKIQ_*` settings above | Separate Track 2 user, Work IQ enablement/billing, app consent, and managed-identity federation; no Graph token substitution |
| WorkIQ provisioning | `--interactive` (publisher-only) or `GRAPH_ACCESS_TOKEN`; local `track2/provision-config.local.json` | Delegated `User.Read`, `Team.Create`, `Team.ReadBasic.All`, `TeamMember.Read.All`, `Channel.Create`, `Channel.ReadBasic.All`, `ChannelMember.ReadWrite.All`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`; two-account setup also needs `User.ReadBasic.All` |
| WorkIQ publishing | `--interactive` or `GRAPH_ACCESS_TOKEN`; generated `track2/publish-config.provisioned.local.json` | Delegated `User.Read`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`, `Mail.Send`, `ChannelMessage.Send`; publisher-only consent |
| WorkIQ verification | `--interactive` or `GRAPH_ACCESS_TOKEN`; generated publishing config and publication receipts | Delegated `User.Read`, `Team.ReadBasic.All`, `Channel.ReadBasic.All`, `ChannelMessage.Read.All`, `Sites.Read.All`, `Files.Read.All`, `Mail.Read` |
| WebIQ / FoundryIQ | Approved deployment target and isolated Azure CLI sign-in; the all-track verifier does not accept a key or bearer override | Access to the approved deployment, Responses API, and Web Search tool availability |

Use the minimum needed Graph search scopes: SharePoint `Sites.Read.All`, OneDrive `Files.Read.All`, and Outlook `Mail.Read`. Teams `chatMessage` search needs `ChannelMessage.Read.All` plus `Chat.Read` (or `Chat.ReadWrite`). The Track2 verifier's direct channel reads need `ChannelMessage.Read.All`, not chat-read permission. The search adapter marks a source unavailable if its delegated permission or query scope is absent. The user token is not elevated to application access.

## Track2 prerequisites

In the isolated demo tenant, verify that `publisherUpn` has active Teams, SharePoint Online (including working OneDrive access), and Exchange Online service plans and an accessible mailbox. Register the single-tenant `IQ Workshop Provisioner` public client and have an authorized Entra administrator grant Microsoft Graph delegated consent **to `publisherUpn` only**, not tenant-wide. The verified run used a `Global Administrator` for consent; the publisher does not require that role when a separate administrator grants consent. See the [Track2 prerequisites](../track2/README.en.md#prerequisites) and the registration and consent commands in the Track2 guide.

## M365 target safety

Preserve ignored local state by tenant, and inspect any existing app before explicitly reusing its object ID. Create and license a separate restricted test account only if running the two-account checks; account creation and license assignment are intentionally outside the script. For a two-account setup, `python3 -m tools.run_demo setup m365-targets --with-restricted-user` prints a plan without network calls. Add `--apply` and confirm the displayed tenant to create resources. The script creates a private Team containing only the publisher, uses its default SharePoint Documents library, provisions the publisher's OneDrive, creates ACL folders, and sets read access only for the restricted user's Participants folders. It creates seven shared channels and adds that user only to the five non-leadership/non-data-quality channels. Progress is stored locally to resume asynchronous Team/channel creation.

The provisioner does not change tenant-wide sharing policies, remove existing permissions, create or license accounts, or prove effective access. Verify direct folder access and channel visibility as both users before publishing; inherited SharePoint permissions and tenant policies must be checked in the target service. The generated publisher config is `track2/publish-config.provisioned.local.json`; the publisher then uploads content to those configured targets.

`setup m365-targets` defaults to publisher-only setup and skips the restricted account, sharing, and denial checks. Applying the two-account option (`--with-restricted-user`) requires an approved short-lived delegated `GRAPH_ACCESS_TOKEN` in the process environment. Review effective permissions before uploading; publisher-only mode cannot establish restricted-user isolation, and its saved provisioning state cannot be resumed in two-account mode.

The publisher sends all 15 workshop emails to the signed-in publisher's own mailbox; sample role names are displayed as text, never impersonated. It posts Teams threads as the signed-in user to configured channels. Review the write plan with `python3 -m tools.run_demo setup m365-publish`, then add `--apply` and confirm the displayed tenant. Do not use production or shared mailboxes.

## Operational controls

- Assign a tenant owner, demo operator, budget owner, and cleanup owner.
- Use synthetic workshop content only; do not add customer data or internal records.
- Keep the publisher's ignored `.local.json` config and `publish_state.local.json` state file out of Git and backups shared outside the team.
- If demonstrating two-account access controls, verify library/folder/channel ACLs with both identities before connecting Foundry.
- Stop if a source is unsupported or access cannot be verified. The legacy Graph Search flow requires its token user to match Fabric; standalone Track 4 instead pins a separately authenticated M365 user's tenant and object ID and never assumes the two accounts are the same person.
- Retire short-lived tokens after the demo. Check email retention and remove only resources created for this demo.

## Official references

- [Fabric Lakehouse SQL analytics endpoint](https://learn.microsoft.com/fabric/data-warehouse/sql/overview)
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
