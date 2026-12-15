import psycopg
from psycopg.rows import dict_row


def get_champions(conn: psycopg.Connection, league_id: int) -> list[dict]:
    """One row per finished season. In-progress seasons have final_rank 0.

    Reads manager_teams so a manager who changed ESPN accounts keeps one identity, and
    carries the manager through: team names are placeholders, so without this a title
    cannot be attributed to anyone.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            select t.season, t.team_id, t.name,
                   t.canonical_member_id as member_id, m.display_name as manager,
                   t.wins, t.losses, t.ties,
                   t.points_for::float as points_for,
                   t.points_against::float as points_against
            from manager_teams t
            left join members m on m.league_id = t.league_id
                               and m.member_id = t.canonical_member_id
            where t.league_id = %s and t.final_rank = 1
            order by t.season
            """,
            (league_id,),
        )
        return cur.fetchall()
