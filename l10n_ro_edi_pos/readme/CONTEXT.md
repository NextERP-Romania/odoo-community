# Key features

- **Correct e-Factura type code 751** — invoices issued for a sale already on a fiscal receipt are automatically sent to ANAF with type code 751, not as regular invoices.
- **Fiscal receipt number on the POS order** — the `l10n_ro_fiscal_receipt_number` field is written by the fiscal register driver directly on the point of sale order.
- **Automatic carry-over to the invoice** — creating an invoice from a POS order copies the receipt number to `account.move` with no manual step.
- **Back-office entry supported** — the receipt number can be typed by hand on any draft invoice issued later for a receipt printed elsewhere.
- **Locked once sent to SPV** — the number (and therefore the type code) cannot be changed after the invoice leaves draft and is submitted to e-Factura.
- **Zero configuration** — no settings to adjust; a POS without a fiscal register simply sends regular invoices as before.
