"""What the model is allowed to do.

Every tool is one of the tested query functions. The model cannot write SQL, so the
set of questions it can answer is finite and so is the set we can score it on.

`league_id` is deliberately not a declared parameter. It comes from the URL and is
injected on dispatch, so a question can never reach another league's data.
"""

import psycopg

from league_ledger.queries.champions import get_champions
from league_ledger.queries.head_to_head import get_head_to_head
from league_ledger.queries.leagues import get_league
from league_ledger.queries.luck import get_luck
from league_ledger.queries.records import get_best_seasons, get_records
from league_ledger.queries.standings import get_standings
from league_ledger.queries.streaks import get_streaks

SEASON = {
    "type": "integer",
    "description": "A single season, e.g. 2024. Omit for all seasons combined.",
}

DECLARATIONS = [
    {
        "name": "get_league",
        "description": (
            "The league's name, the seasons it covers, and every manager with their "
            "display name and member_id. Call this first when a question names a "
            "manager, to look up their member_id."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "get_standings",
        "description": "Final standings for one season: record, points for and against, rank.",
        "parameters": {
            "type": "object",
            "properties": {"season": SEASON},
            "required": ["season"],
        },
    },
    {
        "name": "get_champions",
        "description": "The winning team of every finished season.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "get_records",
        "description": (
            "Extremes of single games: highest score, lowest score, biggest blowout, "
            "closest game."
        ),
        "parameters": {"type": "object", "properties": {"season": SEASON}},
    },
    {
        "name": "get_luck",
        "description": (
            "All-play expected wins and luck per manager. Luck is real wins minus the "
            "wins their weekly scores deserved against the whole league. Positive means "
            "they won more than they should have. Also returns points for and against. "
            "Note that points against is not a measure of luck: it ignores the manager's "
            "own score, so a high scoring team in high scoring games looks unlucky when "
            "it was not. Use the luck field. Regular season only."
        ),
        "parameters": {"type": "object", "properties": {"season": SEASON}},
    },
    {
        "name": "get_streaks",
        "description": "Each manager's longest winning and losing run, and when it happened.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "get_best_seasons",
        "description": "Team seasons ranked by points per game, best first or worst first.",
        "parameters": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "How many rows. Default 10.",
                },
                "worst": {
                    "type": "boolean",
                    "description": "True to rank worst first.",
                },
            },
        },
    },
    {
        "name": "get_head_to_head",
        "description": (
            "All-time record for every manager pair, one row per pair. Call it once "
            "with no arguments to compare the whole league; never call it once per "
            "manager. Pass member_id only when the question is about one named manager."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "member_id": {
                    "type": "string",
                    "description": "A member_id from get_league, braces included.",
                }
            },
        },
    },
]

HANDLERS = {
    "get_league": get_league,
    "get_standings": get_standings,
    "get_champions": get_champions,
    "get_records": get_records,
    "get_luck": get_luck,
    "get_streaks": get_streaks,
    "get_best_seasons": get_best_seasons,
    "get_head_to_head": get_head_to_head,
}


class UnknownTool(Exception):
    pass


def call(conn: psycopg.Connection, league_id: int, name: str, args: dict):
    """Run one tool. Raises UnknownTool for a name the model invented."""
    handler = HANDLERS.get(name)
    if handler is None:
        raise UnknownTool(name)
    return handler(conn, league_id, **args)
