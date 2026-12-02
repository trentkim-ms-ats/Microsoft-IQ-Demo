# Demo metrics and response policy

[한국어](definitions.md) · **English**

These are the authoritative definitions for the independently authored synthetic demo, not actual organizational policies.

- Q1: Share of valid campaign-attributed orders with a `Success` or `RetrySuccess` payment record. The denominator includes unknown payment status. This is not initial authorization or visitor conversion.
- Q2: Group orders with shipment records by whether they were delayed. In each group, calculate the shares of orders with a return and with a `Complaint` ticket separately.
- Q3: Net-to-gross by promotion type and the share of orders of that type placed by customers with at least two orders in their full history. This is not a customer-count rate or a cost-based margin.
- Q4: Group orders with line items by whether they include a product with available inventory of zero or less in a historical snapshot. Compare cancellation rates and tickets per order. Snapshot and order times are not aligned.
- Q5: Share of distinct customers in each channel, tier, and return-reason segment who placed at least two orders in their full history. This is not a post-return repurchase rate.
- Estimates in work documents are not structured metrics or proof of a cause.
- External URLs can inform interpretation only for the time, region, and provider actually verified.
- If both internal evidence classes are absent, block internal analysis.
- Do not autonomously execute business actions in any mode.
