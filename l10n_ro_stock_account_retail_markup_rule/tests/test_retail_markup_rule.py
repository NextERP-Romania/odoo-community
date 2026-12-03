# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo.exceptions import AccessError, UserError, ValidationError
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
        cls.cashier = new_test_user(
            cls.env,
            login="cashier",
            groups="stock.group_stock_user,base.group_user",
        )
        cls.other_user = new_test_user(
            cls.env,
            login="other_stock_user",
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
        cls.Request = cls.env["l10n.ro.retail.price.request"]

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

    def _validate_blocked(self, picking):
        """Validate expecting the refusal. Not ``assertRaises``: its savepoint
        would also roll back the request the refusal sends."""
        try:
            picking.button_validate()
        except UserError as error:
            return str(error)
        self.fail("The receipt should have been blocked")

    def test_zone_from_county(self):
        self.assertEqual(self.warehouse_mag1.l10n_ro_retail_zone_id, self.zone)
        self.assertFalse(self.warehouse_mag2.l10n_ro_retail_zone_id)
        self.warehouse_mag1.partner_id.state_id = self.state_cj
        self.assertFalse(self.warehouse_mag1.l10n_ro_retail_zone_id)
        self.zone.state_ids = [(4, self.state_cj.id)]
        self.assertEqual(self.warehouse_mag1.l10n_ro_retail_zone_id, self.zone)
        with self.assertRaises(ValidationError):
            self.env["l10n.ro.retail.zone"].create(
                {"name": "Zona Nord", "state_ids": [(6, 0, self.state_cj.ids)]}
            )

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
        self.assertFalse(self.Request.search([]))

    def _block_dearer_receipt(self):
        self._receipt(5, 1000).button_validate()
        picking = self._receipt(5, 1100)
        check = picking.l10n_ro_retail_price_check()[picking.id]
        self.assertTrue(check["blocked"])
        self.assertFalse(check["request_id"])
        message = self._validate_blocked(picking.with_user(self.cashier))
        request = picking.l10n_ro_price_request_ids
        self.assertEqual(len(request), 1)
        self.assertIn(request.name, message)
        self.assertEqual(request.state, "draft")
        self.assertNotEqual(picking.state, "done")
        return picking, request

    def test_dearer_purchase_blocked_until_applied(self):
        """A purchase at 1100 needs 1650 + VAT = 1963.50 > 1785: blocked, the
        request goes to the zone manager; once he applies it the zone
        pricelist and the shop's draft price change carry the new price, and
        the receipt goes through."""
        picking, request = self._block_dearer_receipt()
        line = request.line_ids
        self.assertEqual(line.product_id, self.product)
        self.assertAlmostEqual(line.current_price, 1785.0)
        self.assertAlmostEqual(line.new_cost, 1100.0)
        self.assertAlmostEqual(line.min_markup, 50.0)
        self.assertAlmostEqual(line.proposed_price, 1963.5)
        self.assertEqual(picking.l10n_ro_price_request_count, 1)
        self.assertEqual(request.manager_id, self.zone_manager)
        self.assertEqual(request.activity_ids.user_id, self.zone_manager)

        # Validating again reuses the pending request.
        self._validate_blocked(picking.with_user(self.cashier))
        self.assertEqual(picking.l10n_ro_price_request_ids, request)
        check = picking.l10n_ro_retail_price_check()[picking.id]
        self.assertEqual(check["request_name"], request.name)

        with self.assertRaises(AccessError):
            request.with_user(self.other_user).action_apply()
        line.approved_price = 1900.0
        with self.assertRaises(UserError):
            request.with_user(self.zone_manager).action_apply()
        line.approved_price = 1963.5
        request.with_user(self.zone_manager).action_apply()
        self.assertEqual(request.state, "applied")
        self.assertFalse(request.activity_ids)

        item = self.zone_pricelist.item_ids.filtered(
            lambda i: i.product_id == self.product
        )
        self.assertEqual(item.fixed_price, 1963.5)
        self.assertAlmostEqual(
            self.pricelist_mag1._get_product_price(self.product, 1.0), 1963.5
        )
        document = self.env["l10n.ro.retail.price.change"].search(
            [
                ("warehouse_id", "=", self.warehouse_mag1.id),
                ("state", "=", "draft"),
            ]
        )
        self.assertTrue(document, "A draft price change document is expected")
        pv_line = document.line_ids.filtered(lambda ln: ln.product_id == self.product)
        self.assertAlmostEqual(pv_line.new_price_with_vat, 1963.5)

        self.assertFalse(picking.l10n_ro_retail_price_check()[picking.id]["blocked"])
        # The valuation entries need accounting rights the test cashier does
        # not have: the final validation is done by the default user.
        picking.button_validate()
        self.assertEqual(picking.state, "done")

    def test_stock_manager_applies_on_validation(self):
        """An inventory administrator validating the receipt applies the
        request on the spot and the receipt goes through."""
        self._receipt(5, 1000).button_validate()
        picking = self._receipt(5, 1100)
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(picking.l10n_ro_price_request_ids.state, "applied")
        self.assertAlmostEqual(
            self.zone_pricelist._get_product_price(self.product, 1.0), 1963.5
        )

    def test_older_dearer_stock_drives_price(self):
        """Old stock at 1100 already in the zone, new purchase at 800: the
        required price follows the old stock, not the new cost."""
        self.zone.min_markup = 0.0
        self._receipt(5, 1100).button_validate()
        self.zone.min_markup = 50.0
        picking = self._receipt(5, 800)
        self._validate_blocked(picking.with_user(self.cashier))
        line = picking.l10n_ro_price_request_ids.line_ids
        self.assertAlmostEqual(line.new_cost, 800.0)
        self.assertAlmostEqual(line.max_cost, 1100.0)
        self.assertAlmostEqual(line.proposed_price, 1963.5)
