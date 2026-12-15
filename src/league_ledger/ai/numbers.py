"""Deciding whether a piece of prose mentions a given value.

Harder than it sounds, and the same problem the grounding check has to solve. 1584.5
and 1584.50 are the same number. So are 13021.88 and 13,021.88. But 7.78 does not
appear in 17.78, and 3 does not appear in 13, so a plain substring test is wrong in
both directions.

Rounding is deliberately not accepted. The model is told to quote what it was handed,
so writing 7.8 for 7.78 is a failure to do that, not a near miss.
"""

import re


def renderings(value) -> set[str]:
    """Every way a model might reasonably write this value.

    Signs are dropped: "a luck rating of -7.78" and "7.78 below expected" both count
    as mentioning 7.78, and a sign check would reject the second for no good reason.
    """
    if isinstance(value, bool):
        return {str(value).lower()}
    if isinstance(value, int):
        forms = {str(abs(value))}
    elif isinstance(value, float):
        magnitude = abs(value)
        forms = {repr(magnitude), f"{magnitude:.2f}"}
        if magnitude == int(magnitude):
            forms.add(str(int(magnitude)))
    else:
        return {str(value)}

    grouped = set()
    for form in forms:
        whole, dot, decimals = form.partition(".")
        if len(whole) > 3:
            grouped.add(f"{int(whole):,}{dot}{decimals}")
    return forms | grouped


def mentions(text: str, value) -> bool:
    """True when the text states this value, not merely contains its digits."""
    if isinstance(value, str):
        return value.casefold() in text.casefold()

    for form in renderings(value):
        # No digit, comma or point may butt up against either end, or 7.78 would match
        # inside 17.789.
        if re.search(rf"(?<![\d.,]){re.escape(form)}(?![\d.,]*\d)", text):
            return True
    return False
