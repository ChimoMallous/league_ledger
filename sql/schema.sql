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

create table if not exists leagues (
    league_id integer primary key,
    name text not null,
    first_season integer not null,
    last_synced_at timestamptz not null default now()
);


create table if not exists members (
    league_id integer not null,
    member_id text not null,
    display_name text not null,
    primary key (league_id, member_id)
);


-- One row per ESPN account that belongs to someone who already has another one,
-- for managers who left and rejoined under a new login. Hand written, because at
-- a dozen people a year the cost of being wrong outweighs anything automatic.
create table if not exists member_aliases (
    league_id integer not null,
    member_id text not null,
    canonical_member_id text not null,
    primary key (league_id, member_id),
    check (member_id <> canonical_member_id)
);


-- Team rows attributed to a canonical manager. Every per-manager query reads this
-- instead of teams, so alias resolution lives in exactly one place.
create or replace view manager_teams as
select t.*,
       coalesce(a.canonical_member_id, t.member_id) as canonical_member_id
from teams t
left join member_aliases a on a.league_id = t.league_id
                          and a.member_id = t.member_id;
