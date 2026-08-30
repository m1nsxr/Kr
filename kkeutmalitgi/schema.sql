-- 끝말잇기 DB 스키마 (규칙 30, 35)
-- Supabase SQL Editor 에서 실행하세요.

create table if not exists words (
    id bigint generated always as identity primary key,
    raw_word text,
    dictionary_word text,
    game_word text not null unique,
    playable boolean not null default true,
    first_syllable text not null,
    last_syllable text not null,
    normalized_first text not null,
    normalized_last text not null,
    pronunciation text,
    origin text,
    dialect boolean default false,
    archaic boolean default false,
    north_korean boolean default false,
    technical boolean default false,
    foreign boolean default false,
    normalization_version text,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

create table if not exists word_pos (
    id bigint generated always as identity primary key,
    word_id bigint not null references words(id) on delete cascade,
    pos text not null,
    unique (word_id, pos)
);

create table if not exists definitions (
    id bigint generated always as identity primary key,
    word_id bigint not null references words(id) on delete cascade,
    definition text not null,
    definition_order int not null default 1
);

create table if not exists word_connections (
    id bigint generated always as identity primary key,
    from_word_id bigint not null references words(id) on delete cascade,
    to_word_id bigint not null references words(id) on delete cascade,
    from_ending text not null,
    to_starting text not null,
    is_dueum_rule boolean not null default false,
    connection_type text not null default 'standard',
    created_at timestamptz default now(),
    unique (from_word_id, to_word_id)
);

create table if not exists word_analysis (
    id bigint generated always as identity primary key,
    word_id bigint not null unique references words(id) on delete cascade,
    category text not null check (category in ('ONE_SHOT', 'LOSING', 'FORCING', 'DEFENSIVE')),
    next_word_count int not null,
    is_one_shot boolean not null,
    is_losing boolean not null,
    is_forcing boolean not null,
    is_defensive boolean not null,
    analysis_version text not null,
    updated_at timestamptz default now()
);

-- 인덱스 (규칙 35)
create index if not exists idx_words_game_word on words (game_word);
create index if not exists idx_words_first_syllable on words (first_syllable);
create index if not exists idx_words_last_syllable on words (last_syllable);
create index if not exists idx_words_normalized_first on words (normalized_first);
create index if not exists idx_words_normalized_last on words (normalized_last);
create index if not exists idx_words_playable on words (playable);

create index if not exists idx_word_pos_word_id on word_pos (word_id);
create index if not exists idx_definitions_word_id on definitions (word_id);

create index if not exists idx_connections_from on word_connections (from_word_id);
create index if not exists idx_connections_to on word_connections (to_word_id);

create index if not exists idx_analysis_category on word_analysis (category);
create index if not exists idx_analysis_word_id on word_analysis (word_id);
