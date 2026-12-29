"""The Gemini client. The connection is replaced by prepared answers."""

import json
import ssl
from datetime import UTC, datetime
from unittest.mock import patch

import httpx2
import pytest
from pydantic import BaseModel, SecretStr

from clients.ai import tool
from clients.errors import BadAnswer, KeyProblem, LimitReached
from clients.gemini import GeminiClient, next_daily_reset

KEY = SecretStr("my-secret-key")


@pytest.fixture(autouse=True, scope="module")
def one_certificate_store():
    """Every client loads all internet certificates (0.4 s). Fake connections don't need them."""
    context = ssl.create_default_context()
    with patch("ssl.create_default_context", return_value=context):
        yield


class Skill(BaseModel):
    name: str


def text_answer(text):
    step = {"type": "model_output", "content": [{"type": "text", "text": text}]}
    return httpx2.Response(200, json={"id": "1", "status": "completed", "steps": [step]})


def limit_answer(message, **headers):
    body = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": message}}
    return httpx2.Response(429, json=body, headers=headers)


def gemini(raw, *responses, waits=None):
    """A real GeminiClient whose connection is replaced by prepared answers."""
    prepared, requests_sent = list(responses), []

    def answer(request):
        requests_sent.append(json.loads(request.content))
        return prepared.pop(0)

    client = GeminiClient(
        KEY,
        raw,
        reader_model="reader",
        agent_model="agent",
        reader_calls_per_minute=60_000,
        agent_calls_per_minute=60_000,
        sleep=(waits if waits is not None else []).append,
        transport=httpx2.MockTransport(answer),
    )
    return client, requests_sent


def test_gemini_returns_a_pydantic_object_and_stores_nothing_at_google(raw):
    client, sent = gemini(raw, text_answer('{"name": "SQL"}'))
    assert client.read("Find the skill.", Skill, step="test") == Skill(name="SQL")
    assert sent[0]["store"] is False
    assert sent[0]["model"] == "reader"
    assert sent[0]["response_format"]["schema"]["properties"]["name"]["type"] == "string"


def test_gemini_asks_again_once_after_a_broken_answer(raw):
    client, sent = gemini(raw, text_answer("sorry"), text_answer('{"name": "SQL"}'))
    assert client.read("x", Skill, step="test").name == "SQL"
    client, sent = gemini(raw, text_answer("sorry"), text_answer("still broken"))
    with pytest.raises(BadAnswer):
        client.read("x", Skill, step="test")
    assert len(sent) == 2


def test_gemini_chooses_a_tool(raw):
    call_step = {"type": "function_call", "id": "1", "name": "finish", "arguments": {"a": 1}}
    body = {"id": "1", "status": "requires_action", "steps": [{"type": "thought"}, call_step]}
    client, sent = gemini(raw, httpx2.Response(200, json=body))
    choice = client.choose_tool("rules", "situation", [tool("finish", "Ends.", {}, [])])
    assert (choice.name, choice.arguments) == ("finish", {"a": 1})
    assert sent[0]["generation_config"]["tool_choice"] == "any"
    assert sent[0]["tools"][0]["type"] == "function"
    assert sent[0]["model"] == "agent"


def test_gemini_without_a_tool_call_gives_an_empty_choice(raw):
    client, _ = gemini(raw, text_answer("I am done."))
    assert client.choose_tool("rules", "situation", []).name == ""


def test_gemini_waits_for_the_minute_limit(raw):
    waits = []
    limit = limit_answer("Too many requests per minute", **{"retry-after": "12"})
    client, sent = gemini(raw, limit, text_answer('{"name": "SQL"}'), waits=waits)
    assert client.read("x", Skill, step="test").name == "SQL"
    assert 13.0 in waits
    assert len(sent) == 2


def test_gemini_stops_at_the_daily_limit_and_says_when_to_continue(raw):
    limit = limit_answer("Quota exceeded: GenerateRequestsPerDayPerProjectPerModel-FreeTier")
    client, sent = gemini(raw, limit)
    with pytest.raises(LimitReached) as caught:
        client.read("x", Skill, step="test")
    assert len(sent) == 1
    assert caught.value.resets_at > datetime.now(UTC)


def test_gemini_key_problem_does_not_show_the_key(raw):
    body = {"error": {"code": 400, "message": "API key not valid: my-secret-key"}}
    client, _ = gemini(raw, httpx2.Response(400, json=body))
    with pytest.raises(KeyProblem) as caught:
        client.read("x", Skill, step="test")
    assert "my-secret-key" not in str(caught.value)


def test_gemini_keeps_calls_apart(raw):
    waits = []
    client, _ = gemini(raw, *[text_answer('{"name": "a"}')] * 2, waits=waits)
    client._turns.pause["reader"] = 6.0
    client.read("x", Skill, step="test")
    client.read("x", Skill, step="test")
    assert len(waits) == 1 and 5 < waits[0] <= 6


def test_daily_reset_is_midnight_in_california():
    now = datetime(2026, 12, 28, 14, 0, tzinfo=UTC)
    assert next_daily_reset(now) == datetime(2026, 12, 29, 8, 0, tzinfo=UTC)
