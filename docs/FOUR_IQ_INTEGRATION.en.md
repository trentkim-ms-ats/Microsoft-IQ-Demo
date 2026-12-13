# Four-IQ integration design

[한국어](FOUR_IQ_INTEGRATION.md) · **English**

This document records the recommended architecture for connecting Fabric IQ, Work IQ, Web IQ, and Foundry IQ in the Track 4 demo. It distinguishes Microsoft Learn prerequisites from controls that this repository has implemented or verified.

The [A/B split](SETUP.en.md#split-search-tenant) places Fabric, Azure AI Search, and its planner in B while web/final-answer models and M365 stay in A. Diagram groups represent services, not a requirement to put all models in the same tenant.

## Target architecture

```mermaid
flowchart LR
    U[Demo user] --> C[Track 4 client]
    C --> A["Remote Foundry Prompt Agent · pinned version"]

    subgraph T1["One administrator M365 tenant"]
        A -->|"Server-side native MCP"| KB["Five-source Foundry IQ KB · Search Basic"]
        KB --> S["SQL Fabric Data Agent → Lakehouse"]
        KB --> G["Graph Fabric Data Agent → GraphModel"]
        KB --> O[Fabric Ontology Knowledge Source]
        KB --> W[Work IQ Knowledge Source]
        KB --> E[Web Knowledge Source]
        O --> F[Fabric IQ ontology]
        W --> M["Microsoft 365 - AdilE"]
        E --> P[Public web]
    end
    KB -->|"Native grounding"| A
    A --> R["Response/call checks · evidence limitations → reviewable answer"]
```

The target is a single answer that combines:

- **Fabric IQ** for business meaning and entity relationships;
- **Fabric SQL** for repeatable approved metric calculations;
- **Work IQ** for organizational context accessible to the signed-in Microsoft 365 user;
- **Web IQ** for public, dated external context;
- **Foundry IQ** for managed retrieval and synthesis over configured knowledge sources.

Do not describe this as completed integration unless the knowledge sources, query activity, references, and source permissions have been verified end to end.

## Implementation and environment-specific evidence (documentation reconciled 2026-12-03)

Historical service evidence belongs to the [2026-11-30 approved environment](VALIDATION.en.md#post-login-verification), not a new check of replacement B. The current environment has a selected actual B subscription, but still needs a capacity-backed shared workspace and Work IQ billing/consent prerequisites.

| Capability | Implementation | Historical approved environment | Current replacement-B environment |
| --- | --- | --- | --- |
| Fabric Ontology and GraphModel | REST deployment/materialization | 14 node types, 18 edge types; 1,200 Products and 2,003 Order-to-Customer edges | Shared workspace not selected; revalidation pending |
| Fabric SQL metrics | Fixed Q1–Q5 | Five SQL results matched reference values | Revalidation pending |
| GraphModel GQL | Fixed per-scenario relationship queries | Five rows for each Q1–Q5 | Revalidation pending |
| Track 2 Microsoft 365 | Graph Search, direct channel read-back, corrected publication | Historical 60 original items and Q1–Q5 verified; Teams Search index untested | A's historical publications preserved; current demo checks AdilE functionality only, without implementing/validating access control |
| Public web search | Responses `web_search` | Eight Track 3 public scenarios passed | A models retained; not rerun in this correction pass |
| Foundry IQ knowledge bases | Search/apps/federation/unified KB and legacy separated path | Approved Search Basic and historical Ontology KB creation/read-back verified | New single-tenant unified deployment/retrieval requires separate live verification |
| Native Fabric Ontology | Activity/reference/workspace/Ontology ID checks | One native Q1 reference with data rows verified | Revalidation on new B pending |
| Native Work IQ | Separate non-admin query identity | Authentication/five-source synthesis unexecuted | Activation/permissions/billing setup and verification pending |
| One Track 4 answer | Five sources and their citations required | Full Q1–Q5 incomplete | Full Q1–Q5 incomplete |

The table records historical environments. Current default code connects a Foundry Prompt Agent **directly to the KB's native MCP**; SQL/GQL join that KB through two Data Agent sources. No App Service or own MCP server is involved. The CLI never retrieves evidence. Missing records remain unverified: native grounding does not prove full tables/per-source activity, and Work IQ assertion forwarding is a separate live check. Neither old receipts nor local tests prove new deployment/retrieval. See [architecture/usage](../track4/README.en.md#foundry-agent-architecture-and-usage), [contract](../track4/contracts.en.md) and [evidence](VALIDATION.en.md).

## 1. Fabric IQ: business meaning and relationships

The Track 1 Lakehouse contains the 14 original workshop CSV-backed tables and an ontology with 14 node types and 18 edge types. Its graph includes relationships such as `Order -> Customer`, `Payment -> Order`, and `CampaignAttribution -> Campaign/Order`.

### Recommended use

1. Register the Fabric ontology item as a **Fabric Ontology knowledge source** in Foundry IQ.
2. Reference the knowledge source from a knowledge base.
3. Attach native KB MCP directly to the remote Prompt Agent through project managed identity, invoking as the approved user.
4. Add the Lakehouse SQL Data Agent to the same KB. Without complete returned tables/execution records, immutable Q1–Q5 metric verification remains unverified.
5. Use Ontology retrieval for business meanings and relationships.
6. Add the GraphModel Data Agent to the same KB and show the example template, rows and execution-trace limitation.

Ontology activity does not prove GraphModel GQL execution. Preflight checks the separate Graph Data Agent's source identity; native grounding alone does not prove structured rows/execution. A Data Agent query template is not the actual executed fixed GQL.

### Configuration boundaries

- **Azure AI Search** hosting the Foundry IQ knowledge bases and the Fabric workspace must share a Microsoft Entra tenant. Web/final-answer models need not share it.
- The signed-in identity needs Fabric read access and the appropriate Foundry IQ/Azure AI Search permissions.
- Fabric Ontology knowledge sources are public preview and query the source directly rather than ingesting an index.
- The Knowledge Source retrieval path uses the caller's access token for Fabric authorization.
- GraphModel GQL is also preview. The documented Graph REST API requires a viewer workspace role and `Workspace.Read.All` or `Workspace.ReadWrite.All` for delegated calls. The existing Fabric CLI `user_impersonation` delegated token also succeeded in this environment.
- Graph decimal properties are represented as source strings in this repository. Use SQL Decimal values for approval calculations and graph projection values only for relationship-level demonstration.

Relevant documentation:

- [Create an Ontology Agent in Foundry IQ](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-create-agent-foundry-iq)
- [Create a Fabric Ontology knowledge source](https://learn.microsoft.com/en-us/azure/search/agentic-knowledge-source-how-to-fabric-ontology)
- [Fabric GraphModel Execute Query](https://learn.microsoft.com/en-us/rest/api/fabric/graphmodel/items/execute-query%28beta%29)

## 2. Work IQ: workplace context in one or multiple tenants

Track 2 may share the Azure/Fabric tenant; existing separate-tenant configurations remain supported. Diagram groups represent service boundaries, not mandatory directory separation. Sharing a tenant or assigning Azure roles alone does not make Track 2 content searchable. The Azure operator, publisher, and admin may share a suitably authorized account, but the Work IQ query user remains a separate non-admin and all four login caches stay isolated.

A native Work IQ knowledge source must be configured with:

- Work IQ enabled in the Microsoft 365 tenant;
- a usage-based Work IQ billing plan and assigned querying users;
- a customer-owned Microsoft Entra app registration;
- the `access_as_user` delegated scope;
- the `WorkIQAgent.Ask` delegated permission and required tenant consent;
- a Foundry IQ service managed identity with the correct federated credential;
- a client app that signs in the user and obtains an app-audience user assertion;
- the assertion in `x-ms-query-work-iq-source-authorization` on retrieval calls.

The app registration and Foundry IQ service relationship follows Microsoft Entra federation rules:

- If the app and Foundry IQ service are in the same tenant, `tenantId` may be omitted.
- If they are in different tenants, specify the app registration tenant ID.
- The federated credential ID is the credential object ID, not the credential name or Foundry service principal ID.
- The Work IQ knowledge source exchanges the user assertion for a delegated Work IQ token and applies the signed-in user's Microsoft 365 permissions.

The Work IQ knowledge source is public preview. Microsoft documents that it can perform action-like capabilities in preview, so access must be limited and governance reviewed before enabling it. Fixed prompts do not restrict access to workshop folders: use an isolated demo user whose accessible data is appropriate for the demonstration. Work IQ retrieval can take 40-60 seconds or longer and requires a bounded timeout.

### Microsoft 365 login options

| Option | Advantages | Constraints |
| --- | --- | --- |
| Separate Track 2 publisher login | Uses the account that published the workshop documents and mailbox content | Requires two signed-in identities and explicit account selection; never imply that the Azure and M365 identities are the same |
| Invite an Azure tenant user to Track 2 | Potentially provides one demo account across surfaces | The guest sees only explicitly shared data; guest/cross-tenant behavior must be tested for Work IQ |

The Microsoft Graph message-search documentation says users search their own mailbox and cannot search delegated mailboxes. It also confirms that search runs for the signed-in user and enforces item permissions. These statements do not establish native Work IQ behavior for guests or another tenant. Cross-tenant Work IQ behavior remains an implementation question and must be verified before presentation.

Relevant documentation:

- [Create a Work IQ knowledge source](https://learn.microsoft.com/en-us/azure/search/agentic-knowledge-source-how-to-work-iq)
- [Enable Work IQ API in your organization](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/work-iq/enable-work-iq)
- [Microsoft Search API](https://learn.microsoft.com/en-us/graph/api/resources/search-api-overview)
- [Search Outlook messages](https://learn.microsoft.com/en-us/graph/search-concept-messages)

## 3. Web IQ: public external context

Unified Track 4 uses a native `web` Knowledge Source; Track 3 retains its separate Foundry Web Search path. Queries contain generic synthetic-demo topics and instruct the planner not to send retrieved enterprise content, identifiers or metrics to web search. Instructions are not service-enforced data-loss prevention; review policies before expanding to sensitive real data.

For each public source, show:

- source URL;
- publication or retrieval time;
- whether it is a status notice, policy statement, or news article;
- which internal claim it does and does not support.

A public payment-provider notice must not be presented as proof of the root cause of a specific internal order.

## 4. Foundry IQ: managed retrieval and synthesis

Approved `track4-agent` prepares the project/system identity, minimum roles, native connection and remote Prompt Agent under the existing answer account, binding SQL/Graph Data Agents, Ontology, Work IQ and Web to `FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE`. Foundry executes native KB MCP directly and the same agent answers. The CLI never calls `tools.foundry_knowledge.retrieve`, direct SQL/GQL or a separate synthesis model. Agent Service supplies Search user context; separate Work IQ assertion support and source-level execution/metric validation remain unverified.

The KB must contain one `fabricOntology`, `workIQ` and `web` source plus two distinct `fabricDataAgent` sources. All five use `alwaysQuerySource`/`failOnError`, with source-name/activity/reference/Data Agent identity checks. Errors and missing evidence block; only the documented nonblocking document-size warning is retained and allowed. Web remains structured summarized grounding; SQL retains full metric reconciliation.

Preserve the old three-source KB and prepare the five-source KB under a new name. `--legacy-direct` retains old execution only for diagnostics and is excluded from whole-demo acceptance. Local checks do not establish live success or repair existing Fabric capacity/Ontology failures. See the [native Data Agent source contract](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-fabric-data-agent) and [function tools](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/function-calling).

For validation, a Work IQ retrieval should show:

- `activity.type == "workIQ"`;
- a matching `knowledgeSourceName`;
- `references.type == "workIQ"`;
- nonempty reference passages linked to successful activity; missing structured citation metadata alone is not failure;
- `citationMetadataStatus` availability; validate supplied citations' filtering/safe HTTPS links without inferring citation flags from inline links;
- the signed-in user's identity;
- success or a source-specific 400, 206, or 502 failure.

`[workiq-N]` identifies an excerpt of returned Work IQ text. Original-document verification and retrieval success are separate; the [structured citation example](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq#work-iq-specific-response-fields) is not enforced as mandatory for every valid response. See the [response contract](../track4/contracts.en.md) for classification details.

## 5. Implementation and verification sequence

1. **Confirm prerequisites**
   - In a single tenant, set Azure/Fabric and Microsoft 365 IDs to the same UUID; otherwise pin both configured tenants.
   - Confirm Preview eligibility, regional support, billing, licensing, consent, and the demo identities.
   - Confirm Azure AI Search hosting the Foundry IQ knowledge bases and the Fabric workspace share a tenant.

2. **Create the Fabric knowledge source**
   - Select the existing ontology through OneLake catalog or the Azure AI Search REST/SDK path.
   - Create a dedicated knowledge base for the runner.
   - Run known entity and relationship questions.
   - Compare retrieval activity and answer citations against SQL and GQL evidence.

3. **Create the Work IQ knowledge source**
   - Enable Work IQ and assign the billing plan.
   - Create the customer app registration and delegated consent.
   - Create the federated credential on the app for the Foundry IQ managed identity.
   - Authenticate the intended M365 user and send the app-audience assertion.
   - Verify activity and workIQ references with known workshop documents.
   - Reject unverified or inaccessible results rather than substituting cached evidence.

4. **Integrate and present**
   - Keep source success, no-evidence, failure, and skipped states visible.
   - Distinguish SQL facts, Graph facts, Work IQ citations, public Web citations, and model synthesis.
   - Keep timeouts and partial-source behavior explicit.
   - Confirm that missing evidence or a missing citation blocks standalone synthesis.

5. **Run safety checks**
   - Query as the configured demo user.
   - Test expired, malformed, and missing user assertions.
   - Test source outages and partial knowledge-base responses.
   - Repeat Q1-Q5 calculations and citation checks.
   - Confirm that no internal content is sent to public Web Search.

## Demo result criteria

A source-connected answer is ready to present only when the demo can show:

- the exact source used;
- the signed-in identity and effective access scope;
- query or retrieval activity from the current run;
- source references or trace IDs;
- SQL denominator and metric caveats;
- public citation boundaries;
- explicit failure and no-evidence states.

Permission assignment alone is not integration. The previously verified answer combined Fabric SQL and public web evidence; separate Graph queries and Microsoft 365 checks did not prove their use in that answer. The five-source Track 4 path still requires configured knowledge bases and verification of Ontology and Work IQ retrieval in the target tenants.
