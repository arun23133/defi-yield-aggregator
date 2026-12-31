import unittest
from src.cli import main as cli_main
from src.il import break_even_fee_apr_pct, il_table, impermanent_loss_pct, lp_vs_hold
from src.rebalance import drift_report, plan_rebalance
from src.risk import diversification, risk_breakdown, stress_test
from src.simulator import chart_data, monte_carlo, scenario_table, simulate, to_csv
from src.yield_aggregator import Pool, allocate, load_pools
import os

class TestIL(unittest.TestCase):
    def test_known_values(self):
        self.assertAlmostEqual(impermanent_loss_pct(1.0), 0.0)
        self.assertAlmostEqual(impermanent_loss_pct(2.0), -5.719, places=2)
        self.assertAlmostEqual(impermanent_loss_pct(0.5), impermanent_loss_pct(2.0))
        with self.assertRaises(ValueError): impermanent_loss_pct(0)
    def test_lp_vs_hold_fees_can_win(self):
        no_fees = lp_vs_hold(10_000, 2.0, fee_apr_pct=0)
        self.assertFalse(no_fees["lp_wins"])
        with_fees = lp_vs_hold(10_000, 2.0, fee_apr_pct=50)
        self.assertTrue(with_fees["lp_wins"])
    def test_break_even_and_table(self):
        be = break_even_fee_apr_pct(2.0)
        result = lp_vs_hold(10_000, 2.0, fee_apr_pct=be)
        self.assertAlmostEqual(result["lp_minus_hold"], 0, delta=1)
        self.assertEqual(len(il_table()), 8)

class TestRebalance(unittest.TestCase):
    def test_plan_sells_first_and_conserves(self):
        plan = plan_rebalance({"a": 7000, "b": 3000}, {"a": 40, "b": 60},
                              min_trade=100, gas_cost_per_trade=5)
        self.assertEqual(plan["trades"][0]["action"], "sell")
        buys = sum(t["amount"] for t in plan["trades"] if t["action"] == "buy")
        sells = sum(t["amount"] for t in plan["trades"] if t["action"] == "sell")
        self.assertAlmostEqual(buys, sells)
        self.assertEqual(plan["estimated_gas_cost"], 10)
    def test_min_trade_skip_and_validation(self):
        plan = plan_rebalance({"a": 5050, "b": 4950}, {"a": 50, "b": 50}, min_trade=100)
        self.assertEqual(plan["trade_count"], 0); self.assertEqual(len(plan["skipped"]), 2)
        with self.assertRaises(ValueError): plan_rebalance({"a": 1}, {"a": 50})
    def test_drift(self):
        rows = drift_report({"a": 7000, "b": 3000}, {"a": 50, "b": 50})
        self.assertEqual(rows[0]["pool"], "a"); self.assertAlmostEqual(rows[0]["drift_pct"], 20)

class TestSimulator(unittest.TestCase):
    def test_simulate_contributions_and_decay(self):
        rows = simulate(1000, 12, 12, monthly_contribution=100)
        self.assertEqual(len(rows), 13)
        self.assertAlmostEqual(rows[-1]["contributed"], 2200)
        self.assertGreater(rows[-1]["balance"], 2200)
        decayed = simulate(1000, 12, 12, apr_decay_pct_per_month=50)
        self.assertLess(decayed[-1]["balance"], simulate(1000, 12, 12)[-1]["balance"])
    def test_scenarios_and_monte_carlo_seeded(self):
        table = scenario_table(10_000, 8)
        self.assertGreater(table["bull (APR x1.5)"]["final_balance"],
                           table["bear (APR halves)"]["final_balance"])
        mc1 = monte_carlo(10_000, 8, 4, paths=200, seed=7)
        mc2 = monte_carlo(10_000, 8, 4, paths=200, seed=7)
        self.assertEqual(mc1, mc2)
        self.assertLessEqual(mc1["p10"], mc1["p50_median"]); self.assertLessEqual(mc1["p50_median"], mc1["p90"])
    def test_exports(self):
        rows = simulate(1000, 8, 3)
        self.assertTrue(to_csv(rows).startswith("month,"))
        chart = chart_data(rows); self.assertEqual(len(chart["labels"]), 4)

class TestRiskExtras(unittest.TestCase):
    def setUp(self):
        data = os.path.join(os.path.dirname(__file__), "..", "data", "sample_pools.json")
        self.allocations = allocate(10_000, load_pools(data), max_risk=60)
    def test_breakdown_sums(self):
        pool = self.allocations[0].pool
        breakdown = risk_breakdown(pool)
        self.assertAlmostEqual(sum(breakdown["components"].values()), breakdown["total"], delta=0.01)
    def test_diversification_and_stress(self):
        div = diversification(self.allocations)
        self.assertGreater(div["effective_positions"], 1)
        stressed = stress_test(self.allocations, 50, stablecoin_depeg_pct=2, volatile_drop_pct=30)
        self.assertLess(stressed["stressed_value"], stressed["starting_value"])
        with self.assertRaises(ValueError): stress_test(self.allocations, 101)
    def test_cli_modes(self):
        self.assertEqual(cli_main(["--capital", "10000", "--max-risk", "60"]), 0)
        self.assertEqual(cli_main(["demo"]), 0)
        self.assertEqual(cli_main(["il"]), 0)
        self.assertEqual(cli_main(["simulate"]), 0)
        self.assertEqual(cli_main(["rebalance"]), 0)
        self.assertEqual(cli_main(["export", "--format", "csv"]), 0)
        self.assertEqual(cli_main(["rank", "--stablecoin-only"]), 0)

if __name__ == "__main__":
    unittest.main()
