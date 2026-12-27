import json
import os
from typing import Any

import pandas as pd
import requests

try:
    import pandas_ta as ta
except ImportError:
    ta = None

from agents import (
    AgentState,
    extract_text,
    get_exchange,
    get_llm,
    get_model_name,
    log_agent,
    make_event,
    short_source_label,
)
from tools.market_apis import fetch_defillama_protocol_health
from tools.mcp_client import query_mcp_servers


def _compute_indicators(df: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series, pd.Series]:
    if ta is not None:
        return (
            ta.rsi(df["close"], length=14),
            ta.ema(df["close"], length=20),
            ta.ema(df["close"], length=50),
            ta.sma(df["volume"], length=20),
        )

    # Pure-pandas fallback for Python 3.14+ where numba/pandas-ta cannot build
    delta = df["close"].diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi_14 = (100.0 - (100.0 / (1.0 + rs))).fillna(100.0)
    ema_20 = df["close"].ewm(span=20, min_periods=20, adjust=False).mean()
    ema_50 = df["close"].ewm(span=50, min_periods=50, adjust=False).mean()
    vol_sma_20 = df["volume"].rolling(window=20).mean()
    return rsi_14, ema_20, ema_50, vol_sma_20


def fetch_technical_snapshot(exchange: Any, symbol: str) -> dict[str, Any]:
    ohlcv = exchange.fetch_ohlcv(symbol, timeframe="1h", limit=120)
    df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
    if len(df) < 55:
        raise RuntimeError(f"Poucas velas ({len(df)}) retornadas para {symbol}.")

    df["rsi_14"], df["ema_20"], df["ema_50"], df["vol_sma_20"] = _compute_indicators(df)

    last = df.iloc[-1]
    prev = df.iloc[-2]
    close = float(last["close"])
    ema_20 = float(last["ema_20"])
    ema_50 = float(last["ema_50"])
    rsi_14 = float(last["rsi_14"])
    vol_sma_20 = float(last["vol_sma_20"])
    vol_last = float(last["volume"])
    vol_prev = float(prev["volume"])

    # Uses the last closed candle when comparing volume to avoid partial-candle bias
    vol_ratio_closed = vol_prev / vol_sma_20 if vol_sma_20 > 0 else 0.0
    dist_ema20_pct = ((close - ema_20) / ema_20) * 100.0 if ema_20 > 0 else 0.0

    return {
        "timeframe": "1h",
        "candles": len(df),
        "close": round(close, 8),
        "rsi_14": round(rsi_14, 2),
        "ema_20": round(ema_20, 8),
        "ema_50": round(ema_50, 8),
        "tendencia_ema": "Alta (EMA20 > EMA50)" if ema_20 > ema_50 else "Baixa/Lateral (EMA20 <= EMA50)",
        "dist_preco_ema20_pct": round(dist_ema20_pct, 2),
        "volume_ultima_vela": round(vol_last, 2),
        "volume_vela_fechada": round(vol_prev, 2),
        "volume_sma_20": round(vol_sma_20, 2),
        "razao_volume_vela_fechada_vs_sma20": round(vol_ratio_closed, 2),
        "high_24h_1h": round(float(df["high"].tail(24).max()), 8),
        "low_24h_1h": round(float(df["low"].tail(24).min()), 8),
    }


def _fetch_coingecko_fundamentals(base_symbols: list[str]) -> dict[str, dict[str, Any]]:
    fundamentals: dict[str, dict[str, Any]] = {}
    headers = {"User-Agent": "crypto-leao-cli/1.0"}
    api_key = os.getenv("COINGECKO_API_KEY", "").strip()
    if api_key:
        headers["x-cg-demo-api-key"] = api_key
    wanted = {s.lower() for s in base_symbols}

    try:
        ids: dict[str, str] = {}
        for base in base_symbols:
            resp = requests.get(
                "https://api.coingecko.com/api/v3/search",
                params={"query": base},
                headers=headers,
                timeout=8,
            )
            if resp.status_code == 429:
                log_agent("ANALISTA", "CoinGecko rate limit (429) atingido; prosseguindo sem todos os fundamentos.")
                break
            resp.raise_for_status()
            coins = resp.json().get("coins", [])
            exact = [c for c in coins if str(c.get("symbol", "")).lower() == base.lower()]
            if exact:
                exact.sort(key=lambda c: c.get("market_cap_rank") or 999999)
                ids[base.upper()] = exact[0]["id"]

        if ids:
            markets_resp = requests.get(
                "https://api.coingecko.com/api/v3/coins/markets",
                params={
                    "vs_currency": "usd",
                    "ids": ",".join(ids.values()),
                    "order": "market_cap_desc",
                },
                headers=headers,
                timeout=8,
            )
            markets_resp.raise_for_status()
            by_id = {m["id"]: m for m in markets_resp.json()}
            for base, cg_id in ids.items():
                m = by_id.get(cg_id)
                if not m or base.lower() not in wanted:
                    continue
                fundamentals[base] = {
                    "nome": m.get("name"),
                    "coingecko_id": cg_id,
                    "market_cap_usd": m.get("market_cap"),
                    "market_cap_rank": m.get("market_cap_rank"),
                    "circulating_supply": m.get("circulating_supply"),
                    "total_supply": m.get("total_supply"),
                    "ath_usd": m.get("ath"),
                    "ath_change_pct": m.get("ath_change_percentage"),
                }
    except Exception as exc:
        log_agent("ANALISTA", f"Aviso: consulta fundamentalista CoinGecko indisponível ({exc}).")

    return fundamentals


