# Copyright (C) 2026 NextERP Romania
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The CIUS-RO length limits moved to l10n_ro_edi_extension_limits.

    The module is auto_install, but that only fires when its dependency is
    installed, so databases that already have l10n_ro_edi_extension would
    lose the limits: install it now.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["ir.module.module"].search(
        [("name", "=", "l10n_ro_edi_extension_limits"), ("state", "=", "uninstalled")]
    ).button_install()
