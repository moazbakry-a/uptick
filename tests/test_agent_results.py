"""Insights, breaks, saved ads and the comparison with the fixed search."""

from dataclasses import replace

import pytest

from clients.errors import LimitReached
from core.agent_log import MOST_DECISIONS
from core.collect import THEIRSTACK
from core.pipeline import ReportOrder, demo_app
from tests.evaluation.compare_agent import Outcome, as_markdown, compare, start, verdict
from tests.fake_market import (
    COUNTS,
    CV,
    ENOUGH_NEW,
    ENTRY,
    FINISH,
    IDEA,
    NEW,
    OLDER,
    READ,
    RELATED_JOB,
    REQUEST,
    SEARCH,
    SENIOR,
    FakeSites,
    Run,
    call,
)
from tests.helpers import TODAY, make_report

# --- Finishing and insights ---------------------------------------------------------------


def test_finish_is_refused_while_an_option_is_open(run):
    result = run(
        FakeSites(), FINISH, SEARCH, FINISH, NEW, FINISH, OLDER, FINISH, RELATED_JOB, FINISH
    )
    texts = result.go().refusals
    assert [text.rsplit(": ", 1)[1] for text in texts] == [
        "a new search, because the user asked for one.",
        "search_theirstack for 0-90 days.",
        "search_theirstack for 91-180 days.",
        "the related jobs (Support Engineer).",
    ]


def test_finish_reads_new_ads_first(run):
    result = run(FakeSites(ENOUGH_NEW), NEW, FINISH).go()
    assert result.report.ads_used == 55
    assert result.report.insights[0].ad_ids == list(range(1, 56))
    assert result.report.insights[0].found_in == "100% of the ads"


def test_wrong_insights_get_one_more_chance(run):
    wrong = call("finish", insights=[{**IDEA, "text": "55 ads want Selenium and Java."}])
    result = run(FakeSites(ENOUGH_NEW), NEW, READ, wrong, FINISH).go()
    assert "No insight can be used." in result.refusals[0]
    assert "contains a number (“5”)" in result.refusals[0]
    assert len(result.report.insights) == 1


def test_the_report_is_made_without_insights_if_all_are_wrong(run):
    wrong = call("finish", insights=[{**IDEA, "ad_ids": [1]}])
    result = run(FakeSites(ENOUGH_NEW), NEW, READ, wrong).go()
    assert result.report.insights == []
    assert len(result.log.decisions) == 4
    assert "Dropped by the code check" in result.report.steps[-1].result


def test_the_same_insight_is_shown_only_once(run):
    twice = call("finish", insights=[IDEA, {**IDEA, "text": "Java goes with Selenium."}])
    assert len(run(FakeSites(ENOUGH_NEW), NEW, twice).go().report.insights) == 1


# --- Reading again ------------------------------------------------------------------------


def test_an_ad_can_be_read_again_with_a_question(run):
    sites = FakeSites(("jsearch", "QA Engineer", SENIOR, 1, 10))
    question = call("read_again", ad_id=1, question="Is this really for seniors?")
    result = run(sites, SEARCH, READ, question, question, NEW, OLDER, RELATED_JOB, FINISH)
    read = result.agent.read
    prompts = []
    result.agent.read = lambda prompt, *args, **more: (
        prompts.append(prompt), read(prompt, *args, **more))[1]  # fmt: skip
    result.go()
    assert result.refusals == ["You asked the same question before."]
    assert sum("Is this really for seniors?" in prompt for prompt in prompts) == 1


# --- What the agent sees, breaks and saved ads --------------------------------------------


def test_the_agent_sees_no_ad_texts_and_nothing_about_the_cv(run):
    result = run(FakeSites(ENOUGH_NEW), NEW, READ, COUNTS, FINISH)
    result.go()
    first, *_, last = result.agent.situations
    assert "matching ads: 0" in first
    assert "Skills in the matching ads" not in first  # get_counts opens the table
    assert "#1 | new | Company 1000 | Selenium, Java" in last
    for situation in result.agent.situations:
        assert ENTRY not in situation
        assert "CV" not in situation


def test_the_agent_continues_after_the_daily_limit(run):
    result = run(FakeSites(ENOUGH_NEW), NEW, READ, FINISH)
    choose = result.agent.choose_tool

    def limit_after_two(*args):
        if len(result.agent.situations) == 2:
            result.agent.limit = LimitReached("The free daily limit is used up.")
        return choose(*args)

    result.agent.choose_tool = limit_after_two
    with pytest.raises(LimitReached):
        result.go()
    assert result.store.report(result.report_id).status == "paused"
    requests = len(result.sites.requests)

    result.agent.limit, result.agent.choose_tool = None, choose
    result.go()
    assert [d["tool"] for d in result.log.decisions] == ["search_theirstack", "read_ads", "finish"]
    assert len(result.sites.requests) == requests  # nothing is searched or paid twice
    assert result.report.ads_used == 55


def test_with_saved_ads_the_agent_only_writes_insights(run):
    result = run(FakeSites(ENOUGH_NEW), NEW, READ, FINISH).go()
    requests = len(result.sites.requests)
    result.agent.decisions = [SEARCH, FINISH]
    order = ReportOrder(request=REQUEST, cv=CV, mode="saved")
    saved_id = result.app.start(order)
    report = result.app.run(saved_id, lambda message: None)
    assert result.agent.tools[-1] == {"read_again", "finish"}
    assert "Skills in the matching ads" in result.agent.situations[-1]
    assert len(result.sites.requests) == requests
    assert result.store.decisions(saved_id)[0]["result"] == {
        "refused": "The user wants to use only the saved ads."
    }
    assert len(report.insights) == 1


