"""DeFi yield comparison engine: APY maths, risk scoring, allocation.

Stdlib only, no network calls. Pool data is supplied by the caller (see
data/sample_pools.json for the shape) — in production you would feed this
from protocol APIs/subgraphs and validate freshness yourself.

Risk score is a transparent heuristic (0 = safest, 100 = riskiest), not a
credit rating. Nothing here is financial advice; DeFi yields are variable
and principal can be lost.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass


def _finite(value, name, minimum=None):
    """Return float(value) or raise ValueError for bool/NaN/inf/too small."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number")
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number") from None
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and result < minimum:
        raise ValueError(f"{name} cannot be below {minimum}")
    return result


@dataclass
class Pool:
    """One yield opportunity, e.g. a lending market or LP farm."""

    name: str
    protocol: str
    chain: str
    asset: str               # deposit asset, e.g. "USDC", "ETH"
    apr_pct: float           # nominal APR before compounding, %
    tvl_usd: float           # total value locked, USD
    audited: bool = False
    lockup_days: int = 0     # withdrawal lockup, 0 = liquid
    volatility_pct: float = 0.0  # annualised volatility of the asset, %
    stablecoin: bool = False
    protocol_type: str = "lending"  # lending / staking / vault / lp / farm
    il_risk: bool = False           # impermanent-loss exposure (LP pools)
    reward_apr_pct: float = 0.0     # incentive-token APR on top of base APR

    def __post_init__(self) -> None:
        for field in ("name", "protocol", "chain", "asset", "protocol_type"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"pool {field} is required")
            setattr(self, field, value.strip())
        for field in ("audited", "stablecoin", "il_risk"):
            if not isinstance(getattr(self, field), bool):
                raise ValueError(f"{self.name}: {field} must be a boolean")
        self.apr_pct = _finite(self.apr_pct, f"{self.name}: apr_pct", 0)
        self.tvl_usd = _finite(self.tvl_usd, f"{self.name}: tvl_usd", 0)
        self.volatility_pct = _finite(
            self.volatility_pct, f"{self.name}: volatility_pct", 0)
        self.reward_apr_pct = _finite(
            self.reward_apr_pct, f"{self.name}: reward_apr_pct", 0)
        if isinstance(self.lockup_days, bool) \
                or not isinstance(self.lockup_days, int) or self.lockup_days < 0:
            raise ValueError(f"{self.name}: lockup_days must be a non-negative integer")


# ----------------------------------------------------------------------
# APY maths
# ----------------------------------------------------------------------

def apy_from_apr(apr_pct: float, compounds_per_year: int = 365) -> float:
    """Effective APY (%) from nominal APR with periodic compounding."""
    apr_pct = _finite(apr_pct, "apr_pct", 0)
    if isinstance(compounds_per_year, bool) \
            or not isinstance(compounds_per_year, int) or compounds_per_year <= 0:
        raise ValueError("compounds_per_year must be a positive integer")
    return ((1 + apr_pct / 100 / compounds_per_year) ** compounds_per_year - 1) * 100


def apr_from_apy(apy_pct: float, compounds_per_year: int = 365) -> float:
    """Inverse of apy_from_apr."""
    apy_pct = _finite(apy_pct, "apy_pct", 0)
    if isinstance(compounds_per_year, bool) \
            or not isinstance(compounds_per_year, int) or compounds_per_year <= 0:
        raise ValueError("compounds_per_year must be a positive integer")
    return ((1 + apy_pct / 100) ** (1 / compounds_per_year) - 1) * compounds_per_year * 100


def projected_balance(principal: float, apr_pct: float, days: float,
                      compounds_per_year: int = 365) -> float:
    """Balance after `days` at a constant APR (yields in reality vary)."""
    principal = _finite(principal, "principal", 0)
    days = _finite(days, "days", 0)
    apr_pct = _finite(apr_pct, "apr_pct", 0)
    if isinstance(compounds_per_year, bool) \
            or not isinstance(compounds_per_year, int) or compounds_per_year <= 0:
        raise ValueError("compounds_per_year must be a positive integer")
    periods = compounds_per_year * days / 365
    return principal * (1 + apr_pct / 100 / compounds_per_year) ** periods


