"""Rebalancing planner: current vs target weights, trades, gas awareness."""
from __future__ import annotations

import math


def _validate(current, target_weights_pct):
    if not isinstance(current, dict) or not isinstance(target_weights_pct, dict):
        raise ValueError("current and target_weights_pct must be objects")
    for label, mapping in (("current", current), ("target", target_weights_pct)):
        for pool, value in mapping.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not math.isfinite(value) or value < 0:
                raise ValueError(f"{label}[{pool!r}] must be a non-negative finite number")
    total_target = sum(target_weights_pct.values())
    if abs(total_target - 100.0) > 1e-6:
        raise ValueError(f"target weights sum to {total_target}%, must sum to 100%")
    if sum(current.values()) <= 0:
        raise ValueError("current portfolio value must be positive")

def plan_rebalance(current: dict, target_weights_pct: dict, min_trade: float = 0.0,
                   gas_cost_per_trade: float = 0.0, drift_threshold_pct: float = 0.0) -> dict:
    """current: {pool: amount}; target_weights_pct: {pool: pct summing to 100}.
    Returns buy/sell trades; trades below min_trade or within drift
    threshold are skipped and reported."""
    if not current and not target_weights_pct: raise ValueError("nothing to rebalance")
    for name, value in (("min_trade", min_trade),
                        ("gas_cost_per_trade", gas_cost_per_trade),
                        ("drift_threshold_pct", drift_threshold_pct)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be a non-negative finite number")
    _validate(current, target_weights_pct)
    capital = sum(current.values())
    trades, skipped = [], []
    for pool in sorted(set(current) | set(target_weights_pct)):
        current_amount = current.get(pool, 0.0)
        target_amount = capital * target_weights_pct.get(pool, 0.0) / 100
        delta = target_amount - current_amount
        drift_pct = abs(delta) / capital * 100
        if abs(delta) < 1e-9:
            continue
        if abs(delta) < min_trade or drift_pct < drift_threshold_pct:
            skipped.append({"pool": pool, "delta": round(delta, 2),
                            "reason": "below min_trade" if abs(delta) < min_trade else "within drift threshold"})
            continue
        trades.append({"pool": pool, "action": "buy" if delta > 0 else "sell",
                       "amount": round(abs(delta), 2),
                       "from_amount": round(current_amount, 2),
                       "to_amount": round(target_amount, 2),
                       "drift_pct": round(drift_pct, 4)})
    # Sells first so buys are funded.
    trades.sort(key=lambda t: (t["action"] != "sell", -t["amount"]))
    total_traded = sum(t["amount"] for t in trades)
    return {"capital": round(capital, 2), "trades": trades, "skipped": skipped,
            "trade_count": len(trades), "total_traded": round(total_traded, 2),
            "turnover_pct": round(total_traded / capital * 100, 4),
            "estimated_gas_cost": round(len(trades) * gas_cost_per_trade, 2),
            "note": "Planner only - check lockups, slippage and pool liquidity before trading."}

def drift_report(current: dict, target_weights_pct: dict) -> list[dict]:
    _validate(current, target_weights_pct)
    capital = sum(current.values())
    rows = []
    for pool in sorted(set(current) | set(target_weights_pct)):
        actual = current.get(pool, 0.0) / capital * 100
        target = target_weights_pct.get(pool, 0.0)
        rows.append({"pool": pool, "actual_pct": round(actual, 2),
                     "target_pct": target, "drift_pct": round(actual - target, 2)})
    return sorted(rows, key=lambda r: -abs(r["drift_pct"]))
