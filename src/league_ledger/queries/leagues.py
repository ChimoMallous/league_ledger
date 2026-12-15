import psycopg
from psycopg.rows import dict_row


def get_league(conn: psycopg.Connection, league_id: int) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            select l.league_id, l.name, l.first_season, l.last_synced_at,
                   (select max(season) from teams where league_id = l.league_id)
                       as last_season,
                   (select count(*) from matchups
                     where league_id = l.league_id and is_complete) as games
            from leagues l
            where l.league_id = %s
            """,
            (league_id,),
        )
        league = cur.fetchone()
        if league is None:
            return None

        cur.execute(
            """
            select m.member_id, m.display_name,
                   coalesce(a.canonical_member_id, m.member_id) as canonical_member_id,
                   (select count(*) from manager_teams t
                     where t.league_id = m.league_id
                       and t.canonical_member_id = m.member_id) as seasons
            from members m
            left join member_aliases a on a.league_id = m.league_id
                                      and a.member_id = m.member_id
            where m.league_id = %s
            order by lower(m.display_name)
            """,
            (league_id,),
        )
        return {**league, "members": cur.fetchall()}
