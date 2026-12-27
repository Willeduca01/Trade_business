import base64
from functools import lru_cache
from io import BytesIO
import json
from pathlib import Path
import re
from typing import Any

from PIL import Image
import streamlit.components.v1 as components

from agents import short_source_label

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
AGENTS_ASSETS_DIR = ASSETS_DIR / "agents"

AGENT_META: dict[str, dict[str, str]] = {
    "radar": {"name": "Radar", "color": "#22c55e", "short": "RD", "room": "estacao_radar"},
    "analista": {"name": "Analista", "color": "#06b6d4", "short": "AN", "room": "estacao_analista"},
    "rastreador": {"name": "Rastreador", "color": "#8b5cf6", "short": "RS", "room": "estacao_rastreador"},
    "leao": {"name": "Leão", "color": "#f59e0b", "short": "LE", "room": "estacao_leao"},
}

# Fallback corporate SVG office when assets/office_bg.png is not yet added
FALLBACK_OFFICE_BG_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720">
  <defs>
    <linearGradient id="bgWall" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#1b1f26"/>
      <stop offset="100%" stop-color="#121417"/>
    </linearGradient>
    <pattern id="woodFloor" width="40" height="24" patternUnits="userSpaceOnUse">
      <rect width="40" height="24" fill="#d8be98"/>
      <path d="M0 12 H40 M20 0 V12 M0 24 H40 M40 12 V24" stroke="#c3a479" stroke-width="0.9" fill="none"/>
    </pattern>
    <linearGradient id="glassTint" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#dbeafe" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#93c5fd" stop-opacity="0.08"/>
    </linearGradient>
    <linearGradient id="roomWall" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#f3ece0"/>
      <stop offset="100%" stop-color="#dfd4c1"/>
    </linearGradient>
    <linearGradient id="tileFloor" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#ebe5da"/>
      <stop offset="100%" stop-color="#d8d0c2"/>
    </linearGradient>
  </defs>
  <rect width="1280" height="720" fill="url(#bgWall)"/>

  <!-- Main floor platform (isometric corporate office) -->
  <polygon points="640,145 1040,375 640,668 240,375" fill="url(#woodFloor)" stroke="#9c7e54" stroke-width="3"/>
  <polygon points="240,375 640,668 640,686 240,393" fill="#8b6f47"/>
  <polygon points="640,668 1040,375 1040,393 640,686" fill="#6f5737"/>

  <!-- Sala de Descanso (left wing) -->
  <polygon points="295,215 470,320 275,468 75,345" fill="url(#tileFloor)" stroke="#b8a991" stroke-width="2.5"/>
  <polygon points="75,345 275,468 275,484 75,361" fill="#afa08a"/>
  <polygon points="275,468 470,320 470,336 275,484" fill="#998b76"/>
  <polygon points="75,345 295,215 295,120 75,250" fill="url(#roomWall)" stroke="#cbbda6" stroke-width="1.5"/>
  <polygon points="295,215 470,320 470,225 295,120" fill="#e6dccb" stroke="#cbbda6" stroke-width="1.5"/>
  <!-- Coffee counter & fridge -->
  <polygon points="118,288 214,230 250,252 154,310" fill="#9b724b" stroke="#6f4e30" stroke-width="1.5"/>
  <rect x="132" y="246" width="28" height="32" rx="3" fill="#374151" stroke="#6b7280"/>
  <rect x="170" y="232" width="22" height="16" rx="2" fill="#4b5563"/>
  <rect x="260" y="220" width="24" height="44" rx="4" fill="#cbd5e1" stroke="#94a3b8"/>
  <ellipse cx="272" cy="215" rx="9" ry="12" fill="#93c5fd" stroke="#60a5fa"/>
  <!-- Warm sofa & armchairs -->
  <polygon points="260,316 322,278 352,296 290,334" fill="#c7b8a3" stroke="#9c8a72" stroke-width="1.5"/>
  <polygon points="185,366 226,340 252,356 211,382" fill="#d6c8b6" stroke="#a69580" stroke-width="1.5"/>
  <polygon points="236,396 277,370 303,386 262,412" fill="#d6c8b6" stroke="#a69580" stroke-width="1.5"/>
  <!-- Coffee table -->
  <polygon points="242,350 288,322 320,342 274,370" fill="#8b6540" stroke="#5e4329" stroke-width="1.2"/>
  <!-- Door to main floor -->
  <polygon points="365,375 415,342 415,270 365,303" fill="#f8fafc" stroke="#94a3b8" stroke-width="2"/>
  <!-- Plant -->
  <circle cx="108" cy="336" r="15" fill="#4d7c0f"/>
  <circle cx="118" cy="326" r="11" fill="#65a30d"/>
  <!-- Label pill -->
  <rect x="98" y="458" width="142" height="28" rx="14" fill="rgba(245,245,244,0.92)"/>
  <text x="169" y="476" text-anchor="middle" font-family="Segoe UI, sans-serif" font-size="13" font-weight="700" fill="#1e293b">Sala de Descanso</text>

  <!-- Sala do Leão (center back glass room) -->
  <polygon points="640,80 865,212 650,342 425,210" fill="url(#roomWall)" stroke="#cbbda6" stroke-width="1.5" opacity="0.22"/>
  <polygon points="425,210 640,80 640,22 425,152" fill="url(#roomWall)" stroke="#cbbda6" stroke-width="1.5"/>
  <polygon points="640,80 865,212 865,154 640,22" fill="#e6dccb" stroke="#cbbda6" stroke-width="1.5"/>
  <!-- Window & TV chart on back wall -->
  <polygon points="480,152 586,88 586,44 480,108" fill="#dbeafe" stroke="#94a3b8" stroke-width="2"/>
  <polygon points="710,98 790,146 790,100 710,52" fill="#1e293b" stroke="#334155" stroke-width="2"/>
  <path d="M 720 100 L 736 96 L 750 108 L 766 94 L 780 112" fill="none" stroke="#22c55e" stroke-width="2.5"/>
  <!-- Rug & executive desk -->
  <polygon points="525,242 628,180 712,230 609,292" fill="#e7dfd1" stroke="#c8bcab"/>
  <polygon points="545,235 628,185 662,205 579,255" fill="#7c4f2b" stroke="#57351b" stroke-width="1.8"/>
  <ellipse cx="566" cy="196" rx="22" ry="13" fill="#92400e" stroke="#451a03"/>
  <!-- Glass partitions -->
  <polygon points="425,210 645,342 645,260 425,128" fill="url(#glassTint)" stroke="#334155" stroke-width="4"/>
  <polygon points="645,342 865,212 865,130 645,260" fill="url(#glassTint)" stroke="#334155" stroke-width="4"/>
  <rect x="612" y="316" width="66" height="24" rx="12" fill="rgba(245,245,244,0.92)"/>
  <text x="645" y="332" text-anchor="middle" font-family="Segoe UI, sans-serif" font-size="12" font-weight="700" fill="#1e293b">Leão</text>

  <!-- Central Trading Desks (Analista left, Rastreador right, Radar front) -->
  <!-- Analista desk -->
  <polygon points="495,438 595,378 632,400 532,460" fill="#b89368" stroke="#7d6040" stroke-width="1.5"/>
  <rect x="528" y="378" width="44" height="26" rx="3" fill="#1f2937" stroke="#06b6d4" stroke-width="1.5" transform="skewY(-26) translate(0, 260)"/>
  <ellipse cx="508" cy="462" rx="18" ry="11" fill="#334155" stroke="#1e293b"/>

  <!-- Rastreador desk -->
  <polygon points="685,378 785,438 748,460 648,400" fill="#b89368" stroke="#7d6040" stroke-width="1.5"/>
  <rect x="688" y="374" width="44" height="26" rx="3" fill="#1f2937" stroke="#8b5cf6" stroke-width="1.5" transform="skewY(26) translate(0, -342)"/>
  <ellipse cx="772" cy="462" rx="18" ry="11" fill="#334155" stroke="#1e293b"/>

  <!-- Radar front desk -->
  <polygon points="562,512 695,432 745,462 612,542" fill="#b89368" stroke="#7d6040" stroke-width="1.5"/>
  <rect x="605" y="452" width="56" height="30" rx="3" fill="#0f172a" stroke="#22c55e" stroke-width="1.6" transform="skewY(-26) translate(0, 305)"/>
  <ellipse cx="628" cy="558" rx="20" ry="12" fill="#1e293b" stroke="#0f172a"/>

  <!-- Sala de Reuniões (right glass room) -->
  <polygon points="852,272 1030,170 1205,274 1025,408" fill="url(#tileFloor)" stroke="#b8a991" stroke-width="2"/>
  <polygon points="1030,170 1205,274 1205,176 1030,72" fill="#e6dccb" stroke="#cbbda6" stroke-width="1.5"/>
  <polygon points="852,272 1030,170 1030,72 852,174" fill="url(#roomWall)" stroke="#cbbda6" stroke-width="1.5"/>
  <!-- Whiteboard & chart TV -->
  <polygon points="895,180 982,128 982,188 895,240" fill="#ffffff" stroke="#94a3b8" stroke-width="2"/>
  <polygon points="1075,146 1152,192 1152,248 1075,202" fill="#ffffff" stroke="#94a3b8" stroke-width="2"/>
  <rect x="1095" y="185" width="8" height="22" fill="#22c55e"/>
  <rect x="1108" y="175" width="8" height="32" fill="#06b6d4"/>
  <rect x="1121" y="188" width="8" height="19" fill="#f59e0b"/>
  <!-- Oval conference table & 4 chairs -->
  <ellipse cx="1028" cy="306" rx="74" ry="40" fill="#b4926c" stroke="#7d6040" stroke-width="2"/>
  <ellipse cx="972" cy="284" rx="16" ry="10" fill="#334155"/>
  <ellipse cx="980" cy="336" rx="16" ry="10" fill="#334155"/>
  <ellipse cx="1078" cy="284" rx="16" ry="10" fill="#334155"/>
  <ellipse cx="1076" cy="336" rx="16" ry="10" fill="#334155"/>
  <!-- Glass front wall -->
  <polygon points="852,272 1025,408 1025,314 852,178" fill="url(#glassTint)" stroke="#334155" stroke-width="4"/>
  <polygon points="1025,408 1205,274 1205,180 1025,314" fill="url(#glassTint)" stroke="#334155" stroke-width="4"/>
  <!-- Plant -->
  <circle cx="1165" cy="296" r="14" fill="#4d7c0f"/>
  <circle cx="1158" cy="286" r="10" fill="#65a30d"/>
  <!-- Label pill -->
  <rect x="1040" y="420" width="142" height="28" rx="14" fill="rgba(245,245,244,0.92)"/>
  <text x="1111" y="438" text-anchor="middle" font-family="Segoe UI, sans-serif" font-size="13" font-weight="700" fill="#1e293b">Sala de Reuniões</text>
