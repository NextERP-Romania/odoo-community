# Copyright 2027 NextERP Romania SRL
# License OPL-1.0 or later
# (https://www.odoo.com/documentation/user/19.0/legal/licenses/licenses.html#).

{
    "name": "NextERP - Analytic Distribution Models by Warehouse",
    "version": "19.0.1.0.0",
    "summary": """Match analytic distribution models by warehouse.""",
    "category": "Accounting/Analytic",
    "author": "NextERP Romania",
    "website": "https://www.nexterp.ro",
    "support": "odoo_apps@nexterp.ro",
    "license": "OPL-1",
    "images": ["static/description/apps_icon.png"],
    "currency": "EUR",
    "depends": ["stock_account"],
    "data": [
        "views/account_analytic_distribution_model_views.xml",
    ],
    "development_status": "Beta",
    "installable": True,
    "auto_install": False,
    "application": False,
    "maintainers": ["feketemihai"],
}
