"""Code: one job counts once. Joins reposts and copies on other sites."""

import re
from dataclasses import dataclass
from datetime import date

from rapidfuzz import fuzz

from core.level_rules import title_levels
from core.models import Level
from core.text_tools import name_key, normalize
from core.years import find_years
from db.store import SavedAd

PHRASE_LENGTH = 5  # words
FEWEST_PHRASES = 30  # a shorter text says too little to compare it
SAME_TEXT = 0.95
SIMILAR_TEXT = 0.85
SIMILAR_TITLE = 70  # from 0 to 100

_LEGAL_FORMS = re.compile(
    r"\b(?:llc|ltd|limited|inc|incorporated|corp|corporation|co|company|gmbh|ag|se|plc|sae|sa|"
    r"sarl|srl|bv|nv|pvt|pty|fz|fze)\b"
)
_NO_COMPANY = re.compile(r"confidential|anonymous|undisclosed|not disclosed|^unknown$|^private$")


@dataclass(frozen=True)
class Job:
    """One real job with all its copies."""

    main: SavedAd  # the copy with the longest text. The AI reads this one.
    copies: tuple[SavedAd, ...] = ()

    @property
    def all(self) -> tuple[SavedAd, ...]:
        return (self.main, *self.copies)

    @property
    def id(self) -> int:
        return self.main.id

    @property
    def posted_on(self) -> date | None:
        """The newest date of all copies, or None if no copy has a date."""
        return max((ad.posted_on for ad in self.all if ad.posted_on), default=None)

    @property
    def company(self) -> str:
        """The name of the first copy that shows its company."""
        return next((ad.company for ad in self.all if company_key(ad.company)), "")

    def age(self, today: date) -> int | None:
        """Days since the newest date. None means "date unknown"."""
        return (today - self.posted_on).days if self.posted_on else None


@dataclass(frozen=True)
class _Signs:
    """Everything that we compare, prepared once for each ad."""

    title: str
    company: str
    levels: frozenset[Level]
    years: frozenset[float]
    phrases: frozenset[str]


def join_copies(ads: list[SavedAd]) -> list[Job]:
    signs = {ad.id: _signs_of(ad) for ad in ads}
    groups: list[list[SavedAd]] = []
    for ad in ads:
        same = [g for g in groups if any(_same_job(signs[ad.id], signs[other.id]) for other in g)]
        others = [group for group in groups if group not in same]
        groups = [*others, [*(member for group in same for member in group), ad]]

    jobs = []
    for group in groups:
        main = max(group, key=lambda ad: (len(ad.text), -ad.id))
        jobs.append(Job(main, tuple(ad for ad in group if ad is not main)))
    return sorted(jobs, key=lambda job: job.id)


def company_key(name: str) -> str:
    """ "Nile Cart LLC" and "NILE CART" are the same. An empty key means "company unknown"."""
    key = re.sub(r"[^\w ]", "", name_key(name).replace(".", ""))
    if _NO_COMPANY.search(key):
        return ""
    without_form = " ".join(_LEGAL_FORMS.sub(" ", key).split())
    return without_form or key


def _signs_of(ad: SavedAd) -> _Signs:
    words = re.findall(r"\w+", normalize(ad.text).casefold())
    phrases = (" ".join(words[i : i + PHRASE_LENGTH]) for i in range(len(words)))
    return _Signs(
        title=" ".join(re.findall(r"\w+", name_key(ad.title))),
        company=company_key(ad.company),
        levels=title_levels(ad.title),
        years=frozenset(find_years(ad.text)),
        phrases=frozenset(list(phrases)[: max(0, len(words) - PHRASE_LENGTH + 1)]),
    )


def _same_job(a: _Signs, b: _Signs) -> bool:
    if a.levels and b.levels and a.levels != b.levels:
        return False  # "Junior Tester" and "Senior Tester" are two jobs, also with one text
    if a.years and b.years and not (a.years <= b.years or b.years <= a.years):
        return False  # a company can look for two testers with different experience
    if a.company and a.company == b.company and a.title == b.title:
        return True
    smaller = min(len(a.phrases), len(b.phrases))
    if smaller < FEWEST_PHRASES:
        return False
    # The same ad can appear under another company name, so compare the texts too.
    shared = len(a.phrases & b.phrases) / smaller
    if shared >= SAME_TEXT:
        return True
    similar_title = fuzz.token_set_ratio(a.title, b.title) >= SIMILAR_TITLE
    return shared >= SIMILAR_TEXT and similar_title and a.levels == b.levels
