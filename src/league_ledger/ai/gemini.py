import os

import httpx

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.5-flash-lite"


class GeminiError(Exception):
    pass


def model_name() -> str:
    return os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)


def generate(
    contents: list[dict], declarations: list[dict], instruction: str | None = None
) -> dict:
    """One turn of the conversation. Errors map to GeminiError so callers see one type."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise GeminiError("GEMINI_API_KEY is not set")

    body: dict = {
        "contents": contents,
        "tools": [{"function_declarations": declarations}],
    }
    if instruction:
        body["systemInstruction"] = {"parts": [{"text": instruction}]}

    try:
        response = httpx.post(
            f"{BASE_URL}/{model_name()}:generateContent",
            headers={"x-goog-api-key": key},
            json=body,
            timeout=60,
        )
    except httpx.HTTPError as exc:
        raise GeminiError("Could not reach Gemini") from exc

    if response.status_code == 429:
        raise GeminiError("Gemini rate limit reached, try again shortly")
    if not response.is_success:
        raise GeminiError(f"Gemini returned {response.status_code}")

    try:
        return response.json()
    except ValueError as exc:
        raise GeminiError("Gemini returned invalid JSON") from exc
