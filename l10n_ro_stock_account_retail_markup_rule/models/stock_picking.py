# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from collections import defaultdict
from contextlib import contextmanager

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.modules import module as odoo_module
from odoo.tools import float_compare, float_is_zero


class StockPicking(models.Model):
    _inherit = "stock.picking"

    l10n_ro_price_request_ids = fields.One2many(
        "l10n.ro.retail.price.request", "picking_id", string="Price Change Requests"
    )
    l10n_ro_price_request_count = fields.Integer(
        compute="_compute_l10n_ro_price_request_count"
    )

    @api.depends("l10n_ro_price_request_ids")
    def _compute_l10n_ro_price_request_count(self):
        for picking in self:
            picking.l10n_ro_price_request_count = len(picking.l10n_ro_price_request_ids)

    def action_view_l10n_ro_price_requests(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "l10n_ro_stock_account_retail_markup_rule.action_retail_price_request"
        )
        action["domain"] = [("picking_id", "=", self.id)]
        action["context"] = {}
        if len(self.l10n_ro_price_request_ids) == 1:
            action["view_mode"] = "form"
            action["views"] = [(False, "form")]
            action["res_id"] = self.l10n_ro_price_request_ids.id
        return action

    def _l10n_ro_markup_moves(self):
        """Moves received from a supplier into a shop that belongs to a zone."""
        return self.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
            and m.location_id.usage == "supplier"
            and m.location_dest_id.l10n_ro_retail
            and m.location_dest_id.warehouse_id.l10n_ro_retail_zone_id
            and m.product_id.is_storable
        )

    def _l10n_ro_missing_prices(self):
        """``{(picking, zone): {product_id: line values}}`` for the products
        whose zone shelf price is below the price the minimum markup needs,
        and that no approved request of the receipt covers yet."""
        missing = defaultdict(dict)
        moves = self._l10n_ro_markup_moves()
        if not moves:
            return missing
        for (picking, zone, product), vals in moves._l10n_ro_required_prices().items():
            if picking.l10n_ro_price_request_ids._l10n_ro_covers(
                product, vals["proposed_price"]
            ):
                continue
            missing[(picking, zone)][product.id] = vals
        return missing

    def l10n_ro_retail_price_check(self):
        """Light check for the point of sale: is the receipt blocked by the
        minimum markup, and by which request.

        Nothing is created; ``request_name`` is the request waiting for
        approval, if one was already sent.

        :returns: ``{picking_id: {"blocked", "request_id", "request_name",
            "request_state", "products"}}``
        """
        missing = self._l10n_ro_missing_prices()
        result = {}
        for picking in self:
            products = [
                product_id
                for (pick, _zone), lines in missing.items()
                if pick == picking
                for product_id in lines
            ]
            request = (
                picking.l10n_ro_price_request_ids.filtered(
                    lambda r: r.state == "draft"
                )[:1]
                or picking.l10n_ro_price_request_ids[:1]
            )
            result[picking.id] = {
                "blocked": bool(products),
                "request_id": request.id or False,
                "request_name": request.name or False,
                "request_state": request.state or False,
                "products": self.env["product.product"]
                .browse(products)
                .mapped("display_name"),
            }
        return result

    def _action_done(self):
        missing = self._l10n_ro_missing_prices()
        if missing:
            self._l10n_ro_block(missing)
        return super()._action_done()

    @contextmanager
    def _l10n_ro_request_env(self):
        """An environment on its own transaction, committed on exit.

        The refusal of the receipt rolls back its transaction, and a request
        lost with it would never reach the zone manager. Under tests the
        transaction of the test is used instead: a separate one would not see
        the receipt, which is never committed there.
        """
        if odoo_module.current_test:
            yield self.env
            return
        with self.env.registry.cursor() as cr:
            env = self.env(cr=cr)
            if len(env["stock.picking"].browse(self.ids).exists()) != len(self):
                # The receipt was created in this very transaction (from the
                # point of sale, say): the request can only live in it too.
                env = self.env
            yield env

    @api.model
    def _l10n_ro_request_upsert(self, Request, picking, zone, lines):
        """The draft request of the receipt for the zone, created or topped
        up. A line is only raised, never lowered: a price the manager already
        set higher is kept."""
        request = Request.search(
            [
                ("picking_id", "=", picking.id),
                ("zone_id", "=", zone.id),
                ("state", "=", "draft"),
            ],
            limit=1,
        )
        if not request:
            return Request.create(
                {
                    "zone_id": zone.id,
                    "company_id": zone.company_id.id,
                    "picking_id": picking.id,
                    "partner_id": picking.partner_id.id,
                    "line_ids": [(0, 0, vals) for vals in lines.values()],
                }
            )
        existing = {ln.product_id.id: ln for ln in request.line_ids}
        commands = []
        for product_id, vals in lines.items():
            line = existing.get(product_id)
            if not line:
                commands.append((0, 0, vals))
            elif line.approved_price < vals["proposed_price"]:
                commands.append((1, line.id, vals))
        if commands:
            request.line_ids = commands
        return request

    def _l10n_ro_block(self, missing):
        """Open the price change requests and ask to apply them.

        Applying a request is reserved to the zone manager (or to whoever an
        approval rule on ``action_apply`` lets through): for anybody else the
        receipt is refused and the manager gets the request. A zone manager
        validating the receipt himself applies it on the spot, and so does
        anybody once an approval rule has been satisfied.
        """
        names = []
        all_applied = True
        with self._l10n_ro_request_env() as env:
            # Never as superuser: the rights check, and any approval guard,
            # let superuser calls through, and the point is to stop here.
            env = env(su=False)
            Request = env["l10n.ro.retail.price.request"]
            for (picking, zone), lines in missing.items():
                request = self._l10n_ro_request_upsert(
                    Request.sudo(), picking, zone, lines
                ).sudo(False)
                # No savepoint: the approval guard opens its request in this
                # transaction when the price request is not committed yet, and
                # rolling back to a savepoint would drop it.
                try:
                    request.action_apply()
                except UserError:
                    all_applied = False
                    names.append(
                        self.env._(
                            "%(request)s (zone %(zone)s, manager %(manager)s)",
                            request=request.name,
                            zone=zone.name,
                            manager=zone.manager_id.name or self.env._("not set"),
                        )
                    )
            same_transaction = env.cr is self.env.cr
        if all_applied:
            if same_transaction:
                self.env.invalidate_all()
                if not self._l10n_ro_missing_prices():
                    return
            raise UserError(
                self.env._(
                    "The shelf prices of the zone were updated to keep the "
                    "minimum markup. Validate the receipt again."
                )
            )
        products = self.env["product.product"].browse(
            {pid for lines in missing.values() for pid in lines}
        )
        raise UserError(
            self.env._(
                "This receipt cannot be validated yet.\n\n"
                "The current shelf price of %(products)s no longer keeps the "
                "minimum markup over the purchase cost. A price change request "
                "was sent to the zone manager: %(requests)s.\n\n"
                "Validate the receipt again once the request is approved and applied.",
                products=", ".join(products.mapped("display_name")),
                requests="; ".join(names),
            )
        )


