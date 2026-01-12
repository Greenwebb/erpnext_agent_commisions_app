from types import SimpleNamespace
from unittest import mock

from frappe.tests.utils import FrappeTestCase

from tigress_agents_commissions.utils.commission import (
    calculate_commission,
    calculate_super_commission,
    calculate_super_plus_commission,
    calculate_support_allowance,
)


class TestCommissionCalculation(FrappeTestCase):
    def test_calculate_commission_applies_minimum(self):
        config = SimpleNamespace(
            retail_banks_commission_rate=0.25,
            retail_mobile_commission_rate=0.20,
            retail_agent_minimum_gross=500,
        )
        volume = SimpleNamespace(
            zanaco_volume=0,
            fnb_volume=0,
            other_banks_volume=0,
            airtel_volume=0,
            zoona_volume=0,
            kazang_volume=0,
            other_mobile_volume=0,
        )

        with mock.patch(
            "tigress_agents_commissions.utils.commission.get_payroll_config", return_value=config
        ):
            values = calculate_commission(volume)

        self.assertEqual(values["gross_pay"], 500)

    def test_calculate_commission_totals(self):
        config = SimpleNamespace(
            retail_banks_commission_rate=0.25,
            retail_mobile_commission_rate=0.20,
            retail_agent_minimum_gross=100,
        )
        volume = SimpleNamespace(
            zanaco_volume=2000,
            fnb_volume=0,
            other_banks_volume=0,
            airtel_volume=1000,
            zoona_volume=0,
            kazang_volume=0,
            other_mobile_volume=0,
        )

        with mock.patch(
            "tigress_agents_commissions.utils.commission.get_payroll_config", return_value=config
        ):
            values = calculate_commission(volume)

        self.assertAlmostEqual(values["total_bank_volume"], 2000)
        self.assertAlmostEqual(values["total_mobile_volume"], 1000)
        self.assertAlmostEqual(values["banks_commission"], 500)
        self.assertAlmostEqual(values["mobile_commission"], 200)
        self.assertAlmostEqual(values["total_commission"], 700)
        self.assertAlmostEqual(values["gross_pay"], 700)

    def test_calculate_super_commission(self):
        config = SimpleNamespace(
            super_agent_base_tier_1_min=0,
            super_agent_base_tier_1_max=10_000_000,
            super_agent_base_tier_1_amount=2_000,
            super_agent_base_tier_2_min=10_000_000,
            super_agent_base_tier_2_max=15_000_000,
            super_agent_base_tier_2_amount=2_500,
            super_agent_base_tier_3_min=15_000_000,
            super_agent_base_tier_3_amount=3_000,
            super_agent_minimum_gross=500,
            super_agent_grace_period_months=0,
            super_agent_performance_threshold=0.85,
        )
        performance = SimpleNamespace(
            actual_volume=8_000_000,
            target_volume=15_000_000,
        )

        values = calculate_super_commission(performance, config=config)

        self.assertAlmostEqual(values["base_amount"], 2000)
        self.assertAlmostEqual(
            values["performance_percentage"], (8_000_000 / 15_000_000) * 100
        )
        self.assertAlmostEqual(values["commission_amount"], (8_000_000 / 15_000_000) * 2000)
        self.assertAlmostEqual(values["gross_pay"], values["commission_amount"])

    def test_calculate_support_allowance_high(self):
        config = SimpleNamespace(
            support_agent_performance_threshold=0.85,
            support_agent_allowance_high=1500,
            support_agent_allowance_low=1000,
        )
        kpi = SimpleNamespace(kpi_performance_score=90)

        values = calculate_support_allowance(kpi, config=config, fixed_basic=4000)

        self.assertAlmostEqual(values["support_allowance"], 1500)
        self.assertAlmostEqual(values["gross_pay"], 5500)

    def test_calculate_support_allowance_low(self):
        config = SimpleNamespace(
            support_agent_performance_threshold=0.85,
            support_agent_allowance_high=1500,
            support_agent_allowance_low=1000,
        )
        kpi = SimpleNamespace(kpi_performance_score=75)

        values = calculate_support_allowance(kpi, config=config, fixed_basic=4000)

        self.assertAlmostEqual(values["support_allowance"], 1000)
        self.assertAlmostEqual(values["gross_pay"], 5000)

    def test_calculate_support_allowance_override_low(self):
        config = SimpleNamespace(
            support_agent_performance_threshold=0.85,
            support_agent_allowance_high=1500,
            support_agent_allowance_low=1000,
        )
        kpi = SimpleNamespace(kpi_performance_score=75)

        values = calculate_support_allowance(
            kpi,
            config=config,
            fixed_basic=4000,
            allowance_low_override=500,
        )

        self.assertAlmostEqual(values["support_allowance"], 500)
        self.assertAlmostEqual(values["gross_pay"], 4500)

    def test_super_grace_period_keeps_previous_base_within_window(self):
        config = SimpleNamespace(
            super_agent_base_tier_1_min=0,
            super_agent_base_tier_1_max=10_000_000,
            super_agent_base_tier_1_amount=2_000,
            super_agent_base_tier_2_min=10_000_000,
            super_agent_base_tier_2_max=15_000_000,
            super_agent_base_tier_2_amount=2_500,
            super_agent_base_tier_3_min=15_000_000,
            super_agent_base_tier_3_amount=3_000,
            super_agent_minimum_gross=500,
            super_agent_grace_period_months=3,
            super_agent_performance_threshold=0.85,
        )
        performance = SimpleNamespace(
            actual_volume=8_000_000,
            target_volume=20_000_000,
            employee="EMP-001",
            payroll_month="2025-02-01",
            name="PERF-002",
        )
        previous_records = [
            {
                "base_tier": "Tier 3",
                "base_amount": 3000,
                "grace_period_counter": 0,
                "actual_volume": 16_000_000,
                "month": "2025-01-01",
            }
        ]

        with mock.patch(
            "tigress_agents_commissions.utils.commission.frappe.db.sql",
            return_value=previous_records,
        ):
            values = calculate_super_commission(performance, config=config)

        self.assertAlmostEqual(values["base_amount"], 3000)
        self.assertEqual(values["base_tier"], "Tier 3")
        self.assertEqual(values["grace_period_counter"], 1)
        self.assertEqual(values["grace_period_status"], "Active")

    def test_super_grace_period_expires_after_consecutive_months(self):
        config = SimpleNamespace(
            super_agent_base_tier_1_min=0,
            super_agent_base_tier_1_max=10_000_000,
            super_agent_base_tier_1_amount=2_000,
            super_agent_base_tier_2_min=10_000_000,
            super_agent_base_tier_2_max=15_000_000,
            super_agent_base_tier_2_amount=2_500,
            super_agent_base_tier_3_min=15_000_000,
            super_agent_base_tier_3_amount=3_000,
            super_agent_minimum_gross=500,
            super_agent_grace_period_months=2,
            super_agent_performance_threshold=0.85,
        )
        performance = SimpleNamespace(
            actual_volume=8_000_000,
            target_volume=20_000_000,
            employee="EMP-002",
            payroll_month="2025-03-01",
            name="PERF-003",
        )
        previous_records = [
            {
                "base_tier": "Tier 3",
                "base_amount": 3000,
                "grace_period_counter": 2,
                "actual_volume": 16_000_000,
                "month": "2025-02-01",
            }
        ]

        with mock.patch(
            "tigress_agents_commissions.utils.commission.frappe.db.sql",
            return_value=previous_records,
        ):
            values = calculate_super_commission(performance, config=config)

        self.assertAlmostEqual(values["base_amount"], 2000)
        self.assertEqual(values["base_tier"], "Tier 1")
        self.assertEqual(values["grace_period_status"], "Expired")

    def test_super_plus_commission_below_threshold(self):
        config = SimpleNamespace(
            super_agent_plus_base_amount=2500,
            super_agent_plus_min_performance=0.6,
            super_agent_plus_max_performance=1.1,
        )
        performance = SimpleNamespace(
            actual_volume=50,
            target_volume=100,
        )

        values = calculate_super_plus_commission(performance, config=config)

        self.assertEqual(values["gross_pay"], 0)
        self.assertAlmostEqual(values["performance_percentage"], 50)

    def test_super_plus_commission_caps_performance(self):
        config = SimpleNamespace(
            super_agent_plus_base_amount=2500,
            super_agent_plus_min_performance=0.6,
            super_agent_plus_max_performance=1.1,
        )
        performance = SimpleNamespace(
            actual_volume=150,
            target_volume=100,
        )

        values = calculate_super_plus_commission(performance, config=config)

        self.assertAlmostEqual(values["gross_pay"], 2750)
