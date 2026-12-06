# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestInventoryReportingMenu(TransactionCase):
    def test_adjustments_history_under_inventory_section(self):
        root = self.env.ref("nexterp_stock_inventory.menu_inventory_report_root")
        self.assertEqual(root.parent_id, self.env.ref("stock.menu_warehouse_report"))
        self.assertFalse(root.action)
        history = self.env.ref(
            "nexterp_stock_inventory.menu_action_stock_inventory_line_history_tree"
        )
        self.assertEqual(history.parent_id, root)

    def test_inventory_section_translated(self):
        self.env["res.lang"]._activate_lang("ro_RO")
        self.env["ir.module.module"]._load_module_terms(
            ["nexterp_stock_inventory"], ["ro_RO"], overwrite=True
        )
        root = self.env.ref("nexterp_stock_inventory.menu_inventory_report_root")
        self.assertEqual(root.with_context(lang="ro_RO").name, "Inventar")
