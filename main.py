import argparse
from datetime import datetime
import os
from pathlib import Path
import sys
from typing import Any

from dotenv import load_dotenv

from agents import classify_source_tags, get_model_name, log_agent
from graph import build_graph
from tools.db import is_db_configured, save_run_to_db
from tools.mcp_client import is_mcp_enabled

AGENT_LABELS = (
    ("radar", "Radar"),
    ("analista", "Analista"),
    ("rastreador", "Rastreador"),
    ("leao", "Leão"),
)


def format_sources_markdown(fontes_dados: dict[str, list[str]]) -> str:
    lines: list[str] = []
    for key, label in AGENT_LABELS:
        sources = fontes_dados.get(key, [])
        tags = ", ".join(classify_source_tags(sources)) or "Nenhuma"
        detail = "; ".join(sources) if sources else "—"
        lines.append(f"  - **{label}:** `{tags}` ({detail})")
    return "\n".join(lines)


def save_report(
    tese: str,
    budget: int,
    fontes_dados: dict[str, list[str]] | None = None,
    reports_dir: Path = Path("reports"),
) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    filename = f"tese_{now.strftime('%Y-%m-%d_%H-%M')}.md"
    out_path = reports_dir / filename

    fontes_block = ""
    if fontes_dados:
        fontes_block = "- **Fontes de dados por agente:**\n" + format_sources_markdown(fontes_dados) + "\n"

    header = (
        f"# Tese Final do Leão — {now.strftime('%Y-%m-%d %H:%M')}\n\n"
        f"- **Meta de moedas:** {budget} unidades\n"
        f"- **Modelo Workers (`radar`, `analista`, `rastreador`):** `{get_model_name(False)}`\n"
        f"- **Modelo Decisor (`leao`):** `{get_model_name(True)}`\n"
        f"- **USE_MCP:** `{is_mcp_enabled()}`\n"
        f"{fontes_block}\n"
        "---\n\n"
    )
    out_path.write_text(header + tese.strip() + "\n", encoding="utf-8")
    return out_path


def make_initial_state(budget: int) -> dict[str, Any]:
    return {
        "budget_meta_moedas": budget,
        "top_coins": [],
        "relatorio_radar": "",
        "relatorio_analista": "",
        "relatorio_baleias": "",
        "debate_reuniao": [],
        "tese_final_leao": "",
        "fontes_dados": {},
        "event_log": [],
    }


def run_analysis(budget: int) -> tuple[dict[str, Any], Path]:
    app = build_graph()
    result = app.invoke(make_initial_state(budget))
    report_path = save_report(
        result["tese_final_leao"],
        budget=budget,
        fontes_dados=result.get("fontes_dados", {}),
    )
    if is_db_configured():
        save_run_to_db(result, budget=budget)
    return result, report_path


def main() -> int:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Sistema multi-agente LangGraph + Gemini para análise de criptomoedas."
    )
    parser.add_argument(
        "--budget",
        type=int,
        default=100,
        help="Quantidade alvo de moedas para calcular o custo de acumulação (padrão: 100).",
    )
    args = parser.parse_args()

    if args.budget <= 0:
        print("Erro: --budget deve ser um inteiro positivo.", file=sys.stderr)
        return 1

    if not os.getenv("GOOGLE_API_KEY"):
        print(
            "Erro: GOOGLE_API_KEY não configurada.\n"
            "Copie .env.example para .env e preencha sua chave da API do Google Gemini.",
            file=sys.stderr,
        )
        return 1

    evm_status = "ativo" if os.getenv("EVM_RPC_URL", "").strip() else "inativo"
    sol_status = "ativo" if os.getenv("SOLANA_RPC_URL", "").strip() else "inativo"

    print("=" * 64)
    print("CRYPTO LEÃO — Análise Multi-Agente (LangGraph + Gemini)")
    print(f"Meta: {args.budget} moedas | Fluxo: radar -> (analista || rastreador) -> reuniao -> leao")
    print(f"WORKER_MODEL: {get_model_name(False)} | LEAO_MODEL: {get_model_name(True)}")
    print(f"USE_MCP: {is_mcp_enabled()} | RPC EVM: {evm_status} | RPC Solana: {sol_status}")
    print("=" * 64, flush=True)

    result, report_path = run_analysis(budget=args.budget)
    log_agent("CLI", f"Tese salva em: {report_path}")

    print("\nFontes de dados utilizadas:")
    for key, label in AGENT_LABELS:
        sources = result.get("fontes_dados", {}).get(key, [])
        tags = ", ".join(classify_source_tags(sources)) or "Nenhuma"
        print(f"  - {label}: [{tags}] {', '.join(sources)}")

    print("\n" + "=" * 64)
    print(result["tese_final_leao"])
    print("=" * 64)
    print(f"\nArquivo salvo: {report_path.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
