# Key features

- **Line-level exception visibility** — exception rules from `purchase_exception` are evaluated per order line, not just per order header.
- **Red highlight on offending lines** — lines that break a rule are shown in red directly on the *Products* tab of the purchase order form.
- **Auto-clears on correction** — once the line no longer triggers a rule, the highlight disappears automatically.
- **`exceptions_summary` tooltip** — an HTML summary (`exceptions_summary`) is computed on each `purchase.order.line` so users can see exactly which rules fired.
- **Danger flag** — `is_exception_danger` boolean lets you filter or report on lines with active blocking exceptions.
- **Zero extra configuration** — simply define your rules in **Purchase → Configuration → Purchase Exception Rules** and the line-level checks work immediately.
