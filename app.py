import os

from dotenv import load_dotenv
import pandas as pd
import streamlit as st

from agents import classify_source_tags, get_model_name
from main import AGENT_LABELS, run_analysis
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

st.set_page_config(page_title="Crypto Leão — Multi-Agente", page_icon="🦁", layout="wide")
st.title("Crypto Leão — Análise Multi-Agente")
st.caption("LangGraph + Gemini • MCP (fallback automático) • APIs Diretas • RPC On-Chain")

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

if run_btn:
    if not os.getenv("GOOGLE_API_KEY", "").strip():
        st.error("GOOGLE_API_KEY não configurada. Copie `.env.example` para `.env` e adicione sua chave.")
    else:
        os.environ["USE_MCP"] = "true" if use_mcp else "false"
        with st.spinner("Executando Radar → (Analista || Rastreador) → Leão..."):
            try:
                result, report_path = run_analysis(budget=int(budget))
                st.session_state["last_result"] = result
                st.session_state["last_report_path"] = str(report_path)
            except Exception as exc:
                st.error(f"Falha durante a execução: {exc}")

result = st.session_state.get("last_result")
report_path = st.session_state.get("last_report_path")

if not result:
    st.info("Configure os parâmetros na barra lateral e clique em **Executar Análise** para iniciar a rodada.")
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
    tabs = st.tabs(["Tese Final (Leão)", "Radar", "Analista", "Rastreador", "Top 3 Moedas"])

    with tabs[0]:
        st.markdown(result.get("tese_final_leao", ""))
        if report_path:
            st.caption(f"Relatório salvo em: `{report_path}`")
            st.download_button(
                label="Baixar Tese (.md)",
                data=result.get("tese_final_leao", ""),
                file_name=os.path.basename(report_path),
                mime="text/markdown",
            )

    with tabs[1]:
        st.markdown(result.get("relatorio_radar", ""))

    with tabs[2]:
        st.markdown(result.get("relatorio_analista", ""))

    with tabs[3]:
        st.markdown(result.get("relatorio_baleias", ""))

    with tabs[4]:
        top_coins = result.get("top_coins", [])
        if top_coins:
            st.dataframe(pd.DataFrame(top_coins), use_container_width=True)
        else:
            st.write("Nenhuma moeda registrada.")
