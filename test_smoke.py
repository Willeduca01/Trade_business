"""Smoke test: validates mcp_config + fallback, live direct APIs (Binance/pandas-ta,
yfinance, DeFiLlama, CoinGecko), EVM RPC + mocked Solana RPC, parallel LangGraph
execution with fontes_dados merging, model routing, and Markdown report saving."""

import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from agents import classify_source_tags, get_exchange
from agents.analista import fetch_technical_snapshot
from agents.radar import fetch_top_candidates
from agents.rastreador import fetch_whale_snapshot
from graph import build_graph
from main import save_report
from tools.market_apis import (
    fetch_coingecko_trending,
    fetch_defillama_liquidity_flow,
    fetch_defillama_protocol_health,
    fetch_macro_context,
)
from tools.mcp_client import load_mcp_config, query_mcp_servers
from tools.rpc_client import fetch_evm_onchain, fetch_onchain_whale_activity, fetch_solana_onchain


class _FakeResponse:
    def __init__(self, text: str):
        self.content = [{"type": "text", "text": text}]


class _FakeLLM:
    def __init__(self, role: str, calls: list[str]):
        self.role = role
        self.calls = calls

    def invoke(self, prompt: str):
        self.calls.append(self.role)
        if self.role == "worker":
            if "RADAR" in prompt:
                return _FakeResponse("TOP3: INVALID/USDT\nRelatório mock do Radar.")
            if "ANALISTA" in prompt:
                return _FakeResponse("Relatório mock do Analista.")
            if "RASTREADOR" in prompt:
                return _FakeResponse("Relatório mock do Rastreador.")
        if self.role == "leao":
            assert "Relatório mock do Radar." in prompt
            assert "Relatório mock do Analista." in prompt
            assert "Relatório mock do Rastreador." in prompt
            return _FakeResponse("## Tese Final Mock\nVencedora: mock.")
        raise AssertionError(f"Unexpected call role={self.role}")


def _fake_solana_post(url, json=None, timeout=10):
    method = (json or {}).get("method")

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            if method == "getSlot":
                return {"jsonrpc": "2.0", "id": 1, "result": 123456789}
            if method == "getBalance":
                return {"jsonrpc": "2.0", "id": 1, "result": {"value": 2_500_000_000}}
            if method == "getSignaturesForAddress":
                return {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": [{"signature": "sig_mock_1", "slot": 123456780, "err": None}],
                }
            raise AssertionError(f"Unexpected Solana RPC method: {method}")

    return _Resp()


