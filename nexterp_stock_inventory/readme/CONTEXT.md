# Key features

- **Inventory as a document** — each physical count is a `l10n.ro.stock.inventory` record with an accounting date, scoped to selected locations and products.
- **Auto-generated count sheet** — *Generate Inventory Lines* pulls current stock quants so counters start from real on-hand quantities and values.
- **Quantity & value tracking** — each line shows on-hand quantity, counted quantity, difference, unit cost and monetary values (`inventory_diff_value`).
- **Date-accurate bookings** — validation posts stock and accounting adjustments on the chosen `accounting_date`, not today.
- **Locked once validated** — a *Done* inventory and all its lines are frozen; draft inventories delete cleanly with their lines.
- **External adjustments captured** — quant-level changes made elsewhere are wrapped in an inventory document via `action_apply_inventory`.
- **Lot/serial compliance** — goods tracked by lot cannot be counted without specifying `product_lot_id`; the constraint is enforced on save.
- **History report** — *Inventory > Reporting > Inventory Stock Line Adjustments History* offers list, pivot and graph views over all adjustment lines.
