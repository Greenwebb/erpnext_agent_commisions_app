import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, formatdate, get_first_day, getdate, nowdate

from tigress_agents_commissions.utils.commission import calculate_commission
from tigress_agents_commissions.utils.config import (
    COMMISSION_TYPE_RETAIL,
    get_agent_type_row,
    get_agent_type_row_by_salary_structure,
    get_payroll_config_or_throw,
    get_salary_structure_for_agent_type,
    validate_salary_component_mappings,
)
from tigress_agents_commissions.utils.hrms import (
    get_employees_for_salary_structure,
    is_doctype_available,
    is_employee_assigned_salary_structure,
    is_hrms_installed,
)


VOLUME_FIELDS = (
    "zanaco_volume",
    "fnb_volume",
    "other_banks_volume",
    "airtel_volume",
    "zoona_volume",
    "kazang_volume",
    "other_mobile_volume",
)

ROW_COPY_FIELDS = VOLUME_FIELDS + (
    "banks_total",
    "mobile_total",
    "banks_commission",
    "mobile_commission",
    "total_commission",
    "minimum_gross_applied",
    "gross_pay",
    "notes",
)


class MonthlyTransactionVolume(Document):
    def validate(self):
        self._ensure_hrms_ready()
        self._normalize_month()
        self._set_payroll_month_label()
        self._set_status()
        agent_type_row = self._sync_agent_type()
        self._ensure_salary_structure()
        self._validate_month_not_future()
        config = get_payroll_config_or_throw()
        agent_type_row = agent_type_row or self._get_agent_type_row()
        self._ensure_retail_agent_type(agent_type_row)
        validate_salary_component_mappings(config, agent_type_row=agent_type_row)
        self._enforce_unique_record()
        self._validate_rows()
        self._set_computed_fields(config, agent_type_row)

    def on_submit(self):
        config = get_payroll_config_or_throw()
        agent_type_row = self._sync_agent_type() or self._get_agent_type_row()
        self._ensure_retail_agent_type(agent_type_row)
        self._set_status(status="Submitted")
        self._set_computed_fields(config, agent_type_row)

    @frappe.whitelist()
    def get_employees(self):
        self._ensure_hrms_ready()
        self._normalize_month()
        self._set_payroll_month_label()
        agent_type_row = self._sync_agent_type()
        self._ensure_salary_structure()
        self._validate_month_not_future()
        agent_type_row = agent_type_row or self._get_agent_type_row()
        self._ensure_retail_agent_type(agent_type_row)

        employees = get_employees_for_salary_structure(
            self.salary_structure, self.month, branch=self.branch
        )
        existing = {
            row.employee: row
            for row in (self.transaction_volumes or [])
            if row.employee
        }
        rows = []

        for employee in employees:
            row_data = {
                "employee": employee.get("name"),
                "employee_name": employee.get("employee_name"),
            }
            existing_row = existing.get(employee.get("name"))
            if existing_row:
                for fieldname in ROW_COPY_FIELDS:
                    row_data[fieldname] = getattr(existing_row, fieldname, None)
            rows.append(row_data)

        return {"employees": rows}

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
        if not self.salary_structure and self.agent_type:
            self.salary_structure = get_salary_structure_for_agent_type(self.agent_type)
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

        filters = {
            "salary_structure": self.salary_structure,
            "month": self.month,
            "docstatus": ["!=", 2],
            "name": ["!=", self.name],
        }
        if self.branch:
            filters["branch"] = self.branch
        else:
            filters["branch"] = ["in", ["", None]]

        existing = frappe.db.get_value(
            "Monthly Transaction Volume",
            filters,
            "name",
        )
        if existing:
            message = _("Monthly Transaction Volume already exists for {0} ({1}).").format(
                self.salary_structure, self.month
            )
            frappe.throw(message)

    def _sync_agent_type(self):
        agent_type_row = None

        if self.agent_type:
            agent_type_row = get_agent_type_row(self.agent_type)
            salary_structure = getattr(agent_type_row, "default_salary_structure", None)
            if salary_structure and self.salary_structure != salary_structure:
                self.salary_structure = salary_structure
            return agent_type_row

        if self.salary_structure:
            agent_type_row = get_agent_type_row_by_salary_structure(self.salary_structure)
            if agent_type_row:
                self.agent_type = (
                    agent_type_row.agent_type_code
                    or agent_type_row.agent_type_name
                )

        return agent_type_row

    def _get_agent_type_row(self):
        if self.agent_type:
            return get_agent_type_row(self.agent_type)
        if self.salary_structure:
            return get_agent_type_row_by_salary_structure(self.salary_structure)
        return None

    def _ensure_retail_agent_type(self, agent_type_row):
        if not agent_type_row:
            frappe.throw(_("Agent Type Setup is missing for this Salary Structure."))
        if agent_type_row.commission_type != COMMISSION_TYPE_RETAIL:
            frappe.throw(
                _(
                    "Monthly Transaction Volume is only for RETAIL agent types. "
                    "Selected agent type is {0}."
                ).format(agent_type_row.agent_type_code)
            )

    def _validate_rows(self):
        if not self.transaction_volumes:
            frappe.throw(_("At least one transaction entry is required."))

        seen = set()
        duplicates = set()
        missing_rows = []
        invalid_assignments = []
        branch_mismatch = []
        has_negative = False

        for row in self.transaction_volumes:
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
                elif self.branch and _employee_has_branch():
                    employee_branch = frappe.db.get_value(
                        "Employee", row.employee, "branch"
                    )
                    if employee_branch != self.branch:
                        branch_mismatch.append(row.employee)

            for fieldname in VOLUME_FIELDS:
                if flt(getattr(row, fieldname, 0)) < 0:
                    has_negative = True
                    break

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

        messages = []
        if invalid_assignments:
            messages.append(
                _(
                    "Employees not assigned to the selected Salary Structure for this month: {0}."
                ).format(", ".join(sorted(set(invalid_assignments))))
            )

        if branch_mismatch:
            messages.append(
                _("Employees not in branch {0}: {1}.").format(
                    self.branch, ", ".join(sorted(set(branch_mismatch)))
                )
            )

        if messages:
            frappe.throw("\n".join(messages))

        if has_negative:
            frappe.throw(_("Transaction volumes cannot be negative."))

    def _set_computed_fields(self, config, agent_type_row):
        for row in self.transaction_volumes:
            values = calculate_commission(row, config=config, agent_type_row=agent_type_row)
            row.banks_total = values.get("banks_total")
            row.mobile_total = values.get("mobile_total")
            row.banks_commission = values.get("banks_commission")
            row.mobile_commission = values.get("mobile_commission")
            row.total_commission = values.get("total_commission")
            row.minimum_gross_applied = values.get("minimum_gross_applied")
            row.gross_pay = values.get("gross_pay")


def _employee_has_branch():
    try:
        return frappe.db.exists("DocField", {"parent": "Employee", "fieldname": "branch"})
    except Exception:
        return False
