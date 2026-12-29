"""The first script that the user runs. The internet is replaced by prepared answers."""

import pytest
import requests

import check_apis
from clients.theirstack import BALANCE_URL, SEARCH_URL
from core.config import load_settings
from core.model_test import TestResult
from tests.helpers import FakeResponse

SERVICES = ("JSEARCH", "THEIRSTACK", "GEMINI")
KEYS = [f"{name}_API_KEY=secret-{name}" for name in SERVICES]
FULL_TEXT = "You write test cases. " * 20


@pytest.fixture
def check(monkeypatch, tmp_path, capsys):
    """Runs the script. Gives the exit code, the lines on the screen and all requests."""

    def run(keys=KEYS, text=FULL_TEXT, status=200, found=15):
        requests_sent = []
        ad = {"title": "QA Engineer", "company": "Nile Apps"}
        jsearch_ad = {**ad, "job_id": "a1", "job_apply_link": "https://example.test/a1"}
        answers = {
            BALANCE_URL: {"credits_left": 349},
            SEARCH_URL: {"data": [{**ad, "id": 1, "description": text}]},
        }

        def request(self, method, url, **details):
            requests_sent.append(url)
            body = answers.get(url, {"data": {"jobs": [jsearch_ad], "cursor": None}})
            wrong = {"message": f"Wrong key: {details['headers']}"}
            return FakeResponse(status, body if status == 200 else wrong)

        monkeypatch.setattr(requests.Session, "request", request)
        result = TestResult(found, 15, ["SQL: not found"] * (15 - found), True)
        monkeypatch.setattr(check_apis, "check_models", lambda ai: result)
        for name in SERVICES:
            monkeypatch.delenv(f"{name}_API_KEY", raising=False)
        env = tmp_path / ".env"
        env.write_text("\n".join([*keys, f"DATA_FOLDER={tmp_path}"]), encoding="utf-8")
        settings = load_settings(env)
        monkeypatch.setattr(check_apis, "load_settings", lambda: settings)
        code = check_apis.main()
        return code, capsys.readouterr().out.splitlines(), requests_sent

    return run


def test_all_services_work_and_a_second_check_is_free(check):
    code, lines, _ = check()
    assert (code, [line.split(":")[0].split() for line in lines]) == (
        0,
        [["OK", "JSearch"], ["OK", "TheirStack"], ["OK", "Google", "Gemini"]],
    )
    assert "Credits left: 349." in lines[1]
    code, lines, requests_sent = check()
    assert (code, set(requests_sent)) == (0, {BALANCE_URL})
    assert "saved answer" in lines[0]


def test_a_cut_ad_text_is_a_problem(check):
    code, lines, _ = check(text="You write test cases and…")
    assert code == 1
    assert lines[1].startswith("PROBLEM  TheirStack: The ad text has only 25 characters")


def test_missing_keys_are_explained(check):
    code, lines, requests_sent = check(keys=[])
    assert (code, requests_sent) == (1, [])
    assert all(line.startswith("MISSING") for line in lines)
    assert "put it in .env as JSEARCH_API_KEY." in lines[0]
    assert "put it in .env as THEIRSTACK_API_KEY." in lines[1]
    assert "Google Gemini needs a key." in lines[2] and "aistudio.google.com" in lines[2]


def test_the_chosen_ai_service_is_checked(check):
    code, lines, _ = check(keys=[*KEYS, "AI_SERVICE=claude"])
    assert (code, lines[2][:15]) == (1, "MISSING  Claude")
    code, lines, _ = check(keys=[*KEYS, "AI_SERVICE=claude", "CLAUDE_API_KEY=secret"])
    assert (code, lines[2][:15]) == (0, "OK       Claude")


def test_a_weak_model_is_a_problem(check):
    code, lines, _ = check(found=3)
    assert code == 1
    assert "PROBLEM  Google Gemini: 3 of 15 skills are right." in lines[2]


def test_a_wrong_key_is_a_problem_and_is_never_shown(check):
    code, lines, _ = check(status=401)
    assert code == 1
    assert [line.split()[0] for line in lines] == ["PROBLEM", "PROBLEM", "OK"]
    assert "secret" not in " ".join(lines)
