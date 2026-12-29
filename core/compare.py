"""Code: compares the CV with the market.

The report never says that the user lacks a skill. It says "not found in your CV".
"""

import re
from enum import StrEnum

from pydantic import BaseModel

from core.counting import MarketSkill, Mention
from core.cv_skills import CvSkill
from core.models import Check
from core.quote_check import quote_is_in_text
from core.skill_names import skill_of
from core.text_tools import name_key, normalize

PROOF_TIP = "Add proof of your level"

# Skills with the name of a normal word. "I excel at ..." is not the skill Excel, so these names
# count only with a capital letter.
_NORMAL_WORDS = {
    "access", "excel", "express", "make", "notion", "outlook", "react", "rust", "slack", "spark",
    "spring", "swift", "teams", "unity", "word",
}  # fmt: skip


class Status(StrEnum):
    NOT_FOUND = "Not found"
    IMPROVE = "Needs improvement"
    FOUND = "Found"


class ComparedSkill(BaseModel):
    market: MarketSkill
    status: Status
    cv_quote: str = ""
    ad_quote: str = ""  # only for "needs improvement"
    ad_id: int | None = None
    tip: str = ""

    @property
    def name(self) -> str:
        return self.market.name


class CvText:
    """The CV as the comparison sees it: skills with one name, and the text for a second look."""

    def __init__(self, skills: list[CvSkill], text: str, names: dict[str, str]):
        self.text = text
        self.names = names
        self._by_skill: dict[str, CvSkill] = {}
        for skill in skills:
            key = name_key(skill_of(skill.name, names))
            known = self._by_skill.get(key)
            if known is None or (skill.step or 0, bool(skill.proof)) > (
                known.step or 0,
                bool(known.proof),
            ):
                self._by_skill[key] = skill

    def skill(self, name: str) -> CvSkill | None:
        return self._by_skill.get(name_key(name))

    def line_with(self, name: str) -> str:
        """A second look: the line of the CV that contains any name of this skill."""
        key = name_key(name)
        all_names = {
            name,
            *(other for other, skill in self.names.items() if name_key(skill) == key),
        }
        for line in self.text.splitlines():
            if any(_is_in_line(other, line) for other in sorted(all_names)):
                return " ".join(line.split()).strip(" •*-")
        return ""


def _is_in_line(name: str, line: str) -> bool:
    """Very short names ("Go", "R") say too little, so they are never searched in the text."""
    if len(name) < 3:
        return False
    if name.casefold() in _NORMAL_WORDS:
        return quote_is_in_text(name.capitalize(), line)
    if len(name) == 3:  # "SQL" and "Git", but not the small words "ant" and "rat"
        return any(quote_is_in_text(form, line) for form in (name.upper(), name.capitalize()))
    return quote_is_in_text(name.casefold(), line.casefold())


def _has_word(text: str, word: str) -> bool:
    """The end is open, so "test case" is also in "test cases"."""
    pattern = rf"(?<!\w){re.escape(normalize(word).casefold())}"
    return re.search(pattern, normalize(text).casefold()) is not None


def compare(skill: MarketSkill, cv: CvText) -> ComparedSkill:
    in_cv = cv.skill(skill.name)
    if in_cv is None:
        line = cv.line_with(skill.name)
        status = Status.FOUND if line else Status.NOT_FOUND
        return ComparedSkill(market=skill, status=status, cv_quote=line)

    if in_cv.step is None:
        no_details = not in_cv.proof
        tip = PROOF_TIP if no_details and _most_ask_for_more(skill, than=1) else ""
        return ComparedSkill(market=skill, status=Status.FOUND, cv_quote=in_cv.quote, tip=tip)

    if skill.group == "must-have" and _most_ask_for_more(skill, than=in_cv.step):
        higher = [m for m in skill.mentions if (m.step or 0) > in_cv.step]
        best: Mention = min(higher, key=lambda m: (not m.required, len(m.quote), m.ad_id))
        return ComparedSkill(
            market=skill,
            status=Status.IMPROVE,
            cv_quote=in_cv.quote,
            ad_quote=best.quote,
            ad_id=best.ad_id,
        )
    return ComparedSkill(market=skill, status=Status.FOUND, cv_quote=in_cv.quote)


def _most_ask_for_more(skill: MarketSkill, than: int) -> bool:
    """More than half of the ads that state a level ask for a higher one."""
    steps = [mention.step for mention in skill.mentions if mention.step]
    return sum(step > than for step in steps) * 2 > len(steps)


def words_check(skills: list[ComparedSkill], cv_text: str) -> Check:
    """CV check 7: does the CV use words that at least a quarter of the ads use?"""
    name = "Words of the ads"
    others = [
        f"“{skill.market.ad_words[0]}”"
        for skill in skills
        if skill.status is not Status.NOT_FOUND
        and skill.market.group != "rare"
        and skill.market.ad_words
        and not any(_has_word(cv_text, word) for word in skill.market.ad_words)
    ]
    if others:
        note = f"Most ads use other words for skills in your CV. Write: {', '.join(others[:3])}."
        return Check(name=name, passed=False, note=note)
    return Check(name=name, passed=True, note="Your CV uses the same words as the ads.")
