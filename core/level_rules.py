"""Code: the level of an ad.

The rules, in this order:
1. Required years: the lowest number counts, rounded down.
2. Level words, such as junior or senior.
3. If years and words disagree, the higher level wins.
4. No years and no words: clear senior duties mean Senior. If there are also junior signs,
   the ad has no level.
5. An ad for two levels: only the part for the user's level is used.
"""

import math
import re
from collections.abc import Iterable
from typing import Literal

from core.models import Level
from core.text_tools import name_key, normalize

LevelWord = Literal[
    "intern", "trainee", "junior", "fresh graduate", "mid", "intermediate", "senior", "lead",
    "principal", "head",
]  # fmt: skip
_WORD_LEVEL = {
    "intern": Level.ENTRY,
    "trainee": Level.ENTRY,
    "junior": Level.ENTRY,
    "fresh graduate": Level.ENTRY,
    "mid": Level.MID,
    "intermediate": Level.MID,
    "senior": Level.SENIOR,
    "lead": Level.EXPERT,
    "principal": Level.EXPERT,
    "head": Level.EXPERT,
}

# Level words in job titles. Local words are here for markets with ads in other languages.
_TITLE_WORDS = {
    Level.ENTRY: re.compile(
        r"\b(?:interns?|internship|trainee|junior|jr|jnr|entry[- ]level|freshers?|apprentice|"
        r"(?:fresh|new|recent) grad(?:uate)?s?|praktikant\w*|werkstudent\w*|stagiaire|becari[oa]|"
        r"متدرب|مبتدئ|حديثي? التخرج)\b"
    ),
    Level.MID: re.compile(
        r"\b(?:mid[- ]level|mid|middle(?! east| school)|intermediate)\b(?!-market)"
    ),
    Level.SENIOR: re.compile(r"\b(?:senior|sr|snr)\b"),
    Level.EXPERT: re.compile(r"\b(?:lead(?! generation)|leader|principal|head(?! office))\b"),
}


# "Mentor junior testers" is a duty of a senior person, so "junior" is not the level of this ad.
_ABOUT_OTHERS = (
    r"\b(?:mentor|coach|guid|train|support|supervis|lead|manag|assist|help|report|under|alongside|"
    r"work(?:s|ing)? (?:closely )?with|collaborat)\w*\b(?:(?! as )[^.\n]){{0,25}}\b{word}"
)


def level_of_years(years: float) -> Level:
    return _highest(level for level in Level if level.first_year <= math.floor(years))


def level_of_ad(
    *,
    words: Iterable[LevelWord],
    min_years: float | None,
    title: str = "",
    job_names: tuple[str, ...] = (),
    junior_signs: bool = False,
    senior_signs: bool = False,
) -> frozenset[Level]:
    """The level of an ad or of one part of it. Empty means "no level".

    The result has two levels only if the ad itself names two, for example "Junior/Mid Tester".
    """
    # A level in the title is the clearest sign. The words of the text count only without it.
    by_words = title_levels(title, job_names) or {_WORD_LEVEL[word] for word in words}
    if min_years is not None:
        by_years = level_of_years(min_years)
        return frozenset(_highest((level, by_years)) for level in by_words or {by_years})
    if by_words:
        return frozenset(by_words)
    return frozenset({Level.SENIOR}) if senior_signs and not junior_signs else frozenset()


def is_about_others(word: str, quote: str) -> bool:
    """True if the level word describes other people: colleagues, trainees or the boss."""
    pattern = _ABOUT_OTHERS.format(word=re.escape(word))
    return re.search(pattern, normalize(quote).casefold()) is not None


def _highest(levels: Iterable[Level]) -> Level:
    return max(levels, key=lambda level: level.number)


def title_levels(title: str, job_names: tuple[str, ...] = ()) -> frozenset[Level]:
    """The levels that a title names. "Junior/Mid Tester" names two.

    A word that belongs to the job name is not a level, for example "head" in "Head Chef" if the
    user is looking for a job as a Head Chef.
    """
    text = normalize(title).casefold()
    own_words = {word for name in job_names for word in re.findall(r"\w+", name_key(name))}
    return frozenset(
        level
        for level, words in _TITLE_WORDS.items()
        if any(match[0] not in own_words for match in words.finditer(text))
    )


def without_level_words(title: str) -> str:
    """ "Junior QA Engineer" -> "QA Engineer". The level comes only from the user.

    "Lead" and "head" stay, because they are often a part of the job name (Team Lead, Head Chef).
    """
    result = title
    for level in (Level.ENTRY, Level.MID, Level.SENIOR):
        result = re.sub(_TITLE_WORDS[level].pattern + r"\.?", " ", result, flags=re.IGNORECASE)
    result = re.sub(r"\(\s*\)|\s[-/|]\s*$|^\s*[-/|]\s", " ", result)
    return " ".join(result.split()).strip(" -/|,") or title.strip()
