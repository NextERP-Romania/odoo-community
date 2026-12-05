# Copyright 2026 NextERP Romania SRL
import logging
import re
from datetime import datetime, time

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare, float_is_zero, float_round
from odoo.tools.misc import format_date
from odoo.tools.translate import LazyTranslate

from .etransport_constants import (
    EU_COUNTRY_CODES,
    OPERATION_TYPE_TO_ALLOWED_SCOPE_CODES_FULL,
    TRANSPORT_DATE_MAX_DAYS,
    VALID_COUNTRY_CODE_MAP,
    is_national,
    is_outgoing,
    needs_goods_full_data,
)
from .etransport_errors import (
    EMPTY,
    INVALID,
    MISSING,
    TOO_LONG,
    guess_attribute,
    locate_element,
    parse_xsd_errors,
)
from .l10n_ro_edi_stock_document import (
    EXTRA_DOCUMENT_STATES,
    RECORD_STATE_ONDELETE,
)
from .stock_picking_batch import BATCH_DETACH_CTX

_logger = logging.getLogger(__name__)

# Bound to the *base* module so the terms below resolve through
# l10n_ro_edi_stock's catalog and therefore match the errors it emits,
# whatever language the user runs in.
_lt_base = LazyTranslate("l10n_ro_edi_stock")


class EtransportCheckResult(Exception):
    """Carries the validation errors out of a dry-run send."""

    def __init__(self, errors):
        super().__init__(errors)
        self.errors = errors


# Pattern for extracting the street number from the "street" field
# (Odoo stores street name and number together).
_STREET_NUMBER_PATTERN = re.compile(
    r"^(.*?[A-Za-zĂÂÎȘȚăâîșț\.\s])\s*(\d+[A-Za-z]?(?:[-/]\d+[A-Za-z]?)?)\s*(.*)$"
)


