# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo import fields, models


class ResCountryState(models.Model):
    _inherit = "res.country.state"

    l10n_ro_retail_zone_id = fields.Many2one(
        "l10n.ro.retail.zone",
        string="Retail Zone",
        index="btree_not_null",
        ondelete="set null",
    )
