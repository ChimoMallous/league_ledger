"""Checking that the numbers in an answer came from somewhere.

The model is told every figure it states must appear in a tool result. This verifies
it, by collecting every value the tools actually returned and testing each number in
the answer against that set.

It reports rather than rejects, on purpose. Some ungrounded numbers are legitimate:
counting three championship rows is correct reasoning even though no tool returned a
3. Rejecting those would punish the model for being right. So the report says which
numbers were not found, and the caller decides.

What this does NOT catch: a real number used to make a false claim. "12946.02 is the
highest" passes here, because 12946.02 is genuinely in a tool result. Only the eval
suite catches that.
"""

from league_ledger.ai.numbers import extract, extract_all, normalise, renderings


def _collect(node, found: set[str]) -> None:
    """Every number a tool result contains, including inside strings like "2025 w16"."""
    if isinstance(node, bool) or node is None:
        return
    if isinstance(node, dict):
        for value in node.values():
            _collect(value, found)
    elif isinstance(node, list):
        for value in node:
            _collect(value, found)
    elif isinstance(node, int | float):
        found.update(normalise(form) for form in renderings(node))
    elif isinstance(node, str):
        found.update(normalise(number) for number in extract_all(node))


def check(answer: str, tool_calls: list[dict], question: str = "") -> dict:
    """Split the answer's numbers into those it was given and those it was not.

    Three sources count as given. Tool results, obviously. Tool call arguments, because
    a season the caller filtered on is a number we handed over, and several queries
    group it away so it never appears in a row. And the question itself: repeating the
    year someone asked about is not a claim about data.
    """
    available: set[str] = set()
    _collect(question, available)
    for call in tool_calls:
        _collect(call.get("args"), available)
        _collect(call.get("result"), available)

    grounded, ungrounded = [], []
    for number in extract(answer):
        target = grounded if normalise(number) in available else ungrounded
        target.append(number)

    return {
        "grounded": sorted(set(grounded)),
        "ungrounded": sorted(set(ungrounded)),
        "verified": not ungrounded,
    }
