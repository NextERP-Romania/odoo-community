## 20.0.1.1.0 (2026-12-05)

- Port to 20.0.

## 19.0.1.1.0

- The price change documents raised by a receipt take their number when
  they are posted, after every document of the receipt is posted: drafts
  lost with a refused validation no longer consume numbers. The price change
  series becomes gapless (no_gap), so a rolled back posting gives its number
  back.
- When posting is refused (an approval rule), the message names the draft
  documents that were actually saved, with what each one waits for.

## 19.0.1.0.0

- Initial version: retail zones by county, minimum markup rules, and zone
  price change documents posted on supplier receipts.
