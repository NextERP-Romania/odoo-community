# Key features

- **Automatic price recomputation** — line prices and pricelist discounts update instantly when the pricelist on a quotation changes, no manual click needed.
- **Chatter audit trail** — a message is logged on the order recording which pricelist the prices were taken from.
- **Smart trigger** — only fires when the order already has lines and the pricelist genuinely changed, avoiding unnecessary recalculations.
- **Per-company toggle** — enabled via `sale_auto_update_price` on `res.company`; companies that prefer manual control keep the standard **Update Prices** button.
- **Zero workflow change** — works within the existing *Sales → Orders → Quotations* flow with no extra steps for the salesperson.
