# Automatic Track 1 Ontology creation (Preview)

[한국어](ONTOLOGY_AUTO_CREATE.md) · **English**

This guide and `create_ontology_fabric.py` show how to create a generation-2 Fabric Ontology from the 14 original workshop CSVs using the REST API. [`IQ_Workshop_Ontology_AutoCreate.en.ipynb`](IQ_Workshop_Ontology_AutoCreate.en.ipynb) is the English copy of the Fabric setup notebook that calls the script. Fabric Ontology and some APIs are in Preview, so their format and behavior may change.

In `model.tmdl`, `ref namespace`, `ref table`, and `ref entity` are top-level references, not indented under `model Model`. If indented, the Fabric parser treats them as invalid children of the `model` object and returns `Unexpected line type: ReferenceObject`.

## Generated model

The procedure assumes that each original CSV has been loaded into a `workshop_{filename}` Delta table. The generator includes the following 14 entities, their columns, and 18 relationships in the TMDL definition.

| Source CSV | Ontology entity | Identifier |
| --- | --- | --- |
| `channels.csv` | Channel | `channel_id` |
| `customers.csv` | Customer | `customer_id` |
| `products.csv` | Product | `product_id` |
| `campaigns.csv` | Campaign | `campaign_id` |
| `promotions.csv` | Promotion | `promotion_id` |
| `orders.csv` | Order | `order_id` |
| `order_items.csv` | OrderItem | Synthetic `ontology_entity_id` |
| `payments.csv` | Payment | `payment_id` |
| `shipments.csv` | Shipment | Synthetic `ontology_entity_id` |
| `returns.csv` | Return | `return_id` |
| `inventory_snapshots.csv` | InventorySnapshot | `snapshot_id` |
| `order_promotions.csv` | OrderPromotion | Synthetic `ontology_entity_id` |
| `campaign_attribution.csv` | CampaignAttribution | Synthetic `ontology_entity_id` |
| `support_tickets.csv` | SupportTicket | `ticket_id` |

Except for `channels`, entities use `workshop_{filename}_ontology_v4` backing tables with type conversions or synthetic keys. Standardized source columns are preserved as `<source column>_raw` with separate typed `*_std` columns. Decimal properties use Delta `decimal(38,6)` to match the Ontology's `DECIMAL(38,6)` definition. For `order_items`, `shipments`, `order_promotions`, and `campaign_attribution`, the script adds synthetic keys built from an all-column SHA-256 fingerprint and an occurrence number for identical rows. The 14 Ontology tables bind to Lakehouse Delta tables through the `AzureStorage.DataLake` OneLake expression and the `entityName`, not through the SQL analytics endpoint. The original CSVs, raw `workshop_` tables, and earlier `_ontology` backing tables are unchanged. Existing v4 tables are checked against all rows recomputed from the source; differences stop the run without an overwrite.

`standardization.py` defines the rules in one place. Status normalization includes `Completed → PAID`, `RetrySuccess → AUTHORIZED`, and `InTransit → IN_TRANSIT`. `SupportTicket.reason` uses `UPPER_SNAKE_CASE` without losing the source meaning. Dates/times, amounts, and quantities map to date/timestamp, decimal, and integer backing columns, respectively. Missing mappings or failed conversions stop the run.

The script also checks source quality. In the pinned data, three `order_items` rows duplicate `(order_id, product_id)` and one shipment duplicates `shipments.shipment_id`. There is one orphan each in `payments.order_id` and `support_tickets.customer_id`. The generator does not remove or fix these rows. Before calling the API, it checks all source row counts, columns, and keys and reports missing and orphaned relationship references.

## Prerequisites

1. Prepare a workspace on a Fabric capacity that supports Ontology Preview. Give the operator the workspace **Contributor** role.
2. Enable **Users can create ontology (preview) items** and **Users can create Fabric items**. A Fabric administrator can check these at **OneLake catalog → Govern → Configurations → Tenant settings**.
3. Prepare `IQ_Workshop_Lakehouse` and all 14 original `workshop_` Delta tables in the workspace. Attach that Lakehouse as the setup notebook's default.
4. Give the operator access to call the Fabric REST API. The notebook uses `notebookutils.credentials.getToken("pbi")` without printing or saving the token.

## Run in Fabric

