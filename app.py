import os
from typing import Any

from dotenv import load_dotenv
import pandas as pd
import streamlit as st

from agents import classify_source_tags, get_model_name
from graph import build_graph
from main import AGENT_LABELS, make_initial_state, save_report
from office_view import build_live_payload, build_stage_payload, render_office
from tools.db import check_db_connection, is_db_configured, list_recent_runs, load_run_from_db, save_run_to_db
from tools.mcp_client import is_mcp_enabled

load_dotenv()

# Sync Streamlit Cloud secrets (TOML) into os.environ when present
try:
    for _key, _value in st.secrets.items():
        if isinstance(_value, (str, int, float, bool)) and _key not in os.environ:
            os.environ[_key] = str(_value)
except Exception:
    pass

TAG_COLORS = {
    "MCP": "blue",
    "API direta": "green",
    "RPC": "orange",
}

AGENT_DISPLAY = {
    "radar": "Radar",
    "analista": "Analista",
    "rastreador": "Rastreador",
    "leao": "Leão",
}

st.set_page_config(page_title="Crypto Leão — Multi-Agente", page_icon="🦁", layout="wide")
st.title("Crypto Leão — Análise Multi-Agente")
st.caption("LangGraph + Gemini • MCP (fallback automático) • APIs Diretas • RPC On-Chain")


def _merge_stream_state(acc: dict[str, Any], node_update: dict[str, Any]) -> None:
    for key, value in node_update.items():
        if key == "fontes_dados" and isinstance(value, dict):
            merged = dict(acc.get("fontes_dados") or {})
            for agent_k, srcs in value.items():
                existing = list(merged.get(agent_k, []))
                for src in srcs:
                    if src not in existing:
                        existing.append(src)
                merged[agent_k] = existing
            acc["fontes_dados"] = merged
        elif key == "event_log" and isinstance(value, list):
            acc["event_log"] = [*(acc.get("event_log") or []), *value]
        else:
            acc[key] = value


def _next_live_stage(completed: list[str]) -> str:
    done = set(completed)
    if "radar" not in done:
        return "radar"
    if "analista" not in done or "rastreador" not in done:
        return "parallel"
    if "reuniao" not in done:
        return "reuniao"
    return "leao"


with st.sidebar:
    st.header("Configurações da Rodada")
    budget = st.number_input("Meta de moedas (budget)", min_value=1, max_value=1_000_000, value=100, step=10)
    use_mcp = st.toggle("Usar MCP (USE_MCP)", value=is_mcp_enabled())

    st.divider()
    st.subheader("Status do Ambiente")
    has_gemini = bool(os.getenv("GOOGLE_API_KEY", "").strip())
    has_evm = bool(os.getenv("EVM_RPC_URL", "").strip())
    has_sol = bool(os.getenv("SOLANA_RPC_URL", "").strip())

    st.write(f"GOOGLE_API_KEY: {'configurada' if has_gemini else 'ausente'}")
    st.write(f"WORKER_MODEL: `{get_model_name(False)}`")
    st.write(f"LEAO_MODEL: `{get_model_name(True)}`")
    st.write(f"RPC EVM: {'ativo' if has_evm else 'opcional (vazio)'}")
    st.write(f"RPC Solana: {'ativo' if has_sol else 'opcional (vazio)'}")

    run_btn = st.button("Executar Análise", type="primary", use_container_width=True)

progress_slot = st.empty()
tab_office, tab_reports = st.tabs(["Escritório Virtual", "Relatórios & Debate"])

with tab_office:
    caption_slot = st.empty()
    office_slot = st.empty()

