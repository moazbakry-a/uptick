"""Does the agent find more matching ads than the fixed search?

python -m tests.evaluation.compare_agent --cv private/my_cv.pdf --job "QA Engineer" \\
    --country EG --level entry --max-credits 50
python -m tests.evaluation.compare_agent --continue 7     continues after a break
python -m tests.evaluation.compare_agent --demo

Both searches start with the same saved ads and make a normal report. The second one does not pay
again for the ads that the first one bought: they count for free if they fit its own search.
"""

import argparse
import sys
from dataclasses import dataclass

from clients.errors import ServiceError
from core.ad_filter import ENOUGH
from core.ad_pool import Progress
from core.collect import JSEARCH, THEIRSTACK
from core.pipeline import App, ReportOrder
from core.report import ReportData
from core.text_tools import count_of
from core.titles import save_role
from run_report import add_options, may_start, open_app, prepare_order


@dataclass(frozen=True)
class Outcome:
    """What one way of searching brought. An ad matches if the job, the level and the age fit."""

    report_id: int
    saved_before: int
    new_ads: int  # 0-90 days
    older_ads: int  # 91-180 days
    searches: int
    requests: int  # JSearch
    credits: int  # TheirStack ads, also the ones that the other search had paid for

    @property
    def matching(self) -> int:
        return self.new_ads + self.older_ads


def start(app: App, order: ReportOrder) -> int:
    """Saves the order. Returns the number of the first report, the one of the fixed search."""
    role_id = save_role(app.store, order.request)
    ads = [ad.id for ad in app.store.ads_of_role(role_id, order.request.country)]
    return app.start(order.model_copy(update={"mode": "fixed", "start_ads": ads}))


def compare(app: App, number: int, progress: Progress = print) -> tuple[Outcome, Outcome]:
    """Runs the fixed search and then the agent. After a break, it continues both reports."""
    fixed = _order(app, number)
    progress("--- Fixed search ---")
    first = _outcome(app, number, fixed, progress)
    agent = fixed.model_copy(update={"mode": "agent"})
    progress("--- Agent ---")
    later = [saved.id for saved in app.store.reports() if saved.id > number]
    started = [one for one in later if _order(app, one) == agent]  # before a break
    second = min(started) if started else app.start(agent)
    return first, _outcome(app, second, agent, progress)


def _order(app: App, number: int) -> ReportOrder | None:
    saved = app.store.report(number)
    return ReportOrder.model_validate(saved.request) if saved else None


def _outcome(app: App, report_id: int, order: ReportOrder, progress: Progress) -> Outcome:
    report: ReportData = app.report(report_id) or app.run(report_id, progress)
    start_ads = set(order.start_ads)
    matching = [ad for ad in report.ads if ad.group.startswith("target")]
    searches = app.store.searches_of_report(report_id)
    theirstack = {ad for s in searches if s["source"] == THEIRSTACK for ad in s["ad_ids"]}
    return Outcome(
        report_id=report_id,
        saved_before=sum(ad.id in start_ads for ad in matching),
        new_ads=sum(ad.group == "target new" for ad in matching),
        older_ads=sum(ad.group == "target older" for ad in matching),
        searches=len(searches),
        requests=sum(s["cost"] for s in searches if s["source"] == JSEARCH),
        credits=len(theirstack - start_ads),
    )


def verdict(fixed: Outcome, agent: Outcome) -> str:
    """The honest answer in one sentence."""
    difference = agent.matching - fixed.matching
    more = count_of(abs(difference), "more matching ad")
    if difference > 0:
        return f"The agent found {more}."
    if difference < 0:
        return f"The agent is not better for this job: the fixed search found {more}."
    return "The agent is not better for this job: both found the same number of matching ads."


def as_markdown(fixed: Outcome, agent: Outcome, order: ReportOrder) -> str:
    request = order.request
    rows = [
        ("Matching ads", "matching"),
        ("- of these, 0-90 days old", "new_ads"),
        ("- of these, 91-180 days old", "older_ads"),
        ("- of these, saved before the comparison", "saved_before"),
        ("Searches", "searches"),
        ("JSearch requests (a page of the last 24 hours is free)", "requests"),
        ("TheirStack credits, if it ran alone", "credits"),
        ("Number of the report", "report_id"),
    ]
    lines = [
        f"# Agent and fixed search: {request.target_job}, {request.level.label}, {request.country}",
        "",
        f"**{verdict(fixed, agent)}**",
        "",
        "| | Fixed search | Agent |",
        "| --- | --- | --- |",
        *(f"| {name} | {getattr(fixed, key)} | {getattr(agent, key)} |" for name, key in rows),
    ]
    if min(fixed.matching, agent.matching) >= ENOUGH:
        lines += [
            "",
            f"Both reached the goal of {ENOUGH} matching ads. The agent stops there, so compare"
            " also the requests and credits.",
        ]
    if agent.credits > request.max_credits:
        lines += [
            "",
            f"This is not a fair result. Alone, the agent could buy only {request.max_credits} ads."
            " Use a higher limit for both.",
        ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    add_options(parser, max_credits=50)
    parser.add_argument("--continue", dest="number", type=int)
    options = parser.parse_args()
    app, folder = open_app(options)
    if app is None:
        return 1
    try:
        number = options.number
        if number is None:
            order = prepare_order(app, options)
            if order is None or not may_start(app, order, options, reports=2):
                return 1
            number = start(app, order)
            print(f"The comparison starts. Continue after a break: --continue {number}")
        order = _order(app, number)
        if order is None or order.mode != "fixed" or order.start_ads is None:
            print(f"Report {number} is not the start of a comparison.")
            return 1
        text = as_markdown(*compare(app, number), order)
    except ServiceError as error:
        print(f"{error}\nEverything until here is saved. You can continue later.")
        return 1
    path = folder / "evaluation" / "agent_and_fixed_search.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"\n{text}\nSaved: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
