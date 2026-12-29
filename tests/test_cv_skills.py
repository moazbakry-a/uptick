"""AI step for the CV, with a saved sample answer instead of a real call."""

from datetime import date
from pathlib import Path

import pytest

from core.cv_reader import CvProblem, read_cv
from core.cv_skills import CvAnswer, CvJob, level_hint, read_cv_facts, years_in_target_job
from core.models import Level

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 28)


class FakeAsk:
    """Returns the saved answer and remembers what the app wanted to send."""

    def __init__(self, **changes):
        content = (FIXTURES / "answers" / "cv_clean.json").read_text(encoding="utf-8")
        self.answer = CvAnswer.model_validate_json(content).model_copy(update=changes)

    def __call__(self, prompt, answer_type, **values):
        self.sent = prompt.fill(**values)
        return self.answer


@pytest.fixture
def cv():
    return read_cv("clean.pdf", (FIXTURES / "cvs" / "clean.pdf").read_bytes())


@pytest.fixture
def facts(cv):
    return read_cv_facts(FakeAsk(), cv, "QA Engineer")


def skill(facts, name):
    return next(skill for skill in facts.skills if skill.name == name)


def test_name_and_contacts_never_go_to_the_ai(cv):
    ask = FakeAsk()
    read_cv_facts(ask, cv, "QA Engineer")
    assert "QA Engineer" in ask.sent
    assert "Report bugs in Jira" in ask.sent
    for private in ("Mariam", "Samir", "example.com", "555"):
        assert private not in ask.sent


def test_a_skill_without_a_real_quote_is_dropped(facts):
    assert "Selenium" not in [skill.name for skill in facts.skills]
    assert facts.dropped == 1


def test_invented_levels_years_and_proofs_are_removed(facts):
    postman = skill(facts, "Postman")
    assert (postman.level_words, postman.years, postman.proof) == ("", None, "")
    assert postman.step is None


def test_real_levels_stay(facts):
    assert skill(facts, "Python").step == 1
    assert skill(facts, "English").step == 2
    assert skill(facts, "Jira").proof.startswith("Report bugs")


def test_years_are_kept_if_the_quote_contains_them(cv):
    cv.text = cv.text.replace("Basic Python and basic SQL", "Python, 3 years, built a framework")
    ask = FakeAsk()
    python = ask.answer.skills[3]
    python.quote, python.level_words, python.years = "Python, 3 years, built a framework", "", 3
    assert skill(read_cv_facts(ask, cv, "QA Engineer"), "Python").step == 3


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"document": "job_ad"}, "job ad"),
        ({"document": "other"}, "does not look like a CV"),
        ({"language": "Dutch"}, "Dutch"),
    ],
)
def test_the_ai_can_also_stop_a_wrong_file(cv, changes, message):
    with pytest.raises(CvProblem, match=message):
        read_cv_facts(FakeAsk(**changes), cv, "QA Engineer")


def test_only_the_target_job_counts_for_the_level(facts):
    assert round(years_in_target_job(facts, TODAY), 1) == 1.9
    assert level_hint(facts, Level.ENTRY, TODAY) is None


def test_hint_for_another_level_keeps_the_choice(facts):
    hint = level_hint(facts, Level.SENIOR, TODAY)
    assert "1.9 years" in hint
    assert "Entry level" in hint
    assert "keeps your choice" in hint


def test_no_hint_close_to_a_border(facts):
    facts.jobs = [CvJob(name="Tester", dates="Mar 2024 - Present", is_target_job=True)]
    assert round(years_in_target_job(facts, TODAY), 2) == 2.75
    assert level_hint(facts, Level.ENTRY, TODAY) is None
    assert level_hint(facts, Level.MID, TODAY) is None
