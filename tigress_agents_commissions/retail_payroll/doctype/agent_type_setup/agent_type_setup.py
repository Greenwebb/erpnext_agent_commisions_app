import frappe
from frappe import _
from frappe.model.document import Document

from tigress_agents_commissions.utils.config import (
    COMMISSION_TYPE_FIXED,
    COMMISSION_TYPE_RETAIL,
    COMMISSION_TYPE_SUPER,
    COMMISSION_TYPE_SUPER_PLUS,
    COMMISSION_TYPE_SUPPORT,
)


class AgentTypeSetup(Document):
    """Central configuration for payroll agent types."""

    def validate(self):
        self._apply_commission_defaults()
        self._set_formula_references()
        self._validate_agent_types()
        self._validate_source_field_mappings()

    def _apply_commission_defaults(self):
        for row in self.agent_types or []:
            self._set_defaults_for_row(row)

    def _set_defaults_for_row(self, row):
        defaults = {
            COMMISSION_TYPE_FIXED: {
                "source_doctype": None,
                "gross_earning_component": "STANDARD_BASIC",
                "minimum_gross_enabled": 0,
                "minimum_gross_amount": 0,
            },
            COMMISSION_TYPE_RETAIL: {
                "source_doctype": "Monthly Transaction Volume",
                "gross_earning_component": "RETAIL_GROSS",
                "minimum_gross_enabled": 1,
                "minimum_gross_amount": 500,
            },
            COMMISSION_TYPE_SUPER: {
                "source_doctype": "Monthly Performance vs Target",
                "gross_earning_component": "SUPER_GROSS",
                "minimum_gross_enabled": 1,
                "minimum_gross_amount": 500,
            },
            COMMISSION_TYPE_SUPPORT: {
                "source_doctype": "KPI Scorecard",
                "gross_earning_component": "SUPPORT_GROSS",
                "minimum_gross_enabled": 0,
                "minimum_gross_amount": 0,
            },
            COMMISSION_TYPE_SUPER_PLUS: {
                "source_doctype": "Monthly Performance vs Target",
                "gross_earning_component": "SUPER_GROSS",
                "minimum_gross_enabled": 0,
                "minimum_gross_amount": 0,
            },
        }

        config = defaults.get(row.commission_type)
        if not config:
            return

        for fieldname, value in config.items():
            if fieldname == "source_doctype" and row.commission_type == COMMISSION_TYPE_FIXED:
                row.source_doctype = None
                continue
            if _is_empty(getattr(row, fieldname, None)):
                setattr(row, fieldname, value)

    def _set_formula_references(self):
        for row in self.agent_types or []:
            row.formula_reference = self.get_formula_for_type(row.commission_type)

    def _validate_agent_types(self):
        if not self.agent_types:
            frappe.throw(_("Add at least one agent type."))

        seen_codes = set()
        for row in self.agent_types:
            if not row.agent_type_name:
                frappe.throw(_("Agent Type Name is required."))
            if not row.agent_type_code:
                frappe.throw(_("Agent Type Code is required."))

            row.agent_type_code = row.agent_type_code.strip()
            if row.agent_type_code in seen_codes:
                frappe.throw(_("Agent Type Codes must be unique."))
            seen_codes.add(row.agent_type_code)

            if not row.default_salary_structure:
                frappe.throw(
                    _("Default Salary Structure is required for {0}.").format(
                        row.agent_type_code
                    )
                )
            if not frappe.db.exists("Salary Structure", row.default_salary_structure):
                frappe.throw(
                    _("Salary Structure '{0}' does not exist.").format(
                        row.default_salary_structure
                    )
                )

            if not row.gross_earning_component:
                frappe.throw(
                    _("Gross Earning Component is required for {0}.").format(
                        row.agent_type_code
                    )
                )
            if not frappe.db.exists("Salary Component", row.gross_earning_component):
                frappe.throw(
                    _("Salary Component '{0}' does not exist.").format(
                        row.gross_earning_component
                    )
                )

            if row.commission_type != COMMISSION_TYPE_FIXED:
                if not row.source_doctype:
                    frappe.throw(
                        _("Source DocType is required for {0}.").format(
                            row.agent_type_code
                        )
                    )
                if row.source_doctype and not frappe.db.exists(
                    "DocType", row.source_doctype
                ):
                    frappe.throw(
                        _("DocType '{0}' does not exist.").format(row.source_doctype)
                    )

            if row.minimum_gross_enabled and not row.minimum_gross_amount:
                frappe.throw(
                    _("Minimum Gross Amount is required when enabled for {0}.").format(
                        row.agent_type_code
                    )
                )

    def _validate_source_field_mappings(self):
        if not self.source_field_mapping:
            return

        code_to_name = {
            row.agent_type_code: row.agent_type_name for row in self.agent_types or []
        }
        for row in self.source_field_mapping:
            if not row.agent_type_code:
                frappe.throw(_("Agent Type Code is required for Source Field Mapping."))
            if row.agent_type_code not in code_to_name:
                frappe.throw(
                    _("Unknown Agent Type Code in Source Field Mapping: {0}.").format(
                        row.agent_type_code
                    )
                )
            if hasattr(row, "agent_type_name") and not row.agent_type_name:
                row.agent_type_name = code_to_name.get(row.agent_type_code)

    def get_agent_type(self, agent_type_code):
        for row in self.agent_types or []:
            if row.agent_type_code == agent_type_code:
                return row
        return None

    def get_formula_for_type(self, commission_type):
        formulas = {
            COMMISSION_TYPE_FIXED: (
                "Gross = Fixed_Basic_Salary + Allowances\n"
                "No commission or performance calculation"
            ),
            COMMISSION_TYPE_RETAIL: (
                "Banks_Commission = (Zanaco_Volume + FNB_Volume + Other_Banks_Volume)"
                " * RETAIL_BANKS_COMMISSION_RATE\n"
                "Mobile_Commission = (Airtel_Volume + Zoona_Volume + Kazang_Volume"
                " + Other_Mobile_Volume) * RETAIL_MOBILE_COMMISSION_RATE\n"
                "Total_Commission = Banks_Commission + Mobile_Commission\n"
                "Gross = Max(Total_Commission, RETAIL_AGENT_MINIMUM_GROSS)"
            ),
            COMMISSION_TYPE_SUPER: (
                "Base = Tiered amount from Actual_Volume thresholds\n"
                "Performance_Percentage = (Actual_Volume / Target_Volume) * 100\n"
                "Commission = (Performance_Percentage / 100) * Base\n"
                "Gross = Max(Commission, SUPER_AGENT_MINIMUM_GROSS)\n"
                "Grace Period: SUPER_AGENT_GRACE_PERIOD_MONTHS consecutive months "
                "below SUPER_AGENT_PERFORMANCE_THRESHOLD"
            ),
            COMMISSION_TYPE_SUPPORT: (
                "If KPI_Performance_Score >= SUPPORT_AGENT_PERFORMANCE_THRESHOLD:\n"
                "  Support_Allowance = SUPPORT_AGENT_ALLOWANCE_HIGH\n"
                "Else:\n"
                "  Support_Allowance = SUPPORT_AGENT_ALLOWANCE_LOW\n"
                "Gross = Fixed_Basic_Salary + Support_Allowance"
            ),
            COMMISSION_TYPE_SUPER_PLUS: (
                "Performance_Ratio = Actual_Volume / Target_Volume\n"
                "If Performance_Ratio < SUPER_AGENT_PLUS_MIN_PERFORMANCE:\n"
                "  Gross = 0\n"
                "Else:\n"
                "  Capped_Performance = Min(Performance_Ratio, SUPER_AGENT_PLUS_MAX_PERFORMANCE)\n"
                "  Gross = SUPER_AGENT_PLUS_BASE_AMOUNT * Capped_Performance"
            ),
        }
        return formulas.get(commission_type, "")


def _is_empty(value):
    return value is None or value == ""
