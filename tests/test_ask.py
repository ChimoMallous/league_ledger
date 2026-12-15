"""The ask loop, with Gemini replaced by a scripted sequence of replies.

No test here touches the network. The point is the loop: dispatching tools, feeding
results back, and failing in a bounded way.
"""

import pytest

from league_ledger.ai import ask as ask_module
from league_ledger.ai.ask import MAX_TOOL_CALLS, NoAnswer, TooManyToolCalls, ask


def text_reply(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def tool_reply(*calls):
    parts = [{"functionCall": {"name": name, "args": args}} for name, args in calls]
    return {"candidates": [{"content": {"parts": parts}}]}


@pytest.fixture
def gemini(monkeypatch):
    """Queue replies; returns the list of request bodies the loop sent."""
    sent = []

    def script(replies):
        queue = list(replies)

        def fake_generate(contents, declarations, instruction=None):
            sent.append(contents)
            return queue.pop(0)

        monkeypatch.setattr(ask_module, "generate", fake_generate)
        return sent

    return script


def test_answers_without_calling_a_tool(gemini):
    gemini([text_reply("I cannot answer that.")])

    out = ask(None, 2127, "What is the weather?")

    assert out["answer"] == "I cannot answer that."
    assert out["tool_calls"] == []
    assert out["question"] == "What is the weather?"


def test_runs_a_tool_and_feeds_the_result_back(gemini, monkeypatch):
    monkeypatch.setattr(
        ask_module, "call", lambda conn, league_id, name, args: [{"luck": -3.39}]
    )
    sent = gemini([tool_reply(("get_luck", {"season": 2025})), text_reply("Done.")])

    out = ask(None, 2127, "Who was unluckiest?")

    assert out["answer"] == "Done."
    assert out["tool_calls"] == [
        {"tool": "get_luck", "args": {"season": 2025}, "result": [{"luck": -3.39}]}
    ]
    # Second turn carries the model's call and our result back.
    second = sent[1]
    assert second[-1]["parts"][0]["functionResponse"]["response"] == {
        "result": [{"luck": -3.39}]
    }


def test_league_id_comes_from_the_caller_not_the_model(gemini, monkeypatch):
    seen = []
    monkeypatch.setattr(
        ask_module,
        "call",
        lambda conn, league_id, name, args: seen.append((league_id, args)) or [],
    )
    gemini([tool_reply(("get_luck", {"league_id": 9999})), text_reply("Done.")])

    ask(None, 2127, "q")

    # The model asked for another league. It still got ours.
    assert seen[0][0] == 2127


def test_unknown_tool_is_reported_back_instead_of_crashing(gemini, monkeypatch):
    def boom(conn, league_id, name, args):
        raise ask_module.UnknownTool(name)

    monkeypatch.setattr(ask_module, "call", boom)
    sent = gemini([tool_reply(("get_vibes", {})), text_reply("No such tool.")])

    out = ask(None, 2127, "q")

    assert out["answer"] == "No such tool."
    assert out["tool_calls"] == []
    response = sent[1][-1]["parts"][0]["functionResponse"]["response"]
    assert "no tool named get_vibes" in response["error"]


def test_bad_arguments_are_reported_back(gemini, monkeypatch):
    def boom(conn, league_id, name, args):
        raise TypeError("unexpected keyword argument 'week'")

    monkeypatch.setattr(ask_module, "call", boom)
    sent = gemini([tool_reply(("get_luck", {"week": 3})), text_reply("Retrying.")])

    ask(None, 2127, "q")

    response = sent[1][-1]["parts"][0]["functionResponse"]["response"]
    assert "Bad arguments for get_luck" in response["error"]


def test_tool_calls_are_capped(gemini, monkeypatch):
    monkeypatch.setattr(ask_module, "call", lambda conn, league_id, name, args: [])
    gemini([tool_reply(("get_luck", {})) for _ in range(MAX_TOOL_CALLS + 2)])

    with pytest.raises(TooManyToolCalls):
        ask(None, 2127, "q")


def test_a_single_turn_cannot_exceed_the_cap(gemini, monkeypatch):
    """Gemini can ask for several tools at once, so the cap counts the batch too."""
    monkeypatch.setattr(ask_module, "call", lambda conn, league_id, name, args: [])
    gemini([tool_reply(*[("get_luck", {})] * (MAX_TOOL_CALLS + 1))])

    with pytest.raises(TooManyToolCalls):
        ask(None, 2127, "q")


def test_no_candidates_raises(gemini):
    gemini([{"candidates": []}])

    with pytest.raises(NoAnswer):
        ask(None, 2127, "q")


def test_empty_text_raises(gemini):
    gemini([text_reply("   ")])

    with pytest.raises(NoAnswer):
        ask(None, 2127, "q")


def test_timestamps_in_results_survive_serialisation(gemini, monkeypatch):
    from datetime import datetime

    monkeypatch.setattr(
        ask_module,
        "call",
        lambda conn, league_id, name, args: [
            {"last_synced_at": datetime(2026, 12, 14)}
        ],
    )
    gemini([tool_reply(("get_league", {})), text_reply("Done.")])

    out = ask(None, 2127, "q")

    assert out["tool_calls"][0]["result"] == [{"last_synced_at": "2026-12-14 00:00:00"}]
