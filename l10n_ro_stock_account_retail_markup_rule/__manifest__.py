# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

{
    "name": "Romania - Retail Minimum Markup Rules",
    "version": "19.0.1.1.0",
    "category": "Localization",
    "countries": ["ro"],
    "summary": "Romania - Minimum markup rules per zone, supplier, category "
    "and product, with price change requests blocking receipts",
    "author": "NextERP Romania",
    "website": "https://www.nexterp.ro",
    "depends": [
        "mail",
        "l10n_ro_stock_account_retail_price_change",
    ],
    "license": "AGPL-3",
    "images": ["static/description/apps_icon.png"],
    "data": [
        "security/ir.model.access.csv",
        "views/retail_zone_view.xml",
        "views/retail_markup_rule_view.xml",
        "views/retail_price_change_view.xml",
        "views/stock_warehouse_view.xml",
        "views/stock_picking_view.xml",
        "views/menus.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "auto_install": False,
    "development_status": "Beta",
    "maintainers": ["feketemihai"],
}
