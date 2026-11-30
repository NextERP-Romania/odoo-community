# Key features

- **Configurable down payment product per company** — set `l10n_ro_sale_down_payment_product_id` once in Settings and every new down payment line carries that product automatically.
- **Works on both sale order and invoice lines** — the product appears on the down payment line of the sales order and on the resulting draft invoice without changing the usual *Create Invoice* flow.
- **Improves reportability** — down payment lines are no longer product-less, making them easier to filter, group and audit in reports.
- **Fallback income account from product** — when no company-level *Down Payment Account* is set, the income account is taken from the chosen product's configuration.
- **Multi-company ready** — configured separately per company via `res.company.l10n_ro_sale_down_payment_product_id`, so each entity can use its own product.
- **Zero workflow change** — line description stays the standard *Down Payment* text; users notice no difference in their daily flow.
