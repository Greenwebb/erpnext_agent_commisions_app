import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, formatdate, get_first_day, getdate, nowdate

from tigress_agents_commissions.utils.commission import (
    calculate_super_commission,
    calculate_super_plus_commission,
)
from tigress_agents_commissions.utils.config import (
    COMMISSION_TYPE_SUPER,
    COMMISSION_TYPE_SUPER_PLUS,
    get_agent_type_row_by_salary_structure,
    get_payroll_config_or_throw,
    validate_salary_component_mappings,
)
from tigress_agents_commissions.utils.hrms import (
    is_doctype_available,
    is_employee_assigned_salary_structure,
    is_hrms_installed,
)


class MonthlyPerformancevsTarget(Document):
    def validate(self):
        self._ensure_hrms_ready()
        self._normalize_month()
        self._set_payroll_month_label()
        self._set_status()
        self._ensure_salary_structure()
        self._validate_month_not_future()
        config = get_payroll_config_or_throw()
        agent_type_row = self._get_agent_type_row()
        self._ensure_performance_agent_type(agent_type_row)
        validate_salary_component_mappings(config, agent_type_row=agent_type_row)
        self._enforce_unique_record()
        self._validate_rows()
        self._set_computed_fields(config, agent_type_row)

    def on_submit(self):
        config = get_payroll_config_or_throw()
        agent_type_row = self._get_agent_type_row()
        self._ensure_performance_agent_type(agent_type_row)
        self._set_status(status="Submitted")
        self._set_computed_fields(config, agent_type_row)

    def _ensure_hrms_ready(self):
        if not is_hrms_installed():
            frappe.throw(
                _("HRMS is not installed. Tigress Agents Commissions requires HRMS.")
            )

        if not is_doctype_available("Salary Structure Assignment"):
            frappe.throw(_("Salary Structure Assignment is not available."))

    def _normalize_month(self):
        if not self.month:
            self.month = get_first_day(getdate(nowdate()))
            return

        month_date = getdate(self.month)
        self.month = get_first_day(month_date)

    def _set_payroll_month_label(self):
        if not self.month:
            return
        try:
            self.payroll_month = formatdate(self.month, "MMMM yyyy")
        except Exception:
            self.payroll_month = None

    def _set_status(self, status=None):
        if status:
            self.status = status
            return
        if self.docstatus == 1:
            self.status = "Submitted"
        else:
            self.status = "Draft"

    def _ensure_salary_structure(self):
        if not self.salary_structure:
            frappe.throw(_("Salary Structure is required."))

    def _validate_month_not_future(self):
        if not self.month:
            return
        current_month = get_first_day(getdate(nowdate()))
        if self.month > current_month:
            frappe.throw(_("Cannot enter data for future months."))

    def _enforce_unique_record(self):
        if not self.salary_structure or not self.month:
            return

        existing = frappe.db.get_value(
            "Monthly Performance vs Target",
            {
                "salary_structure": self.salary_structure,
                "month": self.month,
                "docstatus": ["!=", 2],
                "name": ["!=", self.name],
            },
            "name",
        )
        if existing:
            message = _(
                "Monthly Performance vs Target already exists for {0} ({1})."
            ).format(self.salary_structure, self.month)
            frappe.throw(message)

    def _get_agent_type_row(self):
        if not self.salary_structure:
            return None
        return get_agent_type_row_by_salary_structure(self.salary_structure)

    def _ensure_performance_agent_type(self, agent_type_row):
        if not agent_type_row:
            frappe.throw(_("Agent Type Setup is missing for this Salary Structure."))
        if agent_type_row.commission_type not in (
            COMMISSION_TYPE_SUPER,
            COMMISSION_TYPE_SUPER_PLUS,
        ):
            frappe.throw(
                _(
                    "Monthly Performance vs Target is only for SUPER agent types. "
                    "Selected agent type is {0}."
                ).format(agent_type_row.agent_type_code)
            )

    def _validate_rows(self):
        if not self.performance_data:
            frappe.throw(_("At least one performance entry is required."))

        seen = set()
        duplicates = set()
        missing_rows = []
        invalid_assignments = []
        invalid_targets = False
        invalid_actuals = False

        for row in self.performance_data:
            if not row.employee:
                missing_rows.append(row.idx)
                continue

            if row.employee in seen:
                duplicates.add(row.employee)
            seen.add(row.employee)

            if not frappe.db.exists("Employee", row.employee):
                invalid_assignments.append(row.employee)
            elif self.salary_structure and self.month:
                if not is_employee_assigned_salary_structure(
                    row.employee, self.salary_structure, self.month
                ):
                    invalid_assignments.append(row.employee)

            if flt(row.target_volume) <= 0:
                invalid_targets = True
            if flt(row.actual_volume) < 0:
                invalid_actuals = True

            if row.employee and not row.employee_name:
                row.employee_name = frappe.db.get_value(
                    "Employee", row.employee, "employee_name"
                )

        if missing_rows:
            frappe.throw(
                _("Missing employees in rows: {0}.").format(
                    ", ".join(str(idx) for idx in missing_rows)
                )
            )

        if duplicates:
            frappe.throw(
                _("Duplicate employees found: {0}.").format(", ".join(sorted(duplicates)))
            )

        if invalid_assignments:
            frappe.throw(
                _(
                    "Employees not assigned to the selected Salary Structure for this month: {0}."
                ).format(", ".join(sorted(set(invalid_assignments))))
            )

        if invalid_targets:
            frappe.throw(_("Target volume must be greater than 0."))

        if invalid_actuals:
            frappe.throw(_("Actual volume cannot be negative."))

    def _set_computed_fields(self, config, agent_type_row):
        for row in self.performance_data:
            if agent_type_row.commission_type == COMMISSION_TYPE_SUPER_PLUS:
                values = calculate_super_plus_commission(
                    row,
                    config=config,
                    agent_type_row=agent_type_row,
                )
            else:
                values = calculate_super_commission(
                    row,
                    config=config,
                    agent_type_row=agent_type_row,
                    payroll_month=self.month,
                    salary_structure=self.salary_structure,
                )
            row.performance_percentage = values.get("performance_percentage")
            row.base_tier = values.get("base_tier")
            row.base_amount = values.get("base_amount")
            row.commission = values.get("commission")
            row.minimum_gross_applied = values.get("minimum_gross_applied")
            row.gross_pay = values.get("gross_pay")
            row.grace_period_counter = values.get("grace_period_counter")
            row.grace_period_status = values.get("grace_period_status")


@frappe.whitelist()
def preview_performance_values(
    salary_structure=None,
    month=None,
    employee=None,
    target_volume=None,
    actual_volume=None,
):
    if not salary_structure:
        return {}

    agent_type_row = get_agent_type_row_by_salary_structure(salary_structure)
    if not agent_type_row:
        return {}

    config = get_payroll_config_or_throw()
    payload = frappe._dict(
        {
            "employee": employee,
            "target_volume": flt(target_volume or 0),
            "actual_volume": flt(actual_volume or 0),
            "month": month,
            "salary_structure": salary_structure,
        }
    )

    payroll_month = None
    if month:
        try:
            payroll_month = get_first_day(getdate(month))
        except Exception:
            payroll_month = None

    if agent_type_row.commission_type == COMMISSION_TYPE_SUPER_PLUS:
        return calculate_super_plus_commission(
            payload,
            config=config,
            agent_type_row=agent_type_row,
        )

    return calculate_super_commission(
        payload,
        config=config,
        agent_type_row=agent_type_row,
        payroll_month=payroll_month,
        salary_structure=salary_structure,
    )
