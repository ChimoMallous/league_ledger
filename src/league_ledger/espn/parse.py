def scrub_team_names(data: dict) -> dict:
    """Replace team names in place, before anything stores them.

    The league this reads is a stranger's and the service is public. Their team names
    are theirs, some are offensive, and none are needed: a manager's identity lives in
    `members.display_name`, which is stable across seasons where a team name is not.
    Done here rather than in `parse_teams` so the raw payload is scrubbed as well.
    """
    for team in data.get("teams", []):
        team["name"] = f"Team {team['id']}"
        team["abbrev"] = f"T{team['id']}"
    return data


def parse_teams(data: dict) -> list[dict]:
    rows = []
    for team in data["teams"]:
        overall = team["record"]["overall"]
        rows.append(
            {
                "season": data["seasonId"],
                "team_id": team["id"],
                "member_id": team["primaryOwner"],
                "name": team["name"],
                "wins": overall["wins"],
                "losses": overall["losses"],
                "ties": overall["ties"],
                "final_rank": team["rankCalculatedFinal"],
                "points_for": round(overall["pointsFor"], 2),
                "points_against": round(overall["pointsAgainst"], 2),
            }
        )
    return rows


def parse_matchups(data: dict) -> list[dict]:
    rows = []
    for game in data["schedule"]:
        if "away" not in game:
            continue

        home_score = round(game["home"]["totalPoints"], 2)
        away_score = round(game["away"]["totalPoints"], 2)
        rows.append(
            {
                "season": data["seasonId"],
                "week": game["matchupPeriodId"],
                "home_team_id": game["home"]["teamId"],
                "away_team_id": game["away"]["teamId"],
                "home_score": home_score,
                "away_score": away_score,
                "playoff_tier": game["playoffTierType"],
                "is_complete": game["winner"] != "UNDECIDED"
                and (home_score > 0 or away_score > 0),
            }
        )
    return rows


def parse_members(data: dict) -> list[dict]:
    """ESPN also returns each member's real first and last name. We do not store them."""
    return [
        {"member_id": member["id"], "display_name": member["displayName"]}
        for member in data.get("members", [])
    ]
