# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.l10n_ro_stock_account_retail.tests.common import (
    TestRetailCommon,
)


@tagged("post_install", "-at_install")
class TestRetailMarkupRule(TestRetailCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        cls.zone_manager = new_test_user(
            cls.env,
            login="zone_manager",
            groups="stock.group_stock_user,base.group_user",
        )
        Item = cls.env["product.pricelist.item"].with_context(
            skip_retail_price_change=True
        )
        # National -> zone -> shop, as the shops are priced in production.
        cls.zone_pricelist = cls.env["product.pricelist"].create(
            {
                "name": "Pret raft zona",
                "currency_id": company.currency_id.id,
                "company_id": company.id,
            }
        )
        Item.create(
            {
                "pricelist_id": cls.zone_pricelist.id,
                "applied_on": "3_global",
                "compute_price": "formula",
                "base": "list_price",
                "price_discount": 0.0,
            }
        )
        cls.pricelist_mag1.item_ids.with_context(skip_retail_price_change=True).write(
            {"base": "pricelist", "base_pricelist_id": cls.zone_pricelist.id}
        )
        States = cls.env["res.country.state"]
        cls.state_tm = States.search(
            [("country_id.code", "=", "RO"), ("code", "=", "TM")], limit=1
        )
        cls.state_ar = States.search(
            [("country_id.code", "=", "RO"), ("code", "=", "AR")], limit=1
        )
        cls.state_cj = States.search(
            [("country_id.code", "=", "RO"), ("code", "=", "CJ")], limit=1
        )
        cls.zone = cls.env["l10n.ro.retail.zone"].create(
            {
                "name": "Zona Vest",
                "manager_id": cls.zone_manager.id,
                "pricelist_id": cls.zone_pricelist.id,
                "state_ids": [(6, 0, (cls.state_tm | cls.state_ar).ids)],
                "min_markup": 50.0,
            }
        )
        cls.warehouse_mag1.partner_id = cls.env["res.partner"].create(
            {"name": "Magazin 1 Timisoara", "state_id": cls.state_tm.id}
        )
        # 1500 net + 19% VAT: exactly a 50% markup over a cost of 1000.
        cls.product = cls.env["product.product"].create(
            {
                "name": "Whisky",
                "is_storable": True,
                "categ_id": cls.category_marfa_avg.id,
                "list_price": 1785.0,
                "standard_price": 1000.0,
                "taxes_id": [(6, 0, cls.tax_19.ids)],
            }
        )
        cls.Rule = cls.env["l10n.ro.retail.markup.rule"]

    def _receipt(self, qty, price_unit):
        po = self.env["purchase.order"].create(
            {
                "partner_id": self.supplier_1.id,
                "picking_type_id": self.warehouse_mag1.in_type_id.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_qty": qty,
                            "price_unit": price_unit,
                        },
                    )
                ],
            }
        )
        po.button_confirm()
        picking = po.picking_ids
        picking.move_ids._set_quantity_done(qty)
        picking.move_ids.picked = True
        return picking

    def test_zone_from_county(self):
        self.assertEqual(self.warehouse_mag1.l10n_ro_retail_zone_id, self.zone)
        self.assertFalse(self.warehouse_mag2.l10n_ro_retail_zone_id)
        self.warehouse_mag1.partner_id.state_id = self.state_cj
        self.assertFalse(self.warehouse_mag1.l10n_ro_retail_zone_id)
        self.zone.state_ids = [(4, self.state_cj.id)]
        self.assertEqual(self.warehouse_mag1.l10n_ro_retail_zone_id, self.zone)
        # A county belongs to one zone: giving it to another zone moves it.
        north = self.env["l10n.ro.retail.zone"].create(
            {"name": "Zona Nord", "state_ids": [(4, self.state_cj.id)]}
        )
        self.assertEqual(self.state_cj.l10n_ro_retail_zone_id, north)
        self.assertNotIn(self.state_cj, self.zone.state_ids)
        self.assertEqual(self.warehouse_mag1.l10n_ro_retail_zone_id, north)

    def test_precedence(self):
        """Most restrictive rule wins; ties: product, category, supplier,
        zone."""
        parent = self.env["product.category"].create({"name": "Spirits"})
        child = self.env["product.category"].create(
            {"name": "Whisky", "parent_id": parent.id}
        )
        product = self.env["product.product"].create(
            {"name": "Blend", "is_storable": True, "categ_id": child.id}
        )
        supplier = self.supplier_1

        def find():
            return self.Rule._l10n_ro_find(product, partner=supplier, zone=self.zone)

        zone_rule = self.zone.rule_ids
        self.assertEqual(find(), zone_rule)
        supplier_rule = self.Rule.create({"partner_id": supplier.id, "min_markup": 40})
        self.assertEqual(find(), supplier_rule)
        parent_rule = self.Rule.create({"categ_id": parent.id, "min_markup": 30})
        self.assertEqual(find(), parent_rule)
        child_rule = self.Rule.create({"categ_id": child.id, "min_markup": 25})
        self.assertEqual(find(), child_rule)
        product_rule = self.Rule.create({"product_id": product.id, "min_markup": 20})
        self.assertEqual(find(), product_rule)
        # Two criteria beat one: zone + category over the product alone.
        zone_categ_rule = self.Rule.create(
            {"zone_id": self.zone.id, "categ_id": parent.id, "min_markup": 35}
        )
        self.assertEqual(find(), zone_categ_rule)
        # Same count: product before category.
        zone_product_rule = self.Rule.create(
            {"zone_id": self.zone.id, "product_id": product.id, "min_markup": 10}
        )
        self.assertEqual(find(), zone_product_rule)
        # A criterion that does not match excludes the rule.
        other_supplier = self.env["res.partner"].create({"name": "Other"})
        self.Rule.create(
            {
                "zone_id": self.zone.id,
                "product_id": product.id,
                "partner_id": other_supplier.id,
                "min_markup": 5,
            }
        )
        self.assertEqual(find(), zone_product_rule)
        other_zone = self.env["l10n.ro.retail.zone"].create({"name": "Other"})
        self.Rule.create(
            {
                "zone_id": other_zone.id,
                "product_id": product.id,
                "categ_id": child.id,
                "min_markup": 5,
            }
        )
        self.assertEqual(find(), zone_product_rule)
        (zone_product_rule | zone_categ_rule | product_rule).unlink()
        self.assertEqual(find(), child_rule)
        child_rule.unlink()
        self.assertEqual(find(), parent_rule)
        parent_rule.unlink()
        self.assertEqual(find(), supplier_rule)
        supplier_rule.unlink()
        self.assertEqual(find(), zone_rule)

    def test_cheaper_purchase_not_blocked(self):
        """Stock bought at 1000 with 50% needs 1500 (+VAT); a new purchase at
        800 would only need 1200, so the shelf price stays and the receipts
        go through."""
        for price in (1000, 800):
            picking = self._receipt(5, price)
            picking.button_validate()
            self.assertEqual(picking.state, "done")
        self.assertFalse(
            self.env["l10n.ro.retail.price.change"].search(
                [("l10n_ro_picking_id", "!=", False)]
            )
        )

    def _zone_items(self):
        return self.zone_pricelist.item_ids.filtered(
            lambda i: i.product_id == self.product
        )

    def test_dearer_purchase_posts_zone_price_change(self):
        """A purchase at 1100 needs 1650 + VAT = 1963.50 > 1785: validating
        the receipt posts a price change for every shop of the zone holding
        the product (the receiving one always); the price lands once, on the
        zone pricelist, and the receipt goes through."""
        # MAG2 is in the zone too and holds the product.
        self.warehouse_mag2.partner_id = self.env["res.partner"].create(
            {"name": "Magazin 2 Arad", "state_id": self.state_ar.id}
        )
        self.assertEqual(self.warehouse_mag2.l10n_ro_retail_zone_id, self.zone)
        self.pricelist_mag2.item_ids.with_context(skip_retail_price_change=True).write(
            {"base": "pricelist", "base_pricelist_id": self.zone_pricelist.id}
        )
        self._set_initial_stock(self.loc_mag2, self.product, 3)

        self._receipt(5, 1000).button_validate()
        picking = self._receipt(5, 1100)
        check = picking.l10n_ro_retail_price_check()[picking.id]
        self.assertTrue(check["price_change"])
        picking.button_validate()
        self.assertEqual(picking.state, "done")

        docs = picking.l10n_ro_price_change_ids
        self.assertEqual(docs.warehouse_id, self.warehouse_mag1 | self.warehouse_mag2)
        self.assertEqual(set(docs.mapped("state")), {"done"})
        self.assertEqual(docs.pricelist_id, self.zone_pricelist)
        self.assertEqual(docs.l10n_ro_retail_zone_id, self.zone)
        self.assertEqual(docs.l10n_ro_zone_manager_id, self.zone_manager)
        self.assertEqual(picking.l10n_ro_price_change_count, 2)
        doc1 = docs.filtered(lambda d: d.warehouse_id == self.warehouse_mag1)
        doc2 = docs - doc1
        line = doc1.line_ids
        self.assertEqual(line.quantity, 5)
        self.assertAlmostEqual(line.l10n_ro_required_price, 1963.5)
        self.assertAlmostEqual(line.new_price_with_vat, 1963.5)
        self.assertTrue(doc2.account_move_id, "MAG2 stock must be revalued")

        self.assertEqual(len(self._zone_items()), 1)
        self.assertEqual(self._zone_items().fixed_price, 1963.5)
        for pricelist in (self.pricelist_mag1, self.pricelist_mag2):
            self.assertAlmostEqual(
                pricelist._get_product_price(self.product, 1.0), 1963.5
            )
            self.assertFalse(
                pricelist.item_ids.filtered(lambda i: i.product_id == self.product)
            )
        # The received goods entered at the new shelf price.
        self.assertFalse(
            picking.l10n_ro_retail_price_check()[picking.id]["price_change"]
        )

    def test_first_receipt_without_stock(self):
        """A shop holding none of the product yet still gets a document
        (with nothing to revalue) raising the zone price; the check is
        readable by a plain inventory user."""
        picking = self._receipt(5, 1100)
        cashier = new_test_user(
            self.env, login="cashier", groups="stock.group_stock_user,base.group_user"
        )
        self.assertTrue(
            picking.with_user(cashier).l10n_ro_retail_price_check()[picking.id][
                "price_change"
            ]
        )
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        doc = picking.l10n_ro_price_change_ids
        self.assertEqual(doc.warehouse_id, self.warehouse_mag1)
        self.assertEqual(doc.state, "done")
        self.assertEqual(doc.line_ids.quantity, 0)
        self.assertFalse(doc.account_move_id)
        self.assertAlmostEqual(
            self.zone_pricelist._get_product_price(self.product, 1.0), 1963.5
        )

    def test_refused_post_stops_receipt(self):
        """When posting the price change is refused (an approval rule, say),
        the receipt is not validated; once it may post, validating again
        reuses the draft and goes through."""
        picking = self._receipt(5, 1100)
        PriceChange = type(self.env["l10n.ro.retail.price.change"])
        origin = PriceChange.action_post

        def refuse(records):
            raise UserError(self.env._("Approval needed"))

        PriceChange.action_post = refuse
        try:
            with self.assertRaisesRegex(UserError, "Approval needed"):
                picking.button_validate()
        finally:
            PriceChange.action_post = origin
        self.assertNotEqual(picking.state, "done")
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(len(picking.l10n_ro_price_change_ids), 1)

    def _sequence(self):
        return self.env["ir.sequence"].search(
            [
                ("code", "=", "l10n.ro.retail.price.change"),
                ("company_id", "=", self.env.company.id),
            ],
            limit=1,
        )

    def test_numbering_without_gaps(self):
        """The series is gapless, the drafts raised by a receipt carry no
        number, and a refusal on one shop's document does not leave the
        other one holding a number: the numbers are taken once all are
        posted, consecutively."""
        sequence = self._sequence()
        self.assertEqual(sequence.implementation, "no_gap")
        self.warehouse_mag2.partner_id = self.env["res.partner"].create(
            {"name": "Magazin 2 Arad", "state_id": self.state_ar.id}
        )
        self._set_initial_stock(self.loc_mag2, self.product, 3)
        picking = self._receipt(5, 1100)
        next_before = sequence.number_next_actual

        PriceChange = type(self.env["l10n.ro.retail.price.change"])
        origin = PriceChange._post_one
        mag2 = self.warehouse_mag2

        def refuse_mag2(doc):
            if doc.warehouse_id == mag2:
                raise UserError(self.env._("Approval needed"))
            return origin(doc)

        PriceChange._post_one = refuse_mag2
        try:
            # Not assertRaises: its savepoint would hide what was written.
            picking.button_validate()
            self.fail("The validation should have been refused")
        except UserError as error:
            self.assertIn("Approval needed", str(error))
        finally:
            PriceChange._post_one = origin
        docs = picking.l10n_ro_price_change_ids
        self.assertEqual(len(docs), 2)
        self.assertTrue(all(d.l10n_ro_number_at_post for d in docs))
        self.assertTrue(all(d.name.startswith("Draft") for d in docs))
        sequence.invalidate_recordset()
        self.assertEqual(sequence.number_next_actual, next_before)

        # In production the refusal rolls all of it back; what matters here
        # is that nothing of the series was taken before it.

    def test_numbered_when_posted(self):
        """A receipt's documents are numbered from the series once posted,
        consecutively."""
        sequence = self._sequence()
        self.warehouse_mag2.partner_id = self.env["res.partner"].create(
            {"name": "Magazin 2 Arad", "state_id": self.state_ar.id}
        )
        self._set_initial_stock(self.loc_mag2, self.product, 3)
        picking = self._receipt(5, 1100)
        next_before = sequence.number_next_actual
        picking.button_validate()
        docs = picking.l10n_ro_price_change_ids
        self.assertEqual(len(docs), 2)
        self.assertFalse(any(d.l10n_ro_number_at_post for d in docs))
        sequence.invalidate_recordset()
        self.assertEqual(sequence.number_next_actual, next_before + 2)
        expected = {
            sequence.get_next_char(next_before),
            sequence.get_next_char(next_before + 1),
        }
        self.assertEqual(set(docs.mapped("name")), expected)

    def test_older_dearer_stock_drives_price(self):
        """Old stock at 1100 already in the zone, new purchase at 800: the
        required price follows the old stock, not the new cost."""
        self.zone.min_markup = 0.0
        self._receipt(5, 1100).button_validate()
        self.zone.min_markup = 50.0
        picking = self._receipt(5, 800)
        picking.button_validate()
        line = picking.l10n_ro_price_change_ids.line_ids
        self.assertAlmostEqual(line.l10n_ro_required_price, 1963.5)
