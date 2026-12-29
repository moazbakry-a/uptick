"""AI step: other names for the target job. The user can remove any of them."""

import re
from collections.abc import Iterable, Sequence

from pydantic import BaseModel

from core.level_rules import without_level_words
from core.markets import country_name
from core.models import Level, ReportRequest
from core.prompts import load_prompt
from core.text_tools import name_key
from db.store import Store


class JobProblem(Exception):
    """The target job can't be used. The message is for the user."""


class TitleAnswer(BaseModel):
    """The form that the AI fills in."""

    is_a_job: bool
    meaning: str
    same_job: list[str]
    local_names: list[str]
    related_jobs: list[str]
    ad_phrases: list[str]


class JobNames(BaseModel):
    """Clean search words for one job."""

    target_job: str
    meaning: str
    titles: list[str]  # names of the same job, the one of the user first
    related_titles: list[str]
    ad_phrases: list[str]

    def request(
        self, level: Level, country: str, *, removed: Iterable[str] = (), **limits: int
    ) -> ReportRequest:
        """The order for a report, without the names that the user removed."""
        removed = set(removed) - {self.target_job}
        return ReportRequest(
            target_job=self.target_job,
            meaning=self.meaning,
            level=level,
            country=country,
            titles=tuple(title for title in self.titles if title not in removed),
            removed_titles=tuple(title for title in self.titles if title in removed),
            related_titles=tuple(title for title in self.related_titles if title not in removed),
            ad_phrases=tuple(self.ad_phrases),
            **limits,
        )


def suggest_titles(ask, target_job: str, country: str) -> JobNames:
    job = without_level_words(" ".join(target_job.split()))
    if len(re.findall(r"[^\W\d_]", job)) < 2:
        raise JobProblem("Please write the name of a job, for example “QA Engineer”.")
    prompt = load_prompt("titles")
    answer = ask(prompt, TitleAnswer, target_job=job, country=country_name(country))
    if not answer.is_a_job:
        raise JobProblem(f"“{target_job}” does not look like a job. Please check the spelling.")

    titles = _clean([job, *answer.same_job, *answer.local_names])
    known = {name_key(title) for title in titles}
    related = [title for title in _clean(answer.related_jobs) if name_key(title) not in known]
    return JobNames(
        target_job=job,
        meaning=answer.meaning.strip(),
        titles=titles,
        related_titles=related,
        ad_phrases=_clean(answer.ad_phrases),
    )


def _clean(names: list[str]) -> list[str]:
    """Without level words, commas (TheirStack refuses them) and repeated names."""
    result: dict[str, str] = {}
    for name in names:
        name = without_level_words(" ".join(name.replace(",", " ").split()))
        if name:
            result.setdefault(name_key(name), name)
    return list(result.values())


def title_matches(title: str, names: list[str] | tuple[str, ...]) -> bool:
    """All words of one of the names are in the title, in any order. TheirStack does the same."""
    words = set(re.findall(r"\w+", name_key(title)))
    return any(set(re.findall(r"\w+", name_key(name))) <= words for name in names if name.strip())


def find_role(store: Store, names: Sequence[str]) -> int | None:
    """The saved role for these names. The first name is the one that the user typed."""
    keys = [name_key(name) for name in names]
    if known := store.roles_of_names(keys[:1]):
        return known[0]
    # One shared name can be a coincidence ("Analyst"), two mean the same role.
    roles = store.roles_of_names(keys)
    best = max(sorted(set(roles)), key=roles.count, default=None)
    return best if best is not None and roles.count(best) >= 2 else None


def save_role(store: Store, request: ReportRequest) -> int:
    """Finds or creates the role, so all its names share the same saved ads."""
    role_id = find_role(store, request.titles)
    if role_id is None:
        role_id = store.add_role(request.target_job, request.meaning)
    store.add_role_names(role_id, [name_key(title) for title in request.titles])
    return role_id
