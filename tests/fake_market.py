"""A small invented job market with an agent that does what a test tells it."""

from datetime import timedelta

from clients.ai import ToolCall
from clients.errors import LimitReached
from clients.found_ad import FoundAd
from clients.jsearch import JSearchPage
from clients.theirstack import TheirStackPage
from core.agent_log import DecisionLog
from core.models import Level, ReportRequest
from core.pipeline import App, ReportOrder
from core.report import CvForReport
from db.store import Store
from tests.helpers import TODAY, FakeAi, need, part

REQUEST = ReportRequest(
    target_job="QA Engineer",
    meaning="Tests software.",
    level=Level.ENTRY,
    country="EG",
    titles=("QA Engineer", "Software Tester"),
    removed_titles=("Quality Controller",),
    related_titles=("Support Engineer",),
)
CV = CvForReport(skills=[], text="", checks=[])
ENTRY, SENIOR, RELATED = "Test our app", "Lead our test team", "Help our customers"
SKILLS = [need("Selenium", ENTRY), need("Java", ENTRY)]


def answer(quote: str, years: int, match: str = "target") -> dict:
    parts = [part(years=years, years_quote=f"{years} years")]
    return {
        "match": match, "match_quote": quote, "parts": [p.model_dump() for p in parts],
        "junior_signs": [], "senior_signs": [],
        "requirements": [item.model_dump() for item in SKILLS] if quote == ENTRY else [],
    }  # fmt: skip


def call(name: str, **arguments) -> ToolCall:
    return ToolCall(name, {"reason": "A test.", **arguments})


SEARCH = call("search_jsearch", title="QA Engineer", pages=1)
NEW = call("search_theirstack", titles=["QA Engineer"], window="0-90")
OLDER = call("search_theirstack", titles=["QA Engineer"], window="91-180")
RELATED_JOB = call("search_jsearch", title="Support Engineer", pages=1)
READ, COUNTS = call("read_ads"), call("get_counts")
IDEA = {
    "text": "Selenium and Java are asked together.",
    "action": "Learn both of them.",
    "skills": ["Selenium", "Java"],
    "ad_ids": [1, 2, 3],
}
FINISH = call("finish", insights=[IDEA])
ENOUGH_NEW = ("theirstack", "QA Engineer", ENTRY, 55, 10)  # see FakeSites


class FakeAgent(FakeAi):
    """Gives the prepared decisions one by one and repeats the last one."""

    def __init__(self, *decisions: ToolCall):
        related = answer(RELATED, 1, "related")
        super().__init__({ENTRY: answer(ENTRY, 1), SENIOR: answer(SENIOR, 6), RELATED: related})
        self.decisions = list(decisions)
        self.situations: list[str] = []
        self.tools: list[set[str]] = []
        self.limit: LimitReached | None = None

    def read(self, prompt, answer_type, *, step, strong=False):
        if step == "skill_names":
            return answer_type.model_validate({"groups": []})
        return super().read(prompt, answer_type, step=step, strong=strong)

    def choose_tool(self, instructions, situation, tools):
        if self.limit:
            raise self.limit
        self.situations.append(situation)
        self.tools.append({tool["name"] for tool in tools})
        return self.decisions.pop(0) if len(self.decisions) > 1 else self.decisions[0]


class FakeSites:
    """Both job sites. JSearch finds ads by title, TheirStack by title and age."""

    def __init__(self, *groups: tuple):
        """groups: (source, title, sentence, number of ads, age in days)"""
        self.ads = [
            (source, title, sentence, days, 1000 * number + one)
            for number, (source, title, sentence, count, days) in enumerate(groups, 1)
            for one in range(count)
        ]
        self.requests: list[dict] = []

    def search_page(self, query, country, language="", cursor=None, paid_since=None):
        self.requests.append({"query": query, "country": country})
        title = query.split(" in ")[0]
        found = [ad for ad in self.ads if ad[:2] == ("jsearch", title)]
        return JSearchPage([self._ad(ad, country) for ad in found], None, cost=1)

    def credits_left(self):
        return 350

    def search(self, filters, paid_since=None):
        self.requests.append(filters)
        youngest = filters.get("posted_at_min_age_days", 0)
        found = [
            ad
            for ad in self.ads
            if ad[0] == "theirstack"
            and ad[1] in filters["job_title_or"]
            and youngest <= ad[3] <= filters["posted_at_max_age_days"]
            and ad[4] not in filters["job_id_not"]
        ][: filters["limit"]]
        return TheirStackPage([self._ad(ad, "EG") for ad in found], cost=len(found))

    def _ad(self, ad, country):
        source, title, sentence, days, number = ad
        years = 6 if sentence == SENIOR else 1
        return FoundAd(
            source=source, source_id=str(number), title=title, company=f"Company {number}",
            text=f"{sentence}\n{years} years\nJob {number}", country=country,
            posted_on=TODAY - timedelta(days),
        )  # fmt: skip


class Run:
    """One report with a fake agent and fake job sites."""

    def __init__(self, folder, sites: FakeSites, *decisions: ToolCall, request=REQUEST):
        self.store = Store(folder / "app.db")
        self.agent, self.sites = FakeAgent(*decisions), sites
        self.app = App(self.store, self.agent, sites, sites, TODAY)
        self.report_id = self.app.start(ReportOrder(request=request, cv=CV))
        self.report = None

    def go(self):
        self.report = self.app.run(self.report_id, lambda message: None)
        return self

    @property
    def log(self) -> DecisionLog:
        return DecisionLog(self.store.decisions(self.report_id))

    @property
    def refusals(self) -> list[str]:
        return self.log.refusals
