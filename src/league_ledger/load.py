import psycopg
from psycopg.types.json import Jsonb


def save_raw_payload(
    conn: psycopg.Connection, league_id: int, season: int, view: str, payload: dict
) -> None:
    conn.execute(
        """
        insert into raw_payloads (league_id, season, view, payload)
        values (%s, %s, %s, %s)
        on conflict (league_id, season, view) do update
        set payload = excluded.payload, fetched_at = now()
        """,
        (league_id, season, view, Jsonb(payload)),
    )


def save_teams(conn: psycopg.Connection, league_id: int, rows: list[dict]) -> None:
    for row in rows:
        conn.execute(
            """
            insert into teams (
                league_id, season, team_id, member_id, name, wins, losses, ties,
                final_rank, points_for, points_against
            )
            values (
                %(league_id)s, %(season)s, %(team_id)s, %(member_id)s, %(name)s,
                %(wins)s, %(losses)s, %(ties)s, %(final_rank)s, %(points_for)s,
                %(points_against)s
            )
            on conflict (league_id, season, team_id) do update set
                member_id = excluded.member_id,
                name = excluded.name,
                wins = excluded.wins,
                losses = excluded.losses,
                ties = excluded.ties,
                final_rank = excluded.final_rank,
                points_for = excluded.points_for,
                points_against = excluded.points_against
            """,
            {**row, "league_id": league_id},
        )


def save_matchups(conn: psycopg.Connection, league_id: int, rows: list[dict]) -> None:
    for row in rows:
        conn.execute(
            """
            insert into matchups (
                league_id, season, week, home_team_id, away_team_id, home_score,
                away_score, playoff_tier, is_complete
            )
            values (
                %(league_id)s, %(season)s, %(week)s, %(home_team_id)s,
                %(away_team_id)s, %(home_score)s, %(away_score)s, %(playoff_tier)s,
                %(is_complete)s
            )
            on conflict (league_id, season, week, home_team_id) do update set
                away_team_id = excluded.away_team_id,
                home_score = excluded.home_score,
                away_score = excluded.away_score,
                playoff_tier = excluded.playoff_tier,
                is_complete = excluded.is_complete
            """,
            {**row, "league_id": league_id},
        )


def save_members(conn: psycopg.Connection, league_id: int, rows: list[dict]) -> None:
    for row in rows:
        conn.execute(
            """
            insert into members (league_id, member_id, display_name)
            values (%(league_id)s, %(member_id)s, %(display_name)s)
            on conflict (league_id, member_id) do update set
                display_name = excluded.display_name
            """,
            {**row, "league_id": league_id},
        )


def save_league(
    conn: psycopg.Connection, league_id: int, name: str, first_season: int
) -> None:
    conn.execute(
        """
        insert into leagues (league_id, name, first_season)
        values (%s, %s, %s)
        on conflict (league_id) do update set
            name = excluded.name,
            first_season = excluded.first_season,
            last_synced_at = now()
        """,
        (league_id, name, first_season),
    )
