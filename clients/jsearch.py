"""JSearch client. One page has up to 10 ads and costs 1 request."""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import requests
from pydantic import SecretStr

from clients.found_ad import FoundAd, parse_date, web_link
from clients.raw_store import RawStore
from clients.web import call_json

URL = "https://api.openwebninja.com/jsearch/search-v2"

# An unknown name here makes JSearch refuse the whole request, so add fields with care.
FIELDS = (
    "job_id,job_title,employer_name,job_publisher,job_posted_at,job_posted_at_datetime_utc,"
    "job_city,job_country,job_description,job_apply_link,job_google_link"
)


@dataclass(frozen=True)
class JSearchPage:
    ads: list[FoundAd]
    cursor: str | None  # needed for the next page. None means this was the last page.
    cost: int
    saved_at: datetime | None = None  # when this answer was paid. None: just now.


class JSearchClient:
    def __init__(self, key: SecretStr, raw: RawStore, session: requests.Session | None = None):
        self._key = key
        self._raw = raw
        self._session = session or requests.Session()

    def search_page(
        self,
        query: str,
        country: str,
        language: str = "",
        cursor: str | None = None,
        paid_since: datetime | None = None,
    ) -> JSearchPage:
        params = {"query": query, "country": country.lower(), "num_pages": 1, "fields": FIELDS}
        if language:
            params["language"] = language
        if cursor:
            params["cursor"] = cursor

        saved = self._raw.find("jsearch", params, paid_since)
        if saved:
            return _read_page(saved.answer, country, saved.received_at)

        answer, _ = call_json(
            self._session,
            "GET",
            URL,
            service="JSearch",
            key=self._key,
            headers={"x-api-key": self._key.get_secret_value()},
            params=params,
        )
        self._raw.save("jsearch", params, answer)
        return _read_page(answer, country)


def _read_page(answer: dict, country: str, saved_at: datetime | None = None) -> JSearchPage:
    data = answer.get("data") or {}
    jobs = [job for job in data.get("jobs") or [] if job.get("job_id")]
    received_on = (saved_at or datetime.now()).date()
    ads = [_read_ad(job, country, received_on) for job in jobs]
    return JSearchPage(ads, data.get("cursor") or None, cost=1, saved_at=saved_at)


def _read_ad(job: dict, country: str, received_on: date) -> FoundAd:
    posted_on = parse_date(job.get("job_posted_at_datetime_utc"))
    return FoundAd(
        source="jsearch",
        source_id=str(job["job_id"]),
        title=job.get("job_title") or "",
        company=job.get("employer_name") or "",
        text=job.get("job_description") or "",
        country=(job.get("job_country") or country).upper(),
        city=job.get("job_city") or "",
        posted_on=posted_on or date_from_words(job.get("job_posted_at"), received_on),
        link=web_link(job.get("job_apply_link"), job.get("job_google_link")),
        publisher=job.get("job_publisher") or "",
    )


def date_from_words(words: str | None, today: date) -> date | None:
    """Reads "3 days ago". "30+ days ago" has no exact date, so it stays unknown."""
    match = re.fullmatch(r"(\d+) (minute|hour|day|week|month)s? ago", (words or "").strip().lower())
    if not match:
        return None
    days = {"minute": 0, "hour": 0, "day": 1, "week": 7, "month": 30}[match[2]]
    return today - timedelta(days=int(match[1]) * days)
