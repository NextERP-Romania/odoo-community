# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).
"""Bills received from the SPV are not imported twice, also when the bill
already in Odoo came from an older version (index set, no e-Factura document).
"""

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestBillDedup(TransactionCase):
    def _message(self, index, vat="RO1234567", amount=119.0):
        return {
            "id": "9000" + index,
            "id_solicitare": index,
            "answer": {
                "invoice": {
                    "seller_vat": vat,
                    "amount_total": amount,
                    "date": "2026-12-01",
                }
            },
        }

    def test_migrated_bill_with_index_is_not_imported_again(self):
        Move = self.env["account.move"]
        partner = self.env["res.partner"].create(
            {"name": "Supplier", "is_company": True, "vat": "RO1234567"}
        )
        bill = Move.create({"move_type": "in_invoice", "partner_id": partner.id})
        bill.l10n_ro_edi_index = "5001"
        self.assertFalse(bill.l10n_ro_edi_state)
        before = Move.search_count([("move_type", "=", "in_invoice")])
        Move._l10n_ro_edi_process_bill_messages([self._message("5001")])
        self.assertEqual(Move.search_count([("move_type", "=", "in_invoice")]), before)

    def test_vat_compared_without_ro_prefix(self):
        Move = self.env["account.move"]
        self.assertEqual(Move._l10n_ro_edi_normalize_vat(" ro 1234567"), "1234567")
        self.assertEqual(Move._l10n_ro_edi_normalize_vat(False), "")
        self.assertEqual(
            Move._l10n_ro_edi_vat_variants("1234567"), ["1234567", "RO1234567"]
        )
