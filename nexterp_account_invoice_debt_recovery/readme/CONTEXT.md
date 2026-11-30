# Key features

- **One-click debt handover** — *Mark as Debt Recovery* button flags any unpaid or partly paid customer invoice instantly.
- **Dedicated Debt Recovery tab** — records Debt Status (*Notification* or *Lawyer*), case date, law firm, amount in litigation, commission and penalties on the invoice itself.
- **Isolated payment status** — the invoice keeps its own debt-recovery payment state until fully settled, without polluting the standard `payment_state` flow.
- **Automatic case closure** — once the invoice is fully paid, `debt_recovery_done` is ticked automatically.
- **List-view productivity** — built-in *Debt Recovery* filter, *Payment Status* grouping, and optional *Debt Status* / *Case Date* columns on the invoice list.
- **Per-company activation** — enabled via **Invoicing → Configuration → Settings**; visible only for Romanian-located companies.
- **Safe uninstall** — removing the module restores the standard `not_paid / partial / paid` state on all previously flagged invoices.
