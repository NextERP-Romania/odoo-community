# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo import fields, models


class StockMove(models.Model):
    _inherit = "stock.move"

    nexterp_inventory_price = fields.Float(
        "Inventory Price",
        copy=False,
        readonly=True,
        digits="Product Price",
        help="Unit price given on the inventory for goods found in surplus. "
        "The incoming inventory move is valued at it instead of the cost.",
    )

    def _get_value_data(
        self,
        forced_std_price=False,
        at_date=False,
        ignore_manual_update=False,
        add_extra_value=True,
    ):
        """A surplus counted at a given price comes in at that price."""
        if (
            self.nexterp_inventory_price
            and self.product_id.cost_method in ("fifo", "average")
            and ((self.state == "done" and self.is_in) or self._is_in())
        ):
            quantity = self._get_valued_qty()
            return {
                "value": quantity * self.nexterp_inventory_price,
                "quantity": quantity,
                "description": self.env._(
                    "%(qty)s x %(price)s (price on the inventory)",
                    qty=quantity,
                    price=self.nexterp_inventory_price,
                ),
            }
        return super()._get_value_data(
            forced_std_price=forced_std_price,
            at_date=at_date,
            ignore_manual_update=ignore_manual_update,
            add_extra_value=add_extra_value,
        )
