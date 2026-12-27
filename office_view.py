import json
import re
from typing import Any

import streamlit.components.v1 as components

from agents import short_source_label

AGENT_META: dict[str, dict[str, str]] = {
    "radar": {"name": "Radar", "color": "#22c55e", "short": "RD", "room": "estacao_radar"},
    "analista": {"name": "Analista", "color": "#06b6d4", "short": "AN", "room": "estacao_analista"},
    "rastreador": {"name": "Rastreador", "color": "#8b5cf6", "short": "RS", "room": "estacao_rastreador"},
    "leao": {"name": "Leão", "color": "#f59e0b", "short": "LE", "room": "estacao_leao"},
}


def _extract_winner_and_qty(result: dict[str, Any], budget: int) -> tuple[str, int, str]:
    debate = result.get("debate_reuniao") or []
    tese = str(result.get("tese_final_leao") or "")
    top_coins = result.get("top_coins") or []

    coin = ""
    qty = budget

    # Prefer the final turn from leao in the meeting debate
    for turn in reversed(debate):
        if isinstance(turn, dict) and turn.get("coin"):
            coin = str(turn["coin"]).strip().upper()
            try:
                qty = max(1, int(turn.get("quantity") or budget))
            except (TypeError, ValueError):
                qty = budget
            break

    # Cross-check if the final thesis explicitly mentions one of the top coins first
    if not coin and tese:
        for item in top_coins:
            sym = str(item.get("symbol", "")).upper()
            if sym and sym in tese.upper():
                coin = sym
                break

    if not coin and top_coins:
        coin = str(top_coins[0].get("symbol", "—")).upper()

    if not coin:
        coin = "AGUARDANDO"

    summary_line = ""
    for line in tese.splitlines():
        clean = re.sub(r"[#*_`>]+", "", line).strip()
        if len(clean) >= 24:
            summary_line = clean[:140] + ("..." if len(clean) > 140 else "")
            break
    if not summary_line:
        summary_line = f"Meta analisada: {budget} un."

    return coin, qty, summary_line


def build_simulation_payload(budget: int = 100) -> dict[str, Any]:
    partial_qty = max(1, int(round(budget * 0.75)))
    top_coins = [
        {"symbol": "SOL/USDT", "change_24h_pct": 11.4, "price_usdt": 182.5, "custo_meta_brl": round(budget * 182.5 * 5.65, 2)},
        {"symbol": "SUI/USDT", "change_24h_pct": 8.9, "price_usdt": 3.42, "custo_meta_brl": round(budget * 3.42 * 5.65, 2)},
        {"symbol": "AAVE/USDT", "change_24h_pct": 6.2, "price_usdt": 248.1, "custo_meta_brl": round(budget * 248.1 * 5.65, 2)},
    ]
    debate = [
        {
            "agent": "radar",
            "position": "Momentum",
            "coin": "SUI/USDT",
            "quantity": budget,
            "message": f"SUI/USDT tem custo viável para {budget} un. e subiu +8.9% com volume forte nas últimas 24h.",
            "timestamp": "11:12:04",
        },
        {
            "agent": "analista",
            "position": "Técnico + TVL",
            "coin": "SUI/USDT",
            "quantity": budget,
            "message": "RSI 14 em 58 (saudável), EMA 20 acima da EMA 50 e TVL em alta na DeFiLlama (+4.1% no dia).",
            "timestamp": "11:12:09",
        },
        {
            "agent": "rastreador",
            "position": "Liquidez",
            "coin": "SUI/USDT",
            "quantity": partial_qty,
            "message": f"Baleias montaram suporte em -1.8%. Sugiro iniciar com {partial_qty} un. para evitar parede de venda acima.",
            "timestamp": "11:12:14",
        },
        {
            "agent": "leao",
            "position": "Consenso",
            "coin": "SUI/USDT",
            "quantity": partial_qty,
            "message": f"Fechado: SUI/USDT com entrada inicial de {partial_qty} un. e reserva para completar {budget} un. em pullback.",
            "timestamp": "11:12:19",
        },
    ]
    reports = {
        "radar": "SIMULAÇÃO • Top 3 triadas: SOL/USDT (+11.4%), SUI/USDT (+8.9%) e AAVE/USDT (+6.2%). USD/BRL referência: R$ 5.6500.",
        "analista": "SIMULAÇÃO • SUI/USDT: RSI 14 = 58.2 (zona saudável), EMA 20 > EMA 50, TVL DeFiLlama +4.1% (24h). SOL esticado (RSI 71).",
        "rastreador": "SIMULAÇÃO • SUI/USDT: bid share 61.4%, parede de compra 6.2x mediana em -1.8%, delta agressor positivo nos últimos 200 trades.",
        "leao": (
            f"SIMULAÇÃO • Veredito Final: SUI/USDT ({partial_qty} un. iniciais rumo à meta de {budget} un.). "
            "Macro neutro (S&P 500 +0.3%, USD/BRL estável). Risco principal: perda do suporte da EMA 20."
        ),
    }
    return {
        "mode": "simulation",
        "budget": budget,
        "winner": {"coin": "SUI/USDT", "quantity": partial_qty, "summary": f"Entrada escalonada: {partial_qty}/{budget} un."},
        "top_coins": top_coins,
        "debate": debate,
        "sources": {
            "radar": "API",
            "analista": "MCP + API",
            "rastreador": "API + RPC",
            "leao": "API",
        },
        "source_details": {
            "radar": ["API direta (ccxt binance)", "API direta (yfinance BRL=X)", "API direta (CoinGecko trending)"],
            "analista": ["MCP (tradingview-mcp)", "API direta (pandas-ta)", "API direta (DeFiLlama TVL)"],
            "rastreador": ["API direta (ccxt Order Book)", "API direta (DeFiLlama Liquidez)", "RPC (EVM)"],
            "leao": ["API direta (yfinance: ^GSPC, BRL=X)"],
        },
        "reports": reports,
        "event_log": [
            {"agent": "radar", "room": "estacao_radar", "status": "done", "summary": "Top 3: SOL/USDT, SUI/USDT, AAVE/USDT", "source": "API", "timestamp": "11:12:01"},
            {"agent": "analista", "room": "estacao_analista", "status": "done", "summary": "SUI com RSI 58 e TVL crescente.", "source": "MCP + API", "timestamp": "11:12:03"},
            {"agent": "rastreador", "room": "estacao_rastreador", "status": "done", "summary": "Suporte de baleias e fluxo comprador.", "source": "API + RPC", "timestamp": "11:12:03"},
            {"agent": "reuniao", "room": "sala_reunioes", "status": "meeting", "summary": f"Consenso: SUI/USDT ({partial_qty} un.)", "source": "Interno", "timestamp": "11:12:19"},
            {"agent": "leao", "room": "estacao_leao", "status": "done", "summary": f"Tese final: SUI/USDT ({partial_qty} un.)", "source": "API", "timestamp": "11:12:24"},
        ],
        "error": None,
    }


