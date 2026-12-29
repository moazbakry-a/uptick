"""Study roadmap: code prepares and checks, and one normal AI call writes the topics.

The most important rule: the roadmap never teaches a skill that is in the CV.
"""

from collections.abc import Iterable
from enum import IntEnum

from pydantic import BaseModel

from core.compare import ComparedSkill, Status
from core.models import Kind, Level
from core.report import ReportData
from core.skill_level import STEP_NAMES
from core.skill_names import skill_of
from core.text_tools import name_key

START_WITH = 5  # if the user ticks more skills, the app suggests to start with five
KINDS: tuple[Kind, ...] = ("tool_or_skill", "certificate", "spoken_language")
OTHER_SKILLS = 15  # in the prompt


class Depth(IntEnum):
    UNDERSTAND = 1
    USE = 2
    INDEPENDENT = 3
    LEAD = 4

    @property
    def label(self) -> str:
        return f"{self.value} {self.name.capitalize()}"

    @property
    def meaning(self) -> str:
        return {
            1: "Can explain it",
            2: "Can do common tasks with some help",
            3: "Can solve real problems alone",
            4: "Can design the approach and guide others",
        }[self.value]


DEPTH_OF_LEVEL = {
    Level.ENTRY: Depth.USE,
    Level.MID: Depth.INDEPENDENT,
    Level.SENIOR: Depth.LEAD,
    Level.EXPERT: Depth.LEAD,
}


# --- What the user can tick ---------------------------------------------------------------


class Choices(BaseModel):
    """The three groups on the screen. Degrees, licences and soft skills are not in them."""

    must_have: list[ComparedSkill]  # not found, already ticked
    improve: list[ComparedSkill]
    preferred: list[ComparedSkill]  # not found

    @property
    def all(self) -> list[ComparedSkill]:
        return [*self.must_have, *self.improve, *self.preferred]


def choices(report: ReportData) -> Choices:
    must_have, preferred = report.of("must-have", *KINDS), report.of("preferred", *KINDS)
    return Choices(
        must_have=[skill for skill in must_have if skill.status is Status.NOT_FOUND],
        improve=[skill for skill in must_have if skill.status is Status.IMPROVE],
        preferred=[skill for skill in preferred if skill.status is Status.NOT_FOUND],
    )


# --- The finished roadmap -----------------------------------------------------------------


class KnownSkill(BaseModel):
    name: str
    step: int | None  # 1 basic, 2 good, 3 strong, None: no level in the CV

    @property
    def level(self) -> str:
        return STEP_NAMES[self.step] if self.step else "no level"


class RoadmapItem(BaseModel):
    skill: str
    depth: Depth
    why: str  # "Required in 47% of the ads" or "Needed first for Playwright"
    topics: list[str]
    skip_for_now: list[str]
    needed_first: list[str] = []  # other skills of this roadmap that come before
    builds_on: list[str] = []  # known skills that help
    is_extra: bool = False  # not ticked by the user, but needed for another skill
    only_missing: bool = False  # the CV shows this skill, so only the missing topics are here

    @property
    def hints(self) -> list[str]:
        """Short sentences about the place of this skill in the roadmap."""
        hints = []
        if self.only_missing:
            hints.append("Your CV shows this skill already. These are only the missing topics.")
        if self.needed_first:
            hints.append(f"Needed first: {', '.join(self.needed_first)}.")
        if self.builds_on:
            hints.append(f"You can use what you know already: {', '.join(self.builds_on)}.")
        return hints


class Roadmap(BaseModel):
    job: str
    level: Level
    market: str
    items: list[RoadmapItem]
    known: list[KnownSkill]
    problems: list[str] = []  # what was still wrong after the second try of the AI

    @property
    def depth_text(self) -> str:
        depth = DEPTH_OF_LEVEL[self.level]
        return f"{depth.label}. {depth.meaning}."

    @property
    def known_texts(self) -> list[str]:
        """The user must see that a skill without a level counts as known and is not taught."""
        levels = ", ".join(f"{skill.name} ({skill.level})" for skill in self.known if skill.step)
        others = ", ".join(skill.name for skill in self.known if not skill.step)
        texts = [f"{levels}."] if levels else []
        if others:
            texts.append(
                f"Your CV does not say how good you are at these skills, but they count as known: "
                f"{others}."
            )
        return texts


# --- Preparation --------------------------------------------------------------------------


class Preparation:
    """Everything that code decides before the AI writes a word."""

    def __init__(self, report: ReportData, ticked: Iterable[str], names: dict[str, str]):
        self.report = report
        self.names = names
        self.depth = DEPTH_OF_LEVEL[report.level]
        # The order of report.skills is the priority: must-haves first, then by share.
        priority = [skill.name for skill in report.skills]
        ticked = set(ticked)
        self.ticked = sorted(
            (skill for skill in choices(report).all if skill.name in ticked),
            key=lambda skill: priority.index(skill.name),
        )
        self.in_cv = _skills_in_cv(report, names)

    def key(self, name: str) -> str:
        return name_key(skill_of(name, self.names))

    @property
    def known(self) -> list[KnownSkill]:
        """Skills of the CV that stay outside the roadmap."""
        ticked = {self.key(skill.name) for skill in self.ticked}
        return [skill for key, skill in self.in_cv.items() if key not in ticked]

    def for_the_ai(self) -> dict[str, str]:
        known = [f"- {skill.name} | {skill.level}" for skill in self.known]
        return {
            "target_job": self.report.job,
            "level": f"{self.report.level.label}, {self.report.level.years}",
            "depth": f"{self.depth.label}. {self.depth.meaning}.",
            "ticked": "\n".join(self._line(skill) for skill in self.ticked),
            "known": "\n".join(known) or "nothing",
            "others": "\n".join(self._others()) or "none",
        }

    def _line(self, skill: ComparedSkill) -> str:
        line = f"- {skill.name} | {why(skill)}"
        if skill.status is not Status.IMPROVE:
            return f"{line} | not in the CV"
        return (
            f"{line} | The CV says “{skill.cv_quote}”, but ads ask for more: “{skill.ad_quote}”."
            " Write only the missing topics."
        )

    def _others(self) -> list[str]:
        ticked = {skill.name for skill in self.ticked}
        others = [
            skill.market
            for skill in self.report.skills
            if skill.market.type == "tool_or_skill"
            and skill.name not in ticked
            and self.key(skill.name) not in self.in_cv
        ]
        others.sort(key=lambda market: -len(market.mentions))
        return [f"- {market.name} | {market.mentioned_in}" for market in others[:OTHER_SKILLS]]


def _skills_in_cv(report: ReportData, names: dict[str, str]) -> dict[str, KnownSkill]:
    """The skills that the AI found in the CV, and the ones from the second look in its text."""
    found: dict[str, KnownSkill] = {}
    for skill in report.cv_skills:
        name = skill_of(skill.name, names)
        before = found.get(name_key(name))
        if skill.type in KINDS and (before is None or (skill.step or 0) > (before.step or 0)):
            found[name_key(name)] = KnownSkill(name=name, step=skill.step)
    for skill in report.skills:
        if skill.status is Status.FOUND and skill.market.type in KINDS:
            found.setdefault(name_key(skill.name), KnownSkill(name=skill.name, step=None))
    return found


def why(skill: ComparedSkill) -> str:
    """ "Required in 47% of the ads"."""
    market = skill.market
    is_must_have = market.group == "must-have"
    text = "Required in" if is_must_have else "Mentioned in"
    number = market.required_in if is_must_have else market.mentioned_in
    return f"{text} {number} of the ads" if number.endswith("%") else f"{text} {number}"
