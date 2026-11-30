# Key features

- **Automatic field shortening** — partner names, addresses, references, payment details, discount/charge reasons, VAT exemption reasons and product descriptions are truncated to the exact lengths ANAF accepts.
- **Notes split, never cut** — long invoice and line notes are split into multiple note elements so no text is lost in the e-Factura XML.
- **ANAF-compatible character counting** — lengths measured in characters (diacritics included), matching the ANAF validator's own rules.
- **Zero configuration** — activates automatically alongside `l10n_ro_edi_extension`; no settings to touch.
- **Transparent to users** — the invoice in Odoo and its PDF remain unchanged; only the outbound UBL-RO XML is adjusted.
- **Extends `account.edi.xml.ubl_ro`** — implemented as a clean inherit so it integrates with the standard Romanian e-invoicing stack.
