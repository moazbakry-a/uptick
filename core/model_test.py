"""A small test for an AI model, before the user makes a report with it.

It sends three invented ads and never the CV. The model reads them with the real prompt, and code
compares the result with the right answers. Then the second model has to choose a tool.
"""

import json
from dataclasses import dataclass

from clients.ai import AiClient, tool
from clients.demo import DEMO_FOLDER
from clients.errors import BadAnswer
from core.ad_reader import AdsAnswer, check_ad
from core.prompts import load_prompt
from core.text_tools import name_key
from db.store import SavedAd

CALLS = 2
ENOUGH = 0.8  # share of the skills


@dataclass(frozen=True)
class TestResult:
    __test__ = False  # this is not a pytest class

    found: int
    total: int
    problems: list[str]
    can_choose: bool

    @property
    def is_good(self) -> bool:
        return self.can_choose and self.found >= ENOUGH * self.total

    @property
    def text(self) -> str:
        reading = f"{self.found} of {self.total} skills are right."
        if not self.can_choose:
            return f"{reading} The second model can't choose tools, so it can't plan the search."
        return f"{reading} {'This works well.' if self.is_good else 'Better choose another model.'}"


def check_models(ai: AiClient) -> TestResult:
    """Uses two calls. Errors of the service go to the caller."""
    ads = json.loads((DEMO_FOLDER / "model_test.json").read_text(encoding="utf-8"))
    try:
        answers = {facts.ad: facts for facts in ai.read(_prompt(ads), AdsAnswer, step="test").ads}
    except BadAnswer:
        answers = {}
    problems = []
    for number, ad in enumerate(ads, 1):
        found = {}
        if number in answers:
            saved = SavedAd(number, "", "", "", ad["title"], "", ad["text"], "", None, None, "", "")
            for item in check_ad(answers[number], saved).requirements:
                found[name_key(item.name)] = item.required
        for skill, required in ad["skills"].items():
            if (problem := _problem(skill, required, found)) is not None:
                problems.append(problem)
    total = sum(len(ad["skills"]) for ad in ads)
    return TestResult(total - len(problems), total, problems, _can_choose(ai))


def _prompt(ads: list[dict]) -> str:
    texts = (
        f'<ad number="{number}">\nTitle: {ad["title"]}\n{ad["text"]}\n</ad>'
        for number, ad in enumerate(ads, 1)
    )
    return load_prompt("ad_facts").fill(
        target_job="QA Engineer",
        meaning="Tests software and finds bugs before the users do.",
        titles="QA Engineer, Software Tester, QA Analyst",
        related="none",
        question="",
        ads="\n\n".join(texts),
    )


def _problem(skill: str, required: bool, found: dict[str, bool]) -> str | None:
    words = set(name_key(skill).split())
    is_required = next((r for name, r in found.items() if words <= set(name.split())), None)
    if is_required is None:
        return f"{skill}: not found"
    if is_required != required:
        return f"{skill}: it is {'required' if required else 'only a plus'}"
    return None


def _can_choose(ai: AiClient) -> bool:
    hello = tool("say_hello", "Says hello.", {"name": {"type": "string"}}, ["name"])
    call = ai.choose_tool("Always use a tool.", "Say hello to Sara.", [hello])
    return call.name == "say_hello"
