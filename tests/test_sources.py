"""Searching, saving, limits, dates and duplicates. All answers are saved samples."""

import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from clients.errors import LimitReached, ServiceError
from clients.found_ad import FoundAd
from clients.jsearch import JSearchClient, JSearchPage
from clients.theirstack import TheirStackClient, TheirStackPage
from core.ask import Ask
from core.collect import JSEARCH, OLDER, THEIRSTACK, Collector, year_phrases
from core.dedupe import company_key, join_copies
from core.models import Level, ReportRequest, age_group
from core.prompts import Prompt
from core.titles import (
    JobProblem,
    TitleAnswer,
    find_role,
    save_role,
    suggest_titles,
    title_matches,
)
from db.store import SavedAd, Store
from tests.helpers import FakeResponse, FakeSession

ANSWERS = Path(__file__).parent / "fixtures" / "answers"
TODAY = date(2026, 12, 28)
KEY = SecretStr("secret-key")

REQUEST = ReportRequest(
    target_job="QA Engineer",
    level=Level.ENTRY,
    country="EG",
    titles=("QA Engineer", "Software Tester"),
    related_titles=("Test Analyst",),
    ad_phrases=("test cases", "software testing"),
)


def sample(name: str) -> FakeResponse:
    return FakeResponse(body=json.loads((ANSWERS / name).read_text(encoding="utf-8")))


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "app.db")


@pytest.fixture
def role(store):
    return store.add_role("QA Engineer", "Tests software")


def new_ad(number: int, **changes) -> FoundAd:
    values = {
        "source": THEIRSTACK,
        "source_id": str(number),
        "title": "Software Tester",
        "company": f"Company {number}",
        "text": f"Ad number {number}",
        "country": "EG",
        "posted_on": date(2026, 12, 1),
    }
    return FoundAd(**{**values, **changes})


class FakeJSearch:
    """Endless pages with 10 new ads each."""

    def __init__(self, pages=99, error=None, posted_on=date(2026, 12, 1)):
        self.pages, self.error, self.posted_on = pages, error, posted_on
        self.calls = []

    def search_page(self, query, country, language="", cursor=None, paid_since=None):
        self.calls.append({"query": query, "country": country, "language": language})
        if self.error:
            raise self.error
        number = len(self.calls)
        ads = [
            new_ad(number * 100 + i, source=JSEARCH, posted_on=self.posted_on) for i in range(10)
        ]
        return JSearchPage(ads, "next" if number < self.pages else None, cost=1)


class FakeTheirStack:
    """Has a number of ads and leaves out the ones in job_id_not, like the real service."""

    def __init__(self, ads=0, credits=350):
        self.ads = [new_ad(number) for number in range(1, ads + 1)]
        self.credits, self.calls = credits, []

    def credits_left(self):
        return self.credits

    def search(self, filters, paid_since=None):
        self.calls.append(filters)
        fresh = [ad for ad in self.ads if int(ad.source_id) not in filters["job_id_not"]]
        page = fresh[: filters["limit"]]
        self.credits -= len(page)
        return TheirStackPage(page, cost=len(page))


def collector(store, role, jsearch=None, theirstack=None, request=REQUEST, country=None):
    report_id = store.add_report(role, {})
    return Collector(
        request, store, role, report_id, jsearch, theirstack, country=country, today=TODAY
    )


# --- The whole way with saved sample answers ----------------------------------------------


@pytest.fixture
def jobs(store, role, raw):
    jsearch = JSearchClient(
        KEY, raw, FakeSession(sample("jsearch_page1.json"), sample("jsearch_page2.json"))
    )
    theirstack = TheirStackClient(
        KEY, raw, FakeSession(FakeResponse(body={"credits_left": 200}), sample("theirstack.json"))
    )
    search = collector(store, role, jsearch, theirstack)
    first = search.search_jsearch("QA Engineer", pages=5)
    assert (first.found, first.new, first.cost) == (10, 10, 2)  # 11 ads, 1 of them from the USA
    second = search.search_theirstack(["QA Engineer", "Software Tester"])
    assert (second.found, second.new, second.cost) == (3, 3, 3)
    return {job.main.source_id: job for job in join_copies(store.ads_of_role(role, "EG"))}


