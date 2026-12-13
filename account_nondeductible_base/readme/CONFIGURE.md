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

The form has three independent sections: what happens to the **VAT**, what is
deductible for the **profit tax**, and what is **booked**. Each can be set
without the others, e.g. VAT not deductible with a deductible expense.

**VAT**

| Field | Description |
|---|---|
| **VAT** (`vat_treatment`) | *Deductible*: the VAT is not changed. *Non Deductible*: the regular taxes are swapped for the non deductible taxes of the tax mapping. *Collected Through A Self-Invoice*: goods or services given away above the legal threshold. |
| **Self-Invoice Journal** (`self_invoice_journal_id`) | Sales journal of the self-invoice |
| **Self-Invoice Income Account** (`self_invoice_account_id`) | Income account reversed by the closing entry (e.g. *Other operating income*); empty: the income account of the product |

**Expense (profit tax)**

| Field | Description |
|---|---|
| **Expense** (`expense_treatment`) | *Deductible*, or *Non Deductible Or Limited* (percent and/or monthly cap) |
| **Non Deductible Expense (%)** (`expense_nondeductible_percent`) | Share of the expense that is not deductible |
| **Deductible Monthly Cap** (`monthly_cap`) | Maximum deductible amount per month (e.g. car depreciation). Empty: no cap. |
| **Non Deductible VAT For Profit Tax** (`vat_expense_treatment`) | The non deductible VAT booked as an expense: *Like The Expense* (default), always *Deductible*, or always *Non Deductible* |

**Booking**

| Field | Description |
|---|---|
| **Booking** (`booking_mode`) | *Accounting Entry*: adjustment entry (or self-invoice and closing entry). *Profit Tax Only*: nothing booked, the amount is only reported. |
| **Adjustment Journal** (`journal_id`) | Journal of the adjustment and closing entries |
| **Move The Non Deductible Expense** (`move_expense_account`) | Move the non deductible share of the expense to its non deductible account (account mapping) |

Typical setups:

| Case | VAT | Expense | Booking |
|---|---|---|---|
| Car with mixed use | Non Deductible (50% tax) | 50%, VAT like the expense | Entry |
| Protocol above the limit | Non Deductible | 100% | Entry |
| VAT not deductible, expense deductible | Non Deductible | Deductible | Entry |
| Gifts above the threshold | Self-Invoice | 100% | Entry |
| Car depreciation above the cap | Deductible | Monthly cap | Profit Tax Only |

Save the record. The situation is now available for selection on supported documents (vendor bills, stock moves, fixed assets — provided the corresponding family module is installed).

## 4. Verify fiscal position coverage

After attaching a situation to a document, check the **Non Deductible Warning** (`nondeductible_warning`) field. A warning appears when the fiscal position does not map a tax or an expense account used on that document. Resolve it by extending the fiscal position mappings (step 2).
