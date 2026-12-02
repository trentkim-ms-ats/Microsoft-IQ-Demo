# Four-IQ integration design

[한국어](FOUR_IQ_INTEGRATION.md) · **English**

This document records the recommended architecture for connecting Fabric IQ, Work IQ, Web IQ, and Foundry IQ in the Track 4 demo. It distinguishes Microsoft Learn prerequisites from controls that this repository has implemented or verified.

## Target architecture

```mermaid
flowchart LR
    U[Demo user] --> A[Track 4 runner and Responses API]

    subgraph T1[Azure and Fabric tenant]
        A --> S[Fabric SQL metrics]
        A --> K1[Ontology knowledge base]
        A --> K2[Work IQ knowledge base]
        A --> G[Materialized GraphModel GQL]
        A --> W[Foundry Web Search]
        K1 --> F[Fabric IQ ontology]
    end

    subgraph T2[Separate Microsoft 365 tenant]
        K2 --> M[Work IQ documents, mail, meetings, and Teams]
    end
```

The target is a single answer that combines:

- **Fabric IQ** for business meaning and entity relationships;
- **Fabric SQL** for repeatable approved metric calculations;
- **Work IQ** for organizational context accessible to the signed-in Microsoft 365 user;
- **Web IQ** for public, dated external context;
- **Foundry IQ** for managed retrieval and synthesis over configured knowledge sources.

Do not describe this as completed integration unless the knowledge sources, query activity, references, and source permissions have been verified end to end.

## Current repository status

| Capability | Current implementation | Verified status |
| --- | --- | --- |
| Fabric ontology and GraphModel | REST deployment and materialization | 14 node types and 18 edge types; 1,200 Product nodes and 2,003 Order-to-Customer edges in smoke checks |
| Fabric SQL metrics | Lakehouse SQL endpoint, fixed Q1-Q5 | Track 1 compared all five SQL query results against the local reference; Track 4 uses the same fixed queries |
| GraphModel GQL | Track 4 executes a fixed read-only relationship query for each scenario | Q1–Q5 returned five rows each against the existing GraphModel; the full five-source answer remains unverified |
| Track 2 Microsoft 365 | Delegated Microsoft Graph Search and direct channel read-back | Verified all 60 published items and Q1–Q5; Teams Search and restricted-user denial not tested |
| Public web search | Foundry Responses API `web_search` | Verified eight Track 3 public scenarios; the current five-source Track 4 answer was not run |
| Foundry IQ knowledge bases | Staged Search, Work IQ app/federation, and knowledge-base setup; Track 4 calls two single-source knowledge bases | Search is not configured in the demo environment; applying the setup and retrieving from the knowledge bases have not been verified |
| Native Fabric Ontology knowledge source | Track 4 requires an existing source and checks activity, references, workspace and Ontology IDs | Source and knowledge base must be configured; target-environment verification is pending |
| Native Work IQ knowledge source | Track 4 implements separately authenticated, source-bound Work IQ retrieval | Source, authentication, and cross-tenant setup have not been verified in the target environment |
| One Track 4 answer | Responses API synthesis requires SQL, Ontology, GQL, native Work IQ, and web evidence with citations | Five-source path is implemented but full scenario execution has not been verified |

