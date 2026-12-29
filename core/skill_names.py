"""AI step: names of the same skill become one name. Code checks and saves the groups."""

import re
from collections import Counter

from pydantic import BaseModel

from core.prompts import load_prompt
from core.text_tools import name_key
from db.store import Store

NAMES_PER_CALL = 150

# These names look or feel alike, but they are different skills. The AI may never merge them.
_DIFFERENT = [
    {"sql", "mysql", "nosql", "postgresql", "postgres", "sql server", "ms sql server",
     "microsoft sql server", "pl/sql", "t-sql", "sqlite", "oracle", "mongodb"},
    {"java", "javascript", "typescript", "kotlin"},
    {"c", "c++", "c#", "objective-c", "f#", ".net"},
    {"excel", "google sheets", "power bi", "tableau", "word", "powerpoint", "access"},
    {"react", "react native", "angular", "vue", "vue.js"},
    {"selenium", "appium", "cypress", "playwright", "testng", "junit", "cucumber"},
    {"manual testing", "test automation", "automated testing", "automation testing"},
    {"regression testing", "smoke testing", "functional testing", "unit testing",
     "performance testing", "load testing", "api testing", "security testing",
     "integration testing", "system testing", "user acceptance testing"},
    {"aws", "azure", "google cloud", "gcp"},
    {"git", "github", "gitlab", "bitbucket"},
    {"jira", "confluence", "trello", "testrail", "azure devops"},
    {"photoshop", "illustrator", "indesign", "figma", "adobe xd"},
    {"ios", "android"},
    {"html", "css"},
    {"scrum", "kanban", "waterfall"},
    {"seo", "sem"},
    {"ifrs", "gaap", "us gaap"},
]  # fmt: skip


class SkillGroup(BaseModel):
    skill: str
    names: list[str]


class NamesAnswer(BaseModel):
    """The form that the AI fills in."""

    groups: list[SkillGroup]


class SkillNames:
    """Knows one name for every skill: "MS Excel" -> "Excel"."""

    def __init__(self, ask, store: Store):
        self._ask = ask
        self._store = store

    def learn(self, names: list[str]) -> None:
        """Asks the AI about new names and saves the answer, so it is always the same later."""
        saved = self._store.skill_names()
        spellings: dict[str, str] = {}
        for name, _ in Counter(" ".join(name.split()) for name in names).most_common():
            spellings.setdefault(name_key(name), name)  # the most common spelling
        new = sorted(key for key in spellings if key and key not in saved)
        known = {saved[key] for key in spellings if key in saved}
        for start in range(0, len(new), NAMES_PER_CALL):
            part = {key: spellings[key] for key in new[start : start + NAMES_PER_CALL]}
            answer = self._ask(
                load_prompt("skill_names"),
                NamesAnswer,
                known="\n".join(sorted(known)) or "none",
                names="\n".join(part.values()),
            )
            merged = merge(part, answer, known | set(saved.values()))
            self._store.save_skill_names(merged)
            known |= set(merged.values())

    def table(self) -> dict[str, str]:
        return self._store.skill_names()


def skill_of(name: str, table: dict[str, str]) -> str:
    """The one name for a skill. An unknown name stays as it is."""
    return table.get(name_key(name), " ".join(name.split()))


def merge(new: dict[str, str], answer: NamesAnswer, known: set[str]) -> dict[str, str]:
    """Turns the groups of the AI into a table: name key -> skill. Wrong groups are not used.

    Names that the AI left out or that can't be in one group keep their own name.
    """
    spelling = {**new, **{name_key(skill): skill for skill in known}}
    table = {key: spelling[key] for key in new}
    done: set[str] = set()
    for group in answer.groups:
        skill_key = name_key(group.skill)
        if not skill_key or skill_key in done:
            continue
        skill = spelling.setdefault(skill_key, " ".join(group.skill.split()))
        members = [skill_key]
        for key in dict.fromkeys(map(name_key, group.names)):
            if key in new and key not in done and not any(different(key, m) for m in members):
                table[key] = skill
                members.append(key)
        done.update(members)
    return table


def different(a: str, b: str) -> bool:
    """True for two names that must never become one skill, such as "SQL" and "MySQL"."""
    a, b = _core_name(a), _core_name(b)
    return a != b and any(a in names and b in names for names in _DIFFERENT)


def _core_name(name: str) -> str:
    """ "Microsoft Excel 2019" -> "excel"."""
    key = re.sub(r"\b(?:ms|microsoft|adobe|apache)\b(?! sql)", " ", name_key(name))
    key = re.sub(r"(?<=[a-z]) \d+(?:\.\d+)*$", "", " ".join(key.split()))
    return key
