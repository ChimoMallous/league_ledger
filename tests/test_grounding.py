from league_ledger.ai.grounding import check


def call(result):
    return [{"tool": "get_luck", "args": {}, "result": result}]


def test_a_quoted_number_is_grounded():
    report = check(
        "DJRogers850 has a luck rating of -7.78.",
        call([{"manager": "DJRogers850", "luck": -7.78}]),
    )

    assert report == {"grounded": ["7.78"], "ungrounded": [], "verified": True}


def test_an_invented_number_is_flagged():
    report = check(
        "DJRogers850 has a luck rating of -9.20.",
        call([{"manager": "DJRogers850", "luck": -7.78}]),
    )

    assert report["ungrounded"] == ["9.20"]
    assert report["verified"] is False


def test_thousands_separators_match():
    report = check("They conceded 13,021.88 points.", call([{"pa": 13021.88}]))

    assert report["verified"] is True


def test_trailing_zero_matches():
    report = check("They scored 1,584.50 points.", call([{"pf": 1584.5}]))

    assert report["verified"] is True


def test_rounding_is_not_grounding():
    """The model is told to quote what it was handed, so 7.8 for 7.78 is a miss."""
    report = check("A luck rating of 7.8.", call([{"luck": -7.78}]))

    assert report["ungrounded"] == ["7.8"]


def test_numbers_inside_strings_count():
    """Streaks return spans like "2025 w16", so 2025 and 16 are both available."""
    report = check(
        "The streak ran from 2025 week 16.",
        call([{"win_streak_started": "2025 w16"}]),
    )

    assert report["verified"] is True


def test_nested_results_are_searched():
    report = check(
        "The league has 11 members.",
        call({"name": "League of Clutch", "members": [{"seasons": 11}]}),
    )

    assert report["verified"] is True


def test_a_derived_count_is_reported_not_hidden():
    """Three title rows is correct reasoning, but no tool returned a 3. We say so."""
    report = check(
        "Ltrain6590 won 3 titles, in 2020, 2022 and 2025.",
        call([{"season": 2020}, {"season": 2022}, {"season": 2025}]),
    )

    assert report["grounded"] == ["2020", "2022", "2025"]
    assert report["ungrounded"] == ["3"]


def test_an_answer_with_no_numbers_is_verified():
    report = check("I do not have weather data.", [])

    assert report == {"grounded": [], "ungrounded": [], "verified": True}


def test_booleans_are_not_numbers():
    report = check("There is 1 result.", call([{"worst": True}]))

    assert report["ungrounded"] == ["1"]


def test_a_year_from_the_question_is_not_a_claim():
    """get_luck groups the season away, so 2025 never appears in a row."""
    report = check(
        "The unluckiest manager in 2025 was espn36042344.",
        [{"tool": "get_luck", "args": {"season": 2025}, "result": [{"luck": -3.39}]}],
        question="Who was the unluckiest manager in 2025?",
    )

    assert report["verified"] is True


def test_a_year_the_model_introduced_is_still_flagged():
    report = check(
        "The unluckiest manager in 2019 was espn36042344.",
        [{"tool": "get_luck", "args": {"season": 2025}, "result": [{"luck": -3.39}]}],
        question="Who was the unluckiest manager in 2025?",
    )

    assert report["ungrounded"] == ["2019"]


def test_a_refusal_may_repeat_the_question():
    report = check(
        "I have no weather data for the 2023 final.",
        [],
        question="What was the weather like during the 2023 championship game?",
    )

    assert report["verified"] is True
