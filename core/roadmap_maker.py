"""The AI call of the roadmap, and the checks of its answer."""

import re
from collections.abc import Iterable

from pydantic import BaseModel

from core.compare import ComparedSkill
from core.prompts import load_prompt
from core.report import ReportData
from core.roadmap import KnownSkill, Preparation, Roadmap, RoadmapItem, why
from core.skill_names import SkillNames, skill_of
from core.text_tools import name_key, normalize

TRIES = 2


class Draft(BaseModel):
    """One skill of the roadmap as the AI writes it."""

    skill: str
    topics: list[str]
    skip_for_now: list[str]
    depends_on: list[str]


class RoadmapAnswer(BaseModel):
    """The form that the AI fills in."""

    skills: list[Draft]


def make_roadmap(
    ask,
    skill_names: SkillNames,
    report: ReportData,
    ticked: Iterable[str],
    meaning: str,
    *,
    fresh: bool = False,
) -> Roadmap:
    """If the check finds mistakes, the AI gets the exact list and one more try."""
    prompt, ticked = load_prompt("roadmap"), list(ticked)
    mistakes = ""
    for _ in range(TRIES):
        values = Preparation(report, ticked, skill_names.table()).for_the_ai()
        values |= {"meaning": meaning, "mistakes": mistakes}
        answer = ask(prompt, RoadmapAnswer, strong=True, fresh=fresh, **values)
        # "Python programming" and "Python" must be one skill before the check.
        skill_names.learn([name for d in answer.skills for name in (d.skill, *d.depends_on)])
        plan = Preparation(report, ticked, skill_names.table())
        items, problems = Builder(plan).build(answer.skills)
        if not problems:
            break
        lines = "\n".join(f"- {problem}" for problem in problems)
        mistakes = (
            f"\nYour last answer had mistakes:\n{lines}\nCorrect them and write the complete "
            f"roadmap again. Your last answer was:\n{answer.model_dump_json()}"
        )
    return Roadmap(
        job=report.job,
        level=report.level,
        market=report.market,
        items=items,
        known=plan.known,
        problems=problems,
    )


# --- Which topics are not allowed ---------------------------------------------------------

_LINKS_AND_PLANS = re.compile(
    r"https?:|www\.|\b(?:udemy|coursera|youtube|udacity|pluralsight)\b|"
    r"\b(?:week|day|month) \d|\b\d+ (?:hours?|weeks?|months?)\b|"
    r"\b(?:practice|final|mini|capstone) projects?\b",
    re.IGNORECASE,
)
_PROGRAMMING = re.compile(
    r"\b(?:programming|coding|languages?|syntax|variables|data types|conditions|loops|functions|"
    r"methods|classes|objects)\b"
)
_FIRST_STEPS = re.compile(
    r"\b(?:basics?|introduction|intro|fundamentals?|foundations?|essentials|overview|"
    r"first steps|getting started|beginners?|what is|learn(?:ing)?|install(?:ing|ation)?)\b"
)
_SMALL_WORDS = re.compile(
    r"\b(?:a|an|any|and|core|for|from|in|main|of|on|one|or|simple|the|to|with)\b"
)


def _without(text: str, names: Iterable[str]) -> str:
    text = normalize(text).casefold()
    for name in sorted(names, key=len, reverse=True):
        # "C" is not in "C#", so these signs are a part of the word.
        whole_name = rf"(?<![\w+#]){re.escape(normalize(name).casefold())}(?![\w+#])"
        text = re.sub(whole_name, " ", text)
    return text


def only_basics(text: str, names: Iterable[str] = ()) -> bool:
    """ "Python: variables and loops" has only basics of Python, "Tests in Python" has more."""
    rest = _without(text, names)
    for words in (_FIRST_STEPS, _PROGRAMMING, _SMALL_WORDS):
        rest = words.sub(" ", rest)
    return not re.search(r"\w", rest)


def teaches(text: str, names: Iterable[str]) -> bool:
    """True if the text names this skill and nothing else, except for words such as "basics"."""
    names = list(names)
    return _without(text, names) != _without(text, ()) and only_basics(text, names)


def _programming_basics(topic: str) -> bool:
    """ "Functions and classes". One word alone is too unclear: Postman also has variables."""
    words = _PROGRAMMING.findall(topic.casefold())
    return only_basics(topic) and (len(words) > 1 or "programming" in words)


# --- Checking and building ----------------------------------------------------------------


