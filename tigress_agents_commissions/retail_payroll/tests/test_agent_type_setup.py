from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from tigress_agents_commissions.utils.config import (
    COMMISSION_TYPE_FIXED,
    COMMISSION_TYPE_SUPPORT,
)


class TestAgentTypeSetup(FrappeTestCase):
    def test_defaults_and_formula_reference(self):
        doc = frappe.get_doc(
            {
                "doctype": "Agent Type Setup",
                "agent_types": [
                    {
                        "agent_type_name": "Standard",
                        "agent_type_code": "STANDARD",
                        "commission_type": COMMISSION_TYPE_FIXED,
                        "default_salary_structure": "Standard Structure",
                    },
                    {
                        "agent_type_name": "Support",
                        "agent_type_code": "SUPPORT",
                        "commission_type": COMMISSION_TYPE_SUPPORT,
                        "default_salary_structure": "Support Structure",
                    },
                ],
            }
        )

        with mock.patch("frappe.db.exists", return_value=True):
            doc.validate()

        standard_row = doc.agent_types[0]
        support_row = doc.agent_types[1]

        self.assertEqual(standard_row.gross_earning_component, "STANDARD_BASIC")
        self.assertEqual(standard_row.source_doctype, None)

        self.assertEqual(support_row.gross_earning_component, "SUPPORT_GROSS")
        self.assertEqual(support_row.source_doctype, "KPI Scorecard")
        self.assertIn("SUPPORT_AGENT_ALLOWANCE_LOW", support_row.formula_reference)
