# Validation status

[한국어](VALIDATION.md) · **English**

## Repository checks

The local test suite validates source data integrity, Fabric deployment helpers, and service adapter contracts. These checks do not contact Microsoft services or establish that a demo run succeeded.

```bash
python3 -m tools.run_demo check
python3 -m unittest discover -s tests
```

All **67 scoped files** matched the pinned upstream revision in [Sources](../SOURCES.en.md) byte-for-byte, with no missing or extra files: 14 Track 1 CSVs (23,009 data rows) and 53 Track 2 content-definition and generated files. The local check also covers the four Korean and English Track 1 notebooks, the original 60-item Track 2 corpus and manifests, the 27 English Word copies, scenario coverage, the `.env.example` schema, and local Markdown links and anchors. English Word copies are outside the publishing scope.

The Fabric, M365 app, M365 targets, M365 publish, Track 4 model, Search, and knowledge-base plans passed without applying changes. The Search and knowledge-base plans used a temporary resource-group override. The M365 consent, new Track 3 model, and Work IQ auth plans reported missing CLI cache, resource group, and admin settings, respectively. Existing M365 and Track 3 resources were reused for verification. A plan is not evidence that new resources can be deployed with the selected permissions, capacity, or billing configuration.

<a name="live-acceptance-gates"></a>

## Acceptance criteria

<a name="post-login-verification"></a>

### Post-login verification on approved resources (2026-11-30 UTC)

`python3 -m tools.run_demo run --apply --m365-sso` checked all four tracks in order without a confirmation prompt or a new permission request. The aggregate result was **`incomplete` (exit code `1`)**. The private report is `outputs/verification/20261130T165343747867Z/verification.json`.

| Track | Result from this run |
| --- | --- |
| 1 · Fabric IQ | **Passed.** Reused the existing items. All 14 original CSVs matched Lakehouse SQL, including duplicates and nulls (23,009 rows, zero mismatches). SQL Q1–Q5 matched the reference values and counts of `60 / 2 / 4 / 2 / 81`; each GraphModel GQL query returned five relationship rows. |
| 2 · Work IQ | **Passed.** Reused publisher SSO and read back 60 samples without republishing (15 SharePoint, 12 OneDrive, 15 Outlook, and 18 Teams threads containing 55 messages). Q1–Q5 matched in SharePoint, OneDrive, and Outlook search and in direct Teams channel reads. The Teams search index and restricted-user denial were not tested. |
| 3 · Web IQ | **Passed.** All three workshop and five demo scenarios passed the public web search and citation checks on the existing Foundry deployment. Accepted distinct citations: workshop `4 / 2 / 6`, demo `7 / 6 / 9 / 7 / 5`. |
| 4 · Foundry IQ | **Partially verified; track blocked.** Reused the approved Search Basic service and planning model, created and read back the Ontology source and single-source knowledge base, retrieved one native Ontology reference with data rows for Q1, and received a completed inference response from the answer model. Native Work IQ authentication and the five-source Q1–Q5 synthesis did not run. Follow the detailed report reference in `track4.json`. |

The isolated M365 administrator could see no enabled Azure subscription and only one active billing agreement, a legacy MOSP agreement. The Graph spending-policy read returned HTTP `403`, so policy existence was not verified. Work IQ Preview acknowledgement and querying-user and app settings were also absent. Track 4 remains blocked until the approved billing target, user assignment, Preview enablement, and separate consent are in place. This run verified reuse of approved resources and creation of Ontology definitions, not an empty-tenant rebuild.

### Verification after rebuilding `.env` (2026-11-30 UTC)

Setup followed the README starting without a `.env` file. It created a fresh Lakehouse, Ontology, and GraphModel in the approved Fabric workspace and saved their IDs to `.env`. The existing M365 app, publisher consent, published items, and Foundry models were verified and reused. Spark double-rounded the Q4 cancellation rate to `17.14%`; both notebooks now divide the cancellation count by the order count before rounding once to `17.13%`. Track 2's Graph provisioning and publishing clients now use the same verified CA configuration as the other demo requests.

`python3 -m tools.run_demo verify --m365-interactive --include-native-workiq` returned **`incomplete` (exit code `1`)**. The private report is `outputs/verification/20261130T155932943372Z/verification.json`.

