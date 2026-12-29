"""The test of an AI model on the AI model page."""

import copy
import json

import pytest

from clients.ai import ToolCall
from clients.demo import DEMO_FOLDER
from clients.errors import BadAnswer
from core.model_test import CALLS, check_models

ADS = json.loads((DEMO_FOLDER / "model_test.json").read_text(encoding="utf-8"))
EMPTY = {"match_quote": "", "parts": [], "junior_signs": [], "senior_signs": []}


def right_answer():
    return [
        {
            "ad": number,
            "match": "target",
            **EMPTY,
            "requirements": [
                {"name": name, "type": "tool_or_skill", "required": required, "level_words": "",
                 "quote": next(line[2:] for line in ad["text"].splitlines()
                               if name.lower() in line.lower() and line.startswith("•")),
                 "part": "all"}
                for name, required in ad["skills"].items()
            ],
        }
        for number, ad in enumerate(ADS, 1)
    ]  # fmt: skip


class FakeAi:
    def __init__(self, ads, tool="say_hello"):
        self.ads, self.tool, self.prompts, self.calls = ads, tool, [], 0

    def read(self, prompt, answer_type, *, step, strong=False):
        self.calls += 1
        self.prompts.append(prompt)
        if self.ads is None:
            raise BadAnswer("No JSON.")
        return answer_type.model_validate({"ads": self.ads})

    def choose_tool(self, instructions, situation, tools):
        self.calls += 1
        return ToolCall(self.tool, {})


def test_a_good_model():
    ai = FakeAi(right_answer())
    result = check_models(ai)
    assert (result.found, result.total, result.problems) == (15, 15, [])
    assert result.is_good and result.text == "15 of 15 skills are right. This works well."
    assert ai.calls == CALLS


def test_the_model_must_understand_other_names_for_nice_to_have():
    """The test ads call it "Good to have", "Extra points" and "Bonus"."""
    text = "".join(ad["text"] for ad in ADS)
    assert all(name in text for name in ("Good to have:", "Extra points:", "Bonus:"))
    answer = right_answer()
    for ad in answer:
        for item in ad["requirements"]:
            item["required"] = True
    result = check_models(FakeAi(answer))
    assert (result.found, result.is_good) == (8, False)
    assert "Docker: it is only a plus" in result.problems


def test_an_invented_sentence_is_not_accepted():
    answer = copy.deepcopy(right_answer())
    answer[0]["requirements"][0]["quote"] = "SQL is the most important thing"
    result = check_models(FakeAi(answer))
    assert (result.found, result.problems) == (14, ["SQL: not found"])


@pytest.mark.parametrize("ads", [None, []])
def test_a_model_that_gives_no_useful_answer(ads):
    result = check_models(FakeAi(ads))
    assert (result.found, result.is_good) == (0, False)
    assert "Better choose another model" in result.text


def test_a_model_that_cannot_choose_tools():
    result = check_models(FakeAi(right_answer(), tool=""))
    assert not result.is_good
    assert "can't choose tools" in result.text


def test_the_test_sends_only_invented_ads():
    ai = FakeAi(right_answer())
    check_models(ai)
    (prompt,) = ai.prompts
    assert "Blue Lamp" in prompt and "$" not in prompt
    for ad in ADS:
        assert all(name.lower() in ad["text"].lower() for name in ad["skills"])
