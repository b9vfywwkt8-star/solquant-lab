"""Concentrated Liquidity (CLMM: Orca / Raydium / Uniswap v3) LP Risk & IL Simulator.

Computes exact concentrated-range capital efficiency, Impermanent Loss %,
estimated Fee APR from live GeckoTerminal 24h volume & TVL, and Net LP vs HODL PnL.
"""
from __future__ import annotations

import math
from typing import Any


def simulate_clmm_position(
    current_price: float,
    range_lower_pct: float = -20.0,
    range_upper_pct: float = 25.0,
    deposit_usd: float = 1000.0,
    pool_tvl_usd: float = 500000.0,
    pool_volume_24h_usd: float = 250000.0,
    fee_tier_pct: float = 0.25,
    holding_days: int = 30,
) -> dict[str, Any]:
    """Simulate a concentrated liquidity LP position across price shock scenarios."""
    if current_price <= 0:
        raise ValueError("current_price must be > 0")
    pa = current_price * max(0.05, 1.0 + range_lower_pct / 100.0)
    pb = current_price * max(1.05, 1.0 + range_upper_pct / 100.0)
    if not (pa < current_price < pb):
        raise ValueError("Current price must lie strictly inside [pa, pb]")

    sp = math.sqrt(current_price)
    sa = math.sqrt(pa)
    sb = math.sqrt(pb)

    # Exact Uniswap v3 / Orca CLMM liquidity L for deposit_usd at current price p0
    # V(p0) = L * ((sp - sa) + p0 * (1/sp - 1/sb))
    unit_val_p0 = (sp - sa) + current_price * (1.0 / sp - 1.0 / sb)
    L = deposit_usd / unit_val_p0

    # Initial token amounts (base token x, quote USD y)
    x0 = L * (1.0 / sp - 1.0 / sb)
    y0 = L * (sp - sa)

    # Capital efficiency multiplier vs full-range v2 LP
    # Full-range v2 has unit_val = 2 * sp -> efficiency = 2*sp / unit_val_p0
    cap_efficiency = (2.0 * sp) / unit_val_p0

    # Estimated Fee APR from live pool turnover * fee tier * capped efficiency
    daily_turnover = (pool_volume_24h_usd / max(pool_tvl_usd, 1.0))
    base_daily_fee_rate = daily_turnover * (fee_tier_pct / 100.0)
    eff_multiplier = min(cap_efficiency, 12.0)  # conservative cap for active-range utilization
    est_fee_apr_pct = base_daily_fee_rate * eff_multiplier * 365.0 * 100.0
    est_fees_period_usd = deposit_usd * (base_daily_fee_rate * eff_multiplier * holding_days)

    shocks = [-50, -35, -20, -10, 0, 10, 25, 50, 100]
    scenarios: list[dict[str, Any]] = []
    for shock_pct in shocks:
        p1 = current_price * (1.0 + shock_pct / 100.0)
        sp1 = math.sqrt(p1)
        if p1 <= pa:
            x1 = L * (1.0 / sa - 1.0 / sb)
            y1 = 0.0
            in_range = False
        elif p1 >= pb:
            x1 = 0.0
            y1 = L * (sb - sa)
            in_range = False
        else:
            x1 = L * (1.0 / sp1 - 1.0 / sb)
            y1 = L * (sp1 - sa)
            in_range = True

        lp_val = x1 * p1 + y1
        hodl_val = x0 * p1 + y0
        il_pct = ((lp_val / hodl_val) - 1.0) * 100.0 if hodl_val > 0 else 0.0
        # Assume fees accrue proportionally when in range (50% utilization if ends out of range)
        accrued_fees = est_fees_period_usd if in_range else est_fees_period_usd * 0.45
        net_lp_val = lp_val + accrued_fees
        scenarios.append({
            "price_shock_pct": shock_pct,
            "simulated_price": round(p1, 8),
            "in_range": in_range,
            "hodl_value_usd": round(hodl_val, 2),
            "lp_value_no_fees_usd": round(lp_val, 2),
            "impermanent_loss_pct": round(il_pct, 2),
            "est_fees_usd": round(accrued_fees, 2),
            "net_lp_value_usd": round(net_lp_val, 2),
            "net_vs_hodl_usd": round(net_lp_val - hodl_val, 2),
        })

    return {
        "current_price": current_price,
        "range_lower_price": round(pa, 8),
        "range_upper_price": round(pb, 8),
        "range_lower_pct": range_lower_pct,
        "range_upper_pct": range_upper_pct,
        "deposit_usd": deposit_usd,
        "capital_efficiency_x": round(cap_efficiency, 2),
        "est_fee_apr_pct": round(est_fee_apr_pct, 1),
        "holding_days": holding_days,
        "scenarios": scenarios,
    }
