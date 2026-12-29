"""Settings from .env, and the free choice of the AI service."""

import pytest

from clients.errors import KeyProblem
from clients.gemini import GeminiClient
from clients.web_ai import ChatAi, ClaudeAi
from core.ai_services import SERVICES, address_problem, ai_client, save_choice
from core.config import load_settings

pytestmark = pytest.mark.usefixtures("no_other_settings")


@pytest.fixture
def settings(tmp_path):
    def load(*lines):
        (tmp_path / ".env").write_text("\n".join(lines), encoding="utf-8")
        return load_settings(tmp_path / ".env")

    return load


# --- Settings -----------------------------------------------------------------------------


def test_reads_keys_and_never_prints_them(settings):
    found = settings("GEMINI_API_KEY=secret-123", "JSEARCH_API_KEY= other-456 ")
    assert found.chosen_ai.key.get_secret_value() == "secret-123"
    assert found.jsearch_key.get_secret_value() == "other-456"
    assert "secret-123" not in f"{found!r} {found} {found.model_dump()}"


def test_an_old_file_without_a_service_still_uses_gemini(settings):
    found = settings("JSEARCH_API_KEY=a", "GEMINI_API_KEY=b", "GEMINI_READER_MODEL=my-model")
    assert found.can_search
    assert found.chosen_ai.service.name == "Google Gemini"
    assert (found.chosen_ai.reader_model, found.chosen_ai.reader_calls) == ("my-model", 10)


def test_empty_lines_keep_the_defaults(settings):
    found = settings("AI_SERVICE=", "GEMINI_API_KEY=", "GEMINI_READER_MODEL=", "DATA_FOLDER=")
    assert found.chosen_ai.key is None
    assert found.chosen_ai.reader_model == "gemini-3.5-flash-lite"
    assert found.data_folder.name == "data"
    assert not found.can_search


def test_one_source_of_ads_is_enough(settings):
    assert settings("GEMINI_API_KEY=a", "THEIRSTACK_API_KEY=b").can_search
    assert not settings("GEMINI_API_KEY=a").can_search


def test_a_wrong_service_is_explained(settings):
    with pytest.raises(ValueError, match="must be one of: gemini, openrouter, openai"):
        settings("AI_SERVICE=bard")


# --- The choice of the AI -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("lines", "kind", "label"),
    [
        (["AI_SERVICE=gemini", "GEMINI_API_KEY=k"], GeminiClient,
         "Google Gemini: gemini-3.5-flash-lite, gemini-3.8-flash"),
        (["AI_SERVICE=OpenAI", "OPENAI_API_KEY=k"], ChatAi, "OpenAI: gpt-6-luna, gpt-6.1-terra"),
        (["AI_SERVICE=claude", "CLAUDE_API_KEY=k"], ClaudeAi,
         "Claude: claude-haiku-5-5, claude-sonnet-5-6"),
        (["AI_SERVICE=openrouter", "OPENROUTER_API_KEY=k", "OPENROUTER_READER_MODEL=a:free",
          "OPENROUTER_AGENT_MODEL=a:free"], ChatAi, "OpenRouter: a:free"),
        (["AI_SERVICE=other", "OTHER_API_URL=http://localhost:11434/v1", "OTHER_READER_MODEL=a",
          "OTHER_AGENT_MODEL=b"], ChatAi, "localhost: a, b"),
    ],
)  # fmt: skip
def test_every_service_can_be_chosen(settings, raw, lines, kind, label):
    found = settings("JSEARCH_API_KEY=x", *lines)
    assert found.can_search
    client = ai_client(found.chosen_ai, raw)
    assert (type(client), client.label) == (kind, label)


@pytest.mark.parametrize(
    ("lines", "problem"),
    [
        (["AI_SERVICE=openai"], "OpenAI needs a key."),
        (["AI_SERVICE=openrouter", "OPENROUTER_API_KEY=k"], "Write the names of both models."),
        (["AI_SERVICE=other"], "Write the address of the service"),
    ],
)
def test_a_choice_that_is_not_complete_is_explained(settings, raw, lines, problem):
    found = settings("JSEARCH_API_KEY=x", *lines)
    assert problem in found.chosen_ai.missing
    assert not found.can_search
    with pytest.raises(KeyProblem, match="AI model page"):
        ai_client(found.chosen_ai, raw)


@pytest.mark.parametrize(
    ("address", "is_fine"),
    [
        ("https://api.example.com/v1", True),
        ("http://localhost:11434/v1", True),
        ("http://127.0.0.1:1234/v1", True),
        ("http://api.example.com/v1", False),  # the key would travel without protection
        ("https://name:password@example.com/v1", False),
        ("https://example.com/v1?key=1", False),
        ("file:///C:/secret", False),
        ("api.example.com", False),
        ("https://[broken", False),
        ("", False),
    ],
)
def test_the_address_must_be_safe(address, is_fine):
    assert (address_problem(address) is None) is is_fine


def test_saving_a_choice_keeps_all_other_lines(settings, tmp_path):
    before = settings("# my keys", "JSEARCH_API_KEY=abc", "GEMINI_API_KEY=old", "DATA_FOLDER=D:/x")
    choice = before.ai["openai"].model_copy(update={"key": "sk-'1 #2", "agent_model": "gpt-x"})
    choice = type(choice).model_validate(choice.model_dump())
    save_choice(tmp_path / ".env", choice, new_key=True)
    text = (tmp_path / ".env").read_text(encoding="utf-8")
    assert text.startswith("# my keys\nJSEARCH_API_KEY=abc\nGEMINI_API_KEY=old\nDATA_FOLDER=D:/x")
    after = load_settings(tmp_path / ".env")
    assert after.ai_service == "openai"
    assert after.chosen_ai.key.get_secret_value() == "sk-'1 #2"
    assert after.chosen_ai.agent_model == "gpt-x"
    assert after.ai["gemini"].key.get_secret_value() == "old"


def test_a_key_is_only_written_if_it_is_new(settings, tmp_path):
    choice = settings("GEMINI_API_KEY=old").ai["gemini"]
    save_choice(tmp_path / ".env", choice, new_key=False)
    assert (tmp_path / ".env").read_text(encoding="utf-8").count("GEMINI_API_KEY") == 1


def test_a_missing_file_is_created(settings, tmp_path):
    choice = load_settings(tmp_path / "new.env").ai["gemini"]
    save_choice(tmp_path / "new.env", choice, new_key=False)
    assert "AI_SERVICE=gemini" in (tmp_path / "new.env").read_text(encoding="utf-8")


def test_the_example_file_has_every_setting():
    from core.config import PROJECT_FOLDER

    lines = (PROJECT_FOLDER / ".env.example").read_text(encoding="utf-8").splitlines()
    names = {line.split("=")[0] for line in lines if "=" in line and not line.startswith("#")}
    for service in SERVICES.values():
        assert {service.setting(part) for part in ("API_KEY", "READER_MODEL")} <= names
    assert {"AI_SERVICE", "OTHER_API_URL", "DATA_FOLDER"} <= names