def test_a_job_that_was_posted_five_times_counts_once(jobs):
    nile = next(job for job in jobs.values() if "Nile Cart" in job.company or len(job.all) > 1)
    assert {ad.source_id for ad in nile.all} == {"js-1", "js-2", "js-3", "js-4", "9001"}
    assert len(nile.main.text) == max(len(ad.text) for ad in nile.all)
    assert nile.posted_on == date(2026, 12, 20)  # the newest date of all copies
    assert len({ad.link for ad in nile.all}) == 5
    assert len(jobs) == 9


def test_similar_ads_for_two_levels_stay_two_jobs(jobs):
    assert jobs["js-5"].copies == ()
    assert jobs["js-6"].copies == ()


@pytest.mark.parametrize(
    ("ad", "days", "group"),
    [
        ("js-5", None, "new"),  # "30+ days ago" is not a date, so the date is unknown
        ("js-8", 971, "too old"),
        ("js-10", 135, "older"),
        ("9003", 38, "new"),
    ],
)
def test_ages(jobs, ad, days, group):
    assert jobs[ad].age(TODAY) == days
    assert age_group(days) == group


def test_age_borders():
    assert [age_group(days) for days in (90, 91, 180, 181)] == ["new", "older", "older", "too old"]


def test_ad_text_is_saved_without_markdown(jobs):
    text = next(ad.text for job in jobs.values() for ad in job.all if ad.source_id == "9001")
    assert text.startswith("About us\n")
    assert "**" not in text


# --- Market, level and limits -------------------------------------------------------------


def test_nothing_can_change_the_market_or_the_level():
    with pytest.raises(ValidationError):
        REQUEST.level = Level.SENIOR
    with pytest.raises(ValidationError):
        REQUEST.country = "US"


def test_every_theirstack_request_has_market_level_age_and_known_ads(store, role):
    service = FakeTheirStack(ads=30)
    search = collector(store, role, theirstack=service)
    assert search.search_theirstack(["Software Tester"]).new == 30
    first, second = service.calls
    assert first["job_country_code_or"] == ["EG"]
    assert first["job_seniority_or"] == ["junior", "mid_level"]
    assert first["posted_at_max_age_days"] == 90
    assert first["job_description_contains_or"] == ["test cases", "software testing"]
    assert (first["limit"], first["page"], first["job_id_not"]) == (25, 0, [])
    assert second["job_id_not"] == list(range(1, 26))


def test_we_never_pay_twice_for_an_ad(store, role):
    service = FakeTheirStack(ads=10)
    collector(store, role, theirstack=service).search_theirstack(["Software Tester"])
    other_role = store.add_role("Test Analyst", "Plans tests")
    result = collector(store, other_role, theirstack=service).search_theirstack(["Tester"])
    assert result.cost == 0
    assert result.new == 10  # the saved ads of this market fit, so they count for free


def test_older_ads_use_two_small_requests(store, role):
    service = FakeTheirStack()
    collector(store, role, theirstack=service).search_theirstack(["Tester"], OLDER)
    by_word, by_years = service.calls
    for call in service.calls:
        assert (call["posted_at_min_age_days"], call["posted_at_max_age_days"]) == (91, 180)
        assert call["limit"] == 25
    assert "junior Tester" in by_word["job_title_or"]
    assert "1-3 years" in by_years["job_description_contains_or"]
    assert by_years["job_description_pattern_or"] == [r"(?i)(test\ cases|software\ testing)"]


def test_year_phrases_belong_to_the_level():
    entry = {"0-2 years", "1-3 years", "1 years", "2 years", "fresh graduate"}
    assert entry <= set(year_phrases(Level.ENTRY))
    assert year_phrases(Level.MID)[0] == "3-4 years"
    assert not any(phrase.startswith(("6", "2-")) for phrase in year_phrases(Level.MID))
    assert "10 years" in year_phrases(Level.EXPERT)


