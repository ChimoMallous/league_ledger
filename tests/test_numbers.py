import pytest

from league_ledger.ai.numbers import extract, extract_all, mentions, renderings


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (7.78, {"7.78"}),
        (-7.78, {"7.78"}),
        (13021.88, {"13021.88", "13,021.88"}),
        (1584.5, {"1584.5", "1584.50", "1,584.5", "1,584.50"}),
        (100.0, {"100.0", "100.00", "100"}),
        (13, {"13"}),
        (1500, {"1500", "1,500"}),
    ],
)
def test_renderings(value, expected):
    assert renderings(value) == expected


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("a luck rating of -7.78", 7.78),
        ("7.78 below expected", -7.78),
        ("scored 13,021.88 points", 13021.88),
        ("scored 13021.88 points", 13021.88),
        ("1,584.50 points for", 1584.5),
        ("1584.5 points for", 1584.5),
        ("won 13 in a row", 13),
        ("exactly 100 points", 100.0),
    ],
)
def test_mentions_accepts(text, value):
    assert mentions(text, value)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("a rating of 17.78", 7.78),  # substring of a bigger number
        ("a rating of 7.789", 7.78),  # more precision than the fact
        ("won 13 in a row", 3),  # 3 is not in 13
        ("7.8 below expected", 7.78),  # rounded, not quoted
        ("scored 12946.02 points", 13021.88),
    ],
)
def test_mentions_rejects(text, value):
    assert not mentions(text, value)


def test_mentions_strings_are_case_insensitive():
    assert mentions("Manager DJRogers850 was unlucky", "djrogers850")
    assert not mentions("Manager Ltrain6590 was unlucky", "DJRogers850")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("A luck rating of -7.78.", ["7.78"]),
        ("DJRogers850 has 3 titles.", ["3"]),  # 850 belongs to the name
        ("Won in 2020, 2022 and 2025.", ["2020", "2022", "2025"]),
        ("They conceded 13,021.88 points.", ["13,021.88"]),
        ("Finished 6th in 2020.", ["6", "2020"]),
        ("Team T7 scored 100.", ["100"]),
    ],
)
def test_extract_reads_claims_not_names(text, expected):
    assert extract(text) == expected


def test_extract_all_is_permissive_for_tool_values():
    assert extract_all("2025 w16") == ["2025", "16"]
    assert extract("2025 w16") == ["2025"]
