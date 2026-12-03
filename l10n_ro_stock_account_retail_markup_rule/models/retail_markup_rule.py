# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

LEVELS = [
    ("product", "Product"),
    ("category", "Category"),
    ("supplier", "Supplier"),
    ("zone", "Zone"),
]


class RetailMarkupRule(models.Model):
    """Minimum markup a shelf price has to keep over the unit cost.

    The most restrictive matching rule wins: the one setting more criteria
    (zone, supplier, category, product); on a tie, product, then category
    (closest parent first), then supplier, then zone.
    """

    _name = "l10n.ro.retail.markup.rule"
    _description = "Romania - Retail Minimum Markup Rule"
    _order = "level_sequence, zone_id, id"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    zone_id = fields.Many2one("l10n.ro.retail.zone", ondelete="cascade", index=True)
    partner_id = fields.Many2one(
        "res.partner", string="Supplier", ondelete="cascade", index=True
    )
    categ_id = fields.Many2one(
        "product.category", string="Product Category", ondelete="cascade"
    )
    product_id = fields.Many2one("product.product", ondelete="cascade", index=True)
    min_markup = fields.Float(string="Minimum Markup (%)", required=True)
    level = fields.Selection(LEVELS, compute="_compute_level", store=True)
    level_sequence = fields.Integer(compute="_compute_level", store=True)

    @api.depends("product_id", "categ_id", "partner_id")
    def _compute_level(self):
        for rule in self:
            if rule.product_id:
                rule.level, rule.level_sequence = "product", 1
            elif rule.categ_id:
                rule.level, rule.level_sequence = "category", 2
            elif rule.partner_id:
                rule.level, rule.level_sequence = "supplier", 3
            else:
                rule.level, rule.level_sequence = "zone", 4

    @api.constrains("product_id", "categ_id", "partner_id", "zone_id")
    def _check_scope(self):
        for rule in self:
            if not (
                rule.product_id or rule.categ_id or rule.partner_id or rule.zone_id
            ):
                raise ValidationError(
                    self.env._(
                        "A minimum markup rule needs a product, a category, a "
                        "supplier or a zone."
                    )
                )

    def _l10n_ro_matches(self, product, partner, zone, categories):
        """Every criterion the rule sets has to match."""
        self.ensure_one()
        return (
            (not self.zone_id or self.zone_id == zone)
            and (not self.partner_id or self.partner_id == partner)
            and (not self.categ_id or self.categ_id in categories)
            and (not self.product_id or self.product_id == product)
        )

    def _l10n_ro_rank(self, categories):
        """Sort key, lower wins: the rule setting more criteria first, then
        product, category (closest first), supplier, zone."""
        self.ensure_one()
        count = sum(
            bool(f)
            for f in (self.zone_id, self.partner_id, self.categ_id, self.product_id)
        )
        categ_distance = (
            categories.ids.index(self.categ_id.id) if self.categ_id else len(categories)
        )
        return (
            -count,
            not self.product_id,
            not self.categ_id,
            categ_distance,
            not self.partner_id,
            not self.zone_id,
            self.id,
        )

    @api.model
    def _l10n_ro_find(self, product, partner=None, zone=None, company=None):
        """Most restrictive rule for ``product`` bought from ``partner`` and
        received in ``zone``; an empty recordset when none applies.

        A rule matches when every criterion it sets matches: zone, supplier,
        category (the product category or one of its parents) and product.
        Among the matching rules the one setting more criteria wins, so a
        rule on a zone and a category beats a rule on the product alone. On
        the same number of criteria: product, then category (closest parent
        first), then supplier, then zone.
        """
        company = company or self.env.company
        partner = partner.commercial_partner_id if partner else self.env["res.partner"]
        zone = zone or self.env["l10n.ro.retail.zone"]
        categories = self.env["product.category"]
        categ = product.categ_id
        while categ:
            categories |= categ
            categ = categ.parent_id
        rules = self.search([("company_id", "=", company.id)]).filtered(
            lambda r: r._l10n_ro_matches(product, partner, zone, categories)
        )
        if not rules:
            return self.browse()
        return rules.sorted(lambda r: r._l10n_ro_rank(categories))[:1]
