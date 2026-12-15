import pytest

from league_ledger.services import sync


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, True), ("1", True), ("", True), ("yes", True), ("0", False)],
)
def test_scrubbing_is_on_unless_explicitly_disabled(monkeypatch, value, expected):
    """Anything other than "0" scrubs, so a typo fails safe rather than leaking names."""
    monkeypatch.delenv("SCRUB_TEAM_NAMES", raising=False)
    if value is not None:
        monkeypatch.setenv("SCRUB_TEAM_NAMES", value)

    assert sync.scrubbing() is expected


@pytest.mark.parametrize(
    ("disabled", "expected"), [(False, "Team 7"), (True, "Real Name")]
)
def test_save_season_scrubs_only_when_enabled(monkeypatch, disabled, expected):
    payload = {"teams": [{"id": 7, "name": "Real Name", "abbrev": "RN"}]}
    monkeypatch.setattr(sync, "scrubbing", lambda: not disabled)
    for name in ("save_raw_payload", "save_members", "save_teams", "save_matchups"):
        monkeypatch.setattr(sync, name, lambda *args, **kwargs: None)
    for name in ("parse_members", "parse_teams", "parse_matchups"):
        monkeypatch.setattr(sync, name, lambda payload: [])

    sync.save_season(None, 2127, 2025, payload)

    assert payload["teams"][0]["name"] == expected
