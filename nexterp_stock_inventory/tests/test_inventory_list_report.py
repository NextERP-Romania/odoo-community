# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).
"""The inventory list printed from the stocktaking document: book and counted
quantities, their values and the differences, location by location."""

from odoo.tests import tagged

from odoo.addons.stock_account.tests.common import TestStockValuationCommon

REPORT = "nexterp_stock_inventory.action_report_stock_inventory_list"


@tagged("post_install", "-at_install")
class TestInventoryListReport(TestStockValuationCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        category = cls.env["product.category"].create(
            {
                "name": "Marfa la pret standard",
                "property_cost_method": "standard",
                "property_valuation": "real_time",
            }
        )
        cls.product1, cls.product2 = cls.env["product.product"].create(
            [
                {
                    "name": "Produs 1",
                    "is_storable": True,
                    "categ_id": category.id,
                    "standard_price": 10.0,
                },
                {
                    "name": "Produs 2",
                    "is_storable": True,
                    "categ_id": category.id,
                    "standard_price": 5.0,
                },
            ]
        )

    def _line_for(self, inventory, product):
        return inventory.inventory_line_ids.filtered(
            lambda line: line.product_id == product
        )

    def _counted(self):
        Quant = self.env["stock.quant"]
        Quant._update_available_quantity(self.product1, self.stock_location, 10)
        Quant._update_available_quantity(self.product2, self.stock_location, 4)
        inventory = self.env["l10n.ro.stock.inventory"].create(
            {"accounting_date": "2026-03-31"}
        )
        inventory.action_generate_inventory_lines()
        self._line_for(inventory, self.product1).inventory_quantity = 8
        self._line_for(inventory, self.product2).inventory_quantity = 6
        return inventory

    def test_the_report_is_printed_from_the_document(self):
        report = self.env.ref(REPORT)
        self.assertEqual(report.binding_model_id.model, "l10n.ro.stock.inventory")
        html = (
            self.env["ir.actions.report"]
            ._render_qweb_html(REPORT, self._counted().ids)[0]
            .decode()
        )
        self.assertIn("Produs 1", html)
        self.assertIn("Produs 2", html)
        self.assertIn(self.stock_location.complete_name, html)

    def test_a_draft_estimates_the_inventory_value(self):
        inventory = self._counted()
        line = self._line_for(inventory, self.product1)
        self.assertEqual(inventory._report_inventory_value(line), 80.0)

    def test_a_validated_inventory_prints_the_booked_value(self):
        inventory = self._counted()
        inventory.action_validate_inventory()
        line = self._line_for(inventory, self.product2)
        self.assertEqual(inventory._report_inventory_value(line), line.inventory_value)
        self.assertEqual(line.inventory_value, 30.0)
