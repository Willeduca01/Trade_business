from datetime import datetime
import os
from typing import Annotated, Any, TypedDict

import ccxt
from langchain_google_genai import ChatGoogleGenerativeAI

DEFAULT_WORKER_MODEL = "gemini-helium"
DEFAULT_LEAO_MODEL = "gemini-4-carbon"


def _merge_fontes(left: dict[str, list[str]] | None, right: dict[str, list[str]] | None) -> dict[str, list[str]]:
    merged = dict(left or {})
    for agent, sources in (right or {}).items():
        existing = list(merged.get(agent, []))
        for src in sources:
            if src not in existing:
                existing.append(src)
        merged[agent] = existing
    return merged


def _append_events(left: list[dict[str, Any]] | None, right: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [*(left or []), *(right or [])]


class AgentState(TypedDict):
    budget_meta_moedas: int
    top_coins: list[dict[str, Any]]
    relatorio_radar: str
    relatorio_analista: str
    relatorio_baleias: str
    debate_reuniao: list[dict[str, Any]]
    tese_final_leao: str
    fontes_dados: Annotated[dict[str, list[str]], _merge_fontes]
    event_log: Annotated[list[dict[str, Any]], _append_events]


def classify_source_tags(sources: list[str]) -> list[str]:
    tags: list[str] = []
    for src in sources:
        upper = src.upper()
        if upper.startswith("MCP"):
            tag = "MCP"
        elif upper.startswith("RPC"):
            tag = "RPC"
        else:
            tag = "API direta"
        if tag not in tags:
            tags.append(tag)
    return tags


def short_source_label(sources: list[str]) -> str:
    tags = classify_source_tags(sources)
    short_map = {"MCP": "MCP", "API direta": "API", "RPC": "RPC"}
    labels = [short_map[t] for t in tags if t in short_map]
    return " + ".join(labels) if labels else "API"


def make_event(agent: str, room: str, status: str, summary: str, source: str = "") -> dict[str, str]:
    return {
        "agent": agent,
        "room": room,
        "status": status,
        "summary": summary.strip(),
        "source": source.strip(),
        "timestamp": datetime.now().strftime("%H:%M:%S"),
    }


def log_agent(agent: str, message: str) -> None:
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] [{agent}] {message}", flush=True)


def get_exchange(exchange_id: str = "binance") -> ccxt.Exchange:
    exchange_cls = getattr(ccxt, exchange_id)
    return exchange_cls({"enableRateLimit": True, "timeout": 15000})


def get_model_name(use_leao: bool = False) -> str:
    if use_leao:
        return os.getenv("LEAO_MODEL", DEFAULT_LEAO_MODEL).strip() or DEFAULT_LEAO_MODEL
    return os.getenv("WORKER_MODEL", DEFAULT_WORKER_MODEL).strip() or DEFAULT_WORKER_MODEL


def get_llm(use_leao: bool = False) -> ChatGoogleGenerativeAI:
    model = get_model_name(use_leao=use_leao)
    return ChatGoogleGenerativeAI(model=model, temperature=0.2)


def extract_text(response: Any) -> str:
    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        return "\n".join(p for p in parts if p).strip()
    return str(content).strip()
