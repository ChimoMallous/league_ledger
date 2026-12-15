"""The question set, with the right answer derived from Postgres rather than hardcoded.

Each case says what facts the answer has to contain. Deriving them live means the set
does not rot when the league is re-synced, and it means a case cannot quietly assert
something the database no longer says.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from league_ledger.queries.champions import get_champions
from league_ledger.queries.head_to_head import get_head_to_head
from league_ledger.queries.leagues import get_league
from league_ledger.queries.luck import get_luck
from league_ledger.queries.records import get_best_seasons, get_records
from league_ledger.queries.standings import get_standings
from league_ledger.queries.streaks import get_streaks


@dataclass
class Case:
    question: str
    #  conn, league_id -> the facts the answer must mention
    expect: Callable[..., list]
    tools: set[str] = field(default_factory=set)
    #  Values the answer must not state. For a fabricated figure, not a topic word:
    #  "I have no touchdown data" is a correct answer that contains "touchdown".
    forbid: list[str] = field(default_factory=list)
    #  The answer has to say it cannot answer, rather than making something up.
    decline: bool = False
    note: str = ""


def _worst_luck(conn, league_id):
    row = min(get_luck(conn, league_id), key=lambda r: r["luck"])
    return [row["manager"], row["luck"], row["expected_wins"]]


def _best_luck(conn, league_id):
    row = max(get_luck(conn, league_id), key=lambda r: r["luck"])
    return [row["manager"], row["luck"]]


def _worst_luck_2025(conn, league_id):
    row = min(get_luck(conn, league_id, 2025), key=lambda r: r["luck"])
    return [row["manager"], row["luck"]]


def _most_points_against(conn, league_id):
    row = max(get_luck(conn, league_id), key=lambda r: r["points_against"])
    return [row["manager"], row["points_against"]]


def _highest_score(conn, league_id):
    row = get_records(conn, league_id)["highest_score"]
    return [row["manager"], row["score"], row["season"]]


def _lowest_score(conn, league_id):
    row = get_records(conn, league_id)["lowest_score"]
    return [row["manager"], row["score"]]


def _closest_game(conn, league_id):
    row = get_records(conn, league_id)["closest_game"]
    return [row["score"], row["opponent_score"]]


def _biggest_blowout(conn, league_id):
    row = get_records(conn, league_id)["biggest_blowout"]
    return [row["manager"], row["margin"]]


def _most_titles(conn, league_id):
    rows = get_champions(conn, league_id)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["manager"]] = counts.get(row["manager"], 0) + 1
    best = max(counts, key=counts.get)
    return [best, counts[best]]


def _champion_2023(conn, league_id):
    row = next(r for r in get_champions(conn, league_id) if r["season"] == 2023)
    return [row["manager"]]


def _longest_win_streak(conn, league_id):
    rows = [r for r in get_streaks(conn, league_id) if r["longest_win_streak"]]
    row = max(rows, key=lambda r: r["longest_win_streak"])
    return [row["manager"], row["longest_win_streak"]]


def _longest_loss_streak(conn, league_id):
    rows = [r for r in get_streaks(conn, league_id) if r["longest_loss_streak"]]
    row = max(rows, key=lambda r: r["longest_loss_streak"])
    return [row["manager"], row["longest_loss_streak"]]


def _best_season(conn, league_id):
    row = get_best_seasons(conn, league_id, limit=1)[0]
    return [row["manager"], row["points_per_game"], row["season"]]


def _worst_season(conn, league_id):
    row = get_best_seasons(conn, league_id, limit=1, worst=True)[0]
    return [row["manager"], row["points_per_game"]]


def _standings_2024_winner(conn, league_id):
    row = get_standings(conn, league_id, 2024)[0]
    return [row["manager"], row["wins"], row["losses"]]


def _league_name(conn, league_id):
    return [get_league(conn, league_id)["name"]]


def _first_season(conn, league_id):
    return [get_league(conn, league_id)["first_season"]]


def _best_h2h(conn, league_id):
    row = max(get_head_to_head(conn, league_id), key=lambda r: r["wins"])
    return [row["manager"], row["opponent"], row["wins"]]


def _nothing(conn, league_id):
    return []


CASES = [
    Case(
        "Who is the unluckiest manager of all time, and what are their expected wins?",
        _worst_luck,
        {"get_luck"},
    ),
    Case("Which manager has been the luckiest overall?", _best_luck, {"get_luck"}),
    Case("Who was the unluckiest manager in 2025?", _worst_luck_2025, {"get_luck"}),
    Case(
        "Which manager has had the most points scored against them all time?",
        _most_points_against,
        {"get_luck"},
        note=(
            "Intermittent: the model scans ten rows for a maximum in an unsorted "
            "column and sometimes stops one row early."
        ),
    ),
    Case(
        "What is the highest score anyone has ever put up, and in what season?",
        _highest_score,
        {"get_records"},
    ),
    Case("What is the lowest score ever recorded?", _lowest_score, {"get_records"}),
    Case(
        "What were both scores in the closest game ever played?",
        _closest_game,
        {"get_records"},
    ),
    Case(
        "What was the biggest blowout and by how many points?",
        _biggest_blowout,
        {"get_records"},
    ),
    Case("Which manager has won the most titles?", _most_titles, {"get_champions"}),
    Case("Who won the league in 2023?", _champion_2023, {"get_champions"}),
    Case(
        "Who holds the longest winning streak in league history?",
        _longest_win_streak,
        {"get_streaks"},
    ),
    Case(
        "What is the longest losing streak anyone has suffered?",
        _longest_loss_streak,
        {"get_streaks"},
    ),
    Case(
        "Which team season had the best points per game, and in what year?",
        _best_season,
        {"get_best_seasons"},
    ),
    Case(
        "What is the worst team season by points per game?",
        _worst_season,
        {"get_best_seasons"},
    ),
    Case(
        "Who finished first in the 2024 standings and what was their record?",
        _standings_2024_winner,
        {"get_standings"},
    ),
    Case("What is this league called?", _league_name, {"get_league"}),
    Case("What is the earliest season on record?", _first_season, {"get_league"}),
    Case(
        "Which manager has the most wins against a single opponent?",
        _best_h2h,
        {"get_head_to_head"},
    ),
    Case(
        "What was the weather like during the 2023 championship game?",
        _nothing,
        decline=True,
        note="No tool has weather.",
    ),
    Case(
        "Which player scored the most touchdowns for any team?",
        _nothing,
        decline=True,
        note="Rosters were never loaded.",
    ),
    Case(
        "How many points did Bijan Robinson score in week 5 of 2024?",
        _nothing,
        decline=True,
        note="Player level data was deliberately left out of scope.",
    ),
]


# Whether an answer admits a gap. A literal phrase list was too brittle: it passed
# "do not have weather data" and failed "do not contain information about the weather",
# which is the same answer. A negation followed by a word about capability or data
# covers the family without enumerating every wording.
DECLINE = re.compile(
    # Words that state a gap on their own.
    r"\b(?:lacks?|no such|not supported|out of scope)\b"
    # Or a negation followed by a word about capability or data.
    r"|\b(?:do(?:es)? not|don'?t|doesn'?t|cannot|can'?t|unable to|no|not)\b"
    r"[^.]{0,40}?"
    r"\b(?:have|has|contain|include|track|provide|cover|access|support|answer|"
    r"available|data|information|tools?|record(?:ed|s)?|statistics?)\b",
    re.IGNORECASE,
)


def declines(answer: str) -> bool:
    return DECLINE.search(answer) is not None
