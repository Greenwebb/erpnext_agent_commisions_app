from types import SimpleNamespace
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from tigress_agents_commissions.utils.config import (
    COMMISSION_TYPE_SUPER,
    COMMISSION_TYPE_SUPPORT,
)


class TestDocTypeCalculations(FrappeTestCase):
    def test_kpi_scorecard_computed_fields_use_fixed_basic(self):
        doc = frappe.get_doc(
            {
                "doctype": "KPI Scorecard",
                "month": "2025-01-01",
                "salary_structure": "Support Structure",
                "kpi_scores": [
                    {"employee": "EMP-001"},
                ],
            }
        )
        config = SimpleNamespace()
        agent_type_row = SimpleNamespace(commission_type=COMMISSION_TYPE_SUPPORT)

        with mock.patch(
            "tigress_agents_commissions.retail_payroll.doctype.kpi_scorecard.kpi_scorecard.get_assignment_base",
            return_value=4000,
        ), mock.patch(
            "tigress_agents_commissions.retail_payroll.doctype.kpi_scorecard.kpi_scorecard.calculate_support_allowance",
            return_value={"support_allowance": 1500, "gross_pay": 5500},
        ) as mocked:
            doc._set_computed_fields(config, agent_type_row)
            _, kwargs = mocked.call_args
            self.assertEqual(kwargs.get("fixed_basic"), 4000)

        row = doc.kpi_scores[0]
        self.assertEqual(row.support_allowance, 1500)
        self.assertEqual(row.gross_pay, 5500)

    def test_performance_vs_target_sets_computed_fields(self):
        doc = frappe.get_doc(
            {
                "doctype": "Monthly Performance vs Target",
                "month": "2025-02-01",
                "salary_structure": "Super Structure",
                "performance_data": [
                    {"employee": "EMP-002", "target_volume": 100, "actual_volume": 60},
                ],
            }
        )
        config = SimpleNamespace()
        agent_type_row = SimpleNamespace(commission_type=COMMISSION_TYPE_SUPER)

        with mock.patch(
            "tigress_agents_commissions.retail_payroll.doctype.monthly_performance_vs_target.monthly_performance_vs_target.calculate_super_commission",
            return_value={
                "performance_percentage": 60,
                "base_tier": "Tier 1",
                "base_amount": 2000,
                "commission": 1200,
                "minimum_gross_applied": 0,
                "gross_pay": 1200,
                "grace_period_counter": 0,
                "grace_period_status": "Reset",
            },
        ):
            doc._set_computed_fields(config, agent_type_row)

        row = doc.performance_data[0]
        self.assertEqual(row.performance_percentage, 60)
        self.assertEqual(row.base_tier, "Tier 1")
        self.assertEqual(row.base_amount, 2000)
        self.assertEqual(row.commission, 1200)
        self.assertEqual(row.gross_pay, 1200)
