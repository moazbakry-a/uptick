"""AI step: facts from job ads. Code checks every quote and drops facts without a real one."""

from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel

from clients.ai import AiClient
from clients.errors import BadAnswer
from core.level_rules import LevelWord, is_about_others
from core.models import Kind, ReportRequest
from core.prompts import load_prompt
from core.quote_check import quote_is_in_text
from core.years import find_years
from db.store import SavedAd, Store

ADS_PER_CALL = 5
LONGEST_CALL = 40_000  # characters
MOST_YEARS = 20  # a higher number is the age of the company, not a requirement


class AdPart(BaseModel):
    """Normally one part "all". An ad for two levels has one part for each level."""

    name: str
    level_words: list[LevelWord]
    level_quote: str
    min_years: float | None
    years_quote: str


class Requirement(BaseModel):
    name: str
    type: Kind
    required: bool
    level_words: str
    quote: str
    part: str


class AdFacts(BaseModel):
    """What the AI reads in one ad."""

    ad: int
    match: Literal["target", "related", "other"]
    match_quote: str
    parts: list[AdPart]
    junior_signs: list[str]
    senior_signs: list[str]
    requirements: list[Requirement]


class AdsAnswer(BaseModel):
    """The form that the AI fills in."""

    ads: list[AdFacts]


class CheckedFacts(AdFacts):
    """The same facts after the quote check."""

    match_is_clear: bool = True  # False: the quote for the profession is not in the ad
    dropped: int = 0  # facts without a real quote


def check_ad(facts: AdFacts, ad: SavedAd) -> CheckedFacts:
    """Keeps only facts with a sentence that is really in the ad."""
    text = f"{ad.title}\n{ad.text}"
    parts = [_check_part(part, text) for part in facts.parts] or [_empty_part()]
    names = {part.name for part in parts}
    requirements = []
    for item in facts.requirements:
        if not item.name.strip() or not quote_is_in_text(item.quote, text):
            continue
        real_level = quote_is_in_text(item.level_words, item.quote)
        changes = {
            "level_words": item.level_words if real_level else "",
            "part": item.part if item.part in names else "all",
        }
        requirements.append(item.model_copy(update=changes))
    signs = {
        "junior_signs": [quote for quote in facts.junior_signs if quote_is_in_text(quote, text)],
        "senior_signs": [quote for quote in facts.senior_signs if quote_is_in_text(quote, text)],
    }
    dropped = len(facts.requirements) - len(requirements)
    dropped += len(facts.junior_signs) - len(signs["junior_signs"])
    dropped += len(facts.senior_signs) - len(signs["senior_signs"])
    dropped += sum(
        (before.level_words != after.level_words) + (before.min_years != after.min_years)
        for before, after in zip(facts.parts, parts, strict=False)
    )
    checked = {**facts.model_dump(), **signs, "parts": parts, "requirements": requirements}
    match_is_clear = quote_is_in_text(facts.match_quote, text)
    return CheckedFacts(**checked, match_is_clear=match_is_clear, dropped=dropped)


def _check_part(part: AdPart, text: str) -> AdPart:
    level_is_real = quote_is_in_text(part.level_quote, text)
    words = [
        word
        for word in part.level_words
        if level_is_real and not is_about_others(word, part.level_quote)
    ]
    years = part.min_years if quote_is_in_text(part.years_quote, text) else None
    return part.model_copy(
        update={"level_words": words, "min_years": _lowest_years(years, part.years_quote)}
    )


def _lowest_years(years: float | None, quote: str) -> float | None:
    """Code reads the number again, so "1-3 years" is always 1."""
    if years is None or not 0 <= years <= MOST_YEARS:
        return None
    in_quote = find_years(quote)
    if in_quote:
        return years if years in in_quote else min(in_quote)
    # "No experience needed" has no number. Any other number must be in the quote.
    return years if years == 0 or f"{years:g}" in quote else None


def _empty_part() -> AdPart:
    return AdPart(name="all", level_words=[], level_quote="", min_years=None, years_quote="")


