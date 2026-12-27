import json
from typing import Any

import pandas as pd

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
from tools.market_apis import fetch_defillama_liquidity_flow
from tools.mcp_client import query_mcp_servers
from tools.rpc_client import fetch_onchain_whale_activity

WALL_MULTIPLIER = 5.0
LARGE_TRADE_MULTIPLIER = 5.0


def fetch_whale_snapshot(exchange: Any, symbol: str) -> dict[str, Any]:
    # 1. Order book depth & whale walls
    book = exchange.fetch_order_book(symbol, limit=100)
    # Some exchanges (e.g. Kraken) return [price, qty, timestamp] per order book level
    bids = [(float(lv[0]), float(lv[1]), float(lv[0]) * float(lv[1])) for lv in book.get("bids", []) if len(lv) >= 2]
    asks = [(float(lv[0]), float(lv[1]), float(lv[0]) * float(lv[1])) for lv in book.get("asks", []) if len(lv) >= 2]

    best_bid = bids[0][0] if bids else 0.0
    best_ask = asks[0][0] if asks else 0.0
    mid_price = (best_bid + best_ask) / 2.0 if (best_bid and best_ask) else max(best_bid, best_ask)
    spread_pct = ((best_ask - best_bid) / mid_price) * 100.0 if (best_bid and best_ask and mid_price) else 0.0

    bid_total = sum(v for _, _, v in bids)
    ask_total = sum(v for _, _, v in asks)
    book_total = bid_total + ask_total
    bid_pct = (bid_total / book_total) * 100.0 if book_total > 0 else 50.0

    def _find_walls(levels: list[tuple[float, float, float]]) -> list[dict[str, float]]:
        if not levels:
            return []
        median_val = float(pd.Series([v for _, _, v in levels]).median())
        threshold = median_val * WALL_MULTIPLIER if median_val > 0 else float("inf")
        walls = [
            {
                "preco": round(p, 8),
                "valor_usdt": round(v, 2),
                "multiplo_mediana": round(v / median_val, 2),
                "dist_mid_pct": round(((p - mid_price) / mid_price) * 100.0, 2) if mid_price else 0.0,
            }
            for p, _, v in levels
            if v >= threshold
        ]
        walls.sort(key=lambda w: w["valor_usdt"], reverse=True)
        return walls[:3]

    # 2. Volume anomaly (15m OHLCV)
    ohlcv_15m = exchange.fetch_ohlcv(symbol, timeframe="15m", limit=60)
    vol_df = pd.DataFrame(ohlcv_15m, columns=["timestamp", "open", "high", "low", "close", "volume"])
    vol_series = vol_df["volume"].astype(float)
    hist_vols = vol_series.iloc[:-4] if len(vol_series) > 8 else vol_series
    mean_vol = float(hist_vols.mean()) if len(hist_vols) else 0.0
    std_vol = float(hist_vols.std(ddof=0)) if len(hist_vols) else 0.0
    recent_1h_avg_vol = float(vol_series.tail(4).mean()) if len(vol_series) else 0.0
    z_score = (recent_1h_avg_vol - mean_vol) / std_vol if std_vol > 0 else 0.0
    vol_ratio = recent_1h_avg_vol / mean_vol if mean_vol > 0 else 0.0

    # 3. Recent trade liquidity flow
    trades = exchange.fetch_trades(symbol, limit=200)
    buy_usdt = 0.0
    sell_usdt = 0.0
    notionals: list[float] = []
    for t in trades:
        price = float(t.get("price") or 0.0)
        amount = float(t.get("amount") or 0.0)
        notional = float(t.get("cost") or (price * amount))
        notionals.append(notional)
        if t.get("side") == "buy":
            buy_usdt += notional
        else:
            sell_usdt += notional

    avg_trade_usdt = sum(notionals) / len(notionals) if notionals else 0.0
    large_threshold = avg_trade_usdt * LARGE_TRADE_MULTIPLIER
    large_buys = sum(
        1
        for t, n in zip(trades, notionals)
        if n >= large_threshold and t.get("side") == "buy"
    )
    large_sells = sum(
        1
        for t, n in zip(trades, notionals)
        if n >= large_threshold and t.get("side") != "buy"
    )

    return {
        "order_book": {
            "mid_price": round(mid_price, 8),
            "spread_pct": round(spread_pct, 4),
            "liquidez_bids_usdt": round(bid_total, 2),
            "liquidez_asks_usdt": round(ask_total, 2),
            "bid_share_pct": round(bid_pct, 2),
            "paredes_compra_top3": _find_walls(bids),
            "paredes_venda_top3": _find_walls(asks),
        },
        "anomalia_volume_15m": {
            "media_historica_15m": round(mean_vol, 2),
            "media_ultima_1h_15m": round(recent_1h_avg_vol, 2),
            "razao_volume_spike": round(vol_ratio, 2),
            "z_score": round(z_score, 2),
            "spike_relevante": z_score >= 2.0 or vol_ratio >= 2.0,
        },
        "fluxo_trades_200": {
            "volume_agressor_compra_usdt": round(buy_usdt, 2),
            "volume_agressor_venda_usdt": round(sell_usdt, 2),
            "delta_liquido_usdt": round(buy_usdt - sell_usdt, 2),
            "ticket_medio_usdt": round(avg_trade_usdt, 2),
            "trades_grandes_compra": large_buys,
            "trades_grandes_venda": large_sells,
        },
    }