class Builder:
    """Builds the best correct roadmap from an answer and writes down every mistake."""

    def __init__(self, plan: Preparation):
        self._plan = plan
        self._ticked: dict[str, ComparedSkill] = {plan.key(s.name): s for s in plan.ticked}
        self._drafts: dict[str, Draft] = {}
        self._needs: dict[str, list[str]] = {}  # skill -> skills of the roadmap before it
        self._builds_on: dict[str, list[str]] = {}  # skill -> known skills
        self._problems: list[str] = []

    def build(self, drafts: list[Draft]) -> tuple[list[RoadmapItem], list[str]]:
        self._choose_items(drafts)
        self._connect()
        self._remove_unneeded()
        items = [self._item(key) for key in self._in_order()]
        return items, list(dict.fromkeys(self._problems))

    def _choose_items(self, drafts: list[Draft]) -> None:
        for draft in drafts:
            key = self._plan.key(draft.skill)
            if key in self._drafts:
                self._problems.append(f"“{draft.skill}” is in the roadmap twice.")
            elif key in self._ticked:
                self._drafts[key] = draft
            elif known := self._in_cv(draft.skill):
                self._problems.append(f"“{known.name}” is in the CV, so it may not be taught.")
            elif only_basics(draft.skill):
                self._problems.append(_not_exact(draft.skill))
            else:
                self._drafts[key] = draft
        for key, skill in self._ticked.items():
            if key not in self._drafts:
                self._problems.append(f"“{skill.name}” is missing.")
                self._drafts[key] = Draft(
                    skill=skill.name, topics=[], skip_for_now=[], depends_on=[]
                )

    def _in_cv(self, name: str) -> KnownSkill | None:
        """The skill of the CV that covers this name. A "basic" skill covers only its basics."""
        exact = self._plan.in_cv.get(self._plan.key(name))
        if exact:
            return None if exact.step == 1 else exact
        skills = self._plan.in_cv.values()
        return next((s for s in skills if teaches(name, self._all_names(s.name))), None)

    def _all_names(self, skill: str) -> list[str]:
        key = self._plan.key(skill)
        return [skill, *(n for n, one in self._plan.names.items() if name_key(one) == key)]

    # --- Dependencies ---------------------------------------------------------------------

    def _connect(self) -> None:
        for key, draft in self._drafts.items():
            self._needs[key], self._builds_on[key] = [], []
            for name in draft.depends_on:
                other = self._plan.key(name)
                if other in self._drafts:
                    if other != key and other not in self._needs[key]:
                        self._needs[key].append(other)
                elif known := self._in_cv(name):
                    if known.name not in self._builds_on[key]:
                        self._builds_on[key].append(known.name)
                else:
                    self._problems.append(self._missing(draft.skill, name))

    def _missing(self, skill: str, needed: str) -> str:
        if self._plan.key(needed) in self._plan.in_cv:
            return (
                f"“{skill}” needs “{needed}”, but the CV shows only its basics. "
                f"Add “{needed}” with only the missing topics."
            )
        if only_basics(needed):
            return _not_exact(needed)
        return (
            f"“{skill}” needs “{needed}”, but it is not in the CV and not in the roadmap. "
            "Add it as an item, or remove it from depends_on."
        )

    def _remove_unneeded(self) -> None:
        """An extra skill may stay only if a ticked skill needs it, also through another skill."""
        needed, waiting = set(), list(self._ticked)
        while waiting:
            key = waiting.pop()
            if key not in needed:
                needed.add(key)
                waiting += self._needs[key]
        for key in [key for key in self._drafts if key not in needed]:
            draft = self._drafts.pop(key)
            self._problems.append(f"Nothing in the roadmap needs “{draft.skill}”. Remove it.")

    def _in_order(self) -> list[str]:
        """The most requested skill first, but always after the skills that it needs."""
        order: list[str] = []

        def add(key: str, path: tuple[str, ...]) -> None:
            if key in order:
                return
            for other in list(self._needs[key]):
                if other in path:
                    names = f"“{self._drafts[key].skill}” and “{self._drafts[other].skill}”"
                    self._problems.append(f"{names} need each other. Remove one of the two.")
                    self._needs[key].remove(other)
                else:
                    add(other, (*path, key))
            order.append(key)

        for key in self._ticked:
            add(key, ())
        return order

    # --- One skill ------------------------------------------------------------------------

    def _item(self, key: str) -> RoadmapItem:
        draft, ticked = self._drafts[key], self._ticked.get(key)
        topics = self._topics(key, draft)
        if not topics:
            self._problems.append(f"“{draft.skill}” has no topics.")
        needed_for = [self._name(one) for one in self._drafts if key in self._needs[one]]
        return RoadmapItem(
            skill=self._name(key),
            depth=self._plan.depth,
            why=why(ticked) if ticked else f"Needed first for {', '.join(needed_for)}",
            topics=topics,
            skip_for_now=[text for text in _clean(draft.skip_for_now) if text not in topics],
            needed_first=[self._name(one) for one in self._needs[key]],
            builds_on=self._builds_on[key],
            is_extra=ticked is None,
            only_missing=key in self._plan.in_cv,
        )

    def _name(self, key: str) -> str:
        if key in self._ticked:
            return self._ticked[key].name
        return skill_of(self._drafts[key].skill, self._plan.names)

    def _topics(self, key: str, draft: Draft) -> list[str]:
        """Without links, time plans and topics that the person knows already."""
        good = []
        for topic in _clean(draft.topics):
            if problem := self._wrong_topic(key, topic):
                self._problems.append(f"Remove the topic “{topic}” of “{draft.skill}”: {problem}.")
            else:
                good.append(topic)
        return good

    def _wrong_topic(self, key: str, topic: str) -> str:
        """Why this topic is wrong, or an empty text."""
        if _LINKS_AND_PLANS.search(topic):
            return "links, projects and time plans are not allowed"
        for other, known in self._plan.in_cv.items():
            names = self._all_names(known.name)
            if only_basics(topic, names) if other == key else teaches(topic, names):
                return f"“{known.name}” is in the CV"
        first = [*self._builds_on[key], *(self._name(one) for one in self._needs[key])]
        if first and _programming_basics(topic):
            return f"it is a part of “{first[0]}”"
        return ""


def _not_exact(name: str) -> str:
    return f"“{name}” is not one exact skill. Name one, for example “Python”."


def _clean(topics: list[str]) -> list[str]:
    topics = (" ".join(topic.split()).strip(" .;-•") for topic in topics)
    return list(dict.fromkeys(topic for topic in topics if topic))
