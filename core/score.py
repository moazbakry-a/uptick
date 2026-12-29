"""Code: the match score. It shows how many of the requested skills the CV covers.

Every ad gets its own result: the points of its skills divided by the number of its skills.
The score is the average of these results, so every ad is equally important. Required skills and
"nice to have" skills are two separate scores. Only tools and skills count.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from math import floor

from core.compare import ComparedSkill, Status
from core.counting import FEW_ADS

POINTS = {
    Status.FOUND: Fraction(1),
    Status.IMPROVE: Fraction(1, 2),
    Status.NOT_FOUND: Fraction(0),
}
# Name, text and lowest result of the three groups of ads.
BANDS = (
    ("strong", "75% or more", Fraction(3, 4)),
    ("medium", "50-74%", Fraction(1, 2)),
    ("low", "under 50%", Fraction(0)),
)
LEARN_FIRST = 3


@dataclass(frozen=True)
class Score:
    ads: int  # ads that ask for at least one skill of this kind
    exact: Fraction  # from 0 to 1

    @property
    def percent(self) -> int | None:
        """Rounded down. None: there are too few ads for a fair score."""
        return None if self.ads < FEW_ADS else percent(self.exact)


@dataclass(frozen=True)
class Gain:
    """What one skill would change if the CV showed it."""

    skill: ComparedSkill
    exact: Fraction


def percent(share: Fraction) -> int:
    return floor(share * 100)


def change(match: Score, gain: Gain) -> str:
    """ "63% → 70%": the score now, and the score if the CV had this skill."""
    now = match.percent
    return "" if now is None else f"{now}% → {percent(match.exact + gain.exact)}%"


def ad_scores(skills: Iterable[ComparedSkill], *, required: bool) -> dict[int, Fraction]:
    """Ad -> its result. An ad that asks for no skill of this kind is left out."""
    return {
        ad_id: sum(POINTS[skill.status] for skill in asked) / len(asked)
        for ad_id, asked in _asked(skills, required).items()
    }


def score(skills: Iterable[ComparedSkill], *, required: bool) -> Score:
    results = ad_scores(skills, required=required).values()
    return Score(len(results), sum(results) / len(results) if results else Fraction(0))


def band(result: Fraction) -> str:
    return next(name for name, _, lowest in BANDS if result >= lowest)


def learn_first(skills: Sequence[ComparedSkill]) -> list[Gain]:
    """The skills that would raise the match score most."""
    ads = _asked(skills, required=True)
    gains: dict[str, Fraction] = defaultdict(Fraction)
    by_name = {}
    for asked in ads.values():
        for skill in asked:
            by_name[skill.name] = skill
            gains[skill.name] += (1 - POINTS[skill.status]) / len(asked) / len(ads)
    order = [skill.name for skill in skills if skill.name in by_name]
    best = sorted((name for name in order if gains[name]), key=lambda name: -gains[name])
    return [Gain(by_name[name], gains[name]) for name in best[:LEARN_FIRST]]


def _asked(skills: Iterable[ComparedSkill], required: bool) -> dict[int, list[ComparedSkill]]:
    """Ad -> the tools and skills that it asks for."""
    asked = defaultdict(list)
    for skill in skills:
        if skill.market.type == "tool_or_skill":
            for mention in skill.market.mentions:
                if mention.required is required:
                    asked[mention.ad_id].append(skill)
    return dict(asked)
