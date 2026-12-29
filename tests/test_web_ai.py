"""The AI services with normal web requests. The connection is replaced by prepared answers."""

import json

import pytest
import requests
from pydantic import BaseModel, SecretStr

from clients.ai import tool
from clients.errors import BadAnswer, KeyProblem, LimitReached, ServiceError
from clients.web_ai import ChatAi, ClaudeAi, closed_form, only_json
from core.ad_reader import AdsAnswer
from core.cv_skills import CvAnswer
from core.roadmap_maker import RoadmapAnswer
from core.skill_names import NamesAnswer
from core.titles import TitleAnswer
from tests.helpers import FakeResponse, FakeSession

KEY = "my-secret-key"
FINISH = tool("finish", "Ends.", {"a": {"type": "integer"}}, ["a"])
BROKEN = "Sorry, I can't."


class Skill(BaseModel):
    name: str
    title: str = ""


GOOD = '{"name": "SQL", "title": ""}'


def chat(text="", call=None):
    message = {"role": "assistant", "content": text or None}
    if call:
        message["tool_calls"] = [{"type": "function", "function": call}]
    return FakeResponse(200, {"choices": [{"message": message}]})


def claude(text="", call=None):
    parts = [{"type": "thinking", "thinking": ""}, {"type": "text", "text": text}]
    if call:
        parts.append({"type": "tool_use", "id": "1", **call})
    return FakeResponse(200, {"content": parts, "stop_reason": "end_turn"})


def refused(code, message, **more):
    return FakeResponse(code, {"error": {"message": message, **more}})


def client(raw, *responses, kind=ChatAi, key=KEY, waits=None):
    session = FakeSession(*responses)
    ai = kind(
        SecretStr(key) if key else None, raw, service="Test AI", address="https://ai.test/v1/",
        reader_model="reader", agent_model="agent", reader_calls_per_minute=60_000,
        agent_calls_per_minute=60_000, sleep=(waits if waits is not None else []).append,
        session=session,
    )  # fmt: skip
    return ai, session.requests


BOTH = pytest.mark.parametrize(("kind", "answer"), [(ChatAi, chat), (ClaudeAi, claude)])


# --- Requests and answers -----------------------------------------------------------------


@BOTH
def test_an_answer_becomes_an_object(raw, kind, answer):
    ai, sent = client(raw, answer(GOOD), answer(GOOD), kind=kind)
    assert ai.read("Find the skill.", Skill, step="test") == Skill(name="SQL")
    ai.read("Find the skill.", Skill, step="test", strong=True)
    assert [one["json"]["model"] for one in sent] == ["reader", "agent"]
    assert sent[0]["json"]["messages"] == [{"role": "user", "content": "Find the skill."}]
    assert sent[0]["headers"]["Authorization"] == f"Bearer {KEY}"


def test_the_two_kinds_have_their_own_address_and_form(raw):
    ai, sent = client(raw, chat(GOOD))
    ai.read("x", Skill, step="test")
    assert sent[0]["url"] == "https://ai.test/v1/chat/completions"
    form = sent[0]["json"]["response_format"]
    assert form["type"] == "json_schema" and form["json_schema"]["strict"] is True
    assert form["json_schema"]["schema"] == closed_form(Skill)

    ai, sent = client(raw, claude(GOOD), kind=ClaudeAi)
    ai.read("x", Skill, step="test")
    assert sent[0]["url"] == "https://ai.test/v1/messages"
    assert sent[0]["headers"]["anthropic-version"] == "2026-10-21"
    assert sent[0]["json"]["max_tokens"] > 1000
    form = sent[0]["json"]["output_config"]["format"]
    assert form == {"type": "json_schema", "schema": closed_form(Skill)}


