# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/20.0/legal/licenses/licenses.html#).


def post_init_hook(env):
    env["l10n.ro.retail.price.change"]._l10n_ro_gapless_sequences()
