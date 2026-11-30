# Key features

- **Storno credit notes for ANAF e-Factura** — sends customer credit notes as Invoice 380 with negative amounts instead of a standard credit note with positive amounts.
- **Per-company opt-in** — controlled by `l10n_ro_credit_note_einvoice` on `res.company`; other companies continue sending regular credit notes.
- **Negative amounts throughout** — quantities, discounts, charges, VAT totals and grand total are negated; unit price stays positive per ANAF rules.
- **Bilateral reference** — the storno document carries the original invoice number and date so ANAF and the customer can match the two documents.
- **Matching PDF** — printed report is titled *Storno Invoice*, displays a *Storno of invoice … dated …* reference line and negative quantities/amounts.
- **Accounting untouched** — journal entries and the credit note record remain unchanged; only the XML sent to ANAF e-Factura and its PDF are affected.
- **Extends `l10n_ro_edi_extension`** — plugs cleanly into the existing Romanian e-invoicing stack with no changes to base UBL-RO logic outside the storno path.