class AdReader:
    """Reads new ads and saves the facts, so no model reads an ad twice.

    One model reads all ads of a report. After a change of the model, the ads are read again.
    """

    def __init__(self, ai: AiClient, store: Store, role_id: int, request: ReportRequest):
        self._ai = ai
        self._store = store
        self._request = request
        self._prompt = load_prompt("ad_facts")
        self._reading = role_id, self._prompt.version, ai.reader_model
        self._facts: dict[int, CheckedFacts] | None = None

    def facts(self) -> dict[int, CheckedFacts]:
        """All saved facts: ad id -> facts. New facts always give a new dictionary."""
        if self._facts is None:
            saved = self._store.facts(*self._reading)
            self._facts = {ad: CheckedFacts.model_validate_json(text) for ad, text in saved.items()}
        return self._facts

    def read_new(
        self, ads: list[SavedAd], progress: Callable[[int, int], None] = lambda done, total: None
    ) -> int:
        """Reads the ads that have no facts yet. Returns how many were read."""
        new = [ad for ad in ads if ad.id not in self.facts()]
        done = 0
        for group in _groups(new):
            progress(done, len(new))
            self._read_group(group)
            done += len(group)
        if new:
            progress(done, len(new))
        return len(new)

    def read_again(self, ad: SavedAd, question: str) -> CheckedFacts:
        """Reads one unclear ad again with a special question."""
        words = " ".join(question.split())[:300]
        self._read_one(ad, f"Check this question very carefully: {words}\n")
        return self.facts()[ad.id]

    def _read_group(self, ads: list[SavedAd]) -> None:
        if len(ads) == 1:
            self._read_one(ads[0])
            return
        try:
            answers = {facts.ad: facts for facts in self._ask(ads).ads}
        except BadAnswer:
            answers = {}
        checked = {
            ad.id: check_ad(answers[number], ad)
            for number, ad in enumerate(ads, 1)
            if number in answers
        }
        clear = {ad_id: facts for ad_id, facts in checked.items() if facts.match_is_clear}
        self._save(clear)
        for ad in ads:
            if ad.id not in clear:
                self._read_one(ad)  # one ad alone is easier for the AI

    def _read_one(self, ad: SavedAd, question: str = "") -> None:
        try:
            answers = self._ask([ad], question).ads
        except BadAnswer:
            answers = []
        # An empty result is saved too. Otherwise the app would try the same ad again and again.
        empty = AdFacts(
            ad=1, match="other", match_quote="", parts=[], junior_signs=[], senior_signs=[],
            requirements=[],
        )  # fmt: skip
        self._save({ad.id: check_ad(answers[0] if answers else empty, ad)})

    def _ask(self, ads: list[SavedAd], question: str = "") -> AdsAnswer:
        texts = (
            f'<ad number="{number}">\nTitle: {ad.title}\n{ad.text}\n</ad>'
            for number, ad in enumerate(ads, 1)
        )
        request = self._request
        prompt = self._prompt.fill(
            target_job=request.target_job,
            meaning=request.meaning,
            titles=", ".join(request.titles),
            related=", ".join(request.related_titles) or "none",
            question=question,
            ads="\n\n".join(texts),
        )
        return self._ai.read(prompt, AdsAnswer, step=self._prompt.step)

    def _save(self, checked: dict[int, CheckedFacts]) -> None:
        texts = {ad_id: facts.model_dump_json() for ad_id, facts in checked.items()}
        self._store.save_facts(*self._reading, texts)
        self._facts = {**self.facts(), **checked}


def _groups(ads: list[SavedAd]) -> list[list[SavedAd]]:
    """About 5 ads for each call, fewer if the texts are very long."""
    groups: list[list[SavedAd]] = []
    for ad in ads:
        size = sum(len(other.text) for other in groups[-1]) if groups else 0
        if not groups or len(groups[-1]) == ADS_PER_CALL or size + len(ad.text) > LONGEST_CALL:
            groups.append([])
        groups[-1].append(ad)
    return groups
