# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare


class RetailPriceRequest(models.Model):
    """Shelf prices a receipt needs before it can be validated.

    Raised when goods are received from a supplier into a shop of a zone at
    a cost the current zone shelf price no longer covers with the minimum
    markup. Applying it writes the prices on the zone pricelist - which opens
    the price change documents (Proces Verbal) of the shops. Only the zone
    manager or an inventory administrator applies it, unless an approval
    rule (e.g. base_approval) guards ``action_apply``: ``manager_id`` is
    there to be its approver. The receipt stays blocked until the request is
    applied.
    """

    _name = "l10n.ro.retail.price.request"
    _description = "Romania - Retail Price Change Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(required=True, readonly=True, default="/")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    zone_id = fields.Many2one("l10n.ro.retail.zone", required=True, index=True)
    manager_id = fields.Many2one(
        related="zone_id.manager_id",
        store=True,
        help="Zone manager: the approver of the request.",
    )
    pricelist_id = fields.Many2one(related="zone_id.pricelist_id")
    picking_id = fields.Many2one(
        "stock.picking", string="Receipt", readonly=True, index=True
    )
    partner_id = fields.Many2one("res.partner", string="Supplier", readonly=True)
    date = fields.Date(default=fields.Date.context_today, readonly=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("applied", "Applied"),
            ("cancel", "Cancelled"),
        ],
        default="draft",
        required=True,
        tracking=True,
    )
    applied_by_id = fields.Many2one("res.users", readonly=True)
    line_ids = fields.One2many(
        "l10n.ro.retail.price.request.line", "request_id", copy=True
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                picking = self.env["stock.picking"].browse(vals.get("picking_id"))
                vals["name"] = self.env._(
                    "Price change %(ref)s", ref=picking.name or fields.Date.today()
                )
        requests = super().create(vals_list)
        if not self._l10n_ro_apply_guarded():
            requests._l10n_ro_notify_manager()
        return requests

    @api.model
    def _l10n_ro_apply_guarded(self):
        """Whether an approval rule guards ``action_apply``.

        Then the approval decides who may apply, and the approval request
        notifies the approver itself. Read softly: the approval module is
        not a dependency.
        """
        if "approval.rule" not in self.env:
            return False
        return bool(
            self.env["approval.rule"]
            .sudo()
            .search_count(
                [("model_name", "=", self._name), ("method", "=", "action_apply")],
                limit=1,
            )
        )

    def _l10n_ro_notify_manager(self):
        for request in self:
            user = request.manager_id
            if not user:
                continue
            request.message_subscribe(partner_ids=user.partner_id.ids)
            request.activity_schedule(
                "mail.mail_activity_data_todo",
                user_id=user.id,
                summary=self.env._("Apply shelf prices"),
                note=self.env._(
                    "Receipt %(picking)s is blocked: the received goods no "
                    "longer keep the minimum markup at the current shelf "
                    "price of zone %(zone)s.",
                    picking=request.picking_id.display_name,
                    zone=request.zone_id.display_name,
                ),
            )

    def _l10n_ro_check_apply_rights(self):
        if self._l10n_ro_apply_guarded():
            return
        user = self.env.user
        if self.env.su or user.has_group("stock.group_stock_manager"):
            return
        for request in self:
            if request.manager_id != user:
                raise AccessError(
                    self.env._(
                        "Only the manager of zone %(zone)s or an inventory "
                        "administrator can apply this price change request.",
                        zone=request.zone_id.display_name,
                    )
                )

    def _l10n_ro_covers(self, product, required_price):
        """Whether an applied line prices ``product`` at least at
        ``required_price``."""
        rounding = self.company_id.currency_id.rounding or 0.01
        return any(
            float_compare(
                line.approved_price, required_price, precision_rounding=rounding
            )
            >= 0
            for line in self.filtered(lambda r: r.state == "applied").line_ids
            if line.product_id == product
        )

    def action_apply(self):
        """Write the prices on the zone pricelist.

        Reserved to the zone manager and the inventory administrators, or to
        whoever an approval rule guarding this method lets through.
        """
        self._l10n_ro_check_apply_rights()
        for request in self:
            if request.state != "draft":
                raise UserError(self.env._("Only draft requests can be applied."))
            if not request.pricelist_id:
                raise UserError(
                    self.env._(
                        "Zone %(zone)s has no pricelist to write the prices on.",
                        zone=request.zone_id.display_name,
                    )
                )
            request.sudo().line_ids._l10n_ro_write_price()
            request.write({"state": "applied", "applied_by_id": self.env.uid})
            request.activity_feedback(["mail.mail_activity_data_todo"])
            if request.picking_id.user_id:
                request.picking_id.message_post(
                    body=self.env._(
                        "Price change request %(name)s applied: the receipt "
                        "can be validated.",
                        name=request.name,
                    ),
                    partner_ids=request.picking_id.user_id.partner_id.ids,
                )
        return True

    def action_cancel(self):
        self.filtered(lambda r: r.state == "draft").write({"state": "cancel"})
        return True

    def action_draft(self):
        self.filtered(lambda r: r.state == "cancel").write({"state": "draft"})
        return True

    def action_view_picking(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "stock.picking",
            "res_id": self.picking_id.id,
            "view_mode": "form",
        }


class RetailPriceRequestLine(models.Model):
    _name = "l10n.ro.retail.price.request.line"
    _description = "Romania - Retail Price Change Request Line"

    request_id = fields.Many2one(
        "l10n.ro.retail.price.request", required=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="request_id.company_id", store=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    state = fields.Selection(related="request_id.state")
    product_id = fields.Many2one("product.product", required=True)
    current_price = fields.Monetary(
        string="Current Shelf Price", help="Zone shelf price, VAT included."
    )
    new_cost = fields.Monetary(string="New Unit Cost")
    max_cost = fields.Monetary(
        string="Highest Unit Cost",
        help="Highest unit cost among the goods received and the goods still "
        "in stock in the zone.",
    )
    min_markup = fields.Float(string="Minimum Markup (%)")
    proposed_price = fields.Monetary(
        string="Required Price",
        help="Lowest shelf price keeping the minimum markup, VAT included.",
    )
    approved_price = fields.Monetary(
        help="Shelf price written on the zone pricelist, VAT included. It "
        "cannot be lower than the required price.",
    )

    def _l10n_ro_write_price(self):
        """Fixed price rule per product on the zone pricelist.

        Written through the ordinary pricelist rule API, so the price change
        machinery of the shops sees the change and opens its documents.
        """
        Item = self.env["product.pricelist.item"]
        for line in self:
            pricelist = line.request_id.pricelist_id
            rounding = line.currency_id.rounding
            if (
                float_compare(
                    line.approved_price,
                    line.proposed_price,
                    precision_rounding=rounding,
                )
                < 0
            ):
                raise UserError(
                    self.env._(
                        "The approved price of %(product)s cannot be lower "
                        "than the required price %(price)s: the receipt would "
                        "stay blocked.",
                        product=line.product_id.display_name,
                        price=line.currency_id.format(line.proposed_price),
                    )
                )
            item = Item.search(
                [
                    ("pricelist_id", "=", pricelist.id),
                    ("applied_on", "=", "0_product_variant"),
                    ("product_id", "=", line.product_id.id),
                    ("compute_price", "=", "fixed"),
                    ("min_quantity", "<=", 1),
                    ("date_start", "=", False),
                    ("date_end", "=", False),
                ],
                limit=1,
            )
            if item:
                item.fixed_price = line.approved_price
            else:
                Item.create(
                    {
                        "pricelist_id": pricelist.id,
                        "applied_on": "0_product_variant",
                        "product_id": line.product_id.id,
                        "product_tmpl_id": line.product_id.product_tmpl_id.id,
                        "compute_price": "fixed",
                        "fixed_price": line.approved_price,
                    }
                )
