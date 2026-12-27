# Crypto Leão — Análise Multi-Agente de Criptomoedas

Sistema multi-agente em Python construído com **LangGraph** e **Google Gemini** (`langchain-google-genai`) para análise automatizada do mercado de criptomoedas. Opera tanto via **CLI** quanto por um **painel visual em Streamlit**, integrando **MCP (Model Context Protocol)** com fallback automático, **APIs diretas gratuitas** e **RPCs on-chain opcionais** (EVM e Solana).

## Arquitetura do Grafo

```mermaid
flowchart LR
    START([START]) --> radar["radar (WORKER_MODEL)"]
    radar --> analista["analista (WORKER_MODEL)"]
    radar --> rastreador["rastreador (WORKER_MODEL)"]
    analista --> leao["leao (LEAO_MODEL)"]
    rastreador --> leao
    leao --> END([END])
```

`analista` e `rastreador` rodam em **paralelo** no mesmo superstep do LangGraph. O estado compartilhado (`AgentState`) consolida `budget_meta_moedas`, `top_coins`, `relatorio_radar`, `relatorio_analista`, `relatorio_baleias`, `tese_final_leao` e `fontes_dados` (com reducer thread-safe `_merge_fontes`).

### Agentes e Fontes de Dados

| Agente | Modelo | MCP (se `USE_MCP=true`) | APIs Diretas (Python) | RPC On-Chain (opcional) | Função |
| --- | --- | --- | --- | --- | --- |
| **Radar** (`agents/radar.py`) | `WORKER_MODEL` | `ccxt-mcp`, `coingecko-mcp` | `ccxt` (Binance pública), CoinGecko trending, `yfinance` (`BRL=X`, fallback Binance/CoinGecko) | — | Varre altas 24h (volume ≥ 1M USDT, sem stablecoins/alavancados), calcula custo em USDT/BRL para `budget_meta_moedas` unidades e escolhe as Top 3 |
| **Analista** (`agents/analista.py`) | `WORKER_MODEL` | `tradingview-mcp`, `ccxt-mcp` | `ccxt` (OHLCV 1h), `pandas-ta` (RSI 14, EMA 20/50, Volume SMA 20), DeFiLlama (`/protocols`), CoinGecko fundamentos | — | Gera parecer técnico, fundamentalista e de saúde/TVL DeFi das Top 3 |
| **Rastreador** (`agents/rastreador.py`) | `WORKER_MODEL` | `whale-tracker-mcp`, `ccxt-mcp` | `ccxt` (order book depth 100 níveis, volume 15m, últimos 200 trades), DeFiLlama (`/overview/dexs` e TVL) | `web3` (EVM) e JSON-RPC (Solana) via `tools/rpc_client.py` | Identifica paredes de compra/venda de baleias, anomalias de volume, fluxo de liquidez e atividade on-chain |
| **Leão** (`agents/leao.py`) | `LEAO_MODEL` | — | `yfinance` (`^GSPC` S&P 500 e `BRL=X` Dólar) | — | Cruza os 3 relatórios + contexto macroeconômico e crava a moeda vencedora, riscos e critérios de invalidação |

## Camadas de Integração (Custo Zero + Fallback)

- **MCP (`mcp_config.json` + `tools/mcp_client.py`):** pré-configurado com `ccxt-mcp`, `coingecko-mcp` (endpoint remoto gratuito `streamable_http`), `tradingview-mcp` e `whale-tracker-mcp`. Controlado por `USE_MCP=true/false` no `.env`: se desativado, se o binário (`npx`/`uvx`) não existir ou se algum servidor falhar/expirar o timeout, os agentes fazem fallback automático para as APIs diretas.
- **APIs Diretas (`tools/market_apis.py`):** Binance pública (`ccxt`), CoinGecko (pública ou Demo key), `yfinance` e DeFiLlama (com cache em memória thread-safe).
- **RPC On-Chain (`tools/rpc_client.py`):** opcional. Basta preencher `EVM_RPC_URL` (ex: Ankr, PublicNode ou Alchemy) e/ou `SOLANA_RPC_URL` (ex: Helius) no `.env` para que o `rastreador` consulte grandes transações recentes e saldos/assinaturas de carteiras monitoradas.

## Pré-requisitos

