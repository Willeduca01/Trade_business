-- Crypto Leão — Schema Postgres / Supabase (idempotente)
-- Cole e execute este script em: SQL Editor -> New query -> Run

create extension if not exists pgcrypto;

-- 1. Rodadas principais de análise
create table if not exists public.analysis_runs (
    id uuid primary key default gen_random_uuid(),
    created_at timestamptz not null default now(),
    budget_meta_moedas integer not null default 100 check (budget_meta_moedas > 0),
    status text not null default 'completed' check (status in ('running', 'completed', 'error')),
    winner_coin text,
    winner_quantity integer check (winner_quantity is null or winner_quantity > 0),
    worker_model text,
    leao_model text,
    use_mcp boolean not null default false,
    relatorio_radar text,
    relatorio_analista text,
    relatorio_baleias text,
    tese_final_leao text,
    fontes_dados jsonb not null default '{}'::jsonb,
    error_message text
);

-- 2. Top moedas selecionadas pelo Radar em cada rodada
create table if not exists public.run_top_coins (
    id bigint generated always as identity primary key,
    run_id uuid not null references public.analysis_runs(id) on delete cascade,
    rank smallint not null check (rank between 1 and 10),
    symbol text not null,
    base text not null,
    exchange text not null default 'binance',
    price_usdt numeric,
    price_brl numeric,
    custo_meta_usdt numeric,
    custo_meta_brl numeric,
    change_24h_pct numeric,
    volume_24h_usdt numeric,
    created_at timestamptz not null default now()
);

-- 3. Transcrição do debate na Sala de Reuniões
create table if not exists public.run_debate_messages (
    id bigint generated always as identity primary key,
    run_id uuid not null references public.analysis_runs(id) on delete cascade,
    turn_order smallint not null check (turn_order >= 0),
    agent text not null check (agent in ('radar', 'analista', 'rastreador', 'leao')),
    position text,
    coin text,
    quantity integer check (quantity is null or quantity > 0),
    message text not null,
    created_at timestamptz not null default now()
);

-- 4. Log de eventos usado no Escritório Virtual / Replay
create table if not exists public.run_events (
    id bigint generated always as identity primary key,
    run_id uuid not null references public.analysis_runs(id) on delete cascade,
    seq smallint not null check (seq >= 0),
    agent text not null,
    room text not null,
    status text not null,
    summary text,
    source text,
    event_time text,
    created_at timestamptz not null default now()
);

-- Índices para histórico e filtros rápidos
create index if not exists idx_analysis_runs_created_at
    on public.analysis_runs (created_at desc);
create index if not exists idx_run_top_coins_run_id
    on public.run_top_coins (run_id);
create index if not exists idx_run_top_coins_symbol
    on public.run_top_coins (symbol);
create index if not exists idx_run_debate_run_id
    on public.run_debate_messages (run_id, turn_order);
create index if not exists idx_run_events_run_id
    on public.run_events (run_id, seq);

-- View de resumo para listagem rápida de rodadas
create or replace view public.v_recent_runs as
select
    r.id,
    r.created_at,
    r.budget_meta_moedas,
    r.status,
    r.winner_coin,
    r.winner_quantity,
    r.worker_model,
    r.leao_model,
    r.use_mcp,
    r.error_message,
    (select count(*) from public.run_top_coins c where c.run_id = r.id) as top_coins_count,
    (select count(*) from public.run_debate_messages d where d.run_id = r.id) as debate_count,
    (select count(*) from public.run_events e where e.run_id = r.id) as events_count
from public.analysis_runs r
order by r.created_at desc;

-- Row Level Security (RLS) ativada sem policies públicas para anon:
-- apenas o backend com SUPABASE_SECRET_KEY (service_role) acessa as tabelas.
alter table public.analysis_runs enable row level security;
alter table public.run_top_coins enable row level security;
alter table public.run_debate_messages enable row level security;
alter table public.run_events enable row level security;
