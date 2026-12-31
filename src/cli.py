"""CLI for defi-yield-aggregator.

Backward compatible:  python3 -m src.cli --capital 10000 --max-risk 60
Subcommands: rank | allocate | simulate | il | rebalance | export | demo
Sample data only - yields are illustrative, not live. Not financial advice.
"""
from __future__ import annotations
import argparse, json, logging, os, sys
from src.il import il_table, lp_vs_hold
from src.rebalance import drift_report, plan_rebalance
from src.risk import diversification, risk_breakdown, stress_test
from src.simulator import chart_data, monte_carlo, scenario_table, simulate, to_csv, to_json
from src.yield_aggregator import (allocate, apy_from_apr, best_by, filter_pools,
    load_pools, pool_summary, portfolio_expected_apy, portfolio_risk_score,
    rank_pools, risk_adjusted_apy, risk_label, risk_score, total_apr_pct)

DEFAULT_DATA = os.path.join(os.path.dirname(__file__), "..", "data", "sample_pools.json")
DISCLAIMER = "Sample data only - yields are illustrative, not live. Not financial advice.\n"

def _print_ranking(pools, max_risk):
    print(f"{'Pool':<30} {'Asset':<7} {'TotAPR%':>7} {'APY%':>7} {'Risk':>6} {'Label':<10} {'Adj APY%':>9}")
    print("(TotAPR = base APR + incentive reward APR; APY compounds TotAPR daily)")
    print("-" * 86)
    for pool in rank_pools(pools, max_risk=max_risk):
        score = risk_score(pool)
        print(f"{pool.protocol + ' ' + pool.name:<30} {pool.asset:<7} "
              f"{total_apr_pct(pool):>7.2f} {apy_from_apr(total_apr_pct(pool)):>7.2f} "
              f"{score:>6.1f} {risk_label(score):<10} {risk_adjusted_apy(pool):>9.2f}")

def _print_allocation(capital, pools, max_risk, max_per_pool_pct):
    allocations = allocate(capital, pools, max_risk=max_risk, max_per_pool_pct=max_per_pool_pct)
    print(f"\nSuggested allocation of {capital:,.2f} "
          f"(max {max_per_pool_pct:.0f}% per pool, risk <= {max_risk:.0f}):")
    for a in allocations:
        print(f"  {a.pool.protocol} {a.pool.name:<24} {a.amount:>10,.2f}  ({a.weight_pct:.1f}%)")
    placed = sum(a.amount for a in allocations)
    if placed < capital:
        print(f"  Unallocated (caps reached): {capital - placed:,.2f}")
    print(f"  Expected APY: {portfolio_expected_apy(allocations):.2f}%   "
          f"Weighted risk: {portfolio_risk_score(allocations):.1f} "
          f"({risk_label(portfolio_risk_score(allocations))})")
    print("  Diversification:", diversification(allocations))
    print("  Stress (APR -50%, volatile -30%, depeg -2%):",
          stress_test(allocations, 50, stablecoin_depeg_pct=2, volatile_drop_pct=30))
    return allocations

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Legacy mode: no subcommand -> rank + allocate (original CLI contract).
    if not argv or argv[0].startswith("-"):
        parser = argparse.ArgumentParser(description="Compare DeFi yields (sample data).")
        parser.add_argument("--data", default=DEFAULT_DATA)
        parser.add_argument("--capital", type=float, default=10_000)
        parser.add_argument("--max-risk", type=float, default=60)
        parser.add_argument("--max-per-pool-pct", type=float, default=40)
        args = parser.parse_args(argv)
        try:
            print(DISCLAIMER)
            pools = load_pools(args.data)
            _print_ranking(pools, args.max_risk)
            _print_allocation(args.capital, pools, args.max_risk,
                              args.max_per_pool_pct)
        except (ValueError, FileNotFoundError, KeyError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        return 0

    parser = argparse.ArgumentParser(description="DeFi yield aggregator (sample data).")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rank"); r.add_argument("--data", default=DEFAULT_DATA)
    r.add_argument("--max-risk", type=float, default=100); r.add_argument("--chain")
    r.add_argument("--stablecoin-only", action="store_true"); r.add_argument("--audited-only", action="store_true")
    a = sub.add_parser("allocate"); a.add_argument("--data", default=DEFAULT_DATA)
    a.add_argument("--capital", type=float, default=10_000); a.add_argument("--max-risk", type=float, default=60)
    a.add_argument("--max-per-pool-pct", type=float, default=40)
    s = sub.add_parser("simulate"); s.add_argument("--principal", type=float, default=10_000)
    s.add_argument("--apr", type=float, default=8.0); s.add_argument("--months", type=int, default=12)
    s.add_argument("--monthly", type=float, default=0.0)
    il = sub.add_parser("il"); il.add_argument("--price-ratio", type=float, default=2.0)
    il.add_argument("--value", type=float, default=10_000); il.add_argument("--fee-apr", type=float, default=20.0)
    sub.add_parser("rebalance")
    e = sub.add_parser("export"); e.add_argument("--format", choices=["json", "csv", "chart"], default="chart")
    e.add_argument("--principal", type=float, default=10_000); e.add_argument("--apr", type=float, default=8.0)
    e.add_argument("--months", type=int, default=12); e.add_argument("--data", default=DEFAULT_DATA)
    d = sub.add_parser("demo"); d.add_argument("--data", default=DEFAULT_DATA)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)
    try:
        print(DISCLAIMER)
        if args.cmd == "rank":
            pools = filter_pools(load_pools(args.data), chain=args.chain,
                                 stablecoin_only=args.stablecoin_only, audited_only=args.audited_only)
            _print_ranking(pools, args.max_risk)
            print("\nBest by chain:", {k: f"{v.protocol} {v.name}" for k, v in best_by(pools, "chain").items()})
        elif args.cmd == "allocate":
            _print_allocation(args.capital, load_pools(args.data), args.max_risk, args.max_per_pool_pct)
        elif args.cmd == "simulate":
            print(json.dumps(scenario_table(args.principal, args.apr, args.months, args.monthly), indent=2))
            print(json.dumps(monte_carlo(args.principal, args.apr, args.apr / 2, args.months), indent=2))
        elif args.cmd == "il":
            print(json.dumps(lp_vs_hold(args.value, args.price_ratio, fee_apr_pct=args.fee_apr), indent=2))
            for row in il_table():
                print(row)
        elif args.cmd == "rebalance":
            current = {"Demo USDC lending": 7000, "Demo ETH staking": 2000, "Demo LP": 1000}
            target = {"Demo USDC lending": 40, "Demo ETH staking": 40, "Demo LP": 20}
            print("Drift:", drift_report(current, target))
            print(json.dumps(plan_rebalance(current, target, min_trade=100, gas_cost_per_trade=5), indent=2))
        elif args.cmd == "export":
            rows = simulate(args.principal, args.apr, args.months)
            if args.format == "csv":
                print(to_csv(rows), end="")
            elif args.format == "chart":
                print(to_json(chart_data(rows)))
            else:
                print(to_json({"pools": [pool_summary(p) for p in load_pools(args.data)],
                               "simulation": rows}))
        else:  # demo
            pools = load_pools(args.data)
            _print_ranking(pools, 60)
            allocations = _print_allocation(10_000, pools, 60, 40)
            if allocations:
                print("\nRisk breakdown (top allocation):", risk_breakdown(allocations[0].pool))
            print("\nSimulation scenarios:", json.dumps(scenario_table(10_000, 8.0), indent=2))
    except (ValueError, FileNotFoundError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
