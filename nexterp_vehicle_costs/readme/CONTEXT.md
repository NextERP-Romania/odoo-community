# Key features

- **Automatic cost booking from vendor bills** — adding a *Vehicle Service Type* to a bill line posts the cost directly on the vehicle when the bill is confirmed.
- **Stock-to-vehicle cost booking** — goods issued to a consumption location for a vehicle (`stock.move.vehicle_id`) become a fleet cost on transfer validation.
- **Immutable stock-sourced costs** — costs booked from a validated stock move (`nexterp.fleet.cost.stock.mixin`) cannot be edited or deleted by hand; returns book a correcting negative cost automatically.
- **Non-deductible situation per vehicle** — the goods issued to a vehicle take its situation (`account_nondeductible`), so their non-deductible VAT and expense are booked when the transfer is validated.
- **Vehicle owner tracking** — `owner_id` on `fleet.vehicle` propagates to every service and contract cost record.
- **Service type categories** — *Combustibil* (fuel), *Parts*, *Service* and *Contract* categories on `fleet.service.type`, with a ready-made *Realimentare* refuelling type.
- **Costs Log report** — pivot and list views at *Fleet → Reporting → Costs Log*, filterable by vehicle, service type and date.
- **Contract auto-generation from invoices** — products with `vehicle_contract = True` trigger vehicle contract creation on supplier invoice posting.
