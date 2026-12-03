# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.modules import module as odoo_module
from odoo.tools import float_compare, float_is_zero


class StockPicking(models.Model):
    _inherit = "stock.picking"

    l10n_ro_price_change_ids = fields.One2many(
        "l10n.ro.retail.price.change",
        "l10n_ro_picking_id",
        string="Price Changes",
    )
    l10n_ro_price_change_count = fields.Integer(
        compute="_compute_l10n_ro_price_change_count"
    )

    @api.depends("l10n_ro_price_change_ids")
    def _compute_l10n_ro_price_change_count(self):
        for picking in self:
            picking.l10n_ro_price_change_count = len(picking.l10n_ro_price_change_ids)

    def action_view_l10n_ro_price_changes(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "l10n_ro_stock_account_retail_price_change.action_retail_price_change"
        )
        action["domain"] = [("l10n_ro_picking_id", "=", self.id)]
        action["context"] = {}
        if len(self.l10n_ro_price_change_ids) == 1:
            action["view_mode"] = "form"
            action["views"] = [(False, "form")]
            action["res_id"] = self.l10n_ro_price_change_ids.id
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
        """``{(picking, zone, warehouse): {product_id: line values}}`` for the
        products whose zone shelf price is below the price the minimum markup
        needs."""
        missing = defaultdict(dict)
        moves = self._l10n_ro_markup_moves()
        if not moves:
            return missing
        required = moves._l10n_ro_required_prices()
        for (picking, zone, warehouse, product), vals in required.items():
            missing[(picking, zone, warehouse)][product.id] = vals
        return missing

    def l10n_ro_retail_price_check(self):
        """Light check for the point of sale: will validating the receipt
        raise the zone shelf prices, and for which products.

        Nothing is created.

        :returns: ``{picking_id: {"price_change", "products", "documents"}}``
        """
        missing = self.sudo()._l10n_ro_missing_prices()
        result = {}
        for picking in self:
            products = [
                product_id
                for (pick, _zone, _wh), lines in missing.items()
                if pick.id == picking.id
                for product_id in lines
            ]
            docs = picking.sudo().l10n_ro_price_change_ids
            result[picking.id] = {
                "price_change": bool(products),
                "products": self.env["product.product"]
                .browse(products)
                .mapped("display_name"),
                "documents": [(d.id, d.name, d.state) for d in docs],
            }
        return result

    def _action_done(self):
        # An internal computation over moves, costs and valuation: whoever
        # validates is not expected to read all of it.
        missing = self.sudo()._l10n_ro_missing_prices()
        if missing:
            self._l10n_ro_raise_prices(missing)
        return super()._action_done()

    def _l10n_ro_raise_prices(self, missing):
        """Raise and post the price change documents of the zone.

        One document per shop of the zone holding the products, and always
        one for the receiving shop, with the required prices; the receiving
        shop's is posted first and writes them on the zone pricelist, the
        others revalue their stock. Posting goes through the ordinary
        ``action_post`` as the current user, so an approval rule guarding it
        can stop the receipt until the zone manager approves.
        """
        PriceChange = self.env["l10n.ro.retail.price.change"]
        for (picking, zone, warehouse), lines in missing.items():
            prices = {pid: vals["proposed_price"] for pid, vals in lines.items()}
            docs = PriceChange.sudo()._l10n_ro_open_for_receipt(
                picking, zone, warehouse, prices
            )
            docs = docs.sorted(lambda d, w=warehouse: d.warehouse_id != w)
            try:
                for doc in docs:
                    doc.with_env(
                        self.env(
                            su=False,
                            context=dict(self.env.context, l10n_ro_defer_number=True),
                        )
                    ).action_post()
            except UserError as error:
                kept = self._l10n_ro_keep_documents(picking, zone, warehouse, prices)
                if not kept:
                    raise
                raise UserError(
                    self.env._(
                        "Receipt %(picking)s raises the shelf prices of zone "
                        "%(zone)s. The price change documents below were "
                        "saved and must be posted first:\n\n%(documents)s\n\n"
                        "Validate the receipt again once they may be posted.",
                        picking=picking.display_name,
                        zone=zone.display_name,
                        documents="\n\n".join(kept),
                    )
                ) from error
            docs._l10n_ro_take_number()

    def _l10n_ro_keep_documents(self, picking, zone, warehouse, prices):
        """Save the documents of a refused validation in their own transaction.

        The refusal rolls the receipt back, documents included, and an
        approval rule can only keep its request for a document that is
        committed. So the drafts are raised again on a separate transaction,
        committed, and posted once more there: a guard then opens its request
        for good. The next validation of the receipt finds them and posts
        them, once approved. Under tests the transaction of the test is kept.

        The drafts are not numbered (see ``l10n_ro_number_at_post``), so the
        ones lost with the refused transaction consume nothing of the series.

        :returns: one line per saved document - its name, its shop and why it
            could not be posted (the approval it waits for) - to tell the user
            about the documents that do exist, not the rolled back ones
        """
        if odoo_module.current_test:
            return []
        with self.env.registry.cursor() as cr:
            # A trial post here is rolled back: it must not take a number.
            env = self.env(
                cr=cr,
                su=False,
                context=dict(self.env.context, l10n_ro_defer_number=True),
            )
            if not env["stock.picking"].browse(picking.id).exists():
                # Created in the refused transaction: nothing to attach to.
                return []
            docs = (
                env["l10n.ro.retail.price.change"]
                .sudo()
                ._l10n_ro_open_for_receipt(
                    picking.with_env(env),
                    zone.with_env(env),
                    warehouse.with_env(env),
                    prices,
                )
                .sudo(False)
            )
            cr.commit()  # pylint: disable=invalid-commit
            # Every document is tried, so a guard opens all its requests at
            # once; whatever posts here is undone, posting belongs to the
            # validation of the receipt.
            kept = []
            for doc in docs.sorted(lambda d, w=warehouse: d.warehouse_id != w):
                reason = ""
                try:
                    with cr.savepoint():
                        doc.action_post()
                except UserError as error:
                    reason = str(error)
                kept.append(
                    self.env._(
                        "- %(document)s (%(shop)s)%(reason)s",
                        document=doc.name,
                        shop=doc.warehouse_id.name,
                        reason=f"\n{reason}" if reason else "",
                    )
                )
            cr.rollback()
            return kept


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
        """``{(picking, zone, warehouse, product): line values}`` for the products whose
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
            key = (picking, zone, warehouse, product)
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