def main() -> None:
    # 1. MCP config + graceful fallback when USE_MCP=true points to missing command
    cfg = load_mcp_config()
    for expected in ("ccxt-mcp", "coingecko-mcp", "tradingview-mcp", "whale-tracker-mcp"):
        assert expected in cfg, f"Servidor MCP ausente: {expected}"

    with patch.dict(os.environ, {"USE_MCP": "true", "MCP_TIMEOUT_SECONDS": "3"}):
        with tempfile.TemporaryDirectory() as tmp:
            bad_cfg = Path(tmp) / "mcp_config.json"
            bad_cfg.write_text(
                '{"mcpServers":{"broken":{"transport":"stdio","command":"comando_inexistente_xyz","args":[]}}}',
                encoding="utf-8",
            )
            ctx, srcs = query_mcp_servers(
                ["broken"],
                "teste",
                _FakeLLM("worker", []),
                "TESTE",
                config_path=bad_cfg,
            )
            assert ctx is None and srcs == [], "Fallback MCP deveria retornar (None, [])"
    print("[OK] mcp_config.json e fallback automático MCP verificados.")

    # 2. Live direct APIs: yfinance, DeFiLlama, CoinGecko trending, Binance + pandas-ta + orderbook
    macro = fetch_macro_context()
    assert "sp500" in macro and macro["sp500"]["ultimo"] > 0, f"Macro S&P 500 inválido: {macro}"
    assert "usd_brl" in macro and macro["usd_brl"]["ultimo"] > 0, f"Macro BRL=X inválido: {macro}"

    uni_health = fetch_defillama_protocol_health("UNI")
    assert uni_health and uni_health["tvl_usd"] > 0, f"DeFiLlama TVL inválido: {uni_health}"
    uni_flow = fetch_defillama_liquidity_flow("UNI")
    assert uni_flow and uni_flow.get("mercado_dex_24h_usd", 0) > 0, f"DeFiLlama DEX inválido: {uni_flow}"

    trending = fetch_coingecko_trending(limit=5)
    print(
        f"[OK] APIs diretas: ^GSPC={macro['sp500']['ultimo']}, BRL=X={macro['usd_brl']['ultimo']}, "
        f"DeFiLlama UNI TVL=${uni_health['tvl_usd']:,.0f}, CoinGecko trending={len(trending)} itens."
    )

    usdt_brl, candidates, brl_source, exchange_id = fetch_top_candidates(budget=100, limit=10)
    assert usdt_brl > 0 and len(candidates) >= 3
    sample_symbol = candidates[0]["symbol"]
    exchange = get_exchange(exchange_id)
    tech = fetch_technical_snapshot(exchange, sample_symbol)
    for key in ("rsi_14", "ema_20", "ema_50", "volume_sma_20"):
        assert tech[key] == tech[key], f"{key} retornou NaN"

    # Parity check between pandas-ta and pure-pandas fallback (used on Python 3.14+)
    with patch("agents.analista.ta", None):
        tech_pd = fetch_technical_snapshot(exchange, sample_symbol)
    assert abs(tech["rsi_14"] - tech_pd["rsi_14"]) < 0.05, f"RSI divergiu: {tech['rsi_14']} vs {tech_pd['rsi_14']}"
    assert abs(tech["ema_20"] - tech_pd["ema_20"]) <= max(0.01, tech["ema_20"] * 0.001)
    assert abs(tech["ema_50"] - tech_pd["ema_50"]) <= max(0.01, tech["ema_50"] * 0.001)

    whale = fetch_whale_snapshot(exchange, sample_symbol)
    assert 0.0 <= whale["order_book"]["bid_share_pct"] <= 100.0
    print(f"[OK] {exchange_id}/pandas-ta+fallback/orderbook: {sample_symbol} (RSI={tech['rsi_14']}/{tech_pd['rsi_14']}, USD/BRL={usdt_brl:.4f} via {brl_source})")

    # 3. RPC layer: unconfigured -> (None, []), live EVM public RPC, mocked Solana RPC
    with patch.dict(os.environ, {"EVM_RPC_URL": "", "SOLANA_RPC_URL": ""}, clear=False):
        rpc_data, rpc_srcs = fetch_onchain_whale_activity()
        assert rpc_data is None and rpc_srcs == []

    evm = fetch_evm_onchain("https://ethereum-rpc.publicnode.com", watch_addresses=[], min_eth=50.0)
    assert evm["block_number"] > 0

    with patch("tools.rpc_client.requests.post", side_effect=_fake_solana_post):
        sol = fetch_solana_onchain("https://fake.solana.rpc", watch_addresses=["So11111111111111111111111111111111111111112"])
    assert sol["slot"] == 123456789
    assert sol["watched_wallets"][0]["balance_sol"] == 2.5
    assert sol["watched_wallets"][0]["recent_signatures"][0]["signature"] == "sig_mock_1"
    print(f"[OK] Camada RPC: EVM bloco #{evm['block_number']} (ao vivo) + Solana mock verificados.")

    # 4. Full parallel LangGraph execution with fontes_dados merging + model routing + report file
    calls: list[str] = []

    def fake_get_llm(use_leao: bool = False):
        return _FakeLLM("leao" if use_leao else "worker", calls)

    with (
        patch.dict(os.environ, {"USE_MCP": "false", "EVM_RPC_URL": "", "SOLANA_RPC_URL": ""}, clear=False),
        patch("agents.radar.get_llm", side_effect=fake_get_llm),
        patch("agents.analista.get_llm", side_effect=fake_get_llm),
        patch("agents.rastreador.get_llm", side_effect=fake_get_llm),
        patch("agents.leao.get_llm", side_effect=fake_get_llm),
        patch("agents.analista._fetch_coingecko_fundamentals", return_value={}),
    ):
        app = build_graph()
        state = app.invoke(
            {
                "budget_meta_moedas": 100,
                "top_coins": [],
                "relatorio_radar": "",
                "relatorio_analista": "",
                "relatorio_baleias": "",
                "tese_final_leao": "",
                "fontes_dados": {},
            }
        )

    assert len(state["top_coins"]) == 3
    assert calls.count("worker") == 3 and calls.count("leao") == 1 and calls[-1] == "leao"
    fontes = state["fontes_dados"]
    for agent_key in ("radar", "analista", "rastreador", "leao"):
        assert agent_key in fontes and len(fontes[agent_key]) > 0, f"fontes_dados ausente para {agent_key}: {fontes}"
    assert classify_source_tags(["MCP (ccxt-mcp)", "API direta (yfinance)", "RPC (EVM)"]) == [
        "MCP",
        "API direta",
        "RPC",
    ]

    with tempfile.TemporaryDirectory() as tmp:
        saved = save_report(state["tese_final_leao"], budget=100, fontes_dados=fontes, reports_dir=Path(tmp))
        content = saved.read_text(encoding="utf-8")
        assert "Fontes de dados por agente:" in content
        assert "Tese Final Mock" in content

    print(f"[OK] Grafo paralelo, fontes_dados ({list(fontes.keys())}), roteamento {calls} e relatório verificados.")


if __name__ == "__main__":
    main()