# ----------------------------------------------------------------------
# Risk scoring (transparent heuristic, 0 safest .. 100 riskiest)
# ----------------------------------------------------------------------

def risk_score(pool: Pool) -> float:
    """Score from TVL, audit status, lockup, volatility and asset type.

    Components (max points): small TVL 30, unaudited 25, lockup 15,
    volatility 20, non-stablecoin 10, IL risk 5 (total capped at 100).
    Deliberately simple and auditable — tune weights to your risk policy.
    """
    score = 0.0
    # TVL: $100M+ -> 0 points, scaling to 30 at/below $1M.
    if pool.tvl_usd >= 100_000_000:
        score += 0
    elif pool.tvl_usd >= 10_000_000:
        score += 10
    elif pool.tvl_usd >= 1_000_000:
        score += 20
    else:
        score += 30
    if not pool.audited:
        score += 25
    score += min(pool.lockup_days / 90, 1.0) * 15      # 90+ day lockup = max
    score += min(pool.volatility_pct / 100, 1.0) * 20  # 100%+ vol = max
    if not pool.stablecoin:
        score += 10
    if pool.il_risk:
        score += 5
    return round(min(score, 100.0), 2)


def risk_label(score: float) -> str:
    score = _finite(score, "risk score")
    if not 0 <= score <= 100:
        raise ValueError("risk score must be between 0 and 100")
    if score < 25:
        return "low"
    if score < 50:
        return "medium"
    if score < 75:
        return "high"
    return "very high"


def risk_adjusted_apy(pool: Pool) -> float:
    """APY penalised by risk: APY * (1 - score/200), so a max-risk pool
    keeps half its headline APY for ranking purposes. APY is computed on
    total APR (base + incentive reward), matching pool_summary/CLI."""
    return apy_from_apr(total_apr_pct(pool)) * (1 - risk_score(pool) / 200)


# ----------------------------------------------------------------------
# Ranking and allocation
# ----------------------------------------------------------------------

def rank_pools(pools: list[Pool], max_risk: float = 100) -> list[Pool]:
    """Pools at/below max_risk, best risk-adjusted APY first."""
    max_risk = _finite(max_risk, "max_risk")
    if not 0 <= max_risk <= 100:
        raise ValueError("max_risk must be between 0 and 100")
    eligible = [p for p in pools if risk_score(p) <= max_risk]
    return sorted(eligible, key=risk_adjusted_apy, reverse=True)


@dataclass
class Allocation:
    pool: Pool
    amount: float
    weight_pct: float


def allocate(capital: float, pools: list[Pool], max_risk: float = 60,
             max_per_pool_pct: float = 40, top_n: int = 5) -> list[Allocation]:
    """Split capital across the best risk-adjusted pools.

    Greedy fill in rank order, capping each pool at max_per_pool_pct of
    capital (diversification), using at most top_n pools. Any capital that
    cannot be placed within the caps is simply left unallocated — check
    sum(amounts) against capital. This is a heuristic, not an optimiser.
    """
    capital = _finite(capital, "capital")
    if capital <= 0:
        raise ValueError("capital must be positive")
    max_per_pool_pct = _finite(max_per_pool_pct, "max_per_pool_pct")
    if not 0 < max_per_pool_pct <= 100:
        raise ValueError("max_per_pool_pct must be in (0, 100]")
    if isinstance(top_n, bool) or not isinstance(top_n, int) or top_n <= 0:
        raise ValueError("top_n must be a positive integer")
    ranked = rank_pools(pools, max_risk=max_risk)[:top_n]
    cap = capital * max_per_pool_pct / 100
    remaining = capital
    result: list[Allocation] = []
    for pool in ranked:
        if remaining <= 0:
            break
        amount = min(cap, remaining)
        result.append(Allocation(pool, amount, amount / capital * 100))
        remaining -= amount
    return result


