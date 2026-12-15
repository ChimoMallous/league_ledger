import psycopg
from psycopg.rows import dict_row


def get_standings(conn: psycopg.Connection, league_id: int, season: int) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            select t.team_id, t.name,
                   t.canonical_member_id as member_id, m.display_name as manager,
                   t.wins, t.losses, t.ties,
                   t.points_for::float as points_for,
                   t.points_against::float as points_against,
                   t.final_rank
            from manager_teams t
            left join members m on m.league_id = t.league_id
                               and m.member_id = t.canonical_member_id
            where t.league_id = %s and t.season = %s
            order by nullif(t.final_rank, 0) nulls last, t.wins desc, t.points_for desc
            """,
            (league_id, season),
        )
        return cur.fetchall()
