import json
from typing import Any

from agents import AgentState, extract_text, get_llm, get_model_name, log_agent, make_event, short_source_label
from tools.market_apis import fetch_macro_context


def leao_node(state: AgentState) -> dict[str, Any]:
    leao_model = get_model_name(use_leao=True)
    budget = state.get("budget_meta_moedas", 100)
    log_agent("LEAO", f"Consolidando relatórios + macro (yfinance) e redigindo tese final (modelo forte: {leao_model})...")

    fontes: list[str] = []
    macro = fetch_macro_context()
    if macro:
        tickers = ", ".join(item["ticker"] for item in macro.values())
        fontes.append(f"API direta (yfinance: {tickers})")
    else:
        log_agent("LEAO", "Aviso: contexto macro yfinance indisponível; prosseguindo com os 3 relatórios.")

    top_coins_json = json.dumps(state.get("top_coins", []), indent=2, ensure_ascii=False)
    macro_block = (
        f"```json\n{json.dumps(macro, indent=2, ensure_ascii=False)}\n```"
        if macro
        else "Indisponível nesta rodada."
    )

    debate = state.get("debate_reuniao", [])
    debate_block = (
        f"```json\n{json.dumps(debate, indent=2, ensure_ascii=False)}\n```"
        if debate
        else "Sem registro de debate."
    )

    prompt = f"""Você é o agente LEÃO, o gestor/decisor final de uma mesa de análise de criptomoedas.
Sua missão é cruzar criticamente os 3 relatórios abaixo + o debate da Sala de Reuniões + o contexto macroeconômico (S&P 500 `^GSPC` e Dólar `BRL=X`), identificar confluências e contradições (ex: alta forte com RSI sobrecomprado ou parede de venda de baleias logo acima), e cravar UMA única moeda vencedora para a meta de acumular **{budget} unidades**.

## Contexto Macroeconômico (yfinance)
{macro_block}

## Dados Base das Top 3 (Radar)
```json
{top_coins_json}
```

## Relatório 1 — RADAR (Triagem & Custo para {budget} unidades)
{state.get("relatorio_radar", "")}

## Relatório 2 — ANALISTA (Técnico, Fundamentalista & DeFiLlama)
{state.get("relatorio_analista", "")}

## Relatório 3 — RASTREADOR (Baleias, Order Book, Liquidez & On-Chain)
{state.get("relatorio_baleias", "")}

## Síntese do Debate na Sala de Reuniões
{debate_block}

Estruture a Tese Final em Markdown (pt-BR) exatamente com estas seções:
1. **Resumo Executivo & Veredito** — Crave de forma direta qual é a moeda vencedora (1 símbolo) e em até 3 frases o porquê, considerando o humor macro.
2. **Tabela Comparativa (Top 3)** — Custo para {budget} unidades (USDT e BRL), sinal técnico/TVL, sinal de baleias/fluxo e risco principal.
3. **Cruzamento Crítico (Confluências, Contradições & Macro)** — Onde os dados concordam, onde entram em conflito e como S&P 500 / Dólar afetam o timing.
4. **Riscos & Critérios de Invalidação** — O que invalida a tese da moeda vencedora.
5. **Aviso** — Uma linha curta lembrando que esta análise é informativa/educacional e não constitui recomendação financeira.

Não invente números que não estejam nos relatórios acima."""

    used_model = leao_model
    worker_model = get_model_name(use_leao=False)
    try:
        tese = extract_text(get_llm(use_leao=True).invoke(prompt))
    except Exception as exc:
        err_text = str(exc).upper()
        is_quota_or_missing = any(
            token in err_text for token in ("429", "RESOURCE_EXHAUSTED", "QUOTA", "NOT_FOUND", "404")
        )
        if not is_quota_or_missing or leao_model == worker_model:
            raise
        log_agent(
            "LEAO",
            f"Modelo forte '{leao_model}' sem cota/indisponível; aplicando fallback automático para '{worker_model}'...",
        )
        used_model = worker_model
        tese = extract_text(get_llm(use_leao=False).invoke(prompt))

    log_agent("LEAO", f"Tese final concluída (modelo: {used_model}) | Fontes: {', '.join(fontes) if fontes else 'relatórios internos'}")
    summary = (
        f"Tese final consolidada ({used_model}) com contexto macro (^GSPC, BRL=X)."
        if macro
        else f"Tese final consolidada ({used_model})."
    )
    event = make_event("leao", "estacao_leao", "done", summary, short_source_label(fontes))
    return {"tese_final_leao": tese, "fontes_dados": {"leao": fontes}, "event_log": [event]}
