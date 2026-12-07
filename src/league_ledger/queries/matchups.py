import psycopg
from psycopg.rows import dict_row


def get_matchups(
    conn: psycopg.Connection, league_id: int, season: int, week: int | None = None
) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            select m.week,
                   m.home_team_id, home.name as home_team, m.home_score::float as home_score,
                   m.away_team_id, away.name as away_team, m.away_score::float as away_score,
                   m.playoff_tier, m.is_complete
            from matchups m
            join teams home on home.league_id = m.league_id
                           and home.season = m.season
                           and home.team_id = m.home_team_id
            join teams away on away.league_id = m.league_id
                           and away.season = m.season
                           and away.team_id = m.away_team_id
            where m.league_id = %(league_id)s
              and m.season = %(season)s
              and (%(week)s::integer is null or m.week = %(week)s)
            order by m.week, m.home_team_id
            """,
            {"league_id": league_id, "season": season, "week": week},
        )
        return cur.fetchall()
