"""Demo portfolio. Run: python3 examples/example_portfolio.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from src.il import lp_vs_hold  # noqa: E402
from src.risk import diversification, stress_test  # noqa: E402
from src.simulator import monte_carlo, scenario_table  # noqa: E402
from src.yield_aggregator import allocate, load_pools, portfolio_expected_apy  # noqa: E402

if __name__ == "__main__":
    print("SAMPLE DATA - illustrative yields, not live. Not financial advice.\n")
    pools = load_pools(os.path.join(os.path.dirname(__file__), "..", "data", "sample_pools.json"))
    allocations = allocate(10_000, pools, max_risk=60)
    for a in allocations:
        print(f"{a.pool.protocol} {a.pool.name}: {a.amount:,.2f} ({a.weight_pct:.1f}%)")
    print("Expected APY:", round(portfolio_expected_apy(allocations), 2), "%")
    print("Diversification:", diversification(allocations))
    print("Stress:", stress_test(allocations, 50, stablecoin_depeg_pct=2, volatile_drop_pct=30))
    print("LP vs hold (2x price, 20% fee APR):", lp_vs_hold(10_000, 2.0, fee_apr_pct=20))
    print("Scenarios:", scenario_table(10_000, 8.0))
    print("Monte Carlo:", monte_carlo(10_000, 8.0, 4.0, paths=500))
