import psycopg
from psycopg.rows import dict_row

# One row per manager per completed game, with the opponent attached. Managers come
# from manager_teams rather than teams so merged accounts count as one person.
MEETINGS = """
with sides as (
    select mt.canonical_member_id as member_id, s.score,
           ot.canonical_member_id as opponent_id, s.opponent_score
    from matchups m
    cross join lateral (values
        (m.home_team_id, m.home_score, m.away_team_id, m.away_score),
        (m.away_team_id, m.away_score, m.home_team_id, m.home_score)
    ) as s(team_id, score, opponent_id, opponent_score)
    join manager_teams mt on mt.league_id = m.league_id
                         and mt.season = m.season
                         and mt.team_id = s.team_id
    join manager_teams ot on ot.league_id = m.league_id
                         and ot.season = m.season
                         and ot.team_id = s.opponent_id
    where m.league_id = %(league_id)s
      and m.is_complete
)
select s.member_id, me.display_name as manager,
       s.opponent_id, them.display_name as opponent,
       count(*) as games,
       count(*) filter (where s.score > s.opponent_score) as wins,
       count(*) filter (where s.score < s.opponent_score) as losses,
       count(*) filter (where s.score = s.opponent_score) as ties,
       sum(s.score)::float as points_for,
       sum(s.opponent_score)::float as points_against
from sides s
left join members me on me.league_id = %(league_id)s and me.member_id = s.member_id
left join members them on them.league_id = %(league_id)s
                      and them.member_id = s.opponent_id
where s.member_id <> s.opponent_id
  and (%(member_id)s::text is null or s.member_id = %(member_id)s)
group by s.member_id, me.display_name, s.opponent_id, them.display_name
order by wins desc, games desc, s.opponent_id
"""


def get_head_to_head(
    conn: psycopg.Connection, league_id: int, member_id: str | None = None
) -> list[dict]:
    """All-time record for every manager pair, or for one manager against the rest."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(MEETINGS, {"league_id": league_id, "member_id": member_id})
        return cur.fetchall()
