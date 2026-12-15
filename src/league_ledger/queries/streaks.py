import psycopg
from psycopg.rows import dict_row

# Gaps and islands. Numbering a manager's games twice, once overall and once within
# each result, gives a difference that stays constant for as long as the result does,
# so grouping on it collapses each unbroken run into one row.
#
# Streaks run across seasons and include playoff games: a win is a win. A tie belongs
# to neither run, so it breaks both.
STREAKS = """
with games as (
    select m.season, m.week, mt.canonical_member_id as member_id,
           case when s.score > s.opponent_score then 'W'
                when s.score < s.opponent_score then 'L'
                else 'T' end as result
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
),
runs as (
    select g.*,
           row_number() over (partition by member_id order by season, week)
         - row_number() over (partition by member_id, result order by season, week)
               as run
    from games g
),
-- season * 100 + week collapses the two ordering columns into one sortable number.
-- Taking min(season) and min(week) separately is wrong for a run that crosses a
-- season boundary: it reads the season off one game and the week off another.
streaks as (
    select member_id, result, count(*) as length,
           min(season * 100 + week) as first_game,
           max(season * 100 + week) as last_game
    from runs
    where result <> 'T'
    group by member_id, result, run
),
longest as (
    select distinct on (member_id, result) *
    from streaks
    order by member_id, result, length desc, last_game desc
),
labelled as (
    select member_id, result, length,
           format('%%s w%%s', first_game / 100, first_game %% 100) as started,
           format('%%s w%%s', last_game / 100, last_game %% 100) as ended
    from longest
)
select l.member_id, m.display_name as manager,
       max(l.length) filter (where l.result = 'W') as longest_win_streak,
       max(l.started) filter (where l.result = 'W') as win_streak_started,
       max(l.ended) filter (where l.result = 'W') as win_streak_ended,
       max(l.length) filter (where l.result = 'L') as longest_loss_streak,
       max(l.started) filter (where l.result = 'L') as loss_streak_started,
       max(l.ended) filter (where l.result = 'L') as loss_streak_ended
from labelled l
left join members m on m.league_id = %(league_id)s and m.member_id = l.member_id
group by l.member_id, m.display_name
order by longest_win_streak desc nulls last
"""


def get_streaks(conn: psycopg.Connection, league_id: int) -> list[dict]:
    """Each manager's longest winning and losing run, and when it happened."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(STREAKS, {"league_id": league_id})
        return cur.fetchall()
