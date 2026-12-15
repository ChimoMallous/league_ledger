"""Score /ask against a fixed question set.

A question passes when the answer states every fact the database says it should, and
states none of the things a declined question must not invent. Which tools it reached
for is reported but not scored: a different route to the right answer is not a failure.

This is the number the project claims. Run it with:

    uv run --env-file .env pytest -m evals -s
"""

import pytest

from evals.cases import CASES, declines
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
        return False, f"{type(exc).__name__}: {exc}", set(), None

    text = answer["answer"]
    tools = {call["tool"] for call in answer["tool_calls"]}

    report = answer["grounding"]
    missing = [fact for fact in facts if not mentions(text, fact)]
    invented = [word for word in case.forbid if word.casefold() in text.casefold()]
    refused = declines(text)

    if missing:
        return False, f"missing {missing}", tools, report
    if invented:
        return False, f"invented {invented}", tools, report
    if case.decline and not refused:
        return False, "answered instead of declining", tools, report
    return True, "", tools, report


@pytest.mark.evals
def test_ask_accuracy(league):
    passed = 0
    rows = []
    ungrounded: list[tuple[str, list[str]]] = []

    for case in CASES:
        ok, why, tools, grounding = score(league, case)
        passed += ok
        if grounding and grounding["ungrounded"]:
            ungrounded.append((case.question, grounding["ungrounded"]))
        unexpected = "" if case.tools <= tools or not case.tools else f"used {tools}"
        flag = "" if not grounding else ("  " if grounding["verified"] else " ?")
        rows.append((ok, flag, case.question, why or unexpected or case.note))

    print(f"\n{'':2} {'':2} {'question':<62} notes")
    print("-" * 100)
    for ok, flag, question, note in rows:
        print(f"{'ok' if ok else 'XX'}{flag} {question[:60]:<62} {note}")

    accuracy = passed / len(CASES)
    print("-" * 100)
    print(f"{passed}/{len(CASES)} correct, accuracy {accuracy:.0%}")
    print(f"{len(CASES) - len(ungrounded)}/{len(CASES)} fully grounded")
    for question, numbers in ungrounded:
        print(f"   ? {question[:58]:<60} ungrounded {numbers}")

    assert accuracy >= MINIMUM_ACCURACY, f"accuracy {accuracy:.0%} fell below the floor"
