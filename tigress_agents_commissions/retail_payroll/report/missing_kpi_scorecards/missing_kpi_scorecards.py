import frappe
from frappe import _
from frappe.utils import get_first_day, getdate

from tigress_agents_commissions.utils.hrms import (
    get_employees_for_salary_structure,
    is_doctype_available,
    is_hrms_installed,
)


STATUS_LABELS = {
    0: _("Draft"),
    1: _("Submitted"),
    2: _("Cancelled"),
}


def execute(filters=None):
    filters = frappe._dict(filters or {})
    payroll_month = filters.get("payroll_month")
    salary_structure = filters.get("salary_structure")
    company = filters.get("company")

    if not payroll_month:
        frappe.throw(_("Payroll Month is required."))
    if not salary_structure:
        frappe.throw(_("Salary Structure is required."))

    payroll_month = get_first_day(getdate(payroll_month))

    if not is_hrms_installed():
        frappe.throw(
            _("HRMS is not installed. Tigress Agents Commissions requires HRMS.")
        )
    if not is_doctype_available("Salary Structure Assignment"):
        frappe.throw(_("Salary Structure Assignment is not available."))

    columns = _get_columns()

    employees = get_employees_for_salary_structure(
        salary_structure, payroll_month, company=company
    )
    if not employees:
        return columns, []

    employee_names = [row["name"] for row in employees]
    scorecard_doc = frappe.db.get_value(
        "KPI Scorecard",
        {
            "salary_structure": salary_structure,
            "month": payroll_month,
            "docstatus": ["!=", 2],
        },
        ["name", "docstatus"],
        as_dict=True,
    )

    row_map = {}
    if scorecard_doc:
        rows = frappe.get_all(
            "Monthly KPI Score",
            filters={
                "parent": scorecard_doc.get("name"),
                "parenttype": "KPI Scorecard",
                "employee": ["in", employee_names],
            },
            fields=["name", "employee"],
        )
        row_map = {row["employee"]: row for row in rows}

    data = []
    for employee in employees:
        row = row_map.get(employee["name"])
        if scorecard_doc and scorecard_doc.get("docstatus") == 1 and row:
            continue

        status = _("Missing")
        scorecard_name = ""
        if scorecard_doc:
            status = STATUS_LABELS.get(scorecard_doc.get("docstatus"), _("Unknown"))
            scorecard_name = scorecard_doc.get("name") or ""
            if scorecard_doc.get("docstatus") == 1 and not row:
                status = _("Missing")

        data.append(
            {
                "employee": employee["name"],
                "employee_name": employee.get("employee_name"),
                "salary_structure": salary_structure,
                "company": company,
                "payroll_month": payroll_month,
                "kpi_scorecard": scorecard_name,
                "scorecard_status": status,
            }
        )

    return columns, data


def _get_columns():
    return [
        {
            "label": _("Employee"),
            "fieldname": "employee",
            "fieldtype": "Link",
            "options": "Employee",
            "width": 140,
        },
        {
            "label": _("Employee Name"),
            "fieldname": "employee_name",
            "fieldtype": "Data",
            "width": 180,
        },
        {
            "label": _("Salary Structure"),
            "fieldname": "salary_structure",
            "fieldtype": "Link",
            "options": "Salary Structure",
            "width": 180,
        },
        {
            "label": _("Company"),
            "fieldname": "company",
            "fieldtype": "Link",
            "options": "Company",
            "width": 160,
        },
        {
            "label": _("Payroll Month"),
            "fieldname": "payroll_month",
            "fieldtype": "Date",
            "width": 110,
        },
        {
            "label": _("KPI Scorecard"),
            "fieldname": "kpi_scorecard",
            "fieldtype": "Link",
            "options": "KPI Scorecard",
            "width": 200,
        },
        {
            "label": _("Scorecard Status"),
            "fieldname": "scorecard_status",
            "fieldtype": "Data",
            "width": 140,
        },
    ]
