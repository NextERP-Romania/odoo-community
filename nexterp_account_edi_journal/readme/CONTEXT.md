# Key features

- **Per-journal e-Factura control** — a single `l10n_ro_edi_send_enabled` toggle on each journal decides whether its invoices are uploaded to SPV (ANAF e-Factura).
- **Opt-in by default** — after installation the flag is off on every journal; nothing is sent until you explicitly enable it.
- **Targeted scope** — the option appears only on sales journals and on purchase journals marked *Self Billing*, the only ones that legally issue e-Factura documents.
- **Non-disruptive** — invoices in journals without the flag are still emailed or printed normally; previously sent documents are unaffected.
- **Instant reconfiguration** — toggle the flag at any time; the change applies to the next batch of invoices sent from that journal.
- **Builds on `l10n_ro_edi`** — works within the standard Romanian EDI stack (certificate, ANAF OAuth, SPV submission) with no extra infrastructure.
