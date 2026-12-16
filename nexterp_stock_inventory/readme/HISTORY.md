## 20.0.1.4.0 (2026-12-16)

- Inventory List report printed from the stocktaking document: book and
  counted quantities, values and differences per location, with signatures
  for the inventory committee and the storekeeper.
- An inventory user (without manager rights) can apply a count.
- The inventory reports are grouped under an Inventory section of the
  Reporting menu.

## 20.0.1.3.0 (2026-12-05)

- A surplus comes in at the price written on its line (by default the cost of
  the product), for FIFO and average cost products; a shortage still goes out
  at cost.
- A product already counted on the document can get extra lines, each a
  further surplus at its own price, brought in as a separate move.

- Inventory lines: without locations or products on the inventory, any internal
  location and any storable product can be picked on a line; the lot is filtered
  on the product of the line.

## 20.0.1.2.1 (2026-11-28)

- Apps listing: English description, configuration and usage, new icon and cover.

## 20.0.1.2.0 (2026-11-06)

- A validated inventory is frozen: it cannot be validated again, regenerated,
  cleared, edited or deleted, and neither can its lines. A draft one deletes
  with its lines.
- Validating applies the counted quantities directly, also when goods moved
  after the count, and marks the document done only once the stock was
  adjusted. Before, Odoo's conflict wizard was returned and ignored: nothing
  was applied, yet the inventory was set to done.
- An adjustment made on the quants that ends in Odoo's conflict wizard no
  longer leaves a done inventory behind; the document is made when the
  conflict is settled.
- Lines keep their unit of measure after the quant they counted is cleaned
  up; their location, product and lot cannot be changed once the quant is
  set; goods tracked by lot cannot be counted in without one.
- The company of the inventory and the inventory of a line are now required
  (lines are deleted with their draft inventory); orphan lines are dropped on
  upgrade.

## 20.0.1.1.0 (2026-10-02)

- Add the printable inventory report: commission members, appointing
  decision, conclusions and a **Print Inventory Report** button on the
  inventory form.
- Value the counted difference as soon as the quantity is entered, the way
  the adjustment will book it.
- The printed figures can be restated by modules that hold the goods at
  another value.

## 19.0.1.0.0 (2026-05-25)

- _Changelog tracking starts at this release._
