"""Market analyst agent: a simple loop with function calling, without an agent framework.

The AI chooses the next step. Code checks it, adds the market and the level, and keeps all limits.
Every step is saved before its work starts, and its result is saved after it. The situation for the
AI is written again from these saved steps. So the agent can stop at any moment, for example at a
daily limit, and continue on the next day.
"""

import re
from collections import Counter
from contextlib import nullcontext

from pydantic import ValidationError

from core.ad_filter import ENOUGH, JudgedAd
from core.ad_pool import AdPool, Progress
from core.agent_log import MOST_SEARCHES, DecisionLog, describe_step
from core.agent_tools import (
    SEARCHES,
    TOOLS,
    Finish,
    GetCounts,
    ReadAds,
    ReadAgain,
    SearchJSearch,
    SearchTheirStack,
    describe,
)
from core.ask import Ask
from core.collect import (
    ALREADY_DONE,
    JSEARCH,
    NEW,
    OLDER,
    SOURCE_NAMES,
    THEIRSTACK,
    Collector,
    SearchResult,
)
from core.insights import FEWEST_ADS, Insight, WrongInsight, check_insight, market_table
from core.level_rules import title_levels
from core.markets import COUNTRIES, country_name
from core.prompts import load_prompt
from core.text_tools import name_key, normalize, shorten
from core.titles import title_matches
from db.store import Store

_COUNTRY = re.compile(rf"\b(?:{'|'.join(map(re.escape, COUNTRIES.values()))}|USA|UK|UAE)\b", re.I)
_NO_INSIGHT = "No insight can be used."


class Refused(Exception):
    """A step that is not allowed. The message explains the rule to the agent."""


