# Key features

- **Per-line non-deductible situation** — select a non-deductible situation on individual vendor bill, refund, or receipt lines without altering the main booking.
- **Automatic adjustment entry on posting** — when the bill is confirmed, a companion journal entry swaps standard taxes for non-deductible taxes and moves the expense to its non-deductible account.
- **Draft reversal** — resetting a bill to draft cancels the adjustment entry, or reverses it automatically when the period is already closed.
- **Smart warning on the bill** — `nondeductible_warning` field surfaces configuration issues directly in the bill form before posting.
- **Linked entry smart button** — `nondeductible_move_ids` / `nondeductible_move_count` provide a one-click view of all adjustment entries generated from a bill.
- **Built on `account_nondeductible_base`** — reuses the shared `account.nondeductible.mixin` and situation model, ensuring consistency with other non-deductible modules in the suite.
