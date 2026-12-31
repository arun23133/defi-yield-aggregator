"""QA-audit regressions: reward APR, NaN validation, breakdown cap, CLI errors."""
import os
import unittest

from src.cli import main as cli_main
from src.il import impermanent_loss_pct, lp_vs_hold
from src.rebalance import drift_report, plan_rebalance
from src.risk import risk_breakdown, stress_test
from src.simulator import monte_carlo, simulate
from src.yield_aggregator import (Pool, allocate, apy_from_apr, load_pools,
                                  pool_summary, portfolio_expected_apy,
                                  rank_pools, risk_adjusted_apy)

DATA = os.path.join(os.path.dirname(__file__), "..", "data", "sample_pools.json")


class TestQaAudit(unittest.TestCase):
    def setUp(self):
        self.pools = load_pools(DATA)

    def test_reward_apr_counts_in_ranking_and_portfolio_apy(self):
        stable_lp = [p for p in self.pools if p.name == "Stable LP"][0]
        self.assertAlmostEqual(
            risk_adjusted_apy(stable_lp),
            apy_from_apr(9.2 + 3.1) * (1 - 15.2 / 200), places=6)
        summary = pool_summary(stable_lp)
        self.assertAlmostEqual(summary["total_apr_pct"], 12.3)
        self.assertAlmostEqual(summary["apy_pct"], round(apy_from_apr(12.3), 4))
        allocations = allocate(10_000, self.pools, max_risk=60)
        self.assertGreater(portfolio_expected_apy(allocations), 12)

    def test_nan_and_inf_rejected_everywhere(self):
        nan, inf = float("nan"), float("inf")
        bad_calls = [
            lambda: Pool("P", "X", "E", "USDC", nan, 1000),
            lambda: Pool("P", "X", "E", "USDC", 5, inf),
            lambda: Pool("P", "X", "E", "USDC", 5, 1000, audited="yes"),
            lambda: apy_from_apr(nan),
            lambda: allocate(nan, self.pools),
            lambda: rank_pools(self.pools, max_risk=101),
            lambda: impermanent_loss_pct(inf),
            lambda: lp_vs_hold(1000, nan),
            lambda: plan_rebalance({"a": 100}, {"a": nan}),
            lambda: drift_report({"a": -5, "b": 105}, {"a": 50, "b": 50}),
            lambda: simulate(1000, nan, 12),
            lambda: simulate(1000, 8, 12.5),
            lambda: monte_carlo(1000, 8, 4, paths=10 ** 9),
        ]
        for call in bad_calls:
            with self.assertRaises(ValueError):
                call()

    def test_risk_breakdown_components_sum_to_capped_total(self):
        riskiest = max(self.pools, key=lambda p: risk_breakdown(p)["total"])
        breakdown = risk_breakdown(riskiest)
        self.assertAlmostEqual(sum(breakdown["components"].values()),
                               breakdown["total"], delta=0.01)

    def test_sample_protocol_types_match_names(self):
        by_name = {p.name: p.protocol_type for p in self.pools}
        self.assertEqual(by_name["ETH Staking"], "staking")
        self.assertEqual(by_name["MATIC LP"], "lp")
        self.assertEqual(by_name["USDT Vault"], "vault")

    def test_cli_legacy_mode_errors_are_clean_exit_2(self):
        self.assertEqual(cli_main(["--capital", "-5"]), 2)
        self.assertEqual(cli_main(["--capital", "nan"]), 2)
        self.assertEqual(cli_main(["--data", "/nonexistent.json"]), 2)

    def test_stress_apy_uses_total_apr_on_stressed_capital(self):
        allocations = allocate(10_000, self.pools, max_risk=60)
        stressed = stress_test(allocations, 0, stablecoin_depeg_pct=50,
                               volatile_drop_pct=0)
        self.assertGreater(stressed["stressed_expected_apy_pct"], 0)


if __name__ == "__main__":
    unittest.main()
