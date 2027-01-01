# Key features

- **Warehouse as a matching criterion** — pin any analytic distribution model to a warehouse so it applies only to the inventory valuation entries of that warehouse.
- **One stock journal, many warehouses** — the warehouse is read from the stock operation behind each entry, so no journal per warehouse is needed.
- **Backward-compatible** — models without a warehouse continue to apply to every entry, exactly as before.
- **Manual changes kept** — an analytic distribution edited on an entry that is posted again is not overwritten.
- **Works with the account prefix** — combine the warehouse with *6;7* to keep the analytic account on expenses and income only.
- **Minimal footprint** — one new field on the analytic distribution models; no new menus or reports.
