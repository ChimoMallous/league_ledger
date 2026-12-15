import json

import psycopg

from league_ledger.ai.gemini import generate, model_name
from league_ledger.ai.grounding import check
from league_ledger.ai.tools import DECLARATIONS, UnknownTool, call

MAX_TOOL_CALLS = 5

INSTRUCTION = """You answer questions about a fantasy football league.

You have no access to the database. The only facts available to you are the ones tool
results contain. Rules:

- Every number in your answer must appear in a tool result. Never estimate, round
  beyond what you were given, or infer a figure you were not handed.
- If the tools cannot answer the question, say so plainly and name what is missing. A
  refusal is a correct answer. Do not substitute a question you can answer.
- Answer in two or three sentences. No preamble, no restating the question.
"""


class TooManyToolCalls(Exception):
    pass


class NoAnswer(Exception):
    pass


def _jsonable(value):
    """Tool results carry timestamps, which the request body cannot hold as-is."""
    return json.loads(json.dumps(value, default=str))


def ask(
    conn: psycopg.Connection,
    league_id: int,
    question: str,
    max_tool_calls: int = MAX_TOOL_CALLS,
) -> dict:
    """Answer a question using only the query tools, and report which ones were used."""
    contents: list[dict] = [{"role": "user", "parts": [{"text": question}]}]
    used: list[dict] = []

    while True:
        reply = generate(contents, DECLARATIONS, INSTRUCTION)
        candidates = reply.get("candidates") or []
        if not candidates:
            raise NoAnswer("Gemini returned no candidate")
        parts = candidates[0].get("content", {}).get("parts") or []

        wanted = [part["functionCall"] for part in parts if "functionCall" in part]
        if not wanted:
            text = "".join(part["text"] for part in parts if "text" in part).strip()
            if not text:
                raise NoAnswer("Gemini returned neither an answer nor a tool call")
            return {
                "question": question,
                "answer": text,
                "tool_calls": used,
                "model": model_name(),
                "grounding": check(text, used, question),
            }

        if len(used) + len(wanted) > max_tool_calls:
            raise TooManyToolCalls(
                f"Question needed more than {max_tool_calls} tool calls"
            )

        contents.append({"role": "model", "parts": parts})
        results = []
        for want in wanted:
            name, args = want["name"], want.get("args") or {}
            try:
                result = _jsonable(call(conn, league_id, name, args))
            except UnknownTool:
                payload = {"error": f"There is no tool named {name}."}
            except TypeError as exc:
                # The model passed an argument the query function does not take.
                payload = {"error": f"Bad arguments for {name}: {exc}"}
            else:
                used.append({"tool": name, "args": args, "result": result})
                payload = {"result": result}
            results.append({"functionResponse": {"name": name, "response": payload}})

        contents.append({"role": "user", "parts": results})
