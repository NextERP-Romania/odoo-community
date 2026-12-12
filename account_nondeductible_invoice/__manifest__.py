# Copyright 2026 NextERP Romania SRL
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).
{
    "name": "Account Non Deductible Invoice",
    "version": "20.0.1.0.1",
    "category": "Accounting/Accounting",
    "license": "LGPL-3",
    "images": ["static/description/apps_icon.png"],
    "summary": "Non deductible situation on the vendor bill lines",
    "author": "NextERP Romania, Odoo Community Association (OCA)",
    "website": "https://www.nexterp.ro",
    "depends": ["account_nondeductible_base"],
    "data": ["views/account_move_views.xml"],
    "installable": True,
    "development_status": "Mature",
    "maintainers": ["feketemihai"],
}