| Track | Result from this run |
| --- | --- |
| 1 · Fabric IQ | All 14 original CSVs matched Lakehouse SQL, including duplicates and nulls (23,009 rows, zero mismatches). SQL Q1–Q5 matched the reference values and counts of `60 / 2 / 4 / 2 / 81` rows. The Ontology's 14 Lakehouse bindings and the GraphModel's 14 node types and 18 edge types passed verification. Each GQL scenario returned five relationship rows. |
| 2 · Work IQ | Read-back verified all 60 items without republishing (15 SharePoint, 12 OneDrive, 15 Outlook, and 18 Teams threads containing 55 messages). Q1–Q5 matched in all three Graph indexes and in direct Teams channel reads. The Teams search index and restricted-user denial were not tested. |
| 3 · Web IQ | All three workshop and five demo scenarios passed the web search and citation checks. Accepted distinct citations: workshop `4 / 4 / 8`, demo `8 / 6 / 9 / 7 / 6`. |
| 4 · Foundry IQ | **Blocked.** Fabric, GraphModel, and answer-model metadata checks passed. The Search and knowledge-base plans were checked against the new Ontology and the `gpt-5.6-sol` planning deployment, but no Search service was created. Work IQ user sign-in and Q1–Q5 did not run. |

At the time, Search Basic approval and [native Work IQ setup](../track4/README.en.md#automatic-search-and-knowledge-base-setup) were outstanding. The later verification above used the approved Search Basic service. Existing publisher-only Graph consent does not meet the native Work IQ requirements.

### Previous verification (2026-11-29 UTC)

`python3 -m tools.run_demo verify --m365-interactive` exercised all four stages and exited `1`. The private aggregate report at `outputs/verification/20261129T154041740775Z/verification.json` preserves the first attempts. The targeted rechecks below are separate evidence and do not change that report's `incomplete` status.

| Track | Verified result |
| --- | --- |
| 1 · Fabric IQ | All 14 Lakehouse SQL tables matched the original CSVs, including duplicate rows and nulls (23,009 rows, zero mismatches). Fixed SQL Q1–Q5 returned `60 / 2 / 4 / 2 / 81` rows with metric values matching the local reference. The existing Ontology binding and 14-node-type, 18-edge-type GraphModel projection passed, and each GQL query returned five relationship rows. The first run lost its SQL connection on Q5; `track1-recheck.json` records the successful full Track 1 recheck with separate metric sessions. Neither the Ontology UI nor every graph row was audited. |
| 2 · Work IQ | Delegated read-back verified all 60 published items: 15 SharePoint files, 12 OneDrive files, 15 Outlook samples in the publisher's inbox, and 18 Teams threads (55 messages across seven shared channels). Q1–Q5 found relevant results in all three tested Graph indexes and in direct channel reads, without failures. Teams Microsoft Search and restricted-user denial were not tested. This is not native Work IQ retrieval. |
| 3 · Web IQ | All eight public scenarios passed the web search and citation gate across the aggregate run and a targeted recheck. Accepted distinct citations: workshop `3 / 4 / 7`, demo `9 / 8 / 6 / 5 / 7`. Workshop Q2 initially returned two out-of-policy citations and its answer was withheld. After constraining the prompt to the exact official hosts, the Q2 recheck returned four accepted citations and none rejected. The gate was not relaxed. Review the cited material itself before presenting. |
| 4 · Foundry IQ | **Blocked at metadata preflight.** Identity, catalog, Lakehouse, GraphModel, and Foundry deployment checks were `ready`, but `FOUNDRY_IQ_SEARCH_ENDPOINT` was unset and a read-only inventory found no visible Azure AI Search service in the selected subscription. Work IQ preflight and user sign-in did not run. Neither native retrieval path nor any five-source answer was exercised. |

The verification did not provision resources, republish samples, grant consent, or enable Preview. To complete Track 4, follow the [approved Search, Work IQ, and knowledge-base setup](../README.en.md#3-set-up-one-stage-at-a-time), then run `python3 -m tools.run_demo verify --m365-interactive --include-native-workiq` and inspect Q1–Q5 against the [current five-source contract](../track4/contracts.en.md). Historical SQL + Web results below do not satisfy that contract.

### Ordered run review (2026-11-23 UTC)

The 14 original Track 1 files passed the local manifest checks, the Track 2 publisher-only provision and publishing plans validated without writes, and both WebIQ catalogs passed configuration checks. `materialize_graph.py --verify-only` read the existing Ontology and GraphModel definition and executed both GQL smoke queries without a refresh. It reported the graph type and counts above; nine Decimal properties are represented as source strings in the graph only. Eligibility/UI state and every other graph row were not checked by this command.

The historical Track 4 metadata preflight passed with the dedicated login, the previously verified target and a trusted CA bundle; it did not include the new Ontology knowledge base checks. An initial invocation without identity settings was blocked as designed; another without the CA bundle failed TLS verification. The existing-target runner accepts the validated same-account `services.ai.azure.com` endpoint, as the provisioned path already did. Metadata readiness alone does not establish SQL execution, inference, Ontology retrieval, or current citation quality.

A fresh ordered run using `--track3-provisioned-config track3/foundry.provisioned.local.json` passed all three workshop and five demo WebIQ scenarios. Its reports are under `outputs/track3/20261123T150032011814Z-{workshop,demo}/`; human source review is still required. The 53 bundled Track 2 source files were also compared byte-for-byte with the archived source revision with no differences or extra files in those source directories.

The same ordered run subsequently passed all five Track 4 scenarios on the previously provisioned dedicated target using its existing-target path. Fabric returned `60 / 2 / 4 / 2 / 81` rows, each scenario had accepted web evidence and a completed synthesis response, and WorkIQ was skipped. The fresh report is `outputs/track4/20261123T150638052912Z/demo.json`. This rerun did not revalidate Track 2 or prove a native Foundry IQ connector; the earlier Track 2 read-back below remains historical.

### Dedicated Track 4 deployment and demo (2026-11-23 UTC)

`python3 -m tools.run_track4_demo --provision "$AZURE_OPENAI_SUBSCRIPTION"` verified the existing workshop Lakehouse with the selected Azure account before creating a separate, keyless Foundry account in `rg-iq-foundryiq` (East US). ARM confirmed `gpt-6.2-sol` version `2026-11-17` in `Succeeded`, with `GlobalStandard`, 400 capacity units, and no automatic version upgrade. The signed-in user received inference access only at the new account scope. The existing Lakehouse and other deployments were not modified.

The full run exited `0`. The inference smoke test and all five synthesis requests returned completed responses with IDs. Q1–Q5 returned `60 / 2 / 4 / 2 / 81` Fabric rows and `4 / 6 / 6 / 6 / 5` distinct accepted web citations, respectively. Raw JSON and the Markdown report were saved locally under `outputs/track4/20261123T062117571901Z/`. No prior report or Track 2 data was read. These checks establish that the pipeline works, not that every generated interpretation or citation is presentation-ready.

A second invocation with `--scenario Q1` also completed. The deployment ETag, model version, and capacity were unchanged after provisioning was reapplied.

### Dedicated Track 3 deployment (2026-11-23 UTC)

`tools.provision_track3_foundry --apply` created `rg-iq-webiq` and `iq-webiq-a9737323` in `eastus` under the existing Azure subscription, and deployed `gpt-5.6-sol` version `2026-07-09` (`GlobalStandard`). Azure confirmed the account and deployment were `Succeeded`, local key authentication was disabled, and the signed-in user had `Cognitive Services OpenAI User` on the new account. A plain Responses request completed. Briefing requests hit HTTP 429 at the initial allocation of 100 capacity units, so only the new deployment was increased to 400, which is now the provisioner default. The previous `trentkim-foundry-resource` deployment kept its 500 units.

Reapplying at 400 capacity units reused the resources and account-scoped role. Running the briefing with `--provisioned-config track3/foundry.provisioned.local.json --profile all` exited `0`; all eight scenarios returned a response ID, a completed web search, and valid citations. Reports are under `outputs/track3/20261123T014006763222Z-workshop/` (Q1–Q3: 4, 4, 4 distinct citations) and `outputs/track3/20261123T014006763222Z-demo/` (Q1–Q5: 8, 9, 7, 7, 5 distinct citations).

### Track 3 rerun on the shared Foundry account (2026-11-23 UTC)

ARM confirmed the existing subscription was `Enabled` and the approved `gpt-5.6-sol` deployment was `Succeeded`. Plain inference initially returned `401 PermissionDenied`; the selected user only had `Owner`, which has no inference data actions. `Cognitive Services OpenAI User` was assigned at the Foundry account scope. A plain Responses request then completed on the same resource's `services.ai.azure.com` endpoint; the `openai.azure.com` endpoint had still returned 401 at the time of that comparison. The standalone runner now accepts the explicitly configured Foundry endpoint only if its subdomain matches the selected resource.

The first search returned out-of-policy citations in workshop Q2 and Q3, and those answers were withheld. The runner now includes the exact hostname policy in the workshop prompt in addition to the search filter and validator. The citation gate was not relaxed. A subsequent `--profile all` run completed both profiles in one invocation (exit `0`).

| Profile | Distinct accepted citations by scenario | Successful report directory |
| --- | --- | --- |
| Workshop | Q1: 4, Q2: 2, Q3: 6 | `outputs/track3/20261123T003115277099Z-workshop/` |
| Demo | Q1: 6, Q2: 8, Q3: 7, Q4: 7, Q5: 7 | `outputs/track3/20261123T003115277099Z-demo/` |

Every listed scenario returned a response ID and at least one completed Web Search call. A successful citation gate confirms retrieval, not that an incident occurred. For example, the workshop payment-provider run cited official status pages but marked the incident check inconclusive. No cached result was used, and Tracks 2 and 4 were not run.

### Ordered Track 3 and Track 4 run (2026-11-22 UTC)

`python3 -m tools.run_tracks_3_4` reused the selected dedicated Azure CLI login. It ran Track 3 before Track 4, and both returned `blocked` without making model requests. Azure Resource Manager confirmed the selected subscription was `Disabled`, with no enabled subscription in the dedicated profile. Track 4 also received HTTP 401 for the previous demo Lakehouse. The same token could list Fabric workspaces, but that workspace was not among the ones visible to this login. No substitute results or access changes were made. Restore the selected subscription and verify read access to the prepared Lakehouse before rerunning.

### Historical combined run (2026-11-22 UTC)

The former `tools.run_track34_demo` command returned `blocked` (exit `1`) and wrote JSON and Markdown reports under `outputs/track34/`. It has been replaced by the [standalone Track 3 and Track 4 commands](DEMO.en.md#verification-commands). The catalogs passed, but the dedicated login profile was not configured, so the batch did not query the services. A separate Azure Resource Manager read confirmed that the prior Foundry subscription was `Disabled`.

An independent read-only check against the existing Fabric demo Lakehouse used the historical Fabric account, distinct from Track 2. It exposed an unsupported `Connection Timeout` connection-string keyword; the SQL adapter now sets its login timeout through the driver's `timeout` argument. With the [macOS OpenSSL setup](SETUP.en.md#runtime), all five Lakehouse queries returned the expected row counts. This checks Fabric input only; no WebIQ citations or Foundry synthesis were produced. Track 2 was not accessed or modified.

### Track2 publisher-only read-back (2026-11-23 KST)

`python3 -m tools.verify_m365 --interactive` matched the following published samples. The Teams columns count keyword matches in the recorded messages retrieved directly from the configured channels, not results from the Teams search index.

| Scenario | SharePoint | OneDrive | Outlook | Teams threads | Teams messages |
| --- | ---: | ---: | ---: | ---: | ---: |
| Q1 | 9 | 7 | 7 | 6 | 6 |
| Q2 | 9 | 7 | 8 | 4 | 4 |
| Q3 | 6 | 3 | 2 | 1 | 2 |
| Q4 | 6 | 5 | 7 | 5 | 7 |
| Q5 | 6 | 4 | 5 | 3 | 4 |

This run did not recreate the tenant deployment, repost samples, or grant new permissions. The registration, consent, provisioning, and publisher plan commands were checked separately without writes.

## Required tests before presentation

1. Run each Q1-Q5 Fabric query against the real Lakehouse SQL endpoint and compare row counts and measures with the intended definitions.
2. Verify Graph token `aud`, `scp`, tenant, and signed-in user; check each source separately. For the two-account workflow, confirm access control by direct source opening as well as Search API results.
3. Verify Outlook send acceptance and delivery in the publisher's mailbox. Verify SharePoint/OneDrive upload URLs and Teams thread/message IDs. Confirm no write landed outside the configured demo locations.
4. Open citations from Web Search and review retrieval time, source scope, geography, and whether it applies to the question.
5. Run Q1–Q5 with the configured Ontology and Work IQ knowledge bases and inspect their source-specific activity, reference IDs, accessible links, signed-in users, and final citations. Compare SQL metrics and fixed GQL relationships with independent expected results.
6. Test missing or expired Work IQ assertions, restricted users, unavailable sources, partial responses, and missing citations. Confirm any missing SQL, Ontology, GQL, Work IQ, or web evidence blocks standalone synthesis; do not substitute stale or local results. Test identity mismatch separately for the legacy M365 flow.

## Prior environment notes

Previous session notes recorded successful Fabric table loading/query comparison and Graph-token permission/network limitations. They are historical and do not establish current service availability, current content state, or Graph eligibility. The original unsupported-source binding was replaced with direct OneLake bindings, and the Graph API checks above succeeded; the Ontology UI's current eligibility/materialization display has not been independently verified by this review.
