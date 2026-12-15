"""Score /ask against a fixed question set.

A question passes when the answer states every fact the database says it should, and
states none of the things a declined question must not invent. Which tools it reached
for is reported but not scored: a different route to the right answer is not a failure.

This is the number the project claims. Run it with:

    uv run --env-file .env pytest -m evals -s
"""

import pytest

from evals.cases import CASES, DECLINE_MARKERS
from evals.conftest import LEAGUE_ID
from league_ledger.ai.ask import NoAnswer, TooManyToolCalls, ask
from league_ledger.ai.gemini import GeminiError
from league_ledger.ai.numbers import mentions

# Raise this as the system improves. It is a floor, not the result: the printed score
# is the measurement.
MINIMUM_ACCURACY = 0.85


def score(conn, case):
    facts = case.expect(conn, LEAGUE_ID)
    try:
        answer = ask(conn, LEAGUE_ID, case.question)
    except (GeminiError, NoAnswer, TooManyToolCalls) as exc:
        # A refusal to answer is scored. Anything else is a bug and should surface.
        return False, f"{type(exc).__name__}: {exc}", set()

    text = answer["answer"]
    tools = {call["tool"] for call in answer["tool_calls"]}

    missing = [fact for fact in facts if not mentions(text, fact)]
    invented = [word for word in case.forbid if word.casefold() in text.casefold()]
    lowered = text.casefold()
    refused = any(marker in lowered for marker in DECLINE_MARKERS)

    if missing:
        return False, f"missing {missing}", tools
    if invented:
        return False, f"invented {invented}", tools
    if case.decline and not refused:
        return False, "answered instead of declining", tools
    return True, "", tools


@pytest.mark.evals
def test_ask_accuracy(league):
    passed = 0
    report = []

    for case in CASES:
        ok, why, tools = score(league, case)
        passed += ok
        unexpected = "" if case.tools <= tools or not case.tools else f"used {tools}"
        report.append((ok, case.question, why, unexpected, case.note))

    print(f"\n{'':2} {'question':<62} notes")
    print("-" * 100)
    for ok, question, why, unexpected, note in report:
        print(f"{'ok' if ok else 'XX'} {question[:60]:<62} {why or unexpected or note}")

    accuracy = passed / len(CASES)
    print("-" * 100)
    print(f"{passed}/{len(CASES)} correct, accuracy {accuracy:.0%}")

    assert accuracy >= MINIMUM_ACCURACY, f"accuracy {accuracy:.0%} fell below the floor"
