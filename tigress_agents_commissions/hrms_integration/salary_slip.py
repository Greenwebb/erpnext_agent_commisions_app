import json

import frappe
from frappe import _
from frappe.utils import flt, get_first_day, getdate

from tigress_agents_commissions.utils.commission import (
    calculate_commission,
    calculate_super_commission,
    calculate_super_plus_commission,
    calculate_support_allowance,
)
from tigress_agents_commissions.utils.config import (
    COMMISSION_TYPE_FIXED,
    COMMISSION_TYPE_RETAIL,
    COMMISSION_TYPE_SUPER,
    COMMISSION_TYPE_SUPER_PLUS,
    COMMISSION_TYPE_SUPPORT,
    get_agent_type_row_by_salary_structure,
    get_payroll_config,
    get_salary_component_validation_errors,
)
from tigress_agents_commissions.utils.hrms import (
    get_assignment_base,
    is_doctype_available,
    is_hrms_installed,
)


SOURCE_LINK_FIELDS = {
    "Monthly Transaction Volume": "retail_monthly_transaction_volume",
    "Monthly Performance vs Target": "super_monthly_performance_vs_target",
    "KPI Scorecard": "support_kpi_scorecard",
}

SOURCE_TABLES = {
    "Monthly Transaction Volume": {
        "child_doctype": "Monthly Transaction Volume Row",
        "parentfield": "transaction_volumes",
    },
    "Monthly Performance vs Target": {
        "child_doctype": "Monthly Performance Data",
        "parentfield": "performance_data",
    },
    "KPI Scorecard": {
        "child_doctype": "Monthly KPI Score",
        "parentfield": "kpi_scores",
    },
}

COMMISSION_SOURCE_BY_TYPE = {
    COMMISSION_TYPE_RETAIL: ("Monthly Transaction Volume", calculate_commission),
    COMMISSION_TYPE_SUPER: ("Monthly Performance vs Target", calculate_super_commission),
    COMMISSION_TYPE_SUPER_PLUS: (
        "Monthly Performance vs Target",
        calculate_super_plus_commission,
    ),
    COMMISSION_TYPE_SUPPORT: ("KPI Scorecard", calculate_support_allowance),
}


