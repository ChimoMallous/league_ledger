import psycopg
from psycopg.rows import dict_row


def get_champions(conn: psycopg.Connection, league_id: int) -> list[dict]:
    """One row per finished season. In-progress seasons have final_rank 0."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            select season, team_id, name, wins, losses, ties,
                   points_for::float as points_for,
                   points_against::float as points_against
            from teams
            where league_id = %s and final_rank = 1
            order by season
            """,
            (league_id,),
        )
        return cur.fetchall()
