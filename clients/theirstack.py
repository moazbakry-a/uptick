"""TheirStack client. Every returned ad costs 1 credit, also if we got the same ad before."""

from dataclasses import dataclass
from datetime import datetime

import requests
from pydantic import SecretStr

from clients.errors import ServiceError
from clients.found_ad import FoundAd, parse_date, web_link
from clients.raw_store import RawStore
from clients.web import call_json

SEARCH_URL = "https://api.theirstack.com/v1/jobs/search"
BALANCE_URL = "https://api.theirstack.com/v1/billing/credit-balance"

LARGEST_PAGE = 25  # limit of the free plan


@dataclass(frozen=True)
class TheirStackPage:
    ads: list[FoundAd]
    cost: int
    saved_at: datetime | None = None  # when this answer was paid. None: just now.


class TheirStackClient:
    def __init__(self, key: SecretStr, raw: RawStore, session: requests.Session | None = None):
        self._key = key
        self._raw = raw
        self._session = session or requests.Session()

    def search(self, filters: dict, paid_since: datetime | None = None) -> TheirStackPage:
        """Sends one search. The answer is saved before anything else can go wrong.

        If the app was closed before it could use the answer, the same search comes again. Then
        the saved answer is read, so the ads are not paid twice.
        """
        saved = self._raw.find("theirstack", filters, paid_since)
        if saved:
            return _read_page(saved.answer, filters, saved_at=saved.received_at)
        answer, headers = self._call("POST", SEARCH_URL, filters)
        self._raw.save("theirstack", filters, answer)
        return _read_page(answer, filters, charged=headers.get("X-Credits-Charged"))

    def credits_left(self) -> int:
        """Credits left this month. This call is free."""
        answer, _ = self._call("GET", BALANCE_URL)
        if "credits_left" not in answer:
            raise ServiceError("TheirStack did not say how many credits are left.")
        return int(answer["credits_left"])

    def _call(self, method: str, url: str, body: dict | None = None):
        return call_json(
            self._session,
            method,
            url,
            service="TheirStack",
            key=self._key,
            headers={"Authorization": f"Bearer {self._key.get_secret_value()}"},
            body=body,
        )


def _read_page(
    answer: dict, filters: dict, *, charged: str | None = None, saved_at: datetime | None = None
) -> TheirStackPage:
    jobs = answer.get("data") or []
    # The search filter already checked the country. An ad can name several places.
    country = filters["job_country_code_or"][0]
    ads = [_read_ad(job, country) for job in jobs]
    return TheirStackPage(ads, int(charged or len(jobs)), saved_at)


def _read_ad(job: dict, country: str) -> FoundAd:
    company = (job.get("company_object") or {}).get("name") or job.get("company") or ""
    return FoundAd(
        source="theirstack",
        source_id=str(job["id"]),
        title=job.get("job_title") or "",
        company=company,
        text=job.get("description") or "",
        country=country.upper(),
        city=job.get("location") or "",
        posted_on=parse_date(job.get("date_posted")),
        closed_on=parse_date(job.get("closed_at")),
        link=web_link(job.get("url"), job.get("final_url"), job.get("source_url")),
        publisher="TheirStack",
    )
