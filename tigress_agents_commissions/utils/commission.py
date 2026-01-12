import frappe
from frappe.utils import add_months, flt, get_first_day, getdate

from tigress_agents_commissions.utils.config import get_payroll_config


def calculate_commission(volume_doc, config=None, agent_type_row=None):
    if not config:
        config = get_payroll_config()

    bank_rate = _get_rate(config, "retail_banks_commission_rate")
    mobile_rate = _get_rate(config, "retail_mobile_commission_rate")
    min_gross = _get_minimum_gross(config, agent_type_row, "retail_agent_minimum_gross")

    bank_total = (
        flt(_get_value(volume_doc, "zanaco_volume"))
        + flt(_get_value(volume_doc, "fnb_volume"))
        + flt(_get_value(volume_doc, "other_banks_volume"))
    )
    mobile_total = (
        flt(_get_value(volume_doc, "airtel_volume"))
        + flt(_get_value(volume_doc, "zoona_volume"))
        + flt(_get_value(volume_doc, "kazang_volume"))
        + flt(_get_value(volume_doc, "other_mobile_volume"))
    )

    banks_commission = bank_total * bank_rate
    mobile_commission = mobile_total * mobile_rate
    total_commission = banks_commission + mobile_commission
    gross_pay = max(total_commission, min_gross)
    minimum_gross_applied = 1 if total_commission < min_gross else 0

    return {
        "banks_commission": banks_commission,
        "mobile_commission": mobile_commission,
        "total_commission": total_commission,
        "gross_pay": gross_pay,
        "minimum_gross_applied": minimum_gross_applied,
        "banks_total": bank_total,
        "mobile_total": mobile_total,
        "total_bank_volume": bank_total,
        "total_mobile_volume": mobile_total,
        "total_transaction_volume": bank_total + mobile_total,
    }


def calculate_super_commission(
    performance_doc,
    config=None,
    agent_type_row=None,
    payroll_month=None,
    salary_structure=None,
):
    if not config:
        config = get_payroll_config()

    actual_volume = flt(_get_value(performance_doc, "actual_volume"))
    target_volume = flt(_get_value(performance_doc, "target_volume"))
    performance_ratio = _get_performance_ratio(actual_volume, target_volume)
    performance_percentage = performance_ratio * 100

    tier_label, base_amount, tier_index = _get_super_tier(actual_volume, config)

    applied_tier, applied_base, grace_counter, grace_status = _apply_super_grace_period(
        tier_label,
        base_amount,
        tier_index,
        performance_doc,
        config,
        payroll_month=payroll_month,
        salary_structure=salary_structure,
    )

    commission = performance_ratio * applied_base
    min_gross = _get_minimum_gross(config, agent_type_row, "super_agent_minimum_gross")
    gross_pay = max(commission, min_gross)
    minimum_gross_applied = 1 if commission < min_gross else 0

    return {
        "performance_percentage": performance_percentage,
        "base_tier": applied_tier,
        "base_amount": applied_base,
        "commission": commission,
        "commission_amount": commission,
        "gross_pay": gross_pay,
        "minimum_gross_applied": minimum_gross_applied,
        "grace_period_counter": grace_counter,
        "grace_period_status": grace_status,
        "actual_volume": actual_volume,
        "target_volume": target_volume,
    }


def calculate_super_plus_commission(performance_doc, config=None, agent_type_row=None):
    if not config:
        config = get_payroll_config()

    actual_volume = flt(_get_value(performance_doc, "actual_volume"))
    target_volume = flt(_get_value(performance_doc, "target_volume"))
    performance_ratio = _get_performance_ratio(actual_volume, target_volume)
    performance_percentage = performance_ratio * 100

    base_amount = _get_rate(config, "super_agent_plus_base_amount")
    min_performance = _get_threshold_value(config, "super_agent_plus_min_performance")
    max_performance = _get_threshold_value(config, "super_agent_plus_max_performance")

    capped_ratio = performance_ratio
    if max_performance:
        capped_ratio = min(performance_ratio, max_performance)

    if performance_ratio < min_performance:
        gross_pay = 0.0
    else:
        gross_pay = capped_ratio * base_amount

    return {
        "performance_percentage": performance_percentage,
        "base_tier": None,
        "base_amount": base_amount,
        "commission": gross_pay,
        "commission_amount": gross_pay,
        "gross_pay": gross_pay,
        "minimum_gross_applied": 0,
        "grace_period_counter": 0,
        "grace_period_status": "Reset",
        "actual_volume": actual_volume,
        "target_volume": target_volume,
    }