- **Python 3.13** (recomendado/obrigatório no Windows porque `pandas-ta==0.4.71b0` fixa `numba==0.61.2`, com wheels pré-compilados até Python 3.13).
- Uma chave da API do Google Gemini (`GOOGLE_API_KEY`).
- *(Opcional)* Node.js (`npx`) e/ou `uv` (`uvx`) caso queira ativar os servidores MCP locais com `USE_MCP=true`.

## Instalação

### Windows (PowerShell)

```powershell
git clone https://github.com/Willeduca01/Trade_business.git
cd Trade_business
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

### Linux / macOS

```bash
git clone https://github.com/Willeduca01/Trade_business.git
cd Trade_business
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Configuração (`.env`)

Edite o `.env` criado a partir de [`.env.example`](.env.example):

```env
GOOGLE_API_KEY=sua_chave_google_gemini_aqui
WORKER_MODEL=gemini-helium
LEAO_MODEL=gemini-4-carbon

# MCP (opcional — fallback automático para APIs diretas se falhar)
USE_MCP=false
MCP_TIMEOUT_SECONDS=20

# CoinGecko Demo key (opcional)
COINGECKO_API_KEY=

# RPC On-Chain (opcional — deixe vazio para desativar)
EVM_RPC_URL=
EVM_WATCH_ADDRESSES=
EVM_WHALE_MIN_ETH=10.0
SOLANA_RPC_URL=
SOLANA_WATCH_ADDRESSES=
```

## Como Usar

### Terminal (CLI)

```powershell
# Windows (padrão: --budget 100)
.venv\Scripts\python.exe main.py --budget 100

# Linux/macOS
python main.py --budget 100
```

A CLI exibe logs em tempo real de cada agente, o resumo das fontes de dados utilizadas e salva automaticamente a tese final em `reports/tese_YYYY-MM-DD_HH-MM.md`.

### Painel Visual (Streamlit)

```powershell
# Windows
.venv\Scripts\streamlit.exe run app.py

# Linux/macOS
streamlit run app.py
```

O painel permite ajustar `budget` e alternar `USE_MCP` antes da rodada, exibe badges indicando a fonte de dados de cada agente (`MCP`, `API direta` e `RPC`) e organiza os relatórios em abas com download do arquivo `.md`.

### Verificação (Smoke Test)

```powershell
.venv\Scripts\python.exe test_smoke.py
```

Valida `mcp_config.json` + fallback automático, APIs diretas ao vivo (`yfinance`, DeFiLlama, CoinGecko, Binance + `pandas-ta` + order book), RPC EVM ao vivo + Solana mockado, execução paralela do grafo com `fontes_dados`, roteamento `WORKER_MODEL`/`LEAO_MODEL` e geração do relatório Markdown.

## Estrutura do Projeto

```text
.
├── agents/
│   ├── __init__.py      # AgentState, reducer fontes_dados, logger e helpers LLM/ccxt
│   ├── radar.py         # Triagem 24h, custo USDT/BRL e seleção das Top 3
│   ├── analista.py      # OHLCV, pandas-ta, fundamentos CoinGecko e saúde TVL DeFiLlama
│   ├── rastreador.py    # Order book depth, anomalias de volume, DeFiLlama e RPC on-chain
│   └── leao.py          # Contexto macro (yfinance) e tese final com LEAO_MODEL
├── tools/
│   ├── __init__.py
│   ├── mcp_client.py    # Cliente MultiServerMCPClient com timeout e fallback automático
│   ├── market_apis.py   # yfinance, CoinGecko trending e DeFiLlama (com cache)
│   └── rpc_client.py    # Consultas on-chain opcionais EVM (web3) e Solana (JSON-RPC)
├── app.py               # Painel visual Streamlit com badges de fonte por agente
├── graph.py             # Definição do StateGraph (radar -> analista || rastreador -> leao)
├── main.py              # Entrada CLI e gravação em reports/tese_YYYY-MM-DD_HH-MM.md
├── mcp_config.json      # Configuração dos servidores MCP
├── requirements.txt
├── .env.example
└── test_smoke.py
```

## Aviso

Este projeto tem finalidade estritamente **informativa e educacional**. As análises e teses geradas pelos agentes não constituem recomendação financeira ou de investimento.
