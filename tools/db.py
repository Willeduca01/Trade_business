import os
from typing import Any

import requests

from agents import get_model_name, log_agent
from tools.mcp_client import is_mcp_enabled

USER_AGENT = "crypto-leao-backend/1.0"
REQUEST_TIMEOUT = 10


def _get_url() -> str:
    return os.getenv("SUPABASE_URL", "").strip().rstrip("/")


def _get_secret_key() -> str:
    return (
        os.getenv("SUPABASE_SECRET_KEY", "").strip()
        or os.getenv("SUPABASE_KEY", "").strip()
    )


def is_db_configured() -> bool:
    return bool(_get_url() and _get_secret_key())


def _headers(prefer: str | None = None) -> dict[str, str]:
    key = _get_secret_key()
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }
    if prefer:
        headers["Prefer"] = prefer
    return headers


def _rest_url(path: str) -> str:
    return f"{_get_url()}/rest/v1/{path.lstrip('/')}"


def check_db_connection() -> tuple[bool, str]:
    if not is_db_configured():
        return False, "SUPABASE_URL ou SUPABASE_SECRET_KEY não configuradas."

    try:
        resp = requests.get(
            _rest_url("analysis_runs"),
            params={"select": "id", "limit": "1"},
            headers=_headers(),
            timeout=REQUEST_TIMEOUT,
        )
        if resp.status_code == 200:
            return True, "ok"
        if resp.status_code == 404 or "PGRST205" in resp.text or "does not exist" in resp.text.lower():
            return False, "Tabelas ainda não criadas. Execute supabase/schema.sql no SQL Editor do Supabase."
        return False, f"HTTP {resp.status_code}: {resp.text[:200]}"
    except Exception as exc:
        return False, f"Erro de conexão: {exc}"


def _extract_winner(result: dict[str, Any], budget: int) -> tuple[str | None, int | None]:
    debate = result.get("debate_reuniao") or []
    for turn in reversed(debate):
        if isinstance(turn, dict) and turn.get("coin"):
            coin = str(turn["coin"]).strip().upper()
            try:
                qty = max(1, int(turn.get("quantity") or budget))
            except (TypeError, ValueError):
                qty = budget
            return coin, qty

    top_coins = result.get("top_coins") or []
    if top_coins and isinstance(top_coins[0], dict) and top_coins[0].get("symbol"):
        return str(top_coins[0]["symbol"]).strip().upper(), budget
    return None, None


