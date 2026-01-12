import frappe
from frappe.utils import flt, get_first_day, getdate

from tigress_agents_commissions.utils.config import (
    COMMISSION_TYPE_RETAIL,
    COMMISSION_TYPE_SUPER,
    get_agent_type_row_by_salary_structure,
    get_agent_type_setup,
    get_payroll_config,
    get_payroll_config_variables,
)
from tigress_agents_commissions.utils.hrms import is_doctype_available


RETAIL_FIELDS = (
    "zanaco_volume",
    "fnb_volume",
    "other_banks_volume",
    "airtel_volume",
    "zoona_volume",
    "kazang_volume",
    "other_mobile_volume",
)

RETAIL_COMPUTED_FIELDS = (
    "banks_total",
    "mobile_total",
    "banks_commission",
    "mobile_commission",
    "total_commission",
    "minimum_gross_applied",
    "gross_pay",
)

SUPER_FIELDS = (
    "target_volume",
    "actual_volume",
    "performance_percentage",
    "base_tier",
    "base_amount",
    "commission",
    "minimum_gross_applied",
    "gross_pay",
    "grace_period_counter",
    "grace_period_status",
)

KPI_FIELDS = (
    "field_visits_target",
    "field_visits_actual",
    "field_visits_percentage",
    "query_resolution_target",
    "query_resolution_actual",
    "agent_satisfaction_target",
    "agent_satisfaction_actual",
    "agent_satisfaction_percentage",
    "compliance_target",
    "compliance_actual",
    "overall_kpi_score",
    "performance_threshold",
    "threshold_met",
    "support_allowance",
    "fixed_basic_salary",
    "gross_pay",
)

SOURCE_VARIABLE_FIELDS = {
    "Monthly Transaction Volume": RETAIL_FIELDS + RETAIL_COMPUTED_FIELDS,
    "Monthly Performance vs Target": SUPER_FIELDS,
    "KPI Scorecard": KPI_FIELDS,
}

SOURCE_TABLES = {
    "Monthly Transaction Volume": "Monthly Transaction Volume Row",
    "Monthly Performance vs Target": "Monthly Performance Data",
    "KPI Scorecard": "Monthly KPI Score",
}

FORMULA_ALIASES = {
    "zanaco_volume": ["Zanaco_Volume"],
    "fnb_volume": ["FNB_Volume"],
    "other_banks_volume": ["Other_Banks_Volume"],
    "airtel_volume": ["Airtel_Volume"],
    "zoona_volume": ["Zoona_Volume"],
    "kazang_volume": ["Kazang_Volume"],
    "other_mobile_volume": ["Other_Mobile_Volume"],
    "banks_total": ["Banks_Total", "Total_Bank_Volume"],
    "mobile_total": ["Mobile_Total", "Total_Mobile_Volume"],
    "banks_commission": ["Banks_Commission"],
    "mobile_commission": ["Mobile_Commission"],
    "total_commission": ["Total_Commission"],
    "target_volume": ["Target_Volume"],
    "actual_volume": ["Actual_Volume"],
    "performance_percentage": ["Performance_Percentage"],
    "total_transaction_volume": ["Total_Transaction_Volume"],
    "base_tier": ["Base_Tier"],
    "base_amount": ["Base"],
    "commission": ["Commission", "Commission_Amount"],
    "overall_kpi_score": ["KPI_Performance_Score", "Overall_KPI_Score"],
    "support_allowance": ["Support_Allowance"],
    "fixed_basic_salary": ["Fixed_Basic_Salary"],
    "gross_pay": ["Gross"],
}

SAFE_FORMULA_FUNCTIONS = {
    "max": max,
    "min": min,
    "abs": abs,
    "round": round,
}


def _get_base_salary_slip_class():
    try:
        from hrms.payroll.doctype.salary_slip.salary_slip import SalarySlip as BaseSalarySlip
    except Exception:
        from erpnext.payroll.doctype.salary_slip.salary_slip import SalarySlip as BaseSalarySlip

    return BaseSalarySlip


BaseSalarySlip = _get_base_salary_slip_class()


class RetailSalarySlip(BaseSalarySlip):
    def get_data_for_eval(self):
        result = super().get_data_for_eval()
        if isinstance(result, tuple):
            data, default_data = result
        else:
            data = result
            default_data = data.copy() if hasattr(data, "copy") else frappe._dict()
        if hasattr(self, "whitelisted_globals") and isinstance(self.whitelisted_globals, dict):
            self.whitelisted_globals.update(SAFE_FORMULA_FUNCTIONS)
        data.update(SAFE_FORMULA_FUNCTIONS)
        default_data.update(SAFE_FORMULA_FUNCTIONS)
        config = get_payroll_config()
        variables = get_payroll_config_variables(config)
        if variables:
            data.update(variables)
            default_data.update(variables)
        agent_type_row = _get_agent_type_row(self)
        if not agent_type_row:
            return data, default_data

        _apply_minimum_gross_variables(data, agent_type_row)
        _apply_minimum_gross_variables(default_data, agent_type_row)

        source_doctype, source_doc = _get_source_record(self, agent_type_row)
        if source_doc:
            source_variables = _build_source_variables(source_doc, source_doctype)
            data.update(source_variables)
            default_data.update(source_variables)
            _apply_source_field_mappings(data, source_doc, agent_type_row)
            _apply_source_field_mappings(default_data, source_doc, agent_type_row)
        return data, default_data


