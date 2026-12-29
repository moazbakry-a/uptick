"""JSearch and TheirStack clients, with fake connections."""

from datetime import date

import pytest
import requests
from pydantic import SecretStr

from clients.errors import KeyProblem, LimitReached, ServiceError
from clients.found_ad import web_link
from clients.jsearch import JSearchClient, date_from_words
from clients.theirstack import TheirStackClient
from clients.web import call_json
from tests.helpers import FakeResponse, FakeSession

KEY = SecretStr("my-secret-key")


def call(session, **changes):
    details = {"service": "Test", "key": KEY, "headers": {}, "sleep": lambda _: None, **changes}
    return call_json(session, "GET", "https://example.test", **details)


# --- web.py -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, KeyProblem),
        (403, KeyProblem),
        (402, LimitReached),
        (400, ServiceError),
        (500, ServiceError),
    ],
)
def test_problems_become_clear_errors_without_the_key(status, error):
    body = {"error": {"description": "bad key my-secret-key"}}
    with pytest.raises(error) as caught:
        call(FakeSession(FakeResponse(status, body)))
    assert "my-secret-key" not in str(caught.value)


def test_waits_for_a_short_limit_and_tries_again():
    waits = []
    session = FakeSession(FakeResponse(429, {}, {"Retry-After": "7"}), FakeResponse(200, {"a": 1}))
    answer, _ = call(session, sleep=waits.append)
    assert (answer, waits) == ({"a": 1}, [7.0])


def test_a_long_limit_stops_at_once():
    waits = []
    session = FakeSession(FakeResponse(429, {}, {"Retry-After": "3600"}))
    with pytest.raises(LimitReached):
        call(session, sleep=waits.append)
    assert waits == []


def test_a_lost_connection_is_not_repeated_because_it_may_be_charged():
    session = FakeSession(requests.ConnectionError("my-secret-key"))
    with pytest.raises(ServiceError) as caught:
        call(session)
    assert len(session.requests) == 1
    assert "my-secret-key" not in str(caught.value)


# --- JSearch ------------------------------------------------------------------------------

JSEARCH_ANSWER = {
    "data": {
        "jobs": [
            {
                "job_id": "a1",
                "job_title": "QA Engineer",
                "employer_name": "Nile Apps",
                "job_publisher": "Wuzzuf",
                "job_posted_at_datetime_utc": "2026-12-20T00:00:00.000Z",
                "job_country": "EG",
                "job_description": "Test our app.",
                "job_apply_link": "https://example.test/a1",
            },
            {"job_id": "a2", "job_title": "Tester", "job_posted_at": None},
        ],
        "cursor": "next",
    }
}


def test_jsearch_reads_ads_and_keeps_unknown_dates_empty(raw):
    session = FakeSession(FakeResponse(200, JSEARCH_ANSWER))
    page = JSearchClient(KEY, raw, session).search_page("QA Engineer in Egypt", "EG", "en")
    first, second = page.ads
    assert (first.title, first.posted_on, first.country) == (
        "QA Engineer",
        date(2026, 12, 20),
        "EG",
    )
    assert (second.posted_on, second.text, second.country) == (None, "", "EG")
    assert (page.cursor, page.cost, page.saved_at) == ("next", 1, None)
    params = session.requests[0]["params"]
    assert (params["country"], params["language"], params["num_pages"]) == ("eg", "en", 1)


def test_jsearch_never_pays_twice_for_the_same_page(raw):
    session = FakeSession(FakeResponse(200, JSEARCH_ANSWER))
    client = JSearchClient(KEY, raw, session)
    client.search_page("QA", "EG", "en")
    again = client.search_page("QA", "EG", "en")
    assert (len(again.ads), len(session.requests)) == (2, 1)
    assert again.saved_at is not None  # the collector counts it only if this report paid for it


def test_a_half_written_answer_is_ignored(raw):
    session = FakeSession(FakeResponse(200, JSEARCH_ANSWER), FakeResponse(200, JSEARCH_ANSWER))
    client = JSearchClient(KEY, raw, session)
    client.search_page("QA", "EG", "en")
    (file,) = raw.folder.rglob("*.json")
    file.write_text(file.read_text(encoding="utf-8")[:50], encoding="utf-8")
    assert len(client.search_page("QA", "EG", "en").ads) == 2
    assert len(session.requests) == 2


def test_the_key_is_not_in_the_saved_answers(raw):
    session = FakeSession(FakeResponse(200, JSEARCH_ANSWER))
    JSearchClient(KEY, raw, session).search_page("QA", "EG")
    texts = [file.read_text(encoding="utf-8") for file in raw.folder.rglob("*.json")]
    assert texts and all("my-secret-key" not in text for text in texts)


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("3 days ago", date(2026, 12, 25)),
        ("2 weeks ago", date(2026, 12, 14)),
        ("5 hours ago", date(2026, 12, 28)),
        ("30+ days ago", None),
        ("قبل 3 أيام", None),
        (None, None),
    ],
)
def test_dates_in_words(words, expected):
    assert date_from_words(words, date(2026, 12, 28)) == expected


@pytest.mark.parametrize(
    ("links", "expected"),
    [
        (("https://a.test/1", "https://b.test"), "https://a.test/1"),
        ((None, "", "http://b.test"), "http://b.test"),
        (("javascript:alert(1)", "https://b.test"), "https://b.test"),
        (("data:text/html,hello",), ""),
    ],
)
def test_only_normal_web_links_are_used(links, expected):
    assert web_link(*links) == expected


# --- TheirStack ---------------------------------------------------------------------------

THEIRSTACK_ANSWER = {
    "data": [
        {
            "id": 77,
            "job_title": "Software Tester",
            "company_object": {"name": "Delta Soft"},
            "description": "Write **test cases**.",
            "date_posted": "2026-11-02",
            "closed_at": "2026-12-01T10:00:00Z",
            "url": "https://example.test/77",
            "seniority": "junior",
        }
    ]
}


def test_theirstack_reads_ads_and_credits(raw):
    session = FakeSession(FakeResponse(200, THEIRSTACK_ANSWER, {"X-Credits-Charged": "1"}))
    page = TheirStackClient(KEY, raw, session).search({"job_country_code_or": ["EG"], "limit": 1})
    ad = page.ads[0]
    assert (ad.source_id, ad.company, ad.country) == ("77", "Delta Soft", "EG")
    assert (ad.posted_on, ad.closed_on) == (date(2026, 11, 2), date(2026, 12, 1))
    assert page.cost == 1
    assert session.requests[0]["headers"]["Authorization"] == "Bearer my-secret-key"


def test_theirstack_never_pays_twice_for_the_same_search(raw):
    """For example if the app was closed before it could save the ads."""
    session = FakeSession(FakeResponse(200, THEIRSTACK_ANSWER, {"X-Credits-Charged": "1"}))
    search = {"job_country_code_or": ["EG"], "job_id_not": [], "limit": 25}
    first = TheirStackClient(KEY, raw, session).search(search)
    again = TheirStackClient(KEY, raw, session).search(search)
    assert (again.ads, again.cost) == (first.ads, 1)
    assert (first.saved_at, len(session.requests)) == (None, 1)
    assert again.saved_at is not None


def test_theirstack_shows_the_credits_left(raw):
    body = {"credits": 350, "used_credits": 1, "credits_left": 349}
    client = TheirStackClient(KEY, raw, FakeSession(FakeResponse(200, body)))
    assert client.credits_left() == 349
