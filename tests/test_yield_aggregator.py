import os
import unittest

from src.yield_aggregator import (
    Pool, best_by, filter_pools, pool_summary, sharpe_like, total_apr_pct,
    allocate,
    apy_from_apr,
    apr_from_apy,
    load_pools,
    portfolio_expected_apy,
    projected_balance,
    rank_pools,
    risk_adjusted_apy,
    risk_label,
    risk_score,
)

SAFE = Pool("USDC Lending", "Aave-style", "Ethereum", "USDC", 5.2,
            850_000_000, audited=True, volatility_pct=1, stablecoin=True)
RISKY = Pool("APE Farm", "UnauditedFarm", "BSC", "APE", 180.0,
             300_000, audited=False, lockup_days=90, volatility_pct=150)


class TestApyMaths(unittest.TestCase):
    def test_daily_compounding_beats_apr(self):
        self.assertGreater(apy_from_apr(10), 10)
        self.assertAlmostEqual(apy_from_apr(10), 10.5156, places=3)

    def test_no_compounding_equals_apr(self):
        self.assertAlmostEqual(apy_from_apr(10, compounds_per_year=1), 10.0)

    def test_apr_apy_roundtrip(self):
        self.assertAlmostEqual(apr_from_apy(apy_from_apr(7.5)), 7.5, places=9)

    def test_projected_balance(self):
        self.assertAlmostEqual(projected_balance(1000, 10, 365), 1105.16, places=1)
        self.assertAlmostEqual(projected_balance(1000, 10, 0), 1000)


class TestRiskScoring(unittest.TestCase):
    def test_safe_pool_scores_low(self):
        self.assertLess(risk_score(SAFE), 25)
        self.assertEqual(risk_label(risk_score(SAFE)), "low")

    def test_risky_pool_scores_very_high(self):
        self.assertGreater(risk_score(RISKY), 75)
        self.assertEqual(risk_label(risk_score(RISKY)), "very high")

    def test_unaudited_and_lockup_add_risk(self):
        base = Pool("P", "X", "Ethereum", "USDC", 5, 50_000_000,
                    audited=True, stablecoin=True)
        worse = Pool("P", "X", "Ethereum", "USDC", 5, 50_000_000,
                     audited=False, lockup_days=90, stablecoin=True)
        self.assertGreater(risk_score(worse), risk_score(base))


class TestRankingAndAllocation(unittest.TestCase):
    def setUp(self):
        data = os.path.join(os.path.dirname(__file__), "..", "data", "sample_pools.json")
        self.pools = load_pools(data)

    def test_sample_data_loads(self):
        self.assertEqual(len(self.pools), 12)  # expanded sample set

    def test_max_risk_filters_out_unaudited_farm(self):
        ranked = rank_pools(self.pools, max_risk=60)
        self.assertNotIn("UnauditedFarm", [p.protocol for p in ranked])

    def test_ranking_is_by_risk_adjusted_apy(self):
        ranked = rank_pools(self.pools)
        adjusted = [risk_adjusted_apy(p) for p in ranked]
        self.assertEqual(adjusted, sorted(adjusted, reverse=True))

    def test_allocation_respects_caps_and_capital(self):
        allocations = allocate(10_000, self.pools, max_risk=60, max_per_pool_pct=40)
        self.assertTrue(allocations)
        for a in allocations:
            self.assertLessEqual(a.amount, 4_000 + 1e-9)
        self.assertAlmostEqual(sum(a.amount for a in allocations), 10_000)

    def test_portfolio_apy_between_min_and_max(self):
        allocations = allocate(10_000, self.pools, max_risk=60)
        apys = [apy_from_apr(a.pool.apr_pct) for a in allocations]
        self.assertGreaterEqual(portfolio_expected_apy(allocations), min(apys))
        self.assertLessEqual(portfolio_expected_apy(allocations), max(apys))

    def test_invalid_pool_rejected(self):
        with self.assertRaises(ValueError):
            Pool("Bad", "X", "Ethereum", "USDC", -1, 1000)


if __name__ == "__main__":
    unittest.main()


class TestFilteringAndAnalytics(unittest.TestCase):
    def setUp(self):
        data = os.path.join(os.path.dirname(__file__), "..", "data", "sample_pools.json")
        self.pools = load_pools(data)
    def test_filters(self):
        self.assertTrue(all(p.stablecoin for p in filter_pools(self.pools, stablecoin_only=True)))
        self.assertTrue(all(p.audited for p in filter_pools(self.pools, audited_only=True)))
        self.assertTrue(all(p.chain == "Ethereum" for p in filter_pools(self.pools, chain="ethereum")))
        self.assertTrue(all(p.lockup_days <= 7 for p in filter_pools(self.pools, max_lockup_days=7)))
    def test_best_by_and_summary(self):
        best = best_by(self.pools, "chain", max_risk=60)
        self.assertIn("Ethereum", best)
        summary = pool_summary(self.pools[0])
        self.assertIn("risk_adjusted_apy_pct", summary)
        with self.assertRaises(ValueError): best_by(self.pools, "nope")
    def test_total_apr_and_sharpe(self):
        lp = [p for p in self.pools if p.reward_apr_pct > 0][0]
        self.assertAlmostEqual(total_apr_pct(lp), lp.apr_pct + lp.reward_apr_pct)
        self.assertGreater(sharpe_like(SAFE), sharpe_like(RISKY))
    def test_il_risk_adds_points(self):
        base = Pool("P", "X", "Ethereum", "ETH", 5, 50_000_000, audited=True)
        lp = Pool("P", "X", "Ethereum", "ETH", 5, 50_000_000, audited=True, il_risk=True)
        self.assertAlmostEqual(risk_score(lp) - risk_score(base), 5.0)