if run_btn:
    if not os.getenv("GOOGLE_API_KEY", "").strip():
        progress_slot.error("GOOGLE_API_KEY não configurada. Copie `.env.example` para `.env` e adicione sua chave.")
    else:
        os.environ["USE_MCP"] = "true" if use_mcp else "false"
        accumulated = make_initial_state(int(budget))
        current_stage = "radar"
        completed_stages: list[str] = []
        prev_positions = {"radar": "descanso", "analista": "descanso", "rastreador": "descanso", "leao": "descanso"}

        # Show Radar walking out of the lounge immediately when the run starts
        initial_stage_payload = build_stage_payload(
            stage="radar",
            accumulated=accumulated,
            completed_nodes=completed_stages,
            budget=int(budget),
            prev_positions=prev_positions,
        )
        prev_positions = {k: v["pos"] for k, v in initial_stage_payload["agents_live"].items()}
        progress_slot.info("Estágio atual: **Radar** iniciando varredura...")
        caption_slot.caption("Execução ao vivo — acompanhe os agentes se movendo entre as estações.")
        with office_slot.container():
            render_office(initial_stage_payload, height=780)

        try:
            app_graph = build_graph()
            for update in app_graph.stream(accumulated, stream_mode="updates"):
                for node_name, node_output in update.items():
                    current_stage = node_name
                    if isinstance(node_output, dict):
                        _merge_stream_state(accumulated, node_output)
                    if node_name not in completed_stages:
                        completed_stages.append(node_name)

                done_txt = " → ".join(s.upper() for s in completed_stages)
                progress_slot.info(f"Progresso: `{done_txt}`")

                if "leao" not in completed_stages:
                    next_stage = _next_live_stage(completed_stages)
                    current_stage = next_stage
                    stage_payload = build_stage_payload(
                        stage=next_stage,
                        accumulated=accumulated,
                        completed_nodes=completed_stages,
                        budget=int(budget),
                        prev_positions=prev_positions,
                    )
                    prev_positions = {k: v["pos"] for k, v in stage_payload["agents_live"].items()}
                    with office_slot.container():
                        render_office(stage_payload, height=780)

            report_path = save_report(
                accumulated.get("tese_final_leao", ""),
                budget=int(budget),
                fontes_dados=accumulated.get("fontes_dados", {}),
            )
            saved_run_id = save_run_to_db(accumulated, budget=int(budget)) if is_db_configured() else None
            st.session_state["last_result"] = accumulated
            st.session_state["last_report_path"] = str(report_path)
            st.session_state["last_error"] = None
            st.session_state["last_budget"] = int(budget)
            extra = f" Salva no Supabase (`{saved_run_id[:8]}`)." if saved_run_id else ""
            progress_slot.success(f"Rodada concluída! Replay pronto no Escritório Virtual.{extra}")
        except Exception as exc:
            err_payload = {"agent": current_stage, "message": str(exc)}
            if is_db_configured():
                save_run_to_db(accumulated, budget=int(budget), error_message=f"{current_stage}: {exc}")
            st.session_state["last_result"] = accumulated if accumulated.get("event_log") else None
            st.session_state["last_error"] = err_payload
            st.session_state["last_budget"] = int(budget)
            progress_slot.error(f"Falha no estágio **{current_stage}**: {exc}")

result = st.session_state.get("last_result")
report_path = st.session_state.get("last_report_path")
last_error = st.session_state.get("last_error")
active_budget = int(st.session_state.get("last_budget", budget))

with tab_office:
    if not result and not last_error:
        caption_slot.caption(
            "Os 4 agentes aguardam na Sala de Descanso. Clique em **Executar Análise** na barra lateral "
            "ou use **Simular Escritório** abaixo para testar o fluxo sem gastar API."
        )
    elif result and not last_error:
        ev_count = len(result.get("event_log") or [])
        debate_count = len(result.get("debate_reuniao") or [])
        caption_slot.caption(f"Última rodada: {ev_count} eventos • {debate_count} falas na Sala de Reuniões • Meta: {active_budget} un.")

    payload = build_live_payload(result=result, budget=active_budget, error_info=last_error)
    with office_slot.container():
        render_office(payload, height=780)

