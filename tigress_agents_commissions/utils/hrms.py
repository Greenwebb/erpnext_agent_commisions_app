from functools import lru_cache

import frappe


def is_hrms_installed():
    try:
        return "hrms" in frappe.get_installed_apps()
    except Exception:
        return False


def is_doctype_available(doctype_name):
    try:
        return bool(frappe.db.exists("DocType", doctype_name))
    except Exception:
        return False


@lru_cache(maxsize=1)
def _get_assignment_end_date_field():
    if not is_doctype_available("Salary Structure Assignment"):
        return None

    try:
        meta = frappe.get_meta("Salary Structure Assignment")
    except Exception:
        return None

    for fieldname in ("to_date", "end_date"):
        if meta.has_field(fieldname):
            return fieldname

    return None


@lru_cache(maxsize=1)
def _employee_has_field(fieldname):
    if not is_doctype_available("Employee"):
        return False

    try:
        meta = frappe.get_meta("Employee")
    except Exception:
        return False

    return meta.has_field(fieldname)


@lru_cache(maxsize=1)
def _assignment_has_field(fieldname):
    if not is_doctype_available("Salary Structure Assignment"):
        return False

    try:
        meta = frappe.get_meta("Salary Structure Assignment")
    except Exception:
        return False

    return meta.has_field(fieldname)


def get_employees_for_salary_structure(
    salary_structure, payroll_month, company=None, branch=None
):
    if not salary_structure or not payroll_month:
        return []

    if not is_doctype_available("Salary Structure Assignment"):
        return []

    filters = {
        "from_date": ["<=", payroll_month],
        "docstatus": 1,
    }
    if company:
        filters["company"] = company

    end_date_field = _get_assignment_end_date_field()
    or_filters = None
    if end_date_field:
        or_filters = [
            [end_date_field, ">=", payroll_month],
            [end_date_field, "is", "not set"],
        ]

    assignments = frappe.get_all(
        "Salary Structure Assignment",
        filters=filters,
        or_filters=or_filters,
        fields=["employee", "salary_structure", "from_date"],
        order_by="employee asc, from_date desc",
    )

    employee_names = []
    seen = set()
    for assignment in assignments:
        employee = assignment.get("employee")
        if not employee or employee in seen:
            continue
        seen.add(employee)
        if assignment.get("salary_structure") == salary_structure:
            employee_names.append(employee)

    if not employee_names:
        return []

    employee_filters = {"name": ["in", employee_names]}
    if branch and _employee_has_field("branch"):
        employee_filters["branch"] = branch
    if _employee_has_field("status"):
        employee_filters["status"] = "Active"

    employee_or_filters = None
    if _employee_has_field("relieving_date"):
        employee_or_filters = [
            ["relieving_date", ">=", payroll_month],
            ["relieving_date", "is", "not set"],
        ]

    employees = frappe.get_all(
        "Employee",
        filters=employee_filters,
        or_filters=employee_or_filters,
        fields=["name", "employee_name"],
        order_by="employee_name asc",
    )
    employee_map = {row["name"]: row for row in employees}

    return [employee_map.get(name, {"name": name}) for name in employee_names]


def get_latest_salary_structure_assignment(employee, payroll_month, company=None):
    if not employee or not payroll_month:
        return None

    if not is_doctype_available("Salary Structure Assignment"):
        return None

    filters = {
        "employee": employee,
        "from_date": ["<=", payroll_month],
        "docstatus": 1,
    }
    if company:
        filters["company"] = company

    end_date_field = _get_assignment_end_date_field()
    or_filters = None
    if end_date_field:
        or_filters = [
            [end_date_field, ">=", payroll_month],
            [end_date_field, "is", "not set"],
        ]

    fields = ["name", "salary_structure", "from_date", "company"]
    if _assignment_has_field("base"):
        fields.append("base")

    assignments = frappe.get_all(
        "Salary Structure Assignment",
        filters=filters,
        or_filters=or_filters,
        fields=fields,
        order_by="from_date desc",
        limit=1,
    )
    return assignments[0] if assignments else None


def is_employee_assigned_salary_structure(employee, salary_structure, payroll_month, company=None):
    assignment = get_latest_salary_structure_assignment(employee, payroll_month, company=company)
    if not assignment:
        return False
    return assignment.get("salary_structure") == salary_structure


def has_salary_structure_assignment(employee, payroll_month, company=None):
    return bool(
        get_latest_salary_structure_assignment(employee, payroll_month, company=company)
    )


def get_assignment_base(employee, payroll_month, company=None):
    assignment = get_latest_salary_structure_assignment(
        employee, payroll_month, company=company
    )
    if not assignment:
        return None
    return assignment.get("base")
