# SolQuant Lab — Solana DeFi Strategy Backtester & CLMM Risk Simulator

Built for the **Superteam Earn × CoinGecko Long Tail Hackathon (Trading & Financial Markets Track)**.

SolQuant Lab is a zero-dependency Python quantitative backtesting and Concentrated Liquidity (CLMM) risk analysis suite powered by live **CoinGecko / GeckoTerminal** Solana pool OHLCV and liquidity telemetry.

> **Read-Only Simulation Only:** SolQuant Lab never requests private keys, never signs transactions, and never executes real trades.

## Key Features
- **Live Solana Pool OHLCV Backtester (`engine/backtester.py`)**: Tests 4 deterministic spot strategies (`ema_cross`, `rsi_reversion`, `breakout`, `buy_hold`) against real GeckoTerminal hourly/daily candles with realistic DEX swap fees & slippage modeling, outputting Sharpe, Sortino, Max Drawdown, Win Rate, Profit Factor, and full Equity Curve.
- **Exact CLMM Impermanent Loss & Fee-APR Simulator (`engine/clmm_simulator.py`)**: Models Orca / Raydium / Uniswap v3 concentrated ranges using live GeckoTerminal 24h volume & TVL to compute capital efficiency multiplier, Impermanent Loss %, estimated fee accrual, and Net LP vs HODL across `-50%` to `+100%` price shocks.
- **Interactive Quant Dashboard (`server.py` + `web/index.html`)**: Clean dark-mode web UI with live SVG equity curves and CLMM stress tables.

## Quick Start
```bash
python -m unittest discover -s tests
python server.py 8791
# Open http://127.0.0.1:8791
```