</svg>"""


def _fallback_agent_svg(agent_key: str) -> str:
    palettes = {
        "radar": {"top": "#2f6f4e", "pants": "#2f435a", "hair": "#5c3d28", "skin": "#ecc3a5", "acc": "tablet"},
        "analista": {"top": "#93c5e6", "pants": "#3c444d", "hair": "#6b482e", "skin": "#edc5a7", "acc": "glasses"},
        "rastreador": {"top": "#6d5594", "pants": "#2d3138", "hair": "#3b2820", "skin": "#d6a481", "acc": "blazer"},
        "leao": {"top": "#3f434a", "pants": "#2f333a", "hair": "#524c48", "skin": "#e6baa0", "acc": "tie"},
    }
    p = palettes.get(agent_key, palettes["radar"])
    glasses = (
        '<rect x="28" y="21" width="9" height="6" rx="1.5" fill="none" stroke="#111827" stroke-width="1.6"/>'
        '<rect x="43" y="21" width="9" height="6" rx="1.5" fill="none" stroke="#111827" stroke-width="1.6"/>'
        '<line x1="37" y1="24" x2="43" y2="24" stroke="#111827" stroke-width="1.4"/>'
        if p["acc"] == "glasses"
        else ""
    )
    tie = (
        '<polygon points="40,44 36,50 40,76 44,50" fill="#d97706" stroke="#92400e" stroke-width="1"/>'
        if p["acc"] == "tie"
        else ""
    )
    inner_shirt = (
        '<polygon points="34,42 46,42 40,58" fill="#f8fafc"/>'
        if p["acc"] in {"blazer", "tie"}
        else ""
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 155" width="80" height="155">'
        f'<ellipse cx="40" cy="24" rx="14" ry="16" fill="{p["skin"]}" stroke="#1f2937" stroke-width="1.6"/>'
        f'<path d="M26 20 Q26 6 40 6 Q54 6 54 20 Q48 12 40 13 Q32 12 26 20 Z" fill="{p["hair"]}"/>'
        f'{glasses}'
        f'<path d="M20 48 Q20 40 31 40 L49 40 Q60 40 60 48 L64 82 L53 84 L51 60 L51 90 L29 90 L29 60 L27 84 L16 82 Z" fill="{p["top"]}" stroke="#1f2937" stroke-width="1.5"/>'
        f'{inner_shirt}{tie}'
        f'<rect x="29" y="88" width="10" height="54" rx="3" fill="{p["pants"]}" stroke="#1f2937" stroke-width="1.4"/>'
        f'<rect x="41" y="88" width="10" height="54" rx="3" fill="{p["pants"]}" stroke="#1f2937" stroke-width="1.4"/>'
        f'<ellipse cx="33" cy="145" rx="7.5" ry="4" fill="#1f2937"/>'
        f'<ellipse cx="47" cy="145" rx="7.5" ry="4" fill="#1f2937"/>'
        f'</svg>'
    )


def _svg_data_uri(svg_markup: str) -> str:
    encoded = base64.b64encode(svg_markup.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


@lru_cache(maxsize=32)
def _load_image_base64_cached(path_str: str, mtime_ns: int, max_width: int, prefer_webp: bool) -> str:
    with Image.open(path_str) as img:
        has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
        work = img.convert("RGBA" if has_alpha else "RGB")
        if work.width > max_width:
            ratio = max_width / float(work.width)
            new_size = (max_width, max(1, int(round(work.height * ratio))))
            work = work.resize(new_size, Image.Resampling.LANCZOS)

        buf = BytesIO()
        if prefer_webp and not has_alpha:
            work.save(buf, format="WEBP", quality=86, method=4)
            mime = "image/webp"
        elif has_alpha:
            work.save(buf, format="PNG", optimize=True)
            mime = "image/png"
        else:
            work.save(buf, format="JPEG", quality=88, optimize=True)
            mime = "image/jpeg"

        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:{mime};base64,{b64}"


def load_image_base64(path: Path | str, max_width: int = 260, prefer_webp: bool = False) -> str | None:
    p = Path(path)
    if not p.exists() or not p.is_file():
        return None
    try:
        stat = p.stat()
        return _load_image_base64_cached(str(p.resolve()), stat.st_mtime_ns, int(max_width), bool(prefer_webp))
    except Exception:
        return None


def load_office_assets(assets_dir: Path | None = None) -> tuple[str, dict[str, str], list[str]]:
    """Loads office background and 4 character sprites as Base64 data URIs with clean SVG fallbacks."""
    base = assets_dir or ASSETS_DIR
    agents_dir = base / "agents"
    missing: list[str] = []

    bg_uri: str | None = None
    for ext in ("png", "jpg", "jpeg", "webp"):
        candidate = base / f"office_bg.{ext}"
        uri = load_image_base64(candidate, max_width=1440, prefer_webp=True)
        if uri:
            bg_uri = uri
            break
    if not bg_uri:
        bg_uri = _svg_data_uri(FALLBACK_OFFICE_BG_SVG)
        missing.append("assets/office_bg.png")

    agent_uris: dict[str, str] = {}
    for key in AGENT_META:
        candidate = agents_dir / f"{key}.png"
        uri = load_image_base64(candidate, max_width=260, prefer_webp=False)
        if uri:
            agent_uris[key] = uri
        else:
            agent_uris[key] = _svg_data_uri(_fallback_agent_svg(key))
            missing.append(f"assets/agents/{key}.png")

    return bg_uri, agent_uris, missing


def _extract_winner_and_qty(result: dict[str, Any], budget: int) -> tuple[str, int, str]:
    debate = result.get("debate_reuniao") or []
    tese = str(result.get("tese_final_leao") or "")
    top_coins = result.get("top_coins") or []

    coin = ""
    qty = budget

    for turn in reversed(debate):
        if isinstance(turn, dict) and turn.get("coin"):
            coin = str(turn["coin"]).strip().upper()
            try:
                qty = max(1, int(turn.get("quantity") or budget))
            except (TypeError, ValueError):
                qty = budget
            break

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
    """Builds a live_stage payload so characters visibly walk along corridors during graph.stream()."""
    base = build_live_payload(accumulated, budget=budget, error_info=None)
    done = set(completed_nodes)
    top_coins = accumulated.get("top_coins") or []
    top_label = ", ".join(str(c.get("symbol", "")) for c in top_coins[:3] if c.get("symbol")) or "Top 3"
    debate = accumulated.get("debate_reuniao") or []
    consensus_coin = str(debate[-1].get("coin", "")).upper() if debate else ""
    consensus_qty = int(debate[-1].get("quantity") or budget) if debate else budget

    prev = dict(
        prev_positions
        or {"radar": "descanso", "analista": "descanso", "rastreador": "descanso", "leao": "descanso"}
    )

    if stage == "radar":
        phase_label = "Ao vivo • 1/4 Radar varrendo mercado 24h..."
        screen = {"coin": "EM ANÁLISE", "sub": "Radar buscando Top 3...", "show": False}
        agents_live = {
            "radar": {"status": "working", "pos": "radar", "bubble": "Varrendo altas 24h e custo em BRL..."},
            "analista": {"status": "idle", "pos": "descanso", "bubble": ""},
            "rastreador": {"status": "idle", "pos": "descanso", "bubble": ""},
            "leao": {"status": "idle", "pos": "descanso", "bubble": ""},
        }
    elif stage == "parallel":
        phase_label = "Ao vivo • 2/4 Analista || Rastreador em paralelo..."
        screen = {"coin": "EM ANÁLISE", "sub": f"Top 3: {top_label}", "show": False}
        agents_live = {
            "radar": {"status": "done", "pos": "descanso", "bubble": f"Enviadas: {top_label}"},
            "analista": (
                {"status": "done", "pos": "descanso", "bubble": "Indicadores prontos!"}
                if "analista" in done
                else {"status": "working", "pos": "analista", "bubble": "Calculando RSI 14, EMA 20/50 e TVL..."}
            ),
            "rastreador": (
                {"status": "done", "pos": "descanso", "bubble": "Order book pronto!"}
                if "rastreador" in done
                else {"status": "working", "pos": "rastreador", "bubble": "Rastreando order book e baleias..."}
            ),
            "leao": {"status": "idle", "pos": "descanso", "bubble": ""},
        }
    elif stage == "reuniao":
        phase_label = "Ao vivo • 3/4 Comitê debatendo na Sala de Reuniões..."
        screen = {"coin": "REUNIÃO", "sub": "Debate em andamento...", "show": False}
        agents_live = {
            "radar": {"status": "meeting", "pos": "reuniao", "bubble": f"Defendendo {top_label}"},
            "analista": {"status": "meeting", "pos": "reuniao", "bubble": "Cruzando RSI, EMA e TVL..."},
            "rastreador": {"status": "meeting", "pos": "reuniao", "bubble": "Avaliando liquidez e baleias..."},
            "leao": {"status": "meeting", "pos": "reuniao", "bubble": "Buscando consenso de compra..."},
        }
    else:
        phase_label = "Ao vivo • 4/4 Leão consolidando a tese final..."
        screen = {
            "coin": consensus_coin or "DECIDINDO",
            "sub": f"Meta: {consensus_qty} un." if consensus_coin else "Consolidando relatórios...",
            "show": bool(consensus_coin),
        }
        agents_live = {
            "radar": {"status": "done", "pos": "descanso", "bubble": ""},
            "analista": {"status": "done", "pos": "descanso", "bubble": ""},
            "rastreador": {"status": "done", "pos": "descanso", "bubble": ""},
            "leao": {
                "status": "working",
                "pos": "leao",
                "bubble": (
                    f"Redigindo tese: {consensus_coin} ({consensus_qty} un.)..."
                    if consensus_coin
                    else "Consolidando relatórios + macro..."
                ),
            },
        }

    base["mode"] = "live_stage"
    base["stage"] = stage
    base["phase_label"] = phase_label
    base["screen"] = screen
    base["prev_positions"] = prev
    base["agents_live"] = agents_live
    return base


def build_office_html(payload: dict[str, Any], assets_dir: Path | None = None) -> str:
    bg_uri, agent_uris, missing_assets = load_office_assets(assets_dir=assets_dir)
    # Escape closing script sequences safely before embedding JSON in <script>
    payload_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    sprites_json = json.dumps(agent_uris, ensure_ascii=False).replace("</", "<\\/")
    missing_json = json.dumps(missing_assets, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<style>
  :root {{
    color-scheme: only dark;
    --bg: #121417;
    --surface: #181b20;
    --surface-2: #1f242c;
    --border: rgba(148, 163, 184, 0.22);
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

  .app-shell {{
    display: flex;
    flex-direction: column;
    gap: 8px;
    width: 100%;
    max-width: 1280px;
    margin: 0 auto;
    padding: 4px 2px 6px;
    background: var(--bg);
  }}

  /* Thin top control bar outside the 16:9 stage */
  .topbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 7px 12px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    flex-wrap: wrap;
  }}

  .topbar-left {{
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }}

  .brand {{
    font-size: 13px;
    font-weight: 700;
    color: #f8fafc;
    white-space: nowrap;
  }}

  .phase-pill {{
    font-size: 11px;
    font-weight: 600;
    padding: 3px 10px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.14);
    border: 1px solid rgba(56, 189, 248, 0.35);
    color: #7dd3fc;
    white-space: nowrap;
  }}

  .controls {{
    display: flex;
    align-items: center;
    gap: 5px;
    flex-wrap: wrap;
  }}

  button.ctrl {{
    appearance: none;
    border: 1px solid rgba(148, 163, 184, 0.25);
    background: var(--surface-2);
    color: var(--text);
    font-size: 11px;
    font-weight: 600;
    padding: 5px 9px;
    border-radius: 7px;
    cursor: pointer;
    transition: background 0.15s ease, border-color 0.15s ease;
  }}

  button.ctrl:hover {{
    background: #2b323d;
    border-color: rgba(148, 163, 184, 0.48);
  }}

  button.ctrl.sim {{
    background: rgba(245, 158, 11, 0.16);
    border-color: rgba(245, 158, 11, 0.45);
    color: #fde68a;
  }}

  button.ctrl.active {{
    background: rgba(6, 182, 212, 0.22);
    border-color: #06b6d4;
    color: #a5f3fc;
  }}

  /* Strict 16:9 responsive stage */
  .stage-wrap {{
    width: 100%;
    display: flex;
    justify-content: center;
  }}

  .stage {{
    position: relative;
    width: 100%;
    max-width: 1280px;
    aspect-ratio: 16 / 9;
    max-height: 590px;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 12px;
    overflow: hidden;
    user-select: none;
  }}

  .stage.is-calibrating {{
    cursor: crosshair;
    outline: 2px dashed rgba(245, 158, 11, 0.7);
    outline-offset: -2px;
  }}

  .office-bg {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
    pointer-events: none;
  }}

  /* Clickable room hotspots */
  .room-hotspot {{
    position: absolute;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    cursor: pointer;
    z-index: 5;
    padding: 0;
    transition: background 0.18s ease, border-color 0.18s ease;
  }}

  .room-hotspot:hover {{
    background: rgba(56, 189, 248, 0.08);
    border-color: rgba(56, 189, 248, 0.35);
  }}

  /* Discreet notice when optional PNG assets are missing */
  .missing-badge {{
    position: absolute;
    top: 10px;
    left: 10px;
    z-index: 2500;
    max-width: 420px;
    font-size: 10px;
    line-height: 1.35;
    padding: 5px 9px;
    border-radius: 8px;
    background: rgba(24, 27, 32, 0.88);
    border: 1px solid rgba(245, 158, 11, 0.42);
    color: #fde68a;
  }}

  /* Executive result card above Leão's room */
  .leao-card {{
    position: absolute;
    top: 4%;
    left: 50%;
    transform: translateX(-50%);
    z-index: 2100;
    min-width: 180px;
    padding: 7px 14px;
    border-radius: 10px;
    background: rgba(24, 27, 32, 0.92);
    border: 1px solid rgba(245, 158, 11, 0.6);
    box-shadow: 0 10px 26px rgba(0, 0, 0, 0.55);
    text-align: center;
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.25s ease;
  }}

  .leao-card.is-visible {{
    opacity: 1;
  }}

  .leao-card.is-error {{
    border-color: rgba(239, 68, 68, 0.8);
  }}

  .leao-card-label {{
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 0.5px;
    text-transform: uppercase;
    color: #fbbf24;
  }}

  .leao-card.is-error .leao-card-label {{
    color: #fca5a5;
  }}

  .leao-card-coin {{
    font-size: 14px;
    font-weight: 800;
    color: #f8fafc;
    margin-top: 1px;
  }}

  .leao-card-sub {{
    font-size: 10px;
    color: #cbd5e1;
  }}

  /* Character layers (transform-origin at feet) */
  .actors-layer,
  .bubbles-layer {{
    position: absolute;
    inset: 0;
    pointer-events: none;
  }}

  .bubbles-layer {{
    z-index: 2000;
  }}

  .agent-actor {{
    position: absolute;
    transform: translate(-50%, -100%);
    transform-origin: 50% 100%;
    transition: left 1.15s ease-in-out, top 1.15s ease-in-out;
    pointer-events: auto;
    cursor: pointer;
    background: transparent;
    border: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    height: 16.5%;
    width: auto;
  }}

  .agent-actor:focus-visible {{
    outline: 2px solid #7dd3fc;
    outline-offset: 3px;
    border-radius: 8px;
  }}

  .agent-shadow {{
    position: absolute;
    bottom: 11px;
    left: 50%;
    transform: translateX(-50%);
    width: 38px;
    height: 9px;
    border-radius: 50%;
    background: radial-gradient(ellipse at center, rgba(0, 0, 0, 0.55) 0%, rgba(0, 0, 0, 0) 75%);
    pointer-events: none;
    z-index: 0;
  }}

  .agent-sprite-wrap {{
    position: relative;
    z-index: 1;
    height: calc(100% - 14px);
    display: flex;
    justify-content: center;
    align-items: flex-end;
    transform-origin: 50% 100%;
    transition: transform 0.2s ease;
  }}

  .agent-actor.is-flipped .agent-sprite-wrap {{
    transform: scaleX(-1);
  }}

  .agent-actor.is-walking .agent-sprite {{
    animation: walkBob 0.36s ease-in-out infinite alternate;
  }}

  .agent-actor.is-working .agent-sprite {{
    animation: workFocus 1.4s ease-in-out infinite;
  }}

  .agent-sprite {{
    height: 100%;
    width: auto;
    object-fit: contain;
    display: block;
    filter: drop-shadow(0 3px 6px rgba(0, 0, 0, 0.45));
    pointer-events: none;
  }}

  .agent-badge {{
    position: relative;
    z-index: 2;
    margin-top: -3px;
    display: inline-flex;
    align-items: center;
    gap: 3px;
    padding: 1px 6px;
    border-radius: 999px;
    background: rgba(24, 27, 32, 0.92);
    border: 1px solid rgba(148, 163, 184, 0.35);
    color: #f8fafc;
    font-size: 9px;
    font-weight: 700;
    white-space: nowrap;
    box-shadow: 0 3px 10px rgba(0, 0, 0, 0.45);
  }}

  .status-dot {{
    width: 6px;
    height: 6px;
    border-radius: 999px;
    background: #64748b;
    flex-shrink: 0;
  }}

  .status-dot.st-idle {{ background: #94a3b8; }}
  .status-dot.st-working {{ background: #f59e0b; }}
  .status-dot.st-meeting {{ background: #38bdf8; }}
  .status-dot.st-done {{ background: #22c55e; }}
  .status-dot.st-error {{ background: #ef4444; }}

  /* HQ Speech bubbles always rendered ABOVE every character */
  .speech-bubble {{
    position: absolute;
    transform: translate(-50%, calc(-100% - 96px));
    max-width: 220px;
    min-width: 120px;
    padding: 7px 10px;
    border-radius: 10px;
    background: #181b20ee;
    border: 1.5px solid rgba(148, 163, 184, 0.45);
    color: #f1f5f9;
    font-size: 10.5px;
    line-height: 1.32;
    box-shadow: 0 10px 26px rgba(0, 0, 0, 0.6);
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.22s ease, left 0.25s ease, top 0.25s ease;
  }}

  .speech-bubble.is-visible {{
    opacity: 1;
  }}

  .speech-speaker {{
    font-size: 9.5px;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.4px;
    margin-bottom: 2px;
  }}

  /* Calibration toast & pin */
  .calib-toast {{
    position: absolute;
    bottom: 10px;
    left: 50%;
    transform: translateX(-50%);
    z-index: 2600;
    padding: 6px 12px;
    border-radius: 8px;
    background: rgba(24, 27, 32, 0.95);
    border: 1px solid #f59e0b;
    color: #fde68a;
    font-size: 11px;
    font-weight: 600;
    display: none;
    pointer-events: none;
  }}

  .calib-toast.is-visible {{
    display: block;
  }}

  .calib-pin {{
    position: absolute;
    width: 10px;
    height: 10px;
    border-radius: 999px;
    background: #f59e0b;
    border: 2px solid #fff;
    transform: translate(-50%, -50%);
    z-index: 2550;
    pointer-events: none;
    display: none;
  }}

  /* Horizontal 4-card team bar below the 16:9 stage (zero right-edge clipping) */
  .team-bar {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 8px;
    width: 100%;
  }}

  .team-card {{
    display: grid;
    grid-template-columns: 38px minmax(0, 1fr) auto;
    align-items: center;
    gap: 9px;
    padding: 8px 10px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    color: var(--text);
    cursor: pointer;
    text-align: left;
    transition: border-color 0.15s ease, background 0.15s ease;
  }}

  .team-card:hover {{
    background: var(--surface-2);
    border-color: rgba(148, 163, 184, 0.48);
  }}

  .team-avatar-box {{
    width: 38px;
    height: 38px;
    border-radius: 999px;
    overflow: hidden;
    background: #0f1318;
    border: 2px solid rgba(148, 163, 184, 0.35);
    display: flex;
    justify-content: center;
    align-items: flex-start;
    flex-shrink: 0;
  }}

  .team-avatar-img {{
    width: 120%;
    height: auto;
    margin-top: 2px;
    object-fit: cover;
  }}

  .team-meta {{
    min-width: 0;
  }}

  .team-name {{
    font-size: 12px;
    font-weight: 700;
    line-height: 1.15;
    display: flex;
    align-items: center;
    gap: 5px;
  }}

  .team-room {{
    font-size: 10px;
    color: var(--muted);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    margin-top: 2px;
  }}

  .team-state {{
    font-size: 10px;
    font-weight: 600;
    color: #cbd5e1;
    margin-top: 1px;
  }}

  .team-state.st-working {{ color: #fde68a; }}
  .team-state.st-meeting {{ color: #7dd3fc; }}
  .team-state.st-done {{ color: #86efac; }}
  .team-state.st-error {{ color: #fca5a5; }}

  .source-pill {{
    font-size: 9.5px;
    font-weight: 700;
    padding: 3px 7px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.13);
    border: 1px solid rgba(56, 189, 248, 0.3);
    color: #bae6fd;
    white-space: nowrap;
  }}

  /* Native <dialog> translucent inspection drawer */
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
    background: rgba(2, 6, 23, 0.65);
    backdrop-filter: blur(2px);
  }}

  .drawer-sheet {{
    position: fixed;
    top: 12px;
    right: 12px;
    bottom: 12px;
    width: min(410px, calc(100vw - 24px));
    background: rgba(24, 27, 32, 0.96);
    backdrop-filter: blur(12px);
    border: 1px solid rgba(148, 163, 184, 0.34);
    border-radius: 14px;
    color: var(--text);
    display: flex;
    flex-direction: column;
    box-shadow: 0 20px 52px rgba(0, 0, 0, 0.7);
    overflow: hidden;
  }}

  .drawer-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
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
    background: var(--surface-2);
    color: #f8fafc;
    border-radius: 8px;
    width: 28px;
    height: 28px;
    cursor: pointer;
    font-size: 16px;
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
    background: rgba(11, 14, 18, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 10px;
    padding: 10px;
    font-size: 11.5px;
    color: #cbd5e1;
  }}

  .debate-card {{
    background: rgba(31, 36, 44, 0.8);
    border: 1px solid rgba(148, 163, 184, 0.22);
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

  @keyframes walkBob {{
    from {{ transform: translateY(0px); }}
    to {{ transform: translateY(-6px); }}
  }}

  @keyframes workFocus {{
    0%, 100% {{ transform: translateY(0px); }}
    50% {{ transform: translateY(-2.5px); }}
  }}

  @media (prefers-reduced-motion: reduce) {{
    .agent-actor {{ transition: none !important; }}
    .agent-actor.is-walking .agent-sprite,
    .agent-actor.is-working .agent-sprite {{
      animation: none !important;
    }}
  }}
</style>
</head>
<body>
<div class="app-shell">
  <header class="topbar">
    <div class="topbar-left">
      <span class="brand">Crypto Leão Office</span>
      <span class="phase-pill" id="phase-pill">Aguardando rodada</span>
    </div>
    <div class="controls">
      <button type="button" class="ctrl sim" id="btn-sim">Simular Escritório</button>
      <button type="button" class="ctrl" id="btn-replay">Assistir Replay</button>
      <button type="button" class="ctrl active" id="btn-1x" data-speed="1">1x</button>
      <button type="button" class="ctrl" id="btn-2x" data-speed="2">2x</button>
      <button type="button" class="ctrl" id="btn-final">Final</button>
      <button type="button" class="ctrl" id="btn-calib">Calibrar Posições</button>
    </div>
  </header>

  <div class="stage-wrap">
    <div class="stage" id="stage" aria-label="Escritório virtual 2D realista 16:9">
      <img class="office-bg" id="office-bg" src="{bg_uri}" alt="Planta isométrica do escritório corporativo" />

      <!-- Clickable room hotspots -->
      <button type="button" class="room-hotspot" data-room="descanso" style="left:6%;top:32%;width:27%;height:38%;" aria-label="Sala de Descanso"></button>
      <button type="button" class="room-hotspot" data-room="leao" style="left:36%;top:10%;width:29%;height:34%;" aria-label="Sala do Leão"></button>
      <button type="button" class="room-hotspot" data-room="reuniao" style="left:67%;top:22%;width:27%;height:42%;" aria-label="Sala de Reuniões"></button>

      <!-- Discreet missing assets notice -->
      <div class="missing-badge" id="missing-badge" hidden></div>

      <!-- Result card above Leão's room -->
      <div class="leao-card" id="leao-card">
        <div class="leao-card-label" id="leao-card-label">Decisão Final</div>
        <div class="leao-card-coin" id="leao-card-coin">AGUARDANDO</div>
        <div class="leao-card-sub" id="leao-card-sub">Meta: 100 un.</div>
      </div>

      <!-- Character sprites layer (dynamic z-index by y) -->
      <div class="actors-layer" id="actors-layer"></div>

      <!-- Speech bubbles layer (always above all characters) -->
      <div class="bubbles-layer" id="bubbles-layer"></div>

      <!-- Calibration helper -->
      <div class="calib-pin" id="calib-pin"></div>
      <div class="calib-toast" id="calib-toast"></div>
    </div>
  </div>

  <!-- Horizontal 4-card team bar below the 16:9 stage -->
  <section class="team-bar" id="team-bar" aria-label="Status da equipe"></section>
</div>

<!-- Native <dialog> translucent inspection drawer -->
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
<script id="office-sprites" type="application/json">{sprites_json}</script>
<script id="office-missing" type="application/json">{missing_json}</script>
<script>
(() => {{
  const INITIAL = JSON.parse(document.getElementById("office-payload").textContent);
  const SPRITES = JSON.parse(document.getElementById("office-sprites").textContent);
  const MISSING = JSON.parse(document.getElementById("office-missing").textContent);

  const AGENTS = {{
    radar:      {{ name: "Radar",      color: "#22c55e" }},
    analista:   {{ name: "Analista",   color: "#06b6d4" }},
    rastreador: {{ name: "Rastreador", color: "#8b5cf6" }},
    leao:       {{ name: "Leão",       color: "#f59e0b" }},
  }};

  // Percentage coordinates (x%, y%) anchored at each character's feet inside the 16:9 stage
  const ROOM_COORDS = {{
    descanso: {{
      leao:       {{ x: 14.5, y: 49.0 }},
      analista:   {{ x: 26.8, y: 50.8 }},
      radar:      {{ x: 15.8, y: 63.0 }},
      rastreador: {{ x: 22.8, y: 66.5 }},
    }},
    radar:      {{ x: 47.6, y: 84.5 }},
    analista:   {{ x: 41.2, y: 69.2 }},
    rastreador: {{ x: 58.6, y: 69.2 }},
    leao:       {{ x: 53.6, y: 45.2 }},
    reuniao: {{
      analista:   {{ x: 78.2, y: 46.2 }},
      leao:       {{ x: 85.4, y: 48.8 }},
      radar:      {{ x: 75.5, y: 56.8 }},
      rastreador: {{ x: 82.8, y: 59.8 }},
    }},
  }};

  // Corridor/door waypoints so characters walk through doors instead of across walls
  const WAYPOINTS = {{
    door_descanso: {{ x: 31.8, y: 57.5 }},
    hall_center:   {{ x: 50.0, y: 58.5 }},
    door_leao:     {{ x: 50.5, y: 48.0 }},
    door_reuniao:  {{ x: 69.0, y: 53.5 }},
  }};

  const ROOM_LABELS = {{
    descanso: "Sala de Descanso",
    radar: "Estação Radar",
    analista: "Estação Analista",
    rastreador: "Estação Rastreador",
    leao: "Sala do Leão",
    reuniao: "Sala de Reuniões",
  }};

  const STATUS_LABELS = {{
    idle: "Descansando",
    working: "Trabalhando",
    meeting: "Em Reunião",
    done: "Concluído",
    error: "Erro",
  }};

  const IDLE_MESSAGES = {{
    radar: ["Aguardando rodada...", "De olho no mercado..."],
    analista: ["Pegando café...", "Revisando gráficos..."],
    rastreador: ["Aguardando rodada...", "Vigiando baleias..."],
    leao: ["Pronto para decidir", "Aguardando comitê..."],
  }};

  const stageEl = document.getElementById("stage");
  const actorsLayer = document.getElementById("actors-layer");
  const bubblesLayer = document.getElementById("bubbles-layer");
  const teamBar = document.getElementById("team-bar");
  const phasePill = document.getElementById("phase-pill");
  const missingBadge = document.getElementById("missing-badge");
  const leaoCard = document.getElementById("leao-card");
  const leaoCardLabel = document.getElementById("leao-card-label");
  const leaoCardCoin = document.getElementById("leao-card-coin");
  const leaoCardSub = document.getElementById("leao-card-sub");
  const calibBtn = document.getElementById("btn-calib");
  const calibPin = document.getElementById("calib-pin");
  const calibToast = document.getElementById("calib-toast");
  const drawer = document.getElementById("detail-drawer");
  const drawerSheet = document.getElementById("drawer-sheet");
  const drawerTitle = document.getElementById("drawer-title");
  const drawerBody = document.getElementById("drawer-body");

  const state = {{
    data: INITIAL,
    speed: 1,
    timers: [],
    calibrating: window.location.search.includes("calibrate"),
    agentState: {{
      radar:      {{ status: "idle", room: "descanso", x: ROOM_COORDS.descanso.radar.x, y: ROOM_COORDS.descanso.radar.y, bubble: "", flipped: false, walking: false }},
      analista:   {{ status: "idle", room: "descanso", x: ROOM_COORDS.descanso.analista.x, y: ROOM_COORDS.descanso.analista.y, bubble: "", flipped: false, walking: false }},
      rastreador: {{ status: "idle", room: "descanso", x: ROOM_COORDS.descanso.rastreador.x, y: ROOM_COORDS.descanso.rastreador.y, bubble: "", flipped: false, walking: false }},
      leao:       {{ status: "idle", room: "descanso", x: ROOM_COORDS.descanso.leao.x, y: ROOM_COORDS.descanso.leao.y, bubble: "", flipped: false, walking: false }},
    }},
  }};

  const actorEls = {{}};
  const bubbleEls = {{}};
  const cardEls = {{}};

  function el(tag, className, text) {{
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }}

  function clearTimers() {{
    state.timers.forEach((id) => {{
      clearTimeout(id);
      clearInterval(id);
    }});
    state.timers = [];
  }}

  function schedule(fn, ms) {{
    const id = setTimeout(fn, Math.max(80, ms / state.speed));
    state.timers.push(id);
    return id;
  }}

  function getRoomCoord(room, agentKey) {{
    const entry = ROOM_COORDS[room];
    if (!entry) return ROOM_COORDS.descanso[agentKey];
    if (typeof entry.x === "number") return entry;
    return entry[agentKey] || ROOM_COORDS.descanso[agentKey];
  }}

  function buildWaypoints(fromRoom, toRoom, agentKey) {{
    const target = getRoomCoord(toRoom, agentKey);
    if (fromRoom === toRoom) return [target];
    const pts = [];
    if (fromRoom === "descanso") pts.push(WAYPOINTS.door_descanso);
    if (fromRoom === "leao") pts.push(WAYPOINTS.door_leao);
    if (fromRoom === "reuniao") pts.push(WAYPOINTS.door_reuniao);
    if (fromRoom !== toRoom) pts.push(WAYPOINTS.hall_center);
    if (toRoom === "descanso") pts.push(WAYPOINTS.door_descanso);
    if (toRoom === "leao") pts.push(WAYPOINTS.door_leao);
    if (toRoom === "reuniao") pts.push(WAYPOINTS.door_reuniao);
    pts.push(target);
    return pts;
  }}

  function initDOM() {{
    if (MISSING && MISSING.length) {{
      missingBadge.hidden = false;
      missingBadge.textContent = `Fallback SVG ativo (faltando: ${{MISSING.join(", ")}})`;
    }}

    Object.entries(AGENTS).forEach(([key, meta]) => {{
      const cur = state.agentState[key];

      // Character button in stage
      const actor = el("button", "agent-actor");
      actor.type = "button";
      actor.setAttribute("aria-label", `Agente ${{meta.name}}`);
      actor.addEventListener("click", (e) => {{
        if (state.calibrating) return;
        e.stopPropagation();
        openAgentDrawer(key);
      }});

      const shadow = el("div", "agent-shadow");
      const wrap = el("div", "agent-sprite-wrap");
      const img = el("img", "agent-sprite");
      img.src = SPRITES[key];
      img.alt = meta.name;
      img.draggable = false;
      wrap.appendChild(img);

      const badge = el("div", "agent-badge");
      const dot = el("span", "status-dot st-idle");
      const nm = el("span", "", meta.name);
      badge.append(dot, nm);

      actor.append(shadow, wrap, badge);
      actorsLayer.appendChild(actor);
      actorEls[key] = {{ actor, dot }};

      // Speech bubble in top overlay layer (never occluded by other characters)
      const bubble = el("div", "speech-bubble");
      bubble.style.borderColor = meta.color;
      const spk = el("div", "speech-speaker", meta.name);
      spk.style.color = meta.color;
      const btxt = el("div", "speech-text", "");
      bubble.append(spk, btxt);
      bubblesLayer.appendChild(bubble);
      bubbleEls[key] = {{ bubble, btxt }};

      // Bottom horizontal team card
      const card = el("button", "team-card");
      card.type = "button";
      card.addEventListener("click", () => openAgentDrawer(key));

      const avatarBox = el("div", "team-avatar-box");
      avatarBox.style.borderColor = meta.color;
      const thumb = el("img", "team-avatar-img");
      thumb.src = SPRITES[key];
      thumb.alt = "";
      avatarBox.appendChild(thumb);

      const metaBox = el("div", "team-meta");
      const nameRow = el("div", "team-name");
      const cDot = el("span", "status-dot st-idle");
      nameRow.append(cDot, el("span", "", meta.name));
      const roomTxt = el("div", "team-room", ROOM_LABELS[cur.room]);
      const stTxt = el("div", "team-state st-idle", STATUS_LABELS[cur.status]);
      metaBox.append(nameRow, roomTxt, stTxt);

      const srcPill = el("div", "source-pill", "—");
      card.append(avatarBox, metaBox, srcPill);
      teamBar.appendChild(card);
      cardEls[key] = {{ cDot, roomTxt, stTxt, srcPill }};
    }});

    document.querySelectorAll(".room-hotspot").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        if (state.calibrating) return;
        const room = btn.getAttribute("data-room");
        if (room === "leao") return openAgentDrawer("leao");
        openRoomDrawer(room);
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

    if (state.calibrating) {{
      calibBtn.classList.add("active");
      stageEl.classList.add("is-calibrating");
    }}
    calibBtn.addEventListener("click", () => {{
      state.calibrating = !state.calibrating;
      calibBtn.classList.toggle("active", state.calibrating);
      stageEl.classList.toggle("is-calibrating", state.calibrating);
      calibPin.style.display = "none";
      calibToast.classList.remove("is-visible");
    }});

    stageEl.addEventListener("click", (e) => {{
      if (!state.calibrating) return;
      const rect = stageEl.getBoundingClientRect();
      const x = ((e.clientX - rect.left) / rect.width) * 100;
      const y = ((e.clientY - rect.top) / rect.height) * 100;
      const txt = `{{ x: ${{x.toFixed(1)}}, y: ${{y.toFixed(1)}} }}`;
      calibPin.style.left = `${{x.toFixed(1)}}%`;
      calibPin.style.top = `${{y.toFixed(1)}}%`;
      calibPin.style.display = "block";
      calibToast.textContent = `Coordenada: ${{txt}}`;
      calibToast.classList.add("is-visible");
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(txt).catch(() => {{}});
      }}
    }});
  }}

  function renderAll() {{
    const srcMap = state.data.sources || {{}};
    Object.entries(AGENTS).forEach(([key]) => {{
      const cur = state.agentState[key];
      const ui = actorEls[key];
      const bu = bubbleEls[key];
      const cd = cardEls[key];

      ui.actor.style.left = `${{cur.x}}%`;
      ui.actor.style.top = `${{cur.y}}%`;
      ui.actor.style.zIndex = String(Math.round(cur.y * 10));
      ui.actor.classList.toggle("is-flipped", !!cur.flipped);
      ui.actor.classList.toggle("is-walking", !!cur.walking);
      ui.actor.classList.toggle("is-working", !cur.walking && (cur.status === "working" || cur.status === "meeting"));
      ui.dot.className = `status-dot st-${{cur.status}}`;

      // Clamp bubble horizontally so it never clips at left/right edges
      const bx = Math.min(84, Math.max(16, cur.x));
      bu.bubble.style.left = `${{bx}}%`;
      bu.bubble.style.top = `${{Math.max(24, cur.y)}}%`;
      if (cur.bubble) {{
        bu.btxt.textContent = cur.bubble;
        bu.bubble.classList.add("is-visible");
      }} else {{
        bu.bubble.classList.remove("is-visible");
      }}

      cd.cDot.className = `status-dot st-${{cur.status}}`;
      cd.roomTxt.textContent = ROOM_LABELS[cur.room] || cur.room;
      cd.stTxt.textContent = STATUS_LABELS[cur.status] || cur.status;
      cd.stTxt.className = `team-state st-${{cur.status}}`;
      cd.srcPill.textContent = srcMap[key] || "—";
    }});
  }}

  function setLeaoCard(show, label, coin, sub, isError) {{
    leaoCard.classList.toggle("is-visible", !!show);
    leaoCard.classList.toggle("is-error", !!isError);
    if (label) leaoCardLabel.textContent = label;
    if (coin) leaoCardCoin.textContent = coin;
    if (sub) leaoCardSub.textContent = sub;
  }}

  function moveAgent(key, targetRoom, status, bubble, immediate) {{
    const cur = state.agentState[key];
    const fromRoom = cur.room;
    const dest = getRoomCoord(targetRoom, key);
    if (immediate || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {{
      const actor = actorEls[key].actor;
      actor.style.transition = "none";
      cur.room = targetRoom;
      cur.x = dest.x;
      cur.y = dest.y;
      cur.status = status;
      cur.bubble = bubble || "";
      cur.walking = false;
      renderAll();
      requestAnimationFrame(() => {{ actor.style.transition = ""; }});
      return;
    }}

    const route = buildWaypoints(fromRoom, targetRoom, key);
    cur.status = status;
    cur.room = targetRoom;
    cur.bubble = "";

    const stepMs = Math.max(260, 520 / state.speed);
    route.forEach((pt, idx) => {{
      schedule(() => {{
        const prevX = cur.x;
        if (Math.abs(pt.x - prevX) > 0.5) cur.flipped = pt.x < prevX;
        cur.x = pt.x;
        cur.y = pt.y;
        cur.walking = idx < route.length - 1;
        if (idx === route.length - 1) {{
          cur.walking = false;
          if (bubble) cur.bubble = bubble;
        }}
        renderAll();
      }}, idx * stepMs);
    }});
  }}

  function showIdle() {{
    clearTimers();
    phasePill.textContent = "Aguardando rodada";
    setLeaoCard(false);
    Object.keys(AGENTS).forEach((k) => {{
      const msg = k === "radar" ? "Aguardando rodada..." : (k === "analista" ? "Pegando café..." : "");
      moveAgent(k, "descanso", "idle", msg, true);
    }});

    const tick = () => {{
      if (phasePill.textContent !== "Aguardando rodada") return;
      const keys = Object.keys(AGENTS);
      const chosen = keys[Math.floor(Math.random() * keys.length)];
      const phrases = IDLE_MESSAGES[chosen];
      const phrase = phrases[Math.floor(Math.random() * phrases.length)];
      keys.forEach((k) => {{ state.agentState[k].bubble = k === chosen ? phrase : ""; }});
      renderAll();
      schedule(tick, 3400);
    }};
    schedule(tick, 3200);
  }}

  function showFinalState(data) {{
    const winner = data.winner || {{ coin: "—", quantity: data.budget || 100 }};
    const err = data.error;
    phasePill.textContent = err
      ? `Erro em ${{err.agent}}`
      : (data.mode === "simulation" ? "Simulação concluída" : "Rodada concluída");

    if (err) {{
      setLeaoCard(true, `Erro • ${{err.agent}}`, "INTERROMPIDO", "Clique no agente para detalhes", true);
    }} else {{
      setLeaoCard(true, "Tese Final do Leão", winner.coin, `Qtd sugerida: ${{winner.quantity}} un.`, false);
    }}

    Object.keys(AGENTS).forEach((k) => {{
      const isErr = err && err.agent === k;
      if (k === "leao") {{
        moveAgent(k, "leao", isErr ? "error" : "done", isErr ? "Execução interrompida." : `Decisão: ${{winner.coin}} (${{winner.quantity}} un.)`, true);
      }} else {{
        moveAgent(k, "descanso", isErr ? "error" : "done", isErr ? "Falha nesta etapa." : "", true);
      }}
    }});
  }}

  function showLiveStage(data) {{
    clearTimers();
    phasePill.textContent = data.phase_label || "Em execução...";
    const scr = data.screen || {{ show: false }};
    setLeaoCard(!!scr.show, "Sala do Leão", scr.coin || "DECIDINDO", scr.sub || "", false);

    const prevPos = data.prev_positions || {{}};
    const target = data.agents_live || {{}};
    Object.keys(AGENTS).forEach((k) => {{
      const prevRoom = prevPos[k] || "descanso";
      moveAgent(k, prevRoom, state.agentState[k].status, "", true);
    }});

    requestAnimationFrame(() => {{
      Object.keys(AGENTS).forEach((k) => {{
        const t = target[k];
        if (!t) return;
        moveAgent(k, t.pos || "descanso", t.status || "idle", t.bubble || "", false);
      }});
    }});
  }}

  function playTimeline(data, isSim) {{
    clearTimers();
    if (!data || data.mode === "idle") {{
      showIdle();
      return;
    }}
    const prefix = isSim ? "[Simulação] " : "";
    const topLabel = (data.top_coins || []).map((c) => c.symbol).slice(0, 3).join(", ") || "Top 3";
    const debate = (data.debate && data.debate.length)
      ? data.debate
      : [
          {{ agent: "radar", coin: (data.winner || {{}}).coin || "—", quantity: data.budget || 100, message: `Top 3 enviadas: ${{topLabel}}.` }},
          {{ agent: "leao", coin: (data.winner || {{}}).coin || "—", quantity: (data.winner || {{}}).quantity || 100, message: "Consolidando tese final." }},
        ];
    const winner = data.winner || {{ coin: "—", quantity: data.budget || 100 }};

    // Start everyone in the lounge
    Object.keys(AGENTS).forEach((k) => moveAgent(k, "descanso", "idle", "", true));
    setLeaoCard(false);

    // 1. Radar
    phasePill.textContent = `${{prefix}}1/4 Radar varrendo mercado 24h`;
    moveAgent("radar", "radar", "working", "Varrendo altas 24h e custo em BRL...", false);

    // 2. Analista || Rastreador
    schedule(() => {{
      phasePill.textContent = `${{prefix}}2/4 Analista || Rastreador em paralelo`;
      moveAgent("radar", "descanso", "done", `Enviadas: ${{topLabel}}`, false);
      moveAgent("analista", "analista", "working", "Calculando RSI 14, EMA 20/50 e TVL...", false);
      moveAgent("rastreador", "rastreador", "working", "Rastreando order book e baleias...", false);
    }}, 3200);

    // 3. Sala de Reuniões
    const meetingStart = 6800;
    schedule(() => {{
      phasePill.textContent = `${{prefix}}3/4 Debate na Sala de Reuniões`;
      Object.keys(AGENTS).forEach((k) => moveAgent(k, "reuniao", "meeting", "", false));
    }}, meetingStart);

    debate.forEach((turn, idx) => {{
      schedule(() => {{
        const speaker = AGENTS[turn.agent] ? turn.agent : "leao";
        Object.keys(AGENTS).forEach((k) => {{
          state.agentState[k].bubble = k === speaker
            ? `${{turn.message}} (${{turn.coin}} • ${{turn.quantity}} un.)`
            : "";
        }});
        renderAll();
      }}, meetingStart + 1900 + idx * 2100);
    }});

    // 4. Leão Decisão Final
    const leaoStart = meetingStart + 2100 + debate.length * 2100;
    schedule(() => {{
      if (data.error) {{
        showFinalState(data);
        return;
      }}
      phasePill.textContent = `${{prefix}}4/4 Decisão Final do Leão`;
      moveAgent("radar", "descanso", "done", "", false);
      moveAgent("analista", "descanso", "done", "", false);
      moveAgent("rastreador", "descanso", "done", "", false);
      moveAgent("leao", "leao", "working", `Tese final: ${{winner.coin}} (${{winner.quantity}} un.)`, false);
      setLeaoCard(true, "Tese Final do Leão", winner.coin, `Qtd sugerida: ${{winner.quantity}} un.`, false);
    }}, leaoStart);

    schedule(() => showFinalState(data), leaoStart + 2600);
  }}

  function openAgentDrawer(key) {{
    const meta = AGENTS[key];
    if (!meta) return;
    drawerTitle.textContent = `${{meta.name}} — Detalhes do Agente`;
    drawerBody.replaceChildren();

    const chips = el("div");
    chips.appendChild(el("span", "drawer-chip", STATUS_LABELS[state.agentState[key].status] || "Descansando"));
    chips.appendChild(el("span", "drawer-chip", `Sala: ${{ROOM_LABELS[state.agentState[key].room] || state.agentState[key].room}}`));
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
    drawerTitle.textContent = ROOM_LABELS[roomId] || "Sala";
    drawerBody.replaceChildren();

    if (roomId === "reuniao") {{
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
        const lines = events.map((ev) => `[${{ev.timestamp || "--:--"}}] ${{String(ev.agent || "").toUpperCase()}} (${{ev.source || "—"}}): ${{ev.summary}}`);
        drawerBody.appendChild(el("div", "drawer-pre", lines.join("\\n")));
      }}
    }}
    drawer.showModal();
  }}

  initDOM();
  renderAll();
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


def render_office(payload: dict[str, Any], height: int = 780) -> None:
    components.html(build_office_html(payload), height=height, scrolling=False)
