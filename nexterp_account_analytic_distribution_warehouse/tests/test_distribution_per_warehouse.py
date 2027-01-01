# Copyright 2027 NextERP Romania SRL
# License OPL-1.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).
"""Analytic distribution models pinned to one warehouse.

Inventory valuation entries of every warehouse go to the same stock journal:
only the stock move tells which warehouse the goods left. A model pinned to a
warehouse must apply to the entries of that warehouse and nowhere else.
"""

from odoo.tests import tagged

from odoo.addons.stock_account.tests.common import TestStockValuationCommon


@tagged("post_install", "-at_install")
class TestDistributionPerWarehouse(TestStockValuationCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["account.analytic.distribution.model"]
        cls.loss_account = cls.env["account.account"].create(
            {
                "name": "Inventory losses",
                "code": "658100",
                "account_type": "expense",
            }
        )
        cls.env["stock.location"].search(
            [("usage", "=", "inventory"), ("company_id", "=", cls.company.id)]
        ).valuation_account_id = cls.loss_account
        cls.other_warehouse = cls.env["stock.warehouse"].create(
            {"name": "Other Warehouse", "code": "OWH", "company_id": cls.company.id}
        )
        cls.plan = cls.env["account.analytic.plan"].create({"name": "Stores"})
        cls.store_a, cls.store_b = cls.env["account.analytic.account"].create(
            [
                {"name": "Store A", "plan_id": cls.plan.id},
                {"name": "Store B", "plan_id": cls.plan.id},
            ]
        )

    def _model(self, account, warehouse=None, **vals):
        return self.Model.create(
            {
                "warehouse_id": warehouse.id if warehouse else False,
                "analytic_distribution": {str(account.id): 100.0},
                **vals,
            }
        )

    def _write_off(self, warehouse):
        """Take goods out of a warehouse as an inventory loss: the entry
        lands in the common stock journal."""
        stock = warehouse.lot_stock_id
        self._make_in_move(
            self.product_fifo_auto, 5, unit_cost=10, location_dest_id=stock.id
        )
        move = self._make_out_move(
            self.product_fifo_auto,
            2,
            location_id=stock.id,
            location_dest_id=self.inventory_location.id,
        )
        entry = move.account_move_id
        self.assertEqual(entry.state, "posted")
        return entry

    def _loss_line(self, entry):
        return entry.line_ids.filtered(
            lambda line: line.account_id == self.loss_account
        )

    def test_a_pinned_model_applies_to_its_own_warehouse(self):
        self._model(self.store_a, self.warehouse)
        entry = self._write_off(self.warehouse)
        self.assertEqual(
            self._loss_line(entry).analytic_distribution, {str(self.store_a.id): 100.0}
        )

    def test_a_pinned_model_stays_out_of_the_other_warehouses(self):
        self._model(self.store_a, self.warehouse)
        entry = self._write_off(self.other_warehouse)
        self.assertFalse(entry.line_ids.filtered("analytic_distribution"))

    def test_each_warehouse_gets_its_own_account(self):
        self._model(self.store_a, self.warehouse)
        self._model(self.store_b, self.other_warehouse)
        self.assertEqual(
            self._loss_line(
                self._write_off(self.other_warehouse)
            ).analytic_distribution,
            {str(self.store_b.id): 100.0},
        )

    def test_the_account_prefix_keeps_it_off_the_stock_line(self):
        self._model(self.store_a, self.warehouse, account_prefix="658")
        entry = self._write_off(self.warehouse)
        self.assertEqual(
            self._loss_line(entry).analytic_distribution, {str(self.store_a.id): 100.0}
        )
        self.assertFalse(
            (entry.line_ids - self._loss_line(entry)).filtered("analytic_distribution")
        )

    def test_a_model_with_no_warehouse_still_applies_everywhere(self):
        """Pinning is opt-in; the models already in use must not change
        behaviour."""
        self._model(self.store_b, account_prefix="658")
        entry = self._write_off(self.other_warehouse)
        self.assertEqual(
            self._loss_line(entry).analytic_distribution, {str(self.store_b.id): 100.0}
        )

    def test_a_pinned_model_stays_out_of_entries_with_no_stock_move(self):
        self._model(self.store_a, self.warehouse)
        entry = self.env["account.move"].create(
            {
                "move_type": "entry",
                "line_ids": [
                    (0, 0, {"account_id": self.loss_account.id, "debit": 10.0}),
                    (0, 0, {"account_id": self.account_payable.id, "credit": 10.0}),
                ],
            }
        )
        entry.action_post()
        self.assertFalse(entry.line_ids.filtered("analytic_distribution"))

    def test_posting_again_keeps_a_distribution_changed_by_hand(self):
        self._model(self.store_a, self.warehouse)
        entry = self._write_off(self.warehouse)
        entry.button_draft()
        self._loss_line(entry).analytic_distribution = {str(self.store_b.id): 100.0}
        entry.action_post()
        self.assertEqual(
            self._loss_line(entry).analytic_distribution, {str(self.store_b.id): 100.0}
        )

    def test_the_warehouse_is_part_of_what_is_searched_on(self):
        """Without it in the defaults, a pinned model would match any line."""
        self.assertIn("warehouse_id", self.Model._get_default_search_domain_vals())
