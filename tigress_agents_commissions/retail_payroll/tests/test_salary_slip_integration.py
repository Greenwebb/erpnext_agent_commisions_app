from types import SimpleNamespace

from frappe.tests.utils import FrappeTestCase

from tigress_agents_commissions.hrms_integration import salary_slip
from tigress_agents_commissions.utils.config import (
    COMMISSION_TYPE_FIXED,
    COMMISSION_TYPE_RETAIL,
    COMMISSION_TYPE_SUPER,
    COMMISSION_TYPE_SUPER_PLUS,
    COMMISSION_TYPE_SUPPORT,
)


class _DummySlip:
    def __init__(self, earnings):
        self._earnings = earnings

    def get(self, fieldname):
        if fieldname == "earnings":
            return self._earnings
        return None


class TestSalarySlipIntegration(FrappeTestCase):
    def test_should_set_component_for_all_types(self):
        for commission_type in (
            COMMISSION_TYPE_RETAIL,
            COMMISSION_TYPE_SUPER,
            COMMISSION_TYPE_SUPER_PLUS,
            COMMISSION_TYPE_SUPPORT,
            COMMISSION_TYPE_FIXED,
        ):
            agent_type_row = SimpleNamespace(
                commission_type=commission_type,
                auto_fill_method="Inject on Payslip Creation",
            )
            self.assertTrue(
                salary_slip._should_set_component(agent_type_row, apply_on_submit=False)
            )

        submit_only = SimpleNamespace(
            commission_type=COMMISSION_TYPE_SUPPORT,
            auto_fill_method="Calculate on Payslip Submit",
        )
        self.assertFalse(
            salary_slip._should_set_component(submit_only, apply_on_submit=False)
        )
        self.assertTrue(
            salary_slip._should_set_component(submit_only, apply_on_submit=True)
        )

    def test_fixed_gross_includes_non_total_allowances(self):
        gross_component = "STANDARD_BASIC"
        earnings = [
            SimpleNamespace(salary_component=gross_component, amount=4000),
            SimpleNamespace(
                salary_component="Allowance",
                amount=500,
                do_not_include_in_total=True,
            ),
            SimpleNamespace(salary_component="Other", amount=200),
        ]
        slip = _DummySlip(earnings)
        component_map = {gross_component: earnings[0]}

        gross_pay = salary_slip._get_fixed_gross(
            slip,
            gross_component,
            fixed_basic=None,
            component_map=component_map,
        )

        self.assertEqual(gross_pay, 4500)
