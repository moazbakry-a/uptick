"""The free choice of the AI service and model."""

import pytest

from app import main
from core.config import load_settings
from core.model_test import TestResult
from tests.web.test_progress import WaitingAi

SECRET = "an-invented-secret"
OPENAI = {"service": "openai", "key": SECRET, "reader_model": "small", "agent_model": "big"}


def test_a_key_never_goes_back_to_the_page(real, tmp_path):
    site = real()
    answer = site.client.post("/api/ai", json=OPENAI, headers={"X-Uptick": "1"})
    assert answer.status_code == 200
    for text in (answer.text, site.client.get("/api/ai").text, site.client.get("/").text):
        assert SECRET not in text and "invented" not in text
    page = answer.json()
    assert page["chosen"] == "openai"
    assert {s["id"]: s["has_key"] for s in page["services"]} == {
        "gemini": True, "openrouter": False, "openai": True, "claude": False, "other": False,
    }  # fmt: skip


def test_the_choice_is_saved_and_used_without_a_restart(real, tmp_path):
    site = real()
    before = site.data.app
    site.post("/api/ai", OPENAI)
    chosen = load_settings(tmp_path / ".env").chosen_ai
    assert chosen.service.id == "openai" and chosen.key.get_secret_value() == SECRET
    assert (chosen.reader_model, chosen.agent_model) == ("small", "big")
    assert site.data.app is not before, "the next report uses the new model"
    assert site.get("start")["ai"] == "OpenAI"

    site.post("/api/ai", {**OPENAI, "key": "", "agent_model": "bigger"})
    chosen = load_settings(tmp_path / ".env").chosen_ai
    assert chosen.key.get_secret_value() == SECRET, "an empty field keeps the key"
    assert chosen.agent_model == "bigger"


@pytest.mark.parametrize(
    "changes", [{"key": ""}, {"reader_model": " "}, {"service": "other", "address": ""}]
)
def test_an_incomplete_choice_is_not_saved(real, tmp_path, changes):
    site = real()
    before = (tmp_path / ".env").read_bytes()
    assert site.post("/api/ai", {**OPENAI, **changes}, status=422)["error"]
    assert (tmp_path / ".env").read_bytes() == before


def test_the_test_does_not_save_anything(real, tmp_path, monkeypatch):
    tried = []

    def try_ai(choice, settings):
        tried.append(choice)
        return TestResult(found=15, total=15, problems=[], can_choose=True)

    monkeypatch.setattr(main, "try_ai", try_ai)
    site = real()
    before = (tmp_path / ".env").read_bytes()
    answer = site.post("/api/ai/test", OPENAI)
    assert answer["is_good"] and answer["text"].startswith("15 of 15 skills are right.")
    assert tried[0].service.id == "openai" and tried[0].key.get_secret_value() == SECRET
    assert (tmp_path / ".env").read_bytes() == before


def test_a_saved_key_is_never_sent_to_a_new_address(real, monkeypatch):
    tried = []
    result = TestResult(found=0, total=15, problems=[], can_choose=False)
    monkeypatch.setattr(main, "try_ai", lambda choice, _: tried.append(choice) or result)
    site = real()
    other = {**OPENAI, "service": "other", "address": "https://one.example/v1"}
    site.post("/api/ai", other)
    site.post("/api/ai/test", {**other, "key": ""})
    assert tried[0].key.get_secret_value() == SECRET
    site.client.post(
        "/api/ai/test",
        json={**other, "key": "", "address": "https://two.example/v1"},
        headers={"X-Uptick": "1"},
    )
    assert all(choice.key is None for choice in tried[1:])


def test_the_model_can_not_change_while_a_report_is_made(real, tmp_path):
    ai = WaitingAi()
    site = real(ai)
    site.start_report(site.check_cv())
    assert ai.is_reading.wait(timeout=20)
    assert "is being made" in site.post("/api/ai", OPENAI, status=409)["error"]
    assert load_settings(tmp_path / ".env").ai_service == "gemini"
    ai.may_go_on.set()
    site.wait()
    assert site.post("/api/ai", OPENAI)["chosen"] == "openai"
