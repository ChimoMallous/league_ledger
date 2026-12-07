import psycopg
from psycopg.rows import dict_row


def get_standings(conn: psycopg.Connection, league_id: int, season: int) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            select team_id, name, wins, losses, ties,
                   points_for::float as points_for,
                   points_against::float as points_against,
                   final_rank
            from teams
            where league_id = %s and season = %s
            order by nullif(final_rank, 0) nulls last, wins desc, points_for desc
            """,
            (league_id, season),
        )
        return cur.fetchall()
