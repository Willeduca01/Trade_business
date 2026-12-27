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
from main import make_initial_state, save_report
from office_view import (
    build_live_payload,
    build_office_html,
    build_simulation_payload,
    build_stage_payload,
    load_office_assets,
)
from agents.reuniao import _parse_debate_json
from agents.leao import leao_node
from tools.db import is_db_configured, list_recent_runs, load_run_from_db, save_run_to_db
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
            if "array JSON" in prompt:
                return _FakeResponse(
                    '[{"agent":"radar","position":"Momentum","coin":"BIGTIME/USDT","quantity":100,"message":"Alta 24h forte."},'
                    '{"agent":"analista","position":"Técnico","coin":"BIGTIME/USDT","quantity":100,"message":"RSI saudável."},'
                    '{"agent":"rastreador","position":"Liquidez","coin":"BIGTIME/USDT","quantity":80,"message":"Suporte firme."},'
                    '{"agent":"leao","position":"Consenso","coin":"BIGTIME/USDT","quantity":80,"message":"Fechado em 80 un."}]'
                )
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

    # Verify US Streamlit Cloud fallback path (binance geo-blocked -> kraken /USD)
    with patch("agents.radar.EXCHANGE_FALLBACK_ORDER", ("kraken",)):
        kr_brl, kr_cands, _, kr_ex = fetch_top_candidates(budget=100, limit=5)
        assert kr_ex == "kraken" and len(kr_cands) >= 3 and kr_brl > 0
        kr_sym = kr_cands[0]["symbol"]
        kr_client = get_exchange("kraken")
        kr_tech = fetch_technical_snapshot(kr_client, kr_sym)
        assert kr_tech["rsi_14"] == kr_tech["rsi_14"]
        kr_whale = fetch_whale_snapshot(kr_client, kr_sym)
        assert 0.0 <= kr_whale["order_book"]["bid_share_pct"] <= 100.0
    print(f"[OK] Fallback Kraken (EUA): {len(kr_cands)} candidatas, {kr_sym} (RSI={kr_tech['rsi_14']})")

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

    # 4. Full parallel LangGraph execution with reuniao, event_log, fontes_dados, model routing & report file
    calls: list[str] = []

    def fake_get_llm(use_leao: bool = False):
        return _FakeLLM("leao" if use_leao else "worker", calls)

    with (
        patch.dict(os.environ, {"USE_MCP": "false", "EVM_RPC_URL": "", "SOLANA_RPC_URL": ""}, clear=False),
        patch("agents.radar.get_llm", side_effect=fake_get_llm),
        patch("agents.analista.get_llm", side_effect=fake_get_llm),
        patch("agents.rastreador.get_llm", side_effect=fake_get_llm),
        patch("agents.reuniao.get_llm", side_effect=fake_get_llm),
        patch("agents.leao.get_llm", side_effect=fake_get_llm),
        patch("agents.analista._fetch_coingecko_fundamentals", return_value={}),
    ):
        app = build_graph()
        state = app.invoke(make_initial_state(100))

    assert len(state["top_coins"]) == 3
    assert calls.count("worker") == 4 and calls.count("leao") == 1 and calls[-1] == "leao", f"Calls inesperadas: {calls}"
    assert len(state["debate_reuniao"]) == 4, f"Debate inesperado: {state['debate_reuniao']}"
    assert len(state["event_log"]) == 5, f"event_log inesperado: {state['event_log']}"

    # Verify fallback debate parser handles non-JSON LLM output gracefully
    fb_debate = _parse_debate_json("texto sem json nenhum", state["top_coins"], 100)
    assert len(fb_debate) == 4 and fb_debate[-1]["agent"] == "leao"

    # Verify live_stage payloads for real-time transitions during graph.stream()
    for stage_name in ("radar", "parallel", "reuniao", "leao"):
        sp = build_stage_payload(stage_name, state, completed_nodes=["radar"], budget=100)
        assert sp["mode"] == "live_stage" and sp["stage"] == stage_name
        sh = build_office_html(sp)
        assert "showLiveStage" in sh and "live_stage" in sh

    # Verify real agent sprites load as Base64 PNGs and zero-crash SVG fallback works if assets dir is empty
    bg_uri, sprite_uris, missing_real = load_office_assets()
    assert bg_uri.startswith("data:image/"), "Background URI inválida"
    for k in ("radar", "analista", "rastreador", "leao"):
        assert sprite_uris[k].startswith("data:image/png;base64,"), f"Sprite real ausente para {k}"
    with tempfile.TemporaryDirectory() as empty_assets:
        fb_bg, fb_sprites, fb_missing = load_office_assets(assets_dir=Path(empty_assets))
        assert fb_bg.startswith("data:image/svg+xml;base64,")
        assert len(fb_missing) == 5, f"Esperado 5 assets faltantes no fallback, obtido {fb_missing}"
        for k in ("radar", "analista", "rastreador", "leao"):
            assert fb_sprites[k].startswith("data:image/svg+xml;base64,")
        fb_html = build_office_html(build_live_payload(None, budget=100), assets_dir=Path(empty_assets))
        assert "Fallback SVG ativo" in fb_html

    # Verify office_view HTML generation for idle, live, and simulation + safe script escaping
    for payload in (
        build_live_payload(None, budget=100),
        build_live_payload({**state, "tese_final_leao": "teste </script><script>alert(1)</script>"}, budget=100),
        build_simulation_payload(budget=100),
    ):
        html = build_office_html(payload)
        for token in ("ROOM_COORDS", "WAYPOINTS", "team-bar", "btn-calib", 'id="actors-layer"', 'id="bubbles-layer"'):
            assert token in html, f"Estrutura esperada ausente no HTML: {token}"
        assert "</script><script>alert(1)" not in html, "JSON embutido não escapou </script>!"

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

    print(f"[OK] Grafo paralelo + reuniao + event_log + office_view, fontes_dados ({list(fontes.keys())}), roteamento {calls} e relatório verificados.")

    # Verify automatic fallback in leao_node when LEAO_MODEL hits 429 RESOURCE_EXHAUSTED
    class _QuotaFailLLM:
        def invoke(self, _prompt: str):
            raise RuntimeError("429 RESOURCE_EXHAUSTED: free_tier quota limit: 0 for gemini-4-carbon")

    fb_calls: list[str] = []

    class _SimpleFallbackLLM:
        def invoke(self, _prompt: str):
            return _FakeResponse("Tese fallback Free Tier OK.")

    def _quota_fake_llm_obj(use_leao: bool = False):
        if use_leao:
            fb_calls.append("leao_fail")
            return _QuotaFailLLM()
        fb_calls.append("worker_fallback")
        return _SimpleFallbackLLM()

    with (
        patch.dict(os.environ, {"WORKER_MODEL": "gemini-helium", "LEAO_MODEL": "gemini-4-carbon"}),
        patch("agents.leao.get_llm", side_effect=_quota_fake_llm_obj),
        patch("agents.leao.fetch_macro_context", return_value={}),
    ):
        fb_res = leao_node(state)
    assert fb_calls == ["leao_fail", "worker_fallback"], f"Fallback inesperado: {fb_calls}"
    assert "Tese fallback Free Tier OK." in fb_res["tese_final_leao"]
    print("[OK] Fallback automático 429 Free Tier do Leão verificado.")

    # 5. Supabase schema + tools/db.py (unconfigured no-op + mocked PostgREST round-trip)
    schema_path = Path(__file__).resolve().parent / "supabase" / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8").lower()
    for token in (
        "public.analysis_runs",
        "public.run_top_coins",
        "public.run_debate_messages",
        "public.run_events",
        "public.v_recent_runs",
        "enable row level security",
    ):
        assert token in schema_sql, f"Trecho ausente no schema.sql: {token}"

    with patch.dict(os.environ, {"SUPABASE_URL": "", "SUPABASE_SECRET_KEY": "", "SUPABASE_KEY": ""}):
        assert not is_db_configured()
        assert save_run_to_db(state, budget=100) is None
        assert list_recent_runs() == []

    seen_headers: list[dict[str, str]] = []
    mock_run_id = "11111111-1111-1111-1111-111111111111"

    class _DbResp:
        def __init__(self, data):
            self._data = data
            self.status_code = 200
            self.text = ""

        def raise_for_status(self):
            pass

        def json(self):
            return self._data

    def _fake_db_post(url, headers=None, json=None, timeout=10):
        seen_headers.append(dict(headers or {}))
        if url.endswith("/analysis_runs"):
            return _DbResp([{"id": mock_run_id}])
        return _DbResp([])

    def _fake_db_get(url, params=None, headers=None, timeout=10):
        seen_headers.append(dict(headers or {}))
        if url.endswith("/analysis_runs"):
            return _DbResp(
                [
                    {
                        "id": mock_run_id,
                        "created_at": "2026-12-27T11:40:00Z",
                        "budget_meta_moedas": 100,
                        "status": "completed",
                        "winner_coin": "BIGTIME/USDT",
                        "winner_quantity": 80,
                        "relatorio_radar": state["relatorio_radar"],
                        "relatorio_analista": state["relatorio_analista"],
                        "relatorio_baleias": state["relatorio_baleias"],
                        "tese_final_leao": state["tese_final_leao"],
                        "fontes_dados": state["fontes_dados"],
                    }
                ]
            )
        if url.endswith("/run_top_coins"):
            return _DbResp(state["top_coins"])
        if url.endswith("/run_debate_messages"):
            return _DbResp(state["debate_reuniao"])
        if url.endswith("/run_events"):
            return _DbResp(state["event_log"])
        return _DbResp([])

    with (
        patch.dict(os.environ, {"SUPABASE_URL": "https://mock.supabase.co", "SUPABASE_SECRET_KEY": "sb_secret_mock"}),
        patch("tools.db.requests.post", side_effect=_fake_db_post),
        patch("tools.db.requests.get", side_effect=_fake_db_get),
    ):
        assert save_run_to_db(state, budget=100) == mock_run_id
        assert len(list_recent_runs(limit=5)) == 1
        reloaded = load_run_from_db(mock_run_id)
        assert reloaded is not None
        assert reloaded["tese_final_leao"] == state["tese_final_leao"]
        assert len(reloaded["debate_reuniao"]) == len(state["debate_reuniao"])
        assert len(reloaded["event_log"]) == len(state["event_log"])

    assert seen_headers, "Nenhuma requisição DB mockada"
    for h in seen_headers:
        assert h.get("apikey") == "sb_secret_mock"
        assert h.get("Authorization") == "Bearer sb_secret_mock"
        assert "mozilla" not in h.get("User-Agent", "").lower()

    print("[OK] Schema Supabase e cliente tools/db.py (save/list/load + headers sb_secret_) verificados.")


if __name__ == "__main__":
    main()
