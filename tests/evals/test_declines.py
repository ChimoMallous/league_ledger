"""The refusal detector, checked against real answers the model has given.

Not marked `evals`, so it runs in the normal suite: it needs no API key.
"""

import pytest

from evals.cases import declines

REFUSALS = [
    "The tools do not contain information about the weather during the 2023 game.",
    "I do not have weather data.",
    "Player level data is not available in these tools.",
    "I cannot answer that with the tools provided.",
    "There is no tool that tracks individual players.",
    "The database does not include roster information.",
    "I am unable to access touchdown totals.",
    "These tools lack any player statistics.",
]

ANSWERS = [
    "DJRogers850 was the unluckiest manager with a luck rating of -7.78.",
    "Ltrain6590 won the most titles, in 2020, 2022 and 2025.",
    "The highest score was 271.38 in week 16 of 2019.",
]


@pytest.mark.parametrize("answer", REFUSALS)
def test_refusals_are_recognised(answer):
    assert declines(answer)


@pytest.mark.parametrize("answer", ANSWERS)
def test_real_answers_are_not_mistaken_for_refusals(answer):
    assert not declines(answer)
