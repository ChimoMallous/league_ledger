import psycopg

from league_ledger.espn.client import ESPNError, fetch_season
from league_ledger.espn.parse import parse_matchups, parse_teams
from league_ledger.load import save_matchups, save_raw_payload, save_teams

VIEWS = ["mTeam", "mMatchupScore"]


def save_season(
    conn: psycopg.Connection, league_id: int, season: int, payload: dict
) -> None:
    save_raw_payload(conn, league_id, season, ",".join(VIEWS), payload)
    save_teams(conn, league_id, parse_teams(payload))
    save_matchups(conn, league_id, parse_matchups(payload))


def sync_season(
    conn: psycopg.Connection,
    league_id: int,
    season: int,
    cookies: dict[str, str] | None = None,
) -> None:
    payload = fetch_season(league_id, season, VIEWS, cookies)
    save_season(conn, league_id, season, payload)


def sync_league(
    conn: psycopg.Connection,
    league_id: int,
    current_season: int,
    cookies: dict[str, str] | None = None,
) -> dict:
    # Every view response carries `status`, so the current season's own payload
    # also gives the season list. No separate mSettings request.
    current = fetch_season(league_id, current_season, VIEWS, cookies)
    seasons = [*current["status"]["previousSeasons"], current_season]

    loaded = []
    failed = {}
    for season in seasons:
        try:
            with conn.transaction():
                if season == current_season:
                    save_season(conn, league_id, season, current)
                else:
                    sync_season(conn, league_id, season, cookies)
        except ESPNError as exc:
            failed[season] = type(exc).__name__
        else:
            loaded.append(season)

    return {"loaded": loaded, "failed": failed}
