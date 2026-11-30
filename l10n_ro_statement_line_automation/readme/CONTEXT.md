# Key features

- **Automatic daily statements** — every bank line created without a statement is placed automatically in a statement for its journal and date; no manual opening required.
- **One statement per journal per day** — lines sharing the same journal and banking day are grouped together under a single `account.bank.statement` record flagged with `l10n_ro_auto_statement`.
- **Running balance maintained automatically** — the ending balance of a module-created statement updates as new lines join it.
- **User statements respected** — a complete statement entered manually is never extended or overwritten; only incomplete statements of the same day are filled in.
- **Source-agnostic** — works with bank file imports, online bank feeds, and any integration that creates `account.bank.statement.line` records.
- **Romanian companies only** — behaviour is scoped to companies whose country is Romania; other companies in the same database are unaffected.
- **Zero configuration** — no settings to toggle; just ensure the company country is set to Romania and bank journals exist.
