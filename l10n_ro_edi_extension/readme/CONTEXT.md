# Key features

- **Hands-off automatic sending** — posted invoices for Romanian customers are sent to ANAF automatically once the configurable waiting period (`l10n_ro_edi_residence`) has passed.
- **Hourly status follow-up** — the *Romania - Fetch Invoices status from ANAF* cron pulls ANAF answers back and updates each invoice without manual intervention.
- **SPV bill import** — supplier e-Factura messages received in the SPV are downloaded and created as draft vendor bills, deduplicated automatically.
- **Bulk send from the list** — select multiple customer invoices or credit notes and click **Send to ANAF** directly from the list view.
- **Error notifications** — users listed in `l10n_ro_edi_error_notify_users` receive alerts whenever a sending fails, so nothing slips through unnoticed.
- **Safe corrections** — invoices sent to or validated in the SPV are locked against reset-to-draft and cancellation; corrections must go through a credit note.
- **Clean UBL XML** — oversized line names, descriptions and notes are trimmed in `_ubl_add_line_item_name_description_nodes` so ANAF never rejects an invoice for text length.
- **Extends `l10n_ro_edi`** — builds on Odoo's standard Romanian EDI localization without replacing it, inheriting all existing SPV credentials and UBL-RO mapping.
