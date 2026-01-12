import frappe
from frappe import _
from frappe.utils import flt

from tigress_agents_commissions.utils.hrms import is_doctype_available


COMMISSION_TYPE_FIXED = "FIXED_SALARY"
COMMISSION_TYPE_RETAIL = "RETAIL_TRANSACTION_COMMISSION"
COMMISSION_TYPE_SUPER = "SUPER_AGENT_PERFORMANCE_COMMISSION"
COMMISSION_TYPE_SUPER_PLUS = "SUPER_AGENT_PLUS_COMMISSION"
COMMISSION_TYPE_SUPPORT = "SUPPORT_AGENT_KPI_ALLOWANCE"


def get_payroll_config():
    if not is_doctype_available("Payroll Configuration"):
        return None

    try:
        return frappe.get_single("Payroll Configuration")
    except Exception:
        return None


def get_agent_type_setup():
    if not is_doctype_available("Agent Type Setup"):
        return None

    try:
        return frappe.get_single("Agent Type Setup")
    except Exception:
        return None


def get_agent_type_setup_or_throw():
    setup = get_agent_type_setup()
    if not setup:
        frappe.throw("Agent Type Setup is missing. Configure it before reporting.")
    return setup


def get_payroll_config_or_throw():
    config = get_payroll_config()
    if not config:
        frappe.throw("Payroll Configuration is missing. Configure it before reporting.")
    return config


def get_salary_component_validation_errors(config, agent_type_row=None):
    errors = []

    if not config:
        errors.append(_("Payroll Configuration is missing. Configure it before reporting."))
        return errors

    if not is_doctype_available("Salary Component"):
        errors.append(_("Salary Component is not available."))
        return errors

    if agent_type_row:
        component_name = getattr(agent_type_row, "gross_earning_component", None)
        if not component_name:
            errors.append(
                _("Set Gross Earning Component for agent type {0}.").format(
                    _format_agent_type_label(agent_type_row)
                )
            )
        else:
            component = frappe.db.get_value(
                "Salary Component",
                component_name,
                ["name", "type"],
                as_dict=True,
            )
            if not component:
                errors.append(
                    _("Salary Component {0} for {1} does not exist.").format(
                        component_name, _format_agent_type_label(agent_type_row)
                    )
                )
            else:
                component_type = component.get("type")
                if component_type and component_type != "Earning":
                    errors.append(
                        _("Salary Component {0} should be type Earning for {1}.").format(
                            component_name, _format_agent_type_label(agent_type_row)
                        )
                    )

    return errors


def validate_salary_component_mappings(config, agent_type_row=None):
    errors = get_salary_component_validation_errors(config, agent_type_row=agent_type_row)
    if errors:
        frappe.throw("\n".join(errors))


def get_payroll_config_variables(config):
    if not config:
        return {}

    variables = {}
    mapping = {
        "retail_banks_commission_rate": "RETAIL_BANKS_COMMISSION_RATE",
        "retail_mobile_commission_rate": "RETAIL_MOBILE_COMMISSION_RATE",
        "retail_agent_minimum_gross": "RETAIL_AGENT_MINIMUM_GROSS",
        "super_agent_minimum_gross": "SUPER_AGENT_MINIMUM_GROSS",
        "super_agent_performance_threshold": "SUPER_AGENT_PERFORMANCE_THRESHOLD",
        "super_agent_base_tier_1_min": "SUPER_AGENT_BASE_TIER_1_MIN",
        "super_agent_base_tier_1_max": "SUPER_AGENT_BASE_TIER_1_MAX",
        "super_agent_base_tier_1_amount": "SUPER_AGENT_BASE_TIER_1_AMOUNT",
        "super_agent_base_tier_2_min": "SUPER_AGENT_BASE_TIER_2_MIN",
        "super_agent_base_tier_2_max": "SUPER_AGENT_BASE_TIER_2_MAX",
        "super_agent_base_tier_2_amount": "SUPER_AGENT_BASE_TIER_2_AMOUNT",
        "super_agent_base_tier_3_min": "SUPER_AGENT_BASE_TIER_3_MIN",
        "super_agent_base_tier_3_amount": "SUPER_AGENT_BASE_TIER_3_AMOUNT",
        "super_agent_grace_period_months": "SUPER_AGENT_GRACE_PERIOD_MONTHS",
        "super_agent_plus_base_amount": "SUPER_AGENT_PLUS_BASE_AMOUNT",
        "super_agent_plus_min_performance": "SUPER_AGENT_PLUS_MIN_PERFORMANCE",
        "super_agent_plus_max_performance": "SUPER_AGENT_PLUS_MAX_PERFORMANCE",
        "support_agent_performance_threshold": "SUPPORT_AGENT_PERFORMANCE_THRESHOLD",
        "support_agent_allowance_high": "SUPPORT_AGENT_ALLOWANCE_HIGH",
        "support_agent_allowance_low": "SUPPORT_AGENT_ALLOWANCE_LOW",
    }

    for fieldname, variable in mapping.items():
        if not hasattr(config, fieldname):
            continue
        value = getattr(config, fieldname)
        if value is None:
            continue
        variables[variable] = flt(value)
        variables[fieldname] = flt(value)

    return variables


def get_salary_structure_for_agent_type(agent_type):
    if not agent_type:
        return None

    agent_type_row = get_agent_type_row(agent_type)
    salary_structure = getattr(agent_type_row, "default_salary_structure", None)
    if not salary_structure:
        frappe.throw(
            _("Set Default Salary Structure for {0}.").format(
                _format_agent_type_label(agent_type_row)
            )
        )

    return salary_structure


@frappe.whitelist()
def get_agent_type_salary_structure(agent_type=None):
    if not agent_type:
        return None
    return get_salary_structure_for_agent_type(agent_type)


def get_agent_type_row(agent_type_code, setup=None, require_active=True):
    if not agent_type_code:
        return None

    if not setup:
        setup = get_agent_type_setup_or_throw()

    for row in setup.agent_types:
        if _matches_agent_type(row, agent_type_code):
            if require_active and not row.is_active:
                frappe.throw(
                    _("Agent type {0} is disabled.").format(_format_agent_type_label(row))
                )
            return row

    frappe.throw(_("Unknown agent type: {0}.").format(agent_type_code))


def get_agent_type_row_by_salary_structure(salary_structure, setup=None, require_active=True):
    if not salary_structure:
        return None

    if not setup:
        setup = get_agent_type_setup_or_throw()

    for row in setup.agent_types:
        if row.default_salary_structure == salary_structure:
            if require_active and not row.is_active:
                frappe.throw(
                    _("Agent type {0} is disabled.").format(_format_agent_type_label(row))
                )
            return row

    return None


@frappe.whitelist()
def get_agent_type_options(active_only=True, commission_type=None):
    setup = get_agent_type_setup()
    if not setup:
        return []

    options = []
    for row in setup.agent_types:
        if active_only and not row.is_active:
            continue
        if commission_type and row.commission_type != commission_type:
            continue
        if row.agent_type_code:
            options.append(row.agent_type_code)
        elif row.agent_type_name:
            options.append(row.agent_type_name)
    return options


def _matches_agent_type(row, value):
    return row.agent_type_code == value or row.agent_type_name == value


def _format_agent_type_label(row):
    if not row:
        return _("Agent Type")
    if row.agent_type_code and row.agent_type_name:
        return "{0} ({1})".format(row.agent_type_name, row.agent_type_code)
    return row.agent_type_name or row.agent_type_code or _("Agent Type")