Use `python3 -m tools.run_demo setup fabric --apply` from the [automated Track 1 guide](README.en.md#complete-track1-automatically) to run the full process. After you confirm the tenant from `.env`, it publishes the notebooks and versioned runtime modules and runs `IQ_Workshop_Track1_KO` through the Fabric job API. The notebook validates the source and Q1–Q5, then creates the standardized backing tables and creates or updates the directly OneLake-bound Ontology. It uses `getDefinition` to verify 14 Lakehouse bindings and 27 standardized properties. It then configures the linked GraphModel through REST, starts materialization, and verifies the queryable graph type and node/relationship queries.

`IQ_Workshop_Ontology_AutoCreate` is a separate diagnostic notebook and defaults to a dry run. When running it manually, set `APPLY` and `UPDATE_EXISTING` according to the intended action.

The script refuses to create another Ontology with the same name. Set `UPDATE_EXISTING = True` only when intentionally replacing an existing definition. The update API replaces the **whole definition**; it does not preserve or merge manual additions. Save a version or separate copy first.

A run can fail before or after an API request. It does not automatically delete any v4 backing tables created, overwrite original or earlier tables, or clean them up. On rerun, it compares the v4 tables with the source. Fix any discrepancies instead of overwriting them. Back up manual Ontology additions before replacing the definition. `materialize_graph.py` updates only the linked GraphModel. It does not overwrite a different existing projection. Fabric Graph does not support Decimal properties, so the projection exposes affected monetary values as `STRING` from the original `_raw` column. The Ontology's Decimal properties and the Lakehouse `decimal(38,6)` values are unchanged. Fabric does not have a public REST API for GraphModel eligibility; the script first checks OneLake bindings, keys, and columns, then checks materialization by querying the GraphModel.

To recheck an existing materialized graph without changes, use `--verify-only` in place of `--apply` in the [graph example](README.en.md#complete-track1-automatically). It checks the definition, graph type, and two queries, not every data row or the Ontology UI.

## Local checks

Use Python 3 to validate the TMDL payload and deployment scripts. The local integrated script uses Azure CLI authentication for resource, file, and notebook deployment. The Fabric notebook calls the Ontology API and verifies Lakehouse data.

```bash
python3 -m unittest discover -s tests -p 'test_ontology_fabric.py' -v
python3 -m unittest discover -s tests -p 'test_fabric_notebook_upload.py' -v
python3 -m unittest discover -s tests -p 'test_fabric_deploy.py' -v
python3 -m py_compile track1/create_ontology_fabric.py
python3 -m py_compile track1/upload_fabric_notebooks.py
python3 -m py_compile track1/deploy_fabric.py
```

## API and official references

- [Tutorial prerequisites](https://learn.microsoft.com/en-us/fabric/iq/ontology/tutorial-0-introduction#prerequisites) — capacity and tenant settings
- [Create Ontology REST API](https://learn.microsoft.com/en-us/rest/api/fabric/ontology/items/create-ontology) — `POST /v1/workspaces/{workspaceId}/ontologies`, Contributor role, Preview/LRO
- [List Ontologies REST API](https://learn.microsoft.com/en-us/rest/api/fabric/ontology/items/list-ontologies) — check duplicate names and generation
- [Get Lakehouse REST API](https://learn.microsoft.com/en-us/rest/api/fabric/lakehouse/items/get-lakehouse) — SQL endpoint connection information
- [Ontology public definition](https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/ontology-definition) — TMDL, DirectLake tables, entities, and relationships
- [Get Ontology Definition REST API](https://learn.microsoft.com/en-us/rest/api/fabric/ontology/items/get-ontology-definition) — verify the created definition
- [NotebookUtils credentials](https://learn.microsoft.com/en-us/fabric/data-engineering/notebookutils/notebookutils-credentials) — Fabric API tokens in a notebook
- [Long-running operations](https://learn.microsoft.com/en-us/rest/api/fabric/articles/long-running-operation) — handle 202 responses and job status
- [GraphModel public definition](https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/graph-model-definition) — graph sources, nodes, and relationships
- [GraphModel update definition](https://learn.microsoft.com/en-us/rest/api/fabric/graphmodel/items/update-graph-model-definition) — configure the projection
- [Graph refresh job](https://learn.microsoft.com/en-us/rest/api/fabric/graphmodel/background-jobs/run-on-demand-refresh-graph) — materialize or refresh
- [Graph query API](https://learn.microsoft.com/en-us/rest/api/fabric/graphmodel/items/execute-query%28beta%29) — verify with GQL after materialization
- [Graph limitations](https://learn.microsoft.com/en-us/fabric/graph/limitations) — supported data types
