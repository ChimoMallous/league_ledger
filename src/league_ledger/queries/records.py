import psycopg
from psycopg.rows import dict_row

# One row per team per game, so a team's score is comparable whether it was home
# or away. Only completed games count, which drops unplayed weeks of the current
# season.
SIDES = """
with sides as (
    select m.season, m.week, m.playoff_tier,
           s.team_id, t.name as team, tm.display_name as manager,
           s.score::float as score,
           s.opponent_id, o.name as opponent, om.display_name as opponent_manager,
           s.opponent_score::float as opponent_score,
           (s.score - s.opponent_score)::float as margin
    from matchups m
    cross join lateral (values
        (m.home_team_id, m.home_score, m.away_team_id, m.away_score),
        (m.away_team_id, m.away_score, m.home_team_id, m.home_score)
    ) as s(team_id, score, opponent_id, opponent_score)
    join teams t on t.league_id = m.league_id
                and t.season = m.season
                and t.team_id = s.team_id
    join teams o on o.league_id = m.league_id
                and o.season = m.season
                and o.team_id = s.opponent_id
    left join members tm on tm.league_id = m.league_id and tm.member_id = t.member_id
    left join members om on om.league_id = m.league_id and om.member_id = o.member_id
    where m.league_id = %(league_id)s
      and m.is_complete
      and (%(season)s::integer is null or m.season = %(season)s)
)
"""

# margin >= 0 keeps the winner's side of each game, so a game is reported once and
# always from the winner's point of view. A tied game has two such sides, broken by
# season, week, team_id.
RECORDS = (
    SIDES
    + """
(select 'highest_score' as record, * from sides
 order by score desc, season, week, team_id limit 1)
union all
(select 'lowest_score', * from sides
 order by score, season, week, team_id limit 1)
union all
(select 'biggest_blowout', * from sides where margin > 0
 order by margin desc, season, week, team_id limit 1)
union all
(select 'closest_game', * from sides where margin >= 0
 order by margin, season, week, team_id limit 1)
"""
)


def get_records(
    conn: psycopg.Connection, league_id: int, season: int | None = None
) -> dict:
    """The four extremes, keyed by record name. Empty dict when nothing is loaded."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(RECORDS, {"league_id": league_id, "season": season})
        return {row.pop("record"): row for row in cur.fetchall()}


# Points per game rather than total, so an in-progress season and a finished one are
# comparable. {direction} is filled from a boolean, never from user input.
BEST_SEASONS = """
select t.season, t.team_id, t.canonical_member_id as member_id,
       m.display_name as manager,
       t.wins, t.losses, t.ties, t.final_rank,
       t.points_for::float as points_for,
       round(t.points_for / (t.wins + t.losses + t.ties), 2)::float as points_per_game
from manager_teams t
left join members m on m.league_id = t.league_id
                   and m.member_id = t.canonical_member_id
where t.league_id = %(league_id)s
  and t.wins + t.losses + t.ties > 0
order by points_per_game {direction}, t.season
limit %(limit)s
"""


def get_best_seasons(
    conn: psycopg.Connection, league_id: int, limit: int = 10, worst: bool = False
) -> list[dict]:
    """Team seasons ranked by points per game, best first or worst first."""
    sql = BEST_SEASONS.format(direction="asc" if worst else "desc")
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, {"league_id": league_id, "limit": limit})
        return cur.fetchall()
