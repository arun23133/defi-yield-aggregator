"""Portfolio simulator: deterministic scenarios + seeded Monte Carlo.

Illustrative modelling only - DeFi yields vary and principal can be lost.
"""
from __future__ import annotations
import csv, io, json, math, random, statistics

def _finite(value, name, minimum=0.0):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number")
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number") from None
    if not math.isfinite(result) or result < minimum:
        raise ValueError(f"{name} must be finite and at least {minimum}")
    return result


def _months(value):
    if isinstance(value, bool) or not isinstance(value, int) \
            or not 0 <= value <= 1200:
        raise ValueError("months must be an integer between 0 and 1200")
    return value


def simulate(principal: float, apr_pct: float, months: int, monthly_contribution: float = 0.0,
             apr_decay_pct_per_month: float = 0.0) -> list[dict]:
    principal = _finite(principal, "principal")
    apr_pct = _finite(apr_pct, "apr_pct")
    months = _months(months)
    monthly_contribution = _finite(monthly_contribution, "monthly_contribution")
    apr_decay_pct_per_month = _finite(
        apr_decay_pct_per_month, "apr_decay_pct_per_month")
    if apr_decay_pct_per_month > 100:
        raise ValueError("apr_decay_pct_per_month cannot exceed 100")
    rows, balance, apr = [], float(principal), float(apr_pct)
    contributed = float(principal)
    for m in range(months + 1):
        rows.append({"month": m, "balance": round(balance, 2),
                     "contributed": round(contributed, 2),
                     "earnings": round(balance - contributed, 2), "apr_pct": round(apr, 4)})
        balance = balance * (1 + apr / 100 / 12) + monthly_contribution
        contributed += monthly_contribution
        apr = max(apr * (1 - apr_decay_pct_per_month / 100), 0.0)
    return rows

def scenario_table(principal, base_apr_pct, months=12, monthly_contribution=0.0):
    scenarios = {"bear (APR halves)": base_apr_pct / 2, "base": base_apr_pct,
                 "bull (APR x1.5)": base_apr_pct * 1.5, "zero yield": 0.0}
    out = {}
    for name, apr in scenarios.items():
        rows = simulate(principal, apr, months, monthly_contribution)
        out[name] = {"apr_pct": round(apr, 4), "final_balance": rows[-1]["balance"],
                     "earnings": rows[-1]["earnings"]}
    return out

def monte_carlo(principal, mean_apr_pct, apr_volatility_pct, months=12, paths=500, seed=42):
    """Seeded (reproducible) Monte Carlo with monthly APR shocks, floored at 0."""
    principal = _finite(principal, "principal")
    mean_apr_pct = _finite(mean_apr_pct, "mean_apr_pct")
    apr_volatility_pct = _finite(apr_volatility_pct, "apr_volatility_pct")
    months = _months(months)
    if principal <= 0 or months <= 0:
        raise ValueError("principal/months must be positive")
    if isinstance(paths, bool) or not isinstance(paths, int) \
            or not 1 <= paths <= 100_000:
        raise ValueError("paths must be an integer between 1 and 100000")
    rng = random.Random(seed)
    finals = []
    for _ in range(paths):
        balance = float(principal)
        for _m in range(months):
            apr = max(rng.gauss(mean_apr_pct, apr_volatility_pct), 0.0)
            balance *= (1 + apr / 100 / 12)
        finals.append(balance)
    finals.sort()
    def pct(q): return round(finals[min(int(q * len(finals)), len(finals) - 1)], 2)
    return {"paths": paths, "months": months, "seed": seed,
            "p10": pct(0.10), "p50_median": pct(0.50), "p90": pct(0.90),
            "mean": round(statistics.mean(finals), 2),
            "worst": round(finals[0], 2), "best": round(finals[-1], 2),
            "note": "Illustrative simulation, not a forecast."}

def chart_data(rows: list[dict]) -> dict:
    """Chart-ready series (labels + datasets) for frontend/export."""
    return {"labels": [r["month"] for r in rows],
            "datasets": [{"label": "Balance", "data": [r["balance"] for r in rows]},
                         {"label": "Contributed", "data": [r["contributed"] for r in rows]}]}

def to_csv(rows: list[dict]) -> str:
    if not rows or not all(isinstance(r, dict) for r in rows):
        raise ValueError("rows must be a non-empty list of objects")
    buf = io.StringIO(); writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader(); writer.writerows(rows); return buf.getvalue()

def to_json(data) -> str:
    return json.dumps(data, indent=2, default=str)
