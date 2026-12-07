# Configuration

After installing `account_nondeductible_base`, complete the following steps before assigning a situation to any document.

## 1. Create the non-deductible taxes

In **Accounting → Configuration → Taxes**, create one non-deductible tax per regular purchase tax you need to handle:

- In the tax distribution lines, set the accounts that will carry the non-deductible VAT amount (e.g. a dedicated *Non-deductible VAT expense* account).
- Leave the **Tax Closing** flag **off** on those lines — that tells the mixin (`AccountNondeductibleMixin`) that these amounts are not deducted.
- Example: a *21% VAT 50% non-deductible* tax that leaves half the VAT as an expense on the non-deductible VAT account.

## 2. Create a fiscal position for each situation

In **Accounting → Configuration → Fiscal Positions**, create one fiscal position per non-deductible situation and configure both mapping tabs:

| Tab | From | To |
|---|---|---|
| **Tax mapping** | Regular purchase tax (e.g. *21% VAT*) | Non-deductible tax (e.g. *21% VAT 50% non-ded.*), or the collected-VAT sale tax for a self-invoice |
| **Account mapping** | Expense account (e.g. *Fuel expenses*) | Non-deductible expense account (e.g. *Non-deductible fuel expenses*). **Only expense accounts may be mapped.** |

> **Note:** `AccountNondeductibleSituation._check_fiscal_position_accounts` enforces that only expense accounts are on the left-hand side of the account mapping.

## 3. Create the non-deductible situations

Go to **Accounting → Configuration → Non Deductible Situations** (menu item `menu_account_nondeductible_situation`) and click **New**.

Fill in the following fields on `account.nondeductible.situation`:

| Field | Description |
|---|---|
| **Name** | Human-readable label shown on documents, e.g. *Car — mixed use* |
| **Fiscal Position** (`fiscal_position_id`) | The position created in step 2 |
| **Adjustment Journal** (`journal_id`) | Journal for the non-deductible adjustment entries. Leave empty to skip the adjustment entry. |
| **Adjust VAT** (`adjust_vat`) | Tick to swap regular taxes for non-deductible taxes in the adjustment entry |
| **Issue A Self-Invoice** (`self_invoice`) | Tick instead of *Adjust VAT* for goods/services given away above the legal threshold |
| **Self-Invoice Journal** (`self_invoice_journal_id`) | Sales journal used for the self-invoice (only when *Issue A Self-Invoice* is ticked) |
| **Self-Invoice Income Account** (`self_invoice_account_id`) | Income account reversed by the closing entry (e.g. *Other operating income*); leave empty to use the income account of the product |
| **Non Deductible Expense (%)** (`expense_nondeductible_percent`) | Share of the expense (VAT included) that is not deductible for the profit tax |
| **Deductible Monthly Cap** (`monthly_cap`) | Maximum deductible amount per month (e.g. car depreciation ceiling). Leave empty for no cap. |

Save the record. The situation is now available for selection on supported documents (vendor bills, stock moves, fixed assets — provided the corresponding family module is installed).

## 4. Verify fiscal position coverage

After attaching a situation to a document, check the **Non Deductible Warning** (`nondeductible_warning`) field. A warning appears when the fiscal position does not map a tax or an expense account used on that document. Resolve it by extending the fiscal position mappings (step 2).
