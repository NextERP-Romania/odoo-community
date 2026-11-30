# Key features

- **Gap-free transfer numbering** — transfers receive their final sequence number only when validated, so cancelled or deleted drafts never leave holes in receipts or delivery notes.
- **Draft placeholder name** — newly created transfers get a temporary name from a dedicated *Draft* sequence (e.g. `Draft-00012`) so they are always identifiable before validation.
- **Final number on validation** — `_action_done` assigns the next number from the operation type's own sequence, preserving chronological order of completed transfers.
- **Per-company opt-in** — `stock_assign_number_in_process` on `res.company` lets each company choose independently; companies that leave it off keep the standard on-creation numbering.
- **Configurable draft sequence** — the built-in `Draft Picking Sequence` (prefix *Draft-*) can be replaced with any `ir.sequence` via *Inventory → Configuration → Settings*.
- **Zero impact on existing workflows** — transfers flow through availability checks and quantity entry exactly as before; only the numbering moment changes.
