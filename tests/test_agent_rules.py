"""The agent makes bad decisions on purpose, and code must stop them."""

import pytest

from clients.ai import ToolCall
from core.agent_log import MOST_DECISIONS, MOST_SEARCHES
from tests.fake_market import (
    ENOUGH_NEW,
    ENTRY,
    FINISH,
    NEW,
    OLDER,
    READ,
    RELATED,
    RELATED_JOB,
    REQUEST,
    SEARCH,
    SENIOR,
    FakeSites,
    call,
)

# --- Another level or market --------------------------------------------------------------


def test_only_senior_ads_for_an_entry_report(run):
    sites = FakeSites(
        ("jsearch", "QA Engineer", SENIOR, 30, 10),
        ("theirstack", "QA Engineer", SENIOR, 20, 10),
        ("theirstack", "QA Engineer", SENIOR, 15, 100),
    )
    result = run(
        sites,
        call("search_jsearch", title="Senior QA Engineer", pages=1),
        call("search_jsearch", title="QA Engineer Saudi Arabia", pages=1),
        call("search_jsearch", title="QA Engineer", pages=1, level="senior", country="US"),
        call("search_theirstack", titles=["Lead QA Engineer", "QA Engineer"], window="0-90",
             job_seniority_or=["senior"], job_country_code_or=["US"]),
        READ,
        FINISH,
        OLDER,
        RELATED_JOB,
        FINISH,
    ).go()  # fmt: skip

    assert result.report.ads_used == 0
    assert result.report.result.startswith("No matching job ads were found")
    assert len(result.report.ads) == 65
    assert {ad.level for ad in result.report.ads} == {"Senior"}
    assert "names another level. It is always Entry" in result.refusals[0]
    assert "names a country" in result.refusals[1]
    assert "91-180 days" in result.refusals[2]  # it wanted to finish too early
    for request in sites.requests:
        assert "Senior" not in str(request)
        assert "Lead" not in str(request)
        if "query" in request:
            assert (request["country"], request["query"][-9:]) == ("EG", " in Egypt")
        else:
            assert request["job_country_code_or"] == ["EG"]
            assert "senior" not in request.get("job_seniority_or", [])


def test_the_agent_can_search_with_the_level_of_the_user(run):
    result = run(FakeSites(), call("search_jsearch", title="Junior QA Engineer", pages=1), FINISH)
    result.go()
    assert result.sites.requests[0]["query"] == "Junior QA Engineer in Egypt"


# --- Limits -------------------------------------------------------------------------------


def test_a_job_without_ads(run):
    """The agent never wants to stop. Code ends the loop and still makes a report."""
    decisions = [call("search_jsearch", title=f"Tester {'x' * n}", pages=5) for n in range(1, 20)]
    result = run(FakeSites(), *decisions).go()
    assert len(result.sites.requests) == MOST_SEARCHES == 8
    assert len(result.log.decisions) == MOST_DECISIONS == 12
    assert "All 8 searches are used" in result.refusals[0]
    assert result.report.ads_used == 0
    assert result.report.result == (
        "No matching job ads were found, so there is nothing to compare."
    )
    searches = {"search_jsearch", "search_theirstack"}
    assert all(searches <= tools for tools in result.agent.tools[:8])
    assert not any(searches & tools for tools in result.agent.tools[8:])
    assert result.agent.tools[-1] == {"finish"}


def test_the_request_limit_is_for_the_whole_report(run):
    request = REQUEST.model_copy(update={"max_requests": 2, "max_credits": 0})
    titles = [call("search_jsearch", title=f"Tester {name}", pages=5) for name in "abcd"]
    result = run(FakeSites(), *titles, FINISH, request=request).go()
    assert len(result.sites.requests) == 2
    assert "The JSearch limit of this report is reached." in result.refusals
    assert result.log.decisions[-1]["tool"] == "finish"  # nothing else is possible


def test_the_same_search_is_never_repeated(run):
    result = run(FakeSites(), SEARCH, SEARCH, NEW, NEW, OLDER, RELATED_JOB, FINISH).go()
    assert result.refusals == ["This search was already done in this report."] * 2


# --- Rules for older ads, related jobs and removed titles ---------------------------------


def test_older_ads_need_a_search_for_new_ads_first(run):
    result = run(FakeSites(), OLDER, NEW, OLDER, SEARCH, RELATED_JOB, FINISH).go()
    assert result.refusals == ["Search TheirStack for 0-90 days first."]


def test_older_ads_are_refused_before_the_new_ones_are_read(run):
    sites = FakeSites(("theirstack", "QA Engineer", ENTRY, 5, 10))
    result = run(sites, NEW, OLDER, READ, OLDER, SEARCH, RELATED_JOB, FINISH).go()
    assert result.refusals == ["Read the new ads first. Then we know if there are enough of them."]


def test_older_ads_are_refused_if_there_are_enough_new_ones(run):
    sites = FakeSites(ENOUGH_NEW, ("theirstack", "QA Engineer", ENTRY, 9, 120))
    result = run(sites, NEW, READ, OLDER, RELATED_JOB, FINISH).go()
    older, related = result.refusals
    assert older == "There are already 50 or more matching ads from the last 90 days."
    assert related.endswith("is a related job. There are already 50 or more matching ads.")
    assert result.report.ads_used == 55
    assert result.report.notes == ["All ads come from TheirStack."]


def test_related_jobs_are_the_last_option(run):
    sites = FakeSites(("jsearch", "Support Engineer", RELATED, 4, 10))
    result = run(sites, RELATED_JOB, SEARCH, NEW, OLDER, RELATED_JOB, FINISH).go()
    assert result.refusals[0] == (
        "“Support Engineer” is a related job. Search TheirStack for 91-180 days first."
    )
    assert result.report.ads_used == 4
    assert any("Related jobs are included" in note for note in result.report.notes)


def test_a_title_that_the_user_removed_stays_removed(run):
    removed = call("search_jsearch", title="Quality Controller", pages=1)
    both = call("search_theirstack", titles=["Quality Controller", "QA Engineer"], window="0-90")
    result = run(FakeSites(), removed, both, SEARCH, OLDER, RELATED_JOB, FINISH).go()
    assert result.refusals == ["The user removed the job title “Quality Controller”."]
    assert result.sites.requests[0]["job_title_or"] == ["QA Engineer"]
    assert "removed the job title" in result.report.steps[1].result


# --- Wrong tool calls ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("decision", "problem"),
    [
        (ToolCall("", {}), "Choose one of the tools."),
        (call("delete_all_ads"), "Choose one of the tools."),
        (call("search_jsearch"), "wrong or not complete"),
        (call("search_jsearch", title="  ", pages=1), "The title is empty."),
        (call("search_theirstack", titles=[], window="0-90"), "Give at least one title."),
        (call("search_theirstack", titles=["Tester"], window="0-365"), "wrong or not complete"),
        (call("read_again", ad_id=999, question="Which level?"), "no ad with the number 999"),
        (call("finish", insights="many"), "wrong or not complete"),
    ],
)
def test_a_wrong_call_is_refused_and_explained(run, decision, problem):
    result = run(FakeSites(), decision, SEARCH, NEW, OLDER, RELATED_JOB, FINISH).go()
    assert len(result.refusals) == 1
    assert problem in result.refusals[0]
    assert problem in result.agent.situations[1]  # the agent sees its mistake
    assert result.log.decisions[0]["number"] == 1  # it counts as a decision
