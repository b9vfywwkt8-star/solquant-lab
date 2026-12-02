"""SolQuant Lab Web Server & Live Solana DeFi Backtesting / CLMM Risk API."""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from engine.backtester import run_backtest
from engine.clmm_simulator import simulate_clmm_position
from engine.coingecko_ohlcv import CoinGeckoOHLCVClient

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
cg = CoinGeckoOHLCVClient(cache_ttl_sec=60)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def _send_json(self, payload: object, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)

        if parsed.path in ("/", "/index.html"):
            html = (WEB_DIR / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        try:
            if parsed.path == "/api/pools":
                feed = qs.get("feed", ["trending"])[0]
                pools = cg.get_solana_pools(feed=feed, limit=12)
                self._send_json({"feed": feed, "pools": pools})
                return

            if parsed.path == "/api/backtest":
                pool = qs.get("pool", [""])[0].strip()
                strategy = qs.get("strategy", ["ema_cross"])[0]
                tf = qs.get("timeframe", ["hour"])[0]
                limit = int(qs.get("limit", ["168"])[0])
                fee_bps = float(qs.get("fee_bps", ["25"])[0])
                slippage_bps = float(qs.get("slippage_bps", ["15"])[0])
                if not pool:
                    self._send_json({"error": "Missing pool address"}, 400)
                    return
                candles = cg.get_pool_ohlcv(pool, timeframe=tf, aggregate=1, limit=limit)
                bars_yr = 8760.0 if tf == "hour" else (365.0 if tf == "day" else 525600.0)
                res = run_backtest(
                    candles,
                    strategy=strategy,
                    fee_bps=fee_bps,
                    slippage_bps=slippage_bps,
                    bars_per_year=bars_yr,
                )
                self._send_json(res)
                return

            if parsed.path == "/api/clmm":
                price = float(qs.get("price", ["1.0"])[0])
                low = float(qs.get("lower_pct", ["-20"])[0])
                high = float(qs.get("upper_pct", ["25"])[0])
                deposit = float(qs.get("deposit", ["1000"])[0])
                tvl = float(qs.get("tvl", ["500000"])[0])
                vol24 = float(qs.get("vol24", ["250000"])[0])
                fee = float(qs.get("fee_pct", ["0.25"])[0])
                days = int(qs.get("days", ["30"])[0])
                res = simulate_clmm_position(
                    current_price=price,
                    range_lower_pct=low,
                    range_upper_pct=high,
                    deposit_usd=deposit,
                    pool_tvl_usd=tvl,
                    pool_volume_24h_usd=vol24,
                    fee_tier_pct=fee,
                    holding_days=days,
                )
                self._send_json(res)
                return

            self._send_json({"error": "Not found"}, 404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, 500)


def serve(host: str = "127.0.0.1", port: int = 8791) -> None:
    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"SolQuant Lab running at http://{host}:{port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    p = int(sys.argv[1]) if len(sys.argv) > 1 else 8791
    serve(port=p)