class StockPicking(models.Model):
    _name = "stock.picking"
    _inherit = ["stock.picking", "l10n.ro.edi.stock.integrity.mixin"]

    # The base ``l10n_ro_edi_stock_state`` field copies ``document.state`` into a
    # Selection limited to DOCUMENT_STATES. The extension adds extra document
    # states (deleted / confirmed / vehicle modified), so the picking selection
    # has to be widened too, otherwise the state compute raises
    # ``ValueError: Wrong value ... 'stock_vehicle_modified'``.
    l10n_ro_edi_stock_state = fields.Selection(
        selection_add=EXTRA_DOCUMENT_STATES,
        ondelete=RECORD_STATE_ONDELETE,
    )

    # Configurable price source per transfer
    l10n_ro_edi_stock_price_source = fields.Selection(
        selection=[
            ("auto", "Automatic (by operation)"),
            ("cost", "Cost price (standard_price)"),
            ("purchase", "Purchase order price"),
            ("sale", "Sale order price"),
            ("list", "Product list price"),
        ],
        default="auto",
        string="eTransport Price Source",
        help="Source for the VAT-excluded value sent to ANAF.\n"
        "Automatic: uses cost price on purchases and internal transfers; "
        "uses sale price on deliveries.",
    )

    # Multiple transport documents
    l10n_ro_edi_stock_document_line_ids = fields.One2many(
        comodel_name="l10n.ro.edi.stock.document.line",
        inverse_name="picking_id",
        string="Transport Documents",
    )

    # Previous notifications for operations 60/70
    l10n_ro_edi_stock_previous_ids = fields.One2many(
        comodel_name="l10n.ro.edi.stock.previous.notification",
        inverse_name="picking_id",
        string="Previous Notifications",
    )

    l10n_ro_edi_stock_post_outage = fields.Boolean(
        string="Post-Outage Declaration",
        help="OUG 41/2022 art. 8 par. 1^3 - declaration allowed until the end "
        "of the next working day after the ANAF system is restored.",
    )

    # Transport company declared to ANAF. Starts from the delivery method but
    # stays editable on its own: the delivery method can no longer be changed
    # once the transfer is done, and when the transport is found on a freight
    # exchange the carrier is only known after the goods are prepared.
    l10n_ro_edi_stock_transport_partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="eTransport Carrier",
        compute="_compute_l10n_ro_edi_stock_transport_partner_id",
        store=True,
        readonly=False,
        precompute=True,
        copy=False,
        help="Transport company declared in the eTransport notification. "
        "Filled from the delivery method; can be changed until the "
        "notification is sent. Another carrier afterwards means deleting the "
        "notification and sending a new one.",
    )

    @api.depends("carrier_id.l10n_ro_edi_stock_partner_id")
    def _compute_l10n_ro_edi_stock_transport_partner_id(self):
        for picking in self:
            partner = picking.carrier_id.l10n_ro_edi_stock_partner_id
            if partner:
                picking.l10n_ro_edi_stock_transport_partner_id = partner

    def _l10n_ro_edi_stock_validate_carrier(self):
        # OVERRIDE l10n_ro_edi_stock: the base demands a delivery method (with
        # its transport company) before validating the transfer. The carrier
        # is now the eTransport Carrier field, checked when the notification
        # is sent, so validating the goods no longer depends on it -- unless
        # the company asked for Odoo's own check at validation.
        to_check = self.filtered(
            lambda p: p.company_id.l10n_ro_edi_stock_carrier_check == "validate"
        )
        if to_check:
            return super(StockPicking, to_check)._l10n_ro_edi_stock_validate_carrier()

    @api.model
    def _l10n_ro_edi_stock_carrier_partner_errors(self, errors):
        """The base's errors about the transport company's fields."""
        prefixes = tuple(
            str(_lt_base(msg)).split("%(")[0]
            for msg in (
                "The delivery carrier partner is missing the %(field_name)s field.",
                (
                    "The delivery carrier partner is missing following fields: "
                    "%(field_names)s"
                ),
            )
        )
        return [error for error in errors if error.startswith(prefixes)]

    ################################################################################
    # Integrity: a transfer with a live UIT stays until ANAF is told otherwise
    ################################################################################

    # eTransport data the notification was built from; frozen while ANAF is
    # still processing it (same as the base form's readonly fields).
    _L10N_RO_EDI_STOCK_SENT_LOCKED_FIELDS = {
        "l10n_ro_edi_stock_operation_type",
        "l10n_ro_edi_stock_operation_scope",
        "l10n_ro_edi_stock_remarks",
        "l10n_ro_edi_stock_vehicle_number",
        "l10n_ro_edi_stock_trailer_1_number",
        "l10n_ro_edi_stock_trailer_2_number",
        "l10n_ro_edi_stock_start_loc_type",
        "l10n_ro_edi_stock_start_bcp",
        "l10n_ro_edi_stock_start_customs_office",
        "l10n_ro_edi_stock_end_loc_type",
        "l10n_ro_edi_stock_end_bcp",
        "l10n_ro_edi_stock_end_customs_office",
        "l10n_ro_edi_stock_price_source",
        "l10n_ro_edi_stock_post_outage",
        "l10n_ro_edi_stock_transport_partner_id",
        "l10n_ro_edi_stock_transport_date",
        "l10n_ro_edi_stock_document_line_ids",
        "l10n_ro_edi_stock_previous_ids",
    }

    def write(self, vals):
        if self._L10N_RO_EDI_STOCK_SENT_LOCKED_FIELDS.intersection(vals):
            self._l10n_ro_edi_stock_check_not_sent()
        # the transfers of a batch with a live UIT are the declared goods
        if "batch_id" in vals and not self.env.context.get(BATCH_DETACH_CTX):
            new_batch = self.env["stock.picking.batch"].browse(vals["batch_id"] or [])
            moved = self.filtered(lambda p: p.batch_id != new_batch)
            if moved:
                (moved.batch_id | new_batch)._l10n_ro_edi_stock_check_transfers_locked()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_l10n_ro_edi_stock_live_uit(self):
        self._l10n_ro_edi_stock_check_no_live_uit(self.env._("deleted"))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_l10n_ro_edi_stock_live_batch(self):
        self.batch_id._l10n_ro_edi_stock_check_transfers_locked()

    def action_cancel(self):
        self._l10n_ro_edi_stock_check_no_live_uit(self.env._("cancelled"))
        # cancelling a transfer is one of Odoo's own flows that take it out
        # of its batch
        return super(
            StockPicking, self.with_context(**{BATCH_DETACH_CTX: True})
        ).action_cancel()

    # Odoo's own flows that take a transfer out of its batch: validating it
    # (with or without backorder).
    def _create_backorder(self, *args, **kwargs):
        return super(
            StockPicking, self.with_context(**{BATCH_DETACH_CTX: True})
        )._create_backorder(*args, **kwargs)

    @api.depends("company_id", "state", "l10n_ro_edi_stock_state")
    def _compute_l10n_ro_edi_stock_enable_fetch(self):
        # EXTENDS: a deletion / confirmation / vehicle change waits for its
        # ANAF processing status the same way a notification does.
        res = super()._compute_l10n_ro_edi_stock_enable_fetch()
        for record in self:
            if (
                record.l10n_ro_edi_stock_enable
                and record.l10n_ro_edi_stock_state == "stock_action_sent"
            ):
                record.l10n_ro_edi_stock_enable_fetch = True
        return res

    def _l10n_ro_edi_stock_fetch_document_status(self):
        # EXTENDS: also fetch the status of pending DEL / CON / MVH uploads
        res = super()._l10n_ro_edi_stock_fetch_document_status()
        self._l10n_ro_edi_stock_fetch_pending_actions()
        return res

    @api.depends("l10n_ro_edi_stock_state")
    def _compute_l10n_ro_edi_stock_enable_amend(self):
        # EXTENDS l10n_ro_edi_stock: after a vehicle change the notification is
        # still the validated one and can still be corrected.
        res = super()._compute_l10n_ro_edi_stock_enable_amend()
        for picking in self:
            if (
                picking.l10n_ro_edi_stock_enable
                and picking.l10n_ro_edi_stock_state == "stock_vehicle_modified"
                and picking._l10n_ro_edi_stock_get_last_document("stock_validated")
            ):
                picking.l10n_ro_edi_stock_enable_amend = True
        return res

    ################################################################################
    # When the delivery carrier is asked for
    ################################################################################

    @api.model
    def _l10n_ro_edi_stock_validate_carrier_filter(self, picking):
        # EXTENDS l10n_ro_edi_stock
        # The base asks for a delivery carrier on *every* incoming and
        # outgoing transfer of a Romanian company, at validation, whether the
        # goods are declared to eTransport or not -- ``l10n_ro_edi_stock_enable``
        # is nothing narrower than "not internal, not batched, company in RO".
        # A shop receiving three cartons it carried itself has no carrier to
        # name, and cannot validate its receipt.
        #
        # The carrier is data the *notification* needs, so by default it is
        # asked for when the notification is sent, where it is checked in
        # full (see ``_l10n_ro_edi_stock_validate_data``: the partner behind
        # it needs a VAT number, a city and a street). A company that
        # declares everything it moves can have Odoo's own behaviour back
        # from the settings.
        force_check = self.env.context.get("l10n_ro_edi_stock_validate_carrier", False)
        if force_check:
            return picking.company_id.account_fiscal_country_id.code == "RO"
        if (
            picking.company_id.l10n_ro_edi_stock_carrier_check != "validate"
            and not picking.l10n_ro_edi_stock_operation_type
        ):
            return False
        return super()._l10n_ro_edi_stock_validate_carrier_filter(picking)

    ################################################################################
    # Stricter validation per ANAF Schematron v2.0.2
    ################################################################################

    @api.model
    def _l10n_ro_edi_stock_validate_data(self, data: dict):
        self._l10n_ro_edi_stock_inject_batch_record(data)
        # The base builds ``data`` without the record; the checks below
        # (goods, weights, document lines, previous notifications) need it.
        # Without this they were skipped on a single transfer and the user
        # only got ANAF's raw rejection (BR-208, greutateBruta, ...).
        picking_id = self.env.context.get("l10n_ro_edi_stock_extension_picking")
        if picking_id and not data.get("_picking_record"):
            data["_picking_record"] = self.browse(picking_id)
        record = data.get("_picking_record")
        if record:
            data["transport_partner_id"] = record.l10n_ro_edi_stock_transport_partner_id
        self._l10n_ro_edi_stock_set_transport_date(data)
        errors = super()._l10n_ro_edi_stock_validate_data(data=data)
        if not data["transport_partner_id"]:
            # one clear message instead of the base's missing VAT/City/Street
            spurious = self._l10n_ro_edi_stock_carrier_partner_errors(errors)
            errors = [error for error in errors if error not in spurious]
            if not self.env.context.get("l10n_ro_edi_stock_skip_carrier_check"):
                errors.insert(
                    0,
                    self.env._(
                        "The eTransport Carrier (transport company) is not set."
                    ),
                )
        errors = self._l10n_ro_edi_stock_drop_foreign_counterparty_error(errors, data)

        op_type = data.get("l10n_ro_edi_stock_operation_type")
        if not op_type:
            return errors

        # BR-068/069/070/205: operation scope restricted by operation type
        allowed_scopes = OPERATION_TYPE_TO_ALLOWED_SCOPE_CODES_FULL.get(op_type)
        scope = data.get("l10n_ro_edi_stock_operation_scope")
        if allowed_scopes and scope and scope not in allowed_scopes:
            errors.append(
                self.env._(
                    "Operation scope %(scope)s is not allowed for type %(op)s. "
                    "Allowed values: %(allowed)s",
                    scope=scope,
                    op=op_type,
                    allowed=", ".join(allowed_scopes),
                )
            )

        # BR-005/004/006: partner country code vs operation
        partner = data["partner_id"].commercial_partner_id
        country_code = VALID_COUNTRY_CODE_MAP.get(
            partner.country_code, partner.country_code
        )
        if country_code:
            if is_national(op_type) and country_code != "RO":
                errors.append(
                    self.env._(
                        "For operation 30 (National transport), the "
                        "commercial partner must be from RO."
                    )
                )
            elif op_type in ("10", "12", "14", "20", "22", "24", "60", "70"):
                if country_code not in EU_COUNTRY_CODES or country_code == "RO":
                    errors.append(
                        self.env._(
                            "For operation %(op)s the partner country code "
                            "(%(cc)s) must be EU and different from RO.",
                            op=op_type,
                            cc=country_code,
                        )
                    )
            elif op_type in ("40", "50"):
                if country_code in EU_COUNTRY_CODES:
                    errors.append(
                        self.env._(
                            "For operation %(op)s (Import/Export) the partner "
                            "country code (%(cc)s) must be outside the EU.",
                            op=op_type,
                            cc=country_code,
                        )
                    )

        # BR-206/207/208: codTarifar / greutateNeta / valoareLeiFaraTva
        # are mandatory except for operations 60/70.
        errors = self._l10n_ro_edi_stock_drop_base_intrastat_error(errors, data)
        errors += self._l10n_ro_edi_stock_validate_goods_data(data)

        # BR-218/020/029: greutateBruta required, > 0, >= greutateNeta
        errors += self._l10n_ro_edi_stock_validate_weights(data)

        # Multi-doc validation (only if lines exist; otherwise fallback to base)
        picking = data.get("_picking_record")
        if picking and picking.l10n_ro_edi_stock_document_line_ids:
            errors += self._l10n_ro_edi_stock_validate_doc_lines(picking)

        # Previous notification mandatory for 60/70
        if op_type in ("60", "70"):
            if picking and not picking.l10n_ro_edi_stock_previous_ids:
                errors.append(
                    self.env._(
                        "For operation %(op)s at least one previous notification "
                        "is required.",
                        op=op_type,
                    )
                )

        errors += self._l10n_ro_edi_stock_validate_transport_date(data)

        if self.env.context.get("l10n_ro_edi_stock_dry_run"):
            # "Check eTransport" / transfer validation: stop here, before
            # anything is sent or stored, and hand the errors back.
            raise EtransportCheckResult(errors)
        return errors

    @api.model
    def _l10n_ro_edi_stock_set_transport_date(self, data):
        """Date declared as ``dataTransport`` (date only: the UIT is valid
        from 00:00 of it, and ANAF refuses a confirmation or a vehicle change
        before that day).

        The eTransport Transport Start (today when empty), for a correction
        too: it cannot be changed once the UIT is alive.

        The base sends ``data["scheduled_date"].date()``, so the date is put
        there at noon to keep the same day in any timezone."""
        record = data.get("_picking_record")
        date = (
            record and record.l10n_ro_edi_stock_transport_date
        ) or fields.Date.context_today(self)
        data["scheduled_date"] = datetime.combine(date, time(12))

    @api.model
    def _l10n_ro_edi_stock_validate_transport_date(self, data):
        """ANAF only accepts a transport date from today to today + 3 days
        (a correction keeps the original date; a post-outage declaration
        is allowed late). See _l10n_ro_edi_stock_set_transport_date."""
        ctx = self.env.context
        if (
            data.get("send_type") == "amend"
            or ctx.get("l10n_ro_edi_stock_skip_date_check")
            or not data.get("scheduled_date")
        ):
            return []
        record = data.get("_picking_record")
        if record and record.l10n_ro_edi_stock_post_outage:
            return []
        today = fields.Date.context_today(self)
        date = fields.Date.context_today(self, timestamp=data["scheduled_date"])
        last = today + relativedelta(days=TRANSPORT_DATE_MAX_DAYS)
        if today <= date <= last:
            return []
        return [
            self.env._(
                "Transport date %(date)s is outside the interval ANAF accepts "
                "(%(first)s - %(last)s). Change the eTransport Transport Start.",
                date=format_date(self.env, date),
                first=format_date(self.env, today),
                last=format_date(self.env, last),
            )
        ]

    @api.model
    def _l10n_ro_edi_stock_drop_base_intrastat_error(self, errors, data):
        """The base reports a missing intrastat code too; ours, per product,
        says the same with the fix, so the base line is dropped."""
        if "intrastat_code_id" not in self.env["product.product"]._fields:
            return errors
        names = {
            line.product_id.name
            for move in data["stock_move_ids"]
            for line in move.move_line_ids
            if not line.product_id.intrastat_code_id.code
        }
        if not names:
            return errors
        (single,) = names if len(names) == 1 else (None,)
        spurious = {
            str(
                _lt_base(
                    "Products %(names)s are missing the intrastat code value.",
                    names=", ".join(names),
                )
            ),
        }
        if single:
            spurious.add(
                str(
                    _lt_base(
                        "Product %(name)s is missing the intrastat code value.",
                        name=single,
                    )
                )
            )
        return [error for error in errors if error not in spurious]

    ################################################################################
    # Check before sending / before validating the transfer
    ################################################################################

    def _l10n_ro_edi_stock_check_errors(self, skip_date=False, skip_carrier=False):
        """Everything that would stop the notification, without sending it."""
        self.ensure_one()
        try:
            self.with_context(
                l10n_ro_edi_stock_dry_run=True,
                l10n_ro_edi_stock_skip_date_check=skip_date,
                l10n_ro_edi_stock_skip_carrier_check=skip_carrier,
            )._l10n_ro_edi_stock_send_etransport_document("send")
        except EtransportCheckResult as result:
            return result.errors
        except UserError as error:
            return [str(error.args[0])]
        return []

    def action_l10n_ro_edi_stock_check(self):
        self.ensure_one()
        errors = self._l10n_ro_edi_stock_check_errors()
        if errors:
            raise UserError(
                self.env._(
                    "%(name)s cannot be sent to eTransport yet:\n\n%(errors)s",
                    name=self.display_name,
                    errors="\n".join(f"- {e}" for e in errors),
                )
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("eTransport data is complete, it can be sent."),
            },
        }

    def _l10n_ro_edi_stock_pickings_to_check_on_validate(self):
        """Transfers set up for eTransport (operation type chosen) whose
        notification is not sent yet."""
        return self.filtered(
            lambda p: (
                p.l10n_ro_edi_stock_enable
                and p.l10n_ro_edi_stock_operation_type
                and not p.batch_id
                and p.l10n_ro_edi_stock_state in (False, "stock_sending_failed")
            )
        )

    def button_validate(self):
        # Block validation when the eTransport data is incomplete, so the
        # notification can still be sent afterwards. The date is not checked
        # here: the goods may be validated after they left.
        to_check = self._l10n_ro_edi_stock_pickings_to_check_on_validate()
        # The carrier is not checked here either: it may only be found after
        # the goods are ready (freight exchange) and is set before sending.
        messages = []
        for picking in to_check:
            errors = picking._l10n_ro_edi_stock_check_errors(
                skip_date=True, skip_carrier=True
            )
            if errors:
                lines = "\n".join(f"- {e}" for e in errors)
                messages.append(f"{picking.display_name}:\n{lines}")
        if messages:
            raise UserError(
                self.env._(
                    "The eTransport data is incomplete, so the notification "
                    "could not be sent:\n\n%(errors)s\n\nComplete it, or clear "
                    "the eTransport Operation Type if no notification is needed.",
                    errors="\n\n".join(messages),
                )
            )
        return super(
            StockPicking, self.with_context(**{BATCH_DETACH_CTX: True})
        ).button_validate()

    @api.model
    def _l10n_ro_edi_stock_base_foreign_location_error(self, location):
        """Rebuild the exact error l10n_ro_edi_stock emits for a non-RO address.

        ``str()`` is deliberate over ``self.env._()``: it makes LazyGettext
        resolve the language from this frame, i.e. through the very same
        fallback chain the base uses when it builds the term (env.lang, then
        the request, then the user's language). ``env._`` would stop at
        ``env.lang`` and silently produce an English string - and then the
        comparison in ``_l10n_ro_edi_stock_drop_foreign_counterparty_error``
        would never match. The module is pinned to the base one so the term is
        looked up in its catalog.

        See ``_l10n_ro_edi_stock_drop_foreign_counterparty_error``.
        """
        loc_group = str(
            _lt_base("'Start Location'")
            if location == "start"
            else _lt_base("'End Location'")
        )
        return str(
            _lt_base(
                "Warehouse of %(location_group)s should be in Romania",
                location_group=loc_group,
            )
        )

    @api.model
    def _l10n_ro_edi_stock_drop_foreign_counterparty_error(self, errors, data):
        """Drop the base "should be in Romania" error on the counterparty side.

        l10n_ro_edi_stock added that check inside the loop that resolves the
        address to either the warehouse partner (our own side) or
        ``data['partner_id']`` (the other side), so it fires on the
        counterparty too. For an intra-EU / import / export operation the
        counterparty is legitimately outside Romania - and this module's own
        BR-004/005/006 validation already *requires* it to be - so keeping the
        base error would make those notifications impossible to send.

        The check is left untouched for our own warehouse side and for
        national transports (operation 30), where it is correct.
        """
        op_type = data.get("l10n_ro_edi_stock_operation_type")
        if not op_type or is_national(op_type):
            return errors

        match data["picking_type_id"].code:
            case "outgoing":
                counterparty = "end"
            case "incoming":
                counterparty = "start"
            case _:
                return errors

        if data.get(f"l10n_ro_edi_stock_{counterparty}_loc_type") != "location":
            return errors

        spurious = self._l10n_ro_edi_stock_base_foreign_location_error(counterparty)
        return [error for error in errors if error != spurious]

    @api.model
    def _l10n_ro_edi_stock_validate_goods_data(self, data):
        """One readable line per product, listing everything ANAF would
        refuse for it (BR-206/207/208/218/020/029), with where to fix it."""
        picking = data.get("_picking_record")
        if not picking:
            return []
        op_type = data["l10n_ro_edi_stock_operation_type"]
        full = needs_goods_full_data(op_type)
        problems = {}
        for move in data["stock_move_ids"]:
            product = move.product_id
            missing = problems.setdefault(product.display_name, [])
            if full and not self._l10n_ro_edi_stock_get_codtarifar(product):
                missing.append(
                    self.env._("no tariff (NC8) code - set the Intrastat code")
                )
            net = picking._l10n_ro_edi_stock_compute_net_weight(move)
            gross = picking._l10n_ro_edi_stock_compute_gross_weight(move)
            if float_is_zero(gross, precision_digits=2):
                missing.append(self.env._("no weight - set the product Weight"))
            elif full and float_is_zero(net, precision_digits=2):
                missing.append(self.env._("no net weight - set the product Weight"))
            elif float_compare(gross, net, precision_digits=2) < 0:
                missing.append(
                    self.env._(
                        "gross weight %(g)s kg is below net weight %(n)s kg",
                        g=gross,
                        n=net,
                    )
                )
            if full:
                value = picking._l10n_ro_edi_stock_compute_value(move, op_type)
                if float_compare(value, 0.0, precision_digits=2) <= 0:
                    missing.append(
                        self.env._(
                            "value is 0 - check the price on the order line "
                            "or the eTransport price source"
                        )
                    )
        return [
            self.env._(
                "Product %(product)s: %(problems)s",
                product=name,
                problems="; ".join(dict.fromkeys(items)),
            )
            for name, items in problems.items()
            if items
        ]

    @api.model
    def _l10n_ro_edi_stock_validate_weights(self, data):
        # Merged into _l10n_ro_edi_stock_validate_goods_data (one line per
        # product); kept so overrides elsewhere keep working.
        return []

    @api.model
    def _l10n_ro_edi_stock_validate_doc_lines(self, picking):
        errors = []
        for line in picking.l10n_ro_edi_stock_document_line_ids:
            if not line.document_type:
                errors.append(
                    self.env._("Document type is missing on an eTransport line.")
                )
            elif line.document_type == "9999" and not line.remarks:
                errors.append(
                    self.env._(
                        "When document type is 'Other' (9999) the remarks field "
                        "is mandatory (BR-026)."
                    )
                )
            if not line.document_date:
                errors.append(
                    self.env._("Document date is missing on an eTransport line.")
                )
        return errors

    ################################################################################
    # Allow sending the notification before the transfer is validated
    ################################################################################

    # Transfer states the base already allows sending from; the remaining ones
    # (bar 'cancel') are what this module adds.
    _L10N_RO_EDI_STOCK_BASE_SEND_STATES = ("assigned", "done")

    @api.depends("l10n_ro_edi_stock_enable", "state", "l10n_ro_edi_stock_state")
    def _compute_l10n_ro_edi_stock_enable_send(self):
        # EXTENDS l10n_ro_edi_stock
        # The base allows sending from 'assigned' and 'done'. ANAF must be
        # notified *before* the goods are moved, so allow the earlier states
        # ('draft', 'waiting', 'confirmed') as well.
        res = super()._compute_l10n_ro_edi_stock_enable_send()
        for picking in self:
            if (
                picking.l10n_ro_edi_stock_enable
                and picking.state
                not in ("cancel", *self._L10N_RO_EDI_STOCK_BASE_SEND_STATES)
                and picking.l10n_ro_edi_stock_state in (False, "stock_sending_failed")
                and not picking._l10n_ro_edi_stock_get_last_document("stock_validated")
            ):
                picking.l10n_ro_edi_stock_enable_send = True
        return res

    @api.depends("batch_id.state", "batch_id.l10n_ro_edi_stock_state")
    def _compute_l10n_ro_edi_stock_enable(self):
        # EXTENDS l10n_ro_edi_stock
        # The base disables eTransport on *any* picking that sits in a batch,
        # so the notification can only ever go out on the batch itself - which
        # the base only lets you send once the batch has left 'draft'. This
        # module exists precisely to notify ANAF *before* the goods move, so a
        # picking has to stay sendable while its batch is still in progress.
        #
        # Re-enable it, but only while the batch itself carries no eTransport
        # document: as soon as the batch has been sent (or the batch is done)
        # the batch notification is the authoritative one and the picking must
        # not be able to file a second UIT for the same goods.
        res = super()._compute_l10n_ro_edi_stock_enable()
        for picking in self:
            if (
                not picking.l10n_ro_edi_stock_enable
                and picking.batch_id
                and picking.batch_id.state != "done"
                and not picking.batch_id.l10n_ro_edi_stock_state
                and picking.picking_type_code != "internal"
                and picking.company_id.account_fiscal_country_id.code == "RO"
            ):
                picking.l10n_ro_edi_stock_enable = True
        return res

    ################################################################################
    # Override template data computation
    ################################################################################

    @api.model
    def _l10n_ro_edi_stock_inject_batch_record(self, data):
        """Make the batch send flow reuse the picking enrichments.

        The batch flow reaches _l10n_ro_edi_stock_validate_data /
        _l10n_ro_edi_stock_get_template_data through these @api.model entry
        points on stock.picking. Those overrides only enrich the result when
        ``data["_picking_record"]`` is set (through the picking-only context),
        so inject the batch as that record: it gets the exact same stricter
        validation and template enrichment as a picking, by duck-typing the
        helpers in stock_picking_batch.py.
        """
        batch_id = self.env.context.get("l10n_ro_edi_stock_batch_id")
        if batch_id and not data.get("_picking_record"):
            data["_picking_record"] = self.env["stock.picking.batch"].browse(batch_id)

    def _l10n_ro_edi_stock_send_etransport_document(self, send_type: str):
        # Override: pass self via context so the override of
        # _l10n_ro_edi_stock_get_template_data can access the picking record
        # (price source, doc lines, previous notifications, post-outage flag).
        # Also stash send_type so the created document can be tagged with the
        # ANAF event type (NOT for an initial send, COR for a correction).
        self.ensure_one()
        return super(
            StockPicking,
            self.with_context(
                l10n_ro_edi_stock_extension_picking=self.id,
                l10n_ro_edi_stock_event_send_type=send_type,
            ),
        )._l10n_ro_edi_stock_send_etransport_document(send_type=send_type)

    def _l10n_ro_edi_stock_create_document_stock_sent(self, values):
        # EXTENDS l10n_ro_edi_stock: tag the document with the ANAF event type
        # so NOT (notification) and COR (correction) are distinguishable in the
        # eTransport Documents list (DEL/CON/MVH are tagged by the action wizard).
        document = super()._l10n_ro_edi_stock_create_document_stock_sent(values)
        send_type = self.env.context.get("l10n_ro_edi_stock_event_send_type")
        if send_type and not document.l10n_ro_edi_stock_event_type:
            document.l10n_ro_edi_stock_event_type = (
                "COR" if send_type == "amend" else "NOT"
            )
        return document

    def _l10n_ro_edi_stock_report_unhandled_document_state(self, state):
        # EXTENDS l10n_ro_edi_stock: the base only logs a chatter message for an
        # unrecognised ANAF status while the current 'stock_sent' document is
        # deleted by the fetch routine, so the transfer silently loses its
        # eTransport state. Persist a 'stock_sending_failed' document instead so
        # the status stays visible and the transfer can be retried/amended.
        self.ensure_one()
        current = self.l10n_ro_edi_stock_document_ids.filtered(
            lambda d: d.state == "stock_sent"
        ).sorted()[:1]
        if current:
            values = {
                "message": self.env._(
                    "Unhandled eTransport status returned by ANAF: %(state)s",
                    state=state,
                ),
                "l10n_ro_edi_stock_load_id": current.l10n_ro_edi_stock_load_id,
                "l10n_ro_edi_stock_uit": current.l10n_ro_edi_stock_uit,
            }
            if current.attachment:
                values["raw_xml"] = current.attachment.content.decode()
            self._l10n_ro_edi_stock_create_document_stock_sending_failed(values)
        return super()._l10n_ro_edi_stock_report_unhandled_document_state(state)

    @api.model
    def _l10n_ro_edi_stock_get_template_data(self, data: dict):
        picking_id = self.env.context.get("l10n_ro_edi_stock_extension_picking")
        if picking_id:
            data["_picking_record"] = self.browse(picking_id)
        self._l10n_ro_edi_stock_inject_batch_record(data)
        result = super()._l10n_ro_edi_stock_get_template_data(data=data)
        picking = data.get("_picking_record")
        if not picking:
            return result

        template = result["data"]
        op_type = data["l10n_ro_edi_stock_operation_type"]

        if picking._name == "stock.picking.batch":
            # The base builder derives the 'PF' commercial partner code from
            # ``self.l10n_ro_edi_stock_operation_type``, which is empty when the
            # batch path calls this @api.model method on the model recordset.
            # Re-derive it here from the data dict.
            partner_node = template["notificare"]["partenerComercial"]
            if (
                not partner_node.get("cod")
                and not data["partner_id"].commercial_partner_id.vat
                and op_type == "30"
            ):
                partner_node["cod"] = "PF"

        # ------- bunuriTransportate: rebuild with correct sources -------
        goods = []
        for move in data["stock_move_ids"]:
            product = move.product_id
            qty_in_decl_uom, decl_uom_code = picking._l10n_ro_edi_stock_get_qty_and_uom(
                move
            )
            net = picking._l10n_ro_edi_stock_compute_net_weight(move)
            gross = picking._l10n_ro_edi_stock_compute_gross_weight(move)
            if float_compare(gross, net, precision_digits=2) < 0:
                gross = net  # safety net for BR-020

            unit_value = picking._l10n_ro_edi_stock_compute_value(move, op_type)
            line_total_value = unit_value * qty_in_decl_uom
            entry = {
                "codScopOperatiune": data["l10n_ro_edi_stock_operation_scope"],
                "codTarifar": picking._l10n_ro_edi_stock_get_codtarifar(product),
                "denumireMarfa": (product.name or "")[:200],
                "cantitate": float_round(qty_in_decl_uom, precision_digits=2),
                "codUnitateMasura": decl_uom_code,
                "greutateNeta": float_round(net, precision_digits=2),
                "greutateBruta": float_round(gross, precision_digits=2),
                "valoareLeiFaraTva": float_round(line_total_value, precision_digits=2),
            }
            if not needs_goods_full_data(op_type):
                # For op. 60/70 codTarifar/greutateNeta/valoareLeiFaraTva are optional
                entry["codTarifar"] = entry["codTarifar"] or None
                if float_is_zero(entry["greutateNeta"], precision_digits=2):
                    entry["greutateNeta"] = None
                if float_is_zero(entry["valoareLeiFaraTva"], precision_digits=2):
                    entry["valoareLeiFaraTva"] = None
            goods.append(entry)
        template["notificare"]["bunuriTransportate"] = goods

        # ------- locations: street/number split -------
        for loc_key, loc_kind in (
            ("locStartTraseuRutier", "start"),
            ("locFinalTraseuRutier", "end"),
        ):
            loc_entry = template["notificare"].get(loc_key) or {}
            if loc_entry.get("location_type") != "location":
                continue
            partner = picking._l10n_ro_edi_stock_resolve_address_partner(
                loc_kind, op_type
            )
            if not partner:
                continue
            street_parts = picking._l10n_ro_edi_stock_split_street(partner.street or "")
            locatie = loc_entry.get("locatie") or {}
            locatie["denumireStrada"] = street_parts["denumireStrada"]
            if street_parts["numar"]:
                locatie["numar"] = street_parts["numar"]
            if partner.street2:
                locatie["alteInfo"] = partner.street2
            # ANAF Str* types have minLength 1: a blank value (e.g., a street2
            # saved as "") would render as alteInfo="" and fail XSD validation.
            # Set it to None so QWeb omits the attribute; the key must stay,
            # the base template reads data_*_loc['alteInfo'] with brackets.
            locatie = {
                k: None if (isinstance(v, str) and not v.strip()) else v
                for k, v in locatie.items()
            }
            loc_entry["locatie"] = locatie

        # ------- declPostAvarie -------
        if picking.l10n_ro_edi_stock_post_outage:
            template["declPostAvarie"] = "D"

        # ------- multiple transport documents -------
        if picking.l10n_ro_edi_stock_document_line_ids:
            template["notificare"]["documenteTransport"] = [
                {
                    "tipDocument": line.document_type,
                    "numarDocument": line.document_number or picking.name,
                    "dataDocument": line.document_date,
                    "observatii": line.remarks,
                }
                for line in picking.l10n_ro_edi_stock_document_line_ids
            ]
        else:
            # Keep the old single-dict template format; convert to a list to
            # simplify the Qweb template.
            single_doc = template["notificare"]["documenteTransport"]
            if isinstance(single_doc, dict):
                template["notificare"]["documenteTransport"] = [single_doc]

        # ------- notificareAnterioara -------
        if picking.l10n_ro_edi_stock_previous_ids:
            template["notificare"]["notificariAnterioare"] = [
                {
                    "uit": prev.uit,
                    "observatii": prev.remarks,
                    "refDeclarant": prev.declarant_ref,
                }
                for prev in picking.l10n_ro_edi_stock_previous_ids
            ]

        # ------- refDeclarant truncated to 50 chars (Str50 XSD) -------
        if template.get("refDeclarant"):
            template["refDeclarant"] = template["refDeclarant"][:50]

        # Expose the final template data so the batch flow can re-render the
        # actually-sent XML (the base batch amend re-stores the original
        # validated XML instead of the correction). See the batch extension's
        # _l10n_ro_edi_stock_create_document_stock_sent override.
        capture = self.env.context.get("l10n_ro_edi_stock_xml_capture")
        if capture is not None:
            capture["data"] = template

        return {"data": template}

    ################################################################################
    # New helpers - price source, quantity, weights, address, codTarifar
    ################################################################################

    def _l10n_ro_edi_stock_compute_value(self, move, op_type):
        """Return the valoareLeiFaraTva according to the configured price source.

        - auto: incoming -> cost (or PO line if the transfer is not validated),
                outgoing -> SO line price_unit (or list_price fallback).
        - explicit: cost / purchase / sale / list.
        Values are converted into RON (company currency) when the original
        is in a different currency.
        """
        self.ensure_one()
        company_currency = self.company_id.currency_id
        source = self.l10n_ro_edi_stock_price_source or "auto"
        if source == "auto":
            if is_outgoing(op_type) or (
                is_national(op_type) and self.picking_type_code == "outgoing"
            ):
                source = "sale"
            else:
                source = "cost"
        value = 0.0
        if source == "cost":
            value = self._l10n_ro_edi_stock_value_from_cost(move)
            if float_is_zero(value, precision_digits=2):
                value = self._l10n_ro_edi_stock_value_from_purchase(move)
        elif source == "purchase":
            value = self._l10n_ro_edi_stock_value_from_purchase(move)
            if float_is_zero(value, precision_digits=2):
                value = self._l10n_ro_edi_stock_value_from_cost(move)
        elif source == "sale":
            value = self._l10n_ro_edi_stock_value_from_sale(move)
            if float_is_zero(value, precision_digits=2):
                value = move.product_id.list_price
        elif source == "list":
            value = move.product_id.list_price

        # Convert to RON (company currency)
        product_currency = move.product_id.currency_id or company_currency
        if value and product_currency != company_currency:
            value = product_currency._convert(
                value,
                company_currency,
                self.company_id,
                self.scheduled_date or fields.Date.context_today(self),
            )
        return value

    def _l10n_ro_edi_stock_value_from_cost(self, move):
        """Average / standard cost from the product, or - when the transfer is
        validated - the accounting value of the move (stock.move.price_unit is
        in company currency after validation).
        """
        if self.state == "done" and move.price_unit:
            return abs(move.price_unit)
        return move.product_id.standard_price

    def _l10n_ro_edi_stock_value_from_purchase(self, move):
        po_line = move.purchase_line_id
        if po_line:
            currency = po_line.currency_id or po_line.order_id.currency_id
            company_currency = self.company_id.currency_id
            price = po_line.price_unit
            if currency and currency != company_currency:
                price = currency._convert(
                    price,
                    company_currency,
                    self.company_id,
                    po_line.order_id.date_order
                    or self.scheduled_date
                    or fields.Date.context_today(self),
                )
            return price
        return 0.0

    def _l10n_ro_edi_stock_value_from_sale(self, move):
        so_line = move.sale_line_id
        if so_line:
            currency = so_line.currency_id or so_line.order_id.currency_id
            company_currency = self.company_id.currency_id
            # SO price_unit is always net of taxes in Odoo
            price = so_line.price_unit
            if currency and currency != company_currency:
                price = currency._convert(
                    price,
                    company_currency,
                    self.company_id,
                    so_line.order_id.date_order
                    or self.scheduled_date
                    or fields.Date.context_today(self),
                )
            return price
        return 0.0

    def _l10n_ro_edi_stock_get_qty_and_uom(self, move):
        """Return a consistent (quantity, codUnitateMasura) pair.

        The official module emitted ``move.product_qty`` (quantity converted
        to the product base UoM) with the UNECE code of ``move.uom_id``,
        which was inconsistent. Here we emit both the quantity and the UNECE
        code in the same UoM (``move.uom_id``).
        """
        uom = move.uom_id or move.product_id.uom_id
        if move.state == "done" and "quantity" in move._fields:
            qty = move.quantity
        else:
            qty = move.product_uom_qty
        code = uom._get_unece_code() if uom else "H87"
        # ANAF accepts 2-3 character codes [A-Z0-9]
        if code and len(code) > 3:
            code = code[:3]
        return qty, code or "H87"

    def _l10n_ro_edi_stock_compute_net_weight(self, move):
        """Net weight = product weight * quantity in the product base UoM."""
        product = move.product_id
        qty_base = move.uom_id._compute_quantity(
            move.quantity if move.state == "done" else move.product_uom_qty,
            product.uom_id,
        )
        return (product.weight or 0.0) * qty_base

    def _l10n_ro_edi_stock_compute_gross_weight(self, move):
        """Gross weight = net weight + packaging weight.

        Packaging weight: for each unique package touched by move.move_lines
        add only once (shipping_weight - weight), or if shipping_weight is
        missing, fall back to package_type_id.base_weight (empty packaging).
        """
        net = self._l10n_ro_edi_stock_compute_net_weight(move)
        packaging_extra = 0.0
        seen_packages = set()
        for line in move.move_line_ids:
            pkg = line.result_package_id
            if not pkg or pkg.id in seen_packages:
                continue
            seen_packages.add(pkg.id)
            ship_w = pkg.shipping_weight or pkg.weight or 0.0
            # Difference between shipping_weight (loaded) and weight (empty)
            # is the packaging weight
            empty_w = pkg.package_type_id.base_weight if pkg.package_type_id else 0.0
            packaging_extra += max(empty_w, ship_w - (pkg.weight or 0.0))
        return net + packaging_extra

    def _l10n_ro_edi_stock_get_codtarifar(self, product):
        """Valid codTarifar (NC8/HS code): 4, 6 or 8 digits.

        Looks at product.product, then product.template, then the category.
        Returns None when no valid code is found (no 00000000 fallback).
        """
        if "intrastat_code_id" in product._fields and product.intrastat_code_id.code:
            code = re.sub(r"\D", "", product.intrastat_code_id.code)
            if re.fullmatch(r"\d{4}|\d{6}|\d{8}", code):
                return code
        # Fallback to product category if the field exists there
        if (
            "intrastat_code_id" in product.categ_id._fields
            and product.categ_id.intrastat_code_id.code
        ):
            code = re.sub(r"\D", "", product.categ_id.intrastat_code_id.code)
            if re.fullmatch(r"\d{4}|\d{6}|\d{8}", code):
                return code
        return None

    def _l10n_ro_edi_stock_resolve_address_partner(self, loc_kind, op_type):
        self.ensure_one()
        code = self.picking_type_id.code
        warehouse_partner = self.picking_type_id.warehouse_id.partner_id
        if code == "outgoing":
            return warehouse_partner if loc_kind == "start" else self.partner_id
        if code == "incoming":
            return warehouse_partner if loc_kind == "end" else self.partner_id
        # internal or other types - use warehouse for start, partner for end
        return warehouse_partner if loc_kind == "start" else self.partner_id

    @api.model
    def _l10n_ro_edi_stock_split_street(self, street):
        """Split "Calea Victoriei 12-14" -> denumireStrada="Calea Victoriei",
        numar="12-14". On parse failure, return the whole string as denumireStrada.
        """
        if not street:
            return {"denumireStrada": "", "numar": None}
        match = _STREET_NUMBER_PATTERN.match(street.strip())
        if not match:
            return {"denumireStrada": street.strip()[:100], "numar": None}
        nume = (match.group(1) or "").strip()
        nr = (match.group(2) or "").strip() or None
        rest = (match.group(3) or "").strip()
        denumire = (nume + (" " + rest if rest else "")).strip()
        return {
            "denumireStrada": (denumire or street.strip())[:100],
            "numar": nr[:20] if nr else None,
        }

    ################################################################################
    # Readable ANAF schema errors
    ################################################################################

    def _l10n_ro_edi_stock_create_document_stock_sending_failed(self, values):
        # EXTENDS l10n_ro_edi_stock: ANAF rejects a file that breaks the XSD with
        # the raw Xerces text (line/column, cvc-* code), which tells the user
        # nothing. Rewrite it as "which record, which field, what is wrong",
        # keeping the original text underneath for support.
        message = values.get("message")
        if message and "cvc-" in message and values.get("raw_xml"):
            explained = self._l10n_ro_edi_stock_explain_xsd_errors(
                message, values["raw_xml"]
            )
            if explained:
                values = dict(values, message=explained)
        return super()._l10n_ro_edi_stock_create_document_stock_sending_failed(values)

    def _l10n_ro_edi_stock_explain_xsd_errors(self, message, raw_xml):
        self.ensure_one()
        # Xerces often reports one problem twice at the same position (the
        # facet, then cvc-attribute.3 naming the attribute): merge them.
        grouped = {}
        for error in parse_xsd_errors(message):
            merged = grouped.setdefault((error["line"], error["col"]), dict(error))
            for key in ("attribute", "element", "value", "max_length"):
                if merged[key] is None:
                    merged[key] = error[key]
            if merged["kind"] in (None, INVALID) and error["kind"]:
                merged["kind"] = error["kind"]

        lines = []
        for error in grouped.values():
            if not error["kind"]:
                continue
            element = locate_element(raw_xml, error["line"])
            attribute = guess_attribute(error, element)
            where, field = self._l10n_ro_edi_stock_xsd_error_target(element, attribute)
            lines.append(self._l10n_ro_edi_stock_xsd_error_text(error, where, field))
        if not lines:
            return None
        return "\n".join(
            [*lines, "", self.env._("ANAF message: %(message)s", message=message)]
        )

    def _l10n_ro_edi_stock_xsd_error_text(self, error, where, field):
        params = {"where": where, "field": field, "value": error["value"]}
        if error["kind"] == EMPTY:
            return self.env._(
                '%(where)s: "%(field)s" is empty. Fill it in, or clear it '
                "completely if it is not needed.",
                **params,
            )
        if error["kind"] == MISSING:
            return self.env._('%(where)s: "%(field)s" is not filled in.', **params)
        if error["kind"] == TOO_LONG and error["max_length"]:
            return self.env._(
                '%(where)s: "%(field)s" is too long (%(value)s). ANAF accepts '
                "at most %(max)s characters.",
                max=error["max_length"],
                **params,
            )
        return self.env._(
            '%(where)s: "%(field)s" has a value ANAF does not accept: %(value)s.',
            **params,
        )

    def _l10n_ro_edi_stock_xsd_error_target(self, element, attribute):
        """(where, field label) of the record and field behind an attribute of
        the generated XML. Falls back to the XML names when not mapped."""
        self.ensure_one()

        def label(model, fname):
            field = self.env[model]._fields.get(fname) if model and fname else None
            if field:
                return field._description_string(self.env)
            return attribute or self.env._("a value")

        if element is None:
            return self.name, label(None, None)
        tag = element["tag"]

        if tag == "locatie":
            loc_kind = "start" if element["parent"] == "locStartTraseuRutier" else "end"
            partner = self._l10n_ro_edi_stock_resolve_address_partner(
                loc_kind, self.l10n_ro_edi_stock_operation_type
            )
            fname = {
                "codJudet": "state_id",
                "denumireLocalitate": "city",
                "denumireStrada": "street",
                "numar": "street",
                "codPostal": "zip",
                "alteInfo": "street2",
            }.get(attribute)
            if loc_kind == "start":
                where = self.env._(
                    "Start address (%(partner)s)", partner=partner.display_name
                )
            else:
                where = self.env._(
                    "Destination address (%(partner)s)", partner=partner.display_name
                )
            return where, label("res.partner", fname)

        if tag == "partenerComercial":
            partner = self.partner_id.commercial_partner_id
            fname = {"codTara": "country_id", "denumire": "name", "cod": "vat"}.get(
                attribute
            )
            return (
                self.env._("Commercial partner %(partner)s", partner=partner.name),
                label("res.partner", fname),
            )

        if tag == "dateTransport":
            carrier_fname = {
                "codTaraOrgTransport": "country_id",
                "codOrgTransport": "vat",
                "denumireOrgTransport": "name",
            }.get(attribute)
            if carrier_fname:
                carrier = self.l10n_ro_edi_stock_transport_partner_id
                return (
                    self.env._(
                        "Transport company %(partner)s (eTransport Carrier)",
                        partner=carrier.name,
                    ),
                    label("res.partner", carrier_fname),
                )
            fname = {
                "nrVehicul": "l10n_ro_edi_stock_vehicle_number",
                "nrRemorca1": "l10n_ro_edi_stock_trailer_1_number",
                "nrRemorca2": "l10n_ro_edi_stock_trailer_2_number",
                "dataTransport": "scheduled_date",
            }.get(attribute)
            return (
                self.env._("Transfer %(name)s", name=self.name),
                label("stock.picking", fname),
            )

        if tag == "bunuriTransportate":
            moves = self.move_ids
            move = moves[element["index"]] if element["index"] < len(moves) else None
            model, fname = {
                "codTarifar": ("product.product", "intrastat_code_id"),
                "denumireMarfa": ("product.product", "name"),
                "cantitate": ("stock.move", "quantity"),
                "codUnitateMasura": ("stock.move", "product_uom"),
                "greutateNeta": ("product.product", "weight"),
                "greutateBruta": ("product.product", "weight"),
                "valoareLeiFaraTva": (
                    "stock.picking",
                    "l10n_ro_edi_stock_price_source",
                ),
            }.get(attribute, (None, None))
            product = move.product_id.display_name if move else attribute
            return (
                self.env._(
                    "Product %(product)s (line %(line)s)",
                    product=product,
                    line=element["index"] + 1,
                ),
                label(model, fname),
            )

        if tag == "documenteTransport":
            return (
                self.env._("Transport document %(line)s", line=element["index"] + 1),
                label(None, None),
            )

        return self.env._("eTransport file, element %(tag)s", tag=tag), label(
            None, None
        )