def test_credit_limit_of_the_report(store, role):
    service = FakeTheirStack(ads=100)
    request = REQUEST.model_copy(update={"max_credits": 30})
    search = collector(store, role, theirstack=service, request=request)
    result = search.search_theirstack(["Tester"])
    assert result.cost == 30
    assert "limit of this report" in result.note
    assert [call["limit"] for call in service.calls] == [25, 5]
    assert search.search_theirstack(["Tester"]).cost == 0


def test_limit_is_never_higher_than_the_credits_in_the_account(store, role):
    service = FakeTheirStack(ads=100, credits=7)
    assert collector(store, role, theirstack=service).search_theirstack(["Tester"]).cost == 7
    assert service.calls[0]["limit"] == 7


def test_request_limit_of_jsearch(store, role):
    service = FakeJSearch()
    request = REQUEST.model_copy(update={"max_requests": 3})
    search = collector(store, role, jsearch=service, request=request)
    assert search.search_jsearch("QA Engineer", pages=2).cost == 2
    result = search.search_jsearch("QA Engineer", pages=5)
    assert result.cost == 1
    assert "limit of this report" in result.note
    assert search.left(JSEARCH) == 0


def test_a_search_has_at_most_five_pages(store, role):
    service = FakeJSearch()
    assert collector(store, role, jsearch=service).search_jsearch("Tester", pages=50).cost == 5


def test_the_limit_survives_a_restart(store, role):
    report_id = store.add_report(role, {})
    first = Collector(REQUEST, store, role, report_id, FakeJSearch(), None, today=TODAY)
    first.search_jsearch("Tester", pages=5)
    second = Collector(REQUEST, store, role, report_id, FakeJSearch(), None, today=TODAY)
    assert second.left(JSEARCH) == 35


def test_jsearch_uses_english_in_egypt(store, role):
    service = FakeJSearch(pages=1)
    collector(store, role, jsearch=service).search_jsearch("QA Engineer", pages=1)
    assert service.calls == [{"query": "QA Engineer in Egypt", "country": "EG", "language": "en"}]


def test_jsearch_changes_to_english_if_dates_are_missing(store, role):
    service = FakeJSearch(posted_on=None)
    collector(store, role, jsearch=service, country="SA").search_jsearch("QA Engineer", pages=2)
    assert [call["language"] for call in service.calls] == ["", "en"]


def test_other_countries_keep_their_language_if_dates_are_there(store, role):
    service = FakeJSearch()
    collector(store, role, jsearch=service, country="DE").search_jsearch("QA Engineer", pages=2)
    assert [call["language"] for call in service.calls] == ["", ""]


# --- Problems -----------------------------------------------------------------------------


def test_a_missing_key_makes_a_source_unavailable(store, role):
    search = collector(store, role, jsearch=FakeJSearch())
    assert search.left(THEIRSTACK) == 0
    result = search.search_theirstack(["Tester"])
    assert result.note == "There is no key for TheirStack."


def test_a_used_up_limit_stops_the_source(store, role):
    service = FakeJSearch(error=LimitReached("The limit of JSearch is reached."))
    search = collector(store, role, jsearch=service)
    assert search.search_jsearch("Tester", pages=3).note == "The limit of JSearch is reached."
    search.search_jsearch("Tester", pages=3)
    assert len(service.calls) == 1


def test_a_lost_connection_gets_a_second_chance(store, role):
    service = FakeJSearch(error=ServiceError("JSearch did not answer."))
    search = collector(store, role, jsearch=service)
    for _ in range(4):
        search.search_jsearch("Tester", pages=1)
    assert len(service.calls) == 2