def rastreador_node(state: AgentState) -> dict[str, Any]:
    top_coins = state.get("top_coins", [])
    symbols = [c["symbol"] for c in top_coins]
    log_agent("RASTREADOR", f"Rastreando order book, DeFiLlama e on-chain de {len(top_coins)} moedas (modelo: {get_model_name(False)})...")

    llm = get_llm(use_leao=False)
    fontes: list[str] = []

    mcp_context, mcp_sources = query_mcp_servers(
        server_names=["whale-tracker-mcp", "ccxt-mcp"],
        task_prompt=(
            f"Consulte sinais de baleias, liquidez e paredes de order book para: {', '.join(symbols)}. "
            "Retorne um resumo objetivo."
        ),
        llm=llm,
        agent_name="RASTREADOR",
    )
    fontes.extend(mcp_sources)

    exchanges: dict[str, Any] = {}
    defillama_hits = 0
    results: list[dict[str, Any]] = []
    used_exchanges: list[str] = []
    for coin in top_coins:
        symbol = coin["symbol"]
        ex_id = str(coin.get("exchange") or "binance")
        if ex_id not in exchanges:
            exchanges[ex_id] = get_exchange(ex_id)
        if ex_id not in used_exchanges:
            used_exchanges.append(ex_id)
        try:
            snapshot = fetch_whale_snapshot(exchanges[ex_id], symbol)
            liquidity_flow = fetch_defillama_liquidity_flow(coin["base"])
            if liquidity_flow:
                defillama_hits += 1
            results.append(
                {
                    "symbol": symbol,
                    "exchange": ex_id,
                    **snapshot,
                    "fluxo_liquidez_defillama": liquidity_flow or "indisponível",
                }
            )
        except Exception as exc:
            log_agent("RASTREADOR", f"Erro ao rastrear {symbol}: {exc}")
            results.append({"symbol": symbol, "erro": str(exc)})

    ex_label = ", ".join(used_exchanges) or "binance"
    fontes.append(f"API direta (ccxt {ex_label} Order Book/Trades)")
    if defillama_hits > 0:
        fontes.append("API direta (DeFiLlama Liquidez)")

    onchain_data, rpc_sources = fetch_onchain_whale_activity()
    fontes.extend(rpc_sources)

    payload = json.dumps(results, indent=2, ensure_ascii=False)
    mcp_block = f"\nDados complementares coletados via MCP:\n{mcp_context}\n" if mcp_context else ""
    rpc_block = (
        f"\nAtividade On-Chain (RPC direto):\n```json\n{json.dumps(onchain_data, indent=2, ensure_ascii=False)}\n```\n"
        if onchain_data
        else ""
    )

    prompt = f"""Você é o agente RASTREADOR de baleias, liquidez e microestrutura de mercado.
Abaixo estão os dados em tempo real da Binance (order book depth 100 níveis, anomalias de volume 15m e últimos 200 trades executados) e fluxo de liquidez DeFiLlama para as Top 3 moedas:
```json
{payload}
```
{rpc_block}{mcp_block}
Gere um relatório objetivo em Markdown (pt-BR) avaliando cada uma das 3 moedas:
- **Order Book & Paredes de Baleias**: desequilíbrio compra/venda (`bid_share_pct`), spread, presença de paredes relevantes de suporte (compra) e resistência (venda) e a distância delas em % do preço atual.
- **Anomalias de Volume (15m)**: se há spike real (z-score/razão) ou apenas volume morno/dissipando.
- **Fluxo de Liquidez (Agressão & DeFiLlama)**: delta líquido comprador vs vendedor nos últimos 200 trades, trades grandes e contexto de liquidez/DEX na DeFiLlama.
- **Atividade On-Chain (RPC)**: se houver dados RPC abaixo, comente grandes transações/saldos; caso contrário, informe brevemente que RPC on-chain não estava configurado.
- **Veredito de Microestrutura** (ex: acumulação, distribuição, armadilha/exaustão ou neutro)."""

    relatorio = extract_text(llm.invoke(prompt))
    log_agent("RASTREADOR", f"Relatório concluído | Fontes: {', '.join(fontes)}")
    summary = f"Order book e fluxo analisados para {', '.join(symbols)}" + (
        f" | On-chain: {', '.join(rpc_sources)}" if rpc_sources else ""
    )
    event = make_event("rastreador", "estacao_rastreador", "done", summary, short_source_label(fontes))
    return {
        "relatorio_baleias": relatorio,
        "fontes_dados": {"rastreador": fontes},
        "event_log": [event],
    }
