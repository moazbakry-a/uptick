"""Puts all steps together. The screens and the command line use only this file."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from clients.ai import AiClient
from clients.demo import DEMO_FOLDER, DemoAi, DemoJSearch, DemoTheirStack
from clients.errors import ServiceError
from clients.jsearch import JSearchClient
from clients.raw_store import RawStore
from clients.theirstack import TheirStackClient
from core.ad_filter import ENOUGH, JudgedAd, Selection, keep_newest
from core.ad_pool import AdPool, Progress
from core.ad_reader import AdReader
from core.agent import MarketAgent
from core.agent_log import MOST_DECISIONS, DecisionLog
from core.ai_services import AiChoice, ai_client
from core.ask import Ask
from core.collect import Collector
from core.config import Settings
from core.cv_reader import CvDocument, ats_checks, read_cv
from core.cv_skills import level_hint, read_cv_facts
from core.fixed_search import fixed_search, search_steps
from core.insights import Insight
from core.markets import GLOBAL_MARKET_NAME, GLOBAL_MARKETS, country_name
from core.model_test import TestResult, check_models
from core.models import Level, ReportRequest, age_group
from core.report import CvForReport, ReportData, build_report
from core.roadmap import Roadmap
from core.roadmap_maker import make_roadmap
from core.skill_names import SkillNames
from core.text_tools import hide_contacts
from core.titles import JobNames, find_role, save_role, suggest_titles
from db.store import SavedReport, Store

Mode = Literal["agent", "fixed", "saved"]


class ReportOrder(BaseModel):
    """Everything that a report needs. It is saved first, so a report can continue later."""

    request: ReportRequest
    cv: CvForReport
    mode: Mode = "agent"
    is_global: bool = False
    # Only for comparing two ways of searching: the report sees only these saved ads and
    # the ads that its own searches find.
    start_ads: list[int] | None = None


@dataclass(frozen=True)
class CvResult:
    """The result of the first screen."""

    document: CvDocument
    cv: CvForReport
    names: JobNames
    hint: str | None


@dataclass(frozen=True)
class SavedAds:
    count: int
    searched_at: datetime


@dataclass(frozen=True)
class ReportInfo:
    """One line in the list of saved reports."""

    id: int
    job: str
    level: Level
    market: str
    created_at: datetime
    is_done: bool
    is_global: bool
    percent: int | None = None  # the match score of a finished report with enough ads

    @property
    def title(self) -> str:
        return f"{self.job}, {self.level.label} level, {self.market}"


@dataclass(frozen=True)
class Numbers:
    """How far a report is. Copies of the same job count once."""

    found: int
    read: int
    approved: int
    share: float  # of the way until all ads are read, from 0 to 1


class App:
    def __init__(
        self,
        store: Store,
        ai: AiClient,
        jsearch: JSearchClient | None = None,
        theirstack: TheirStackClient | None = None,
        today: date | None = None,
        is_demo: bool = False,
    ):
        self.store = store
        self.is_demo = is_demo
        self._ai = ai
        self._jsearch = jsearch
        self._theirstack = theirstack
        self._today = today
        self._ask = Ask(ai, store)
        self._names = SkillNames(self._ask, store)
        self._percents: dict[int, int | None] = {}  # match scores of finished reports

    @property
    def today(self) -> date:
        return self._today or date.today()

    # --- Before the report ----------------------------------------------------------------

    def check_cv(
        self, file_name: str, content: bytes, target_job: str, country: str, level: Level
    ) -> CvResult:
        """Reads the CV and suggests job titles. Free checks come before AI calls."""
        document = read_cv(file_name, content)
        names = suggest_titles(self._ask, target_job, country)
        facts = read_cv_facts(self._ask, document, names.target_job)
        checks = ats_checks(
            document,
            [(job.name, job.dates) for job in facts.jobs],
            [(degree.name, degree.dates) for degree in facts.degrees],
        )
        cv = CvForReport(skills=facts.skills, text=hide_contacts(document.text), checks=checks)
        return CvResult(document, cv, names, level_hint(facts, level, self.today))

    def saved_ads(
        self, titles: Sequence[str], level: Level, countries: Iterable[str]
    ) -> SavedAds | None:
        """Saved ads count only for exactly the same role, level and market."""
        role_id = find_role(self.store, titles)
        if role_id is None:
            return None
        searched, count = [], 0
        for country in countries:
            searched.append(self.store.last_search(role_id, country, level))
            ads = self.store.ads_of_role(role_id, country)
            days = [(self.today - ad.posted_on).days if ad.posted_on else None for ad in ads]
            count += sum(age_group(age) != "too old" for age in days)
        return SavedAds(count, min(searched)) if count and all(searched) else None

    def credits_left(self) -> int | None:
        """TheirStack credits in the account. This question is free."""
        return self._theirstack.credits_left() if self._theirstack else None

    @property
    def sources(self) -> list[str]:
        clients = {"JSearch": self._jsearch, "TheirStack": self._theirstack}
        return [name for name, client in clients.items() if client]

    # --- The report -----------------------------------------------------------------------

    def start(self, order: ReportOrder) -> int:
        """Saves the order and returns the number of the report."""
        role_id = save_role(self.store, order.request)
        return self.store.add_report(role_id, order.model_dump(mode="json"))

    def run(self, report_id: int, progress: Progress = print) -> ReportData:
        """Makes the report. After a break, it continues with the saved searches and facts."""
        saved = self.store.report(report_id)
        order = ReportOrder.model_validate(saved.request)
        self.store.set_report_status(report_id, "running")
        try:
            make = self._global_report if order.is_global else self._local_report
            report = make(report_id, saved.role_id, order, progress)
        except ServiceError:
            # For example the daily limit of the AI service. Everything until here is saved.
            self.store.set_report_status(report_id, "paused")
            raise
        self.store.finish_report(report_id, report.model_dump(mode="json"))
        return report

    def report(self, report_id: int) -> ReportData | None:
        """None: this report does not exist or is not ready yet."""
        saved = self.store.report(report_id)
        return ReportData.model_validate(saved.data) if saved and saved.data else None

    def reports(self) -> list[ReportInfo]:
        """All saved reports, the newest first."""
        return [self._info(saved) for saved in self.store.reports()]

    def info(self, report_id: int) -> ReportInfo | None:
        saved = self.store.report(report_id)
        return self._info(saved) if saved else None

    def numbers(self, report_id: int) -> Numbers:
        """For the progress page. It only reads, so it can run next to the report."""
        saved = self.store.report(report_id)
        order = ReportOrder.model_validate(saved.request)
        countries = GLOBAL_MARKETS if order.is_global else (order.request.country,)
        searched = {search["country"] for search in self.store.searches_of_report(report_id)}
        found = read = approved = 0
        # The end comes with enough ads or, in a small market, with the last step of the agent.
        share = len(self.store.decisions(report_id)) / MOST_DECISIONS
        for before, country in enumerate(countries):
            pool = self._pool(order.request, saved.role_id, country)
            jobs, facts, used = pool.jobs(), pool.reader.facts(), len(pool.selection().used)
            found += len(jobs)
            read += sum(job.id in facts for job in jobs)
            approved += min(used, ENOUGH) if order.is_global else used
            if order.mode == "saved" or country in searched:
                share = max(share, (before + min(1, used / ENOUGH)) / len(countries))
        return Numbers(found, read, approved, share)

    def global_order(self, report_id: int) -> ReportOrder:
        """The same job and level for the four big markets. It uses only JSearch."""
        order = ReportOrder.model_validate(self.store.report(report_id).request)
        return order.model_copy(update={"mode": "fixed", "is_global": True, "start_ads": None})

    def make_roadmap(
        self, report_id: int, ticked: Iterable[str], *, fresh: bool = False
    ) -> Roadmap:
        """Writes and saves the roadmap for the ticked skills. It uses one or two AI calls."""
        saved = self.store.report(report_id)
        meaning = ReportOrder.model_validate(saved.request).request.meaning
        report = ReportData.model_validate(saved.data)
        roadmap = make_roadmap(self._ask, self._names, report, ticked, meaning, fresh=fresh)
        self.store.save_roadmap(report_id, roadmap.model_dump(mode="json"))
        return roadmap

    def roadmap(self, report_id: int) -> Roadmap | None:
        saved = self.store.report(report_id).roadmap
        return Roadmap.model_validate(saved) if saved else None

    def _local_report(
        self, report_id: int, role_id: int, order: ReportOrder, progress: Progress
    ) -> ReportData:
        request = order.request
        pool = self._pool(request, role_id)
        if order.start_ads is not None:
            pool.only = lambda: {
                *order.start_ads,
                *(ad.id for ad in self.store.ads_of_report(report_id, request.country)),
            }
        collector = None
        if order.mode != "saved":
            collector = Collector(
                request, self.store, role_id, report_id, self._jsearch, self._theirstack,
                known_ads=pool.ads, today=self.today,
            )  # fmt: skip
        insights: list[Insight] = []
        if order.mode == "fixed":
            fixed_search(collector, pool, progress)
        else:
            if collector is None:
                pool.read_new(progress)
            insights = MarketAgent(
                self._ask, pool, self.store, report_id, collector, progress
            ).run()
            pool.read_new(progress)  # a limit can stop the agent before it reads the last ads
        selection = pool.selection()
        next_level_ads = self._next_level_ads(pool, selection)
        return self._build(
            report_id, order, [selection], progress, insights=insights, next_ads=next_level_ads
        )

    def _global_report(
        self, report_id: int, role_id: int, order: ReportOrder, progress: Progress
    ) -> ReportData:
        """The same rules for four big markets. It uses only JSearch and stays separate."""
        request = order.request
        selections = []
        for country in GLOBAL_MARKETS:
            pool = self._pool(request, role_id, country)
            show = _with_country(progress, country)
            if order.mode == "saved":
                pool.read_new(show)
            else:
                collector = Collector(
                    request, self.store, role_id, report_id, self._jsearch, None,
                    country=country, max_requests=request.max_requests // len(GLOBAL_MARKETS),
                    today=self.today,
                )  # fmt: skip
                fixed_search(collector, pool, show)
            selections.append(keep_newest(pool.selection(), ENOUGH))
        return self._build(report_id, order, selections, progress)

    def _build(
        self,
        report_id: int,
        order: ReportOrder,
        selections: list[Selection],
        progress: Progress,
        *,
        insights: Iterable[Insight] = (),
        next_ads: list[JudgedAd] | None = None,
    ) -> ReportData:
        progress("Joining names of the same skill")
        used = [ad for selection in selections for ad in selection.used]
        in_ads = [item.name for ad in (*used, *(next_ads or [])) for item in ad.requirements]
        self._names.learn([*in_ads, *(skill.name for skill in order.cv.skills)])

        progress("Counting and comparing with your CV")
        ads = [ad for selection in selections for ad in selection.ads]
        sources = {copy.source for ad in ads for copy in ad.job.all}
        searches = self.store.searches_of_report(report_id)
        decisions = DecisionLog(self.store.decisions(report_id))
        sources |= {s["source"] for s in searches if not s["query"].endswith("stopped early")}
        return build_report(
            request=order.request,
            market=GLOBAL_MARKET_NAME if order.is_global else country_name(order.request.country),
            selections=selections,
            names=self._names.table(),
            cv=order.cv,
            today=self.today,
            insights=insights,
            steps=decisions.steps() or search_steps(searches),
            sources=sources,
            next_level_ads=next_ads,
            is_global=order.is_global,
            ai=self._ai.label,
        )

    def _info(self, saved: SavedReport) -> ReportInfo:
        order = ReportOrder.model_validate(saved.request)
        request = order.request
        if saved.data and saved.id not in self._percents:  # a finished report never changes
            self._percents[saved.id] = ReportData.model_validate(saved.data).match.percent
        return ReportInfo(
            id=saved.id,
            job=request.target_job,
            level=request.level,
            market=GLOBAL_MARKET_NAME if order.is_global else country_name(request.country),
            created_at=saved.created_at,
            is_done=saved.data is not None,
            is_global=order.is_global,
            percent=self._percents.get(saved.id),
        )

    def _pool(self, request: ReportRequest, role_id: int, country: str | None = None) -> AdPool:
        reader = AdReader(self._ai, self.store, role_id, request)
        return AdPool(
            request, self.store, role_id, reader, self._names, today=self.today, country=country
        )

    def _next_level_ads(self, pool: AdPool, now: Selection) -> list[JudgedAd]:
        """Ads for the next level. They are shown separately and never counted in the report."""
        request = pool.request
        if request.level.next is None:
            return []
        used = {ad.job.id for ad in now.used}
        for_next = request.model_copy(update={"level": request.level.next})
        ads = pool.selection(for_next).used
        return [ad for ad in ads if ad.job.id not in used and ad.level != "No level"]


def _with_country(progress: Progress, country: str) -> Progress:
    """ "USA: Reading ads: 5 of 15"."""
    return lambda message: progress(f"{country_name(country)}: {message}")


def app_from_settings(settings: Settings) -> App:
    """The app with real services. A source without a key is left out."""
    raw = RawStore(settings.data_folder / "raw")
    ai = ai_client(settings.chosen_ai, raw)
    jsearch = JSearchClient(settings.jsearch_key, raw) if settings.jsearch_key else None
    theirstack = TheirStackClient(settings.theirstack_key, raw) if settings.theirstack_key else None
    return App(Store(settings.data_folder / "app.db"), ai, jsearch, theirstack)


def try_ai(choice: AiChoice, settings: Settings) -> TestResult:
    """Tries a choice before it is saved. It uses two AI calls and never the CV."""
    return check_models(ai_client(choice, RawStore(settings.data_folder / "raw")))


def demo_app(folder: Path, today: date | None = None, *, pause: float = 0) -> App:
    """The same app with invented ads and prepared AI answers. It needs no keys."""
    day = today or date.today()
    store = Store(folder / "demo.db")
    services = DemoAi(pause), DemoJSearch(day), DemoTheirStack(day)
    return App(store, *services, day, is_demo=True)


DEMO_CV = DEMO_FOLDER / "demo_cv.docx"
DEMO_JOB = "QA Engineer"
DEMO_MARKETS = ("EG", "JO")  # the demo has ads for these countries (and for "Go global")
