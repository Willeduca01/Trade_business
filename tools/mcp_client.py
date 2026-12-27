import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
from typing import Any

from langchain_core.messages import HumanMessage, ToolMessage

from agents import extract_text, log_agent

DEFAULT_MCP_CONFIG_PATH = Path(__file__).resolve().parent.parent / "mcp_config.json"
DEFAULT_MCP_TIMEOUT_SECONDS = 20.0
MAX_TOOL_ITERATIONS = 3


def is_mcp_enabled() -> bool:
    return os.getenv("USE_MCP", "false").strip().lower() in {"1", "true", "yes", "on"}


def _get_timeout(timeout_sec: float | None) -> float:
    if timeout_sec is not None:
        return float(timeout_sec)
    raw = os.getenv("MCP_TIMEOUT_SECONDS", str(DEFAULT_MCP_TIMEOUT_SECONDS))
    try:
        return max(3.0, float(raw))
    except ValueError:
        return DEFAULT_MCP_TIMEOUT_SECONDS


def load_mcp_config(config_path: Path | None = None) -> dict[str, dict[str, Any]]:
    path = config_path or DEFAULT_MCP_CONFIG_PATH
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    servers = data.get("mcpServers", {})
    return servers if isinstance(servers, dict) else {}


def _run_coro(coro: Any) -> Any:
    """Runs an async coroutine safely whether or not an event loop is already active (e.g. Streamlit)."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


async def _load_server_tools(
    server_names: list[str],
    config: dict[str, dict[str, Any]],
    agent_name: str,
    timeout_sec: float,
) -> tuple[list[Any], dict[str, str]]:
    from langchain_mcp_adapters.client import MultiServerMCPClient

    loaded_tools: list[Any] = []
    tool_to_server: dict[str, str] = {}

    for name in server_names:
        server_cfg = config.get(name)
        if not server_cfg:
            log_agent(agent_name, f"MCP '{name}' não encontrado em mcp_config.json.")
            continue

        transport = str(server_cfg.get("transport", "stdio")).lower()
        if transport == "stdio":
            command = str(server_cfg.get("command", ""))
            if not command or shutil.which(command) is None:
                log_agent(agent_name, f"MCP '{name}' indisponível: comando '{command}' não encontrado.")
                continue
        elif transport in {"streamable_http", "http", "sse"}:
            if not server_cfg.get("url"):
                log_agent(agent_name, f"MCP '{name}' indisponível: URL ausente.")
                continue
        else:
            log_agent(agent_name, f"MCP '{name}' usa transport não suportado ('{transport}').")
            continue

        try:
            # langchain-mcp-adapters >= 0.1 requires direct instantiation (no `async with`)
            client = MultiServerMCPClient({name: server_cfg})
            tools = await asyncio.wait_for(client.get_tools(), timeout=timeout_sec)
            if not tools:
                log_agent(agent_name, f"MCP '{name}' conectou, mas não retornou ferramentas.")
                continue
            for tool in tools:
                tool_name = getattr(tool, "name", "")
                if tool_name and tool_name not in tool_to_server:
                    loaded_tools.append(tool)
                    tool_to_server[tool_name] = name
            log_agent(agent_name, f"MCP '{name}' pronto com {len(tools)} ferramentas.")
        except Exception as exc:
            log_agent(agent_name, f"MCP '{name}' falhou ({type(exc).__name__}: {exc}). Fallback automático ativo.")

    return loaded_tools, tool_to_server


async def _run_mcp_tool_loop(
    server_names: list[str],
    task_prompt: str,
    llm: Any,
    agent_name: str,
    timeout_sec: float,
    config_path: Path | None,
) -> tuple[str | None, list[str]]:
    config = load_mcp_config(config_path)
    if not config:
        log_agent(agent_name, "mcp_config.json ausente ou vazio; usando fallback direto.")
        return None, []

    tools, tool_to_server = await _load_server_tools(server_names, config, agent_name, timeout_sec)
    if not tools:
        return None, []

    tool_map = {t.name: t for t in tools}
    bound_llm = llm.bind_tools(tools)
    messages: list[Any] = [HumanMessage(content=task_prompt)]
    used_servers: list[str] = []

    for _ in range(MAX_TOOL_ITERATIONS):
        response = await asyncio.wait_for(bound_llm.ainvoke(messages), timeout=timeout_sec * 2)
        messages.append(response)
        tool_calls = getattr(response, "tool_calls", None) or []
        if not tool_calls:
            break

        for call in tool_calls:
            name = call.get("name", "")
            args = call.get("args", {}) or {}
            call_id = call.get("id", name)
            tool = tool_map.get(name)
            if tool is None:
                messages.append(ToolMessage(content=f"Ferramenta '{name}' não encontrada.", tool_call_id=call_id))
                continue
            try:
                result = await asyncio.wait_for(tool.ainvoke(args), timeout=timeout_sec)
                server_origin = tool_to_server.get(name)
                if server_origin and server_origin not in used_servers:
                    used_servers.append(server_origin)
                messages.append(ToolMessage(content=str(result)[:8000], tool_call_id=call_id))
            except Exception as exc:
                log_agent(agent_name, f"Erro na tool MCP '{name}': {exc}")
                messages.append(ToolMessage(content=f"Erro ao executar '{name}': {exc}", tool_call_id=call_id))

    if not used_servers:
        log_agent(agent_name, "Nenhuma tool MCP foi executada com sucesso; usando fallback direto.")
        return None, []

    summary = extract_text(messages[-1])
    if not summary:
        return None, []
    return summary, [f"MCP ({s})" for s in used_servers]


def query_mcp_servers(
    server_names: list[str],
    task_prompt: str,
    llm: Any,
    agent_name: str,
    timeout_sec: float | None = None,
    config_path: Path | None = None,
) -> tuple[str | None, list[str]]:
    if not is_mcp_enabled():
        return None, []

    timeout = _get_timeout(timeout_sec)
    try:
        return _run_coro(
            _run_mcp_tool_loop(
                server_names=server_names,
                task_prompt=task_prompt,
                llm=llm,
                agent_name=agent_name,
                timeout_sec=timeout,
                config_path=config_path,
            )
        )
    except Exception as exc:
        log_agent(agent_name, f"Falha geral na camada MCP ({exc}); fallback automático para APIs diretas.")
        return None, []
