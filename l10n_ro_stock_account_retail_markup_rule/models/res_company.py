# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo import models


class ResCompany(models.Model):
    _inherit = "res.company"

    def _l10n_ro_create_retail_price_change_sequence(self):
        res = super()._l10n_ro_create_retail_price_change_sequence()
        self.env["l10n.ro.retail.price.change"]._l10n_ro_gapless_sequences()
        return res
