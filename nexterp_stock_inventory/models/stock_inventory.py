# Copyright (C) 2022 NextERP Romania SRL
# License AGPL-3.0 or later
# (https://www.odoo.com/documentation/user/16.0/legal/licenses/licenses.html#).


from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_is_zero


class StockInventory(models.Model):
    _name = "l10n.ro.stock.inventory"
    _description = "Stock Inventory"
    _order = "accounting_date desc"

    name = fields.Char(
        compute="_compute_name",
        store=True,
    )
    accounting_date = fields.Date(default=fields.Date.context_today, required=True)
    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
        required=True,
    )
    inventory_line_ids = fields.One2many(
        "l10n.ro.stock.inventory.line",
        "inventory_id",
    )
    inventory_lines_generated = fields.Boolean(default=False)
    location_ids = fields.Many2many(
        "stock.location",
        domain="[('usage', '=', 'internal')]",
    )
    product_ids = fields.Many2many(
        "product.product",
        domain="[('type', '=', 'consu')]",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("done", "Done"),
        ],
        default="draft",
    )
    currency_id = fields.Many2one(
        related="company_id.currency_id",
        store=True,
    )
    # Data printed on the inventory report (Proces verbal de inventariere)
    decision_number = fields.Char(
        help="Number of the decision appointing the inventory commission.",
    )
    commission_ids = fields.One2many(
        "l10n.ro.stock.inventory.commission",
        "inventory_id",
        string="Inventory Commission",
    )
    conclusions = fields.Text(
        help="Conclusions and proposals of the commission, printed at the "
        "end of the inventory report.",
    )
    surplus_value = fields.Monetary(
        compute="_compute_difference_values",
        help="Total value of the positive differences (surpluses).",
    )
    shortage_value = fields.Monetary(
        compute="_compute_difference_values",
        help="Total value of the negative differences (shortages), as a "
        "positive amount.",
    )
    difference_value = fields.Monetary(
        compute="_compute_difference_values",
        help="Net value of the inventory differences: surpluses less shortages.",
    )

    @api.depends("inventory_line_ids.inventory_diff_value")
    def _compute_difference_values(self):
        for inventory in self:
            values = inventory.inventory_line_ids.mapped("inventory_diff_value")
            surplus = sum(value for value in values if value > 0)
            shortage = -sum(value for value in values if value < 0)
            inventory.surplus_value = surplus
            inventory.shortage_value = shortage
            inventory.difference_value = surplus - shortage

    @api.depends("accounting_date")
    def _compute_name(self):
        for inventory in self:
            inventory.name = f"Inventory - {inventory.accounting_date}"

    # Fields that make up the stocktaking itself: frozen once it is validated.
    _LOCKED_FIELDS = {
        "accounting_date",
        "company_id",
        "location_ids",
        "product_ids",
        "inventory_line_ids",
        "inventory_lines_generated",
    }

    def _check_draft(self):
        if any(inventory.state != "draft" for inventory in self):
            raise UserError(
                self.env._(
                    "A validated inventory can no longer be changed: its count "
                    "has already been written into the stock."
                )
            )

    def write(self, vals):
        if self._LOCKED_FIELDS.intersection(vals) or (
            "state" in vals and vals["state"] != "done"
        ):
            self._check_draft()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_done(self):
        if any(inventory.state == "done" for inventory in self):
            raise UserError(
                self.env._(
                    "A validated inventory cannot be deleted: it is the document "
                    "behind the stock adjustments it generated."
                )
            )

    def action_validate_inventory(self):
        self = self.with_context(nexterp_skip_inventory=True)
        self.ensure_one()
        inventory = self
        inventory._check_draft()
        lines = inventory.inventory_line_ids.filtered(lambda line: not line.is_extra)
        extra_lines = inventory.inventory_line_ids - lines
        extra_lines._check_extra_lines()
        for line in lines.filtered(lambda line: not line.quant_id):
            # quants with nothing on hand are cleaned up by the scheduler
            line.quant_id = line._get_or_create_quant(
                line.location_id, line.product_id, line.product_lot_id
            )
        for line in lines:
            quant = line.quant_id.with_context(inventory_mode=True)
            # the count on the document is authoritative, even when goods have
            # moved since it was made (what Odoo calls an outdated quant)
            quant.write(
                {
                    "accounting_date": inventory.accounting_date,
                    "inventory_quantity": line.inventory_quantity,
                }
            )
            quant.inventory_diff_quantity = quant.inventory_quantity - quant.quantity
            line.write(
                {
                    "value": quant._nexterp_book_value(),
                    "quantity": quant.quantity,
                    "inventory_diff_quantity": line.inventory_quantity - quant.quantity,
                }
            )
            line._update_diff_values()
        # a surplus comes in at the price written on its line
        prices = {line.quant_id.id: line.standard_price for line in lines}
        quants = lines.quant_id.with_context(
            inventory_mode=True, nexterp_inventory_prices=prices
        )
        quants._apply_inventory()
        quants.inventory_quantity_set = False
        for line in lines:
            line.inventory_value = line.quant_id._nexterp_book_value()
            line.inventory_diff_value = line.inventory_value - line.value
        extra_lines._apply_extra_surplus()
        inventory.state = "done"

    def _report_lines(self):
        """Lines with a difference, sorted the way they are printed.

        The inventory report only lists the products whose counted quantity
        differs from the quantity on hand; the lines that merely confirm the
        stock are summarised by the totals.
        """
        self.ensure_one()
        precision = self.env["decimal.precision"].precision_get("Product Unit")
        lines = self.inventory_line_ids.filtered(
            lambda line: not float_is_zero(
                line.inventory_diff_quantity, precision_digits=precision
            )
        )
        return lines.sorted(
            lambda line: (
                line.location_id.complete_name or "",
                line.product_id.display_name or "",
            )
        )

    def _report_summary_by_location(self):
        """Per-location totals of the differences, for the report summary.

        :return: list of dicts with the location, the surplus value, the
            shortage value (positive) and the net difference.
        """
        self.ensure_one()
        summary = {}
        for line in self._report_lines():
            values = summary.setdefault(
                line.location_id,
                {"location": line.location_id, "surplus": 0.0, "shortage": 0.0},
            )
            value = line._report_diff_value()
            if value > 0:
                values["surplus"] += value
            else:
                values["shortage"] -= value
        for values in summary.values():
            values["difference"] = values["surplus"] - values["shortage"]
        return sorted(
            summary.values(), key=lambda values: values["location"].complete_name or ""
        )

    def _report_totals(self):
        """Surplus, shortage and net of the printed document.

        Built from the printed value of each line rather than from the cost
        totals of the form: a location that carries its goods at another
        value - a shop holding them at shelf price - prints that value, and
        the tables have to add up to what they show.
        """
        self.ensure_one()
        surplus = shortage = 0.0
        for line in self._report_lines():
            value = line._report_diff_value()
            if value > 0:
                surplus += value
            else:
                shortage -= value
        return {
            "surplus": surplus,
            "shortage": shortage,
            "difference": surplus - shortage,
        }

    def action_print_inventory_report(self):
        return self.env.ref(
            "nexterp_stock_inventory.action_report_stock_inventory"
        ).report_action(self)

    def _report_inventory_value(self, line):
        """Inventory value printed on the inventory list: the booked one once
        validated, an estimate (counted quantity x unit price) before."""
        self.ensure_one()
        if self.state == "done":
            return line.inventory_value
        return line.currency_id.round(line.inventory_quantity * line.standard_price)

    def action_generate_inventory_lines(self, quants=False):
        """
        Generate inventory lines based on the current stock quants.

        :param quants: Optional recordset of stock.quant to process. If provided,
            inventory lines will be generated only for these quants.
            Otherwise, quants are automatically fetched from:
                - All internal locations of the current company, or
                - The locations explicitly selected on the inventory.
            If products are specified on the inventory, only quants
            matching those products are considered.

        Behavior:
            - The method can be safely called multiple times while the inventory
            is in 'draft' state.
            - It does NOT create duplicate lines for quants that already have
            corresponding inventory lines.
            - It creates new inventory lines only for newly discovered quants.
            - Existing lines are preserved.

        Data synchronization:
            - Inventory lines are initialized with the current quant data
            (quantity, inventory quantity, difference, and value).
            - The actual stock quantities are NOT updated at this stage.
            They are only applied when the inventory is validated.

        Rationale:
            The separation between line generation and validation allows the system
            to preserve the original on-hand quantities. This makes it possible to
            accurately compute and track the difference between:
                - The theoretical (on-hand) quantity before validation, and
                - The counted quantity entered during the inventory process.
        """
        self.ensure_one()
        inventory = self
        inventory._check_draft()
        if not inventory.location_ids:
            locations = self.env["stock.location"].search(
                [
                    ("usage", "=", "internal"),
                    ("company_id", "=", inventory.company_id.id),
                ]
            )
        else:
            locations = inventory.location_ids
        if not quants:
            quants_domain = [
                ("location_id", "in", locations.ids),
                ("company_id", "=", inventory.company_id.id),
            ]
            if inventory.product_ids:
                quants_domain.append(("product_id", "in", inventory.product_ids.ids))
            quants = self.env["stock.quant"].search(quants_domain)

        inventory_quants = inventory.inventory_line_ids.mapped("quant_id")
        inventory_line_vals = []
        for line in inventory.inventory_line_ids:
            line.write(
                {
                    "value": line.quant_id._nexterp_book_value(),
                    "quantity": line.quant_id.quantity,
                    "inventory_diff_quantity": line.inventory_quantity
                    - line.quant_id.quantity,
                }
            )
            line._update_diff_values()
        for quant in quants:
            if quant in inventory_quants:
                # if the quant already has an inventory line, we skip it
                # because we don't want to create duplicate lines for the same quant
                continue
            # if quant doesn't exist in inventory lines,
            # we create and update inventory_line_ids accordingly
            inventory_line_vals.append(
                {
                    "inventory_id": inventory.id,
                    "location_id": quant.location_id.id,
                    "product_id": quant.product_id.id,
                    "product_lot_id": quant.lot_id.id,
                    "quant_id": quant.id,
                    "value": quant._nexterp_book_value(),
                    "inventory_quantity": quant.inventory_quantity,
                    "inventory_diff_quantity": quant.inventory_diff_quantity,
                    "quantity": quant.quantity,
                    "standard_price": quant.product_id.standard_price,
                }
            )
        new_lines = self.env["l10n.ro.stock.inventory.line"].create(inventory_line_vals)
        for line in new_lines:
            line._update_diff_values()
        inventory.inventory_lines_generated = True
        inventory_quants = inventory.inventory_line_ids.mapped("quant_id")
        inventory_quants_zero = inventory_quants.filtered(
            lambda q: q.inventory_quantity == 0
        )
        inventory_quants_zero.with_context(inventory_mode=True).inventory_quantity = 0

    def action_clear_inventory_lines(self):
        self.ensure_one()
        inventory = self
        inventory._check_draft()
        inventory.inventory_line_ids.mapped(
            "quant_id"
        ).action_clear_inventory_quantity()
        inventory.inventory_line_ids.unlink()
        inventory.inventory_lines_generated = False


