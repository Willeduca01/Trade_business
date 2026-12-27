import json
import re
from typing import Any

import requests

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
from tools.market_apis import fetch_brl_rate_yfinance, fetch_coingecko_trending
from tools.mcp_client import query_mcp_servers

STABLE_AND_FIAT_BASES = {
    "USDC",
    "FDUSD",
    "TUSD",
    "USDP",
    "DAI",
    "BUSD",
    "EUR",
    "TRY",
    "BRL",
    "EURI",
    "USDE",
    "RLUSD",
    "AEUR",
    "USD1",
    "XUSD",
}
LEVERAGED_SUFFIXES = ("UP", "DOWN", "BULL", "BEAR")
MIN_QUOTE_VOLUME_USDT = 1_000_000.0
TOP_CANDIDATES_LIMIT = 10
EXCHANGE_FALLBACK_ORDER = ("binance", "binanceus", "kraken")


def _get_usdt_brl_rate(tickers: dict[str, Any]) -> tuple[float, str]:
    yf_rate = fetch_brl_rate_yfinance()
    if yf_rate and yf_rate > 0:
        return float(yf_rate), "yfinance (BRL=X)"

    usdt_brl = tickers.get("USDT/BRL", {})
    last = usdt_brl.get("last")
    if last and last > 0:
        return float(last), "ccxt (USDT/BRL)"

    try:
        resp = requests.get(
            "https://api.coingecko.com/api/v3/simple/price",
            params={"ids": "tether", "vs_currencies": "brl"},
            timeout=8,
        )
        resp.raise_for_status()
        rate = resp.json().get("tether", {}).get("brl")
        if rate and rate > 0:
            return float(rate), "CoinGecko (USDT/BRL)"
    except Exception as exc:
        log_agent("RADAR", f"Aviso: fallback USDT/BRL falhou ({exc}).")
    raise RuntimeError("Não foi possível obter a cotação USD/BRL via yfinance, exchange ou CoinGecko.")


def _ticker_metrics(ticker: dict[str, Any]) -> tuple[float, float, float] | None:
    price = ticker.get("last")
    if price is None or float(price) <= 0:
        return None
    price_f = float(price)

    pct = ticker.get("percentage")
    if pct is None:
        open_price = ticker.get("open")
        if open_price and float(open_price) > 0:
            pct = ((price_f - float(open_price)) / float(open_price)) * 100.0
        else:
            return None

    quote_vol = ticker.get("quoteVolume")
    if quote_vol is None:
        base_vol = ticker.get("baseVolume")
        if base_vol is None:
            return None
        quote_vol = float(base_vol) * price_f

    return price_f, float(pct), float(quote_vol)


def _is_valid_spot_candidate(symbol: str, ticker: dict[str, Any]) -> bool:
    if not symbol.endswith("/USDT"):
        return False
    base = symbol.split("/", 1)[0]
    if base in STABLE_AND_FIAT_BASES:
        return False
    if any(base.endswith(suffix) and len(base) > len(suffix) for suffix in LEVERAGED_SUFFIXES):
        return False

    metrics = _ticker_metrics(ticker)
    if metrics is None:
        return False
    price_f, _, quote_vol = metrics
    return price_f > 0 and quote_vol >= MIN_QUOTE_VOLUME_USDT


def fetch_top_candidates(
    budget: int,
    limit: int = TOP_CANDIDATES_LIMIT,
) -> tuple[float, list[dict[str, Any]], str, str]:
    tickers: dict[str, Any] = {}
    exchange_id = ""
    last_error: Exception | None = None

    for candidate_ex in EXCHANGE_FALLBACK_ORDER:
        try:
            exchange = get_exchange(candidate_ex)
            tickers = exchange.fetch_tickers()
            exchange_id = candidate_ex
            break
        except Exception as exc:
            last_error = exc
            log_agent("RADAR", f"Exchange '{candidate_ex}' indisponível ({exc}). Tentando fallback...")

    if not exchange_id:
        raise RuntimeError(f"Nenhuma exchange pública acessível ({last_error}).")

    usdt_brl, brl_source = _get_usdt_brl_rate(tickers)

    rows: list[dict[str, Any]] = []
    for symbol, ticker in tickers.items():
        if not _is_valid_spot_candidate(symbol, ticker):
            continue
        price_usdt, pct_24h, quote_vol = _ticker_metrics(ticker)  # type: ignore[misc]
        price_brl = price_usdt * usdt_brl
        rows.append(
            {
                "symbol": symbol,
                "base": symbol.split("/", 1)[0],
                "exchange": exchange_id,
                "price_usdt": price_usdt,
                "price_brl": price_brl,
                "custo_meta_usdt": price_usdt * budget,
                "custo_meta_brl": price_brl * budget,
                "change_24h_pct": pct_24h,
                "volume_24h_usdt": quote_vol,
            }
        )

    rows.sort(key=lambda item: item["change_24h_pct"], reverse=True)
    if len(rows) < 3:
        raise RuntimeError(f"Apenas {len(rows)} candidatas elegíveis encontradas em {exchange_id}.")
    return usdt_brl, rows[:limit], brl_source, exchange_id


