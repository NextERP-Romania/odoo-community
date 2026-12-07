# Key features

- **Retail zones by county** — group shops into zones, each with a manager, a set of Romanian counties (`res.country.state.l10n_ro_retail_zone_id`) and a shared zone pricelist cascading from the national shelf pricelist.
- **Minimum markup rules** (`l10n.ro.retail.markup.rule`) — set a minimum markup percent on any combination of zone, supplier, product category and product; the most restrictive matching rule wins automatically.
- **Automatic price change documents on receipt** — validating a supplier receipt into a retail warehouse triggers *Proces Verbal* (retail price change) documents whenever the zone shelf price no longer covers the minimum markup, writing the new price to the zone pricelist in one step.
- **Zone-wide revaluation** — every other shop in the zone holding the same products gets its own price change document and stock revaluation, keeping all locations consistent.
- **Approval-gate flow** — when an approval rule is configured with the *Zone Manager* as approver, the receipt is blocked until the zone manager approves; re-validating the receipt then posts the drafts and completes the receipt.
- **Gapless legal series** — price change documents take their sequence number only at posting (`l10n_ro_number_at_post`), so refused or rolled-back validations never consume a number, satisfying Romanian legal gapless-sequence requirements.
- **Receipt smart button** — a *Price Changes* button on `stock.picking` gives instant access to all *Proces Verbal* documents raised by that receipt.
