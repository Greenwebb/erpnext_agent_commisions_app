import uuid

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_first_day, getdate

from tigress_agents_commissions.utils.commission import (
    calculate_commission,
    calculate_super_commission,
    calculate_support_allowance,
)
from tigress_agents_commissions.utils.config import (
    COMMISSION_TYPE_FIXED,
    COMMISSION_TYPE_RETAIL,
    COMMISSION_TYPE_SUPER,
    COMMISSION_TYPE_SUPPORT,
    get_agent_type_row,
    get_payroll_config_or_throw,
    get_salary_structure_for_agent_type,
    validate_salary_component_mappings,
)
from tigress_agents_commissions.utils.hrms import (
    get_assignment_base,
    get_employees_for_salary_structure,
    is_doctype_available,
    is_employee_assigned_salary_structure,
    is_hrms_installed,
)


RETAIL_VOLUME_FIELDS = (
    "zanaco_volume",
    "fnb_volume",
    "other_banks_volume",
    "airtel_volume",
    "zoona_volume",
    "kazang_volume",
    "other_mobile_volume",
)

RETAIL_COMPUTED_FIELDS = (
    "total_bank_volume",
    "total_mobile_volume",
    "total_transaction_volume",
    "banks_commission",
    "mobile_commission",
    "total_commission",
    "gross_pay",
)

SUPER_VOLUME_FIELDS = (
    "target_volume",
    "actual_volume",
)

SUPER_COMPUTED_FIELDS = (
    "performance_percentage",
    "base_amount",
    "commission_amount",
    "gross_pay",
)

KPI_FIELDS = ("kpi_performance_score",)

KPI_COMPUTED_FIELDS = (
    "support_allowance",
    "gross_pay",
)

RETAIL_RESET_FIELDS = tuple(
    field for field in RETAIL_COMPUTED_FIELDS if field != "gross_pay"
)
SUPER_RESET_FIELDS = tuple(
    field for field in SUPER_COMPUTED_FIELDS if field != "gross_pay"
)
KPI_RESET_FIELDS = tuple(field for field in KPI_COMPUTED_FIELDS if field != "gross_pay")

SOURCE_DOCTYPE_MAP = {
    "Monthly Transaction Volume": {
        "link_field": "monthly_transaction_volume",
        "input_fields": RETAIL_VOLUME_FIELDS,
        "computed_fields": RETAIL_COMPUTED_FIELDS,
    },
    "Monthly Performance vs Target": {
        "link_field": "monthly_performance_vs_target",
        "input_fields": SUPER_VOLUME_FIELDS,
        "computed_fields": SUPER_COMPUTED_FIELDS,
    },
    "KPI Scorecard": {
        "link_field": "kpi_scorecard",
        "input_fields": KPI_FIELDS,
        "computed_fields": KPI_COMPUTED_FIELDS,
    },
}


