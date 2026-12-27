import json
import re
from typing import Any

from agents import AgentState, extract_text, get_llm, get_model_name, log_agent, make_event

VALID_AGENTS = ("radar", "analista", "rastreador", "leao")
AGENT_ALIAS = {
    "radar": "radar",
    "analista": "analista",
    "rastreador": "rastreador",
    "baleias": "rastreador",
    "leao": "leao",
    "leão": "leao",
}


def _normalize_agent(raw: Any, fallback_idx: int) -> str:
    text = str(raw or "").strip().lower()
    if text in AGENT_ALIAS:
        return AGENT_ALIAS[text]
    for key, val in AGENT_ALIAS.items():
        if key in text:
            return val
    return VALID_AGENTS[fallback_idx % len(VALID_AGENTS)]


def _normalize_quantity(raw: Any, default_qty: int) -> int:
    if isinstance(raw, (int, float)) and raw > 0:
        return max(1, int(round(raw)))
    match = re.search(r"\d+", str(raw or ""))
    if match:
        val = int(match.group(0))
        if val > 0:
            return val
    return max(1, default_qty)


def _fallback_debate(raw_text: str, top_coins: list[dict[str, Any]], budget: int) -> list[dict[str, Any]]:
    lead_coin = top_coins[0]["symbol"] if top_coins else "N/A"
    alt_coin = top_coins[1]["symbol"] if len(top_coins) > 1 else lead_coin
    snippet = re.sub(r"\s+", " ", raw_text or "").strip()
    if len(snippet) > 180:
        snippet = snippet[:177] + "..."
    return [
        {
            "agent": "radar",
            "position": "Triagem 24h",
            "coin": lead_coin,
            "quantity": budget,
            "message": f"Trouxe {lead_coin} e {alt_coin} com melhor equilíbrio entre alta 24h e liquidez para a meta de {budget} un.",
        },
        {
            "agent": "analista",
            "position": "Leitura Técnica",
            "coin": lead_coin,
            "quantity": budget,
            "message": "Avaliando RSI 14, EMAs e TVL, prefiro evitar entradas esticadas e escalar a posição com disciplina.",
        },
        {
            "agent": "rastreador",
            "position": "Fluxo & Baleias",
            "coin": lead_coin,
            "quantity": max(1, int(round(budget * 0.7))),
            "message": f"Sugiro começar com cerca de {max(1, int(round(budget * 0.7)))} un. enquanto monitoro paredes de venda no order book.",
        },
        {
            "agent": "leao",
            "position": "Convergência",
            "coin": lead_coin,
            "quantity": budget,
            "message": snippet or f"Vou consolidar os riscos e fechar a tese final sobre {lead_coin} (meta {budget} un.).",
        },
    ]


def _parse_debate_json(raw_text: str, top_coins: list[dict[str, Any]], budget: int) -> list[dict[str, Any]]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip(), flags=re.IGNORECASE | re.MULTILINE)
    candidate_json = cleaned
    if not candidate_json.startswith("["):
        match = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
        if match:
            candidate_json = match.group(0)

    try:
        parsed = json.loads(candidate_json)
    except Exception:
        return _fallback_debate(raw_text, top_coins, budget)

    if not isinstance(parsed, list) or not parsed:
        return _fallback_debate(raw_text, top_coins, budget)

    default_coin = top_coins[0]["symbol"] if top_coins else "N/A"
    valid_coins = {c["symbol"].upper(): c["symbol"] for c in top_coins if c.get("symbol")}
    debate: list[dict[str, Any]] = []

    for idx, item in enumerate(parsed[:6]):
        if not isinstance(item, dict):
            continue
        agent = _normalize_agent(item.get("agent"), idx)
        raw_coin = str(item.get("coin") or default_coin).strip().upper()
        coin = valid_coins.get(raw_coin, str(item.get("coin") or default_coin).strip())
        qty = _normalize_quantity(item.get("quantity"), budget)
        position = str(item.get("position") or "Análise").strip()[:60]
        message = str(item.get("message") or "").strip()[:320]
        if not message:
            continue
        debate.append(
            {
                "agent": agent,
                "position": position,
                "coin": coin,
                "quantity": qty,
                "message": message,
            }
        )

    return debate if len(debate) >= 2 else _fallback_debate(raw_text, top_coins, budget)


def reuniao_node(state: AgentState) -> dict[str, Any]:
    budget = int(state.get("budget_meta_moedas", 100))
    top_coins = state.get("top_coins", [])
    log_agent("REUNIAO", f"Reunindo os 4 agentes na Sala de Reuniões (modelo: {get_model_name(False)})...")

    top_coins_json = json.dumps(top_coins, indent=2, ensure_ascii=False)
    prompt = f"""Você coordena uma rápida reunião de comitê entre 4 agentes de criptomoedas: `radar`, `analista`, `rastreador` e `leao`.
Meta do usuário: **{budget} unidades**.

Top 3 moedas do Radar:
```json
{top_coins_json}
```

Relatório do Radar:
{state.get("relatorio_radar", "")[:2500]}

Relatório do Analista:
{state.get("relatorio_analista", "")[:2500]}

Relatório do Rastreador:
{state.get("relatorio_baleias", "")[:2500]}

Gere APENAS um array JSON válido (sem texto antes ou depois, sem markdown) contendo de 4 a 6 falas curtas e realistas em português (pt-BR) simulando o debate entre os 4 agentes até convergir em qual moeda comprar e a quantidade recomendada (considerando a meta de {budget} unidades e os riscos reais).

Cada objeto deve ter exatamente estas chaves:
- "agent": um de "radar", "analista", "rastreador", "leao"
- "position": rótulo curto (ex: "Favorável", "Cauteloso", "Liquidez", "Consenso")
- "coin": símbolo exato da moeda defendida (ex: "SOL/USDT")
- "quantity": inteiro positivo sugerido para compra
- "message": frase direta e objetiva (máx. 200 caracteres) citando dados reais dos relatórios

Garanta que todos os 4 agentes falem pelo menos uma vez e que a última fala seja do "leao" fechando o consenso."""

    llm = get_llm(use_leao=False)
    raw = extract_text(llm.invoke(prompt))
    debate = _parse_debate_json(raw, top_coins, budget)

    final_turn = debate[-1]
    summary = f"Consenso: {final_turn['coin']} ({final_turn['quantity']} un.) — {len(debate)} falas no debate."
    log_agent("REUNIAO", summary)

    events = [
        make_event(
            agent="reuniao",
            room="sala_reunioes",
            status="meeting",
            summary=summary,
            source="Interno",
        )
    ]
    return {"debate_reuniao": debate, "event_log": events}