class StockMove(models.Model):
    _inherit = "stock.move"

    def _l10n_ro_zone_held_costs(self):
        """``{(zone_id, product_id): highest unit cost}`` of the goods still
        in stock in the shops of each zone.

        Two readings are combined, and the highest wins. The markup ledger of
        each shop gives the unit cost its stock is carried at, whatever the
        costing method. For FIFO products, the receipts still on the stack
        that landed in a shop of the zone give the cost of each layer, so an
        older, dearer layer is not averaged away by a cheaper one.
        """
        result = defaultdict(float)
        Ledger = self.env["l10n.ro.retail.markup.line"].sudo()
        by_zone = defaultdict(lambda: self.env["product.product"])
        for move in self:
            zone = move.location_dest_id.warehouse_id.l10n_ro_retail_zone_id
            by_zone[zone] |= move.product_id
        for zone, products in by_zone.items():
            warehouses = zone.warehouse_ids
            for _warehouse, product, qty, cost in Ledger._read_group(
                [
                    ("warehouse_id", "in", warehouses.ids),
                    ("product_id", "in", products.ids),
                ],
                groupby=["warehouse_id", "product_id"],
                aggregates=["quantity:sum", "cost:sum"],
            ):
                if (
                    float_compare(
                        qty or 0.0, 0.0, precision_rounding=product.uom_id.rounding
                    )
                    > 0
                ):
                    key = (zone.id, product.id)
                    result[key] = max(result[key], cost / qty)
            fifo = products.filtered(lambda p: p.cost_method == "fifo")
            for product, qty_by_move in (
                fifo.sudo().with_company(zone.company_id)._get_remaining_moves().items()
            ):
                for layer, qty in qty_by_move.items():
                    if (
                        float_is_zero(qty, precision_rounding=product.uom_id.rounding)
                        or not layer.quantity
                        or layer.location_dest_id.warehouse_id not in warehouses
                    ):
                        continue
                    key = (zone.id, product.id)
                    result[key] = max(result[key], layer.value / layer.quantity)
        return dict(result)

    def _l10n_ro_unit_cost(self):
        """Unit cost of the receipt, before it is valued."""
        self.ensure_one()
        if "purchase_line_id" in self._fields and self.purchase_line_id:
            return self.purchase_line_id.with_context(
                conversion_date=self.date
            )._get_stock_move_price_unit()
        return self.price_unit or self.product_id.standard_price

    def _l10n_ro_required_prices(self):
        """``{(picking, zone, product): line values}`` for the products whose
        zone shelf price is below the minimum markup over the highest unit
        cost: the one received or one still held in the zone."""
        held = self._l10n_ro_zone_held_costs()
        Rule = self.env["l10n.ro.retail.markup.rule"]
        result = {}
        for move in self:
            picking = move.picking_id
            warehouse = move.location_dest_id.warehouse_id
            zone = warehouse.l10n_ro_retail_zone_id
            product = move.product_id
            rule = Rule._l10n_ro_find(
                product,
                partner=picking.partner_id,
                zone=zone,
                company=move.company_id,
            )
            if not rule:
                continue
            factor = 1.0 + rule.min_markup / 100.0
            new_cost = move._l10n_ro_unit_cost()
            max_cost = max(new_cost, held.get((zone.id, product.id), 0.0))
            currency = move.company_id.currency_id
            proposed = currency.round(
                product._l10n_ro_minimum_retail_price(
                    max_cost * factor, company=move.company_id, warehouse=warehouse
                )
            )
            current = move._l10n_ro_zone_shelf_price(zone, warehouse)
            if (
                float_compare(proposed, current, precision_rounding=currency.rounding)
                <= 0
            ):
                continue
            key = (picking, zone, product)
            if key in result and result[key]["proposed_price"] >= proposed:
                continue
            result[key] = {
                "product_id": product.id,
                "current_price": current,
                "new_cost": new_cost,
                "max_cost": max_cost,
                "min_markup": rule.min_markup,
                "proposed_price": proposed,
                "approved_price": proposed,
            }
        return result

    def _l10n_ro_zone_shelf_price(self, zone, warehouse):
        """Current shelf price of the zone, VAT included: the zone pricelist,
        or the shop's own one when the zone has none."""
        self.ensure_one()
        product = self.product_id
        if zone.pricelist_id:
            price = zone.pricelist_id._get_product_price(product, 1.0)
            company = self.company_id
            if zone.pricelist_id.currency_id != company.currency_id:
                price = zone.pricelist_id.currency_id._convert(
                    price, company.currency_id, company, self.date
                )
            return price
        prices = product._l10n_ro_get_retail_prices_batch(warehouse=warehouse)
        return prices.get(product.id, {}).get("price_with_vat", 0.0)
