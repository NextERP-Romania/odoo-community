# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo import api, fields, models


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    l10n_ro_retail_zone_id = fields.Many2one(
        "l10n.ro.retail.zone",
        string="Retail Zone",
        compute="_compute_l10n_ro_retail_zone_id",
        store=True,
        index="btree_not_null",
        help="Zone of the shop, from the county of the warehouse address: "
        "its manager approves the price change requests raised on receipts, "
        "and its minimum markup rules apply.",
    )

    @api.depends(
        "l10n_ro_retail",
        "company_id",
        "partner_id.state_id",
        "partner_id.state_id.l10n_ro_retail_zone_ids",
    )
    def _compute_l10n_ro_retail_zone_id(self):
        for warehouse in self:
            state = warehouse.partner_id.state_id
            zones = state.l10n_ro_retail_zone_ids.filtered(
                lambda z, w=warehouse: z.company_id == w.company_id
            )
            warehouse.l10n_ro_retail_zone_id = (
                zones[:1] if warehouse.l10n_ro_retail else False
            )
