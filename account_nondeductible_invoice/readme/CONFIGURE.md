# Configuration

After installing `account_nondeductible_invoice` (which requires `account_nondeductible_base`), configure Non Deductible Situations before using the feature on vendor bills.

## 1. Create Non Deductible Situations

Go to **Accounting → Configuration → Non Deductible Situations** and create one record per situation. For each situation set:

| Field | Description |
|---|---|
| **Adjustment Journal** | The journal where the non-deductible adjustment entry will be posted. |
| **Non Deductible VAT Account** | The account to receive the non-deductible tax portion (e.g. a dedicated expense or VAT correction account). |
| **Non Deductible Taxes** | Tax(es) that replace the standard deductible taxes in the adjustment entry. |

## 2. Assign Situations to Bill Lines

No further global configuration is required. The **Non Deductible** column is available directly on each vendor bill/refund/receipt line and is selected per document.
