# Demo runbook

[한국어](DEMO.md) · **English**

Start with the [repository README](../README.en.md) for all-track configuration, setup, and verification. The commands below cover per-track verification and presentation. Do not present local CSV calculations, saved responses, or test mocks as demo results.

## Before the session

1. Complete [environment setup](SETUP.en.md) and [verification](VALIDATION.en.md).
2. Verify all 14 Track1 CSVs are loaded into the demo Lakehouse and Q1-Q5 queries execute through its SQL endpoint.
3. Prepare the licensed publisher, register the Entra app and approve publisher consent. Review target/publication plans before applying. Prepare configured AdilE consent/sample sharing through the [Track 2 wizard](../track2/README.en.md#3-verify-publication-and-search); no additional test account.
4. After indexing, run `python3 -m tools.verify_m365 --interactive` for publication and Q1–Q5 search. Access-control features and denial/security-trimming checks are not part of this demo. Track 4 separately configures native Work IQ and authenticates the same demo user.
5. Configure Foundry Web Search and model access, and prepare the [dedicated Ontology and Work IQ knowledge bases](../track4/README.en.md#configure-the-sources). Review Work IQ Preview governance, billing, and possible action capabilities before enabling it. Do not place internal record values in public search queries.

For a coherent story, use Q1 throughout: compare campaign payment approval metrics, inspect the direct GraphModel query and rows, open the Work IQ source links, then review Track 4's Ontology references, public payment context, and combined answer. Graph rows are bounded relationship examples, not aggregate metrics; Ontology activity alone does not prove GQL execution. The other scenarios each have their own metric caveats in [Track 1](../track1/README.en.md#metric-definitions-and-caveats).

Q1 includes retries and unknowns, so do not present it as initial authorization. Q2 covers orders with shipment records. Q3's repeat metric is order-weighted, not a distinct-customer percentage; some existing M365 workshop documents give different margin-proxy values, so show the discrepancy rather than treating those claims as the SQL result. Q4 uses ever-stockout products without matching dates. Q5 counts distinct customers within each segment and does not measure post-return purchases. Work IQ content already published to M365 is not automatically updated by repository changes.

<a name="live-commands"></a>

## Verification commands

```bash
# Focused rechecks after the full run
python3 -m tools.verify_fabric
python3 -m tools.verify_m365 --interactive
python3 -m tools.run_track4_demo --preflight-only
```

Each call issues new service requests; there is no fixture fallback. Inspect the status, identity, retrieved source IDs and URLs, citations, warnings, and limitations before presenting results.

### Track 3 WebIQ

In the [separate Azure environment](SETUP.en.md#track-3-and-track-4-settings), run just the public-web briefing:

```bash
python3 -m tools.run_track3_daily_briefing --profile all --check-config
python3 -m tools.run_track3_daily_briefing --profile all \
  --provisioned-config track3/foundry.provisioned.local.json
```

`all` collects workshop Q1–Q3 (seven-day UTC lookback by default) and demo Q1–Q5 as separate reports under `outputs/track3/`. Use `--profile workshop` or `--profile demo` to run one profile. This command does not access Fabric or WorkIQ.

### Track 4 FoundryIQ

```bash
# On the approved, configured existing deployment:
python3 -m tools.run_track4_demo --preflight-only
python3 -m tools.run_track4_demo --scenario Q1
python3 -m tools.run_track4_demo
```

`--preflight-only` checks metadata for an existing deployment, both dedicated knowledge bases, and the Fabric target; `ready` does not prove user sign-in, retrieval, SQL/GQL execution, Web Search, or inference. After Work IQ Preview approval, scenario execution signs in the M365 user separately and requests synthesis only when all five evidence classes pass. Use `--scenario Q1` to run just one scenario.

Final output uses the [strengthened response contract](../track4/contracts.en.md): verified SQL rows and attributed verbatim excerpts rather than free-form narrative. Every selected row value and quotation is checked; arbitrary calculations and causal conclusions are not rendered. Review original sources for excerpt truth and relevance. Use the [full setup runner](SETUP.en.md#scripted-new-account-setup) for new-account preparation.

Track 4 writes `demo.json` and `demo.md` under `outputs/track4/<UTC-run-id>/` and exits nonzero for `blocked` or `incomplete`. Inference retries HTTP 429/503 at most twice, with a 30-second per-wait ceiling (120 seconds for HTTP 429 in provisioned mode). Provisioned mode also retries selected inference authorization errors during its initial access check, allowing up to 90 seconds of waits for RBAC propagation. Other setup errors must be resolved before rerunning. Present only evidence retrieved and reviewed in the current run.

### Run Track 3, then Track 4

With the Foundry resource and Fabric IDs configured, run `python3 -m tools.run_tracks_3_4` from the repository root. It reuses the already selected login and subscription in the dedicated Azure CLI profile (`$HOME/.azure-iq-demo` by default), without signing in again or selecting a different subscription. If explicit account, tenant, or subscription variables disagree with that profile, the command stops before starting either track.

To use the separately provisioned Track 3 account while retaining Track 4's environment-configured target, run `python3 -m tools.run_tracks_3_4 --track3-provisioned-config track3/foundry.provisioned.local.json`. Without this option both commands use the configured Foundry environment variables. This launcher does not run Track 1 or Track 2 or provision resources.

The launcher runs the two standalone scripts in order. Track 4 still runs its own checks if Track 3 fails, and the launcher exits nonzero if either track fails. It does not change billing or Fabric access. If Fabric REST returns 401 or 403, verify that the signed-in demo account can open the selected workspace and Lakehouse before rerunning Track 4.

## Presentation sequence

1. Show Fabric metrics and their denominator and data-quality caveats.
2. Search M365 within the current user's access scope and open the cited source links.
3. Show WebIQ public sources separately and explain what they can and cannot establish.
4. Show the Track 4 answer alongside its SQL rows, Ontology activity/references, executed GQL and graph rows, Work IQ activity/source links, and public web evidence. Confirm each answer citation maps to current evidence.
5. If any source is unavailable, show its explicit status. Standalone Track 4 requires all five classes; the legacy flow blocks if both Fabric and WorkIQ are missing.

Stop on an unexpected identity, access-control exposure, unsupported API/source, or an unexplained response. Never request refunds, campaign changes, customer contact, or other operational actions. Work IQ Preview can have action capabilities despite retrieval-only prompts, so obtain the required governance approval before enabling it.

## After the session

Remove only the demo content and permissions that were created for this event, following retention rules. Revoke test tokens and shut down unused Foundry/Fabric resources.

Run `python3 -m tools.demo_environment inventory` for a local-state cleanup checklist. It neither verifies ownership nor deletes resources.
