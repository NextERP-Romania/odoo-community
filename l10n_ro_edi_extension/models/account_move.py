import base64
import logging
from datetime import timedelta

import requests
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.l10n_ro_edi.models.utils import (
    _request_ciusro_download_answer,
    _request_ciusro_fetch_status,
)

from .utils import (
    _request_ciusro_synchronize_invoices,
    _request_ciusro_upload,
    _request_ciusro_xml_to_pdf,
)

_logger = logging.getLogger(__name__)

HOLDING_DAYS = 3  # Arbitrary
# first key of the advisory lock taken while a company synchronizes with the
# SPV ("roef"); the second key is the company
SPV_SYNC_LOCK = 0x726F6566


class AccountMove(models.Model):
    _inherit = "account.move"

    def _l10n_ro_edi_check_not_in_spv(self):
        """An invoice sent to (or validated by) the SPV cannot go back to
        draft nor be cancelled: it must be corrected with a credit note.
        Core only hides the reset button; this guards the action itself."""
        for move in self:
            if move.move_type in (
                "out_invoice",
                "out_refund",
            ) and move.l10n_ro_edi_state in ("invoice_sent", "invoice_validated"):
                raise UserError(
                    self.env._(
                        "The invoice %(name)s was sent to the SPV (e-Factura)"
                        " and can no longer be reset to draft or cancelled."
                        " Issue a credit note instead.",
                        name=move.display_name,
                    )
                )

    def button_draft(self):
        self._l10n_ro_edi_check_not_in_spv()
        return super().button_draft()

    def button_cancel(self):
        self._l10n_ro_edi_check_not_in_spv()
        return super().button_cancel()

    @api.model
    def _l10n_ro_edi_lock_synchronization(self):
        """Take the company's SPV synchronization for this transaction.

        A synchronization downloads every message before it writes anything
        and commits only at the end, so a second one started meanwhile (the
        button clicked again, or the cron) cannot see the bills of the first
        and imports them a second time."""
        self.env.cr.execute(
            "SELECT pg_try_advisory_xact_lock(%s, %s)",
            (SPV_SYNC_LOCK, self.env.company.id),
        )
        if not self.env.cr.fetchone()[0]:
            raise UserError(
                self.env._(
                    "A synchronization with the SPV is already running for"
                    " %(company)s. Try again when it is over.",
                    company=self.env.company.display_name,
                )
            )

    @api.model
    def _l10n_ro_edi_fetch_invoices(self):
        """Synchronize bills/invoices from SPV"""
        self._l10n_ro_edi_lock_synchronization()
        nb_days = self.env.company.l10n_ro_download_einvoices_days or 1
        _logger.info(
            "Starting synchronization of sent invoices with SPV for the last %s days",
            nb_days,
        )
        result = _request_ciusro_synchronize_invoices(
            company=self.env.company,
            session=requests.Session(),
            nb_days=int(nb_days),
        )
        if result.get("errors"):
            raise UserError(result["errors"])

        if result["sent_invoices_accepted_messages"]:
            self._l10n_ro_edi_process_invoice_accepted_messages(
                result["sent_invoices_accepted_messages"]
            )

        if result["sent_invoices_refused_messages"]:
            self._l10n_ro_edi_process_invoice_refused_messages(
                result["sent_invoices_refused_messages"]
            )

        if result["received_bills_messages"]:
            self._l10n_ro_edi_process_bill_messages(result["received_bills_messages"])

        # Non-indexed moves that were not processed after some time have probably
        # been refused by the SPV. Since there is no way to recover the index for
        # refused invoices, we simply refuse them manually without proper reason.
        domain = (
            Domain("company_id", "=", self.env.company.id)
            & Domain("l10n_ro_edi_index", "=", False)
            & Domain("l10n_ro_edi_state", "=", "invoice_not_indexed")
        )
        non_indexed_invoices = self.env["account.move"].search(domain)

        document_ids_to_delete = []
        for invoice in non_indexed_invoices:
            # At that point, only one sent document should exists on an invoice
            sent_document = invoice.l10n_ro_edi_document_ids

            if (
                fields.Datetime.today() - sent_document.create_date
            ).days > HOLDING_DAYS:
                document_ids_to_delete += invoice.l10n_ro_edi_document_ids.ids

                error_message = self.env._(
                    "The invoice has probably been refused by the SPV. We were"
                    " unable to recover the reason of the refusal because the"
                    " invoice had not received its index. Duplicate the invoice"
                    " and attempt to send it again."
                )
                invoice.message_post(body=error_message)
                self.env["l10n_ro_edi.document"].sudo().create(
                    {
                        "invoice_id": invoice.id,
                        "state": "invoice_refused",
                        "message": error_message,
                    }
                )

        self.env["l10n_ro_edi.document"].sudo().browse(document_ids_to_delete).unlink()

        if self._can_commit():
            # Commit per cron iteration so SPV-processed invoices are persisted
            # even if a later batch raises; matches l10n_ro_edi upstream pattern.
            self.env.cr.commit()  # pylint: disable=invalid-commit

    @api.model
    def _l10n_ro_edi_process_bill_messages(self, received_bills_messages):
        """Create bill received on the SPV, it it does not already exists."""
        # Search potential similar bills: similar bills either:
        # - have an index that is present in the message data or,
        # - the same amount and seller VAT, and optionally the same bill date
        domain = (
            Domain("company_id", "=", self.env.company.id)
            & Domain("move_type", "in", self.get_purchase_types())
            & (
                (
                    Domain("l10n_ro_edi_index", "=", False)
                    & Domain("l10n_ro_edi_state", "=", False)
                    & Domain.OR(
                        [
                            Domain(
                                "amount_total",
                                "=",
                                message["answer"]["invoice"]["amount_total"],
                            )
                            & Domain(
                                "commercial_partner_id.vat",
                                "=",
                                message["answer"]["invoice"]["seller_vat"],
                            )
                            & Domain(
                                "invoice_date",
                                "in",
                                [message["answer"]["invoice"]["date"], False],
                            )
                            for message in received_bills_messages
                            if "error" not in message["answer"]
                        ]
                    )
                )
                | (
                    Domain(
                        "l10n_ro_edi_index",
                        "in",
                        [
                            message["id_solicitare"]
                            for message in received_bills_messages
                        ],
                    )
                    & Domain("l10n_ro_edi_state", "=", "invoice_validated")
                )
            )
        )
        similar_bills = self.env["account.move"].search(domain)

        indexed_similar_bills = set(
            similar_bills.filtered("l10n_ro_edi_index").mapped("l10n_ro_edi_index")
        )
        # a bill comes in once: whatever became of the one already imported
        # with this index (posted, cancelled, its SPV state changed), and even
        # when that bill was deleted on purpose -- its SPV document stays
        indexed_similar_bills |= set(
            self.env["account.move"]
            .with_context(active_test=False)
            .search(
                [
                    ("company_id", "=", self.env.company.id),
                    ("move_type", "in", self.get_purchase_types()),
                    (
                        "l10n_ro_edi_index",
                        "in",
                        [m["id_solicitare"] for m in received_bills_messages],
                    ),
                ]
            )
            .mapped("l10n_ro_edi_index")
        )
        downloaded_keys = set(
            self.env["l10n_ro_edi.document"]
            .sudo()
            .search(
                [
                    (
                        "key_download",
                        "in",
                        [m["id"] for m in received_bills_messages],
                    ),
                    ("state", "=", "invoice_validated"),
                ]
            )
            .mapped("key_download")
        )
        bills_from = self.env.company.l10n_ro_edi_bills_from
        non_indexed_similar_bills_dict = {
            (bill.commercial_partner_id.vat, bill.amount_total, bill.invoice_date): bill
            for bill in similar_bills
            if not bill.l10n_ro_edi_index
        }

        for message in received_bills_messages:
            if "error" in message["answer"]:
                continue

            if (
                message["id_solicitare"] in indexed_similar_bills
                or message["id"] in downloaded_keys
            ):
                # A bill with the same SPV index was already imported, skip it
                # as we don't want it twice.
                continue
            invoice_date = message["answer"]["invoice"]["date"]
            if bills_from and invoice_date and invoice_date < bills_from:
                # issued before the bills are kept in Odoo: in the opening
                # balances already
                continue
            # the same message twice in one answer comes in once
            indexed_similar_bills.add(message["id_solicitare"])
            downloaded_keys.add(message["id"])

            # Create new bills if they don't already exist, else update their content
            bill = non_indexed_similar_bills_dict.get(
                (
                    message["answer"]["invoice"]["seller_vat"],
                    float(message["answer"]["invoice"]["amount_total"]),
                    message["answer"]["invoice"]["date"],
                )
            )
            if not bill:
                bill = non_indexed_similar_bills_dict.get(
                    (
                        message["answer"]["invoice"]["seller_vat"],
                        float(message["answer"]["invoice"]["amount_total"]),
                        False,
                    )
                )
            if not bill:
                imported_journal = (
                    self.env.company.l10n_ro_edi_anaf_imported_inv_journal_id
                )
                bill = self.env["account.move"].create(
                    {
                        "company_id": self.env.company.id,
                        "move_type": "in_invoice",
                        "journal_id": imported_journal.id,
                    }
                )

            bill.l10n_ro_edi_index = message["id_solicitare"]

            self.env["l10n_ro_edi.document"].sudo().create(
                {
                    "invoice_id": bill.id,
                    "state": "invoice_validated",
                    "key_download": message["id"],
                    "key_signature": message["answer"]["signature"]["key_signature"],
                    "key_certificate": message["answer"]["signature"][
                        "key_certificate"
                    ],
                    "attachment": base64.b64encode(
                        message["answer"]["signature"]["attachment_raw"]
                    ),
                }
            )
            xml_attachment_raw = message["answer"]["invoice"]["attachment_raw"]
            invoice_name = message["answer"]["invoice"]["name"].replace("/", "_")
            xml_attachment_id = (
                self.env["ir.attachment"]
                .sudo()
                .create(
                    {
                        "name": f"ciusro_{invoice_name}.xml",
                        "raw": xml_attachment_raw,
                        "res_model": "account.move",
                        "res_id": bill.id,
                    }
                )
                .id
            )
            files_data = self._to_files_data(
                self.env["ir.attachment"].browse(xml_attachment_id)
            )
            bill._extend_with_attachments(files_data)
            chatter_message = self.env._(
                "Synchronized with SPV from message %s", message["id"]
            )
            # The pdf is generated from _import_attachments in account_edi_ubl_cii
            # with report
            # 'account_edi_ubl_cii.action_report_account_invoices_generated_by_odoo'.
            # We try to fetch the PDF from SPV and replace the main attachment
            # with the one from SPV if the retrieval is successful. Otherwise,
            # we keep the PDF generated by Odoo.
            inv_type = "FACT1" if bill.move_type == "in_invoice" else "FCN"
            validate_xml = "DA"
            pdf = _request_ciusro_xml_to_pdf(
                self.env.company, xml_attachment_raw, inv_type, validate_xml
            )
            if "error" in pdf:
                bill.message_post(
                    body=self.env._(
                        "It was not possible to retrieve the PDF from the SPV"
                        " for the following reason: %s",
                        pdf["error"],
                    )
                )
            else:
                bill.message_main_attachment_id.unlink()
                pdf_attachment_id = (
                    self.env["ir.attachment"]
                    .sudo()
                    .create(
                        {
                            "name": f"ciusro_{invoice_name}.pdf",
                            "raw": pdf["content"],
                            "res_model": "account.move",
                            "res_id": bill.id,
                        }
                    )
                    .id
                )
                bill.message_main_attachment_id = pdf_attachment_id
                chatter_message += Markup("<br/>%s") % self.env._(
                    "No PDF found: PDF imported from SPV."
                )
            bill.message_post(body=chatter_message)

    def _l10n_ro_edi_upload(self, xml_data):
        """Upload ``xml_data`` for this move; hook for extra upload params."""
        self.ensure_one()
        return _request_ciusro_upload(
            self.company_id,
            xml_data,
            is_b2b=self.partner_id.commercial_partner_id.is_company,
        )

    def _l10n_ro_edi_send_invoice(self, xml_data):
        # OVERRIDES l10n_ro_edi: same steps, but the upload picks ``standard``
        # from the XML (a storno credit note is an <Invoice>, not CN) and
        # reports ANAF's actual rejection instead of an empty message.
        self.ensure_one()
        if errors := self._l10n_ro_edi_get_pre_send_errors(xml_data):
            self.message_post(
                body=self.env._(
                    "The invoice is not ready to be sent: %s", ", ".join(errors)
                )
            )
            return errors

        self.l10n_ro_edi_index = False
        self.env["res.company"]._with_locked_records(self)
        result = self._l10n_ro_edi_upload(xml_data)
        if "error" in result:
            self.message_post(
                body=self.env._(
                    "Error when trying to send the e-Factura to the SPV: %s",
                    result["error"],
                )
            )
            return [result["error"]]

        self.env["l10n_ro_edi.document"].sudo().create(
            {
                "invoice_id": self.id,
                "state": "invoice_sent",
                "attachment": base64.b64encode(xml_data),
            }
        )
        if result["key_loading"]:
            self.l10n_ro_edi_index = result["key_loading"]
            self.message_post(
                body=self.env._(
                    "The e-Factura has been sent and is now being validated by "
                    "the SPV with index key: %s",
                    self.l10n_ro_edi_index,
                )
            )
        else:
            self.l10n_ro_edi_state = "invoice_not_indexed"
            self.message_post(
                body=self.env._(
                    "SPV failed to return with an index on time, synchronize "
                    "this invoice to recover the index and the status."
                )
            )

        if self._can_commit():
            self.env.cr.commit()  # pylint: disable=invalid-commit
        return None

    def action_send_and_print_anaf(self):
        self.env["account.move.send"]._check_move_constraints(self)
        return {
            "name": self.env._("Send"),
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "res_model": "account.move.send.wizard"
            if len(self) == 1
            else "account.move.send.batch.wizard",
            "target": "new",
            "context": {
                "active_model": "account.move",
                "active_ids": self.ids,
                "l10n_ro_send_to_anaf": True,
            },
        }

    @api.model
    def _l10n_ro_edi_send_invoice_anaf_cron(self):
        account_move_send_model = self.env["account.move.send"]
        ro_companies = (
            self.env["res.company"]
            .sudo()
            .search(
                [
                    ("l10n_ro_edi_access_token", "!=", False),
                    ("l10n_ro_edi_residence", "!=", False),
                ]
            )
        )
        for company in ro_companies:
            days = company.l10n_ro_edi_residence
            date = fields.Date.today() - timedelta(days=days)
            invoices = self.env["account.move"].search(
                [
                    ("l10n_ro_edi_state", "=", False),
                    ("move_type", "!=", "entry"),
                    ("state", "=", ("posted")),
                    ("invoice_date", "<=", date),
                    ("invoice_date", ">=", date - timedelta(days=7)),
                    ("partner_id.country_id.code", "=", "RO"),
                    ("company_id", "=", company.id),
                ]
            )
            to_send_invoices = invoices.filtered(
                lambda move: account_move_send_model._is_ro_edi_applicable(move)
            )
            batch_model = self.env["account.move.send.batch.wizard"].with_context(
                l10n_ro_send_to_anaf=True
            )
            batch_wizard = batch_model.create({"move_ids": to_send_invoices.ids})
            batch_wizard.action_send_and_print()

    def _l10n_ro_edi_fetch_invoice_sent_documents(self):
        """Override of l10n_ro_edi to fix the SPV download error message.

        Upstream reads ``result["error"]`` instead of ``download_data["error"]``
        when the answer download fails, raising KeyError and aborting the
        status fetch for every invoice.
        """
        session = requests.Session()
        invoices_to_fetch = self.filtered(
            lambda inv: inv.l10n_ro_edi_state == "invoice_sent"
        )
        documents_to_create = []
        document_ids_to_delete = []

        for invoice in invoices_to_fetch:
            self.env["res.company"]._with_locked_records(invoice)
            result = _request_ciusro_fetch_status(
                company=invoice.company_id,
                key_loading=invoice.l10n_ro_edi_index,
                session=session,
            )
            # SPV is still processing the XML (no answer yet); do nothing
            if not result:
                invoice.message_post(
                    body=self.env._(
                        "SPV has not finished processing the invoice, try again later."
                    )
                )
                continue

            if "error" in result:  # Fetch error
                invoice.message_post(
                    body=self.env._(
                        "Error when trying to fetch the E-Factura status from the SPV: %s",  # noqa: E501
                        result["error"],
                    )
                )
                continue

            # SPV finished the validation and sent `key_download`, a key to
            # obtain the signature and, if refused, the reason why.
            download_data = _request_ciusro_download_answer(
                company=invoice.company_id,
                key_download=result["key_download"],
                session=session,
            )
            if "error" in download_data:  # Fetch error
                invoice.message_post(
                    body=self.env._(
                        "Error when trying to download the E-Factura data from the SPV: %s",  # noqa: E501
                        download_data["error"],
                    )
                )
                continue

            document_data = {
                "invoice_id": invoice.id,
                "key_download": result["key_download"],
                "key_signature": download_data["signature"]["key_signature"],
                "key_certificate": download_data["signature"]["key_certificate"],
                "attachment": base64.b64encode(
                    download_data["signature"]["attachment_raw"]
                ),
            }
            if result["state_status"] == "nok":  # Invoice refused
                error_message = download_data["invoice"]["error"].replace("\t", "")
                invoice.message_post(
                    body=self.env._(
                        "This invoice was refused by the SPV for the following reason: %s",  # noqa: E501
                        error_message,
                    )
                )

                # On SPV refusal the user can resend without resetting to draft,
                # so detach it to force a fresh XML build on the next send.
                invoice._detach_attachments()
                document_ids_to_delete += invoice.l10n_ro_edi_document_ids.filtered(
                    lambda doc: doc.state == "invoice_sent"
                ).ids
                document_data.update(
                    {
                        "state": "invoice_refused",
                        "message": error_message,
                    }
                )
            else:  # Invoice accepted
                invoice.message_post(
                    body=self.env._("This invoice has been accepted by the SPV.")
                )
                document_ids_to_delete += invoice.l10n_ro_edi_document_ids.ids
                document_data["state"] = "invoice_validated"

            documents_to_create.append(document_data)

        self.env["l10n_ro_edi.document"].sudo().browse(document_ids_to_delete).unlink()
        self.env["l10n_ro_edi.document"].sudo().create(documents_to_create)
        if self._can_commit():
            self.env.cr.commit()  # pylint: disable=invalid-commit

    @api.model
    def _l10n_ro_edi_fetch_invoice_status_cron(self):
        ro_companies = (
            self.env["res.company"]
            .sudo()
            .search([("l10n_ro_edi_access_token", "!=", False)])
        )
        for company in ro_companies:
            nb_days = int(company.l10n_ro_download_einvoices_days or 1)
            sent_from = fields.Datetime.now() - timedelta(days=nb_days)
            _logger.info(
                "Starting fetching invoice status of sent invoices in SPV "
                "for company %s for the last %s days",
                company.name,
                nb_days,
            )
            invoices = (
                self.env["account.move"]
                .with_company(company)
                .search(
                    [
                        ("l10n_ro_edi_state", "=", "invoice_sent"),
                        ("l10n_ro_edi_index", "!=", False),
                        ("state", "=", "posted"),
                        ("company_id", "=", company.id),
                        ("date", ">=", sent_from),
                    ]
                )
            )
            if not invoices:
                continue
            # Fetch per invoice: a failure on one invoice (e.g. the KeyError
            # raised by l10n_ro_edi when the SPV answer download fails) must not
            # stop the status fetch for the other invoices and companies.
            for invoice in invoices:
                try:
                    with self.env.cr.savepoint():
                        invoice._l10n_ro_edi_fetch_invoice_sent_documents()
                except (UserError, KeyError) as e:
                    _logger.warning(
                        "ANAF status fetch failed for invoice %s (company %s): %r",
                        invoice.id,
                        company.id,
                        e,
                    )