def validate(doc, method=None, apply_on_submit=False):
    if not is_hrms_installed():
        return

    if not doc.employee:
        return

    payroll_month = _get_payroll_month(doc)
    if not payroll_month:
        return

    agent_type_row = _get_agent_type_row(doc)
    if not agent_type_row:
        return

    component_map = _get_component_map(doc)
    if not component_map:
        return

    config = get_payroll_config()
    component_errors = get_salary_component_validation_errors(
        config, agent_type_row=agent_type_row
    )
    if component_errors:
        _log_and_throw(
            doc,
            "\n".join(component_errors),
            extra_context=None,
        )

    gross_component = _clean_component_name(
        getattr(agent_type_row, "gross_earning_component", None)
    )
    if not gross_component:
        _log_and_throw(
            doc,
            _("Set Gross Earning Component in Agent Type Setup for this Salary Structure."),
            extra_context={"agent_type": agent_type_row.agent_type_code},
        )

    if gross_component not in component_map:
        message = _(
            "Salary Slip is missing the mapped gross component {0}. "
            "Add it to the Salary Structure."
        ).format(gross_component)
        _log_and_throw(
            doc,
            message,
            extra_context={
                "gross_component": gross_component,
                "available_components": sorted(component_map.keys()),
            },
        )

    source_doctype, calculator = _get_commission_source(agent_type_row)
    source_parent = None
    source_row = None
    if source_doctype:
        if not is_doctype_available(source_doctype):
            _log_and_throw(
                doc,
                _("Source DocType {0} is not available.").format(source_doctype),
            )

        source_parent = _get_source_parent(
            source_doctype, payroll_month, doc.get("salary_structure")
        )
        if not source_parent:
            month_label = payroll_month.strftime("%Y-%m")
            message = _("Missing {0} for {1} ({2}).").format(
                source_doctype, doc.employee, month_label
            )
            _log_and_throw(
                doc,
                message,
                extra_context={"source_doctype": source_doctype},
            )
        source_row = _get_source_row(source_doctype, source_parent, doc.employee)
        if not source_row:
            month_label = payroll_month.strftime("%Y-%m")
            message = _("Missing {0} for {1} ({2}).").format(
                source_doctype, doc.employee, month_label
            )
            _log_and_throw(
                doc,
                message,
                extra_context={"source_doctype": source_doctype},
            )
        _validate_source_salary_structure(doc, source_parent, source_doctype)

    values = None
    fixed_basic = None
    if agent_type_row.commission_type in (
        COMMISSION_TYPE_SUPPORT,
        COMMISSION_TYPE_FIXED,
    ):
        fixed_basic = get_assignment_base(doc.employee, payroll_month, company=doc.company)
        if fixed_basic is None and gross_component in component_map:
            fixed_basic = component_map[gross_component].amount

    if source_row and calculator:
        if agent_type_row.commission_type == COMMISSION_TYPE_SUPPORT:
            allowance_low_override = None
            if source_parent:
                allowance_low_override = source_parent.get("support_allowance_low")
            values = calculator(
                source_row,
                config=config,
                agent_type_row=agent_type_row,
                fixed_basic=fixed_basic,
                allowance_low_override=allowance_low_override,
            )
        elif agent_type_row.commission_type == COMMISSION_TYPE_SUPER:
            values = calculator(
                source_row,
                config=config,
                agent_type_row=agent_type_row,
                payroll_month=payroll_month,
                salary_structure=doc.get("salary_structure"),
            )
        elif agent_type_row.commission_type == COMMISSION_TYPE_SUPER_PLUS:
            values = calculator(
                source_row,
                config=config,
                agent_type_row=agent_type_row,
            )
        else:
            values = calculator(source_row, config=config, agent_type_row=agent_type_row)
    elif agent_type_row.commission_type == COMMISSION_TYPE_FIXED:
        gross_pay = _get_fixed_gross(
            doc,
            gross_component,
            fixed_basic=fixed_basic,
            component_map=component_map,
        )
        if gross_pay is not None:
            values = {"gross_pay": gross_pay}

    if _should_set_component(agent_type_row, apply_on_submit) and values:
        if _should_override_component(gross_component):
            _set_component_amount(component_map[gross_component], values.get("gross_pay"))

    if source_doctype and source_parent:
        _set_source_link(doc, source_doctype, source_parent.get("name"))


def before_validate(doc, method=None):
    validate(doc, method=method)


def on_submit(doc, method=None):
    validate(doc, method=method, apply_on_submit=True)


def _log_and_throw(doc, message, extra_context=None):
    _log_validation_error(doc, message, extra_context=extra_context)
    frappe.throw(message)


def _log_validation_error(doc, message, extra_context=None):
    context = {
        "salary_slip": doc.name,
        "employee": doc.employee,
        "company": doc.get("company"),
        "start_date": doc.get("start_date"),
        "end_date": doc.get("end_date"),
        "posting_date": doc.get("posting_date"),
        "salary_structure": doc.get("salary_structure"),
        "payroll_month": _get_payroll_month(doc),
    }
    if extra_context:
        context.update(extra_context)
    payload = {"message": message, "context": context}
    frappe.log_error(
        json.dumps(payload, default=str),
        "Tigress Agents Commissions: Salary Slip validation",
    )


def _get_component_map(doc):
    component_map = {}
    for row in (doc.get("earnings") or []) + (doc.get("deductions") or []):
        if row.salary_component:
            component_map[row.salary_component] = row
    return component_map


def _get_payroll_month(doc):
    start_date = doc.get("start_date") or doc.get("posting_date")
    end_date = doc.get("end_date") or start_date

    if not start_date and not end_date:
        return None

    start = getdate(start_date) if start_date else None
    end = getdate(end_date) if end_date else start

    if start and end and (start.month != end.month or start.year != end.year):
        return get_first_day(end)

    return get_first_day(start or end)


def _get_agent_type_row(doc):
    salary_structure = doc.get("salary_structure")
    if not salary_structure:
        return None
    try:
        return get_agent_type_row_by_salary_structure(salary_structure)
    except Exception:
        return None


def _get_commission_source(agent_type_row):
    if not agent_type_row or agent_type_row.commission_type == COMMISSION_TYPE_FIXED:
        return None, None

    source_doctype = (agent_type_row.source_doctype or "").strip()
    mapped = COMMISSION_SOURCE_BY_TYPE.get(agent_type_row.commission_type)
    if mapped:
        fallback_doctype, calculator = mapped
        return source_doctype or fallback_doctype, calculator

    return source_doctype or None, None


