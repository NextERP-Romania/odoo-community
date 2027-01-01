# Copyright 2027 NextERP Romania SRL
# License OPL-1.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo import models


class AccountMove(models.Model):
    _inherit = "account.move"

    def _get_analytic_stock_moves(self):
        """Stock moves valued by this entry."""
        stock_moves = self.stock_move_ids
        # The Romanian localization books extra valuation entries linked to
        # their stock move by a field of its own; read it when it is there
        # rather than depend on the localization.
        if "l10n_ro_extra_stock_move_id" in self._fields:
            stock_moves |= self.l10n_ro_extra_stock_move_id
        return stock_moves

    def _post(self, soft=True):
        # A valuation entry is created before it is linked to its stock
        # moves, so its lines were given their analytic distribution without
        # knowing the warehouse. The link is there by the time it is posted.
        if self.env["account.analytic.distribution.model"].search_count(
            [("warehouse_id", "!=", False)], limit=1
        ):
            lines = self.filtered(
                lambda m: not m.posted_before and m._get_analytic_stock_moves()
            ).line_ids.filtered(
                lambda line: line.display_type
                not in ("line_section", "line_subsection", "line_note")
            )
            lines._compute_analytic_distribution()
        return super()._post(soft=soft)
