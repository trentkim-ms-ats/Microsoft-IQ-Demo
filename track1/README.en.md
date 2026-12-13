# Track 1 · Fabric IQ

[한국어](README.md) · **English**

Track 1 retrieves metrics from the Lakehouse SQL analytics endpoint using the original workshop's 14 CSV files and five fixed queries. Local download and analysis commands validate source integrity and query definitions; they do not substitute for querying Fabric.

The [all-track README](../README.en.md) is the setup entry point. Its `setup fabric` stage pins the approved Fabric identity (the Azure user by default) and fills generated item IDs in `.env`; `python3 -m tools.verify_fabric` runs the read-only row, metric, and GraphModel checks separately.

## Complete Track1 automatically

From the repository root, use the Fabric demo identity and workspace configured in `.env`. Review the plan before applying and confirm the approved tenant.

```bash
python3 -m tools.run_demo login azure
python3 -m tools.run_demo setup fabric
python3 -m tools.run_demo setup fabric --apply
```

For a different Fabric account, complete [Fabric-only sign-in](../docs/SETUP.en.md#separate-fabric-login) first, then refresh it with `login fabric` instead of `login azure` above. Confirm the Fabric tenant when applying. Azure subscription and M365 identities remain unchanged.

The command publishes the repository Notebook and versioned runtime modules, runs the Notebook through Fabric's on-demand job API, and waits for Q1-Q5 plus generation-2 Ontology validation to finish. It then configures the Ontology-linked GraphModel through Fabric REST APIs, materializes it, and verifies graph type and two graph queries. The optional Lakehouse ID guard fails before deployment writes if the name resolves differently. The Notebook preserves original CSV-backed tables, creates separate typed `_ontology_v4` backing tables, and updates the complete `IQ_Workshop_Track1_Ontology` definition. Ontology tables bind directly to Lakehouse Delta tables through OneLake, rather than through the SQL analytics endpoint. Decimal standard columns use `decimal(38,6)` to match the Ontology decimal property precision and scale. Fabric Graph does not support Decimal properties, so the graph projection exposes each decimal value as exact source text from its `_raw` string column; numeric decimal properties remain unchanged in the Ontology. Updating replaces that Ontology definition; back up any hand-authored additions first. Existing raw and prior `_ontology` tables are not overwritten or deleted. Omit `--apply` to inspect the deployment plan without changes.

To materialize the graph without rerunning the Notebook, set the existing workspace, Lakehouse, and Ontology IDs in `.env`. If `FABRIC_GRAPH_MODEL_ID` is set, the linked graph must match it. Review the plan before applying.

```bash
python3 track1/materialize_graph.py
python3 track1/materialize_graph.py --apply
```

Replace `--apply` with `--verify-only` to check the existing definition, queryable graph type, 1,200 Product nodes, and 2,003 Order→Customer edges without changing or refreshing the graph. These are smoke checks, not a complete row-by-row graph audit; the Graph API result alone does not establish what the Ontology UI displays.

The standardized status mappings and type conversions are defined in [standardization.py](standardization.py). For the underlying setup and standalone Ontology Notebook, see [Fabric environment setup](FABRIC_SETUP.en.md) and [Ontology auto-create](ONTOLOGY_AUTO_CREATE.en.md).

For local source validation only:

```bash
python3 track1/workshop.py download
python3 track1/workshop.py analyze
```

`analyze` reads local CSVs and writes `outputs/workshop-track1.json`. Do not present that output as a response from Fabric.

## Notebook languages

| Purpose | 한국어 | English |
| --- | --- | --- |
| Load CSVs, run Q1–Q5, and build the Ontology | [Korean notebook](IQ_Workshop_Track1_KO.ipynb) | [English notebook](IQ_Workshop_Track1_KO.en.ipynb) |
| Standalone Ontology setup and diagnostics | [Korean notebook](IQ_Workshop_Ontology_AutoCreate.ipynb) | [English notebook](IQ_Workshop_Ontology_AutoCreate.en.ipynb) |

Automated deployment still uses the two original Korean notebooks. The English copies are for reading or manual import.

## Query Fabric SQL

Install the packages from [`requirements.txt`](../requirements.txt), then sign in with the [separate Azure demo identity](../docs/SETUP.en.md#separate-azure-identity-for-tracks-1-3-and-4) that can read the Lakehouse SQL endpoint. For an individual query, set these values in `.env`:

- `FABRIC_SQL_SERVER`: the Lakehouse SQL analytics endpoint hostname.
- `FABRIC_SQL_DATABASE`: the Lakehouse SQL database name.

Run one fixed query against the SQL endpoint:

```bash
python3 -m tools.live_demo --track fabric --scenario Q1
```

The runner reads the approved Q1-Q5 statements from [queries.sql](queries.sql) and reports its SQL identity with returned rows. A dedicated Fabric profile supplies its own user/cache when configured; otherwise existing Azure CLI or legacy `ActiveDirectoryDefault` behavior remains. The legacy integrated run compares SQL and Graph token identities before combining internal evidence.

## Metric definitions and caveats

| Question | Measure | Limitation |
| --- | --- | --- |
| Q1 | Orders with a successful-payment record divided by valid attributed orders, including unknowns | Any `Success` or `RetrySuccess` counts; not final status, initial authorization, retry success, or visitor conversion |
| Q2 | Return and Complaint-ticket order rates among orders with a shipment, delayed vs. other | `InTransit` is not delayed; no causal inference |
| Q3 | Net-to-gross proxy and share of promotion-type orders placed by repeat customers | Repeat share is order-weighted, not a distinct-customer rate; neither cost-based margin nor post-promotion repeat |
| Q4 | Cancellation rate and tickets per order among orders with items, grouped by ever-stockout product | Snapshot time is not aligned to order time |
| Q5 | Repeat-customer rate among distinct returning customers per channel, tier, and reason | Repeat means at least two orders overall; customers may occur in multiple segments, missing tiers/reasons remain missing |

Keep the original data-quality issues visible. Never repair missing or orphan records silently or describe a correlation as a cause.
