"""Stand-ins for the three services, so the demo mode works without keys and without internet.

All ads and all answers are invented. They come from the demo folder. The stand-ins only replace
the services: every rule, every check and every number of a demo report comes from the real app.
"""

import json
import re
import time
from datetime import date, datetime, timedelta
from functools import cache
from pathlib import Path

from pydantic import BaseModel

from clients.ai import ToolCall
from clients.found_ad import FoundAd
from clients.jsearch import JSearchPage
from clients.theirstack import TheirStackPage

DEMO_FOLDER = Path(__file__).resolve().parent.parent / "demo"
PAGE = 10  # ads on one JSearch page


@cache
def _all_ads() -> list[dict]:
    lines = (DEMO_FOLDER / "ads.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


@cache
def _answers() -> dict:
    return json.loads((DEMO_FOLDER / "answers.json").read_text(encoding="utf-8"))


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def _has_phrase(text: str, phrase: str) -> bool:
    """Whole words only, and "1-3 years" is the same as "1 - 3 years"."""
    return f" {' '.join(_words(phrase))} " in f" {' '.join(_words(text))} "


def _first(line: str) -> str:
    """ "- SQL | required in 50% of the ads" -> "SQL"."""
    return line.removeprefix("- ").split(" | ")[0]


def _found_ad(ad: dict, today: date) -> FoundAd:
    """The demo ads have an age and no date, so they never become too old."""
    days = ad["days"]
    return FoundAd(
        source=ad["source"],
        source_id=ad["source_id"],
        title=ad["title"],
        company=ad["company"],
        text=ad["text"],
        country=ad["country"],
        city=ad["city"],
        posted_on=None if days is None else today - timedelta(days),
        link=ad["link"],
        publisher="Demo job board",
    )


class DemoJSearch:
    """Like the real service, it is not exact and also returns ads of other professions."""

    def __init__(self, today: date):
        self._today = today

    def search_page(
        self,
        query: str,
        country: str,
        language: str = "",
        cursor: str | None = None,
        paid_since: datetime | None = None,
    ) -> JSearchPage:
        wanted = set(_words(query.split(" in ")[0]))
        scores = {
            ad["source_id"]: len(wanted & set(_words(ad["title"])))
            for ad in _all_ads()
            if (ad["source"], ad["country"]) == ("jsearch", country)
        }
        found = [ad for ad in _all_ads() if scores.get(ad["source_id"], 0) * 2 >= len(wanted)]
        found.sort(key=lambda ad: (-scores[ad["source_id"]], ad["days"] or 0))
        start = int(cursor or 0)
        page = [_found_ad(ad, self._today) for ad in found[start : start + PAGE]]
        is_last = start + PAGE >= len(found)
        return JSearchPage(page, None if is_last else str(start + PAGE), cost=1)


class DemoTheirStack:
    """Uses the same filters as the real service. Every ad costs 1 demo credit."""

    def __init__(self, today: date, credits: int = 350):
        self._today = today
        self._credits = credits

    def credits_left(self) -> int:
        return self._credits

    def search(self, filters: dict, paid_since: datetime | None = None) -> TheirStackPage:
        found = [ad for ad in _all_ads() if self._fits(ad, filters)][: filters["limit"]]
        self._credits -= len(found)
        return TheirStackPage([_found_ad(ad, self._today) for ad in found], cost=len(found))

    def _fits(self, ad: dict, filters: dict) -> bool:
        if ad["source"] != "theirstack" or ad["days"] is None:
            return False
        newest = filters.get("posted_at_min_age_days", 0)
        levels = filters.get("job_seniority_or") or [ad["seniority"]]
        phrases = filters.get("job_description_contains_or") or [ad["title"]]
        patterns = filters.get("job_description_pattern_or", [])
        title = set(_words(ad["title"]))
        return (
            ad["country"] in filters["job_country_code_or"]
            and int(ad["source_id"]) not in filters["job_id_not"]
            and newest <= ad["days"] <= filters["posted_at_max_age_days"]
            and ad["seniority"] in levels
            and any(set(_words(name)) <= title for name in filters["job_title_or"])
            and any(_has_phrase(f"{ad['title']} {ad['text']}", phrase) for phrase in phrases)
            and all(re.search(pattern, ad["text"]) for pattern in patterns)
        )


class DemoAi:
    """Gives prepared answers. It reads nothing and decides nothing itself."""

    label = "Demo: prepared answers, no real AI"
    reader_model = agent_model = "demo"

    def __init__(self, pause: float = 0):
        self._pause = pause  # seconds for each answer, so a person can follow the progress

    def read[Answer: BaseModel](
        self, prompt: str, answer_type: type[Answer], *, step: str, strong: bool = False
    ) -> Answer:
        prepared = {
            "titles": lambda: _answers()["titles"],
            "cv_skills": lambda: _answers()["cv_skills"],
            "ad_facts": lambda: {"ads": self._ad_facts(prompt)},
            "skill_names": lambda: {"groups": _answers()["skill_names"]},
            "roadmap": lambda: {"skills": self._roadmap(prompt)},
        }
        time.sleep(self._pause)
        return answer_type.model_validate(prepared[step]())

    def _ad_facts(self, prompt: str) -> list[dict]:
        """Every demo ad has a job code. It leads to the facts that belong to the ad."""
        facts = {ad["code"]: ad["facts"] for ad in _all_ads() if ad["facts"]}
        ads = re.findall(r'<ad number="(\d+)">\n(.*?)\n</ad>', prompt, re.DOTALL)
        codes = [(number, re.search(r"Job code: (\S+)", text)[1]) for number, text in ads]
        return [{"ad": int(number), **facts[code]} for number, code in codes]

    def _roadmap(self, prompt: str) -> list[dict]:
        """The prepared topics of every skill to learn, and of the skills that they need."""
        plans = _answers()["roadmap"]
        parts = [part.partition(":\n")[2] for part in prompt.split("\n\n")]
        to_learn, known = ({_first(line) for line in part.splitlines()} for part in parts[2:4])
        waiting, items = sorted(to_learn), {}
        while waiting:
            skill = waiting.pop(0)
            if skill not in items:
                items[skill] = {"skill": skill, **plans[skill]}
                waiting += [other for other in plans[skill]["depends_on"] if other not in known]
        return list(items.values())

    def choose_tool(self, instructions: str, situation: str, tools: list[dict]) -> ToolCall:
        """Follows a prepared plan. It stops searching when 50 ads match, like the real agent."""
        time.sleep(self._pause)
        plan = _answers()["agent"]
        decisions, now = situation.split("\nNow:\n")
        done = re.findall(r"^\d+\. (\w+)", decisions, re.MULTILINE)
        enough = int(re.search(r"matching ads: (\d+)", now)[1]) >= 50 and "ads to read: 0" in now
        can_count = "get_counts" in {tool["name"] for tool in tools}
        if "get_counts" in done or not can_count:
            return ToolCall("finish", {**plan["finish"], "insights": self._insights(now)})
        if (enough and "read_ads" in done) or len(done) >= len(plan["steps"]):
            return ToolCall("get_counts", plan["get_counts"])
        name, arguments = plan["steps"][len(done)]
        return ToolCall(name, arguments)

    def _insights(self, table: str) -> list[dict]:
        """Adds the numbers of the ads that contain all skills of an insight."""
        ads = {
            int(number): {skill.lstrip("+") for skill in skills.split(", ")}
            for number, skills in re.findall(r"^#(\d+) \|.*\| (.+)$", table, re.MULTILINE)
        }
        return [
            {**insight, "ad_ids": [ad for ad, found in ads.items() if found >= set(skills)]}
            for insight in _answers()["insights"]
            if (skills := insight["skills"])
        ]
