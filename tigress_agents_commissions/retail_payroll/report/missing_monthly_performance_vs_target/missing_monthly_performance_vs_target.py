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
    performance_doc = frappe.db.get_value(
        "Monthly Performance vs Target",
        {
            "salary_structure": salary_structure,
            "month": payroll_month,
            "docstatus": ["!=", 2],
        },
        ["name", "docstatus"],
        as_dict=True,
    )

    row_map = {}
    if performance_doc:
        rows = frappe.get_all(
            "Monthly Performance Data",
            filters={
                "parent": performance_doc.get("name"),
                "parenttype": "Monthly Performance vs Target",
                "employee": ["in", employee_names],
            },
            fields=["name", "employee"],
        )
        row_map = {row["employee"]: row for row in rows}

    data = []
    for employee in employees:
        row = row_map.get(employee["name"])
        if performance_doc and performance_doc.get("docstatus") == 1 and row:
            continue

        status = _("Missing")
        performance_name = ""
        if performance_doc:
            status = STATUS_LABELS.get(performance_doc.get("docstatus"), _("Unknown"))
            performance_name = performance_doc.get("name") or ""
            if performance_doc.get("docstatus") == 1 and not row:
                status = _("Missing")

        data.append(
            {
                "employee": employee["name"],
                "employee_name": employee.get("employee_name"),
                "salary_structure": salary_structure,
                "company": company,
                "payroll_month": payroll_month,
                "monthly_performance_vs_target": performance_name,
                "performance_status": status,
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
            "label": _("Monthly Performance vs Target"),
            "fieldname": "monthly_performance_vs_target",
            "fieldtype": "Link",
            "options": "Monthly Performance vs Target",
            "width": 220,
        },
        {
            "label": _("Performance Status"),
            "fieldname": "performance_status",
            "fieldtype": "Data",
            "width": 140,
        },
    ]
