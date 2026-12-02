"""Live CoinGecko & GeckoTerminal Solana OHLCV + Pool Telemetry Client.

Zero paid API key required (uses public GeckoTerminal & CoinGecko endpoints,
and automatically uses COINGECKO_API_KEY if provided in environment).
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from typing import Any

USER_AGENT = "SolQuant-Lab/1.0 (+https://github.com/b9vfywwkt8-star/solquant-lab)"


class CoinGeckoOHLCVClient:
    def __init__(self, cache_ttl_sec: int = 60) -> None:
        self.api_key = os.getenv("COINGECKO_API_KEY", "").strip()
        self.cache_ttl_sec = cache_ttl_sec
        self._cache: dict[str, tuple[float, Any]] = {}

    def _get_json(self, url: str) -> Any:
        now = time.time()
        cached = self._cache.get(url)
        if cached and (now - cached[0]) < self.cache_ttl_sec:
            return cached[1]
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if self.api_key and "coingecko.com" in url:
            headers["x-cg-demo-api-key"] = self.api_key
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        self._cache[url] = (now, data)
        return data

    def get_solana_pools(self, feed: str = "trending", limit: int = 12) -> list[dict[str, Any]]:
        endpoint = (
            "https://api.geckoterminal.com/api/v2/networks/solana/new_pools?page=1"
            if feed == "new"
            else "https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?page=1"
        )
        raw = self._get_json(endpoint)
        pools = []
        for item in raw.get("data", [])[:limit]:
            attr = item.get("attributes", {})
            vol = attr.get("volume_usd") or {}
            chg = attr.get("price_change_percentage") or {}
            rel = item.get("relationships") or {}
            dex_id = ((rel.get("dex") or {}).get("data") or {}).get("id", "solana-dex")
            pools.append({
                "pool_address": attr.get("address", ""),
                "name": attr.get("name", "UNKNOWN"),
                "dex": dex_id,
                "price_usd": float(attr.get("base_token_price_usd") or 0.0),
                "reserve_usd": float(attr.get("reserve_in_usd") or 0.0),
                "volume_24h_usd": float(vol.get("h24") or 0.0),
                "price_change_24h_pct": float(chg.get("h24") or 0.0),
                "pool_created_at": attr.get("pool_created_at", ""),
            })
        return pools

    def get_pool_ohlcv(
        self,
        pool_address: str,
        timeframe: str = "hour",
        aggregate: int = 1,
        limit: int = 168,
    ) -> list[dict[str, float]]:
        """Fetch real OHLCV candles from GeckoTerminal (chronological order)."""
        tf = timeframe if timeframe in ("minute", "hour", "day") else "hour"
        url = (
            f"https://api.geckoterminal.com/api/v2/networks/solana/pools/{pool_address}"
            f"/ohlcv/{tf}?aggregate={aggregate}&limit={min(max(limit, 24), 500)}"
        )
        raw = self._get_json(url)
        rows = ((raw.get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
        # GeckoTerminal returns newest-first: [ts, open, high, low, close, volume]
        candles = [
            {
                "ts": int(r[0]),
                "open": float(r[1]),
                "high": float(r[2]),
                "low": float(r[3]),
                "close": float(r[4]),
                "volume": float(r[5]),
            }
            for r in reversed(rows)
            if len(r) >= 6 and float(r[4]) > 0
        ]
        return candles
