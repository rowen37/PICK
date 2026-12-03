import unittest
from dataclasses import replace
from pick.costs_final import Network,Parameters
from pick.platform_benefits import PlatformScenario,evaluate_platform,provider_bridge
class PlatformBenefitsTests(unittest.TestCase):
    def test_zero_retention_without_growth(self):
        r=evaluate_platform(.025,18,18,PlatformScenario(alpha=0))
        self.assertEqual(r['net_incremental_benefit_total'],0)
    def test_retained_saving_and_new_margin_counted_once(self):
        s=PlatformScenario(alpha=.5,new_orders_per_day=50,net_margin_per_new_order=.5,transition_cost_total=10000)
        r=evaluate_platform(.025,18,18,s)
        self.assertEqual(r['new_order_contribution_per_day'],25)
        self.assertEqual(r['net_incremental_benefit_total'],(12.5+25)*365-10000)
    def test_site_count_cost_and_transition_are_separate(self):
        s=PlatformScenario(site_fixed_per_day=10,transition_cost_total=100)
        same=evaluate_platform(0,18,18,s);more=evaluate_platform(0,18,19,s)
        self.assertEqual(same['net_incremental_benefit_total'],-100)
        self.assertEqual(more['net_incremental_benefit_total'],-3750)
    def test_loss_break_even_and_payback(self):
        s=PlatformScenario(alpha=0,new_orders_per_day=0,net_margin_per_new_order=.5,incremental_central_fixed_per_day=20,transition_cost_total=3650)
        r=evaluate_platform(0,18,18,s)
        self.assertEqual(r['break_even_new_orders_per_day'],60)
        self.assertIsNone(r['payback_days']);self.assertIsNone(r['max_affordable_transition_cost'])
        rr=evaluate_platform(0,18,18,replace(s,new_orders_per_day=60))
        self.assertAlmostEqual(rr['net_incremental_benefit_total'],0)
        self.assertAlmostEqual(rr['payback_days'],365)
    def test_no_growth_margin_cannot_close_deficit(self):
        r=evaluate_platform(0,18,18,PlatformScenario(transition_cost_total=100))
        self.assertIsNone(r['break_even_new_orders_per_day'])
    def test_bridge_excludes_resident_time_and_inherited_fixed(self):
        a=Network('a','a',18,.8,14);b=Network('b','b',18,.9,8)
        r=provider_bridge(a,b)
        # Independent: 10 extra pickup parcels x ($0.949-$0.23725-$0.50).
        self.assertAlmostEqual(r['provider_saving_per_100'],2.1175)
        changed=provider_bridge(a,b,Parameters(value_time=100,fixed_daily=999))
        self.assertAlmostEqual(changed['provider_saving_per_100'],2.1175)
    def test_negative_savings_remain_negative(self):
        r=evaluate_platform(-.02,18,18,PlatformScenario(alpha=.5))
        self.assertEqual(r['net_incremental_benefit_total'],-3650)
if __name__=='__main__':unittest.main()