@BOTH
def test_the_second_try_explains_the_form(raw, kind, answer):
    ai, sent = client(raw, answer(BROKEN), answer(f"Here it is:\n```json\n{GOOD}\n```"), kind=kind)
    assert ai.read("Find the skill.", Skill, step="test").name == "SQL"
    assert "JSON schema" not in sent[0]["json"]["messages"][0]["content"]
    assert "JSON schema" in sent[1]["json"]["messages"][0]["content"]

    ai, sent = client(raw, answer(BROKEN), answer(BROKEN), kind=kind)
    with pytest.raises(BadAnswer):
        ai.read("x", Skill, step="test")
    assert len(sent) == 2


def test_a_model_without_the_setting_for_a_form_still_works(raw):
    """Many free models refuse "response_format". Then the form stands in the prompt."""
    answers = refused(400, "response_format is not supported"), chat(GOOD), chat(GOOD)
    ai, sent = client(raw, *answers)
    assert ai.read("x", Skill, step="test").name == "SQL"
    assert ai.read("x", Skill, step="test").name == "SQL"
    assert ["response_format" in one["json"] for one in sent] == [True, False, False]
    assert "JSON schema" in sent[2]["json"]["messages"][0]["content"]


@BOTH
def test_the_agent_chooses_a_tool(raw, kind, answer):
    arguments = '{"a": 1}' if kind is ChatAi else {"a": 1}
    name = "arguments" if kind is ChatAi else "input"
    ai, sent = client(raw, answer(call={"name": "finish", name: arguments}), kind=kind)
    choice = ai.choose_tool("rules", "situation", [FINISH])
    assert (choice.name, choice.arguments) == ("finish", {"a": 1})
    assert sent[0]["json"]["model"] == "agent"
    assert "rules" in json.dumps(sent[0]["json"])


def test_chat_forces_a_tool_and_asks_politely_if_this_is_refused(raw):
    call = {"name": "finish", "arguments": "{}"}
    answers = refused(404, "No endpoint supports tool_choice"), chat(call=call), chat(call=call)
    ai, sent = client(raw, *answers)
    assert ai.choose_tool("rules", "situation", [FINISH]).name == "finish"
    assert ai.choose_tool("rules", "situation", [FINISH]).name == "finish"
    assert [one["json"]["tool_choice"] for one in sent] == ["required", "auto", "auto"]
    assert "exactly one tool" in sent[1]["json"]["messages"][1]["content"]


def test_claude_is_never_forced_because_new_models_refuse_it(raw):
    ai, sent = client(raw, claude(call={"name": "finish", "input": {}}), kind=ClaudeAi)
    assert ai.choose_tool("rules", "situation", [FINISH]).name == "finish"
    body = sent[0]["json"]
    assert "tool_choice" not in body and "temperature" not in body
    assert "exactly one tool" in body["messages"][0]["content"]
    assert body["tools"][0]["input_schema"]["required"] == ["a"]


@BOTH
def test_no_tool_is_an_empty_choice(raw, kind, answer):
    ai, _ = client(raw, answer("I am done."), kind=kind)
    assert ai.choose_tool("rules", "situation", [FINISH]).name == ""


def test_broken_arguments_are_empty_arguments(raw):
    ai, _ = client(raw, chat(call={"name": "finish", "arguments": '{"a": '}))
    assert ai.choose_tool("rules", "situation", [FINISH]).arguments == {}


# --- Problems -----------------------------------------------------------------------------


@pytest.mark.parametrize("code", [401, 403])
def test_a_wrong_key_is_a_problem_and_is_never_shown(raw, code):
    ai, sent = client(raw, refused(code, f"Wrong key {KEY}"))
    with pytest.raises(KeyProblem) as caught:
        ai.read("x", Skill, step="test")
    assert KEY not in str(caught.value)
    assert len(sent) == 1


def test_the_key_is_removed_from_every_message(raw):
    ai, _ = client(raw, refused(422, f"Bad {KEY}"), refused(422, f"Bad {KEY}"))
    with pytest.raises(ServiceError) as caught:
        ai.read("x", Skill, step="test")
    assert KEY not in str(caught.value) and "***" in str(caught.value)