def _get_agent_type_row(doc):
    salary_structure = doc.get("salary_structure")
    if not salary_structure:
        return None
    try:
        return get_agent_type_row_by_salary_structure(salary_structure)
    except Exception:
        return None


def _get_source_record(doc, agent_type_row):
    source_doctype = (agent_type_row.source_doctype or "").strip()
    if not source_doctype or source_doctype not in SOURCE_VARIABLE_FIELDS:
        return None, None

    if not is_doctype_available(source_doctype):
        return None, None

    if not doc.employee:
        return None, None

    payroll_month = _get_payroll_month(doc)
    if not payroll_month:
        return None, None

    salary_structure = doc.get("salary_structure")
    if not salary_structure:
        return None, None

    parent = frappe.db.get_value(
        source_doctype,
        {
            "month": payroll_month,
            "salary_structure": salary_structure,
            "docstatus": 1,
        },
        ["name"],
        as_dict=True,
    )
    if not parent:
        return None, None

    child_doctype = SOURCE_TABLES.get(source_doctype)
    if not child_doctype:
        return None, None

    fields = ["name", *SOURCE_VARIABLE_FIELDS[source_doctype]]
    record = frappe.db.get_value(
        child_doctype,
        {
            "parent": parent.get("name"),
            "parenttype": source_doctype,
            "employee": doc.employee,
        },
        fields,
        as_dict=True,
    )
    return source_doctype, record


def _build_source_variables(source_doc, source_doctype):
    variables = {}
    fields = SOURCE_VARIABLE_FIELDS.get(source_doctype, [])
    for field in fields:
        value = source_doc.get(field)
        if value is None:
            continue
        _set_variable(variables, field, value)

    if source_doctype == "Monthly Transaction Volume":
        banks_total = variables.get("banks_total")
        mobile_total = variables.get("mobile_total")
        if banks_total is not None and mobile_total is not None:
            total_transaction_volume = flt(banks_total) + flt(mobile_total)
            _set_variable(variables, "total_transaction_volume", total_transaction_volume)
    return variables


def _apply_source_field_mappings(variables, source_doc, agent_type_row):
    mappings = _get_source_field_mappings(agent_type_row)
    if not mappings:
        return

    for mapping in mappings:
        fieldname = mapping.source_field
        variable_name = mapping.variable_name
        if not fieldname or not variable_name:
            continue

        value = None
        if source_doc:
            value = source_doc.get(fieldname)

        if value is None and mapping.default_value not in (None, ""):
            value = _coerce_default_value(mapping.default_value, mapping.data_type)

        if value is None:
            continue

        variables[variable_name] = value
        variables[variable_name.upper()] = value


def _apply_minimum_gross_variables(variables, agent_type_row):
    if not agent_type_row or not agent_type_row.minimum_gross_enabled:
        return

    minimum_gross = flt(getattr(agent_type_row, "minimum_gross_amount", 0))
    if agent_type_row.commission_type == COMMISSION_TYPE_RETAIL:
        variables["RETAIL_AGENT_MINIMUM_GROSS"] = minimum_gross
        variables["retail_agent_minimum_gross"] = minimum_gross
    elif agent_type_row.commission_type == COMMISSION_TYPE_SUPER:
        variables["SUPER_AGENT_MINIMUM_GROSS"] = minimum_gross
        variables["super_agent_minimum_gross"] = minimum_gross


def _get_source_field_mappings(agent_type_row):
    setup = get_agent_type_setup()
    if not setup or not setup.source_field_mapping:
        return []

    agent_type_code = agent_type_row.agent_type_code or agent_type_row.agent_type_name
    if not agent_type_code:
        return []

    return [
        row
        for row in setup.source_field_mapping
        if row.agent_type_code == agent_type_code
    ]


def _coerce_default_value(value, data_type):
    if value is None:
        return None

    data_type = (data_type or "").lower()
    if data_type in ("currency", "number", "percentage"):
        return flt(value)
    if data_type == "date":
        try:
            return getdate(value)
        except Exception:
            return None
    return value


def _set_variable(variables, fieldname, value):
    variables[fieldname] = value
    variables[fieldname.upper()] = value

    for alias in FORMULA_ALIASES.get(fieldname, []):
        variables[alias] = value
        variables[alias.upper()] = value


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
