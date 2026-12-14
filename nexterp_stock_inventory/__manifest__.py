# Copyright (C) 2022 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/15.0/legal/licenses/licenses.html#).

{
    "name": "NextERP - Stock Inventory",
    "summary": "Stock Inventory",
    "version": "19.0.1.3.0",
    "license": "AGPL-3",
    "images": ["static/description/apps_icon.png"],
    "category": "Generic Modules/Stock",
    "author": "NextERP Romania",
    "website": "https://www.nexterp.ro",
    "depends": [
        "stock_account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/stock_inventory_line_report_view.xml",
        "views/stock_inventory_view.xml",
        "report/stock_inventory_report.xml",
    ],
    "installable": True,
    "development_status": "Mature",
    "maintainers": ["feketemihai"],
}
