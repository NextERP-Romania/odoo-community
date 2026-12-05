# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/20.0/legal/licenses/licenses.html#).

from odoo import api, fields, models


class RetailPriceChange(models.Model):
    _inherit = "l10n.ro.retail.price.change"

    l10n_ro_retail_zone_id = fields.Many2one(
        "l10n.ro.retail.zone",
        string="Retail Zone",
        related="warehouse_id.l10n_ro_retail_zone_id",
        store=True,
        index="btree_not_null",
    )
    l10n_ro_zone_manager_id = fields.Many2one(
        "res.users",
        string="Zone Manager",
        related="l10n_ro_retail_zone_id.manager_id",
        store=True,
        help="Manager of the zone of the shop: the approver of the document "
        "when an approval rule guards its posting.",
    )
    l10n_ro_number_at_post = fields.Boolean(
        readonly=True,
        copy=False,
        help="The document takes its number from the series when it is "
        "posted, not when it is created.",
    )
    l10n_ro_picking_id = fields.Many2one(
        "stock.picking",
        string="Triggering Receipt",
        readonly=True,
        copy=False,
        index="btree_not_null",
        help="Supplier receipt whose cost required this price increase to keep "
        "the minimum markup.",
    )

    @api.model
    def _l10n_ro_gapless_sequences(self):
        """Price change documents are legal documents: their series has no
        gaps. A standard sequence hands out numbers outside the transaction,
        so a validation rolled back after posting would lose one for good."""
        self.env["ir.sequence"].sudo().search(
            [
                ("code", "=", "l10n.ro.retail.price.change"),
                ("implementation", "!=", "no_gap"),
            ]
        ).implementation = "no_gap"

    def _post_one(self):
        res = super()._post_one()
        if not self.env.context.get("l10n_ro_defer_number"):
            self._l10n_ro_take_number()
        return res

    def _l10n_ro_take_number(self):
        """Number the posted documents raised without one.

        Called once every document of a receipt is posted, so a refusal on
        one of them does not leave the others holding a number from a
        transaction about to be rolled back.
        """
        for doc in self.filtered(
            lambda d: d.l10n_ro_number_at_post and d.state == "done"
        ):
            doc.write(
                {
                    "name": self.env["ir.sequence"]
                    .with_company(doc.company_id)
                    .next_by_code("l10n.ro.retail.price.change")
                    or doc.name,
                    "l10n_ro_number_at_post": False,
                }
            )

    @api.model
    def _l10n_ro_zone_lines(self, warehouse, products, prices, receiving):
        """Lines for products held in the retail locations of
        warehouse. The receiving shop gets a line even without stock:
        its document is the one that raises the zone price."""
        groups = (
            self.env["stock.quant"]
            .sudo()
            ._read_group(
                [
                    ("product_id", "in", products.ids),
                    ("location_id.warehouse_id", "=", warehouse.id),
                    ("location_id.l10n_ro_retail", "=", True),
                    ("quantity", ">", 0),
                ],
                groupby=["product_id", "location_id"],
                aggregates=["quantity:sum"],
            )
        )
        lines = {}
        for product, location, qty in groups:
            lines[(product.id, location.id)] = {
                "product_id": product.id,
                "location_id": location.id,
                "quantity": qty,
                "new_price_with_vat": prices[product.id],
                "l10n_ro_required_price": prices[product.id],
            }
        if receiving:
            for product in products:
                if not any(key[0] == product.id for key in lines):
                    lines[(product.id, warehouse.lot_stock_id.id)] = {
                        "product_id": product.id,
                        "location_id": warehouse.lot_stock_id.id,
                        "quantity": 0.0,
                        "new_price_with_vat": prices[product.id],
                        "l10n_ro_required_price": prices[product.id],
                    }
        return lines

    @api.model
    def _l10n_ro_open_for_receipt(self, picking, zone, receiving_warehouse, prices):
        """Draft price change documents for a blocked receipt: one per shop
        of the zone holding the products, and always one for the receiving
        shop. They all write on the zone pricelist, which the shop pricelists
        are based on: the first one posted writes the price, the others find
        it already there and only revalue their stock.

        :param prices: {product_id: required price, VAT included}
        :returns: the draft documents
        """
        products = self.env["product.product"].browse(list(prices))
        documents = self.browse()
        for warehouse in zone.warehouse_ids | receiving_warehouse:
            receiving = warehouse == receiving_warehouse
            lines = self._l10n_ro_zone_lines(warehouse, products, prices, receiving)
            if not lines:
                continue
            doc = self.search(
                [
                    ("l10n_ro_picking_id", "=", picking.id),
                    ("warehouse_id", "=", warehouse.id),
                    ("state", "=", "draft"),
                ],
                limit=1,
            )
            if doc:
                existing = {
                    (ln.product_id.id, ln.location_id.id): ln for ln in doc.line_ids
                }
                commands = []
                for key, vals in lines.items():
                    line = existing.get(key)
                    if not line:
                        commands.append((0, 0, vals))
                    elif line.new_price_with_vat < vals["new_price_with_vat"]:
                        commands.append(
                            (
                                1,
                                line.id,
                                {
                                    "new_price_with_vat": vals["new_price_with_vat"],
                                    "l10n_ro_required_price": vals[
                                        "l10n_ro_required_price"
                                    ],
                                },
                            )
                        )
                if commands:
                    doc.line_ids = commands
            else:
                doc = self.create(
                    {
                        "warehouse_id": warehouse.id,
                        "company_id": warehouse.company_id.id,
                        "pricelist_id": zone.pricelist_id.id
                        or warehouse.l10n_ro_retail_pricelist_id.id,
                        "l10n_ro_picking_id": picking.id,
                        # Numbered when posted, not when raised: a draft
                        # raised by a refused validation is rolled back with
                        # it, and must not take a number of the series.
                        "name": self.env._("Draft"),
                        "l10n_ro_number_at_post": True,
                        "line_ids": [(0, 0, vals) for vals in lines.values()],
                        "notes": self.env._(
                            "<p>Minimum markup of zone %(zone)s for receipt "
                            "%(picking)s.</p>",
                            zone=zone.display_name,
                            picking=picking.display_name,
                        ),
                    }
                )
                doc.name = self.env._("Draft #%s", doc.id)
            documents |= doc
        return documents


class RetailPriceChangeLine(models.Model):
    _inherit = "l10n.ro.retail.price.change.line"

    l10n_ro_required_price = fields.Monetary(
        string="Required PVA",
        readonly=True,
        help="Lowest shelf price (VAT included) keeping the minimum markup "
        "over the cost of the triggering receipt and of the stock held in the "
        "zone.",
    )
