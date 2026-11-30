# Key features

- **Per-company default** — set `Auto Create Sale Tasks` once in *Sales → Configuration → Settings* and every new order inherits it.
- **Per-order override** — salespeople can toggle `sale_create_taks_auto` on individual quotations without touching the company setting.
- **Generate Tasks on demand** — a dedicated button on the confirmed order triggers `action_generate_tasks`, creating only the tasks that are still missing.
- **Idempotent task creation** — clicking *Generate Tasks* multiple times is safe; already-created tasks are skipped, so the button works after adding new lines.
- **Mixed orders supported** — goods lines are ignored; only service lines configured to create tasks are processed.
- **Light access model** — salespeople can generate tasks for their own orders without needing full Project access.
- **Built on `sale_project`** — extends standard Odoo timesheet/project task generation (`_timesheet_service_generation`) with no extra dependencies.
