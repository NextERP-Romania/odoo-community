# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).
"""A bill received in the SPV comes into Odoo once: not twice from one
answer, not again once imported, not from two synchronizations at the same
time, and not when it was issued before the bills are kept in Odoo."""

from datetime import date
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.l10n_ro_edi_extension.models import account_move as move_module


def _message(key, index, invoice_date=date(2026, 12, 10)):
    return {
        "data_creare": "202612101200",
        "cif": "8001011234567",
        "id_solicitare": index,
        "detalii": "",
        "tip": "FACTURA PRIMITA",
        "id": key,
        "answer": {
            "signature": {
                "key_signature": "sig",
                "key_certificate": "cert",
                "attachment_raw": b"<signature/>",
            },
            "invoice": {
                "name": f"F{index}",
                "amount_total": "121.0",
                "seller_vat": "8001011234567",
                "date": invoice_date,
                "attachment_raw": b"<Invoice/>",
            },
        },
    }


@tagged("post_install", "-at_install")
class TestBillsOnce(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("ro")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.l10n_ro_edi_anaf_imported_inv_journal_id = cls.company_data[
            "default_journal_purchase"
        ]

    def _bills(self):
        return self.env["account.move"].search(
            [
                ("company_id", "=", self.company.id),
                ("move_type", "in", self.env["account.move"].get_purchase_types()),
                ("l10n_ro_edi_index", "!=", False),
            ]
        )

    def _process(self, messages):
        Move = type(self.env["account.move"])
        with (
            patch.object(
                move_module,
                "_request_ciusro_xml_to_pdf",
                return_value={"error": "no PDF in tests"},
            ),
            patch.object(Move, "_extend_with_attachments", lambda self, *a, **k: None),
        ):
            self.env["account.move"]._l10n_ro_edi_process_bill_messages(messages)

    def test_the_same_message_twice_in_one_answer_makes_one_bill(self):
        self._process([_message("900", "500"), _message("900", "500")])
        self.assertEqual(len(self._bills()), 1)

    def test_an_imported_bill_is_not_imported_again(self):
        self._process([_message("901", "501")])
        bill = self._bills()
        self.assertEqual(len(bill), 1)
        # its SPV state no longer validated: still the same bill
        bill.l10n_ro_edi_document_ids.sudo().unlink()
        self._process([_message("901", "501")])
        self.assertEqual(self._bills(), bill)

    def test_a_downloaded_message_is_not_imported_again(self):
        self._process([_message("902", "502")])
        # the user took the index off the bill: the message is known anyway
        self._bills().l10n_ro_edi_index = False
        self._process([_message("902", "502")])
        self.assertFalse(self._bills())

    def test_bills_issued_before_the_start_date_are_left_out(self):
        self.company.l10n_ro_edi_bills_from = date(2027, 1, 1)
        self._process(
            [
                _message("903", "503", date(2026, 12, 31)),
                _message("904", "504", date(2027, 1, 2)),
            ]
        )
        self.assertEqual(self._bills().mapped("l10n_ro_edi_index"), ["504"])

    def test_a_second_synchronization_of_the_company_is_refused(self):
        with self.env.registry.cursor() as other:
            other.execute(
                "SELECT pg_try_advisory_xact_lock(%s, %s)",
                (move_module.SPV_SYNC_LOCK, self.company.id),
            )
            self.assertTrue(other.fetchone()[0])
            with self.assertRaises(UserError):
                self.env["account.move"]._l10n_ro_edi_lock_synchronization()
        # once the other one is over, the company synchronizes again
        self.env["account.move"]._l10n_ro_edi_lock_synchronization()
