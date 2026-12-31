"""Risk breakdown, diversification and stress tests (transparent heuristics)."""
from __future__ import annotations
from src.yield_aggregator import (Allocation, Pool, apy_from_apr, risk_score,
                                  total_apr_pct)

def risk_breakdown(pool: Pool) -> dict:
    tvl_points = 0 if pool.tvl_usd >= 100_000_000 else 10 if pool.tvl_usd >= 10_000_000 \
        else 20 if pool.tvl_usd >= 1_000_000 else 30
    parts = {"small_tvl": tvl_points, "unaudited": 0 if pool.audited else 25,
             "lockup": round(min(pool.lockup_days / 90, 1.0) * 15, 2),
             "volatility": round(min(pool.volatility_pct / 100, 1.0) * 20, 2),
             "non_stablecoin": 0 if pool.stablecoin else 10,
             "impermanent_loss_risk": 5 if getattr(pool, "il_risk", False) else 0}
    total = risk_score(pool)
    if sum(parts.values()) > total:  # components max at 105, score caps at 100
        parts["cap_adjustment"] = round(total - sum(parts.values()), 2)
    return {"pool": f"{pool.protocol} {pool.name}", "components": parts,
            "total": total,
            "note": "Heuristic weights, not a credit rating. Tune to your policy."}

def diversification(allocations: list[Allocation]) -> dict:
    if any(a.amount < 0 or a.amount != a.amount for a in allocations):
        raise ValueError("allocation amounts must be non-negative finite numbers")
    total = sum(a.amount for a in allocations)
    if total <= 0:
        return {"positions": 0, "hhi": 0.0, "effective_positions": 0.0,
                "chains": [], "protocols": [], "label": "empty"}
    weights = [a.amount / total for a in allocations]
    hhi = sum(w * w for w in weights)
    chains = {a.pool.chain for a in allocations}
    protocols = {a.pool.protocol for a in allocations}
    label = "concentrated" if hhi > 0.5 else "moderate" if hhi > 0.25 else "diversified"
    return {"positions": len(allocations), "hhi": round(hhi, 4),
            "effective_positions": round(1 / hhi, 2) if hhi else 0.0,
            "chains": sorted(chains), "protocols": sorted(protocols), "label": label}

def stress_test(allocations: list[Allocation], apr_drop_pct: float = 50.0,
                stablecoin_depeg_pct: float = 0.0, volatile_drop_pct: float = 0.0) -> dict:
    """What-if: APRs fall, stablecoins depeg, volatile assets drop."""
    for name, v in [("apr_drop_pct", apr_drop_pct), ("stablecoin_depeg_pct", stablecoin_depeg_pct),
                    ("volatile_drop_pct", volatile_drop_pct)]:
        if not 0 <= v <= 100: raise ValueError(f"{name} must be between 0 and 100")
    if any(a.amount < 0 or a.amount != a.amount for a in allocations):
        raise ValueError("allocation amounts must be non-negative finite numbers")
    total = sum(a.amount for a in allocations)
    if total <= 0: raise ValueError("allocations cannot be empty")
    stressed_value, stressed_apy_weighted = 0.0, 0.0
    for a in allocations:
        haircut = stablecoin_depeg_pct if a.pool.stablecoin else volatile_drop_pct
        value = a.amount * (1 - haircut / 100)
        stressed_value += value
        # Stressed APY is earned on the stressed (post-haircut) capital.
        stressed_apy_weighted += apy_from_apr(
            total_apr_pct(a.pool) * (1 - apr_drop_pct / 100)) * value
    return {"starting_value": round(total, 2), "stressed_value": round(stressed_value, 2),
            "loss_pct": round((1 - stressed_value / total) * 100, 4),
            "stressed_expected_apy_pct": round(stressed_apy_weighted / stressed_value, 4) if stressed_value else 0.0,
            "assumptions": {"apr_drop_pct": apr_drop_pct,
                            "stablecoin_depeg_pct": stablecoin_depeg_pct,
                            "volatile_drop_pct": volatile_drop_pct}}
