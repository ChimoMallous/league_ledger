import psycopg

from league_ledger.espn.client import fetch_season
from league_ledger.espn.parse import parse_matchups, parse_teams
from league_ledger.load import save_matchups, save_raw_payload, save_teams


def sync_season(
    conn: psycopg.Connection,
    league_id: int,
    season: int,
    cookies: dict[str, str] | None = None,
) -> None:
    team_data = fetch_season(league_id, season, ["mTeam"], cookies)
    matchup_data = fetch_season(league_id, season, ["mMatchupScore"], cookies)

    save_raw_payload(conn, league_id, season, "mTeam", team_data)
    save_raw_payload(conn, league_id, season, "mMatchupScore", matchup_data)

    save_teams(conn, league_id, parse_teams(team_data))
    save_matchups(conn, league_id, parse_matchups(matchup_data))
