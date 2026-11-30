# Key features

- **Automatic inter-company detection** — `is_inter_company` computed field on `res.partner` is set automatically for every company partner in the database.
- **Always up to date** — flag is maintained when companies are created, renamed, re-linked or deleted, with no manual intervention required.
- **Manual override** — tick **Is Inter Company** by hand on any partner representing a group company managed in a separate database.
- **Mixin for other models** — `base.inter.company` mixin exposes `is_inter_company` so companion modules can flag any document (invoices, journal entries, etc.) as inter-company.
- **Lightweight base dependency** — built on `base` only; does not alter any accounting or inventory flows by itself.
- **Companion-ready architecture** — designed as the foundation for channel-specific modules such as `nexterp_inter_company_account`.