with tab_reports:
    with st.expander("🗄️ Histórico de Rodadas (Supabase)", expanded=False):
        if not is_db_configured():
            st.caption("Opcional: configure `SUPABASE_URL` e `SUPABASE_SECRET_KEY` para salvar e recarregar rodadas.")
        else:
            ok_db, msg_db = check_db_connection()
            if not ok_db:
                st.warning(msg_db)
            else:
                runs = list_recent_runs(limit=15)
                if not runs:
                    st.caption("Conectado ao Supabase! Ainda não há rodadas salvas.")
                else:
                    options = {
                        r["id"]: f"{str(r.get('created_at', ''))[:16].replace('T', ' ')} | {r.get('winner_coin') or '—'} ({r.get('winner_quantity') or r.get('budget_meta_moedas')} un.) | {r.get('status')}"
                        for r in runs
                    }
                    selected_id = st.selectbox(
                        "Selecione uma rodada salva",
                        options=list(options.keys()),
                        format_func=lambda rid: options[rid],
                    )
                    if st.button("Carregar no Escritório", key="load_db_run"):
                        loaded = load_run_from_db(selected_id)
                        if loaded:
                            st.session_state["last_result"] = loaded
                            st.session_state["last_budget"] = int(loaded.get("budget_meta_moedas", 100))
                            st.session_state["last_error"] = None
                            st.session_state["last_report_path"] = None
                            st.rerun()
                        else:
                            st.error("Não foi possível carregar essa rodada.")

    if not result:
        st.info("Nenhuma rodada executada ainda. Clique em **Executar Análise** para preencher os relatórios e o debate.")
    else:
        st.subheader("Fontes de Dados Utilizadas na Rodada")
        fontes_dados = result.get("fontes_dados", {})
        cols = st.columns(len(AGENT_LABELS))
        for col, (key, label) in zip(cols, AGENT_LABELS):
            with col:
                sources = fontes_dados.get(key, [])
                tags = classify_source_tags(sources)
                st.markdown(f"**{label}**")
                if tags:
                    for tag in tags:
                        st.badge(tag, color=TAG_COLORS.get(tag, "gray"))
                else:
                    st.badge("Sem fonte", color="gray")
                if sources:
                    st.caption(" • ".join(sources))

        st.divider()

        with st.expander("🦁 Tese Final (Leão)", expanded=True):
            st.markdown(result.get("tese_final_leao", ""))
            if report_path:
                st.caption(f"Relatório salvo em: `{report_path}`")
                st.download_button(
                    label="Baixar Tese (.md)",
                    data=result.get("tese_final_leao", ""),
                    file_name=os.path.basename(report_path),
                    mime="text/markdown",
                )

        with st.expander("💬 Debate da Sala de Reuniões", expanded=True):
            debate = result.get("debate_reuniao") or []
            if not debate:
                st.write("Nenhum diálogo registrado nesta rodada.")
            else:
                for turn in debate:
                    who = AGENT_DISPLAY.get(str(turn.get("agent", "")).lower(), str(turn.get("agent", "")))
                    pos = turn.get("position", "")
                    coin = turn.get("coin", "—")
                    qty = turn.get("quantity", active_budget)
                    msg = turn.get("message", "")
                    st.markdown(f"**{who}** · `{pos}` · **{coin}** ({qty} un.)\n> {msg}")

        with st.expander("📡 Radar — Triagem 24h & Top 3 Moedas", expanded=False):
            top_coins = result.get("top_coins", [])
            if top_coins:
                st.dataframe(pd.DataFrame(top_coins), use_container_width=True)
            st.markdown(result.get("relatorio_radar", ""))

        with st.expander("📊 Analista — Técnico, Fundamentalista & TVL", expanded=False):
            st.markdown(result.get("relatorio_analista", ""))

        with st.expander("🐋 Rastreador — Baleias, Order Book & Liquidez", expanded=False):
            st.markdown(result.get("relatorio_baleias", ""))
