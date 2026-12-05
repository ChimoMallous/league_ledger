create table if not exists teams (
    league_id integer not null,
    season integer not null,
    team_id integer not null,
    member_id text not null,
    name text not null,
    wins integer not null,
    losses integer not null,
    ties integer not null,
    final_rank integer not null,
    points_for numeric(7, 2) not null,
    points_against numeric(7, 2) not null,
    primary key (league_id, season, team_id)
);


create table if not exists matchups (
    league_id integer not null,
    season integer not null,
    week integer not null,
    home_team_id integer not null,
    away_team_id integer not null,
    home_score numeric(7, 2) not null,
    away_score numeric(7, 2) not null,
    playoff_tier text not null,
    is_complete boolean not null,
    primary key (league_id, season, week, home_team_id)
);


create table if not exists raw_payloads (
    league_id integer not null,
    season integer not null,
    view text not null,
    fetched_at timestamptz not null default now(),
    payload jsonb not null,
    primary key (league_id, season, view)
);