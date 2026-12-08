# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).
"""The non deductible percent of the vehicles becomes a situation.

Before 19.0.2.0.0 a vehicle had a non deductible percent (50 / 100) and a
non deductible tax, copied onto the goods issued to it for the old
``l10n_ro_nondeductible_vat``. The situations of ``account_nondeductible``
replace both. The old columns stay in the table and are read here.

End migration: the Romanian situations are created by the end migrations
of ``l10n_ro_nondeductible_vat`` 19.0.2, which this module no longer
depends on. Their setup is idempotent, so it is run here first.
"""

import logging

from odoo import SUPERUSER_ID, api
from odoo.tools.sql import column_exists

_logger = logging.getLogger(__name__)

# Old percent -> Romanian standard situation (l10n_ro_nondeductible_vat).
SITUATIONS = {"50": "situation_car_mixed", "100": "situation_personal_use"}


def _situation(env, company, percent):
    situation = env["account.nondeductible.situation"].with_context(active_test=False)
    if hasattr(company, "_l10n_ro_nd_get"):
        found = company._l10n_ro_nd_get(situation._name, SITUATIONS[percent])
        if found:
            return found
    if "vat_nondeductible_percent" in situation._fields:
        return situation.search(
            [
                ("company_id", "=", company.id),
                ("vat_nondeductible_percent", "=", float(percent)),
                ("self_invoice", "=", False),
            ],
            limit=1,
        )
    return situation


def migrate(cr, version):
    if not version:
        return
    if not column_exists(cr, "fleet_vehicle", "l10n_ro_nondeductible_percent"):
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    cr.execute(
        """
        SELECT id, company_id, l10n_ro_nondeductible_percent
          FROM fleet_vehicle
         WHERE l10n_ro_nondeductible_percent IN ('50', '100')
           AND nondeductible_situation_id IS NULL
        """
    )
    rows = cr.fetchall()
    companies = env["res.company"].browse({row[1] for row in rows if row[1]})
    if hasattr(companies, "_l10n_ro_nondeductible_setup"):
        companies._l10n_ro_nondeductible_setup()
    vehicles = env["fleet.vehicle"].with_context(active_test=False)
    missing = []
    for vehicle_id, company_id, percent in rows:
        company = env["res.company"].browse(company_id)
        situation = _situation(env, company, percent) if company else False
        if not situation:
            missing.append(vehicle_id)
            continue
        vehicles.browse(vehicle_id).nondeductible_situation_id = situation
    # The flag is now computed from the situation.
    vehicles.flush_model()
    cr.execute(
        """
        UPDATE fleet_vehicle
           SET not_deductible = nondeductible_situation_id IS NOT NULL
        """
    )
    vehicles.invalidate_model(["not_deductible"])
    if missing:
        _logger.warning(
            "nexterp_vehicle_costs: no non deductible situation for the "
            "vehicles %s (percent 50 / 100): set it on the vehicle.",
            missing,
        )
    _logger.info(
        "nexterp_vehicle_costs: %s vehicles moved to a non deductible situation.",
        len(rows) - len(missing),
    )
