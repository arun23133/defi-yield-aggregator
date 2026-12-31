"""Impermanent-loss (IL) calculator for constant-product LP positions."""
from __future__ import annotations
import math

def _finite(value, name, minimum=None, exclusive_minimum=False):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number")
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number") from None
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and (result <= minimum if exclusive_minimum
                                 else result < minimum):
        raise ValueError(f"{name} is out of range")
    return result


def impermanent_loss_pct(price_ratio: float) -> float:
    """IL % vs holding, for a 50/50 constant-product pool.
    price_ratio = new price / entry price of one asset vs the other.
    Returns a negative (or zero) percentage."""
    price_ratio = _finite(price_ratio, "price_ratio", 0, exclusive_minimum=True)
    return (2 * math.sqrt(price_ratio) / (1 + price_ratio) - 1) * 100

def lp_vs_hold(initial_value: float, price_ratio: float, fee_apr_pct: float = 0.0,
               days: float = 365, reward_apr_pct: float = 0.0) -> dict:
    """Compare LP position (incl. fees/rewards) vs simply holding 50/50."""
    initial_value = _finite(initial_value, "initial_value", 0, exclusive_minimum=True)
    days = _finite(days, "days", 0)
    fee_apr_pct = _finite(fee_apr_pct, "fee_apr_pct", 0)
    reward_apr_pct = _finite(reward_apr_pct, "reward_apr_pct", 0)
    il = impermanent_loss_pct(price_ratio)
    # Hold value: half stays, half moves with price_ratio.
    hold_value = initial_value * (0.5 + 0.5 * price_ratio)
    lp_value_before_fees = hold_value * (1 + il / 100)
    fees = initial_value * (fee_apr_pct + reward_apr_pct) / 100 * days / 365
    lp_value = lp_value_before_fees + fees
    return {"initial_value": initial_value, "price_ratio": price_ratio,
            "impermanent_loss_pct": round(il, 4), "hold_value": round(hold_value, 2),
            "lp_value_before_fees": round(lp_value_before_fees, 2),
            "fees_and_rewards": round(fees, 2), "lp_value": round(lp_value, 2),
            "lp_minus_hold": round(lp_value - hold_value, 2),
            "lp_wins": lp_value >= hold_value}

def break_even_fee_apr_pct(price_ratio: float, days: float = 365) -> float:
    """Fee APR needed for LP to match holding, given the price move."""
    days = _finite(days, "days", 0, exclusive_minimum=True)
    price_ratio = _finite(price_ratio, "price_ratio", 0, exclusive_minimum=True)
    hold_factor = 0.5 + 0.5 * price_ratio
    il_loss_factor = hold_factor * (-impermanent_loss_pct(price_ratio) / 100)
    return il_loss_factor / (days / 365) * 100

def il_table(ratios=(0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0)) -> list[dict]:
    return [{"price_ratio": r, "price_change_pct": round((r - 1) * 100, 1),
             "impermanent_loss_pct": round(impermanent_loss_pct(r), 4),
             "break_even_fee_apr_pct_1y": round(break_even_fee_apr_pct(r), 4)} for r in ratios]
