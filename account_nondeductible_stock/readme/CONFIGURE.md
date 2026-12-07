# Configuration

After installing `account_nondeductible_stock`, configure the non-deductible situations used for stock exits.

## 1. Set up a Non-Deductible Situation

Go to **Accounting → Configuration → Non-Deductible Situations** (provided by `account_nondeductible_base`) and for each situation set:

| Field | What to set |
|---|---|
| **Adjustment Journal** | The journal where the VAT/expense adjustment entries will be posted |
| **Fiscal Position** | A fiscal position mapping purchase taxes to their non-deductible equivalents |
| **Non-Deductible Account** | The account to which the non-deductible portion of the expense is rerouted |

## 2. Assign the Situation on Stock Operations

You can assign a `nondeductible_situation_id` at three levels:

- **Transfer level** (*Inventory → Operations → Transfers*): open a transfer form and set the **Non Deductible Situation** field. The situation propagates automatically to all stock moves of that transfer.
- **Stock Move level**: set the situation directly on an individual move inside a transfer if only some lines are affected.
- **Inventory Adjustment level** (*Inventory → Operations → Physical Inventory*): set the **Non Deductible Situation** on a counted quantity line before applying the adjustment.

## 3. Validate

Validate the transfer or apply the inventory adjustment as usual. Odoo books the standard perpetual-valuation entry and then posts an additional adjustment entry in the situation's journal, correcting the deducted VAT and re-routing the expense to the non-deductible account.

> **Note**: Only exits to a location that carries a valuation account (e.g. an *inventory loss* location) and their returns are affected. Products must use **perpetual (automated) costing** for the adjustment to trigger.