def test_a_minute_limit_is_a_short_break(raw):
    waits = []
    limit = FakeResponse(429, {"error": {"message": "Slow down"}}, {"Retry-After": "12"})
    ai, sent = client(raw, limit, chat(GOOD), waits=waits)
    assert ai.read("x", Skill, step="test").name == "SQL"
    assert 12.0 in waits and len(sent) == 2


@pytest.mark.parametrize(
    "response",
    [
        refused(429, "Rate limit exceeded: free-models-per-day"),
        refused(429, "You exceeded your quota", type="insufficient_quota"),
        refused(429, "Limit", details={"error_code": "enforced_spend_limit_reached"}),
        refused(402, "Insufficient credits"),
        FakeResponse(429, {"error": {"message": "Later"}}, {"Retry-After": "3600"}),
        FakeResponse(200, {"error": {"message": "Insufficient credits", "code": 402}}),
    ],
)
def test_a_daily_limit_or_no_money_stops_at_once(raw, response):
    """The report is saved then, and the user can continue later."""
    ai, sent = client(raw, response)
    with pytest.raises(LimitReached):
        ai.read("x", Skill, step="test")
    assert len(sent) == 1


def test_a_busy_server_or_a_lost_connection_is_tried_again(raw):
    busy = FakeResponse(529, {"error": {"message": "Overloaded"}})
    ai, sent = client(raw, busy, requests.ConnectionError(), chat(GOOD))
    assert ai.read("x", Skill, step="test").name == "SQL"
    ai, sent = client(raw, *[busy] * 9)
    with pytest.raises(ServiceError, match="does not answer"):
        ai.read("x", Skill, step="test")
    assert len(sent) == 4


def test_a_page_that_is_not_json_is_a_problem(raw):
    ai, _ = client(raw, *[FakeResponse(200, "<html>Welcome</html>")] * 9)
    with pytest.raises(ServiceError):
        ai.read("x", Skill, step="test")


def test_a_service_on_this_computer_needs_no_key(raw):
    ai, sent = client(raw, chat(GOOD), key=None)
    ai.read("x", Skill, step="test")
    assert "Authorization" not in sent[0]["headers"]


def test_every_answer_is_saved_without_the_key(raw):
    ai, _ = client(raw, chat(GOOD))
    ai.read("Find the skill.", Skill, step="test")
    (file,) = (raw.folder / "ai").glob("*.json")
    text = file.read_text(encoding="utf-8")
    assert "Find the skill." in text and "SQL" in text
    assert KEY not in text


def test_the_calls_are_kept_apart(raw):
    waits = []
    ai, _ = client(raw, chat(GOOD), chat(GOOD), waits=waits)
    ai._turns.pause["reader"] = 6.0
    ai.read("x", Skill, step="test")
    ai.read("x", Skill, step="test")
    assert len(waits) == 1 and 5 < waits[0] <= 6


# --- The form -----------------------------------------------------------------------------


@pytest.mark.parametrize("kind", [AdsAnswer, CvAnswer, TitleAnswer, NamesAnswer, RoadmapAnswer])
def test_every_form_follows_the_strict_rules(kind):
    """OpenAI and Claude refuse a form with open objects, optional fields or defaults."""

    def check(schema):
        if isinstance(schema, list):
            return [check(item) for item in schema]
        if not isinstance(schema, dict):
            return None
        if "properties" in schema:
            assert schema["additionalProperties"] is False
            assert schema["required"] == list(schema["properties"])
        assert "default" not in schema
        assert "$ref" not in schema or len(schema) == 1
        assert not {"oneOf", "not", "minimum", "maximum", "minItems", "maxItems"} & set(schema)
        return [check(value) for value in schema.values()]

    form = closed_form(kind)
    assert form["type"] == "object"
    check(form)


def test_a_field_with_the_name_title_stays():
    assert closed_form(Skill)["required"] == ["name", "title"]


@pytest.mark.parametrize(
    "text", [GOOD, f"```json\n{GOOD}\n```", f"<think>Maybe {{Java}}?</think>{GOOD}", f"OK: {GOOD}."]
)
def test_the_json_is_found_between_other_words(text):
    assert json.loads(only_json(text))["name"] == "SQL"