def test_ads_before_an_error_are_saved(store, role):
    service = FakeJSearch()
    search = collector(store, role, jsearch=service)
    search_page = service.search_page

    def second_page_fails(*args):
        if len(service.calls) == 1:
            service.error = ServiceError("JSearch did not answer.")
        return search_page(*args)

    service.search_page = second_page_fails
    result = search.search_jsearch("Tester", pages=3)
    assert (result.new, result.cost, result.note) == (10, 1, "JSearch did not answer.")


# --- Store --------------------------------------------------------------------------------


def test_a_repeated_ad_keeps_the_longer_text_and_the_newer_date(store, role):
    def save(**changes):
        ad = {**vars(new_ad(1)), "text": "long text here", **changes}
        store.save_search(
            role_id=role, report_id=None, source=THEIRSTACK, country="EG", level="entry",
            query="Tester", cost=1, ads=[ad],
        )  # fmt: skip

    save()
    save(text="short", posted_on=date(2026, 12, 20), closed_on=date(2026, 12, 24))
    save(posted_on=None)
    (ad,) = store.ads_of_role(role, "EG")
    assert ad.text == "long text here"
    assert ad.posted_on == date(2026, 12, 20)
    assert ad.closed_on == date(2026, 12, 24)


def test_ads_of_another_country_are_separate(store, role):
    collector(store, role, jsearch=FakeJSearch()).search_jsearch("Tester", pages=1)
    assert len(store.ads_of_role(role, "EG")) == 10
    assert store.ads_of_role(role, "US") == []


def test_last_search_is_for_exactly_this_level_and_market(store, role):
    collector(store, role, jsearch=FakeJSearch()).search_jsearch("Tester", pages=1)
    assert store.last_search(role, "EG", "entry") is not None
    assert store.last_search(role, "EG", "senior") is None
    assert store.last_search(role, "US", "entry") is None


def test_reports_and_decisions_are_saved(store, role):
    report_id = store.add_report(role, {"level": "entry"})
    store.add_decision(report_id, 1, "get_counts", {}, "I need the numbers.")
    assert store.decisions(report_id)[0]["result"] is None  # chosen, but not done yet
    store.finish_decision(report_id, 1, {}, {"matching": 3})
    assert store.report(report_id).status == "running"
    store.finish_report(report_id, {"title": "Ä report"})
    report = store.report(report_id)
    assert (report.status, report.data) == ("done", {"title": "Ä report"})
    assert store.decisions(report_id)[0]["result"] == {"matching": 3}
    assert [saved.id for saved in store.reports()] == [report_id]


def test_the_same_question_is_asked_only_once(store):
    class Gemini:
        reader_model, agent_model, calls = "small", "big", 0

        def read(self, question, answer_type, *, step, strong=False):
            self.calls += 1
            return answer_type(**TITLES)

    gemini = Gemini()
    ask = Ask(gemini, store)
    question = Prompt("titles", 1, "Names for $job")
    assert ask(question, TitleAnswer, job="Tester") == ask(question, TitleAnswer, job="Tester")
    assert gemini.calls == 1
    ask(question, TitleAnswer, job="Cook")
    ask(Prompt("titles", 2, "Names for $job"), TitleAnswer, job="Tester")
    assert gemini.calls == 3
    gemini.reader_model = "another"  # another model may give another answer
    ask(question, TitleAnswer, job="Tester")
    assert gemini.calls == 4


# --- Duplicates ---------------------------------------------------------------------------

LONG = " ".join(f"word{number}" for number in range(60))


def saved(number, title="Tester", company="", text=LONG, **changes):
    values = {"city": "", "posted_on": None, "closed_on": None, "link": "", "publisher": ""}
    values |= {"source": JSEARCH, "source_id": str(number), "country": "EG"}
    return SavedAd(id=number, title=title, company=company, text=text, **{**values, **changes})


def test_same_title_and_company_with_a_new_text_is_a_repost():
    ads = [saved(1, company="Sun Bank", text="Old text"), saved(2, company="Sun Bank Ltd.")]
    assert len(join_copies(ads)) == 1


