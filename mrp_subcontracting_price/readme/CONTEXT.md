# Key features

- **Purchase-price valuation** — subcontracted finished goods enter stock at the purchase order line price, not the sum of sent components.
- **Fully automatic** — `stock.move._action_done` captures the value at receipt validation; no manual revaluation step needed.
- **Vendor-bill consistency** — the received-not-invoiced account clears at the same price as the bill, eliminating valuation mismatches.
- **Romanian stock accounting** — built on `l10n_ro_stock_account` perpetual (automated) inventory valuation.
- **Standard subcontracting flow** — works with Odoo's native `mrp_subcontracting_purchase` BoM type; no new menus or access groups.
- **Quantity-scaled pricing** — partial receipts are valued proportionally to the purchase line unit price.
