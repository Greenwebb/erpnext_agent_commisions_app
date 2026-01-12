import json

import frappe


PRINT_FORMAT_NAME = "Salary Slip Standard"


def update_salary_slip_standard_format():
    if not frappe.db.exists("Print Format", PRINT_FORMAT_NAME):
        return

    try:
        doc = frappe.get_doc("Print Format", PRINT_FORMAT_NAME)
    except Exception:
        return

    try:
        format_data = json.loads(doc.format_data or "[]")
    except Exception:
        frappe.log_error(
            title="Tigress Agents Commissions: Salary Slip print format invalid JSON",
            message=frappe.get_traceback(),
        )
        return

    format_data = _ensure_heading_with_logo(format_data)
    format_data = _ensure_employee_identity_fields(format_data)

    frappe.db.set_value(
        "Print Format",
        PRINT_FORMAT_NAME,
        "format_data",
        json.dumps(format_data),
        update_modified=True,
    )


def _ensure_heading_with_logo(format_data):
    heading_html = (
        "<div style=\"display:flex; align-items:flex-start; justify-content:space-between;\">"
        "{% set logo = frappe.db.get_value(\"Company\", doc.company, \"company_logo\") %}"
        "{% if logo %}<img src=\"{{ logo }}\" style=\"max-height:90px;\">{% endif %}"
        "<h3 style=\"text-align:right; margin:0;\"><span style=\"line-height:1.42857;\">{{ doc.name }}</span></h3>"
        "</div>"
        "<div><hr style=\"text-align: center;\"></div>"
    )

    for item in format_data:
        if item.get("fieldtype") == "Custom HTML" and item.get("fieldname") == "print_heading_template":
            item["options"] = heading_html
            break

    return format_data


def _ensure_employee_identity_fields(format_data):
    format_data = [
        item
        for item in format_data
        if item.get("fieldname")
        not in (
            "employee",
            "employee_name",
            "employee_number_block",
            "employee_national_id_block",
            "employee_identity_block",
        )
    ]

    insert_at = None
    for idx, item in enumerate(format_data):
        if item.get("fieldname") == "company":
            insert_at = idx + 1
            break

    if insert_at is None:
        insert_at = 0

    employee_identity_block = {
        "fieldtype": "HTML",
        "fieldname": "employee_identity_block",
        "label": "",
        "options": (
            "{% set employee_doc = frappe.db.get_value("
            "\"Employee\", doc.employee, "
            "[\"employee_name\", \"employee_number\", \"custom_national_identification_number\"], "
            "as_dict=True) %}"
            "<div><strong>Employee Full Name:</strong> "
            "{{ (employee_doc.employee_name if employee_doc else None) or doc.employee_name or '' }}</div>"
            "<div><strong>Employee Number:</strong> "
            "{{ (employee_doc.employee_number if employee_doc else None) or doc.employee }}</div>"
            "<div><strong>National Identification Number:</strong> "
            "{{ (employee_doc.custom_national_identification_number if employee_doc else None) or '' }}</div>"
        ),
    }
    format_data.insert(insert_at, employee_identity_block)

    return format_data