def build_live_payload(
    result: dict[str, Any] | None,
    budget: int = 100,
    error_info: dict[str, str] | None = None,
) -> dict[str, Any]:
    sim_data = build_simulation_payload(budget=budget)
    if not result and not error_info:
        return {
            "mode": "idle",
            "budget": budget,
            "winner": {"coin": "AGUARDANDO", "quantity": budget, "summary": "Clique em Executar Análise ou Simular Escritório"},
            "top_coins": [],
            "debate": [],
            "sources": {"radar": "—", "analista": "—", "rastreador": "—", "leao": "—"},
            "source_details": {"radar": [], "analista": [], "rastreador": [], "leao": []},
            "reports": {
                "radar": "Aguardando início da rodada na Sala de Descanso.",
                "analista": "Aguardando Top 3 do Radar para calcular RSI/EMA/TVL.",
                "rastreador": "Aguardando Top 3 do Radar para analisar order book e baleias.",
                "leao": "Aguardando relatórios e consenso da Sala de Reuniões.",
            },
            "event_log": [],
            "error": None,
            "simulation": sim_data,
        }

    if error_info and not result:
        return {
            "mode": "error",
            "budget": budget,
            "winner": {"coin": "ERRO", "quantity": budget, "summary": error_info.get("message", "Falha na execução")},
            "top_coins": [],
            "debate": [],
            "sources": {"radar": "—", "analista": "—", "rastreador": "—", "leao": "—"},
            "source_details": {"radar": [], "analista": [], "rastreador": [], "leao": []},
            "reports": {
                "radar": "Sem relatório concluído.",
                "analista": "Sem relatório concluído.",
                "rastreador": "Sem relatório concluído.",
                "leao": "Execução interrompida antes da decisão final.",
            },
            "event_log": [],
            "error": error_info,
            "simulation": sim_data,
        }

    res = result or {}
    fontes_raw = res.get("fontes_dados") or {}
    sources_short = {
        key: (short_source_label(fontes_raw.get(key, [])) if fontes_raw.get(key) else "API")
        for key in AGENT_META
    }
    coin, qty, summary_line = _extract_winner_and_qty(res, budget)

    debate_raw = res.get("debate_reuniao") or []
    debate_clean = [
        {
            "agent": str(item.get("agent", "leao")).lower(),
            "position": str(item.get("position", "Análise")),
            "coin": str(item.get("coin", coin)),
            "quantity": int(item.get("quantity") or budget),
            "message": str(item.get("message", "")),
            "timestamp": str(item.get("timestamp", "")),
        }
        for item in debate_raw
        if isinstance(item, dict)
    ]

    return {
        "mode": "error" if error_info else "live",
        "budget": budget,
        "winner": {"coin": coin, "quantity": qty, "summary": summary_line},
        "top_coins": res.get("top_coins") or [],
        "debate": debate_clean,
        "sources": sources_short,
        "source_details": {key: list(fontes_raw.get(key, [])) for key in AGENT_META},
        "reports": {
            "radar": str(res.get("relatorio_radar") or "Sem relatório."),
            "analista": str(res.get("relatorio_analista") or "Sem relatório."),
            "rastreador": str(res.get("relatorio_baleias") or "Sem relatório."),
            "leao": str(res.get("tese_final_leao") or "Sem tese final."),
        },
        "event_log": list(res.get("event_log") or []),
        "error": error_info,
        "simulation": sim_data,
    }