class MarketAgent:
    def __init__(
        self,
        ask: Ask,
        pool: AdPool,
        store: Store,
        report_id: int,
        collector: Collector | None = None,
        progress: Progress = print,
    ):
        """Without a collector, the agent can't search. It only studies the saved ads."""
        self._ask = ask
        self._pool = pool
        self._store = store
        self._report_id = report_id
        self._collector = collector
        self._progress = progress
        self._request = pool.request
        self._prompt = load_prompt("agent")

    # --- The loop -------------------------------------------------------------------------

    def run(self) -> list[Insight]:
        """Works until the agent finishes or all decisions are used."""
        if self._collector is None and self._matching()["all"] < FEWEST_ADS:
            return []  # there is nothing to study, so the free AI calls are not used
        while True:
            log = DecisionLog(self._store.decisions(self._report_id))
            if log.open_step:
                self._work(log)
            elif log.insights is not None:
                return [Insight(**insight) for insight in log.insights]
            elif log.is_full:
                return []
            else:
                self._decide(log)

    def _decide(self, log: DecisionLog) -> None:
        """The AI chooses the next step. After a break, it is not asked for this step again."""
        self._progress(f"The agent plans step {log.next_number}")
        call = self._ask.for_tool(self._prompt, self.situation(log), describe(self._allowed(log)))
        arguments = dict(call.arguments)
        reason = shorten(str(arguments.pop("reason", "")), 200)
        self._store.add_decision(self._report_id, log.next_number, call.name, arguments, reason)

    def _work(self, log: DecisionLog) -> None:
        """Code runs or refuses the open step."""
        tool, arguments = log.open_step["tool"], log.open_step["arguments"]
        # A search is saved together with its result. So after a break we have both or none, and
        # the step can be done again. The other steps save every AI answer immediately.
        with self._store.together() if tool in SEARCHES else nullcontext():
            try:
                if tool not in TOOLS:
                    raise Refused("Choose one of the tools.")
                step = TOOLS[tool].model_validate(arguments)
                arguments = step.model_dump(exclude={"reason"})
                self._progress(f"Step {log.next_number}: {describe_step(tool, arguments)}")
                result = self._run(step, log)
            except ValidationError:
                result = {"refused": "The arguments of this tool are wrong or not complete."}
            except Refused as refusal:
                result = {"refused": str(refusal)}
            self._store.finish_decision(self._report_id, log.next_number, arguments, result)

    def _allowed(self, log: DecisionLog) -> list[str]:
        """Only the tools that make sense now."""
        if log.is_last:
            return ["finish"]
        if self._collector is None:
            return ["read_again", "finish"]
        return [name for name in TOOLS if log.searches_left or name not in SEARCHES]

    def _run(self, step, log: DecisionLog) -> dict:
        match step:
            case SearchJSearch():
                return self._search_jsearch(step, log)
            case SearchTheirStack():
                return self._search_theirstack(step, log)
            case ReadAds():
                read = self._pool.read_new(self._progress)
                return {"read so far": read, "matching": self._matching()}
            case ReadAgain():
                return self._read_again(step, log)
            case GetCounts():
                return self._counts(log)
            case Finish():
                return self._finish(step, log)

    # --- Searching ------------------------------------------------------------------------

    def _search_jsearch(self, step: SearchJSearch, log: DecisionLog) -> dict:
        self._check_search(JSEARCH, log)
        title = self._check_title(step.title, log)
        language = step.language.lower() if re.fullmatch(r"[a-zA-Z]{2}", step.language) else None
        return _search_result(self._collector.search_jsearch(title, step.pages, language))

    def _search_theirstack(self, step: SearchTheirStack, log: DecisionLog) -> dict:
        self._check_search(THEIRSTACK, log)
        if step.window == OLDER and (why := self._why_not_older(log)):
            raise Refused(why)
        titles, left_out = [], []
        for title in step.titles:
            try:
                titles.append(self._check_title(title, log))
            except Refused as refusal:
                left_out.append(str(refusal))
        if not titles:
            raise Refused(" ".join(left_out) or "Give at least one title.")
        result = _search_result(self._collector.search_theirstack(titles, step.window))
        return {**result, "left out": left_out} if left_out else result

    def _check_search(self, source: str, log: DecisionLog) -> None:
        if self._collector is None:
            raise Refused("The user wants to use only the saved ads.")
        if not log.searches_left:
            raise Refused(f"All {MOST_SEARCHES} searches are used. Look at the counts and finish.")
        if not self._collector.left(source):
            limit = f"The {SOURCE_NAMES[source]} limit of this report is reached."
            raise Refused(self._collector.unavailable.get(source, limit))

    def _check_title(self, title: str, log: DecisionLog) -> str:
        """A title may not change the level, the market or a choice of the user."""
        request = self._request
        title = shorten(normalize(title.replace(",", " ")), 80)
        if name_key(title) in map(name_key, request.titles):
            return title
        if len(re.findall(r"[^\W\d_]", title)) < 2:
            raise Refused("The title is empty.")
        if title_levels(title, (request.target_job, *request.titles)) - {request.level}:
            raise Refused(f"“{title}” names another level. It is always {request.level.label}.")
        if _COUNTRY.search(title):
            raise Refused(f"“{title}” names a country. The app adds the market itself.")
        if not title_matches(title, request.titles):
            if title_matches(title, request.removed_titles):
                raise Refused(f"The user removed the job title “{title}”.")
            if title_matches(title, request.related_titles) and (why := self._why_no_related(log)):
                raise Refused(f"“{title}” is a related job. {why}")
        return title

    def _why_not_older(self, log: DecisionLog) -> str | None:
        """Ads from 91-180 days are allowed only if 0-90 days gave fewer than 50 ads."""
        if not log.searched_window(NEW):
            return "Search TheirStack for 0-90 days first."
        if self._pool.unread("new"):
            return "Read the new ads first. Then we know if there are enough of them."
        if self._matching()["0-90 days"] >= ENOUGH:
            return f"There are already {ENOUGH} or more matching ads from the last 90 days."
        return None

    def _why_no_related(self, log: DecisionLog) -> str | None:
        """Related jobs are the last option."""
        if self._matching()["all"] >= ENOUGH:
            return f"There are already {ENOUGH} or more matching ads."
        if self._collector.left(THEIRSTACK) and not log.searched_window(OLDER):
            return "Search TheirStack for 91-180 days first."
        if not log.has_searched or self._pool.waiting():
            return "Search the names of the job and read the ads first."
        return None

    # --- Reading and counting -------------------------------------------------------------

    def _read_again(self, step: ReadAgain, log: DecisionLog) -> dict:
        jobs = {job.id: job for job in self._pool.jobs()}
        if step.ad_id not in jobs:
            raise Refused(f"There is no ad with the number {step.ad_id}.")
        question = step.model_dump(exclude={"reason"})
        if any(question == decision["arguments"] for decision in log.accepted):
            raise Refused("You asked the same question before.")
        before = self._judged(step.ad_id)
        self._pool.reader.read_again(jobs[step.ad_id].main, step.question)
        return {"before": before.reason, "after": self._judged(step.ad_id).reason}

    def _judged(self, ad_id: int) -> JudgedAd:
        return next(ad for ad in self._pool.selection().ads if ad.job.id == ad_id)

    def _counts(self, log: DecisionLog) -> dict:
        used = self._pool.selection().used
        skills = [skill for skill in self._pool.skills(used) if skill.type == "tool_or_skill"]
        return {
            "matching": self._matching(),
            "sources": dict(Counter(SOURCE_NAMES[ad.source] for one in used for ad in one.job.all)),
            "companies": len({ad.job.company for ad in used}),
            "top skills": {skill.name: len(skill.mentions) for skill in skills[:10]},
            "left": self._left(log),
        }

    def _matching(self) -> dict[str, int]:
        groups = Counter(ad.group for ad in self._pool.selection().used)
        return {
            "all": groups.total(),
            "0-90 days": groups["target new"],
            "91-180 days": groups["target older"],
            "related jobs": groups["related new"] + groups["related older"],
        }

    def _left(self, log: DecisionLog) -> dict[str, int]:
        return {
            "searches": log.searches_left,
            "JSearch requests": self._collector.left(JSEARCH),
            "TheirStack credits": self._collector.left(THEIRSTACK),
        }

    # --- Finishing ------------------------------------------------------------------------

    def _finish(self, step: Finish, log: DecisionLog) -> dict:
        self._pool.read_new(self._progress)
        if not log.is_last and (option := self._untried(log)):
            raise Refused(f"There is an option that you did not try yet: {option}.")
        used = self._pool.selection().used
        self._pool.skills(used)
        insights: dict[tuple, Insight] = {}
        dropped = []
        for draft in step.insights:
            try:
                insight = check_insight(draft, used, self._pool.names.table())
                insights.setdefault(tuple(insight.skills), insight)
            except WrongInsight as problem:
                dropped.append(f"“{shorten(draft.text, 80)}” {problem}")
        had_a_chance = log.is_last or any(_NO_INSIGHT in text for text in log.refusals)
        if not insights and len(used) >= FEWEST_ADS and not had_a_chance:
            raise Refused(" ".join([_NO_INSIGHT, *dropped, "Please correct your insights."]))
        return {"insights": [i.model_dump() for i in insights.values()], "dropped": dropped}

    def _untried(self, log: DecisionLog) -> str | None:
        """An allowed option that is still open, if more ads are needed."""
        if self._collector is None or not log.searches_left:
            return None
        jsearch, theirstack = self._collector.left(JSEARCH), self._collector.left(THEIRSTACK)
        if not (jsearch or theirstack):
            return None
        if not log.has_searched:
            return "a new search, because the user asked for one"
        if self._matching()["all"] >= ENOUGH:
            return None
        if jsearch and not log.used("search_jsearch"):
            return "search_jsearch"
        for window in (NEW, OLDER):
            if theirstack and not log.searched_window(window):
                return f"search_theirstack for {window} days"
        related = self._request.related_titles
        if related and not any(title_matches(t, related) for t in log.searched_titles):
            return f"the related jobs ({', '.join(related)})"
        return None

    # --- What the agent sees --------------------------------------------------------------

    def situation(self, log: DecisionLog) -> str:
        """Everything that the agent knows. It has no other memory."""
        request, selection = self._request, self._pool.selection()
        lines = [
            f"Target job: {request.target_job}. {request.meaning}",
            f"Level: {request.level.label}, {request.level.years}. "
            f"Market: {country_name(request.country)}. Both are fixed.",
            f"Names of this job: {', '.join(request.titles)}",
            f"Related jobs: {', '.join(request.related_titles) or 'none'}",
        ]
        if request.removed_titles:
            lines.append(f"Names that the user removed: {', '.join(request.removed_titles)}")
        lines += ["", "Your decisions so far:", *(log.lines() or ["none"])]

        total, *groups = self._matching().items()
        parts = ", ".join(f"{name}: {count}" for name, count in groups)
        lines += ["", "Now:", f"- matching ads: {total[1]} ({parts})"]
        lines.append(f"- ads to read: {len(self._pool.waiting())}")
        excluded = [ad.reason.split(":")[0].rstrip(".") for ad in selection.ads if not ad.used]
        lines += [f"- not used: {n} x {why}" for why, n in Counter(excluded).most_common(6)]
        unclear = [ad for ad in selection.ads if "could not find out" in ad.reason]
        lines += [f"- unclear ad #{ad.job.id}: {ad.job.main.title}" for ad in unclear[:3]]
        if self._collector:
            lines += self._search_lines(log)
        lines.append(
            "- this is your last decision, so finish now" if log.is_last
            else f"- decision {log.next_number} is next"
        )  # fmt: skip
        if self._collector is None or log.used("get_counts"):
            self._pool.skills(selection.used)
            lines += ["", market_table(selection.used, self._pool.names.table())]
        return "\n".join(lines)

    def _search_lines(self, log: DecisionLog) -> list[str]:
        """What every search brought, what is left and what is allowed."""
        jobs = {copy.id: ad for ad in self._pool.selection().ads for copy in ad.job.all}
        lines = []
        for search in self._store.searches_of_report(self._report_id):
            found = {jobs[ad_id].job.id: jobs[ad_id] for ad_id in search["ad_ids"] if ad_id in jobs}
            used = sum(ad.used for ad in found.values())
            name = f"{SOURCE_NAMES[search['source']]}, {search['query']}"
            lines.append(f"- result of {name}: {len(found)} different jobs, {used} of them match")
        lines.append("- left: " + ", ".join(f"{n} {name}" for name, n in self._left(log).items()))
        lines += [f"- not available: {reason}" for reason in self._collector.unavailable.values()]
        lines.append(f"- 91-180 days: {self._why_not_older(log) or 'allowed'}")
        lines.append(f"- related jobs: {self._why_no_related(log) or 'allowed'}")
        return lines


def _search_result(search: SearchResult) -> dict:
    if search is ALREADY_DONE:
        raise Refused(search.note)
    result = {"found": search.found, "new": search.new, "cost": search.cost}
    return {**result, "note": search.note} if search.note else result