def calculate_support_allowance(
    kpi_doc,
    config=None,
    agent_type_row=None,
    fixed_basic=None,
    allowance_low_override=None,
):
    if not config:
        config = get_payroll_config()

    fixed_basic = flt(fixed_basic or 0)

    if _has_kpi_metrics(kpi_doc):
        field_visits_target = flt(_get_value(kpi_doc, "field_visits_target"))
        field_visits_actual = flt(_get_value(kpi_doc, "field_visits_actual"))
        field_visits_percentage = _calculate_percentage(
            field_visits_actual, field_visits_target
        )

        query_resolution_actual = _to_percent(
            _get_value(kpi_doc, "query_resolution_actual")
        )

        agent_satisfaction_target = flt(
            _get_value(kpi_doc, "agent_satisfaction_target")
        )
        agent_satisfaction_actual = flt(
            _get_value(kpi_doc, "agent_satisfaction_actual")
        )
        agent_satisfaction_percentage = _calculate_percentage(
            agent_satisfaction_actual, agent_satisfaction_target
        )

        compliance_actual = _to_percent(_get_value(kpi_doc, "compliance_actual"))

        overall_kpi_score = _average_percentages(
            field_visits_percentage,
            query_resolution_actual,
            agent_satisfaction_percentage,
            compliance_actual,
        )

        threshold_percent = _get_threshold_percent(
            config, "support_agent_performance_threshold"
        )
        threshold_met = overall_kpi_score >= threshold_percent

        allowance_high = _get_rate(config, "support_agent_allowance_high")
        allowance_low = _get_rate(config, "support_agent_allowance_low")
        if allowance_low_override is not None and allowance_low_override != "":
            allowance_low = flt(allowance_low_override)
        support_allowance = allowance_high if threshold_met else allowance_low
        gross_pay = support_allowance + fixed_basic

        return {
            "field_visits_percentage": field_visits_percentage,
            "agent_satisfaction_percentage": agent_satisfaction_percentage,
            "overall_kpi_score": overall_kpi_score,
            "performance_threshold": threshold_percent,
            "threshold_met": 1 if threshold_met else 0,
            "support_allowance": support_allowance,
            "fixed_basic_salary": fixed_basic,
            "gross_pay": gross_pay,
        }

    score = flt(_get_value(kpi_doc, "kpi_performance_score"))
    if score > 1:
        score = score / 100

    threshold = _get_threshold_value(config, "support_agent_performance_threshold")
    allowance_high = _get_rate(config, "support_agent_allowance_high")
    allowance_low = _get_rate(config, "support_agent_allowance_low")
    if allowance_low_override is not None and allowance_low_override != "":
        allowance_low = flt(allowance_low_override)

    support_allowance = allowance_high if score >= threshold else allowance_low
    gross_pay = support_allowance + fixed_basic

    return {
        "overall_kpi_score": score * 100,
        "performance_threshold": threshold * 100,
        "threshold_met": 1 if score >= threshold else 0,
        "support_allowance": support_allowance,
        "fixed_basic_salary": fixed_basic,
        "gross_pay": gross_pay,
    }


def _get_rate(config, fieldname):
    if not config:
        return 0.0

    return flt(getattr(config, fieldname, 0))


def _get_minimum_gross(config, agent_type_row, fieldname):
    if agent_type_row and getattr(agent_type_row, "minimum_gross_enabled", False):
        return flt(getattr(agent_type_row, "minimum_gross_amount", 0))

    return _get_rate(config, fieldname)


def _get_super_tier(actual_volume, config):
    if actual_volume <= 0:
        return "Tier 1", 0.0, 1

    tier_1_min = _get_rate(config, "super_agent_base_tier_1_min")
    tier_1_max = _get_rate(config, "super_agent_base_tier_1_max")
    tier_1_amount = _get_rate(config, "super_agent_base_tier_1_amount")

    tier_2_min = _get_rate(config, "super_agent_base_tier_2_min")
    tier_2_max = _get_rate(config, "super_agent_base_tier_2_max")
    tier_2_amount = _get_rate(config, "super_agent_base_tier_2_amount")

    tier_3_min = _get_rate(config, "super_agent_base_tier_3_min")
    tier_3_amount = _get_rate(config, "super_agent_base_tier_3_amount")

    if tier_1_max <= 0:
        tier_1_max = tier_2_min
    if tier_2_max <= 0:
        tier_2_max = tier_3_min

    if actual_volume >= tier_3_min:
        return "Tier 3", tier_3_amount, 3
    if actual_volume >= tier_2_min and (not tier_2_max or actual_volume < tier_2_max):
        return "Tier 2", tier_2_amount, 2
    if actual_volume >= tier_1_min and (not tier_1_max or actual_volume < tier_1_max):
        return "Tier 1", tier_1_amount, 1

    return "Tier 1", 0.0, 1


def _tier_index(tier_label):
    label = (tier_label or "").strip().lower()
    if label.endswith("1"):
        return 1
    if label.endswith("2"):
        return 2
    if label.endswith("3"):
        return 3
    return 0