def _get_source_parent(source_doctype, payroll_month, salary_structure=None):
    if not source_doctype or not payroll_month:
        return None

    filters = {"month": payroll_month, "docstatus": 1}
    if salary_structure:
        filters["salary_structure"] = salary_structure

    fields = ["name", "salary_structure"]
    if source_doctype == "KPI Scorecard":
        fields.append("support_allowance_low")

    return frappe.db.get_value(
        source_doctype,
        filters,
        fields,
        as_dict=True,
    )


def _get_source_row(source_doctype, source_parent, employee):
    if not source_doctype or not source_parent or not employee:
        return None

    table = SOURCE_TABLES.get(source_doctype)
    if not table:
        return None

    row_name = frappe.db.get_value(
        table["child_doctype"],
        {
            "parent": source_parent.get("name"),
            "parenttype": source_doctype,
            "employee": employee,
        },
        "name",
    )
    if not row_name:
        return None

    return frappe.get_doc(table["child_doctype"], row_name)


def _clean_component_name(value):
    if not value:
        return None

    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None

    return value


def _set_component_amount(row, amount):
    if not row or amount is None:
        return

    value = flt(amount)
    row.amount = value
    row.default_amount = value


def _should_set_component(agent_type_row, apply_on_submit):
    if not agent_type_row:
        return False

    if agent_type_row.commission_type not in (
        COMMISSION_TYPE_RETAIL,
        COMMISSION_TYPE_SUPER,
        COMMISSION_TYPE_SUPER_PLUS,
        COMMISSION_TYPE_SUPPORT,
        COMMISSION_TYPE_FIXED,
    ):
        return False

    if agent_type_row.auto_fill_method == "Calculate on Payslip Submit":
        return apply_on_submit

    return True


def _should_override_component(component_name):
    if not component_name:
        return True

    try:
        meta = frappe.get_meta("Salary Component")
    except Exception:
        return True

    fields = []
    if meta.has_field("formula"):
        fields.append("formula")
    if meta.has_field("amount_based_on_formula"):
        fields.append("amount_based_on_formula")
    if not fields:
        return True

    try:
        values = frappe.db.get_value(
            "Salary Component", component_name, fields, as_dict=True
        )
    except Exception:
        return True

    if not values:
        return True

    if values.get("formula"):
        return False

    if values.get("amount_based_on_formula"):
        return False

    return True


def _set_source_link(doc, source_doctype, source_name):
    if not source_doctype or not source_name:
        return

    fieldname = SOURCE_LINK_FIELDS.get(source_doctype)
    if not fieldname:
        return

    try:
        if doc.meta.has_field(fieldname):
            setattr(doc, fieldname, source_name)
    except Exception:
        return


def _validate_source_salary_structure(doc, source_doc, source_doctype):
    try:
        if not source_doc or not source_doc.get("salary_structure"):
            return
    except Exception:
        return

    slip_structure = doc.get("salary_structure")
    source_structure = source_doc.get("salary_structure")
    source_name = source_doc.get("name")
    if slip_structure and source_structure and slip_structure != source_structure:
        message = _(
            "{0} {1} is linked to Salary Structure {2}, but the Salary Slip uses {3}."
        ).format(source_doctype, source_name, source_structure, slip_structure)
        _log_and_throw(
            doc,
            message,
            extra_context={
                "source_doctype": source_doctype,
                "source_name": source_name,
                "source_salary_structure": source_structure,
                "salary_structure": slip_structure,
            },
        )


def _get_fixed_gross(doc, gross_component, fixed_basic=None, component_map=None):
    base_amount = None
    if fixed_basic is not None:
        base_amount = flt(fixed_basic)
    elif component_map and gross_component in component_map:
        base_amount = flt(component_map[gross_component].amount)

    allowances = _get_non_total_earnings(doc, gross_component)
    if base_amount is None:
        return None

    return base_amount + allowances


def _get_non_total_earnings(doc, gross_component):
    total = 0.0
    for row in doc.get("earnings") or []:
        if row.salary_component == gross_component:
            continue
        if getattr(row, "do_not_include_in_total", False):
            total += flt(row.amount)
    return total
