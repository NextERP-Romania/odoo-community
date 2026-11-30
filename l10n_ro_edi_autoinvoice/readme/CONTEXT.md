# Key features

- **Automatic intake of customer self-invoices (autofacturi)** — self-invoices your customers upload to the SPV in your company's name are pulled in as customer invoices, not vendor bills.
- **Reliable self-invoice recognition** — a document is treated as a self-invoice only when your company is the supplier *and* the document is marked self-billed; your own outgoing invoices are never confused for one.
- **Customer numbering preserved** — when a dedicated self-invoicing journal exists for the customer (`l10n_ro_sequence_type` = *Customer Auto Invoicing*), the invoice keeps the customer's original number and is posted automatically.
- **Duplicate-safe synchronisation** — once taken in, the invoice is flagged as validated in the SPV so neither the scheduled download nor the **Messages SPV** list creates it a second time.
- **Outgoing self-invoices supported** — vendor bills and refunds on a *Supplier Auto Invoicing* journal are uploaded to ANAF as self-invoices with the correct CIUS-RO credit-note type code.
- **Protected drafts** — a self-invoice stranded in draft (no matching journal) cannot be deleted and can only be confirmed in a Customer Auto Invoicing journal.
- **Per-company opt-in** — controlled by `l10n_ro_create_customer_autoinvoice` on `res.company`, toggled from **Invoicing → Configuration → Settings**.
- **Both sync paths covered** — works with the scheduled e-Factura download and the **Invoicing → SPV → Messages SPV** manual list.
