"""Code: the only place that searches for ads.

The agent and the fixed search choose only titles and time windows. This file adds the market and
the level of the user, keeps the limits and never pays twice for the same ad.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from clients.errors import KeyProblem, LimitReached, ServiceError
from clients.found_ad import FoundAd
from clients.jsearch import JSearchClient, JSearchPage
from clients.theirstack import LARGEST_PAGE, TheirStackClient, TheirStackPage
from core.markets import country_code, country_name, jsearch_language
from core.models import NEW_DAYS, OLDEST_DAYS, Level, ReportRequest, age_group
from core.text_tools import clean_ad_text, count_of
from core.titles import title_matches
from db.store import SavedAd, Store

JSEARCH, THEIRSTACK = "jsearch", "theirstack"
SOURCE_NAMES = {JSEARCH: "JSearch", THEIRSTACK: "TheirStack"}

NEW, OLDER = "0-90", "91-180"  # days
MOST_PAGES = 5  # for one search in one source

# TheirStack levels that can contain matching ads. "mid_level" also means "no level word".
_SENIORITY = {
    Level.ENTRY: ["junior", "mid_level"],
    Level.MID: ["mid_level"],
    Level.SENIOR: ["senior", "mid_level"],
    Level.EXPERT: ["senior", "staff", "c_level"],
}
_LEVEL_WORDS = {
    Level.ENTRY: ["junior", "intern", "trainee", "graduate"],
    Level.MID: ["mid", "middle", "intermediate"],
    Level.SENIOR: ["senior", "sr"],
    Level.EXPERT: ["lead", "principal", "head"],
}


@dataclass(frozen=True)
class SearchResult:
    found: int
    new: int  # ads that we did not have for this job and market
    cost: int
    note: str = ""  # why the search stopped early, if it did


ALREADY_DONE = SearchResult(0, 0, 0, "This search was already done in this report.")


class Collector:
    def __init__(
        self,
        request: ReportRequest,
        store: Store,
        role_id: int,
        report_id: int | None,
        jsearch: JSearchClient | None,
        theirstack: TheirStackClient | None,
        *,
        country: str | None = None,  # only the global report has other countries
        max_requests: int | None = None,  # JSearch requests for this country
        known_ads: Callable[[], list[SavedAd]] | None = None,
        today: date | None = None,
    ):
        """known_ads: the ads that this report can use already. All others are new for it."""
        self.request = request
        self.country = country or request.country
        self._store = store
        self._role_id = role_id
        self._report_id = report_id
        self._started = store.report(report_id).created_at if report_id else datetime.now()
        self._known_ads = known_ads or (lambda: store.ads_of_role(role_id, self.country))
        self._jsearch = jsearch
        self._theirstack = theirstack
        self._today = today or date.today()
        self.limits = {  # for the whole report
            JSEARCH: request.max_requests if max_requests is None else max_requests,
            THEIRSTACK: request.max_credits,
        }
        self._language = jsearch_language(self.country)
        self._account_credits: int | None = None
        self._failures = {JSEARCH: 0, THEIRSTACK: 0}
        self.unavailable: dict[str, str] = {}  # source -> reason
        for source, client in ((JSEARCH, jsearch), (THEIRSTACK, theirstack)):
            if client is None:
                self.unavailable[source] = f"There is no key for {SOURCE_NAMES[source]}."

    # --- Limits ---------------------------------------------------------------------------

    def left(self, source: str, unsaved: int = 0) -> int:
        """JSearch requests or TheirStack credits that this report may still use.

        unsaved: the cost of the search that is running now.
        """
        if source in self.unavailable:
            return 0
        used = unsaved
        if self._report_id:
            used += self._store.cost_of_report(self._report_id, source, self.country)
        left = max(0, self.limits[source] - used)
        if source == THEIRSTACK and self._account_credits is not None:
            left = min(left, self._account_credits)
        return left

    def _cost(self, page: JSearchPage | TheirStackPage) -> int:
        """The saved answers of earlier reports are free.

        This report may have saved answers too, if it continues after a break. They count.
        """
        return page.cost if page.saved_at is None or page.saved_at >= self._started else 0

    # --- JSearch --------------------------------------------------------------------------

    def search_jsearch(self, title: str, pages: int, language: str | None = None) -> SearchResult:
        """One search with 1-5 pages. A page has up to 10 ads and costs 1 request."""
        pages = max(1, min(pages, MOST_PAGES))
        name = f"{title} ({count_of(pages, 'page')}{f', {language}' if language else ''})"
        if self._is_done(JSEARCH, name):
            return ALREADY_DONE
        ads: list[FoundAd] = []
        cost, cursor, note = 0, None, ""
        known = {ad.source_id for ad in self._known_ads()}
        for _ in range(pages):
            if not self.left(JSEARCH, cost):
                note = self.unavailable.get(JSEARCH, "The JSearch limit of this report is reached.")
                break
            used_language = self._language if language is None else language
            query = f"{title} in {country_name(self.country)}"
            try:
                page = self._jsearch.search_page(
                    query, self.country, used_language, cursor, self._started
                )
            except ServiceError as error:
                note = self._failed(JSEARCH, error)
                break
            cost += self._cost(page)
            ads += page.ads
            self._check_dates(page.ads, used_language)
            new_ids = {ad.source_id for ad in page.ads} - known
            known |= new_ids
            cursor = page.cursor
            if not cursor or not new_ids:
                break
        return self._save(JSEARCH, name, ads, cost, note)

    def _check_dates(self, ads: list[FoundAd], language: str) -> None:
        """In some countries JSearch gives dates only with English as language."""
        without_date = sum(ad.posted_on is None for ad in ads)
        if not language and without_date > len(ads) / 2:
            self._language = "en"

    # --- TheirStack -----------------------------------------------------------------------

    def search_theirstack(self, titles: list[str], window: str = NEW) -> SearchResult:
        """One search in one time window. Every ad costs 1 credit, so the filters are strict."""
        titles = [title.replace(",", " ") for title in titles]
        name = f"{', '.join(titles)} ({window} days)"
        if self._is_done(THEIRSTACK, name):
            return ALREADY_DONE
        ads: list[FoundAd] = []
        cost, note = 0, ""
        for filters in self._requests(titles, window):
            try:
                limit = min(LARGEST_PAGE, self._credits_left(cost))
                if limit <= 0:
                    note = self.unavailable.get(
                        THEIRSTACK, "The TheirStack limit of this report is reached."
                    )
                    break
                # Without job_id_not we would pay again for the ads that we have.
                have = self._theirstack_ids() + [ad.source_id for ad in ads]
                page = self._theirstack.search(
                    {**filters, "job_id_not": [_id(i) for i in have], "limit": limit, "page": 0},
                    self._started,
                )
            except ServiceError as error:
                note = self._failed(THEIRSTACK, error)
                break
            cost += self._cost(page)
            ads += page.ads
            if page.saved_at is None:
                self._account_credits -= page.cost
            if window == NEW and len(page.ads) < limit:
                break  # there are no more ads
        return self._save(THEIRSTACK, name, ads, cost, note, self._saved_ads(titles, window))

    def _requests(self, titles: list[str], window: str) -> list[dict]:
        filters = {
            "job_country_code_or": [self.country],
            "job_title_or": titles,
            "job_seniority_or": _SENIORITY[self.request.level],
            "posted_at_max_age_days": NEW_DAYS,
        }
        phrases = [phrase.replace(",", " ") for phrase in self.request.ad_phrases]
        if phrases:
            filters["job_description_contains_or"] = phrases
        if window == NEW:
            # The ads that we got are excluded, so the next page is always page 0.
            return [filters] * MOST_PAGES

        # Older ads: two small requests, one for level words and one for years.
        filters |= {"posted_at_min_age_days": NEW_DAYS + 1, "posted_at_max_age_days": OLDEST_DAYS}
        words = _LEVEL_WORDS[self.request.level]
        with_word = {**filters, "job_title_or": [f"{w} {t}" for w in words for t in titles]}
        del with_word["job_seniority_or"]
        with_years = {**filters, "job_description_contains_or": year_phrases(self.request.level)}
        if phrases:
            pattern = "|".join(re.escape(phrase) for phrase in phrases)
            with_years["job_description_pattern_or"] = [f"(?i)({pattern})"]
        return [with_word, with_years]

    def _credits_left(self, unsaved: int) -> int:
        if self._account_credits is None and THEIRSTACK not in self.unavailable:
            self._account_credits = self._theirstack.credits_left()
        return self.left(THEIRSTACK, unsaved)

    def _theirstack_ids(self) -> list[str]:
        ads = self._store.ads_of_country(self.country)
        return [ad.source_id for ad in ads if ad.source == THEIRSTACK]

    def _saved_ads(self, titles: list[str], window: str) -> list[int]:
        """TheirStack ads that we have and that fit the search. They count and cost nothing."""
        wanted = {NEW: "new", OLDER: "older"}[window]
        fitting = []
        for ad in self._store.ads_of_country(self.country):
            days = (self._today - ad.posted_on).days if ad.posted_on else None
            if ad.source == THEIRSTACK and age_group(days) == wanted:
                fitting += [ad.id] if title_matches(ad.title, titles) else []
        return fitting

    # --- Both sources ---------------------------------------------------------------------

    def _is_done(self, source: str, name: str) -> bool:
        """A report that continues after a break does not repeat its finished searches."""
        if not self._report_id:
            return False
        this_search = (source, self.country, name)
        return any(
            (search["source"], search["country"], search["query"]) == this_search
            for search in self._store.searches_of_report(self._report_id)
        )

    def _failed(self, source: str, error: ServiceError) -> str:
        """After a wrong key, a used up limit or two failures, the source is not asked again."""
        self._failures[source] += 1
        if isinstance(error, KeyProblem | LimitReached) or self._failures[source] >= 2:
            self.unavailable[source] = str(error)
        return str(error)

    def _save(
        self,
        source: str,
        name: str,
        ads: list[FoundAd],
        cost: int,
        note: str,
        saved_ad_ids: list[int] | None = None,
    ) -> SearchResult:
        before = {ad.id for ad in self._known_ads()}
        local = [ad for ad in ads if (country_code(ad.country) or self.country) == self.country]
        self._store.save_search(
            role_id=self._role_id,
            report_id=self._report_id,
            source=source,
            country=self.country,
            level=self.request.level,
            query=f"{name}, stopped early" if note else name,
            cost=cost,
            ads=[self._row(ad) for ad in local],
            saved_ad_ids=saved_ad_ids or [],
        )
        after = {ad.id for ad in self._known_ads()}
        found = len({ad.source_id for ad in local})
        return SearchResult(found, len(after - before), cost, note)

    def _row(self, ad: FoundAd) -> dict:
        text = clean_ad_text(ad.text)
        return {**vars(ad), "text": text, "country": self.country, "title": ad.title.strip()}


def year_phrases(level: Level) -> list[str]:
    """ "1-3 years" and similar. TheirStack also finds other spellings, such as "1 – 3 Years"."""
    end = level.next.first_year if level.next else 15
    phrases = ["fresh graduate", "fresh graduates", "entry level", "1 year"]
    phrases = phrases if level is Level.ENTRY else []
    for low in range(level.first_year, end):
        phrases += [f"{low}-{high} years" for high in range(low + 1, low + 4)]
        phrases += [f"{low} years"] if low else []  # also finds "2+ years"
    return phrases


def _id(source_id: str) -> int | str:
    return int(source_id) if source_id.isdigit() else source_id
