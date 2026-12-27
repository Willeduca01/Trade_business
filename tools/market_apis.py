import os
import threading
import time
from typing import Any

import requests
import yfinance as yf

CACHE_TTL_SECONDS = 600
_cache_lock = threading.Lock()
_cache: dict[str, tuple[float, Any]] = {}


def _coingecko_headers() -> dict[str, str]:
    headers = {"User-Agent": "crypto-leao-cli/1.0"}
    api_key = os.getenv("COINGECKO_API_KEY", "").strip()
    if api_key:
        headers["x-cg-demo-api-key"] = api_key
    return headers


def _get_cached_json(key: str, url: str, timeout: int = 12) -> Any:
    now = time.monotonic()
    with _cache_lock:
        entry = _cache.get(key)
        if entry and (now - entry[0]) < CACHE_TTL_SECONDS:
            return entry[1]

    resp = requests.get(url, headers={"User-Agent": "crypto-leao-cli/1.0"}, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    with _cache_lock:
        _cache[key] = (now, data)
    return data


def _ticker_snapshot(symbol: str, period: str = "10d") -> dict[str, float] | None:
    hist = yf.Ticker(symbol).history(period=period)
    if hist is None or hist.empty or "Close" not in hist:
        return None
    closes = hist["Close"].dropna()
    if closes.empty:
        return None
    last = float(closes.iloc[-1])
    if last <= 0:
        return None
    change_1d = ((last - float(closes.iloc[-2])) / float(closes.iloc[-2])) * 100.0 if len(closes) >= 2 else 0.0
    ref_5d = float(closes.iloc[-6]) if len(closes) >= 6 else float(closes.iloc[0])
    change_5d = ((last - ref_5d) / ref_5d) * 100.0 if ref_5d > 0 else 0.0
    return {
        "ultimo": round(last, 4),
        "variacao_1d_pct": round(change_1d, 2),
        "variacao_5d_pct": round(change_5d, 2),
    }


def fetch_brl_rate_yfinance() -> float | None:
    try:
        snap = _ticker_snapshot("BRL=X", period="5d")
        return snap["ultimo"] if snap else None
    except Exception:
        return None


def fetch_macro_context() -> dict[str, Any]:
    context: dict[str, Any] = {}
    for key, symbol in (("sp500", "^GSPC"), ("usd_brl", "BRL=X")):
        try:
            snap = _ticker_snapshot(symbol, period="10d")
            if snap:
                context[key] = {"ticker": symbol, **snap}
        except Exception:
            continue
    return context


def fetch_coingecko_trending(limit: int = 10) -> list[dict[str, Any]]:
    try:
        resp = requests.get(
            "https://api.coingecko.com/api/v3/search/trending",
            headers=_coingecko_headers(),
            timeout=8,
        )
        resp.raise_for_status()
        coins = resp.json().get("coins", [])[:limit]
        return [
            {
                "symbol": str(c.get("item", {}).get("symbol", "")).upper(),
                "name": c.get("item", {}).get("name"),
                "market_cap_rank": c.get("item", {}).get("market_cap_rank"),
                "price_btc": c.get("item", {}).get("price_btc"),
            }
            for c in coins
            if c.get("item")
        ]
    except Exception:
        return []


def fetch_defillama_protocols() -> list[dict[str, Any]]:
    data = _get_cached_json("defillama_protocols", "https://api.llama.fi/protocols", timeout=15)
    return data if isinstance(data, list) else []


def _match_protocol(base_symbol: str) -> dict[str, Any] | None:
    target = base_symbol.strip().lower()
    if not target:
        return None
    protocols = fetch_defillama_protocols()
    matches = [
        p
        for p in protocols
        if str(p.get("symbol") or "").lower() == target
        or str(p.get("slug") or "").lower() == target
    ]
    if not matches:
        return None
    matches.sort(key=lambda p: float(p.get("tvl") or 0.0), reverse=True)
    return matches[0]


def fetch_defillama_protocol_health(base_symbol: str) -> dict[str, Any] | None:
    try:
        match = _match_protocol(base_symbol)
        if not match:
            return None
        tvl = float(match.get("tvl") or 0.0)
        mcap = float(match.get("mcap") or 0.0) if match.get("mcap") else None
        return {
            "nome": match.get("name"),
            "slug": match.get("slug"),
            "categoria": match.get("category"),
            "tvl_usd": round(tvl, 2),
            "change_1d_pct": round(float(match.get("change_1d") or 0.0), 2),
            "change_7d_pct": round(float(match.get("change_7d") or 0.0), 2),
            "chains_top5": (match.get("chains") or [])[:5],
            "mcap_tvl": round(mcap / tvl, 2) if (mcap and tvl > 0) else None,
        }
    except Exception:
        return None


def fetch_defillama_liquidity_flow(base_symbol: str) -> dict[str, Any] | None:
    result: dict[str, Any] = {}
    try:
        match = _match_protocol(base_symbol)
        if match:
            result["protocolo"] = match.get("name")
            result["tvl_usd"] = round(float(match.get("tvl") or 0.0), 2)
            result["tvl_change_1h_pct"] = round(float(match.get("change_1h") or 0.0), 2)
            result["tvl_change_1d_pct"] = round(float(match.get("change_1d") or 0.0), 2)
            result["tvl_change_7d_pct"] = round(float(match.get("change_7d") or 0.0), 2)
    except Exception:
        pass

    try:
        dex_data = _get_cached_json(
            "defillama_dex_overview",
            "https://api.llama.fi/overview/dexs?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true",
            timeout=15,
        )
        if isinstance(dex_data, dict):
            result["mercado_dex_24h_usd"] = round(float(dex_data.get("total24h") or 0.0), 2)
            result["mercado_dex_change_1d_pct"] = round(float(dex_data.get("change_1d") or 0.0), 2)
    except Exception:
        pass

    return result or None
