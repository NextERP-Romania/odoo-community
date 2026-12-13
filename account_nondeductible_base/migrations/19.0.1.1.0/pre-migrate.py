# Copyright 2026 NextERP Romania SRL
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo.tools.sql import column_exists, create_column


def migrate(cr, version):
    """The treatment of the VAT replaces the adjust VAT and self-invoice
    flags, which are now computed from it: fill it from them before the ORM
    sets its default and computes the flags again."""
    table = "account_nondeductible_situation"
    if not column_exists(cr, table, "adjust_vat") or column_exists(
        cr, table, "vat_treatment"
    ):
        return
    create_column(cr, table, "vat_treatment", "varchar")
    cr.execute(
        """
        UPDATE account_nondeductible_situation
           SET vat_treatment = CASE
                WHEN self_invoice THEN 'self_invoice'
                WHEN adjust_vat THEN 'nondeductible'
                ELSE 'deductible'
            END
        """
    )
