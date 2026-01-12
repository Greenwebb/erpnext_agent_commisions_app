import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, formatdate, get_first_day, getdate, nowdate

from tigress_agents_commissions.utils.commission import calculate_support_allowance
from tigress_agents_commissions.utils.config import (
    COMMISSION_TYPE_SUPPORT,
    get_agent_type_row_by_salary_structure,
    get_payroll_config_or_throw,
    validate_salary_component_mappings,
)
from tigress_agents_commissions.utils.hrms import (
    get_assignment_base,
    is_doctype_available,
    is_employee_assigned_salary_structure,
    is_hrms_installed,
)


class KPIScorecard(Document):
    def validate(self):
        self._ensure_hrms_ready()
        self._normalize_month()
        self._set_payroll_month_label()
        self._set_status()
        self._ensure_salary_structure()
        self._validate_month_not_future()
        config = get_payroll_config_or_throw()
        agent_type_row = self._get_agent_type_row()
        self._ensure_support_agent_type(agent_type_row)
        self._set_support_allowance_low_default(config)
        validate_salary_component_mappings(config, agent_type_row=agent_type_row)
        self._enforce_unique_record()
        self._validate_rows()
        self._set_computed_fields(config, agent_type_row)

    def on_submit(self):
        config = get_payroll_config_or_throw()
        agent_type_row = self._get_agent_type_row()
        self._ensure_support_agent_type(agent_type_row)
        self._set_support_allowance_low_default(config)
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
            "KPI Scorecard",
            {
                "salary_structure": self.salary_structure,
                "month": self.month,
                "docstatus": ["!=", 2],
                "name": ["!=", self.name],
            },
            "name",
        )
        if existing:
            message = _("KPI Scorecard already exists for {0} ({1}).").format(
                self.salary_structure, self.month
            )
            frappe.throw(message)

    def _get_agent_type_row(self):
        if not self.salary_structure:
            return None
        return get_agent_type_row_by_salary_structure(self.salary_structure)

    def _ensure_support_agent_type(self, agent_type_row):
        if not agent_type_row:
            frappe.throw(_("Agent Type Setup is missing for this Salary Structure."))
        if agent_type_row.commission_type != COMMISSION_TYPE_SUPPORT:
            frappe.throw(
                _(
                    "KPI Scorecard is only for SUPPORT agent types. "
                    "Selected agent type is {0}."
                ).format(agent_type_row.agent_type_code)
            )

    def _validate_rows(self):
        if not self.kpi_scores:
            frappe.throw(_("At least one KPI entry is required."))

        seen = set()
        duplicates = set()
        missing_rows = []
        invalid_assignments = []
        invalid_visits = False
        invalid_query = False
        invalid_satisfaction = False
        invalid_compliance = False

        for row in self.kpi_scores:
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

            if flt(row.field_visits_actual) < 0:
                invalid_visits = True

            query_actual = flt(row.query_resolution_actual)
            if query_actual < 0 or query_actual > 100:
                invalid_query = True

            satisfaction_actual = flt(row.agent_satisfaction_actual)
            if satisfaction_actual < 0 or satisfaction_actual > 5:
                invalid_satisfaction = True

            compliance_actual = flt(row.compliance_actual)
            if compliance_actual < 0 or compliance_actual > 100:
                invalid_compliance = True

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

        if invalid_visits:
            frappe.throw(_("Field visits cannot be negative."))

        if invalid_query:
            frappe.throw(_("Query resolution must be 0-100%."))

        if invalid_satisfaction:
            frappe.throw(_("Satisfaction score must be 0-5."))

        if invalid_compliance:
            frappe.throw(_("Compliance must be 0-100%."))

    def _set_support_allowance_low_default(self, config):
        if self.support_allowance_low in (None, ""):
            self.support_allowance_low = flt(
                getattr(config, "support_agent_allowance_low", 0)
            )

    def _set_computed_fields(self, config, agent_type_row):
        for row in self.kpi_scores:
            fixed_basic = None
            if row.employee and self.month:
                fixed_basic = get_assignment_base(row.employee, self.month)

            values = calculate_support_allowance(
                row,
                config,
                agent_type_row=agent_type_row,
                fixed_basic=fixed_basic,
                allowance_low_override=self.support_allowance_low,
            )
            row.field_visits_percentage = values.get("field_visits_percentage")
            row.agent_satisfaction_percentage = values.get("agent_satisfaction_percentage")
            row.overall_kpi_score = values.get("overall_kpi_score")
            row.performance_threshold = values.get("performance_threshold")
            row.threshold_met = values.get("threshold_met")
            row.support_allowance = values.get("support_allowance")
            row.fixed_basic_salary = values.get("fixed_basic_salary")
            row.gross_pay = values.get("gross_pay")
