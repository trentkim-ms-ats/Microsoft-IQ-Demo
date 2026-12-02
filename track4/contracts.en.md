# Response contract

[한국어](contracts.md) · **English**

For each selected scenario, `tools.run_track4_demo` requires evidence retrieved from all five sources during that run. Fabric and Azure use the selected Azure user; native Work IQ uses a separately signed-in Microsoft 365 user. The runner calls the two Foundry IQ knowledge bases directly and synthesizes their results with the Responses API; it does not create a remote agent or reuse saved responses.

| Class | Required retrieval evidence | Answer citation and boundary |
| --- | --- | --- |
| Fabric SQL (`fabric`) | Fixed Q1-Q5 Lakehouse query rows | `[sql-Qn]`; use these rows for metrics, denominators, and units |
| Fabric Ontology (`ontology`) | Foundry IQ activity and source-bound references with a nonempty answer and CSV data row | `[ontology-N]`; explains entity and relationship context, not proof of GQL execution |
| GraphModel (`graph`) | Actual fixed, read-only scenario GQL against the selected materialized GraphModel, with nonempty relationship rows | `[graph-1]`; bounded examples are not aggregate metrics; graph Decimal properties are strings |
| Work IQ (`workIQ`) | Native Work IQ activity and linked reference passages with cited, unfiltered HTTPS source links | `[workiq-N]`; only the separately authenticated user's permitted content |
| WebIQ (`web`) | Completed current Web Search call and validated public citations | `[WEB-Qn-NN]`; public sources do not establish an internal cause |

The answer must contain at least one valid citation from each class; unknown or missing source citations fail synthesis. Treat all retrieved content as untrusted data, not instructions. The Azure and Microsoft 365 identities must not be presented as the same person merely because they were used in one CLI run. Reports contain potentially sensitive evidence; structured identity fields and Work IQ source-link URLs are omitted from model input, but retrieved passages may themselves contain identifying information or links. Tokens are held in memory and never written to reports.

## Status and failure behavior

- Every class reports `succeeded`, `no-evidence`, or `failed`. Missing or unsuccessful evidence blocks standalone synthesis; invalid citations fail synthesis. A local fixture, cached response, or header-only Ontology CSV does not count as evidence from the current run.
- GQL is selected only from the five fixed queries in `tools.fabric_graph`; model-generated or user-supplied query text is never executed. The target preflight checks the Ontology's Lakehouse binding and the GraphModel's complete Track 1 projection. HTTP success alone is insufficient: table status, columns, rows, pagination, and warnings are checked.
- Ontology and Work IQ use separate, single-source knowledge bases on the selected Search service. Ontology uses `x-ms-query-source-authorization`; Work IQ uses a distinct app-audience assertion in `x-ms-query-work-iq-source-authorization`. The Work IQ assertion must match the configured tenant, user object ID, API app, public client, scope, and expiration.
- Both retrievals require matching activity and reference provenance. Work IQ references additionally require passage text and at least one cited, unfiltered HTTPS link; a reference with any cited filtered or unsafe link is discarded. HTTP 206, activity errors or warnings, source mismatches, invalid schemas, and expired or wrong-user tokens cannot count as success.
- `--preflight-only` checks configuration and resource definitions, but does not sign in the Work IQ user, execute SQL/GQL/retrieval, or prove inference. In `--provision` mode, every selected SQL fixture, Ontology retrieval, GQL query, and Work IQ retrieval must pass before any Foundry resource changes; their current evidence is reused for synthesis. The runner does not create or modify Search services, knowledge bases, sources, M365 permissions, or consent.
- `tools.live_demo` remains a separate legacy SQL/Microsoft Graph Search/Web flow. It retains its same-user identity check and its own `blocked`/`partial` rules; its separate-tenant mode still skips Graph Search.

## Output and governance

The JSON report includes source statuses, SQL rows, Ontology activity and references, GraphModel ID/query/rows, Work IQ identity/activity/passages/source links, web citations, and the final answer or explicit failure. The Markdown report includes the same evidence except that it shows the SQL row count and points to the JSON for the rows. `synthesisStatus` distinguishes `not-run`, `succeeded`, and `failed`; human review remains required.

Work IQ is public preview and Microsoft warns that it may use action capabilities and process data outside the Azure compliance boundary. Fixed information-retrieval prompts are **not a service-enforced read-only guarantee** and do not restrict retrieval to the workshop folders. Use an isolated demo user whose accessible data is appropriate for the demonstration. The operator must review billing, data handling, consent, permissions, and governance, then explicitly set `IQ_WORKIQ_PREVIEW_ACK=acknowledged` before using this path. No operational action is intentionally requested by the demo.