def build_stage_payload(
    stage: str,
    accumulated: dict[str, Any],
    completed_nodes: list[str],
    budget: int = 100,
    prev_positions: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Builds a live_stage payload so agents visibly walk & emit particles during graph.stream()."""
    base = build_live_payload(accumulated, budget=budget, error_info=None)
    done = set(completed_nodes)
    top_coins = accumulated.get("top_coins") or []
    top_label = ", ".join(str(c.get("symbol", "")) for c in top_coins[:3] if c.get("symbol")) or "Top 3"
    debate = accumulated.get("debate_reuniao") or []
    consensus_coin = str(debate[-1].get("coin", "")).upper() if debate else ""
    consensus_qty = int(debate[-1].get("quantity") or budget) if debate else budget

    prev = dict(
        prev_positions
        or {"radar": "home", "analista": "home", "rastreador": "home", "leao": "home"}
    )

    if stage == "radar":
        phase_label = "Ao vivo • 1/4 Radar varrendo mercado 24h..."
        active_rooms = ["estacao_radar"]
        flowing_tracks = ["track-lounge-radar"]
        screen = {"coin": "EM ANÁLISE", "sub": "Radar buscando Top 3..."}
        agents_live = {
            "radar": {"status": "working", "pos": "work", "bubble": "Varrendo altas 24h e custo em BRL..."},
            "analista": {"status": "idle", "pos": "home", "bubble": ""},
            "rastreador": {"status": "idle", "pos": "home", "bubble": ""},
            "leao": {"status": "idle", "pos": "home", "bubble": ""},
        }
    elif stage == "parallel":
        phase_label = "Ao vivo • 2/4 Analista || Rastreador em paralelo..."
        active_rooms = []
        flowing_tracks = []
        if "analista" not in done:
            active_rooms.append("estacao_analista")
            flowing_tracks.append("track-radar-analista")
        if "rastreador" not in done:
            active_rooms.append("estacao_rastreador")
            flowing_tracks.append("track-radar-rastreador")
        screen = {"coin": "EM ANÁLISE", "sub": f"Top 3: {top_label}"}
        agents_live = {
            "radar": {"status": "done", "pos": "home", "bubble": f"Enviadas: {top_label}"},
            "analista": (
                {"status": "done", "pos": "home", "bubble": "Indicadores prontos!"}
                if "analista" in done
                else {"status": "working", "pos": "work", "bubble": "Calculando RSI 14, EMA 20/50 e TVL..."}
            ),
            "rastreador": (
                {"status": "done", "pos": "home", "bubble": "Order book pronto!"}
                if "rastreador" in done
                else {"status": "working", "pos": "work", "bubble": "Rastreando order book e baleias..."}
            ),
            "leao": {"status": "idle", "pos": "home", "bubble": ""},
        }
    elif stage == "reuniao":
        phase_label = "Ao vivo • 3/4 Comitê debatendo na Sala de Reuniões..."
        active_rooms = ["sala_reunioes"]
        flowing_tracks = ["track-analista-reuniao", "track-rastreador-reuniao"]
        screen = {"coin": "REUNIÃO", "sub": "Debate em andamento..."}
        agents_live = {
            "radar": {"status": "meeting", "pos": "meeting", "bubble": f"Defendendo {top_label}"},
            "analista": {"status": "meeting", "pos": "meeting", "bubble": "Cruzando RSI, EMA e TVL..."},
            "rastreador": {"status": "meeting", "pos": "meeting", "bubble": "Avaliando liquidez e baleias..."},
            "leao": {"status": "meeting", "pos": "meeting", "bubble": "Buscando consenso de compra..."},
        }
    else:  # "leao"
        phase_label = "Ao vivo • 4/4 Leão consolidando a tese final..."
        active_rooms = ["estacao_leao"]
        flowing_tracks = ["track-reuniao-leao"]
        screen = {
            "coin": consensus_coin or "DECIDINDO",
            "sub": f"Consolidando tese ({consensus_qty} un.)..." if consensus_coin else "Redigindo tese final...",
        }
        agents_live = {
            "radar": {"status": "done", "pos": "home", "bubble": ""},
            "analista": {"status": "done", "pos": "home", "bubble": ""},
            "rastreador": {"status": "done", "pos": "home", "bubble": ""},
            "leao": {
                "status": "working",
                "pos": "work",
                "bubble": (
                    f"Redigindo tese final: {consensus_coin} ({consensus_qty} un.)..."
                    if consensus_coin
                    else "Consolidando relatórios + macro..."
                ),
            },
        }

    base["mode"] = "live_stage"
    base["stage"] = stage
    base["phase_label"] = phase_label
    base["active_rooms"] = active_rooms
    base["flowing_tracks"] = flowing_tracks
    base["screen"] = screen
    base["prev_positions"] = prev
    base["agents_live"] = agents_live
    return base


def build_office_html(payload: dict[str, Any]) -> str:
    # Escape closing script sequences safely before embedding JSON in <script>
    payload_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<style>
  :root {{
    color-scheme: only dark;
    --bg: #0b101b;
    --panel: rgba(15, 23, 42, 0.88);
    --panel-border: rgba(148, 163, 184, 0.22);
    --text: #e2e8f0;
    --muted: #94a3b8;
    --radar: #22c55e;
    --analista: #06b6d4;
    --rastreador: #8b5cf6;
    --leao: #f59e0b;
    --reuniao: #38bdf8;
    --error: #ef4444;
  }}

  * {{ box-sizing: border-box; }}

  html, body {{
    margin: 0;
    padding: 0;
    width: 100%;
    height: 100%;
    background: var(--bg);
    color: var(--text);
    font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    overflow: hidden;
  }}

  .shell {{
    display: flex;
    flex-direction: column;
    height: 100%;
    width: 100%;
    background: radial-gradient(circle at 50% 0%, rgba(56, 189, 248, 0.08), transparent 45%), var(--bg);
    border: 1px solid rgba(148, 163, 184, 0.14);
    border-radius: 14px;
    overflow: hidden;
  }}

  .topbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 8px 14px;
    background: rgba(11, 16, 27, 0.92);
    border-bottom: 1px solid rgba(148, 163, 184, 0.14);
    flex-shrink: 0;
    flex-wrap: wrap;
  }}

  .brand {{
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }}

  .brand-title {{
    font-size: 14px;
    font-weight: 700;
    letter-spacing: 0.2px;
    color: #e0f2fe;
    white-space: nowrap;
  }}

  .phase-pill {{
    font-size: 11px;
    font-weight: 600;
    padding: 3px 9px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.14);
    border: 1px solid rgba(56, 189, 248, 0.35);
    color: #7dd3fc;
    white-space: nowrap;
  }}

  .controls {{
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
  }}

  button.ctrl {{
    appearance: none;
    border: 1px solid rgba(148, 163, 184, 0.25);
    background: rgba(30, 41, 59, 0.72);
    color: var(--text);
    font-size: 11px;
    font-weight: 600;
    padding: 5px 10px;
    border-radius: 8px;
    cursor: pointer;
    transition: background 0.15s ease, border-color 0.15s ease;
  }}

  button.ctrl:hover {{
    background: rgba(51, 65, 85, 0.9);
    border-color: rgba(148, 163, 184, 0.5);
  }}

  button.ctrl.sim {{
    background: rgba(245, 158, 11, 0.16);
    border-color: rgba(245, 158, 11, 0.45);
    color: #fde68a;
  }}

  button.ctrl.sim:hover {{
    background: rgba(245, 158, 11, 0.28);
  }}

  button.ctrl.active {{
    background: rgba(6, 182, 212, 0.24);
    border-color: #06b6d4;
    color: #a5f3fc;
  }}

  .stage {{
    position: relative;
    flex: 1;
    min-height: 0;
    width: 100%;
    overflow: hidden;
  }}

  svg.office-svg {{
    width: 100%;
    height: 100%;
    display: block;
    user-select: none;
  }}

  .room-group {{
    cursor: pointer;
    transition: filter 0.25s ease;
  }}

  .room-group:hover {{
    filter: brightness(1.16);
  }}

  .room-ring {{
    fill: none;
    stroke-width: 2.2;
    opacity: 0;
    transition: opacity 0.3s ease;
  }}

  .room-group.is-active .room-ring {{
    opacity: 0.95;
    animation: pulseRing 1.7s ease-in-out infinite;
  }}

  .room-group.is-error .room-floor {{
    stroke: var(--error) !important;
    stroke-width: 3 !important;
    filter: drop-shadow(0 0 12px rgba(239, 68, 68, 0.75));
  }}

  .data-track {{
    fill: none;
    stroke-width: 2;
    stroke-dasharray: 6 7;
    opacity: 0.32;
    transition: opacity 0.3s ease, stroke-width 0.3s ease;
  }}

  .data-track.is-flowing {{
    opacity: 0.95;
    stroke-width: 2.8;
    animation: dashFlow 0.95s linear infinite;
  }}

  .holo-coin {{
    animation: floatCoin 2.6s ease-in-out infinite;
    transform-origin: center;
  }}

  /* Native SVG avatars locked 1:1 to viewBox="0 0 1200 600" */
  .svg-avatar {{
    cursor: pointer;
    outline: none;
    transition: transform 1.05s cubic-bezier(0.22, 1, 0.36, 1);
  }}

  .svg-avatar:focus-visible .svg-avatar-circle {{
    stroke: #7dd3fc;
    stroke-width: 3.5;
  }}

  .svg-avatar.is-working .svg-avatar-body {{
    animation: bobbing 1.15s ease-in-out infinite;
  }}

  .svg-avatar-init {{
    font-size: 10.5px;
    font-weight: 800;
    fill: #0b101b;
    pointer-events: none;
  }}

  .svg-avatar-tag-text {{
    font-size: 9px;
    font-weight: 700;
    fill: #f8fafc;
    pointer-events: none;
  }}

  .svg-bubble-fo {{
    overflow: visible;
    pointer-events: none;
  }}

  .bubble {{
    width: 100%;
    padding: 6px 9px;
    border-radius: 10px;
    background: rgba(15, 23, 42, 0.96);
    border: 1px solid rgba(148, 163, 184, 0.38);
    color: #f1f5f9;
    font-size: 10.5px;
    line-height: 1.3;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.55);
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.25s ease, transform 0.25s ease;
    transform: translateY(4px);
    text-align: left;
    white-space: normal;
  }}

  .bubble.is-visible {{
    opacity: 1;
    transform: translateY(0);
  }}

  .bubble-speaker {{
    font-weight: 700;
    font-size: 9.5px;
    margin-bottom: 2px;
    text-transform: uppercase;
    letter-spacing: 0.4px;
  }}

  /* Compact mini status panel bottom-right */
  .mini-panel {{
    position: absolute;
    right: 12px;
    bottom: 12px;
    width: 230px;
    background: rgba(15, 23, 42, 0.86);
    backdrop-filter: blur(8px);
    border: 1px solid var(--panel-border);
    border-radius: 12px;
    padding: 8px;
    display: flex;
    flex-direction: column;
    gap: 5px;
    z-index: 10;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45);
  }}

  .mini-row {{
    display: grid;
    grid-template-columns: 22px 1fr auto;
    align-items: center;
    gap: 7px;
    padding: 5px 6px;
    border-radius: 8px;
    border: 1px solid transparent;
    background: rgba(30, 41, 59, 0.48);
    color: var(--text);
    cursor: pointer;
    text-align: left;
    width: 100%;
    transition: background 0.15s ease, border-color 0.15s ease;
  }}

  .mini-row:hover {{
    background: rgba(51, 65, 85, 0.7);
    border-color: rgba(148, 163, 184, 0.35);
  }}

  .mini-dot {{
    width: 22px;
    height: 22px;
    border-radius: 999px;
    display: grid;
    place-items: center;
    font-size: 9px;
    font-weight: 800;
    color: #0b101b;
  }}

  .mini-name {{
    font-size: 11px;
    font-weight: 700;
    line-height: 1.1;
  }}

  .mini-state {{
    font-size: 9.5px;
    color: var(--muted);
    margin-top: 1px;
  }}

  .mini-src {{
    font-size: 9px;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.12);
    border: 1px solid rgba(56, 189, 248, 0.28);
    color: #bae6fd;
    white-space: nowrap;
  }}

  .mini-state.st-working {{ color: #fde68a; }}
  .mini-state.st-meeting {{ color: #7dd3fc; }}
  .mini-state.st-done {{ color: #86efac; }}
  .mini-state.st-error {{ color: #fca5a5; }}

  /* Native <dialog> translucent drawer (top-layer, Esc & backdrop light-dismiss) */
  dialog.drawer {{
    inset: 0;
    width: auto;
    height: auto;
    max-width: none;
    max-height: none;
    margin: 0;
    padding: 0;
    background: transparent;
    border: 0;
    overflow: hidden;
  }}

  dialog.drawer::backdrop {{
    background: rgba(2, 6, 23, 0.62);
    backdrop-filter: blur(2px);
  }}

  .drawer-sheet {{
    position: fixed;
    top: 12px;
    right: 12px;
    bottom: 12px;
    width: min(390px, calc(100vw - 24px));
    background: rgba(15, 23, 42, 0.94);
    backdrop-filter: blur(12px);
    border: 1px solid rgba(148, 163, 184, 0.32);
    border-radius: 14px;
    color: var(--text);
    display: flex;
    flex-direction: column;
    box-shadow: 0 18px 48px rgba(0, 0, 0, 0.65);
    overflow: hidden;
  }}

  .drawer-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 12px 14px;
    border-bottom: 1px solid rgba(148, 163, 184, 0.18);
  }}

  .drawer-title {{
    font-size: 14px;
    font-weight: 700;
  }}

  .drawer-close {{
    appearance: none;
    border: 1px solid rgba(148, 163, 184, 0.3);
    background: rgba(30, 41, 59, 0.8);
    color: #f8fafc;
    border-radius: 8px;
    width: 28px;
    height: 28px;
    cursor: pointer;
    font-size: 15px;
    line-height: 1;
  }}

  .drawer-body {{
    padding: 12px 14px;
    overflow-y: auto;
    font-size: 12px;
    line-height: 1.5;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}

  .drawer-chip {{
    display: inline-block;
    font-size: 10.5px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.15);
    border: 1px solid rgba(56, 189, 248, 0.35);
    color: #bae6fd;
    margin-right: 6px;
  }}

  .drawer-pre {{
    white-space: pre-wrap;
    word-break: break-word;
    background: rgba(2, 6, 23, 0.55);
    border: 1px solid rgba(148, 163, 184, 0.16);
    border-radius: 10px;
    padding: 10px;
    font-size: 11.5px;
    color: #cbd5e1;
  }}

  .debate-card {{
    background: rgba(30, 41, 59, 0.58);
    border: 1px solid rgba(148, 163, 184, 0.2);
    border-left: 3px solid #38bdf8;
    border-radius: 10px;
    padding: 8px 10px;
  }}

  .debate-meta {{
    display: flex;
    justify-content: space-between;
    font-size: 10.5px;
    font-weight: 700;
    margin-bottom: 4px;
    gap: 6px;
  }}

  .room-label {{
    font-size: 12px;
    font-weight: 700;
    fill: #e2e8f0;
  }}

  .room-sub {{
    font-size: 9.5px;
    fill: #94a3b8;
  }}

  @keyframes dashFlow {{
    to {{ stroke-dashoffset: -26; }}
  }}

  @keyframes pulseRing {{
    0%, 100% {{ opacity: 0.45; }}
    50% {{ opacity: 1; }}
  }}

  @keyframes floatCoin {{
    0%, 100% {{ transform: translateY(0); }}
    50% {{ transform: translateY(-6px); }}
  }}

  @keyframes bobbing {{
    0%, 100% {{ transform: translateY(0); }}
    50% {{ transform: translateY(-3px); }}
  }}

  @media (prefers-reduced-motion: reduce) {{
    .svg-avatar {{ transition: none; }}
    .data-track.is-flowing,
    .room-group.is-active .room-ring,
    .holo-coin,
    .svg-avatar.is-working .svg-avatar-body {{
      animation: none !important;
    }}
  }}
</style>
</head>
<body>
<div class="shell">
  <header class="topbar">
    <div class="brand">
      <span class="brand-title">Crypto Squad Office</span>
      <span class="phase-pill" id="phase-pill">Aguardando rodada</span>
    </div>
    <div class="controls">
      <button type="button" class="ctrl sim" id="btn-sim">Simular Escritório</button>
      <button type="button" class="ctrl" id="btn-replay">Assistir Replay</button>
      <button type="button" class="ctrl active" id="btn-1x" data-speed="1">1x</button>
      <button type="button" class="ctrl" id="btn-2x" data-speed="2">2x</button>
      <button type="button" class="ctrl" id="btn-final">Final</button>
    </div>
  </header>

  <div class="stage" id="stage">
    <svg class="office-svg" viewBox="0 0 1200 600" role="img" aria-label="Planta isométrica do Escritório Virtual Crypto Leão">
      <defs>
        <pattern id="isoGrid" width="48" height="28" patternUnits="userSpaceOnUse">
          <path d="M 24 0 L 48 14 L 24 28 L 0 14 Z" fill="none" stroke="rgba(148,163,184,0.06)" stroke-width="1" />
        </pattern>
        <linearGradient id="screenLeao" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#451a03" stop-opacity="0.95"/>
          <stop offset="100%" stop-color="#78350f" stop-opacity="0.85"/>
        </linearGradient>
        <radialGradient id="warmGlow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stop-color="#fbbf24" stop-opacity="0.22"/>
          <stop offset="100%" stop-color="#fbbf24" stop-opacity="0"/>
        </radialGradient>
        <radialGradient id="holoGlow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.45"/>
          <stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/>
        </radialGradient>
      </defs>

      <!-- Background grid -->
      <rect width="1200" height="600" fill="url(#isoGrid)" />

      <!-- Luminous Data Tracks connecting rooms -->
      <path id="track-lounge-radar" class="data-track" stroke="#22c55e" d="M 335 370 L 445 455 L 520 455" />
      <path id="track-radar-analista" class="data-track" stroke="#22c55e" d="M 555 415 L 445 345" />
      <path id="track-radar-rastreador" class="data-track" stroke="#8b5cf6" d="M 645 415 L 755 345" />
      <path id="track-analista-leao" class="data-track" stroke="#06b6d4" d="M 475 268 L 570 198" />
      <path id="track-rastreador-leao" class="data-track" stroke="#8b5cf6" d="M 725 268 L 630 198" />
      <path id="track-analista-reuniao" class="data-track" stroke="#38bdf8" d="M 490 315 L 600 355 L 820 290" />
      <path id="track-rastreador-reuniao" class="data-track" stroke="#38bdf8" d="M 795 292 L 860 250" />
      <path id="track-reuniao-leao" class="data-track" stroke="#f59e0b" d="M 855 185 L 695 145" />

      <!-- Dynamic particle container -->
      <g id="particles-layer"></g>

      <!-- 1. SALA DE DESCANSO (Left) -->
      <g class="room-group" id="room-sala_descanso" data-room="sala_descanso" tabindex="0" aria-label="Sala de Descanso">
        <polygon class="room-floor" points="210,205 390,305 235,415 55,315" fill="#172033" stroke="#d97706" stroke-width="1.6" />
        <!-- Back walls -->
        <polygon points="55,315 210,205 210,145 55,255" fill="#1e293b" stroke="rgba(251,191,36,0.28)" />
        <polygon points="210,205 390,305 390,245 210,145" fill="#162032" stroke="rgba(251,191,36,0.2)" />
        <!-- Warm lounge glow -->
        <ellipse cx="220" cy="305" rx="115" ry="62" fill="url(#warmGlow)" />
        <!-- Coffee bar & snack machine -->
        <polygon points="105,270 155,236 182,251 132,285" fill="#7c4a26" stroke="#d97706" stroke-width="1" />
        <rect x="135" y="218" width="22" height="28" rx="3" fill="#0f766e" stroke="#2dd4bf" stroke-width="1" />
        <rect x="110" y="236" width="18" height="24" rx="2" fill="#334155" stroke="#fbbf24" stroke-width="0.9" />
        <!-- Lounge sofas -->
        <polygon points="160,342 205,312 228,325 183,355" fill="#b45309" stroke="#f59e0b" stroke-width="0.9" />
        <polygon points="215,368 265,334 288,347 238,381" fill="#0e7490" stroke="#22d3ee" stroke-width="0.9" />
        <!-- Pod chairs -->
        <ellipse cx="272" cy="272" rx="15" ry="11" fill="#334155" stroke="#fbbf24" stroke-width="1" />
        <ellipse cx="305" cy="290" rx="15" ry="11" fill="#334155" stroke="#fbbf24" stroke-width="1" />
        <!-- Plant -->
        <circle cx="95" cy="322" r="9" fill="#15803d" />
        <circle cx="101" cy="316" r="6" fill="#22c55e" />
        <polygon class="room-ring" points="210,197 398,303 235,423 47,317" stroke="#fbbf24" />
        <text x="200" y="438" text-anchor="middle" class="room-label">Sala de Descanso</text>
        <text x="200" y="452" text-anchor="middle" class="room-sub">Café • Sofás • Agentes ociosos</text>
      </g>

      <!-- 2. ESTAÇÃO LEÃO (Center Top Elevated) -->
      <g class="room-group" id="room-estacao_leao" data-room="estacao_leao" tabindex="0" aria-label="Estação Leão">
        <!-- Elevation base -->
        <polygon points="600,198 730,132 730,152 600,218" fill="#1c1917" stroke="#b45309" stroke-width="1" />
        <polygon points="470,132 600,198 600,218 470,152" fill="#292524" stroke="#b45309" stroke-width="1" />
        <!-- Main floor -->
        <polygon class="room-floor" points="600,66 730,132 600,198 470,132" fill="#1f1b16" stroke="#f59e0b" stroke-width="2" />
        <!-- Panoramic curved screen -->
        <path d="M 522 108 Q 600 48 678 108 L 678 62 Q 600 12 522 62 Z" fill="url(#screenLeao)" stroke="#fbbf24" stroke-width="1.6" />
        <!-- Lion emblem & live thesis projection -->
        <circle cx="600" cy="64" r="14" fill="rgba(245,158,11,0.22)" stroke="#fde68a" stroke-width="1.2" />
        <text x="600" y="69" text-anchor="middle" font-size="14">🦁</text>
        <text id="leao-screen-coin" x="600" y="92" text-anchor="middle" font-size="11.5" font-weight="800" fill="#fde68a">AGUARDANDO</text>
        <text id="leao-screen-sub" x="600" y="106" text-anchor="middle" font-size="8.6" fill="#fed7aa">Telão de Decisão Final</text>
        <!-- Command desk -->
        <polygon points="562,146 638,146 654,162 546,162" fill="#78350f" stroke="#f59e0b" stroke-width="1.3" />
        <polygon class="room-ring" points="600,58 740,132 600,206 460,132" stroke="#f59e0b" />
        <text x="600" y="236" text-anchor="middle" class="room-label" fill="#fde68a">Estação Leão</text>
      </g>

      <!-- 3. ESTAÇÃO ANALISTA (Center-Left) -->
      <g class="room-group" id="room-estacao_analista" data-room="estacao_analista" tabindex="0" aria-label="Estação Analista">
        <polygon class="room-floor" points="425,232 540,292 425,352 310,292" fill="#0f1e2e" stroke="#06b6d4" stroke-width="1.8" />
        <!-- Dual candlestick monitors -->
        <rect x="366" y="238" width="52" height="32" rx="4" fill="#082f49" stroke="#22d3ee" stroke-width="1.4" transform="skewY(-14) translate(0, 98)" />
        <path d="M 374 268 L 382 260 L 390 264 L 399 252 L 408 256" fill="none" stroke="#22c55e" stroke-width="1.8" />
        <rect x="428" y="238" width="52" height="32" rx="4" fill="#082f49" stroke="#22d3ee" stroke-width="1.4" transform="skewY(14) translate(0, -110)" />
        <path d="M 436 254 L 448 260 L 458 252 L 470 262" fill="none" stroke="#38bdf8" stroke-width="1.8" />
        <!-- Desk -->
        <polygon points="382,292 468,292 480,308 370,308" fill="#1e293b" stroke="#06b6d4" stroke-width="1.2" />
        <polygon class="room-ring" points="425,224 548,292 425,360 302,292" stroke="#06b6d4" />
        <text x="425" y="376" text-anchor="middle" class="room-label" fill="#67e8f9">Analista</text>
        <text x="425" y="390" text-anchor="middle" class="room-sub">RSI 14 • EMA 20/50 • TVL</text>
      </g>

      <!-- 4. ESTAÇÃO RASTREADOR (Center-Right) -->
      <g class="room-group" id="room-estacao_rastreador" data-room="estacao_rastreador" tabindex="0" aria-label="Estação Rastreador">
        <polygon class="room-floor" points="775,232 890,292 775,352 660,292" fill="#1a1630" stroke="#8b5cf6" stroke-width="1.8" />
        <!-- Sonar screen & Liquidity screen -->
        <rect x="716" y="246" width="52" height="32" rx="4" fill="#1e1b4b" stroke="#a78bfa" stroke-width="1.4" />
        <circle cx="742" cy="262" r="10" fill="none" stroke="#c4b5fd" stroke-width="1" />
        <circle cx="742" cy="262" r="5" fill="none" stroke="#8b5cf6" stroke-width="1" />
        <rect x="780" y="246" width="52" height="32" rx="4" fill="#1e1b4b" stroke="#a78bfa" stroke-width="1.4" />
        <path d="M 788 268 Q 798 254 812 262 Q 820 258 824 268 Z" fill="#8b5cf6" opacity="0.8" />
        <!-- Desk -->
        <polygon points="732,292 818,292 830,308 720,308" fill="#1e293b" stroke="#8b5cf6" stroke-width="1.2" />
        <polygon class="room-ring" points="775,224 898,292 775,360 652,292" stroke="#8b5cf6" />
        <text x="775" y="376" text-anchor="middle" class="room-label" fill="#c4b5fd">Rastreador</text>
        <text x="775" y="390" text-anchor="middle" class="room-sub">Order Book • Baleias • RPC</text>
      </g>

      <!-- 5. ESTAÇÃO RADAR (Center-Bottom) -->
      <g class="room-group" id="room-estacao_radar" data-room="estacao_radar" tabindex="0" aria-label="Estação Radar">
        <polygon class="room-floor" points="600,390 730,458 600,526 470,458" fill="#0d221c" stroke="#22c55e" stroke-width="2" />
        <!-- Curved 3-monitor radar console -->
        <path d="M 526 456 Q 600 412 674 456 L 664 472 Q 600 436 536 472 Z" fill="#14532d" stroke="#4ade80" stroke-width="1.4" />
        <circle cx="600" cy="436" r="15" fill="rgba(34,197,94,0.14)" stroke="#4ade80" stroke-width="1.2" />
        <circle cx="600" cy="436" r="8" fill="none" stroke="#22c55e" stroke-width="1" />
        <line x1="600" y1="436" x2="611" y2="427" stroke="#86efac" stroke-width="1.6" />
        <rect x="536" y="424" width="38" height="22" rx="3" fill="#052e16" stroke="#4ade80" stroke-width="1.1" />
        <rect x="626" y="424" width="38" height="22" rx="3" fill="#052e16" stroke="#4ade80" stroke-width="1.1" />
        <polygon class="room-ring" points="600,382 740,458 600,534 460,458" stroke="#22c55e" />
        <text x="600" y="550" text-anchor="middle" class="room-label" fill="#86efac">Estação Radar</text>
        <text x="600" y="564" text-anchor="middle" class="room-sub">Altas 24h • USD/BRL • Top 3</text>
      </g>

      <!-- 6. SALA DE REUNIÕES (Right) -->
      <g class="room-group" id="room-sala_reunioes" data-room="sala_reunioes" tabindex="0" aria-label="Sala de Reuniões">
        <polygon class="room-floor" points="985,155 1150,248 995,355 830,262" fill="#132238" stroke="#38bdf8" stroke-width="1.8" />
        <!-- Back walls -->
        <polygon points="830,262 985,155 985,95 830,202" fill="#172a45" stroke="rgba(56,189,248,0.25)" />
        <polygon points="985,155 1150,248 1150,188 985,95" fill="#0f2035" stroke="rgba(56,189,248,0.2)" />
        <!-- Presentation screen -->
        <rect x="1032" y="138" width="66" height="38" rx="4" fill="#082f49" stroke="#7dd3fc" stroke-width="1.4" transform="skewY(28) translate(0,-522)" />
        <!-- Wall chart -->
        <rect x="885" y="150" width="56" height="34" rx="3" fill="#0f172a" stroke="#38bdf8" stroke-width="1" />
        <rect x="894" y="166" width="6" height="12" fill="#22c55e" />
        <rect x="904" y="160" width="6" height="18" fill="#06b6d4" />
        <rect x="914" y="163" width="6" height="15" fill="#8b5cf6" />
        <rect x="924" y="156" width="6" height="22" fill="#f59e0b" />
        <!-- Oval conference table -->
        <ellipse cx="990" cy="256" rx="76" ry="38" fill="#1e293b" stroke="#38bdf8" stroke-width="1.6" />
        <ellipse cx="990" cy="254" rx="36" ry="16" fill="url(#holoGlow)" />
        <!-- Holographic coin -->
        <g class="holo-coin">
          <circle cx="990" cy="232" r="14" fill="rgba(245,158,11,0.28)" stroke="#fde68a" stroke-width="1.6" />
          <text x="990" y="237" text-anchor="middle" font-size="13" font-weight="800" fill="#fde68a">₿</text>
        </g>
        <polygon class="room-ring" points="985,147 1158,248 995,363 822,262" stroke="#38bdf8" />
        <text x="995" y="382" text-anchor="middle" class="room-label" fill="#7dd3fc">Sala de Reuniões</text>
        <text x="995" y="396" text-anchor="middle" class="room-sub">Debate &amp; Consenso de Compra</text>
      </g>

      <!-- Native SVG avatars layer (mathematically locked to viewBox 0..1200 x 0..600) -->
      <g id="svg-avatars-layer"></g>
    </svg>

    <!-- Mini Status Panel (Bottom-Right) -->
    <aside class="mini-panel" aria-label="Status dos agentes" id="mini-panel"></aside>
  </div>
</div>

<!-- Native <dialog> detail drawer -->
<dialog class="drawer" id="detail-drawer" aria-label="Detalhes do agente ou sala">
  <div class="drawer-sheet" id="drawer-sheet">
    <div class="drawer-head">
      <div class="drawer-title" id="drawer-title">Detalhes</div>
      <button type="button" class="drawer-close" id="drawer-close" aria-label="Fechar" autofocus>&times;</button>
    </div>
    <div class="drawer-body" id="drawer-body"></div>
  </div>
</dialog>

<script id="office-payload" type="application/json">{payload_json}</script>
<script>
(() => {{
  const INITIAL = JSON.parse(document.getElementById("office-payload").textContent);

  // Native SVG coordinates (viewBox 0..1200 x 0..600) locked onto exact seats/desks/oval table
  const AGENTS = {{
    radar:      {{ name: "Radar",      short: "RD", color: "#22c55e", home: {{ x: 194, y: 325 }}, work: {{ x: 600, y: 486 }}, meeting: {{ x: 934, y: 292 }} }},
    analista:   {{ name: "Analista",   short: "AN", color: "#06b6d4", home: {{ x: 251, y: 349 }}, work: {{ x: 425, y: 318 }}, meeting: {{ x: 918, y: 238 }} }},
    rastreador: {{ name: "Rastreador", short: "RS", color: "#8b5cf6", home: {{ x: 272, y: 266 }}, work: {{ x: 775, y: 318 }}, meeting: {{ x: 1048, y: 292 }} }},
    leao:       {{ name: "Leão",       short: "LE", color: "#f59e0b", home: {{ x: 305, y: 284 }}, work: {{ x: 600, y: 162 }}, meeting: {{ x: 1062, y: 238 }} }},
  }};

  const STATUS_LABELS = {{
    idle: "Descansando",
    working: "Trabalhando",
    meeting: "Em Reunião",
    done: "Concluído",
    error: "Erro",
  }};

  const IDLE_MESSAGES = {{
    radar: ["Aguardando rodada...", "Observando o ticker"],
    analista: ["Tomando café ☕", "Checando EMAs"],
    rastreador: ["Aguardando rodada...", "Vigiando baleias"],
    leao: ["Pronto para decidir", "Aguardando comitê"],
  }};

  const ROOM_TITLES = {{
    sala_descanso: "Sala de Descanso",
    estacao_radar: "Estação Radar",
    estacao_analista: "Estação Analista",
    estacao_rastreador: "Estação Rastreador",
    estacao_leao: "Estação Leão",
    sala_reunioes: "Sala de Reuniões",
  }};

  const state = {{
    data: INITIAL,
    speed: 1,
    timers: [],
    agentState: {{
      radar:      {{ status: "idle", pos: "home", bubble: "", speaker: "" }},
      analista:   {{ status: "idle", pos: "home", bubble: "", speaker: "" }},
      rastreador: {{ status: "idle", pos: "home", bubble: "", speaker: "" }},
      leao:       {{ status: "idle", pos: "home", bubble: "", speaker: "" }},
    }},
  }};

  const phasePill = document.getElementById("phase-pill");
  const svgAvatarsLayer = document.getElementById("svg-avatars-layer");
  const miniPanel = document.getElementById("mini-panel");
  const particlesLayer = document.getElementById("particles-layer");
  const leaoCoinText = document.getElementById("leao-screen-coin");
  const leaoSubText = document.getElementById("leao-screen-sub");
  const drawer = document.getElementById("detail-drawer");
  const drawerSheet = document.getElementById("drawer-sheet");
  const drawerTitle = document.getElementById("drawer-title");
  const drawerBody = document.getElementById("drawer-body");

  const avatarEls = {{}};
  const miniEls = {{}};

  function el(tag, className, text) {{
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }}

  function clearTimers() {{
    state.timers.forEach((t) => {{
      clearTimeout(t);
      clearInterval(t);
    }});
    state.timers = [];
  }}

  function schedule(fn, ms) {{
    const id = setTimeout(fn, Math.max(80, ms / state.speed));
    state.timers.push(id);
  }}

  function initDOM() {{
    const SVG_NS = "http://www.w3.org/2000/svg";
    const XHTML_NS = "http://www.w3.org/1999/xhtml";

    Object.entries(AGENTS).forEach(([key, meta]) => {{
      const g = document.createElementNS(SVG_NS, "g");
      g.setAttribute("class", "svg-avatar");
      g.setAttribute("tabindex", "0");
      g.setAttribute("role", "button");
      g.setAttribute("aria-label", `Agente ${{meta.name}}`);
      g.style.transform = `translate(${{meta.home.x}}px, ${{meta.home.y}}px)`;
      g.addEventListener("click", () => openAgentDrawer(key));
      g.addEventListener("keydown", (e) => {{
        if (e.key === "Enter" || e.key === " ") {{
          e.preventDefault();
          openAgentDrawer(key);
        }}
      }});

      const shadow = document.createElementNS(SVG_NS, "ellipse");
      shadow.setAttribute("cx", "0");
      shadow.setAttribute("cy", "14");
      shadow.setAttribute("rx", "14");
      shadow.setAttribute("ry", "5");
      shadow.setAttribute("fill", "rgba(0,0,0,0.45)");

      const bodyG = document.createElementNS(SVG_NS, "g");
      bodyG.setAttribute("class", "svg-avatar-body");

      const circle = document.createElementNS(SVG_NS, "circle");
      circle.setAttribute("class", "svg-avatar-circle");
      circle.setAttribute("cx", "0");
      circle.setAttribute("cy", "0");
      circle.setAttribute("r", "16");
      circle.setAttribute("fill", meta.color);
      circle.setAttribute("stroke", "rgba(255,255,255,0.9)");
      circle.setAttribute("stroke-width", "2.2");

      const initTxt = document.createElementNS(SVG_NS, "text");
      initTxt.setAttribute("class", "svg-avatar-init");
      initTxt.setAttribute("x", "0");
      initTxt.setAttribute("y", "4");
      initTxt.setAttribute("text-anchor", "middle");
      initTxt.textContent = meta.short;
      bodyG.append(circle, initTxt);

      const tagW = Math.max(46, meta.name.length * 6.4 + 14);
      const tagRect = document.createElementNS(SVG_NS, "rect");
      tagRect.setAttribute("x", String(-tagW / 2));
      tagRect.setAttribute("y", "18");
      tagRect.setAttribute("width", String(tagW));
      tagRect.setAttribute("height", "14");
      tagRect.setAttribute("rx", "7");
      tagRect.setAttribute("fill", "rgba(11,16,27,0.92)");
      tagRect.setAttribute("stroke", "rgba(148,163,184,0.4)");
      tagRect.setAttribute("stroke-width", "1");

      const tagTxt = document.createElementNS(SVG_NS, "text");
      tagTxt.setAttribute("class", "svg-avatar-tag-text");
      tagTxt.setAttribute("x", "0");
      tagTxt.setAttribute("y", "28");
      tagTxt.setAttribute("text-anchor", "middle");
      tagTxt.textContent = meta.name;

      const fo = document.createElementNS(SVG_NS, "foreignObject");
      fo.setAttribute("class", "svg-bubble-fo");
      fo.setAttribute("x", "-105");
      fo.setAttribute("y", "-96");
      fo.setAttribute("width", "210");
      fo.setAttribute("height", "76");

      const bubble = document.createElementNS(XHTML_NS, "div");
      bubble.className = "bubble";
      const spk = document.createElementNS(XHTML_NS, "div");
      spk.className = "bubble-speaker";
      spk.style.color = meta.color;
      spk.textContent = meta.name;
      const msg = document.createElementNS(XHTML_NS, "div");
      msg.className = "bubble-text";
      bubble.append(spk, msg);
      fo.appendChild(bubble);

      g.append(shadow, bodyG, tagRect, tagTxt, fo);
      svgAvatarsLayer.appendChild(g);
      avatarEls[key] = {{ g, fo, bubble, msg, spk }};

      const row = el("button", "mini-row");
      row.type = "button";
      row.addEventListener("click", () => openAgentDrawer(key));
      const dot = el("div", "mini-dot", meta.short);
      dot.style.background = meta.color;
      const info = el("div");
      const nm = el("div", "mini-name", meta.name);
      const st = el("div", "mini-state", "Descansando");
      info.append(nm, st);
      const src = el("div", "mini-src", "—");
      row.append(dot, info, src);
      miniPanel.appendChild(row);
      miniEls[key] = {{ st, src }};
    }});

    document.querySelectorAll(".room-group").forEach((g) => {{
      const roomId = g.getAttribute("data-room");
      g.addEventListener("click", () => openRoomDrawer(roomId));
      g.addEventListener("keydown", (e) => {{
        if (e.key === "Enter" || e.key === " ") {{
          e.preventDefault();
          openRoomDrawer(roomId);
        }}
      }});
    }});

    document.getElementById("drawer-close").addEventListener("click", () => drawer.close());
    drawer.addEventListener("click", (e) => {{
      if (!drawerSheet.contains(e.target)) drawer.close();
    }});

    document.getElementById("btn-sim").addEventListener("click", () => {{
      const sim = INITIAL.simulation || INITIAL;
      state.data = sim;
      playTimeline(sim, true);
    }});

    document.getElementById("btn-replay").addEventListener("click", () => {{
      playTimeline(state.data, state.data.mode === "simulation");
    }});

    document.getElementById("btn-final").addEventListener("click", () => {{
      clearTimers();
      showFinalState(state.data);
    }});

    document.querySelectorAll("[data-speed]").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        state.speed = Number(btn.getAttribute("data-speed") || 1);
        document.querySelectorAll("[data-speed]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
      }});
    }});
  }}

  function setRoomActive(activeIds, errorId) {{
    const set = new Set(activeIds || []);
    document.querySelectorAll(".room-group").forEach((g) => {{
      const id = g.getAttribute("data-room");
      g.classList.toggle("is-active", set.has(id));
      g.classList.toggle("is-error", errorId === id);
    }});
  }}

  function setFlowingTracks(trackIds) {{
    const set = new Set(trackIds || []);
    document.querySelectorAll(".data-track").forEach((p) => {{
      p.classList.toggle("is-flowing", set.has(p.id));
    }});
  }}

  function spawnParticles(trackId, color) {{
    const path = document.getElementById(trackId);
    if (!path || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const ns = "http://www.w3.org/2000/svg";
    for (let i = 0; i < 3; i++) {{
      const circle = document.createElementNS(ns, "circle");
      circle.setAttribute("r", "3.6");
      circle.setAttribute("fill", color);
      const motion = document.createElementNS(ns, "animateMotion");
      motion.setAttribute("dur", `${{Math.max(0.45, 0.9 / state.speed)}}s`);
      motion.setAttribute("begin", `${{i * 0.18}}s`);
      motion.setAttribute("repeatCount", "2");
      motion.setAttribute("path", path.getAttribute("d"));
      circle.appendChild(motion);
      particlesLayer.appendChild(circle);
      setTimeout(() => circle.remove(), 2200);
    }}
  }}

  function updateLeaoScreen(coin, sub) {{
    leaoCoinText.textContent = coin;
    leaoSubText.textContent = sub;
  }}

  function renderAgents() {{
    const srcMap = state.data.sources || {{}};
    Object.entries(AGENTS).forEach(([key, meta]) => {{
      const cur = state.agentState[key];
      const coords = meta[cur.pos] || meta.home;
      const ui = avatarEls[key];
      ui.g.style.transform = `translate(${{coords.x}}px, ${{coords.y}}px)`;
      ui.g.classList.toggle("is-working", cur.status === "working" || cur.status === "meeting");

      // Keep speech bubble inside SVG bounds: place right of agent when near top (Estação Leão)
      if (coords.y < 200) {{
        ui.fo.setAttribute("x", "24");
        ui.fo.setAttribute("y", "-38");
      }} else {{
        ui.fo.setAttribute("x", "-105");
        ui.fo.setAttribute("y", "-96");
      }}

      if (cur.bubble) {{
        ui.msg.textContent = cur.bubble;
        ui.spk.textContent = cur.speaker || meta.name;
        ui.bubble.classList.add("is-visible");
        // Bring speaking avatar to front in SVG stacking order
        svgAvatarsLayer.appendChild(ui.g);
      }} else {{
        ui.bubble.classList.remove("is-visible");
      }}

      const m = miniEls[key];
      m.st.textContent = STATUS_LABELS[cur.status] || cur.status;
      m.st.className = `mini-state st-${{cur.status}}`;
      m.src.textContent = srcMap[key] || "—";
    }});
  }}

  function setAgents(updates) {{
    Object.entries(updates).forEach(([key, patch]) => {{
      state.agentState[key] = {{ ...state.agentState[key], ...patch }};
    }});
    renderAgents();
  }}

  function showIdle() {{
    clearTimers();
    phasePill.textContent = "Aguardando rodada";
    setRoomActive(["sala_descanso"], null);
    setFlowingTracks([]);
    updateLeaoScreen("AGUARDANDO", "Clique em Executar ou Simular");
    setAgents({{
      radar:      {{ status: "idle", pos: "home", bubble: "Aguardando rodada..." }},
      analista:   {{ status: "idle", pos: "home", bubble: "Tomando café ☕" }},
      rastreador: {{ status: "idle", pos: "home", bubble: "" }},
      leao:       {{ status: "idle", pos: "home", bubble: "" }},
    }});

    const tick = () => {{
      if (phasePill.textContent !== "Aguardando rodada") return;
      const keys = Object.keys(AGENTS);
      const chosen = keys[Math.floor(Math.random() * keys.length)];
      const phrases = IDLE_MESSAGES[chosen];
      const phrase = phrases[Math.floor(Math.random() * phrases.length)];
      const patch = {{}};
      keys.forEach((k) => {{ patch[k] = {{ bubble: k === chosen ? phrase : "" }}; }});
      setAgents(patch);
      schedule(tick, 3200);
    }};
    schedule(tick, 3000);
  }}

  function showFinalState(data) {{
    const winner = data.winner || {{ coin: "—", quantity: data.budget || 100, summary: "" }};
    const err = data.error;
    const errRoom = err && err.agent ? `estacao_${{err.agent}}` : null;
    phasePill.textContent = err ? `Erro em ${{err.agent}}` : (data.mode === "simulation" ? "Simulação concluída" : "Rodada concluída");
    setRoomActive(err ? [] : ["estacao_leao"], errRoom);
    setFlowingTracks(err ? [] : ["track-reuniao-leao"]);
    updateLeaoScreen(
      err ? "ERRO" : winner.coin,
      err ? "Verifique detalhes na estação" : `Meta sugerida: ${{winner.quantity}} un.`
    );
    setAgents({{
      radar:      {{ status: err && err.agent === "radar" ? "error" : "done", pos: "home", bubble: "" }},
      analista:   {{ status: err && err.agent === "analista" ? "error" : "done", pos: "home", bubble: "" }},
      rastreador: {{ status: err && err.agent === "rastreador" ? "error" : "done", pos: "home", bubble: "" }},
      leao:       {{ status: err && err.agent === "leao" ? "error" : "done", pos: "work", bubble: err ? "Execução interrompida." : `Decisão: ${{winner.coin}} (${{winner.quantity}} un.)` }},
    }});
  }}

  function playTimeline(data, isSim) {{
    clearTimers();
    if (!data || data.mode === "idle") {{
      showIdle();
      return;
    }}

    const labelPrefix = isSim ? "[Simulação] " : "";
    const topLabel = (data.top_coins || []).map((c) => c.symbol).slice(0, 3).join(", ") || "Top 3";
    const debate = (data.debate && data.debate.length)
      ? data.debate
      : [
          {{ agent: "radar", coin: (data.winner || {{}}).coin || "—", quantity: data.budget || 100, message: `Top 3 enviadas: ${{topLabel}}.` }},
          {{ agent: "leao", coin: (data.winner || {{}}).coin || "—", quantity: (data.winner || {{}}).quantity || 100, message: "Consolidando tese final no telão." }},
        ];
    const winner = data.winner || {{ coin: "—", quantity: data.budget || 100 }};

    // Phase 1: Radar
    phasePill.textContent = `${{labelPrefix}}1/4 Radar varrendo 24h`;
    setRoomActive(["estacao_radar"], null);
    setFlowingTracks(["track-lounge-radar"]);
    updateLeaoScreen("EM ANÁLISE", "Radar buscando Top 3...");
    setAgents({{
      radar:      {{ status: "working", pos: "work", bubble: "Varrendo altas 24h e custo em BRL..." }},
      analista:   {{ status: "idle", pos: "home", bubble: "" }},
      rastreador: {{ status: "idle", pos: "home", bubble: "" }},
      leao:       {{ status: "idle", pos: "home", bubble: "" }},
    }});
    spawnParticles("track-lounge-radar", "#22c55e");

    // Phase 2: Analista || Rastreador
    schedule(() => {{
      phasePill.textContent = `${{labelPrefix}}2/4 Analista || Rastreador`;
      setRoomActive(["estacao_analista", "estacao_rastreador"], null);
      setFlowingTracks(["track-radar-analista", "track-radar-rastreador"]);
      spawnParticles("track-radar-analista", "#06b6d4");
      spawnParticles("track-radar-rastreador", "#8b5cf6");
      setAgents({{
        radar:      {{ status: "done", pos: "home", bubble: `Enviadas: ${{topLabel}}` }},
        analista:   {{ status: "working", pos: "work", bubble: "Calculando RSI 14, EMA 20/50 e TVL..." }},
        rastreador: {{ status: "working", pos: "work", bubble: "Rastreando order book e baleias..." }},
        leao:       {{ status: "idle", pos: "home", bubble: "" }},
      }});
    }}, 2200);

    // Phase 3: Sala de Reuniões (sequential debate bubbles)
    const meetingStart = 4900;
    schedule(() => {{
      phasePill.textContent = `${{labelPrefix}}3/4 Debate na Sala de Reuniões`;
      setRoomActive(["sala_reunioes"], null);
      setFlowingTracks(["track-analista-reuniao", "track-rastreador-reuniao"]);
      spawnParticles("track-analista-reuniao", "#38bdf8");
      spawnParticles("track-rastreador-reuniao", "#38bdf8");
      updateLeaoScreen("REUNIÃO", "Debate em andamento...");
      setAgents({{
        radar:      {{ status: "meeting", pos: "meeting", bubble: "" }},
        analista:   {{ status: "meeting", pos: "meeting", bubble: "" }},
        rastreador: {{ status: "meeting", pos: "meeting", bubble: "" }},
        leao:       {{ status: "meeting", pos: "meeting", bubble: "" }},
      }});
    }}, meetingStart);

    debate.forEach((turn, idx) => {{
      schedule(() => {{
        const speaker = AGENTS[turn.agent] ? turn.agent : "leao";
        const patch = {{}};
        Object.keys(AGENTS).forEach((k) => {{
          patch[k] = {{ bubble: k === speaker ? `${{turn.message}} (${{turn.coin}} • ${{turn.quantity}} un.)` : "" }};
        }});
        setAgents(patch);
      }}, meetingStart + 750 + idx * 1850);
    }});

    // Phase 4: Leão Decisão Final
    const leaoStart = meetingStart + 900 + debate.length * 1850;
    schedule(() => {{
      if (data.error) {{
        showFinalState(data);
        return;
      }}
      phasePill.textContent = `${{labelPrefix}}4/4 Decisão Final do Leão`;
      setRoomActive(["estacao_leao"], null);
      setFlowingTracks(["track-reuniao-leao"]);
      spawnParticles("track-reuniao-leao", "#f59e0b");
      updateLeaoScreen(winner.coin, `Qtd sugerida: ${{winner.quantity}} un.`);
      setAgents({{
        radar:      {{ status: "done", pos: "home", bubble: "" }},
        analista:   {{ status: "done", pos: "home", bubble: "" }},
        rastreador: {{ status: "done", pos: "home", bubble: "" }},
        leao:       {{ status: "working", pos: "work", bubble: `Tese final: ${{winner.coin}} (${{winner.quantity}} un.)` }},
      }});
    }}, leaoStart);

    schedule(() => showFinalState(data), leaoStart + 2100);
  }}

  function openAgentDrawer(key) {{
    const meta = AGENTS[key];
    if (!meta) return;
    drawerTitle.textContent = `${{meta.name}} — Detalhes do Agente`;
    drawerBody.replaceChildren();

    const chips = el("div");
    chips.appendChild(el("span", "drawer-chip", STATUS_LABELS[state.agentState[key].status] || "Descansando"));
    chips.appendChild(el("span", "drawer-chip", `Fonte: ${{(state.data.sources || {{}})[key] || "—"}}`));
    drawerBody.appendChild(chips);

    const details = (state.data.source_details || {{}})[key] || [];
    if (details.length) {{
      drawerBody.appendChild(el("div", "", `Provedores: ${{details.join(" • ")}}`));
    }}

    if (state.data.error && state.data.error.agent === key) {{
      drawerBody.appendChild(el("div", "drawer-pre", `ERRO: ${{state.data.error.message}}`));
    }}

    const reportText = (state.data.reports || {{}})[key] || "Sem dados nesta rodada.";
    drawerBody.appendChild(el("div", "drawer-pre", reportText));
    drawer.showModal();
  }}

  function openRoomDrawer(roomId) {{
    if (roomId === "estacao_radar") return openAgentDrawer("radar");
    if (roomId === "estacao_analista") return openAgentDrawer("analista");
    if (roomId === "estacao_rastreador") return openAgentDrawer("rastreador");
    if (roomId === "estacao_leao") return openAgentDrawer("leao");

    drawerTitle.textContent = ROOM_TITLES[roomId] || "Sala";
    drawerBody.replaceChildren();

    if (roomId === "sala_reunioes") {{
      const debate = state.data.debate || [];
      if (!debate.length) {{
        drawerBody.appendChild(el("div", "drawer-pre", "Nenhum debate registrado ainda. Execute uma análise ou clique em Simular Escritório."));
      }} else {{
        debate.forEach((turn) => {{
          const meta = AGENTS[turn.agent] || AGENTS.leao;
          const card = el("div", "debate-card");
          card.style.borderLeftColor = meta.color;
          const head = el("div", "debate-meta");
          const who = el("span", "", `${{meta.name}} • ${{turn.position || "Debate"}}`);
          who.style.color = meta.color;
          const right = el("span", "", `${{turn.timestamp ? turn.timestamp + " • " : ""}}${{turn.coin}} (${{turn.quantity}} un.)`);
          head.append(who, right);
          card.append(head, el("div", "", turn.message));
          drawerBody.appendChild(card);
        }});
      }}
    }} else {{
      drawerBody.appendChild(el("div", "drawer-pre", "Sala de Descanso: agentes ociosos ou que já finalizaram sua etapa aguardam aqui entre rodadas."));
      const events = state.data.event_log || [];
      if (events.length) {{
        const lines = events.map((ev) => `[${{ev.timestamp || "--:--"}}] ${{ev.agent.toUpperCase()}} (${{ev.source || "—"}}): ${{ev.summary}}`);
        drawerBody.appendChild(el("div", "drawer-pre", lines.join("\\n")));
      }}
    }}
    drawer.showModal();
  }}

  function showLiveStage(data) {{
    clearTimers();
    const TRACK_COLORS = {{
      "track-lounge-radar": "#22c55e",
      "track-radar-analista": "#06b6d4",
      "track-radar-rastreador": "#8b5cf6",
      "track-analista-reuniao": "#38bdf8",
      "track-rastreador-reuniao": "#38bdf8",
      "track-reuniao-leao": "#f59e0b",
    }};

    phasePill.textContent = data.phase_label || "Em execução...";
    setRoomActive(data.active_rooms || [], null);
    const tracks = data.flowing_tracks || [];
    setFlowingTracks(tracks);

    const scr = data.screen || {{ coin: "EM ANÁLISE", sub: "Processando..." }};
    updateLeaoScreen(scr.coin, scr.sub);

    // Jump avatars to previous room without transition, then smoothly glide to live target
    const prevPos = data.prev_positions || {{}};
    Object.entries(AGENTS).forEach(([key, meta]) => {{
      const pName = prevPos[key] || "home";
      const pCoords = meta[pName] || meta.home;
      const g = avatarEls[key].g;
      g.style.transition = "none";
      g.style.transform = `translate(${{pCoords.x}}px, ${{pCoords.y}}px)`;
    }});

    const target = data.agents_live || {{}};
    requestAnimationFrame(() => {{
      requestAnimationFrame(() => {{
        Object.keys(AGENTS).forEach((key) => {{
          avatarEls[key].g.style.transition = "";
        }});
        setAgents(target);
      }});
    }});

    // Emit periodic data particles while the real backend node is executing
    const emitPulse = () => tracks.forEach((t) => spawnParticles(t, TRACK_COLORS[t] || "#38bdf8"));
    emitPulse();
    if (tracks.length && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {{
      const intervalId = setInterval(emitPulse, 2000);
      state.timers.push(intervalId);
    }}
  }}

  initDOM();
  if (INITIAL.mode === "live_stage") {{
    showLiveStage(INITIAL);
  }} else if (INITIAL.mode === "idle") {{
    showIdle();
  }} else if (INITIAL.mode === "error" && !INITIAL.event_log.length) {{
    showFinalState(INITIAL);
  }} else {{
    playTimeline(INITIAL, INITIAL.mode === "simulation");
  }}
}})();
</script>
</body>
</html>
"""


def render_office(payload: dict[str, Any], height: int = 620) -> None:
    components.html(build_office_html(payload), height=height, scrolling=False)