def _get_performance_ratio(actual_volume, target_volume):
    if not target_volume:
        return 0.0
    return flt(actual_volume) / flt(target_volume)


def _get_threshold_value(config, fieldname):
    threshold = _get_rate(config, fieldname)
    if threshold > 1:
        threshold = threshold / 100
    return threshold


def _get_threshold_percent(config, fieldname):
    threshold = _get_rate(config, fieldname)
    if threshold <= 1:
        return threshold * 100
    return threshold


def _apply_super_grace_period(
    current_tier,
    current_base,
    current_index,
    performance_doc,
    config,
    payroll_month=None,
    salary_structure=None,
):
    grace_months = int(flt(getattr(config, "super_agent_grace_period_months", 0)))
    if grace_months <= 0:
        return current_tier, current_base, 0, "Reset"

    employee = _get_value(performance_doc, "employee")
    payroll_month = (
        payroll_month
        or _get_value(performance_doc, "month")
        or _get_value(performance_doc, "payroll_month")
    )
    salary_structure = salary_structure or _get_value(
        performance_doc, "salary_structure"
    )

    if not employee or not payroll_month:
        return current_tier, current_base, 0, "Reset"

    try:
        payroll_month = get_first_day(getdate(payroll_month))
    except Exception:
        return current_tier, current_base, 0, "Reset"

    previous = _get_previous_performance_row(employee, payroll_month, salary_structure)
    if not previous:
        return current_tier, current_base, 0, "Reset"

    expected_month = add_months(payroll_month, -1)
    previous_month = previous.get("month")
    if not previous_month:
        return current_tier, current_base, 0, "Reset"

    try:
        previous_month = get_first_day(getdate(previous_month))
    except Exception:
        return current_tier, current_base, 0, "Reset"

    if previous_month != expected_month:
        return current_tier, current_base, 0, "Reset"

    prev_tier = previous.get("base_tier")
    prev_base_amount = flt(previous.get("base_amount") or 0)
    prev_actual = flt(previous.get("actual_volume") or 0)

    if not prev_tier:
        prev_tier, prev_base_amount, prev_index = _get_super_tier(prev_actual, config)
    else:
        prev_index = _tier_index(prev_tier)

    if current_index >= prev_index:
        return current_tier, current_base, 0, "Reset"

    prev_counter = int(flt(previous.get("grace_period_counter") or 0))
    new_counter = prev_counter + 1
    if new_counter > grace_months:
        return current_tier, current_base, 0, "Expired"

    if not prev_base_amount:
        prev_base_amount = current_base

    return prev_tier, prev_base_amount, new_counter, "Active"


def _get_previous_performance_row(employee, payroll_month, salary_structure=None):
    if not employee or not payroll_month:
        return None

    filters = [employee, payroll_month]
    salary_clause = ""
    if salary_structure:
        salary_clause = " and parent.salary_structure = %s"
        filters.append(salary_structure)

    query = (
        "select child.base_tier, child.base_amount, child.grace_period_counter, "
        "child.actual_volume, parent.month "
        "from `tabMonthly Performance Data` child "
        "join `tabMonthly Performance vs Target` parent on parent.name = child.parent "
        "where child.employee = %s and parent.docstatus = 1 and parent.month < %s"
        + salary_clause
        + " order by parent.month desc limit 1"
    )

    rows = frappe.db.sql(query, filters, as_dict=True)
    return rows[0] if rows else None


def _calculate_percentage(actual, target):
    if target <= 0:
        return 0.0
    return (flt(actual) / flt(target)) * 100


def _average_percentages(*values):
    if not values:
        return 0.0
    total = sum(flt(value) for value in values)
    return total / len(values)


def _to_percent(value):
    value = flt(value)
    if 0 < value <= 1:
        return value * 100
    return value


def _has_kpi_metrics(kpi_doc):
    fieldnames = (
        "field_visits_actual",
        "query_resolution_actual",
        "agent_satisfaction_actual",
        "compliance_actual",
    )

    if isinstance(kpi_doc, dict):
        return any(fieldname in kpi_doc for fieldname in fieldnames)

    if hasattr(kpi_doc, "meta"):
        try:
            return any(kpi_doc.meta.has_field(fieldname) for fieldname in fieldnames)
        except Exception:
            pass

    return any(hasattr(kpi_doc, fieldname) for fieldname in fieldnames)


def _get_value(doc, fieldname, default=0):
    if doc is None:
        return default

    if isinstance(doc, dict):
        return doc.get(fieldname, default)

    if hasattr(doc, "get"):
        try:
            return doc.get(fieldname, default)
        except Exception:
            pass

    return getattr(doc, fieldname, default)