class MonthlyCommission(Document):
    def validate(self):
        self._raise_deprecated()
        self._normalize_month()
        self._ensure_hrms_ready()
        config = get_payroll_config_or_throw()
        agent_type_row = self._ensure_agent_type()
        self._set_salary_structure_from_agent_type(agent_type_row)
        self._set_company_from_structure()
        self._ensure_company()
        self._ensure_company_matches_structure()
        self._ensure_commission_component(config, agent_type_row)
        self._ensure_unique_batch()
        self._ensure_lines(agent_type_row)
        self._validate_line_employees(agent_type_row)
        self._set_line_calculations(config, agent_type_row)
        self._validate_existing_sources(agent_type_row)

    def on_submit(self):
        agent_type_row = self._ensure_agent_type()
        self._create_monthly_source_records(agent_type_row)

    def on_cancel(self):
        agent_type_row = self._ensure_agent_type()
        self._cancel_monthly_source_records(agent_type_row)

    @frappe.whitelist()
    def get_employees(self):
        self._raise_deprecated()
        self._ensure_hrms_ready()
        payroll_month = _get_month_start(self.payroll_month)
        if not payroll_month or not self.agent_type:
            frappe.throw(_("Set Payroll Month and Agent Type before fetching employees."))

        agent_type_row = self._ensure_agent_type()
        self._set_salary_structure_from_agent_type(agent_type_row)
        if not self.salary_structure:
            frappe.throw(_("Set Agent Type before fetching employees."))

        self._set_company_from_structure()
        self._ensure_company()
        self._ensure_company_matches_structure()

        employees = get_employees_for_salary_structure(
            self.salary_structure, payroll_month, company=self.company
        )
        if not employees:
            return {"employees": [], "blocked": []}

        source_meta = _get_source_meta(agent_type_row)
        source_map = {}
        if source_meta:
            source_map = _get_source_map(
                source_meta, [row["name"] for row in employees], payroll_month
            )
        employee_rows = []
        blocked = []

        for employee in employees:
            existing = source_map.get(employee["name"])
            if existing and existing.get("monthly_commission") != self.name:
                blocked.append(
                    {
                        "employee": employee["name"],
                        "volume": existing["name"],
                        "docstatus": existing["docstatus"],
                    }
                )
                continue

            row = {
                "employee": employee["name"],
                "employee_name": employee.get("employee_name"),
            }
            if existing:
                row[source_meta["link_field"]] = existing["name"]
                for field in source_meta["input_fields"] + source_meta["computed_fields"]:
                    row[field] = existing.get(field)

            employee_rows.append(row)

        return {
            "employees": employee_rows,
            "blocked": blocked,
            "source_doctype": source_meta["doctype"] if source_meta else None,
        }

    def _normalize_month(self):
        month_start = _get_month_start(self.payroll_month)
        if month_start:
            self.payroll_month = month_start

    def _ensure_hrms_ready(self):
        if not is_hrms_installed():
            frappe.throw(
                _("HRMS is not installed. Tigress Agents Commissions requires HRMS.")
            )

        if not is_doctype_available("Salary Structure"):
            frappe.throw(_("Salary Structure is not available."))

        if not is_doctype_available("Salary Structure Assignment"):
            frappe.throw(_("Salary Structure Assignment is not available."))

    def _ensure_agent_type(self):
        if not self.agent_type:
            frappe.throw(_("Set Agent Type before reporting."))
        return get_agent_type_row(self.agent_type)

    def _raise_deprecated(self):
        frappe.throw(
            _(
                "Monthly Commission has been replaced by Monthly Transaction Volume, "
                "Monthly Performance vs Target, and KPI Scorecard."
            )
        )

    def _set_salary_structure_from_agent_type(self, agent_type_row):
        if not agent_type_row:
            return

        salary_structure = getattr(agent_type_row, "default_salary_structure", None)
        if not salary_structure:
            salary_structure = get_salary_structure_for_agent_type(self.agent_type)
        if salary_structure and self.salary_structure != salary_structure:
            self.salary_structure = salary_structure
            self.company = None

    def _ensure_commission_component(self, config, agent_type_row):
        validate_salary_component_mappings(config, agent_type_row=agent_type_row)

    def _set_company_from_structure(self):
        if self.company or not self.salary_structure:
            return

        self.company = frappe.db.get_value(
            "Salary Structure", self.salary_structure, "company"
        )

    def _ensure_company(self):
        if not self.company:
            frappe.throw(_("Set Company before reporting."))

    def _ensure_company_matches_structure(self):
        if not self.company or not self.salary_structure:
            return

        structure_company = frappe.db.get_value(
            "Salary Structure", self.salary_structure, "company"
        )
        if structure_company and structure_company != self.company:
            frappe.throw(
                _(
                    "Company {0} does not match Salary Structure company {1}."
                ).format(self.company, structure_company)
            )

    def _ensure_unique_batch(self):
        if not self.salary_structure or not self.payroll_month:
            return

        filters = {
            "salary_structure": self.salary_structure,
            "payroll_month": self.payroll_month,
            "docstatus": ["!=", 2],
            "name": ["!=", self.name],
        }
        if self.company:
            filters["company"] = self.company

        if frappe.db.exists("Monthly Commission", filters):
            frappe.throw(
                _(
                    "Monthly Commission already exists for {0} ({1})."
                ).format(self.salary_structure, self.payroll_month)
            )

    def _ensure_lines(self, agent_type_row):
        if agent_type_row and agent_type_row.commission_type == COMMISSION_TYPE_FIXED:
            return
        if not self.commission_lines:
            frappe.throw(_("Add at least one employee line before submitting."))

    def _validate_line_employees(self, agent_type_row):
        if not self.commission_lines:
            return
        if agent_type_row and agent_type_row.commission_type == COMMISSION_TYPE_FIXED:
            return

        seen = set()
        duplicates = set()
        missing = []
        for row in self.commission_lines:
            if not row.employee:
                missing.append(row.idx)
                continue
            if row.employee in seen:
                duplicates.add(row.employee)
            seen.add(row.employee)

        if missing:
            frappe.throw(
                _("Missing employees in rows: {0}.").format(
                    ", ".join(str(idx) for idx in missing)
                )
            )

        if duplicates:
            frappe.throw(
                _("Duplicate employees found: {0}.").format(", ".join(sorted(duplicates)))
            )

        if not self.salary_structure or not self.payroll_month:
            return

        invalid = [
            row.employee
            for row in self.commission_lines
            if row.employee
            and not is_employee_assigned_salary_structure(
                row.employee, self.salary_structure, self.payroll_month, self.company
            )
        ]
        if invalid:
            frappe.throw(
                _(
                    "Employees not assigned to the selected Salary Structure for this month: {0}."
                ).format(", ".join(sorted(invalid)))
            )

    def _set_line_calculations(self, config, agent_type_row):
        commission_type = getattr(agent_type_row, "commission_type", None)
        if commission_type == COMMISSION_TYPE_FIXED:
            for row in self.commission_lines or []:
                _reset_fields(
                    row, RETAIL_RESET_FIELDS + SUPER_RESET_FIELDS + KPI_RESET_FIELDS
                )
                row.gross_pay = 0
            return

        for row in self.commission_lines:
            if commission_type == COMMISSION_TYPE_RETAIL:
                values = calculate_commission(
                    row, config=config, agent_type_row=agent_type_row
                )
                row.total_bank_volume = values["total_bank_volume"]
                row.total_mobile_volume = values["total_mobile_volume"]
                row.total_transaction_volume = values["total_transaction_volume"]
                row.banks_commission = values["banks_commission"]
                row.mobile_commission = values["mobile_commission"]
                row.total_commission = values["total_commission"]
                row.gross_pay = values["gross_pay"]
                _reset_fields(row, SUPER_RESET_FIELDS + KPI_RESET_FIELDS)
            elif commission_type == COMMISSION_TYPE_SUPER:
                values = calculate_super_commission(
                    row, config=config, agent_type_row=agent_type_row
                )
                row.performance_percentage = values["performance_percentage"]
                row.base_amount = values["base_amount"]
                row.commission_amount = values["commission_amount"]
                row.gross_pay = values["gross_pay"]
                _reset_fields(row, RETAIL_RESET_FIELDS + KPI_RESET_FIELDS)
            elif commission_type == COMMISSION_TYPE_SUPPORT:
                fixed_basic = None
                if row.employee and self.payroll_month:
                    fixed_basic = get_assignment_base(
                        row.employee, self.payroll_month, company=self.company
                    )
                values = calculate_support_allowance(
                    row,
                    config=config,
                    agent_type_row=agent_type_row,
                    fixed_basic=fixed_basic,
                )
                row.support_allowance = values["support_allowance"]
                row.gross_pay = values["gross_pay"]
                _reset_fields(row, RETAIL_RESET_FIELDS + SUPER_RESET_FIELDS)
            else:
                _reset_fields(
                    row, RETAIL_RESET_FIELDS + SUPER_RESET_FIELDS + KPI_RESET_FIELDS
                )
                row.gross_pay = 0

    def _validate_existing_sources(self, agent_type_row):
        employees = [row.employee for row in self.commission_lines if row.employee]
        if not employees or not self.payroll_month:
            return

        source_meta = _get_source_meta(agent_type_row)
        if not source_meta:
            return

        source_map = _get_source_map(source_meta, employees, self.payroll_month)
        conflicts = [
            (employee, source["name"], source["docstatus"])
            for employee, source in source_map.items()
            if source.get("monthly_commission") != self.name
        ]
        if conflicts:
            details = ", ".join(
                "{0} ({1})".format(employee, name) for employee, name, _ in conflicts
            )
            frappe.throw(
                _(
                    "{0} already exists for: {1}. "
                    "Resolve conflicts before submitting."
                ).format(source_meta["doctype"], details)
            )

    def _create_monthly_source_records(self, agent_type_row):
        source_meta = _get_source_meta(agent_type_row)
        if not source_meta:
            return

        employees = [row.employee for row in self.commission_lines if row.employee]
        source_map = _get_source_map(source_meta, employees, self.payroll_month)
        savepoint = f"monthly_commission_{uuid.uuid4().hex[:8]}"

        frappe.db.savepoint(savepoint)
        try:
            for row in self.commission_lines:
                if not row.employee:
                    continue

                existing = source_map.get(row.employee)
                if existing and existing.get("monthly_commission") != self.name:
                    frappe.throw(
                        _("{0} already exists for {1} ({2}).").format(
                            source_meta["doctype"], row.employee, existing["name"]
                        )
                    )

                if existing:
                    source_doc = frappe.get_doc(source_meta["doctype"], existing["name"])
                else:
                    source_doc = frappe.new_doc(source_meta["doctype"])

                source_doc.employee = row.employee
                source_doc.payroll_month = self.payroll_month
                source_doc.monthly_commission = self.name
                if hasattr(source_doc, "salary_structure"):
                    source_doc.salary_structure = self.salary_structure

                for field in source_meta["input_fields"]:
                    setattr(source_doc, field, row.get(field) or 0)

                source_doc.save()
                if source_doc.docstatus == 0:
                    source_doc.submit()

                row.db_set(source_meta["link_field"], source_doc.name)
        except Exception:
            frappe.db.rollback(save_point=savepoint)
            frappe.log_error(
                frappe.get_traceback(),
                "Tigress Agents Commissions: Monthly Commission submission failed",
            )
            raise
        else:
            frappe.db.release_savepoint(savepoint)

    def _cancel_monthly_source_records(self, agent_type_row):
        source_meta = _get_source_meta(agent_type_row)
        if not source_meta:
            return

        failures = []
        link_field = source_meta["link_field"]
        for row in self.commission_lines:
            source_name = row.get(link_field)
            if not source_name:
                continue

            try:
                source_doc = frappe.get_doc(source_meta["doctype"], source_name)
            except frappe.DoesNotExistError:
                continue

            try:
                if source_doc.docstatus == 1:
                    source_doc.cancel()
            except Exception:
                failures.append(source_name)

        if failures:
            frappe.log_error(
                frappe.get_traceback(),
                "Tigress Agents Commissions: Monthly Commission cancel failed",
            )
            frappe.throw(
                _("Failed to cancel {0}: {1}.").format(
                    source_meta["doctype"], ", ".join(sorted(failures))
                )
            )


def _get_month_start(value):
    if not value:
        return None
    return get_first_day(getdate(value))


def _get_source_meta(agent_type_row):
    if not agent_type_row:
        return None
    if agent_type_row.commission_type == COMMISSION_TYPE_FIXED:
        return None

    source_doctype = (agent_type_row.source_doctype or "").strip()
    if not source_doctype:
        return None

    meta = SOURCE_DOCTYPE_MAP.get(source_doctype)
    if not meta:
        return None

    return {
        "doctype": source_doctype,
        **meta,
    }


def _get_source_map(source_meta, employees, payroll_month, include_canceled=False):
    if not source_meta or not employees or not payroll_month:
        return {}

    filters = {"employee": ["in", employees], "payroll_month": payroll_month}
    if not include_canceled:
        filters["docstatus"] = ["!=", 2]

    fields = [
        "name",
        "employee",
        "docstatus",
        "monthly_commission",
        *source_meta["input_fields"],
        *source_meta["computed_fields"],
    ]
    sources = frappe.get_all(
        source_meta["doctype"],
        filters=filters,
        fields=fields,
    )
    return {row["employee"]: row for row in sources}


def _reset_fields(row, fields):
    for field in fields:
        setattr(row, field, 0)
