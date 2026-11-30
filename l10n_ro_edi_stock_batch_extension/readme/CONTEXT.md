# Key features

- **Batch-level eTransport notifications** — declare a shipment of several transfers to ANAF with a single UIT, managed directly from the batch form.
- **Full parity with single-transfer flow** — values, quantities, weights, customs tariff codes and addresses are computed the same way as for individual transfers.
- **Flexible price source per batch** — choose Automatic, Cost price, Purchase order price, Sale order price or Product list price via `l10n_ro_edi_stock_price_source`.
- **Transport documents & previous notifications** on the batch (`l10n_ro_edi_stock_document_line_ids`, `l10n_ro_edi_stock_previous_ids`).
- **Post-outage declaration** support (`l10n_ro_edi_stock_post_outage`) per OUG 41/2022 art. 8.
- **Protected batches** — a batch with a live ANAF notification cannot be deleted, cancelled, or have its transfers added/removed by hand.
- **Full lifecycle actions** — Check, Send, Delete, Confirm transport and Modify vehicle, each waiting for ANAF's response.
- **Automatic status synchronisation** via scheduled action *eTransport: fetch ANAF status of batch transfers* or manual Fetch Status button.
- **Zero extra configuration** — installs automatically when both `l10n_ro_edi_stock_batch` and `l10n_ro_edi_stock_extension` are present, reusing their ANAF connection settings.
