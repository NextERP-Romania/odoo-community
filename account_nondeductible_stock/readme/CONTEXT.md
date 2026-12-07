# Key features

- **Non-deductible VAT correction on stock exits** — automatically posts an adjustment entry that swaps deducted purchase VAT for non-deductible taxes when goods leave stock as an expense.
- **Three assignment levels** — set the non-deductible situation on the entire transfer (`stock.picking`), on individual stock moves, or on counted quantities in an inventory adjustment (`stock.quant`).
- **Inventory loss support** — purpose-built for scenarios such as unattributable inventory losses or consumption for non-deductible purposes.
- **Return-aware** — a return of a non-deductible exit automatically reverses the adjustment entry.
- **Perpetual valuation only** — applies exclusively to products using automated (perpetual) costing, keeping FIFO/Average cost books consistent.
- **Integrates with `account_nondeductible_base`** — reuses centrally defined situations (journal + fiscal position + non-deductible account), so the same setup drives both invoice-level and stock-level non-deductible handling.
