# Key features

- **Non-deductible situation master data** (`account.nondeductible.situation`) — name, fiscal position, adjustment journal, VAT-adjust or self-invoice mode, all in one record.
- **Configurable non-deductible expense percent** and an optional **deductible monthly cap** (e.g. passenger-car depreciation ceiling) per situation.
- **Automatic adjustment entries** — the original document is never modified; the non-deductible share is booked in a separate `account.move` linked via `nondeductible_move_id`, cancelled or reversed on reset.
- **Self-invoice support** — for goods given away above the legal threshold, the module issues a self-invoice and a closing entry instead of an adjustment entry.
- **Storno accounting compatible** — reversal lines are posted as negative amounts on the same side when storno is active.
- **Fiscal-position-driven tax and account mapping** — regular purchase taxes are swapped for non-deductible taxes; expense accounts are redirected to their non-deductible counterparts.
- **Period aggregation API** — `get_nondeductible_expenses()` on `account.nondeductible.situation` sums non-deductible amounts by situation across all document types for the profit-tax return.
- **Multi-company** — each situation is scoped to a company via `account_nondeductible_situation_comp_rule`.
- **Base module** — document-level integration (vendor bills, stock, fixed assets) is added by companion modules in the same family.
