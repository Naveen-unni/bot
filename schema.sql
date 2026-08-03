-- Atlas AI — Supabase schema
-- Run this in the Supabase SQL editor before starting the app.

create extension if not exists vector;

create table if not exists users (
    id uuid primary key default gen_random_uuid(),
    telegram_id bigint unique not null,
    username text,
    first_name text,
    onboarding_completed boolean default false,
    created_at timestamptz default now()
);

create table if not exists user_profiles (
    user_id uuid primary key references users(id) on delete cascade,
    occupation text,
    interests text[],
    industries text[],
    companies_followed text[],
    vertical text default 'finance',
    briefing_time time,
    briefing_types text[],
    timezone text default 'UTC',
    updated_at timestamptz default now()
);

create table if not exists conversations (
    id uuid primary key default gen_random_uuid(),
    user_id uuid references users(id) on delete cascade,
    role text not null,
    content text not null,
    created_at timestamptz default now()
);

create table if not exists conversation_embeddings (
    id uuid primary key default gen_random_uuid(),
    user_id uuid references users(id) on delete cascade,
    conversation_id uuid references conversations(id) on delete cascade,
    content text not null,
    embedding vector(1536),
    created_at timestamptz default now()
);

create index if not exists conversation_embeddings_idx
    on conversation_embeddings using ivfflat (embedding vector_cosine_ops) with (lists = 100);

create table if not exists integrations (
    id uuid primary key default gen_random_uuid(),
    user_id uuid references users(id) on delete cascade,
    provider text default 'google_calendar',
    access_token text not null,
    refresh_token text not null,
    expires_at timestamptz,
    scopes text,
    connected_at timestamptz default now(),
    unique(user_id, provider)
);

create table if not exists sent_news (
    id uuid primary key default gen_random_uuid(),
    user_id uuid references users(id) on delete cascade,
    news_hash text not null,
    sent_at timestamptz default now(),
    unique(user_id, news_hash)
);

create or replace function match_conversations (
    query_embedding vector(1536),
    match_user_id uuid,
    match_count int default 5
)
returns table (
    content text,
    similarity float
)
language sql stable
as $$
    select content, 1 - (embedding <=> query_embedding) as similarity
    from conversation_embeddings
    where user_id = match_user_id
    order by embedding <=> query_embedding
    limit match_count;
$$;
