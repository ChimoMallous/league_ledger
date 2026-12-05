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
