# DeFi Yield Aggregator

**Risk-aware DeFi yield comparison and portfolio planning for fintech/Web3 teams — true APY, transparent risk scoring, impermanent loss and rebalancing, with no black box.**

A dependency-free DeFi yield application: compare pools by true APY and
transparent risk score, allocate with diversification caps, estimate
impermanent loss, plan rebalances, stress-test and simulate portfolios —
via CLI, Python API, chart-data export and a demo dashboard.

> ⚠️ Sample data only — yields in `data/sample_pools.json` (12 illustrative
> pools across lending/staking/vault/LP/farm styles) are **not live**.
> DeFi yields are variable and principal can be lost. Not financial advice.
> No real funds, users or returns are claimed.

## Problem

Yield dashboards rank pools by headline APR, which hides compounding,
lockups, audit status, TVL depth and impermanent-loss risk — so the
"best" pool is often just the riskiest. This aggregator converts every
pool to true APY, scores risk from documented components, caps allocation
per pool, and models IL, drift/rebalancing and downside scenarios before
any capital moves.

## Features

- **Core engine (`src/yield_aggregator.py`)** — APR↔APY for any compounding,
  projected balance, risk score 0–100 (TVL, audit, lockup, volatility,
  stablecoin, IL risk — weights documented), risk-adjusted ranking,
  capped greedy allocation, portfolio APY/risk, pool filtering
  (chain/asset/type/stable/audited/lockup/TVL), best-by-group, Sharpe-like
  ratio, pool summaries, validated JSON loading. Pool model includes
  protocol type, IL-risk flag and incentive (reward) APR.
- **Risk (`src/risk.py`)** — per-component risk breakdown, diversification
  (HHI, effective positions, chain/protocol spread), stress tests
  (APR drop, stablecoin depeg, volatile-asset drop).
- **Impermanent loss (`src/il.py`)** — IL % for any price ratio, LP-vs-hold
  with fees/rewards, break-even fee APR, IL table.
- **Rebalancing (`src/rebalance.py`)** — drift report, trade plan
  (sells first, min-trade and drift-threshold skips, turnover, gas estimate).
- **Simulator (`src/simulator.py`)** — monthly compounding with
  contributions and APR decay, bear/base/bull/zero scenarios, seeded
  Monte Carlo (p10/p50/p90), chart-data / CSV / JSON export.
- **CLI (`src/cli.py`)** — legacy `--capital/--max-risk` mode plus
  `rank`, `allocate`, `simulate`, `il`, `rebalance`, `export`, `demo`.
- **Frontend (`frontend/`)** — static demo dashboard mirroring the ranking/
  allocation maths for all 12 sample pools (incl. IL-risk points and
  incentive reward APR) with a risk-adjusted APY chart (no wallet).
- **Total APR** — ranking, portfolio APY, stress tests and the CLI use
  base APR + incentive reward APR (`total_apr_pct`); APY compounds that
  total daily. Incentives can vanish first, so base/reward are also
  reported separately in `pool_summary`. 35 unit tests.

## Quickstart

```bash
git clone https://github.com/arun23133/defi-yield-aggregator.git
cd defi-yield-aggregator
python3 -m src.cli --capital 10000 --max-risk 60
python3 -m src.cli demo
python3 -m src.cli rank --stablecoin-only --audited-only
python3 -m src.cli il --price-ratio 2 --fee-apr 20
python3 -m src.cli simulate --principal 10000 --apr 8 --months 12
python3 -m src.cli rebalance
python3 -m src.cli export --format chart
python3 examples/example_portfolio.py
python3 -m unittest discover -s tests -v
open frontend/index.html   # macOS; on Linux/Windows use: python3 -m http.server -d frontend 8000
```

Requires Python 3.10+, no dependencies, no network. Use your own pools by
copying `data/sample_pools.json` (same fields) and passing `--data`.

## Architecture

```
data/sample_pools.json ─load_pools─▶ [Pool] ─rank/allocate─▶ portfolio
                                          ├─ risk.py: breakdown/diversification/stress
                                          ├─ il.py: LP vs hold
                                          ├─ rebalance.py: drift → trades
                                          └─ simulator.py: scenarios/Monte Carlo/export
CLI + frontend are thin presentation layers over the same maths.
```

No live data fetching by design — feed `Pool` objects from your own
API/subgraph layer and validate freshness there. Risk score is a
transparent heuristic, not a credit rating.

## Limitations (honest)

- **Sample data only** — the 12 pools in `data/sample_pools.json` are
  illustrative, not live yields; there is no live data fetching by design
  (feed `Pool` objects from your own API/subgraph and validate freshness).
- The risk score is a transparent heuristic with documented weights, not
  a credit rating or a safety guarantee; DeFi principal can be lost.
- IL model is the classic constant-product curve (no concentrated-
  liquidity range model yet); Monte Carlo uses seeded assumptions, not
  historical APY volatility.
- Not financial advice; no real funds, users or returns are claimed.

## Roadmap

- [ ] Optional live data adapters (DeFiLlama yields API) behind a flag
- [ ] Historical APY volatility instead of snapshot APR
- [ ] Concentrated-liquidity (range) IL model

## Contributing

Stdlib-only, tests for new maths, document risk-weight changes in README
and docstring together.

## License

MIT — see [LICENSE](LICENSE).