def save_run_to_db(
    result: dict[str, Any],
    budget: int,
    error_message: str | None = None,
) -> str | None:
    if not is_db_configured():
        return None

    winner_coin, winner_qty = _extract_winner(result, budget)
    run_row = {
        "budget_meta_moedas": int(budget),
        "status": "error" if error_message else "completed",
        "winner_coin": winner_coin,
        "winner_quantity": winner_qty,
        "worker_model": get_model_name(False),
        "leao_model": get_model_name(True),
        "use_mcp": is_mcp_enabled(),
        "relatorio_radar": result.get("relatorio_radar") or "",
        "relatorio_analista": result.get("relatorio_analista") or "",
        "relatorio_baleias": result.get("relatorio_baleias") or "",
        "tese_final_leao": result.get("tese_final_leao") or "",
        "fontes_dados": result.get("fontes_dados") or {},
        "error_message": error_message,
    }

    try:
        resp = requests.post(
            _rest_url("analysis_runs"),
            headers=_headers(prefer="return=representation"),
            json=run_row,
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        inserted = resp.json()
        run_id = str(inserted[0]["id"]) if isinstance(inserted, list) and inserted else ""
        if not run_id:
            return None

        top_coins = result.get("top_coins") or []
        if top_coins:
            coin_rows = [
                {
                    "run_id": run_id,
                    "rank": idx + 1,
                    "symbol": str(c.get("symbol") or ""),
                    "base": str(c.get("base") or str(c.get("symbol") or "").split("/", 1)[0]),
                    "exchange": str(c.get("exchange") or "binance"),
                    "price_usdt": c.get("price_usdt"),
                    "price_brl": c.get("price_brl"),
                    "custo_meta_usdt": c.get("custo_meta_usdt"),
                    "custo_meta_brl": c.get("custo_meta_brl"),
                    "change_24h_pct": c.get("change_24h_pct"),
                    "volume_24h_usdt": c.get("volume_24h_usdt"),
                }
                for idx, c in enumerate(top_coins[:10])
                if isinstance(c, dict)
            ]
            if coin_rows:
                requests.post(
                    _rest_url("run_top_coins"),
                    headers=_headers(),
                    json=coin_rows,
                    timeout=REQUEST_TIMEOUT,
                ).raise_for_status()

        debate = result.get("debate_reuniao") or []
        if debate:
            debate_rows = [
                {
                    "run_id": run_id,
                    "turn_order": idx,
                    "agent": str(d.get("agent") or "leao").lower(),
                    "position": str(d.get("position") or ""),
                    "coin": str(d.get("coin") or ""),
                    "quantity": int(d["quantity"]) if d.get("quantity") else None,
                    "message": str(d.get("message") or ""),
                }
                for idx, d in enumerate(debate)
                if isinstance(d, dict) and d.get("message")
            ]
            if debate_rows:
                requests.post(
                    _rest_url("run_debate_messages"),
                    headers=_headers(),
                    json=debate_rows,
                    timeout=REQUEST_TIMEOUT,
                ).raise_for_status()

        events = result.get("event_log") or []
        if events:
            event_rows = [
                {
                    "run_id": run_id,
                    "seq": idx,
                    "agent": str(ev.get("agent") or ""),
                    "room": str(ev.get("room") or ""),
                    "status": str(ev.get("status") or ""),
                    "summary": str(ev.get("summary") or ""),
                    "source": str(ev.get("source") or ""),
                    "event_time": str(ev.get("timestamp") or ""),
                }
                for idx, ev in enumerate(events)
                if isinstance(ev, dict)
            ]
            if event_rows:
                requests.post(
                    _rest_url("run_events"),
                    headers=_headers(),
                    json=event_rows,
                    timeout=REQUEST_TIMEOUT,
                ).raise_for_status()

        log_agent("DB", f"Rodada salva no Supabase (run_id={run_id}).")
        return run_id
    except Exception as exc:
        log_agent("DB", f"Aviso: falha ao salvar rodada no Supabase ({exc}).")
        return None


def list_recent_runs(limit: int = 10) -> list[dict[str, Any]]:
    if not is_db_configured():
        return []
    try:
        resp = requests.get(
            _rest_url("analysis_runs"),
            params={
                "select": "id,created_at,budget_meta_moedas,status,winner_coin,winner_quantity,error_message",
                "order": "created_at.desc",
                "limit": str(max(1, min(50, limit))),
            },
            headers=_headers(),
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []
    except Exception as exc:
        log_agent("DB", f"Aviso: falha ao listar rodadas ({exc}).")
        return []


def load_run_from_db(run_id: str) -> dict[str, Any] | None:
    if not is_db_configured() or not run_id:
        return None
    try:
        run_resp = requests.get(
            _rest_url("analysis_runs"),
            params={"id": f"eq.{run_id}", "select": "*", "limit": "1"},
            headers=_headers(),
            timeout=REQUEST_TIMEOUT,
        )
        run_resp.raise_for_status()
        runs = run_resp.json()
        if not runs:
            return None
        run = runs[0]

        coins_resp = requests.get(
            _rest_url("run_top_coins"),
            params={"run_id": f"eq.{run_id}", "order": "rank.asc", "select": "*"},
            headers=_headers(),
            timeout=REQUEST_TIMEOUT,
        )
        coins_resp.raise_for_status()

        debate_resp = requests.get(
            _rest_url("run_debate_messages"),
            params={"run_id": f"eq.{run_id}", "order": "turn_order.asc", "select": "*"},
            headers=_headers(),
            timeout=REQUEST_TIMEOUT,
        )
        debate_resp.raise_for_status()

        events_resp = requests.get(
            _rest_url("run_events"),
            params={"run_id": f"eq.{run_id}", "order": "seq.asc", "select": "*"},
            headers=_headers(),
            timeout=REQUEST_TIMEOUT,
        )
        events_resp.raise_for_status()

        top_coins = [
            {
                "symbol": c.get("symbol"),
                "base": c.get("base"),
                "exchange": c.get("exchange"),
                "price_usdt": float(c["price_usdt"]) if c.get("price_usdt") is not None else None,
                "price_brl": float(c["price_brl"]) if c.get("price_brl") is not None else None,
                "custo_meta_usdt": float(c["custo_meta_usdt"]) if c.get("custo_meta_usdt") is not None else None,
                "custo_meta_brl": float(c["custo_meta_brl"]) if c.get("custo_meta_brl") is not None else None,
                "change_24h_pct": float(c["change_24h_pct"]) if c.get("change_24h_pct") is not None else None,
                "volume_24h_usdt": float(c["volume_24h_usdt"]) if c.get("volume_24h_usdt") is not None else None,
            }
            for c in coins_resp.json()
        ]

        debate = [
            {
                "agent": d.get("agent"),
                "position": d.get("position") or "",
                "coin": d.get("coin") or "",
                "quantity": int(d["quantity"]) if d.get("quantity") is not None else int(run.get("budget_meta_moedas") or 100),
                "message": d.get("message") or "",
            }
            for d in debate_resp.json()
        ]

        events = [
            {
                "agent": ev.get("agent") or "",
                "room": ev.get("room") or "",
                "status": ev.get("status") or "",
                "summary": ev.get("summary") or "",
                "source": ev.get("source") or "",
                "timestamp": ev.get("event_time") or "",
            }
            for ev in events_resp.json()
        ]

        return {
            "budget_meta_moedas": int(run.get("budget_meta_moedas") or 100),
            "top_coins": top_coins,
            "relatorio_radar": run.get("relatorio_radar") or "",
            "relatorio_analista": run.get("relatorio_analista") or "",
            "relatorio_baleias": run.get("relatorio_baleias") or "",
            "debate_reuniao": debate,
            "tese_final_leao": run.get("tese_final_leao") or "",
            "fontes_dados": run.get("fontes_dados") or {},
            "event_log": events,
        }
    except Exception as exc:
        log_agent("DB", f"Aviso: falha ao carregar rodada {run_id} ({exc}).")
        return None
