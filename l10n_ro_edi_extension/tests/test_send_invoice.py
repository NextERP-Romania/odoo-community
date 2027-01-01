# Copyright (C) 2027 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).
"""Sending an e-Factura keeps the uploaded XML on the EDI document.

The upload reaches ANAF before the document is created: if the create fails,
the invoice is in the SPV while Odoo rolls back its index.
"""

from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase

XML = b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>'


@tagged("post_install", "-at_install")
class TestSendInvoice(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        partner = cls.env["res.partner"].create({"name": "Customer"})
        cls.invoice = cls.env["account.move"].create(
            {"move_type": "out_invoice", "partner_id": partner.id}
        )

    def _send(self, upload_result):
        Move = type(self.invoice)
        with (
            patch.object(Move, "_l10n_ro_edi_get_pre_send_errors", return_value=[]),
            patch.object(Move, "_l10n_ro_edi_upload", return_value=upload_result),
        ):
            return self.invoice._l10n_ro_edi_send_invoice(XML)

    def test_the_sent_xml_is_stored_on_the_document(self):
        errors = self._send({"key_loading": "5036467404"})
        self.assertFalse(errors)
        document = self.invoice.l10n_ro_edi_document_ids
        self.assertEqual(document.state, "invoice_sent")
        self.assertEqual(document.attachment.content, XML)
        self.assertEqual(self.invoice.l10n_ro_edi_index, "5036467404")

    def test_no_index_leaves_the_invoice_not_indexed(self):
        self._send({"key_loading": False})
        self.assertEqual(self.invoice.l10n_ro_edi_document_ids.state, "invoice_sent")
        self.assertEqual(self.invoice.l10n_ro_edi_state, "invoice_not_indexed")