def portfolio_expected_apy(allocations: list[Allocation]) -> float:
    """Capital-weighted APY (%) of an allocation; unallocated cash earns 0
    only if the caller includes it — this weights by allocated amounts."""
    total = sum(_finite(a.amount, "allocation amount", 0) for a in allocations)
    if total <= 0:
        return 0.0
    return sum(apy_from_apr(total_apr_pct(a.pool)) * a.amount for a in allocations) / total


def portfolio_risk_score(allocations: list[Allocation]) -> float:
    total = sum(_finite(a.amount, "allocation amount", 0) for a in allocations)
    if total <= 0:
        return 0.0
    return sum(risk_score(a.pool) * a.amount for a in allocations) / total


# ----------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------

def load_pools(path: str) -> list[Pool]:
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    if not isinstance(raw, list):
        raise ValueError("pool data must be a JSON list of pool objects")
    pools = []
    for i, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"pool entry {i} must be a JSON object")
        try:
            pools.append(Pool(**entry))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"pool entry {i} is invalid: {exc}") from exc
    return pools


# ----------------------------------------------------------------------
# Filtering, grouping and extra analytics
# ----------------------------------------------------------------------

def total_apr_pct(pool: Pool) -> float:
    """Base + incentive APR (incentives are usually the first to vanish)."""
    return pool.apr_pct + pool.reward_apr_pct


def filter_pools(pools, chain=None, asset=None, protocol_type=None,
                 stablecoin_only=False, audited_only=False, max_lockup_days=None,
                 min_tvl_usd=0.0):
    if max_lockup_days is not None:
        max_lockup_days = _finite(max_lockup_days, "max_lockup_days", 0)
    min_tvl_usd = _finite(min_tvl_usd, "min_tvl_usd", 0)
    out = list(pools)
    if chain: out = [p for p in out if p.chain.lower() == chain.lower()]
    if asset: out = [p for p in out if p.asset.upper() == asset.upper()]
    if protocol_type: out = [p for p in out if p.protocol_type.lower() == protocol_type.lower()]
    if stablecoin_only: out = [p for p in out if p.stablecoin]
    if audited_only: out = [p for p in out if p.audited]
    if max_lockup_days is not None: out = [p for p in out if p.lockup_days <= max_lockup_days]
    if min_tvl_usd: out = [p for p in out if p.tvl_usd >= min_tvl_usd]
    return out


def best_by(pools, key: str, max_risk: float = 100) -> dict:
    """Best risk-adjusted pool per chain/asset/protocol_type."""
    if key not in ("chain", "asset", "protocol_type", "protocol"):
        raise ValueError("key must be chain, asset, protocol_type or protocol")
    groups: dict[str, Pool] = {}
    for pool in rank_pools(pools, max_risk=max_risk):
        group = getattr(pool, key)
        if group not in groups:
            groups[group] = pool
    return groups


def sharpe_like(pool: Pool, risk_free_pct: float = 0.0) -> float:
    """(APY - risk-free) / volatility; crude, for relative comparison only."""
    risk_free_pct = _finite(risk_free_pct, "risk_free_pct")
    if pool.volatility_pct <= 0:
        return float("inf") if apy_from_apr(total_apr_pct(pool)) > risk_free_pct else 0.0
    return (apy_from_apr(total_apr_pct(pool)) - risk_free_pct) / pool.volatility_pct


def pool_summary(pool: Pool) -> dict:
    score = risk_score(pool)
    return {"name": pool.name, "protocol": pool.protocol, "chain": pool.chain,
            "asset": pool.asset, "protocol_type": pool.protocol_type,
            "apr_pct": pool.apr_pct, "reward_apr_pct": pool.reward_apr_pct,
            "total_apr_pct": total_apr_pct(pool),
            "apy_pct": round(apy_from_apr(total_apr_pct(pool)), 4),
            "risk_score": score, "risk_label": risk_label(score),
            "risk_adjusted_apy_pct": round(risk_adjusted_apy(pool), 4),
            "tvl_usd": pool.tvl_usd, "audited": pool.audited,
            "lockup_days": pool.lockup_days, "il_risk": pool.il_risk}
