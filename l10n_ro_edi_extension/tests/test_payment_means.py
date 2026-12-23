# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/20.0/legal/licenses/licenses.html#).
"""Every company bank account marked "Print in Report" is sent in the
e-Factura XML as its own PaymentMeans, the invoice's own account first."""

from lxml import etree

from odoo.tests import tagged

from odoo.addons.l10n_ro_edi.tests.common import TestROEdiCommon

NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}

IBAN_BANK = "RO16BTRLRONCRT0123456701"
IBAN_TREASURY = "RO75TREZ0615069XXX001573"
IBAN_OTHER = "RO21INGB0000999901234567"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestPaymentMeans(TestROEdiCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.has_print_report = (
            "l10n_ro_print_report" in cls.env["res.partner.bank"]._fields
        )
        company_partner = cls.company_data["company"].partner_id
        cls.bank, cls.treasury, cls.other = cls.env["res.partner.bank"].create(
            [
                {
                    "partner_id": company_partner.id,
                    "account_number": acc_number,
                    "allow_out_payment": True,
                }
                for acc_number in (IBAN_BANK, IBAN_TREASURY, IBAN_OTHER)
            ]
        )

    def setUp(self):
        super().setUp()
        if not self.has_print_report:
            self.skipTest("l10n_ro_config (l10n_ro_print_report) is not installed")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _mark_printed(self, *banks):
        for bank in self.bank | self.treasury | self.other:
            bank.l10n_ro_print_report = bank in banks

    def _payment_means(self, move):
        xml, _errors = self.env["account.edi.xml.ubl_ro"]._export_invoice(move)
        tree = etree.fromstring(xml)
        return [
            {
                "code": node.findtext("cbc:PaymentMeansCode", namespaces=NS),
                "payment_id": node.findtext("cbc:PaymentID", namespaces=NS),
                "account": node.findtext(
                    "cac:PayeeFinancialAccount/cbc:ID", namespaces=NS
                ),
            }
            for node in tree.xpath("//cac:PaymentMeans", namespaces=NS)
        ]

    # ------------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------------
    def test_all_printed_accounts_are_sent_invoice_account_first(self):
        self._mark_printed(self.bank, self.treasury)
        invoice = self.create_invoice(partner_bank_id=self.treasury.id)
        means = self._payment_means(invoice)
        self.assertEqual([m["account"] for m in means], [IBAN_TREASURY, IBAN_BANK])
        reference = invoice.payment_reference or invoice.name
        for m in means:
            self.assertEqual(m["code"], "42")
            self.assertEqual(m["payment_id"], reference)

    def test_invoice_account_is_kept_even_if_not_printed(self):
        self._mark_printed(self.bank, self.treasury)
        invoice = self.create_invoice(partner_bank_id=self.other.id)
        self.assertEqual(
            [m["account"] for m in self._payment_means(invoice)],
            [IBAN_OTHER, IBAN_BANK, IBAN_TREASURY],
        )

    def test_no_printed_account_keeps_standard_payment_means(self):
        self._mark_printed()
        invoice = self.create_invoice(partner_bank_id=self.bank.id)
        means = self._payment_means(invoice)
        self.assertEqual(len(means), 1)
        self.assertEqual(means[0]["code"], "30")
        self.assertEqual(means[0]["account"], IBAN_BANK)

    def test_credit_note_keeps_standard_payment_means(self):
        self._mark_printed(self.bank, self.treasury)
        refund = self.create_invoice(
            move_type="out_refund", partner_bank_id=self.bank.id
        )
        self.assertEqual(len(self._payment_means(refund)), 1)
