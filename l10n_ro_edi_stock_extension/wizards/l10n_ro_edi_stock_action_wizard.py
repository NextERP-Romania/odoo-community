# Copyright 2026 NextERP Romania SRL
import logging

import markupsafe

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes
from odoo.tools.misc import format_date

from ..models.etransport_api_extra import ETransportAPIExtra
from ..models.l10n_ro_edi_stock_document import (
    PENDING_ACTION_STATE,
    UIT_ACTION_STATES,
    l10n_ro_edi_stock_effective_document,
)

_logger = logging.getLogger(__name__)


ACTION_TYPES = [
    ("delete", "Delete notification"),
    ("confirm", "Confirm transport"),
    ("modify_vehicle", "Modify vehicle"),
]


class L10nRoEdiStockActionWizard(models.TransientModel):
    _name = "l10n.ro.edi.stock.action.wizard"
    _description = "eTransport UIT action wizard (delete / confirm / modify vehicle)"

    # Exactly one of the two is set: the wizard acts either on a transfer or
    # on a batch transfer (both carry their own UIT).
    picking_id = fields.Many2one(
        comodel_name="stock.picking",
        string="Transfer",
    )
    batch_id = fields.Many2one(
        comodel_name="stock.picking.batch",
        string="Batch Transfer",
    )
    action_type = fields.Selection(
        selection=ACTION_TYPES,
        string="ANAF Action",
        required=True,
    )
    uit = fields.Char(string="Notification UIT", required=True, readonly=True)
    remarks = fields.Char(size=200)
    post_outage = fields.Boolean(string="Post-outage declaration")

    # For confirmation
    confirmation_type = fields.Selection(
        selection=[
            ("10", "Confirmed"),
            ("20", "Partially confirmed"),
            ("30", "Refused"),
        ],
    )

    # For vehicle modification
    new_vehicle_number = fields.Char(string="New vehicle number", size=20)
    trailer_1_number = fields.Char(string="Trailer 1 number", size=20)
    trailer_2_number = fields.Char(string="Trailer 2 number", size=20)
    modification_date = fields.Datetime(
        string="Vehicle modification date",
        default=fields.Datetime.now,
    )

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        active_id = self.env.context.get("active_id")
        active_model = self.env.context.get("active_model")
        field_by_model = {
            "stock.picking": "picking_id",
            "stock.picking.batch": "batch_id",
        }
        if active_id and active_model in field_by_model:
            record = self.env[active_model].browse(active_id)
            defaults[field_by_model[active_model]] = record.id
            defaults["uit"] = record.l10n_ro_edi_stock_document_uit
            defaults["new_vehicle_number"] = record.l10n_ro_edi_stock_vehicle_number
            defaults["trailer_1_number"] = record.l10n_ro_edi_stock_trailer_1_number
            defaults["trailer_2_number"] = record.l10n_ro_edi_stock_trailer_2_number
        return defaults

    def _check_uit_state(self):
        """ANAF only accepts a deletion, a confirmation or a vehicle change on
        a notification it validated (a vehicle change keeps it validated)."""
        record = self._l10n_ro_edi_stock_record()
        document = l10n_ro_edi_stock_effective_document(
            record.l10n_ro_edi_stock_document_ids
        )
        if document.state not in UIT_ACTION_STATES:
            raise UserError(
                self.env._(
                    "%(record)s has no eTransport notification validated by "
                    "ANAF, so it cannot be deleted, confirmed or have its "
                    "vehicle changed.",
                    record=record.display_name,
                )
            )
        if document.l10n_ro_edi_stock_uit != self.uit:
            raise UserError(
                self.env._(
                    "UIT %(uit)s is not the current eTransport notification of "
                    "%(record)s.",
                    uit=self.uit,
                    record=record.display_name,
                )
            )

    def _check_uit_active(self):
        """ANAF refuses an action on an expired UIT ("UIT inactiv"), and a
        confirmation before the transport start. A vehicle change before the
        start is left to ANAF (it may be accepted in the days before); a
        deletion is accepted at any time."""
        if self.action_type not in ("confirm", "modify_vehicle"):
            return
        record = self._l10n_ro_edi_stock_record()
        start = record.l10n_ro_edi_stock_transport_date
        end = record.l10n_ro_edi_stock_uit_valid_until
        if not start or not end:
            return
        today = fields.Date.context_today(self)
        early = today < start and self.action_type == "confirm"
        if early or today > end:
            raise UserError(
                self.env._(
                    "UIT %(uit)s is valid from %(start)s to %(end)s. ANAF "
                    "refuses this action outside the interval.",
                    uit=self.uit,
                    start=format_date(self.env, start),
                    end=format_date(self.env, end),
                )
            )

    def action_execute(self):
        self.ensure_one()
        if not self._l10n_ro_edi_stock_record():
            raise UserError(self.env._("No transfer or batch transfer to act on."))
        if not self.uit:
            raise UserError(self.env._("The transfer has no validated UIT."))
        self._check_uit_state()
        self._check_uit_active()
        method = {
            "delete": self._send_delete,
            "confirm": self._send_confirm,
            "modify_vehicle": self._send_modify_vehicle,
        }[self.action_type]
        return method()

    def _render(self, template_xmlid, data):
        return markupsafe.Markup("<?xml version='1.0' encoding='UTF-8'?>\n") + self.env[
            "ir.qweb"
        ]._render(template_xmlid, values={"data": data})

    def _l10n_ro_edi_stock_record(self):
        """The record the ANAF action applies to: a batch transfer or a transfer."""
        return self.batch_id or self.picking_id

    def _common_data(self):
        record = self._l10n_ro_edi_stock_record()
        company = record.company_id
        return {
            "codDeclarant": (company.vat or "").upper().replace("RO", ""),
            "refDeclarant": (record.name or "")[:50],
            "uit": self.uit,
            "remarks": (self.remarks or "")[:200] or None,
            "declPostAvarie": "D" if self.post_outage else None,
        }

    def _send_delete(self):
        data = self._common_data()
        raw_xml = self._render(
            "l10n_ro_edi_stock_extension.l10n_ro_template_etransport_delete",
            data,
        )
        return self._upload_and_log(
            raw_xml, event_type="DEL", new_state="stock_deleted"
        )

    def _send_confirm(self):
        if not self.confirmation_type:
            raise UserError(self.env._("Confirmation type is required."))
        data = self._common_data()
        data["tipConfirmare"] = self.confirmation_type
        raw_xml = self._render(
            "l10n_ro_edi_stock_extension.l10n_ro_template_etransport_confirm",
            data,
        )
        return self._upload_and_log(
            raw_xml,
            event_type="CON",
            new_state="stock_confirmed",
            extras={"l10n_ro_edi_stock_confirm_type": self.confirmation_type},
        )

    def _send_modify_vehicle(self):
        if not self.new_vehicle_number:
            raise UserError(self.env._("Vehicle number is required."))
        if not self.modification_date:
            raise UserError(self.env._("Modification date is required."))
        data = self._common_data()
        data.update(
            {
                "nrVehicul": self.new_vehicle_number.upper(),
                "nrRemorca1": self.trailer_1_number.upper()
                if self.trailer_1_number
                else None,
                "nrRemorca2": self.trailer_2_number.upper()
                if self.trailer_2_number
                else None,
                "dataModificare": self.modification_date.strftime("%Y-%m-%dT%H:%M:%S"),
            }
        )
        raw_xml = self._render(
            "l10n_ro_edi_stock_extension.l10n_ro_template_etransport_modify_vehicle",
            data,
        )
        # The new vehicle is written on the transfer once ANAF accepted the
        # change (see _l10n_ro_edi_stock_apply_accepted_action).
        return self._upload_and_log(
            raw_xml,
            event_type="MVH",
            new_state="stock_vehicle_modified",
            extras={
                "l10n_ro_edi_stock_modified_vehicle": self.new_vehicle_number,
                "l10n_ro_edi_stock_modified_trailer_1": self.trailer_1_number,
                "l10n_ro_edi_stock_modified_trailer_2": self.trailer_2_number,
                "l10n_ro_edi_stock_modification_date": self.modification_date,
            },
        )

    def _upload_and_log(self, raw_xml, event_type, new_state, extras=None):
        """Upload the action. ANAF only answers with a load index here: the
        document waits in ``stock_action_sent`` until its processing status is
        fetched, and only then reaches ``new_state``."""
        record = self._l10n_ro_edi_stock_record()
        result = ETransportAPIExtra().upload_data(
            company_id=record.company_id,
            data=raw_xml,
        )
        if "error" in result:
            raise UserError(
                self.env._(
                    "ANAF error on %(action)s: %(err)s",
                    action=event_type,
                    err=result["error"],
                )
            )
        content = result["content"]
        link_field = (
            "batch_id" if record._name == "stock.picking.batch" else "picking_id"
        )
        values = {
            link_field: record.id,
            "state": PENDING_ACTION_STATE,
            "l10n_ro_edi_stock_load_id": content["index_incarcare"],
            "l10n_ro_edi_stock_uit": self.uit,
            "l10n_ro_edi_stock_event_type": event_type,
            "attachment": BinaryBytes(raw_xml.encode("utf-8")),
        }
        if extras:
            values.update(extras)
        self.env["l10n_ro_edi.document"].create(values)
        record._message_log(
            body=self.env._(
                "eTransport %(action)s uploaded to ANAF "
                "(UIT: %(uit)s, load: %(load)s); fetch its status.",
                action=event_type,
                uit=self.uit,
                load=content["index_incarcare"],
            ),
        )
        return {"type": "ir.actions.act_window_close"}
