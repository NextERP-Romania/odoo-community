# Key features

- **Sequence-gap prevention** — deleting the last invoice in a journal releases its number so the next invoice reuses it, keeping the sequence continuous.
- **Per-company opt-in** — `account_allow_delete_last_invoice` flag on `res.company`; off by default so existing companies are unaffected.
- **Scoped to the last invoice only** — earlier invoices in the same journal retain standard Odoo deletion protection.
- **Covers all journal entry types** — customer invoices, vendor bills, credit notes, and any journal entries numbered by a journal sequence.
- **Single settings toggle** — enabled via **Invoicing → Configuration → Settings** with no additional setup required.
- **Multi-company aware** — each company in a database controls the option independently.
