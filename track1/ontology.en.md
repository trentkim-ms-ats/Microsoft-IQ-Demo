# Ontology model for the 14 original tables

[한국어](ontology.md) · **English**

This is an overview of the generated model, not a Fabric deployment file. See the [Ontology auto-create guide](ONTOLOGY_AUTO_CREATE.en.md) and `create_ontology_fabric.py` for the TMDL definition and REST automation. The original CSVs and `workshop_` tables are not overwritten. The four tables with composite or duplicate keys bind to helper Delta tables that keep all original rows and add deterministic synthetic identifiers.

| Entity | Source table | Identifier |
| --- | --- | --- |
| Channel | `workshop_channels` | `channel_id` |
| Customer | `workshop_customers` | `customer_id` |
| Product | `workshop_products` | `product_id` |
| Campaign | `workshop_campaigns` | `campaign_id` |
| Promotion | `workshop_promotions` | `promotion_id` |
| Order | `workshop_orders` | `order_id` |
| OrderItem | `workshop_order_items` | Synthetic `ontology_entity_id` |
| Payment | `workshop_payments` | `payment_id` |
| Shipment | `workshop_shipments` | Synthetic `ontology_entity_id` |
| Return | `workshop_returns` | `return_id` |
| InventorySnapshot | `workshop_inventory_snapshots` | `snapshot_id` |
| OrderPromotion | `workshop_order_promotions` | Synthetic `ontology_entity_id` |
| CampaignAttribution | `workshop_campaign_attribution` | Synthetic `ontology_entity_id` |
| SupportTicket | `workshop_support_tickets` | `ticket_id` |

The base relationships are Order→Customer/Channel, Campaign→Channel, OrderItem→Order/Product, Payment/Shipment→Order, Return→Order/Product/Customer, InventorySnapshot→Product, OrderPromotion→Order/Promotion, CampaignAttribution→Campaign/Order/Customer, and SupportTicket→Order/Customer. The bridge tables preserve the many-to-many campaign and promotion relationships.

The original data includes three duplicate `order_items` composite-key rows and one duplicate `shipments.shipment_id` row. It also has one orphan each in `payments.order_id` and `support_tickets.customer_id`. Automation reports these rows without correcting or removing them; orphaned references do not match when relationships are joined. See the [verification results](../docs/VALIDATION.en.md#acceptance-criteria) for the verification scope and Ontology UI limitations.
