import os
from typing import Any

import requests
from web3 import Web3

from agents import log_agent


def _parse_csv_env(name: str) -> list[str]:
    raw = os.getenv(name, "")
    return [item.strip() for item in raw.split(",") if item.strip()]


def fetch_evm_onchain(
    rpc_url: str,
    watch_addresses: list[str] | None = None,
    min_eth: float = 10.0,
) -> dict[str, Any]:
    w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 10}))
    block = w3.eth.get_block("latest", full_transactions=True)
    block_number = int(block.get("number", 0))
    txs = block.get("transactions") or []

    large_txs: list[dict[str, Any]] = []
    for tx in txs:
        val_wei = tx.get("value", 0) or 0
        val_eth = float(w3.from_wei(val_wei, "ether"))
        if val_eth >= min_eth:
            tx_hash = tx.get("hash")
            large_txs.append(
                {
                    "hash": tx_hash.hex() if hasattr(tx_hash, "hex") else str(tx_hash),
                    "from": str(tx.get("from", "")),
                    "to": str(tx.get("to", "")),
                    "value_eth": round(val_eth, 4),
                }
            )
    large_txs.sort(key=lambda t: t["value_eth"], reverse=True)

    wallets: list[dict[str, Any]] = []
    for addr in watch_addresses or []:
        if not Web3.is_address(addr):
            continue
        checksum = Web3.to_checksum_address(addr)
        balance_eth = float(w3.from_wei(w3.eth.get_balance(checksum), "ether"))
        nonce = int(w3.eth.get_transaction_count(checksum))
        wallets.append(
            {
                "address": checksum,
                "balance_eth": round(balance_eth, 4),
                "tx_count": nonce,
            }
        )

    return {
        "block_number": block_number,
        "tx_count_in_block": len(txs),
        "min_eth_filter": min_eth,
        "large_txs_top5": large_txs[:5],
        "watched_wallets": wallets,
    }


def _solana_rpc_call(rpc_url: str, method: str, params: list[Any]) -> Any:
    resp = requests.post(
        rpc_url,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=10,
    )
    resp.raise_for_status()
    payload = resp.json()
    if "error" in payload:
        raise RuntimeError(f"Solana RPC {method} error: {payload['error']}")
    return payload.get("result")


def fetch_solana_onchain(
    rpc_url: str,
    watch_addresses: list[str] | None = None,
) -> dict[str, Any]:
    slot = _solana_rpc_call(rpc_url, "getSlot", [])
    wallets: list[dict[str, Any]] = []

    for addr in watch_addresses or []:
        bal_res = _solana_rpc_call(rpc_url, "getBalance", [addr])
        lamports = int((bal_res or {}).get("value", 0))
        sigs = _solana_rpc_call(rpc_url, "getSignaturesForAddress", [addr, {"limit": 5}]) or []
        wallets.append(
            {
                "address": addr,
                "balance_sol": round(lamports / 1e9, 4),
                "recent_signatures": [
                    {
                        "signature": s.get("signature"),
                        "slot": s.get("slot"),
                        "err": s.get("err"),
                    }
                    for s in sigs
                ],
            }
        )

    return {
        "slot": slot,
        "watched_wallets": wallets,
    }


def fetch_onchain_whale_activity() -> tuple[dict[str, Any] | None, list[str]]:
    evm_url = os.getenv("EVM_RPC_URL", "").strip()
    sol_url = os.getenv("SOLANA_RPC_URL", "").strip()
    if not evm_url and not sol_url:
        return None, []

    data: dict[str, Any] = {}
    sources: list[str] = []

    if evm_url:
        try:
            evm_wallets = _parse_csv_env("EVM_WATCH_ADDRESSES")
            min_eth = float(os.getenv("EVM_WHALE_MIN_ETH", "10.0") or "10.0")
            data["evm"] = fetch_evm_onchain(evm_url, watch_addresses=evm_wallets, min_eth=min_eth)
            sources.append("RPC (EVM)")
        except Exception as exc:
            log_agent("RASTREADOR", f"Aviso: RPC EVM indisponível ({exc}).")

    if sol_url:
        try:
            sol_wallets = _parse_csv_env("SOLANA_WATCH_ADDRESSES")
            data["solana"] = fetch_solana_onchain(sol_url, watch_addresses=sol_wallets)
            sources.append("RPC (Solana)")
        except Exception as exc:
            log_agent("RASTREADOR", f"Aviso: RPC Solana indisponível ({exc}).")

    return (data or None), sources
