# Key features

- **Automatic inter-company flagging** — every invoice, bill, journal entry and journal item whose partner is a group company is marked via `is_inter_company` with no manual steps.
- **Instant search filters** — *Inter Company* and *Without Inter Company* filters available on Invoices, Bills, Journal Entries, Journal Items and Invoice Analysis.
- **Bulk back-fill at install** — existing documents are flagged database-side during installation, keeping performance intact even on large databases.
- **Relies on `nexterp_inter_company`** — group membership is defined once on the partner; this module only adds the accounting layer on top.
- **Cross-database groups supported** — companies living in a separate Odoo database can be flagged manually via the *Is Inter Company* checkbox on their contact.
