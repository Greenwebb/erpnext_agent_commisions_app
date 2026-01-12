from frappe.tests.utils import FrappeTestCase
import frappe


class TestPayrollConfiguration(FrappeTestCase):
    """Test cases for Payroll Configuration doctype"""

    def setUp(self):
        """Set up test data"""
        # Create or get the existing Payroll Configuration
        if not frappe.db.exists("Payroll Configuration", "Payroll Configuration"):
            self.config = frappe.new_doc("Payroll Configuration")
            self.config.save()
        else:
            self.config = frappe.get_doc("Payroll Configuration", "Payroll Configuration")

    def tearDown(self):
        """Clean up after tests"""
        # Don't delete the single doc as it's needed for the system
        pass

    def test_payroll_configuration_creation(self):
        """Test that Payroll Configuration can be created"""
        self.assertIsNotNone(self.config)
        self.assertEqual(self.config.doctype, "Payroll Configuration")
        # Since it's a Single doctype, it should always exist
        self.assertTrue(frappe.db.exists("Payroll Configuration", "Payroll Configuration"))

    def test_commission_settings_fields_exist(self):
        """Test that commission settings fields exist"""
        self.config.reload()
        
        # Check that commission settings fields exist
        self.assertTrue(hasattr(self.config, 'retail_banks_commission_rate'))
        self.assertTrue(hasattr(self.config, 'retail_mobile_commission_rate'))
        self.assertTrue(hasattr(self.config, 'retail_agent_minimum_gross'))
        self.assertTrue(hasattr(self.config, 'super_agent_minimum_gross'))
        self.assertTrue(hasattr(self.config, 'super_agent_performance_threshold'))
        self.assertTrue(hasattr(self.config, 'super_agent_base_tier_1_min'))
        self.assertTrue(hasattr(self.config, 'super_agent_base_tier_1_max'))
        self.assertTrue(hasattr(self.config, 'super_agent_base_tier_1_amount'))
        self.assertTrue(hasattr(self.config, 'super_agent_base_tier_2_min'))
        self.assertTrue(hasattr(self.config, 'super_agent_base_tier_2_max'))
        self.assertTrue(hasattr(self.config, 'super_agent_base_tier_2_amount'))
        self.assertTrue(hasattr(self.config, 'super_agent_base_tier_3_min'))
        self.assertTrue(hasattr(self.config, 'super_agent_base_tier_3_amount'))
        self.assertTrue(hasattr(self.config, 'super_agent_grace_period_months'))
        self.assertTrue(hasattr(self.config, 'super_agent_plus_base_amount'))
        self.assertTrue(hasattr(self.config, 'super_agent_plus_min_performance'))
        self.assertTrue(hasattr(self.config, 'super_agent_plus_max_performance'))
        self.assertTrue(hasattr(self.config, 'support_agent_performance_threshold'))
        self.assertTrue(hasattr(self.config, 'support_agent_allowance_high'))
        self.assertTrue(hasattr(self.config, 'support_agent_allowance_low'))

    def test_default_values(self):
        """Test default values for various fields"""
        self.config.reload()
        
        # Check default values
        self.assertEqual(self.config.retail_banks_commission_rate, 0.25)
        self.assertEqual(self.config.retail_mobile_commission_rate, 0.20)
        self.assertEqual(self.config.retail_agent_minimum_gross, 500)
        self.assertEqual(self.config.super_agent_minimum_gross, 500)
        self.assertEqual(self.config.super_agent_performance_threshold, 0.85)
        self.assertEqual(self.config.super_agent_base_tier_1_min, 0)
        self.assertEqual(self.config.super_agent_base_tier_1_max, 10000000)
        self.assertEqual(self.config.super_agent_base_tier_1_amount, 2000)
        self.assertEqual(self.config.super_agent_base_tier_2_min, 10000000)
        self.assertEqual(self.config.super_agent_base_tier_2_max, 15000000)
        self.assertEqual(self.config.super_agent_base_tier_2_amount, 2500)
        self.assertEqual(self.config.super_agent_base_tier_3_min, 15000000)
        self.assertEqual(self.config.super_agent_base_tier_3_amount, 3000)
        self.assertEqual(self.config.super_agent_grace_period_months, 3)
        self.assertEqual(self.config.super_agent_plus_base_amount, 2500)
        self.assertEqual(self.config.super_agent_plus_min_performance, 0.6)
        self.assertEqual(self.config.super_agent_plus_max_performance, 1.1)
        self.assertEqual(self.config.support_agent_performance_threshold, 0.85)
        self.assertEqual(self.config.support_agent_allowance_high, 1500)
        self.assertEqual(self.config.support_agent_allowance_low, 1000)

    def test_update_payroll_configuration(self):
        """Test updating the Payroll Configuration with new values"""
        # Update some values
        self.config.retail_banks_commission_rate = 0.30
        self.config.retail_mobile_commission_rate = 0.25
        self.config.retail_agent_minimum_gross = 600
        self.config.super_agent_minimum_gross = 700
        self.config.super_agent_performance_threshold = 0.9
        self.config.super_agent_base_tier_1_min = 100
        self.config.super_agent_base_tier_1_max = 9000000
        self.config.super_agent_base_tier_1_amount = 2100
        self.config.super_agent_base_tier_2_min = 9000000
        self.config.super_agent_base_tier_2_max = 14000000
        self.config.super_agent_base_tier_2_amount = 2600
        self.config.super_agent_base_tier_3_min = 14000000
        self.config.super_agent_base_tier_3_amount = 3200
        self.config.super_agent_grace_period_months = 4
        self.config.super_agent_plus_base_amount = 2600
        self.config.super_agent_plus_min_performance = 0.65
        self.config.super_agent_plus_max_performance = 1.2
        self.config.support_agent_performance_threshold = 0.9
        self.config.support_agent_allowance_high = 2000
        self.config.support_agent_allowance_low = 1200
        
        # Save the configuration
        self.config.save()
        
        # Reload to get the updated values
        self.config.reload()
        
        # Verify the values were updated
        self.assertEqual(self.config.retail_banks_commission_rate, 0.30)
        self.assertEqual(self.config.retail_mobile_commission_rate, 0.25)
        self.assertEqual(self.config.retail_agent_minimum_gross, 600)
        self.assertEqual(self.config.super_agent_minimum_gross, 700)
        self.assertEqual(self.config.super_agent_performance_threshold, 0.9)
        self.assertEqual(self.config.super_agent_base_tier_1_min, 100)
        self.assertEqual(self.config.super_agent_base_tier_1_max, 9000000)
        self.assertEqual(self.config.super_agent_base_tier_1_amount, 2100)
        self.assertEqual(self.config.super_agent_base_tier_2_min, 9000000)
        self.assertEqual(self.config.super_agent_base_tier_2_max, 14000000)
        self.assertEqual(self.config.super_agent_base_tier_2_amount, 2600)
        self.assertEqual(self.config.super_agent_base_tier_3_min, 14000000)
        self.assertEqual(self.config.super_agent_base_tier_3_amount, 3200)
        self.assertEqual(self.config.super_agent_grace_period_months, 4)
        self.assertEqual(self.config.super_agent_plus_base_amount, 2600)
        self.assertEqual(self.config.super_agent_plus_min_performance, 0.65)
        self.assertEqual(self.config.super_agent_plus_max_performance, 1.2)
        self.assertEqual(self.config.support_agent_performance_threshold, 0.9)
        self.assertEqual(self.config.support_agent_allowance_high, 2000)
        self.assertEqual(self.config.support_agent_allowance_low, 1200)

    def test_field_types(self):
        """Test that fields have correct data types"""
        self.config.reload()
        
        # Check field types
        self.assertIsInstance(self.config.retail_banks_commission_rate, (int, float))
        self.assertIsInstance(self.config.retail_mobile_commission_rate, (int, float))
        self.assertIsInstance(self.config.retail_agent_minimum_gross, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_minimum_gross, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_performance_threshold, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_base_tier_1_min, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_base_tier_1_max, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_base_tier_1_amount, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_base_tier_2_min, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_base_tier_2_max, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_base_tier_2_amount, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_base_tier_3_min, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_base_tier_3_amount, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_grace_period_months, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_plus_base_amount, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_plus_min_performance, (int, float, type(None)))
        self.assertIsInstance(self.config.super_agent_plus_max_performance, (int, float, type(None)))
        self.assertIsInstance(self.config.support_agent_performance_threshold, (int, float, type(None)))
        self.assertIsInstance(self.config.support_agent_allowance_high, (int, float, type(None)))
        self.assertIsInstance(self.config.support_agent_allowance_low, (int, float, type(None)))
        
        # No link fields asserted for Payroll Configuration
