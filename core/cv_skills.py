"""AI step: skills, jobs and degrees in the CV. Code checks every quote."""

from datetime import date
from typing import Literal

from pydantic import BaseModel

from core.cv_dates import months_between
from core.cv_reader import CvDocument, CvProblem
from core.level_rules import level_of_years
from core.models import Kind, Level
from core.prompts import load_prompt
from core.quote_check import quote_is_in_text
from core.skill_level import level_step
from core.text_tools import hide_contacts
from core.years import find_years

BORDER = 0.5  # years. Close to the border between two levels, a hint would only confuse.


class CvSkill(BaseModel):
    name: str
    type: Kind
    quote: str
    level_words: str
    years: float | None
    proof: str

    @property
    def step(self) -> int | None:
        """1 basic, 2 good, 3 strong, or None if the CV states no clear level."""
        return level_step(self.level_words, self.years, spoken=self.type == "spoken_language")


class CvJob(BaseModel):
    name: str
    dates: str
    is_target_job: bool


class CvDegree(BaseModel):
    name: str
    dates: str


class CvAnswer(BaseModel):
    """The form that the AI fills in."""

    document: Literal["cv", "job_ad", "other"]
    language: str
    skills: list[CvSkill]
    jobs: list[CvJob]
    degrees: list[CvDegree]


class CvFacts(BaseModel):
    """The checked facts. Skills without a real quote are gone."""

    skills: list[CvSkill]
    jobs: list[CvJob]
    degrees: list[CvDegree]
    dropped: int = 0  # how many skills had no valid quote


def read_cv_facts(ask, cv: CvDocument, target_job: str) -> CvFacts:
    """Reads the CV with AI. The text has no name, email, phone or links any more."""
    text = hide_contacts(cv.text)
    prompt = load_prompt("cv_skills")
    answer = ask(prompt, CvAnswer, target_job=target_job, cv=text)
    if answer.document == "job_ad":
        raise CvProblem("This file is a job ad, not a CV. Please upload your own CV.")
    if answer.document == "other":
        raise CvProblem("This file does not look like a CV. Please upload your CV.")
    if answer.language.strip().lower() != "english":
        raise CvProblem(f"This CV is in {answer.language}. The app can read only English CVs.")
    return check_facts(answer, text)


def check_facts(answer: CvAnswer, text: str) -> CvFacts:
    """Keeps only what is really in the CV."""
    skills = []
    for skill in answer.skills:
        if not quote_is_in_text(skill.quote, text):
            continue
        # The level must be in the same sentence, so the report can show it.
        real_level = quote_is_in_text(skill.level_words, skill.quote)
        real_years = skill.years in find_years(skill.quote)
        real_proof = quote_is_in_text(skill.proof, text)
        checked = {
            "level_words": skill.level_words if real_level else "",
            "years": skill.years if real_years else None,
            "proof": skill.proof if real_proof else "",
        }
        skills.append(skill.model_copy(update=checked))
    return CvFacts(
        skills=skills,
        jobs=[_without_wrong_dates(job, text) for job in answer.jobs],
        degrees=[_without_wrong_dates(degree, text) for degree in answer.degrees],
        dropped=len(answer.skills) - len(skills),
    )


def _without_wrong_dates[Entry: (CvJob, CvDegree)](entry: Entry, text: str) -> Entry:
    real = quote_is_in_text(entry.dates, text)
    return entry if real else entry.model_copy(update={"dates": ""})


def years_in_target_job(facts: CvFacts, today: date) -> float:
    """Months in the target job. Two jobs at the same time count once."""
    months: set[int] = set()
    for job in facts.jobs:
        if job.is_target_job:
            months |= months_between(job.dates, today)
    return len(months) / 12


def level_hint(facts: CvFacts, chosen: Level, today: date) -> str | None:
    """A hint if the CV clearly shows another level. The choice of the user never changes."""
    years = years_in_target_job(facts, today)
    level = level_of_years(years)
    if chosen in (level, level_of_years(years + BORDER), level_of_years(max(0, years - BORDER))):
        return None
    if years == 0:
        found = "no dated experience in this job"
    else:
        found = f"about {years:.1f} years in this job"
    return (
        f"Your CV shows {found}, which is usually {level.label} level. "
        f"You chose {chosen.label}. The app keeps your choice."
    )
