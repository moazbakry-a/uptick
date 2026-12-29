"""The decisions of the agent: its only memory, and the text for "How this analysis was made"."""

import json

from core.agent_tools import SEARCHES
from core.report import AnalysisStep
from core.text_tools import count_of

MOST_DECISIONS = 12
MOST_SEARCHES = 8


class DecisionLog:
    def __init__(self, decisions: list[dict]):
        self.decisions = [d for d in decisions if d["result"] is not None]
        # The step that the agent chose, but its work is not finished yet.
        self.open_step = next((d for d in decisions if d["result"] is None), None)

    @property
    def accepted(self) -> list[dict]:
        """Decisions that code did not refuse."""
        return [d for d in self.decisions if "refused" not in d["result"]]

    @property
    def refusals(self) -> list[str]:
        return [d["result"]["refused"] for d in self.decisions if "refused" in d["result"]]

    @property
    def next_number(self) -> int:
        return len(self.decisions) + 1

    @property
    def is_last(self) -> bool:
        """The last decision can only be "finish"."""
        return self.next_number == MOST_DECISIONS

    @property
    def is_full(self) -> bool:
        return self.next_number > MOST_DECISIONS

    @property
    def insights(self) -> list[dict] | None:
        """None if the agent did not finish yet."""
        return self.accepted[-1]["result"].get("insights") if self.accepted else None

    @property
    def searches_left(self) -> int:
        return MOST_SEARCHES - sum(d["tool"] in SEARCHES for d in self.accepted)

    @property
    def has_searched(self) -> bool:
        return self.searches_left < MOST_SEARCHES

    @property
    def searched_titles(self) -> list[str]:
        found = []
        for arguments in (d["arguments"] for d in self.accepted if d["tool"] in SEARCHES):
            found += arguments.get("titles") or [arguments["title"]]
        return found

    def used(self, tool: str) -> bool:
        return any(d["tool"] == tool for d in self.accepted)

    def searched_window(self, window: str) -> bool:
        """True if TheirStack was searched for ads of this age."""
        return any(d["arguments"].get("window") == window for d in self.accepted)

    def lines(self) -> list[str]:
        """The decisions as the agent sees them."""
        return [
            f"{d['number']}. {d['tool']} {_json(d['arguments'])} -> {_json(d['result'])}"
            for d in self.decisions
        ]

    def steps(self) -> list[AnalysisStep]:
        """The decisions in simple words for the user."""
        return [
            AnalysisStep(
                what=describe_step(d["tool"], d["arguments"]),
                reason=d["reason"],
                result=_describe_result(d["result"]),
            )
            for d in self.decisions
        ]


def describe_step(tool: str, arguments: dict) -> str:
    match tool, arguments:
        case "search_jsearch", {"title": title, "pages": pages}:
            return f"Search JSearch for “{title}”, {count_of(pages, 'page')}"
        case "search_theirstack", {"titles": [*titles], "window": window}:
            return f"Search TheirStack, {window} days: {', '.join(map(str, titles))}"
        case "read_ads", _:
            return "Read the new ads"
        case "read_again", {"ad_id": ad_id, "question": question}:
            return f"Read ad {ad_id} again: {question}"
        case "get_counts", _:
            return "Look at the counts"
        case "finish", _:
            return "Finish with insights"
    return "A step that the app does not understand"


def _describe_result(result: dict) -> str:
    match result:
        case {"refused": why}:
            return f"Refused. {why}"
        case {"found": found, "new": new, "cost": cost}:
            notes = [result.get("note", ""), *result.get("left out", [])]
            text = f"{count_of(found, 'ad')} found, {new} new, cost {cost}."
            return " ".join([text, *notes]).strip()
        case {"read so far": read, "matching": matching}:
            return f"{count_of(read, 'ad')} read so far. Matching: {matching['all']}."
        case {"before": before, "after": after}:
            return f"Before: {before} Now: {after}"
        case {"companies": companies, "matching": matching}:
            ads = count_of(matching["all"], "matching ad")
            return f"{ads} from {count_of(companies, 'company', 'companies')}."
        case {"insights": insights, "dropped": dropped}:
            text = f"{count_of(len(insights), 'insight')} used."
            return " ".join([text, *(f"Dropped by the code check: {why}" for why in dropped)])
    return ""


def _json(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False)
