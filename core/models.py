"""Words and shapes that many parts of the app share."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Level(StrEnum):
    """Experience in the target job, from low to high."""

    ENTRY = "entry"
    MID = "mid"
    SENIOR = "senior"
    EXPERT = "expert"

    @property
    def label(self) -> str:
        return self.value.capitalize()

    @property
    def years(self) -> str:
        return {
            "entry": "under 3 years",
            "mid": "3-5 years",
            "senior": "6-9 years",
            "expert": "10+ years",
        }[self.value]

    @property
    def first_year(self) -> int:
        """The level starts with this number of full years."""
        return {"entry": 0, "mid": 3, "senior": 6, "expert": 10}[self.value]

    @property
    def number(self) -> int:
        return list(Level).index(self)

    @property
    def next(self) -> "Level | None":
        levels = list(Level)
        return levels[self.number + 1] if self is not Level.EXPERT else None


# The types of a requirement. Each type is counted in its own group.
Kind = Literal[
    "tool_or_skill", "certificate", "spoken_language", "education", "licence", "soft_skill"
]

KIND_NAMES = {
    "tool_or_skill": "Skill",
    "certificate": "Certificate",
    "spoken_language": "Language",
    "education": "Education",
    "licence": "Licence",
    "soft_skill": "Soft skill",
}


NEW_DAYS = 90  # these ads are searched first
OLDEST_DAYS = 180  # older ads never count
AgeGroup = Literal["new", "older", "too old"]


def age_group(days: int | None) -> AgeGroup:
    """An ad without a date counts as new. The report marks it as "date unknown"."""
    if days is None or days <= NEW_DAYS:
        return "new"
    return "older" if days <= OLDEST_DAYS else "too old"


class ReportRequest(BaseModel):
    """What the user asked for.

    It is frozen: no code and no AI can change the market or the level after the start.
    """

    model_config = ConfigDict(frozen=True)

    target_job: str
    meaning: str = ""
    level: Level
    country: str
    titles: tuple[str, ...]  # names of the job that the user confirmed
    removed_titles: tuple[str, ...] = ()
    related_titles: tuple[str, ...] = ()
    ad_phrases: tuple[str, ...] = ()
    max_requests: int = Field(default=40, ge=0, le=40)  # JSearch requests
    max_credits: int = Field(default=320, ge=0, le=320)  # TheirStack credits


class Check(BaseModel):
    """One ATS check of the CV."""

    name: str
    passed: bool
    note: str  # what we found, or what the user should fix
