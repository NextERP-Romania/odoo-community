# Copyright 2027 NextERP Romania SRL
# License OPL-1.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo import models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _get_analytic_distribution_arguments(self, root_plans):
        return {
            **super()._get_analytic_distribution_arguments(root_plans),
            "warehouse_id": self._get_analytic_warehouse().id,
        }

    def _get_analytic_warehouse(self):
        """The warehouse of the stock move this line values, if any."""
        self.ensure_one()
        stock_moves = self.move_id._get_analytic_stock_moves()
        warehouses = stock_moves._get_analytic_warehouse()
        if len(warehouses) > 1:
            # An entry grouping moves of several warehouses: the product
            # tells which move the line comes from.
            warehouses = stock_moves.filtered(
                lambda m: m.product_id == self.product_id
            )._get_analytic_warehouse()
        return warehouses if len(warehouses) == 1 else warehouses.browse()
