## 19.0.2.0.0

- The non-deductible VAT of a vehicle is a non-deductible situation
  (`account_nondeductible`), replacing the non-deductible percent and tax
  of the old Romanian module. The goods issued to the vehicle take its
  situation when the vehicle is chosen, before the one of the transfer;
  a later change on the vehicle leaves the existing moves as they are.
- The module depends on `account_nondeductible_stock` instead of
  `l10n_ro_nondeductible_vat`.
- Migration: vehicles at 50% get the *Car with mixed use* situation, at
  100% the *Personal use* one (from `l10n_ro_nondeductible_vat` 19.0.2,
  else the situation with that non-deductible VAT percent). Vehicles left
  without one are logged.

## 19.0.1.1.2

- Validating a transfer no longer needs fleet access rights: the check for
  an existing vehicle cost on the move is read as superuser.

## 19.0.1.1.1

- Apps listing: English description, configuration and usage, new icon and cover.

## 19.0.1.1.0 (2026-11-05)

- A vehicle cost booked from a done stock move follows the move: its amount,
  vehicle, product and quantities cannot be edited and it cannot be deleted;
  notes stay editable. Costs typed by hand are not affected.
- The vehicle (or the refuelling flag) of a done move that already has a cost
  cannot be changed any more.
- Returning goods from the vehicle's consumption location books a negative
  cost on the same vehicle, reversing the original one.
- Contract-type service categories are recognised (the comparison used
  `"Contract"` instead of `"contract"`).
- Uninstalling the module turns the fuel and parts service types into plain
  services instead of deleting them together with their costs.
- Cancelling a vendor bill removes the vehicle service costs made from its
  lines when it was posted (posting it again makes them anew).
- Removed code that could never run: a stock move cancellation override
  (there is no such method), a bill-line cost cancellation on fields that do
  not exist, and the unused vehicle cost counters on journal entries.
- Romanian translation added.

## 19.0.1.0.1 (2026-08-21)

- _Changelog tracking starts at this release._
