"""Insights of the agent. The agent writes the text, code checks it and adds the numbers."""

import re
from collections import Counter
from itertools import combinations

from pydantic import BaseModel, Field

from core.ad_filter import JudgedAd
from core.counting import count_skills, share
from core.skill_names import skill_of
from core.text_tools import name_key, normalize, shorten

FEWEST_ADS = 3
MOST_SKILLS = 3
MOST_PAIRS = 20  # in the table for the agent

_NUMBERS = re.compile(
    r"\d|%|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozens?|hundreds?|"
    r"thousands?|half|thirds?(?!-party| party)|quarters?|percent|majority|twice|"
    r"most (?:of|\w+s)|double(?!-check))\b"  # "most ads" is a number, "the most useful" is not
)
_ABOUT_THE_USER = re.compile(
    r"\byou(?:r cv)? (?:lacks?|miss(?:es)?|(?:do|does)(?: not|n't) have|can't|cannot)\b|"
    r"\b(?:not|missing) (?:in|from) your cv\b"
)


class Draft(BaseModel):
    """A pattern in the matching ads."""  # this text and the descriptions are for the AI

    text: str = Field(description="One sentence about the market, without any number.")
    action: str = Field(description="One short sentence: what a person who wants this job can do.")
    skills: list[str] = Field(description="One to three skills, exactly as in the table.")
    ad_ids: list[int] = Field(description="At least 3 ads that contain all of these skills.")


class Insight(BaseModel):
    """A checked insight. ad_ids are all ads that contain all of its skills."""

    text: str
    action: str
    skills: list[str]
    ad_ids: list[int]
    total: int  # all ads that count

    @property
    def found_in(self) -> str:
        """The number that code adds to the text."""
        text = share(len(self.ad_ids), self.total)
        return f"{text} of the ads" if text.endswith("%") else text


class WrongInsight(Exception):
    """The insight can't be used. The message says why."""


def skills_of_ads(ads: list[JudgedAd], names: dict[str, str]) -> dict[int, dict[str, bool]]:
    """Ad id -> skill -> True if it is required, False if it is a plus."""
    result: dict[int, dict[str, bool]] = {}
    for ad in ads:
        skills = result.setdefault(ad.job.id, {})
        for item in ad.requirements:
            skill = skill_of(item.name, names)
            skills[skill] = skills.get(skill, False) or item.required
    return result


def check_insight(draft: Draft, ads: list[JudgedAd], names: dict[str, str]) -> Insight:
    """Raises WrongInsight if the text has numbers or if its ads don't show it."""
    in_ads = skills_of_ads(ads, names)
    known = {name_key(skill): skill for skills in in_ads.values() for skill in skills}
    wanted = {name_key(skill_of(name, names)) for name in draft.skills}
    if not 1 <= len(wanted) <= MOST_SKILLS or not wanted <= known.keys():
        raise WrongInsight("Name one to three skills, exactly as they are written in the table.")
    skills = sorted(known[key] for key in wanted)
    _check_text(f"{draft.text} {draft.action}", skills, list(known.values()))

    with_all = [ad_id for ad_id, found in in_ads.items() if set(skills) <= found.keys()]
    if len(set(draft.ad_ids) & set(with_all)) < FEWEST_ADS:
        raise WrongInsight(
            f"Name at least {FEWEST_ADS} ads that contain all of these skills: {', '.join(skills)}."
        )
    return Insight(
        text=shorten(draft.text, 200),
        action=shorten(draft.action, 140),
        skills=skills,
        ad_ids=with_all,
        total=len(ads),
    )


def _check_text(text: str, skills: list[str], all_skills: list[str]) -> None:
    text = normalize(text).casefold()
    if _ABOUT_THE_USER.search(text):
        raise WrongInsight("Write about the market, not about the user.")
    # Longer names first, so "Java" is not found inside "JavaScript testing".
    for name in sorted(all_skills, key=len, reverse=True):
        pattern = rf"(?<!\w){re.escape(normalize(name).casefold())}(?!\w)"
        if len(name) > 2 and re.search(pattern, text):
            if name not in skills and not any(name.casefold() in s.casefold() for s in skills):
                raise WrongInsight(f"The text is also about {name}, but its ads don't show that.")
            text = re.sub(pattern, " ", text)
    if number := _NUMBERS.search(text):
        raise WrongInsight(f"The text contains a number (“{number[0]}”). Code adds all numbers.")


# --- What the agent sees ------------------------------------------------------------------


def market_table(ads: list[JudgedAd], names: dict[str, str]) -> str:
    """All ads that count with their skills, and which skills stand together. No ad texts."""
    in_ads = skills_of_ads(ads, names)
    skills = [skill for skill in count_skills(ads, names) if len(skill.mentions) >= FEWEST_ADS]
    lines = ["Skills in the matching ads:"]
    lines += [
        f"- {skill.name}: required in {len(skill.required)} ads, "
        f"a plus in {len(skill.mentions) - len(skill.required)}"
        for skill in skills
    ]
    lines += ["", "Skills that stand together more often than others:"]
    lines += [f"- {a} and {b}: {count} ads" for a, b, count in _pairs(in_ads)]
    lines += ["", "Matching ads (+ means that the skill is only a plus):"]
    for ad in ads:
        age = "older" if ad.group.endswith("older") else "new"
        found = in_ads[ad.job.id].items()
        text = ", ".join(skill if required else f"+{skill}" for skill, required in found)
        lines.append(f"#{ad.job.id} | {age} | {ad.job.company or 'unknown'} | {text}")
    return "\n".join(lines)


def _pairs(in_ads: dict[int, dict[str, bool]]) -> list[tuple[str, str, int]]:
    """Pairs that are in the same ad more often than by chance."""
    single = Counter(skill for skills in in_ads.values() for skill in skills)
    both = Counter(pair for skills in in_ads.values() for pair in combinations(sorted(skills), 2))
    strong = [
        (a, b, count)
        for (a, b), count in both.items()
        if count >= FEWEST_ADS and count * len(in_ads) > 1.2 * single[a] * single[b]
    ]
    strong.sort(key=lambda pair: (-(pair[2] ** 2) / (single[pair[0]] * single[pair[1]]), pair))
    return strong[:MOST_PAIRS]
