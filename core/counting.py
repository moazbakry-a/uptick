"""Code: all numbers of the report. The AI never counts."""

from collections import Counter, defaultdict
from typing import Literal

from pydantic import BaseModel

from core.ad_filter import JudgedAd
from core.ad_reader import Requirement
from core.dedupe import company_key
from core.models import Kind
from core.quote_check import quote_is_in_text
from core.skill_level import level_step
from core.skill_names import skill_of

MUST_HAVE = 40  # percent of the ads require it
MUST_HAVE_COMPANIES = 3
PREFERRED = 20  # percent of the ads mention it
FEW_ADS = 20  # with fewer ads, the report shows counts and no percentages

Group = Literal["must-have", "preferred", "rare"]

# If the AI chose two types for one skill equally often, the type further left wins.
# "tool_or_skill" is the last one, so a soft skill never appears among the skills.
_KIND_ORDER = ("spoken_language", "licence", "education", "certificate", "soft_skill")


class Mention(BaseModel):
    """One ad that asks for a skill, with the sentence that proves it."""

    ad_id: int
    required: bool  # False: nice to have
    quote: str
    step: int | None = None  # 1 basic, 2 good, 3 strong, None: the ad states no level


class MarketSkill(BaseModel):
    """One requirement in all ads that count."""

    name: str
    type: Kind
    group: Group
    total: int  # all ads that count
    mentions: list[Mention]
    ad_words: list[str] = []  # how the ads write it, the most common first. For CV check 7.

    @property
    def required(self) -> list[Mention]:
        return [mention for mention in self.mentions if mention.required]

    @property
    def required_in(self) -> str:
        return share(len(self.required), self.total)

    @property
    def mentioned_in(self) -> str:
        """All ads with this skill: the ones that require it and the ones where it is a plus."""
        return share(len(self.mentions), self.total)


def share(count: int, total: int) -> str:
    """ "45%", or "5 of 12 ads" if there are few ads. Rounded down: 39.9% never looks like 40%."""
    return f"{count} of {total} ads" if total < FEW_ADS else f"{count * 100 // total}%"


def count_skills(ads: list[JudgedAd], names: dict[str, str]) -> list[MarketSkill]:
    """Counts every requirement once for each ad. The must-haves come first."""
    found: dict[str, list[tuple[JudgedAd, list[Requirement]]]] = defaultdict(list)
    for ad in ads:
        in_ad: dict[str, list[Requirement]] = defaultdict(list)
        for item in ad.requirements:
            in_ad[skill_of(item.name, names)].append(item)
        for skill, items in in_ad.items():
            found[skill].append((ad, items))
    skills = [_market_skill(name, entries, len(ads)) for name, entries in found.items()]
    return sorted(skills, key=_order)


def _order(skill: MarketSkill) -> tuple:
    """A must-have is sorted by the ads that require it, all others by the ads that mention it."""
    if skill.group == "must-have":
        return (0, -len(skill.required), skill.name.casefold())
    return (1, -len(skill.mentions), skill.name.casefold())


def _market_skill(
    name: str, entries: list[tuple[JudgedAd, list[Requirement]]], total: int
) -> MarketSkill:
    kind = _most_common_kind([items[0].type for _, items in entries])
    mentions = [_mention(ad, items, kind) for ad, items in entries]
    required = [mention for mention in mentions if mention.required]
    companies = {
        company_key(ad.job.company)  # all ads without a company name count as one company
        for ad, items in entries
        if any(item.required for item in items)
    }
    group: Group = "rare"
    if len(required) * 100 >= MUST_HAVE * total and len(companies) >= MUST_HAVE_COMPANIES:
        group = "must-have"
    elif len(mentions) * 100 >= PREFERRED * total:
        group = "preferred"
    words = Counter(name for _, items in entries for name in _written_names(items))
    return MarketSkill(
        name=name,
        type=kind,
        group=group,
        total=total,
        mentions=mentions,
        ad_words=[word for word, count in words.most_common() if count * 4 >= len(entries)],
    )


def _mention(ad: JudgedAd, items: list[Requirement], kind: Kind) -> Mention:
    """An ad can name a skill several times. Required and a stated level are more important."""
    required = any(item.required for item in items)
    steps = {id(item): level_step(item.level_words, spoken=_spoken(kind)) for item in items}
    best = max(items, key=lambda item: (item.required == required, steps[id(item)] or 0))
    return Mention(ad_id=ad.job.id, required=required, quote=best.quote, step=steps[id(best)])


def _spoken(kind: Kind) -> bool:
    return kind == "spoken_language"


def _most_common_kind(kinds: list[Kind]) -> Kind:
    counts = Counter(kinds)
    most = max(counts.values())
    return next((kind for kind in _KIND_ORDER if counts[kind] == most), "tool_or_skill")


def _written_names(items: list[Requirement]) -> set[str]:
    """The names that are really in the sentences of the ad. The AI can also translate a name."""
    return {
        item.name for item in items if quote_is_in_text(item.name.casefold(), item.quote.casefold())
    }


# --- Confidence ---------------------------------------------------------------------------


def confidence(ads: int) -> str:
    if ads < FEW_ADS:
        return "Very low"
    if ads < 50:
        return "Low"
    return "Medium" if ads < 100 else "High"