def test_without_saved_ads_no_ai_call_is_used(run):
    result = run(FakeSites(), FINISH)
    order = ReportOrder(request=REQUEST, cv=CV, mode="saved")
    report = result.app.run(result.app.start(order), lambda message: None)
    assert report.ads_used == 0
    assert result.agent.situations == []


# --- Comparison with the fixed search -----------------------------------------------------


def compare_now(app):
    return compare(app, start(app, ReportOrder(request=REQUEST, cv=CV)), lambda message: None)


def test_both_searches_start_with_the_same_ads(run):
    sites = FakeSites(
        ("jsearch", "QA Engineer", ENTRY, 12, 10), ("theirstack", "QA Engineer", ENTRY, 20, 10)
    )
    same_searches = run(sites, SEARCH, NEW, READ, OLDER, RELATED_JOB, FINISH)
    fixed, agent = compare_now(same_searches.app)
    for one in (fixed, agent):
        assert (one.matching, one.saved_before, one.credits) == (32, 0, 20)
    assert verdict(fixed, agent).endswith("both found the same number of matching ads.")

    store = same_searches.store
    costs = [
        sum(s["cost"] for s in store.searches_of_report(one.report_id) if s["source"] == THEIRSTACK)
        for one in (fixed, agent)
    ]
    assert costs == [20, 0]  # the ads were bought only once

    again = compare_now(same_searches.app)
    assert [one.saved_before for one in again] == [32, 32]


def test_the_comparison_continues_after_a_break(tmp_path):
    """The daily limit stops the agent. On the next day, the fixed search is not repeated."""
    sites = FakeSites(
        ("jsearch", "QA Engineer", ENTRY, 12, 10), ("theirstack", "QA Engineer", ENTRY, 20, 10)
    )
    steps = (SEARCH, NEW, READ, OLDER, RELATED_JOB, FINISH)
    normal, stopped = Run(tmp_path / "1", sites, *steps), Run(tmp_path / "2", sites, *steps)
    result = compare_now(normal.app)
    all_requests = len(sites.requests)

    number = start(stopped.app, ReportOrder(request=REQUEST, cv=CV))
    stopped.app.start(ReportOrder(request=REQUEST, cv=CV, mode="saved"))  # it changes nothing
    stopped.agent.limit = LimitReached("The daily limit is used up.")
    with pytest.raises(LimitReached):
        compare(stopped.app, number, lambda message: None)
    stopped.agent.limit = None
    for _ in range(2):  # the second time, both reports are finished and only read
        fixed, agent = compare(stopped.app, number, lambda message: None)
        assert (fixed.report_id, agent.report_id) == (number, number + 2)
        assert (fixed, replace(agent, report_id=number + 1)) == result
    assert len(sites.requests) == 2 * all_requests


def test_a_better_title_makes_the_agent_better(run):
    sites = FakeSites(
        ("jsearch", "QA Engineer", ENTRY, 10, 10), ("jsearch", "Testing Specialist", ENTRY, 7, 10)
    )
    better = call("search_jsearch", title="Testing Specialist", pages=1)
    result = run(sites, SEARCH, better, NEW, READ, OLDER, RELATED_JOB, FINISH)
    fixed, agent = compare_now(result.app)
    assert (fixed.matching, agent.matching) == (10, 17)
    assert verdict(fixed, agent) == "The agent found 7 more matching ads."
    assert verdict(agent, fixed) == (
        "The agent is not better for this job: the fixed search found 7 more matching ads."
    )


def test_the_comparison_says_if_the_limit_made_it_unfair():
    fixed = Outcome(1, 0, 50, 0, 3, 5, 50)
    agent = Outcome(2, 0, 80, 0, 3, 5, 90)
    request = REQUEST.model_copy(update={"max_credits": 50})
    text = as_markdown(fixed, agent, ReportOrder(request=request, cv=CV))
    assert "Both reached the goal of 50 matching ads." in text
    assert "This is not a fair result. Alone, the agent could buy only 50 ads." in text
    assert "not a fair result" not in as_markdown(fixed, fixed, ReportOrder(request=request, cv=CV))


# --- The demo agent -----------------------------------------------------------------------


def test_the_demo_report_with_the_agent(tmp_path):
    report = make_report(demo_app(tmp_path, TODAY), mode="agent")
    assert report.ads_used >= 50
    assert len(report.steps) <= MOST_DECISIONS
    assert len(report.insights) == 3
    assert "Dropped by the code check: “Half of all employers" in report.steps[-1].result
    skills = {s.name: {mention.ad_id for mention in s.market.mentions} for s in report.skills}
    for insight in report.insights:
        assert len(insight.ad_ids) >= 3
        assert all(set(insight.ad_ids) <= skills[name] for name in insight.skills)


def test_the_demo_agent_searches_again_if_the_user_wants_it(tmp_path):
    app = demo_app(tmp_path, TODAY)
    make_report(app, mode="agent")
    again = make_report(app, mode="agent")
    assert "Search JSearch" in again.steps[0].what
    assert not any("Refused" in step.result for step in again.steps)
    assert len(again.insights) == 3
