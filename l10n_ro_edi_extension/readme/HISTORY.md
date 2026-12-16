## 20.0.1.4.1 (2026-12-16)

- The ANAF status check runs per invoice, so one failing invoice no longer
  stops the others.
- An SPV download error without the expected key no longer raises a
  KeyError; the error message is shown instead.

## 20.0.1.4.0 (2026-12-05)

- Storno credit notes are uploaded as UBL invoices with negative amounts, and
  ANAF's refusal reason is shown on the invoice.
- The ANAF status cron only checks recently indexed invoices.
- Empty IBANs in an imported e-Factura are skipped instead of aborting the
  import.

## 20.0.1.3.1

- Apps listing: English description, configuration and usage, new icon and cover.

## 20.0.1.2.0

- The module no longer depends on `l10n_ro_message_spv`, so its license
  matches its dependencies. The company setting "Maximum number of days to
  download e-invoices" is now defined here as well.

## 20.0.1.1.0 (2026-11-06)

- A customer invoice or credit note sent to the SPV or validated there can no
  longer be reset to draft or cancelled, not even through the server action
  (Odoo only hid the button). Refused or not indexed invoices can still be
  reset and sent again; corrections go through a credit note.

## 19.0.1.0.1 (2026-05-28)

- _Changelog tracking starts at this release._
