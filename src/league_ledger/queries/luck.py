import psycopg
from psycopg.rows import dict_row

# A team's real record depends on who they happened to be scheduled against. All-play
# scores every team against every other team in the league that week, so it measures
# how they actually played. The gap between the two is luck.
#
# Regular season only: playoff seeding is not random, so counting playoff games would
# attribute a good team's deep run to luck.
LUCK = """
with weeks as (
    select m.season, m.week, mt.canonical_member_id as member_id,
           s.score, s.opponent_score
    from matchups m
    cross join lateral (values
        (m.home_team_id, m.home_score, m.away_score),
        (m.away_team_id, m.away_score, m.home_score)
    ) as s(team_id, score, opponent_score)
    join manager_teams mt on mt.league_id = m.league_id
                         and mt.season = m.season
                         and mt.team_id = s.team_id
    where m.league_id = %(league_id)s
      and m.is_complete
      and m.playoff_tier = 'NONE'
      and (%(season)s::integer is null or m.season = %(season)s)
),
-- rank() is 1 + the number of strictly lower scores, so rank - 1 is how many teams
-- this score beat. One pass over the week, no self join.
ranked as (
    select w.*,
           rank() over (partition by season, week order by score) - 1 as beat,
           count(*) over (partition by season, week, score) - 1 as drew,
           count(*) over (partition by season, week) - 1 as opponents
    from weeks w
)
select r.member_id, m.display_name as manager,
       count(*) as games,
       count(*) filter (where r.score > r.opponent_score) as wins,
       count(*) filter (where r.score < r.opponent_score) as losses,
       count(*) filter (where r.score = r.opponent_score) as ties,
       sum(r.beat) as all_play_wins,
       sum(r.opponents - r.beat - r.drew) as all_play_losses,
       sum(r.drew) as all_play_ties,
       round(sum((r.beat + r.drew / 2.0) / nullif(r.opponents, 0)), 2)::float
           as expected_wins,
       sum(r.score)::float as points_for,
       sum(r.opponent_score)::float as points_against,
       round(
           count(*) filter (where r.score > r.opponent_score)
           + count(*) filter (where r.score = r.opponent_score) / 2.0
           - sum((r.beat + r.drew / 2.0) / nullif(r.opponents, 0)),
           2
       )::float as luck
from ranked r
left join members m on m.league_id = %(league_id)s and m.member_id = r.member_id
group by r.member_id, m.display_name
order by luck desc
"""


def get_luck(
    conn: psycopg.Connection, league_id: int, season: int | None = None
) -> list[dict]:
    """Expected wins from all-play, and how far each manager's real record sits from it.

    One row per manager: for a single season when `season` is given, all time otherwise.
    Luck is positive for a manager who won more than their scores deserved. It sums to
    zero across the league, because every game someone wins is one someone else loses.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(LUCK, {"league_id": league_id, "season": season})
        return cur.fetchall()