def test_unknown_companies_are_not_the_same_company():
    ads = [saved(1, company="Confidential", text="A"), saved(2, company="Confidential", text="B")]
    assert len(join_copies(ads)) == 2


def test_different_years_are_two_jobs():
    first = saved(1, company="Sun Bank", text=LONG + " 1-2 years")
    second = saved(2, company="Sun Bank", text=LONG + " 5+ years")
    assert len(join_copies([first, second])) == 2


def test_an_ad_can_join_two_groups():
    words = [f"word{number}" for number in range(100)]
    first, second = " ".join(words[:50]), " ".join(words[50:])
    ads = [saved(1, text=first), saved(2, text=second), saved(3, text=f"{first} {second}")]
    (job,) = join_copies(ads)
    assert job.main.id == 3
    assert [ad.id for ad in job.copies] == [1, 2]


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Nile Cart L.L.C", "nile cart"),
        ("NILE CART", "nile cart"),
        ("Confidential Company", ""),
        ("", ""),
        ("The Company", "the"),
        ("Limited", "limited"),
    ],
)
def test_company_key(name, key):
    assert company_key(name) == key


# --- Job titles ---------------------------------------------------------------------------

TITLES = {
    "is_a_job": True,
    "meaning": "Tests software before it is released.",
    "same_job": ["Software Tester", "Senior QA Tester", "qa engineer", "QA, Test Engineer"],
    "local_names": ["مهندس جودة برمجيات"],
    "related_jobs": ["Software Tester", "Business Analyst"],
    "ad_phrases": ["test cases", "regression testing"],
}


def test_titles_have_no_level_words_and_no_repeats():
    names = suggest_titles(lambda *a, **k: TitleAnswer(**TITLES), "Junior QA Engineer", "EG")
    assert names.target_job == "QA Engineer"
    assert names.titles == [
        "QA Engineer", "Software Tester", "QA Tester", "QA Test Engineer", "مهندس جودة برمجيات",
    ]  # fmt: skip
    assert names.related_titles == ["Business Analyst"]


@pytest.mark.parametrize("text", ["", "  ", "42", "?"])
def test_empty_job_stops_without_an_ai_call(text):
    with pytest.raises(JobProblem, match="name of a job"):
        suggest_titles(None, text, "EG")


def test_text_that_is_not_a_job():
    answer = TitleAnswer(**{**TITLES, "is_a_job": False})
    with pytest.raises(JobProblem, match="does not look like a job"):
        suggest_titles(lambda *a, **k: answer, "asdfgh", "EG")


def test_title_matches_all_words_in_any_order():
    assert title_matches("Engineer, Software QA (m/f)", ["QA Engineer"])
    assert not title_matches("QA Manager", ["QA Engineer"])
    assert not title_matches("Tester", [""])


def test_the_user_can_remove_every_name_except_the_own_one():
    names = suggest_titles(lambda *a, **k: TitleAnswer(**TITLES), "QA Engineer", "EG")
    removed = ["Software Tester", "Business Analyst", "QA Engineer"]
    request = names.request(Level.ENTRY, "EG", removed=removed, max_credits=50)
    assert request.titles == ("QA Engineer", "QA Tester", "QA Test Engineer", "مهندس جودة برمجيات")
    assert request.removed_titles == ("Software Tester",)
    assert request.related_titles == ()
    assert (request.level, request.country, request.max_credits) == (Level.ENTRY, "EG", 50)


def names(*titles):
    return REQUEST.model_copy(update={"target_job": titles[0], "titles": titles})


def test_different_names_share_one_role(store):
    first = save_role(store, names("QA Engineer", "Software Tester", "Analyst"))
    assert save_role(store, names("software tester")) == first
    assert save_role(store, names("Test Engineer", "Software Tester", "QA Engineer")) == first
    assert find_role(store, ["Data Expert", "Analyst"]) is None  # one shared name is not enough
    assert save_role(store, names("Data Expert", "Analyst")) != first