def analista_node(state: AgentState) -> dict[str, Any]:
    top_coins = state.get("top_coins", [])
    symbols = [c["symbol"] for c in top_coins]
    log_agent("ANALISTA", f"Analisando indicadores (OHLCV/pandas-ta/DeFiLlama) de {len(top_coins)} moedas (modelo: {get_model_name(False)})...")

    llm = get_llm(use_leao=False)
    fontes: list[str] = []

    mcp_context, mcp_sources = query_mcp_servers(
        server_names=["tradingview-mcp", "ccxt-mcp"],
        task_prompt=(
            f"Busque sinais técnicos (screeners, RSI, médias móveis, momentum) para os pares: {', '.join(symbols)}. "
            "Retorne um resumo objetivo por par."
        ),
        llm=llm,
        agent_name="ANALISTA",
    )
    fontes.extend(mcp_sources)

    exchanges: dict[str, Any] = {}
    used_exchanges: list[str] = []
    fundamentals = _fetch_coingecko_fundamentals([c["base"] for c in top_coins])
    if fundamentals:
        fontes.append("API direta (CoinGecko)")

    defillama_hits = 0
    results: list[dict[str, Any]] = []
    for coin in top_coins:
        symbol = coin["symbol"]
        ex_id = str(coin.get("exchange") or "binance")
        if ex_id not in exchanges:
            exchanges[ex_id] = get_exchange(ex_id)
        if ex_id not in used_exchanges:
            used_exchanges.append(ex_id)
        try:
            tech = fetch_technical_snapshot(exchanges[ex_id], symbol)
            tvl_health = fetch_defillama_protocol_health(coin["base"])
            if tvl_health:
                defillama_hits += 1
            entry = {
                "symbol": symbol,
                "exchange": ex_id,
                "custo_meta_usdt": coin.get("custo_meta_usdt"),
                "custo_meta_brl": coin.get("custo_meta_brl"),
                "change_24h_pct": coin.get("change_24h_pct"),
                "tecnico": tech,
                "fundamentalista_coingecko": fundamentals.get(coin["base"], "indisponível"),
                "saude_tvl_defillama": tvl_health or "sem protocolo DeFi direto mapeado",
            }
        except Exception as exc:
            log_agent("ANALISTA", f"Erro ao analisar {symbol}: {exc}")
            entry = {"symbol": symbol, "erro": str(exc)}
        results.append(entry)

    ex_label = ", ".join(used_exchanges) or "binance"
    ta_engine = "pandas-ta" if ta is not None else "pandas"
    fontes.append(f"API direta (ccxt {ex_label} OHLCV + {ta_engine})")
    if defillama_hits > 0:
        fontes.append("API direta (DeFiLlama TVL)")

    payload = json.dumps(results, indent=2, ensure_ascii=False)
    mcp_block = f"\nSinais complementares coletados via MCP:\n{mcp_context}\n" if mcp_context else ""

    prompt = f"""Você é o agente ANALISTA técnico e fundamentalista de criptomoedas.
Abaixo estão os dados reais calculados via Binance (velas 1h + pandas-ta: RSI 14, EMA 20/50, Volume SMA 20), CoinGecko e DeFiLlama (saúde/TVL do protocolo) para as Top 3 moedas do Radar:
```json
{payload}
```
{mcp_block}
Gere um parecer objetivo em Markdown (pt-BR) avaliando cada uma das 3 moedas:
- **Leitura Técnica**: status do RSI 14 (sobrecompra >70, saudável 45-70, fraqueza <45), alinhamento EMA 20 vs EMA 50, extensão do preço vs EMA 20 e força do volume.
- **Leitura Fundamentalista & Saúde DeFi (DeFiLlama)**: market cap, rank, supply, distância do ATH e TVL/variação (se não houver protocolo mapeado ou dado indisponível, diga explicitamente sem inventar).
- **Nota Técnica/Fundamentalista (0 a 10)** e veredito curto de risco/retorno para cada ativo."""

    relatorio = extract_text(llm.invoke(prompt))
    log_agent("ANALISTA", f"Parecer concluído | Fontes: {', '.join(fontes)}")
    summary = f"OHLCV + {ta_engine} analisados para {', '.join(symbols)}" + (
        f" (+TVL DeFiLlama em {defillama_hits})" if defillama_hits else ""
    )
    event = make_event("analista", "estacao_analista", "done", summary, short_source_label(fontes))
    return {
        "relatorio_analista": relatorio,
        "fontes_dados": {"analista": fontes},
        "event_log": [event],
    }
