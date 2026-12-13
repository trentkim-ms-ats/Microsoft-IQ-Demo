# Track 3 · WebIQ

[한국어](README.md) · **English**

Track 3 retrieves public web evidence with the Microsoft Foundry Responses API `web_search` tool. It never reads Fabric rows or Microsoft Graph results, sends internal identifiers, or falls back to saved answers.

| Profile | Scenarios | Source policy |
| --- | --- | --- |
| `workshop` (default) | Original Q1 payment-provider status, Q2 US weather/transport notices, Q3 electronics safety/security | [Workshop-derived catalog](data/source_catalog.json); exact official host allowlists and at least two distinct citations per scenario |
| `demo` | Existing Track 1/4-aligned Q1–Q5 | [Public guidance queries](data/queries.json); at least one cited public HTTPS source per scenario |
| `all` | Both profiles | Runs each profile independently and writes two reports |

The profiles deliberately have different Q3 meanings: workshop Q3 is product safety/security, not the integrated demo’s promotion metrics. The upstream fixture and simulation runner are not part of the demo. See [source provenance](../SOURCES.en.md).

## Provision a dedicated Azure deployment

Use an existing, enabled Azure subscription and the [separate Azure CLI login](../docs/SETUP.en.md#separate-azure-identity-for-tracks-1-3-and-4). Set `AZURE_OPENAI_SUBSCRIPTION`, `IQ_TRACK3_RESOURCE_GROUP`, and `IQ_TRACK3_ACCOUNT` in `.env`. The provisioner requires permission to create the resource group, Foundry account, model deployment, and account-scoped role assignment. Review the plan before adding `--apply`, then confirm the displayed tenant.

```bash
python3 -m tools.run_demo setup track3-model
python3 -m tools.run_demo setup track3-model --apply
```

Choose a globally unique `IQ_TRACK3_ACCOUNT`. `--apply` creates the tagged group, keyless Foundry account, and `gpt-5.6-sol` (`2026-07-09`, `GlobalStandard`, 400 capacity units by default), subject to the regional catalog and subscription quota. The version is pinned; review and explicitly provision a new version before it retires. The script grants `Cognitive Services OpenAI User` to the verified Azure CLI user on **that account only**. The public HTTPS endpoint requires Entra authentication; local API-key auth is disabled. Model inference and Web Search are billed on usage.

Run the same command and options to resume or reuse a matching provisioned stack. The script refuses untagged groups, unrelated resources, and mismatched accounts or model deployments; it does not resize or delete anything or create a new subscription. The resulting `track3/foundry.provisioned.local.json` contains only target metadata and is ignored by Git. Pass it explicitly to the briefing command so other tracks keep their existing configuration:

```bash
python3 -m tools.run_track3_daily_briefing \
  --provisioned-config track3/foundry.provisioned.local.json --profile all
```

The provisioned-target path bounds response output and can wait up to two minutes per HTTP 429 retry (at most two retries per request). It does not change the citation gates or use a different deployment when throttled.

## Run the briefing

Prerequisites: Python 3.10+, an existing Azure OpenAI model deployment that supports Responses and Web Search, and an approved Azure identity with `Cognitive Services OpenAI User` and read access to the resource. Use the [pinned Azure authentication context](../docs/SETUP.en.md#separate-azure-identity-for-tracks-1-3-and-4). The Azure operator and Track 2 publisher may share a tenant and account, but their login caches remain isolated. Separate tenants are also supported; keep the Work IQ query user a separate non-administrator. Confirm that your organization allows Web Search and its public data processing and usage costs. Run from the repository root.

An `Enabled` subscription and a `Succeeded` deployment are necessary but do not prove inference access. If a plain Responses request (without Web Search) also returns `401 PermissionDenied`, check the signed-in user or federated identity's role on the exact Foundry account. Azure `Owner` has no inference data actions. Assign `Cognitive Services OpenAI User` only on the approved Foundry account, allow time for propagation, and retry. The briefing runner never grants roles or switches credentials.

```bash
python3 -m tools.run_track3_daily_briefing --profile all --check-config

python3 -m tools.run_track3_daily_briefing --profile all
```

Without `--provisioned-config`, the runner reads the Foundry group, account, subscription, and deployment from `.env`. Reuse the dedicated CLI login or follow the [separate Azure identity setup](../docs/SETUP.en.md#separate-azure-identity-for-tracks-1-3-and-4). The script reads the selected resource and checks that the deployment is ready; it does not create resources or modify Azure settings.

Track 3 derives `https://<custom-subdomain>.openai.azure.com` by default. To use the same account's Foundry endpoint, set `AZURE_OPENAI_ENDPOINT=https://<custom-subdomain>.services.ai.azure.com` explicitly. This setting is honored with either CLI arguments or environment variables. The runner verifies the custom subdomain against the approved Azure resource and never switches endpoints automatically. It uses only the verified Azure CLI identity, without API-key or bearer overrides. If Python cannot verify TLS, configure an approved CA bundle; do not disable certificate verification.

```bash
python3 -m tools.run_track3_daily_briefing --scenario Q1 --days 14
python3 -m tools.run_track3_daily_briefing --profile demo
```

`--days` sets a public UTC lookback for the workshop profile (default 7, range 1–90). `--scenario` requires a single profile. This script does not execute Track 4; [Track 4](../track4/README.en.md) independently collects its own current web evidence.

The [all-track verifier](../README.en.md#4-verify-and-review-the-evidence) uses this track's provisioned target by default. Track 4 retains its own environment-configured target.

If a workshop response fails the citation gate after a completed search, the runner makes one fresh, public-only attempt with explicit site restrictions. Both attempts use the same domain and citation rules; a second failure still withholds the answer.

Incomplete/malformed responses retain safe `responseDiagnostics` (response ID, status, incomplete reason, error code and token usage), never partial output or reasoning text. A terminal `failed` response with `server_error`/`rate_limit_exceeded` gets at most one identical additional attempt; `responseAttempts` records it and additional usage may be billed. `content_filter`, authentication errors, unknown failures and `max_output_tokens` do not trigger this retry. Content-filter failures require the Foundry administrator to review the recorded response ID and deployment content policy; the runner never changes filters automatically. A token limit includes reasoning and visible output ([Microsoft guidance](https://learn.microsoft.com/azure/foundry/openai/how-to/reasoning#how-reasoning-works)); the runner does not increase it automatically. Rerun only the affected scenario after reviewing the reported cause:

```bash
python3 -m tools.run_track3_daily_briefing --profile workshop --scenario Q2 \
  --provisioned-config track3/foundry.provisioned.local.json
```

The expected result is `scenarios.Q2 = succeeded` with at least two allowed official citations, not merely an HTTP success or partial answer.

### Content policies and the Q2 block

**The dedicated Track 3 deployment now uses `Microsoft.Default` at the user's request, with deployment state `Succeeded`.** On 2026-12-04, the available policies were inspected and this policy was first applied temporarily to run workshop Q2. The model, version, capacity, output budget, query and official-source citation requirements were unchanged. Verify the actual account settings rather than assuming policy names provide equivalent protection.

| Policy | Observed protection settings | Observed Q2 result |
| --- | --- | --- |
| `Microsoft.DefaultV2` | Blocks medium-or-higher hate, sexual, violence and self-harm content on input/output, user prompt attacks on input, and protected text on output | Earlier runs were incomplete with `content_filter` |
| `Microsoft.Default` | Retains the same four content-harm blocking settings but has no prompt-attack or protected-material filter entries | Applied state verified as `Succeeded`; Q2 succeeded with 3 valid official citations and 0 rejected citations |
| `Microsoft.MAIDefault` | Blocking is off for the four content harms and user prompt attacks; protected-text output blocking remains on | Listed only; excluded from this comparison because core-harm blocking is off |

The successful local report is `outputs/track3/20261204T083313067140Z-workshop/briefing.json`, recording `deploymentPolicy=Microsoft.Default` and `status=succeeded`. `Microsoft.DefaultV2` was restored immediately after the comparison, then a separate user request authorized the final change to `Microsoft.Default`. The model, version, SKU, capacity and upgrade setting were preserved. Provisioning now **explicitly sets `raiPolicyName=Microsoft.Default` for new dedicated Track 3 deployments** and displays it in the plan. Reuse checks the policy as well as model/version/SKU/capacity; a different or missing policy blocks without changing it. An administrator must review protections and explicitly reconcile the existing deployment. This policy is not imposed on Track 4 answer or Search planning models that use the shared provisioner. One successful Q2 run is not a successful verification of the entire demo.

The earlier Q2 failure recorded `status=incomplete` and `incompleteReason=content_filter` without a category, severity or triggering passage. A single successful run after changing policy does not isolate a particular filter as the cause or establish a false positive. Review the additional protections absent from `Microsoft.Default`; retaining the four content-harm filters does not make the policies equivalent.

Administrators comparing policies should record the response ID, execution time, query and actual applied policy, and restore the original deployment configuration after testing. If Foundry does not expose a detailed classification, provide that context through content-filter feedback or Azure support for investigation. The runner never switches policies or deployments automatically. See [Microsoft's content-filter guidance](https://learn.microsoft.com/azure/ai-foundry/openai/how-to/content-filters) for configuration and approval requirements.

## Output and automation

Each run writes `briefing.json` and `briefing.md` to a new directory under `outputs/track3/`. The runner requires a completed `web_search_call` and valid titled URL annotations. A list of consulted (but uncited) websites does not count. Reports preserve URLs, observation time, scope, and interpretation boundaries. A failed scenario stays failed, produces no publishable answer, and makes the command exit nonzero; the other scenarios still run. The report always requires human review: checking the links does not establish the event date, geographic relevance, independence of sources, or a connection to internal metrics.

[The GitHub Actions workflow](../.github/workflows/track3-webiq-briefing.yml) runs the same command and uploads the briefing, including recorded failures. Configure an approved `webiq` GitHub environment with `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`, `AZURE_AI_ACCOUNT_NAME`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_MODEL`, and `IQ_M365_TENANT_ID` as variables. The last value pins the Track 2 tenant UUID for identity validation; it may equal `AZURE_TENANT_ID`. Configure Azure OIDC federation for `repo:OWNER/REPO:environment:webiq`, protect that environment, and grant read and inference access only to the approved resource. No API key is required. The workflow can be run manually or called from a separately approved scheduler workflow with `id-token: write`; no recurring schedule is enabled by default.

See the [verification results](../docs/VALIDATION.en.md#acceptance-criteria) for the latest findings.