class StockInventoryLine(models.Model):
    _name = "l10n.ro.stock.inventory.line"
    _description = "Stock Inventory Line"
    _order = "inventory_id, location_id, product_id"

    company_id = fields.Many2one(
        related="inventory_id.company_id",
        store=True,
    )
    currency_id = fields.Many2one(
        related="company_id.currency_id",
        store=True,
    )
    inventory_id = fields.Many2one(
        "l10n.ro.stock.inventory", required=True, ondelete="cascade", index=True
    )
    state = fields.Selection(
        related="inventory_id.state",
        store=True,
    )
    accounting_date = fields.Date(
        related="inventory_id.accounting_date",
        store=True,
    )
    quant_id = fields.Many2one("stock.quant")
    # stored from the product: a validated line keeps its unit even after the
    # quant it counted has been cleaned up
    product_uom_id = fields.Many2one(
        string="UoM", related="product_id.uom_id", store=True
    )
    inventory_quantity = fields.Float(string="Counted Quantity")
    inventory_diff_quantity = fields.Float(string="Difference", readonly=True)
    quantity = fields.Float(string="On Hand Quantity", readonly=True)
    standard_price = fields.Float(
        string="Price",
        digits="Product Price",
        help="Unit price a surplus comes in at; by default the cost of the "
        "product. A shortage always goes out at cost.",
    )
    is_extra = fields.Boolean(
        string="Extra Surplus",
        readonly=True,
        help="A further surplus of a product already counted on the document, "
        "at its own price. It comes in as a separate move, on top of the count "
        "of the product's line.",
    )
    value = fields.Monetary(readonly=True)
    inventory_value = fields.Monetary(readonly=True)
    inventory_diff_value = fields.Monetary(
        readonly=True,
        help="Value of the difference, filled as soon as the quantity is "
        "counted and replaced by the value actually booked once the "
        "inventory is validated. A surplus is valued at the current cost, a "
        "shortage at the FIFO layers it consumes or at the standard / "
        "average price, so the figure does not move on validation.",
    )
    location_id = fields.Many2one(
        "stock.location",
        domain="[('usage', '=', 'internal')]",
        required=True,
    )
    product_id = fields.Many2one(
        "product.product",
        domain="[('type', '=', 'consu')]",
        required=True,
    )
    product_lot_id = fields.Many2one(
        "stock.lot", domain="[('product_id', '=', product_id)]"
    )

    _unique_inventory_line = models.Constraint(
        "unique(inventory_id, quant_id)",
        "Only one inventory line allowed per quant.",
    )

    # _sql_constraints = [
    #     (
    #         "unique_inventory_line",
    #         "UNIQUE(inventory_id, quant_id)",
    #         "Only one inventory line per quant.",
    #     ),
    # ]

    def _update_diff_values(self):
        """Fill in the valuation of the counted difference.

        Everything that values a difference goes through this one hook, so a
        module carrying more than the cost - the retail markup and the
        deferred VAT, for instance - fills its own columns at the same
        moments: when the lines are generated, when the count is edited and
        just before the adjustment is booked.
        """
        for line in self:
            line.inventory_diff_value = line._get_diff_value()

    def _get_diff_value(self):
        """Value the counted difference the way the adjustment will book it.

        This mirrors `stock.move._compute_value()`: a surplus comes in at the
        current cost, a shortage goes out at the FIFO layers it consumes when
        the product is costed that way, and at the standard / average price
        otherwise. Lot valuation is honoured when the product uses it. The
        estimate is therefore the amount the validation writes in
        `inventory_diff_value`, so the report shows the same figure before
        and after the inventory is validated.
        """
        self.ensure_one()
        quantity = self.inventory_diff_quantity
        if not quantity:
            return 0.0
        product = self.product_id
        lot = self.product_lot_id if product.lot_valuated else self.env["stock.lot"]
        if quantity < 0 and product.cost_method == "fifo":
            if lot or not product.lot_valuated:
                return -product._get_fifo_value(-quantity, lot=lot or None)
        price = lot.standard_price if lot else product.standard_price
        return quantity * price

    def _report_diff_value(self):
        """Value of the difference as the inventory report prints it.

        The booked cost difference, unless the goods are carried at another
        value - a shop holds them at shelf price, where the difference the
        shop answers for is the one on 371 - in which case the document is
        drawn at that value instead.
        """
        self.ensure_one()
        return self.inventory_diff_value

    def _report_unit_value(self):
        """Unit value that makes the printed difference add up.

        The standard price is the product's current cost, which under FIFO is
        rarely what the consumed layers cost, so the report prints the unit
        value implied by the difference instead.
        """
        self.ensure_one()
        if self.inventory_diff_quantity:
            return self._report_diff_value() / self.inventory_diff_quantity
        return self.standard_price

    @api.model
    def _get_or_create_quant(self, location, product, lot):
        quant = self.env["stock.quant"].search(
            [
                ("location_id", "=", location.id),
                ("product_id", "=", product.id),
                ("lot_id", "=", lot.id),
            ],
            limit=1,
        )
        if not quant:
            quant = (
                self.env["stock.quant"]
                .with_context(inventory_mode=True)
                .create(
                    {
                        "location_id": location.id,
                        "product_id": product.id,
                        "lot_id": lot.id,
                        "inventory_quantity": 0,
                    }
                )
            )
        return quant

    def _counted_already(self, vals):
        return bool(
            self.search_count(
                [
                    ("inventory_id", "=", vals["inventory_id"]),
                    ("location_id", "=", vals["location_id"]),
                    ("product_id", "=", vals["product_id"]),
                    ("product_lot_id", "=", vals.get("product_lot_id") or False),
                    ("is_extra", "=", False),
                ],
                limit=1,
            )
        )

    def _check_extra_lines(self):
        for line in self:
            if line.product_id.uom_id.compare(line.inventory_quantity, 0) <= 0:
                raise UserError(
                    self.env._(
                        "The extra surplus line of %(product)s needs a quantity "
                        "found in surplus.",
                        product=line.product_id.display_name,
                    )
                )

    def _apply_extra_surplus(self):
        """Bring each extra surplus in as its own move, at its own price."""
        for line in self:
            inventory = line.inventory_id
            quant = line._get_or_create_quant(
                line.location_id, line.product_id, line.product_lot_id
            )
            source = line.product_id.with_company(
                inventory.company_id
            ).property_stock_inventory
            quant = quant.with_context(
                nexterp_inventory_prices={quant.id: line.standard_price},
                inventory_name=inventory.name,
                force_period_date=inventory.accounting_date,
            )
            values = quant._get_inventory_move_values(
                line.inventory_quantity, source, line.location_id
            )
            move = (
                self.env["stock.move"]
                .with_context(
                    inventory_mode=False, force_period_date=inventory.accounting_date
                )
                .create(values)
            )
            move._action_done()
            line.write(
                {
                    "quant_id": False,
                    "inventory_value": move.value,
                    "inventory_diff_value": move.value,
                }
            )

    @api.constrains("product_id", "product_lot_id", "inventory_quantity")
    def _check_lot_for_tracked_product(self):
        # Adjustments made straight on the quants follow Odoo's own rules.
        if self.env.context.get("nexterp_inventory_from_quant"):
            return
        for line in self:
            # Counting down a quant that already has no lot is tolerated (Odoo
            # allows such quants); bringing goods in without a lot is not.
            if (
                line.product_id.tracking
                and not line.product_lot_id
                and line.product_id.uom_id.compare(
                    line.inventory_quantity, line.quant_id.quantity
                )
                > 0
            ):
                raise ValidationError(
                    self.env._(
                        "Product %(product)s is tracked by lot/serial number: "
                        "the inventory line needs one.",
                        product=line.product_id.display_name,
                    )
                )

    def _check_inventory_draft(self):
        if any(line.inventory_id.state == "done" for line in self):
            raise UserError(
                self.env._(
                    "The lines of a validated inventory can no longer be changed."
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        """
        Add possibility to create stock.quant directly from inventory line creation,
        in case quant doesn't exist for the given location/product/lot.
        """
        inventories = self.env["l10n.ro.stock.inventory"].browse(
            [vals["inventory_id"] for vals in vals_list if vals.get("inventory_id")]
        )
        inventories._check_draft()
        for vals in vals_list:
            if vals.get("product_id") and "standard_price" not in vals:
                vals["standard_price"] = (
                    self.env["product.product"]
                    .browse(vals["product_id"])
                    .standard_price
                )
            if (
                not vals.get("quant_id")
                and vals.get("inventory_id")
                and vals.get("location_id")
                and vals.get("product_id")
                and self._counted_already(vals)
            ):
                # the product is already on the document: this one is a
                # further surplus at its own price
                vals["is_extra"] = True
                vals["inventory_diff_quantity"] = vals.get("inventory_quantity", 0.0)
                continue
            if (
                not vals.get("quant_id")
                and vals.get("location_id")
                and vals.get("product_id")
            ):
                quant = self._get_or_create_quant(
                    self.env["stock.location"].browse(vals["location_id"]),
                    self.env["product.product"].browse(vals["product_id"]),
                    self.env["stock.lot"].browse(vals.get("product_lot_id") or []),
                )
                vals["quant_id"] = quant.id
        return super().create(vals_list)

    def write(self, vals):
        self._check_inventory_draft()
        if {"location_id", "product_id", "product_lot_id", "quant_id"}.intersection(
            vals
        ):
            for line in self.filtered("quant_id"):
                quant = line.quant_id
                if (
                    vals.get("location_id", quant.location_id.id)
                    != quant.location_id.id
                    or vals.get("product_id", quant.product_id.id)
                    != quant.product_id.id
                    or (vals.get("product_lot_id", quant.lot_id.id) or False)
                    != (quant.lot_id.id or False)
                    or vals.get("quant_id", quant.id) != quant.id
                ):
                    raise UserError(
                        self.env._(
                            "The location, product and lot of an inventory line "
                            "come from the quant it counts and cannot be changed; "
                            "delete the line and add a new one instead."
                        )
                    )
        res = super().write(vals)
        if "inventory_quantity" in vals:
            for line in self.filtered("is_extra"):
                line.inventory_diff_quantity = line.inventory_quantity
            for line in self.filtered(lambda line: not line.is_extra):
                quant = line.quant_id.with_context(inventory_mode=True)
                quant.inventory_quantity = line.inventory_quantity
                line.quantity = quant.quantity
                line.inventory_diff_quantity = quant.inventory_diff_quantity
                line._update_diff_values()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_done(self):
        self._check_inventory_draft()


class StockInventoryCommission(models.Model):
    _name = "l10n.ro.stock.inventory.commission"
    _description = "Stock Inventory Commission Member"
    _order = "inventory_id, sequence, id"

    inventory_id = fields.Many2one(
        "l10n.ro.stock.inventory",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    user_id = fields.Many2one("res.users")
    name = fields.Char(
        compute="_compute_name",
        store=True,
        readonly=False,
        required=True,
    )
    job_position = fields.Char()
    role = fields.Selection(
        selection=[
            ("chairman", "Chairman"),
            ("member", "Member"),
            ("stock_keeper", "Stock Keeper"),
        ],
        default="member",
        required=True,
    )

    @api.depends("user_id")
    def _compute_name(self):
        for member in self:
            if member.user_id:
                member.name = member.user_id.name
