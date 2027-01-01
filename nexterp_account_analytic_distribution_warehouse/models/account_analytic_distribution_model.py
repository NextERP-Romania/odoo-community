# Copyright 2027 NextERP Romania SRL
# License OPL-1.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo import api, fields, models


class AccountAnalyticDistributionModel(models.Model):
    _inherit = "account.analytic.distribution.model"

    warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Warehouse",
        ondelete="cascade",
        check_company=True,
        index=True,
        help="Pin this distribution model to a warehouse. Models pinned to a "
        "warehouse only apply to the inventory valuation entries of stock "
        "moves leaving or entering that warehouse.",
    )

    @api.model
    def _get_default_search_domain_vals(self):
        # Without the key, no condition on the warehouse is searched for and
        # a model pinned to a warehouse would apply to every line.
        return {
            **super()._get_default_search_domain_vals(),
            "warehouse_id": False,
        }
