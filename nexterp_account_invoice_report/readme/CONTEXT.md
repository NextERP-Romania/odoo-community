# Key features

- **VAT column per line** — adds a tax-amount column to the printed invoice, including subtotals for sections (`get_section_tax_amount`).
- **Total column per line** — adds an amount-including-taxes column so customers see the gross total for each line.
- **Storno credit notes** — `print_show_refunds` prints credit note quantities, amounts, taxes and totals as negative values without altering Odoo's internal `tax_totals`.
- **Per-UoM print precision** — `report_precision` on `uom.uom` controls how many decimals the printed quantity shows (e.g. 3 for kg, 0 for pieces).
- **Per-company settings** — all three flags (`print_show_refunds`, `print_invoice_tax_value`, `print_invoice_total_value`) are stored on `res.company` and configured via **Invoicing → Configuration → Settings**.
- **Works with both invoice layouts** — detailed and grouped invoice report templates both honour the new columns.
