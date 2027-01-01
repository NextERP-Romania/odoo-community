# Copyright 2027 NextERP Romania SRL
# License OPL-1.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _get_analytic_warehouse(self):
        """The warehouse the goods leave, or enter when they come from
        outside any warehouse (a receipt, a customer return)."""
        warehouses = self.env["stock.warehouse"]
        for move in self:
            warehouses |= (
                move.location_id.warehouse_id or move.location_dest_id.warehouse_id
            )
        return warehouses
