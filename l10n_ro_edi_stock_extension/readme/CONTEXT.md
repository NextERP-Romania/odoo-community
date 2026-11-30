# Key features

- **Correct VAT-excluded values** — price source (cost, purchase order, sale order or list price) configurable per company or per transfer; automatic mode picks the right source by operation type.
- **Full notification lifecycle** — Delete, Confirm transport (confirmed / partially confirmed / refused) and Modify vehicle actions sent directly from the transfer, each waiting for ANAF's answer before it counts.
- **Protected transfers** — a transfer with a live UIT at ANAF cannot be cancelled or deleted until a deletion (DEL) is accepted by ANAF.
- **Multiple transport documents** per notification: CMR, invoice, delivery note or other (type `l10n.ro.edi.stock.document.line`), plus previous-notification references for operations 60/70.
- **Post-outage declaration** flag (OUG 41/2022 art. 8 par. 1³) for notifications sent after an ANAF system outage.
- **Notifications list sync** — query ANAF's LIST service manually (*Inventory → eTransport → Notifications list*) or automatically every six hours via cron, reconciling results with transfers in the chatter.
- **Transporter lookup** — query ANAF for notifications in which the company acts as carrier, with vehicle numbers and routes (*Inventory → eTransport → Transporters*).
- **Addresses and weights computed correctly** — street and number split as ANAF expects; gross weight never below net weight; NC8/HS tariff codes validated to 4, 6 or 8 digits.
- **Scheduled actions** for automatic status fetch and LIST reconciliation, configurable in Settings.
- **Compliant with ANAF eTransport v2.0.2**, extending the standard `l10n_ro_edi_stock` localization without replacing it.