The standalone Track 4 runner blocks synthesis if any of the five sources is missing. It calls knowledge bases directly; it does not create a remote agent. The older `tools.live_demo` Graph Search path remains separate. See the [all-track setup](../README.en.md#3-set-up-one-stage-at-a-time), [Track 4 contract](../track4/contracts.en.md), and [validated evidence](VALIDATION.en.md).

## 1. Fabric IQ: business meaning and relationships

The Track 1 Lakehouse contains the 14 original workshop CSV-backed tables and an ontology with 14 node types and 18 edge types. Its graph includes relationships such as `Order -> Customer`, `Payment -> Order`, and `CampaignAttribution -> Campaign/Order`.

### Recommended use

1. Register the Fabric ontology item as a **Fabric Ontology knowledge source** in Foundry IQ.
2. Reference the knowledge source from a knowledge base.
3. Call the knowledge base from Track 4; attaching it to a remote Foundry agent is a separate alternative.
4. Keep the fixed SQL Q1-Q5 calculations for approved numeric metrics.
5. Use Ontology retrieval for business meanings and relationships.
6. Execute the separate fixed, read-only GQL query and show the query and returned rows.

Microsoft Learn distinguishes Ontology grounding from an explicit Graph query: Ontology retrieval activity shows that the knowledge source was used, but it does not prove a materialized GraphModel GQL query occurred. Track 4 records its direct GQL call separately.

### Configuration boundaries

- Foundry IQ and the Fabric workspace must be in the same Microsoft Entra tenant.
- The signed-in identity needs Fabric read access and the appropriate Foundry IQ/Azure AI Search permissions.
- Fabric Ontology knowledge sources are public preview and query the source directly rather than ingesting an index.
- The Knowledge Source retrieval path uses the caller's access token for Fabric authorization.
- GraphModel GQL is also preview. The documented Graph REST API requires a viewer workspace role and `Workspace.Read.All` or `Workspace.ReadWrite.All` for delegated calls. The existing Fabric CLI `user_impersonation` delegated token also succeeded in this environment.
- Graph decimal properties are represented as source strings in this repository. Use SQL Decimal values for approval calculations and graph projection values only for relationship-level demonstration.

Relevant documentation:

- [Create an Ontology Agent in Foundry IQ](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-create-agent-foundry-iq)
- [Create a Fabric Ontology knowledge source](https://learn.microsoft.com/en-us/azure/search/agentic-knowledge-source-how-to-fabric-ontology)
- [Fabric GraphModel Execute Query](https://learn.microsoft.com/en-us/rest/api/fabric/graphmodel/items/execute-query%28beta%29)

## 2. Work IQ: workplace context across tenants

Track 2 is published in a separate Microsoft 365 tenant. Adding the Track 4 Azure identity to that tenant or assigning it an Azure role does not by itself make the Track 2 content searchable.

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

Keep the existing Track 3 Foundry Web Search path for public status, service notices, and published guidance. Do not put internal customer, order, campaign, mailbox, Teams, or Graph identifiers into public search prompts.

For each public source, show:

- source URL;
- publication or retrieval time;
- whether it is a status notice, policy statement, or news article;
- which internal claim it does and does not support.

A public payment-provider notice must not be presented as proof of the root cause of a specific internal order.

## 4. Foundry IQ: managed retrieval and synthesis

The Track 4 runner retrieves from dedicated Foundry IQ Fabric Ontology and Work IQ knowledge bases, executes fixed Fabric SQL and GQL queries, and collects Web Search citations. It sends these five evidence classes to the Responses API, requiring source-bound activity and reference citations. Both native retrieval paths and the resulting combined answer still need verification against configured knowledge bases; previous synthesis runs covered SQL and web only.

SQL Q1–Q5 and read-only GQL are explicit pre-synthesis evidence. A knowledge base attached to an agent does not prove that an answer used a specific tool or graph traversal. Each dedicated knowledge base must contain only its selected source; adding Work IQ to the Ontology knowledge base blocks preflight.

For validation, a Work IQ retrieval should show:

- `activity.type == "workIQ"`;
- a matching `knowledgeSourceName`;
- `references.type == "workIQ"`;
- cited source data and target links;
- the signed-in user's identity;
- success or a source-specific 400, 206, or 502 failure.

## 5. Implementation and verification sequence

1. **Confirm prerequisites**
   - Identify the Azure/Fabric tenant and separate Microsoft 365 tenant.
   - Confirm Preview eligibility, regional support, billing, licensing, consent, and the demo identities.
   - Confirm the Foundry IQ service and Fabric workspace are in the same tenant.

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
   - Query as an authorized user and a restricted user.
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
