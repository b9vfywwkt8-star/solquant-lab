"""Deterministic Solana DeFi Quantitative Strategy Backtester (Read-Only Simulation).

Supports 4 strategies with realistic DEX swap fees & slippage modeling:
- ema_cross: Fast/Slow EMA trend-following
- rsi_reversion: RSI oversold/overbought mean reversion
- breakout: Donchian channel volatility breakout
- buy_hold: Passive Buy & Hold benchmark
"""
from __future__ import annotations

import math
from typing import Any


def _ema(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    k = 2.0 / (period + 1.0)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1.0 - k))
    return out


def _rsi(values: list[float], period: int = 14) -> list[float]:
    if len(values) < 2:
        return [50.0] * len(values)
    out = [50.0] * len(values)
    gains = [0.0]
    losses = [0.0]
    for i in range(1, len(values)):
        diff = values[i] - values[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_g = sum(gains[1 : period + 1]) / max(1, min(period, len(values) - 1))
    avg_l = sum(losses[1 : period + 1]) / max(1, min(period, len(values) - 1))
    for i in range(period, len(values)):
        if i > period:
            avg_g = (avg_g * (period - 1) + gains[i]) / period
            avg_l = (avg_l * (period - 1) + losses[i]) / period
        if avg_l == 0.0:
            out[i] = 100.0 if avg_g > 0 else 50.0
        else:
            rs = avg_g / avg_l
            out[i] = 100.0 - (100.0 / (1.0 + rs))
    return out


def run_backtest(
    candles: list[dict[str, float]],
    strategy: str = "ema_cross",
    initial_capital_usd: float = 1000.0,
    fee_bps: float = 25.0,
    slippage_bps: float = 15.0,
    fast_period: int = 8,
    slow_period: int = 21,
    rsi_low: float = 32.0,
    rsi_high: float = 68.0,
    breakout_window: int = 16,
    bars_per_year: float = 8760.0,
) -> dict[str, Any]:
    """Run a realistic long-only spot backtest on OHLCV candles."""
    if len(candles) < 10:
        raise ValueError("Need at least 10 OHLCV candles for backtesting")

    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    cost_rate = (fee_bps + slippage_bps) / 10000.0

    ema_fast = _ema(closes, max(2, fast_period))
    ema_slow = _ema(closes, max(fast_period + 1, slow_period))
    rsi_vals = _rsi(closes, 14)

    cash = initial_capital_usd
    units = 0.0
    in_pos = False
    entry_price = 0.0
    equity_curve: list[dict[str, Any]] = []
    trades: list[dict[str, Any]] = []

    for i, c in enumerate(candles):
        px = closes[i]
        signal = 0  # 1 = enter long, -1 = exit to USDC

        if strategy == "buy_hold":
            if i == 0:
                signal = 1
        elif strategy == "ema_cross":
            if i >= slow_period:
                if not in_pos and ema_fast[i] > ema_slow[i]:
                    signal = 1
                elif in_pos and ema_fast[i] < ema_slow[i]:
                    signal = -1
        elif strategy == "rsi_reversion":
            if i >= 14:
                if not in_pos and rsi_vals[i] <= rsi_low:
                    signal = 1
                elif in_pos and rsi_vals[i] >= rsi_high:
                    signal = -1
        elif strategy == "breakout":
            if i >= breakout_window:
                prev_high = max(highs[i - breakout_window : i])
                prev_low = min(lows[i - breakout_window : i])
                if not in_pos and px > prev_high:
                    signal = 1
                elif in_pos and px < prev_low:
                    signal = -1
        else:
            raise ValueError(f"Unknown strategy: {strategy}")

        if signal == 1 and not in_pos and cash > 0:
            eff_px = px * (1.0 + cost_rate)
            units = cash / eff_px
            cash = 0.0
            in_pos = True
            entry_price = eff_px
            trades.append({"ts": c["ts"], "side": "BUY", "price": round(eff_px, 8)})
        elif signal == -1 and in_pos and units > 0:
            eff_px = px * (1.0 - cost_rate)
            cash = units * eff_px
            pnl_pct = (eff_px / entry_price - 1.0) * 100.0
            units = 0.0
            in_pos = False
            trades.append({
                "ts": c["ts"],
                "side": "SELL",
                "price": round(eff_px, 8),
                "pnl_pct": round(pnl_pct, 3),
            })

        eq = cash + units * px
        equity_curve.append({"ts": c["ts"], "equity": round(eq, 4), "price": px})

    # Benchmark Buy & Hold
    bh_start = closes[0] * (1.0 + cost_rate)
    bh_end = closes[-1] * (1.0 - cost_rate)
    bh_return_pct = (bh_end / bh_start - 1.0) * 100.0

    # Risk metrics
    eq_vals = [e["equity"] for e in equity_curve]
    total_return_pct = (eq_vals[-1] / initial_capital_usd - 1.0) * 100.0
    peak = eq_vals[0]
    max_dd = 0.0
    for v in eq_vals:
        if v > peak:
            peak = v
        dd = (peak - v) / peak if peak > 0 else 0.0
        if dd > max_dd:
            max_dd = dd

    bar_returns = [
        (eq_vals[i] / eq_vals[i - 1] - 1.0)
        for i in range(1, len(eq_vals))
        if eq_vals[i - 1] > 0
    ]
    mean_r = sum(bar_returns) / len(bar_returns) if bar_returns else 0.0
    var_r = sum((r - mean_r) ** 2 for r in bar_returns) / max(1, len(bar_returns) - 1)
    std_r = math.sqrt(var_r)
    sharpe = (mean_r / std_r) * math.sqrt(bars_per_year) if std_r > 1e-12 else 0.0

    downside = [min(0.0, r) for r in bar_returns]
    down_std = math.sqrt(sum(d * d for d in downside) / max(1, len(downside)))
    sortino = (mean_r / down_std) * math.sqrt(bars_per_year) if down_std > 1e-12 else 0.0

    closed_trades = [t for t in trades if t["side"] == "SELL"]
    wins = [t for t in closed_trades if t["pnl_pct"] > 0]
    losses = [t for t in closed_trades if t["pnl_pct"] <= 0]
    win_rate_pct = (len(wins) / len(closed_trades) * 100.0) if closed_trades else (100.0 if total_return_pct > 0 else 0.0)
    gross_win = sum(t["pnl_pct"] for t in wins)
    gross_loss = abs(sum(t["pnl_pct"] for t in losses))
    profit_factor = round(gross_win / gross_loss, 3) if gross_loss > 1e-9 else (9.99 if gross_win > 0 else 0.0)

    return {
        "strategy": strategy,
        "candles_count": len(candles),
        "initial_capital_usd": initial_capital_usd,
        "final_equity_usd": round(eq_vals[-1], 2),
        "total_return_pct": round(total_return_pct, 2),
        "benchmark_buy_hold_pct": round(bh_return_pct, 2),
        "alpha_vs_hodl_pct": round(total_return_pct - bh_return_pct, 2),
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "sharpe_ratio": round(sharpe, 2),
        "sortino_ratio": round(sortino, 2),
        "closed_trades": len(closed_trades),
        "win_rate_pct": round(win_rate_pct, 1),
        "profit_factor": profit_factor,
        "fee_bps": fee_bps,
        "slippage_bps": slippage_bps,
        "trades": trades[-30:],
        "equity_curve": equity_curve,
    }
