# Key features

- **Accounting Date follows Bill Date** — for Romanian-fiscal-country companies, vendor bills and purchase receipts automatically set the Accounting Date to the Bill Date.
- **Tax lock date protection** — if the bill date falls in a closed VAT period, the accounting date shifts to the first day after the tax lock date, keeping closed returns untouched.
- **Romania-specific, non-intrusive** — customer invoices and companies with other fiscal countries retain standard Odoo behaviour.
- **Zero configuration** — activates automatically for every company whose fiscal country is set to Romania in **Invoicing → Configuration → Settings → Taxes → Fiscal Country**.
- **Overrides `_get_accounting_date`** on `account.move` — lightweight, single-method extension with no new fields or UI elements.
