"""Turns level words and years into one of three steps: 1 basic, 2 good, 3 strong.

The same function reads the CV and the ads, so both sides are measured in the same way.
"""

import re

_WORDS = {
    1: (
        "basic", "basics", "beginner", "elementary", "novice", "familiar", "familiarity",
        "awareness", "exposure", "some knowledge", "fundamentals", "a1", "a2",
    ),
    2: (
        "good", "intermediate", "working knowledge", "solid", "competent", "hands-on",
        "hands on", "practical", "b1", "b2",
    ),
    3: (
        "strong", "advanced", "expert", "expertise", "proficient", "proficiency", "excellent",
        "deep", "in-depth", "extensive", "mastery", "very good", "fluent", "fluency", "native",
        "c1", "c2",
    ),
}  # fmt: skip
_STEP_OF_WORD = {word: step for step, words in _WORDS.items() for word in words}
_ANY_WORD = re.compile(
    r"\b(" + "|".join(sorted(map(re.escape, _STEP_OF_WORD), key=len, reverse=True)) + r")\b"
)

STEP_NAMES = {1: "basic", 2: "good", 3: "strong"}


def level_step(level_words: str, years: float | None = None, *, spoken: bool = False) -> int | None:
    """None means that no clear level is stated. With words and years, the higher one counts."""
    words = level_words.lower()
    if spoken:
        words = words.replace("very good", "good")  # "Very good English" can also be B2
    steps = [_STEP_OF_WORD[word] for word in _ANY_WORD.findall(words)]
    if years is not None and years > 0:
        steps.append(1 if years < 1 else 2 if years < 3 else 3)
    return max(steps, default=None)