def _parse_top3(text: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_symbol = {item["symbol"].upper(): item for item in candidates}
    selected: list[dict[str, Any]] = []

    match = re.search(r"TOP3:\s*(.+)", text, flags=re.IGNORECASE)
    if match:
        tokens = re.split(r"[,;\s]+", match.group(1).strip())
        for token in tokens:
            sym = token.strip("`*.,()[]").upper()
            if sym in by_symbol and by_symbol[sym] not in selected:
                selected.append(by_symbol[sym])
            if len(selected) == 3:
                break

    for item in candidates:
        if len(selected) == 3:
            break
        if item not in selected:
            selected.append(item)

    return selected


def radar_node(state: AgentState) -> dict[str, Any]:
    budget = int(state.get("budget_meta_moedas", 100))
    log_agent("RADAR", f"Iniciando varredura 24h na Binance (modelo: {get_model_name(False)}, meta: {budget} un.)...")

    llm = get_llm(use_leao=False)
    fontes: list[str] = []

    mcp_context, mcp_sources = query_mcp_servers(
        server_names=["ccxt-mcp", "coingecko-mcp"],
        task_prompt=(
            "Consulte rapidamente moedas em alta (trending) e destaques de market cap/volume 24h "
            "para apoiar a triagem de criptomoedas. Retorne um resumo objetivo com símbolos e números."
        ),
        llm=llm,
        agent_name="RADAR",
    )
    fontes.extend(mcp_sources)

    usdt_brl, candidates, brl_source, exchange_id = fetch_top_candidates(budget=budget)
    fontes.append(f"API direta (ccxt {exchange_id})")
    fontes.append(f"API direta ({brl_source})")

    trending = fetch_coingecko_trending(limit=10)
    if trending:
        fontes.append("API direta (CoinGecko trending)")

    log_agent("RADAR", f"USD/BRL = {usdt_brl:.4f} via {brl_source} | Exchange: {exchange_id}. Top {len(candidates)} candidatas coletadas.")

    payload = json.dumps(candidates, indent=2, ensure_ascii=False)
    trending_block = (
        f"\nMoedas em alta (CoinGecko trending):\n```json\n{json.dumps(trending, indent=2, ensure_ascii=False)}\n```"
        if trending
        else ""
    )
    mcp_block = f"\nContexto complementar coletado via MCP:\n{mcp_context}\n" if mcp_context else ""

    prompt = f"""Você é o agente RADAR de uma mesa de análise quantitativa de criptomoedas.
Meta do investidor: acumular exatamente **{budget} unidades** de uma moeda.
Cotação de referência: 1 USD/USDT = R$ {usdt_brl:.4f} (fonte: {brl_source}).

Abaixo estão as {len(candidates)} moedas spot /USDT com maior alta nas últimas 24h na Binance (volume >= 1M USDT, sem stablecoins nem tokens alavancados):
```json
{payload}
```
{trending_block}{mcp_block}
Sua tarefa:
1. Na **primeira linha** da sua resposta, escreva exatamente no formato:
`TOP3: SIMBOLO1/USDT, SIMBOLO2/USDT, SIMBOLO3/USDT`
Escolhendo as 3 melhores candidatas equilibrando alta 24h, liquidez (volume 24h), destaque trending (se coincidir) e viabilidade de custo para acumular {budget} unidades.
2. Logo abaixo, escreva um relatório conciso em Markdown (pt-BR) contendo:
   - Uma tabela com as 10 candidatas (Símbolo, Preço USDT, Alta 24h %, Volume 24h USDT, Custo p/ {budget} un. em USDT e BRL).
   - A justificativa objetiva de por que as 3 moedas escolhidas avançam para análise profunda.
Não invente números além dos fornecidos."""

    relatorio = extract_text(llm.invoke(prompt))
    top_3 = _parse_top3(relatorio, candidates)

    log_agent("RADAR", f"Top 3 selecionadas: {', '.join(c['symbol'] for c in top_3)} | Fontes: {', '.join(fontes)}")
    summary = f"Top 3: {', '.join(c['symbol'] for c in top_3)} | USD/BRL R$ {usdt_brl:.4f} ({exchange_id})"
    event = make_event("radar", "estacao_radar", "done", summary, short_source_label(fontes))
    return {
        "top_coins": top_3,
        "relatorio_radar": relatorio,
        "fontes_dados": {"radar": fontes},
        "event_log": [event],
    }
