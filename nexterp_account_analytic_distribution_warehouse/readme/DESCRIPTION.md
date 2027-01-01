Analytic distribution models fill in the analytic distribution of journal
items automatically, based on the account, partner, product and so on. This
module adds the **Warehouse** as one more criterion, so the inventory
valuation entries of each warehouse can carry the analytic account of that
warehouse.

- A **Warehouse** field on every analytic distribution model, in the form and
  as a column in the list.
- A model with a warehouse applies only to the inventory valuation entries of
  goods leaving that warehouse, or entering it from outside (receipts,
  customer returns).
- All warehouses book their valuation entries in the same stock journal: the
  warehouse is read from the stock operation behind each entry.
- Models without a warehouse keep applying everywhere, as before.
- Useful to follow the cost of goods sold, inventory losses and consumption
  per store, depot or production site.
