"""Small stand-ins for real services, and short ways to write test ads."""

import json
import re
from datetime import date

from core.ad_filter import JudgedAd, Selection
from core.ad_reader import AdFacts, AdPart, Requirement
from core.collect import JSEARCH
from core.cv_skills import CvSkill
from core.dedupe import Job
from core.models import Level, ReportRequest
from core.pipeline import DEMO_CV, ReportOrder
from core.report import CvForReport, build_report
from db.store import SavedAd

TODAY = date(2026, 12, 28)

# --- Services -----------------------------------------------------------------------------


class FakeResponse:
    def __init__(self, status_code=200, body=None, headers=None):
        self.status_code = status_code
        self.headers = headers or {}
        self._body = body
        self.text = body if isinstance(body, str) else json.dumps(body)

    def json(self):
        if isinstance(self._body, str):
            raise ValueError("not JSON")
        return self._body


class FakeSession:
    """Gives the prepared responses one by one and remembers every request."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def request(self, method, url, **details):
        self.requests.append({"method": method, "url": url, **details})
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def post(self, url, **details):
        return self.request("POST", url, **details)


class FakeAi:
    """Reads ads with prepared answers: a sentence that is in the ad -> its facts."""

    label = "Fake AI"
    reader_model = agent_model = "fake"

    def __init__(self, answers: dict[str, dict]):
        self.answers = answers
        self.calls: list[int] = []  # number of ads in every call
        self.forget: set[str] = set()  # sentences that are ignored in calls with several ads

    def read(self, prompt, answer_type, *, step, strong=False):
        assert step == "ad_facts"
        texts = re.findall(r'<ad number="(\d+)">\n(.*?)\n</ad>', prompt, re.DOTALL)
        self.calls.append(len(texts))
        found = []
        for number, text in texts:
            sentence = next(sentence for sentence in self.answers if sentence in text)
            if len(texts) == 1 or sentence not in self.forget:
                found.append({"ad": int(number), **self.answers[sentence]})
        return answer_type.model_validate({"ads": found})


# --- Ads ----------------------------------------------------------------------------------


def ad(number=1, title="Software Tester", text="", posted_on=TODAY, **changes) -> SavedAd:
    values = {"source": JSEARCH, "source_id": f"ad-{number}", "country": "EG", "city": "Cairo"}
    values |= {"company": f"Company {number}", "closed_on": None, "link": "", "publisher": ""}
    return SavedAd(id=number, title=title, text=text, posted_on=posted_on, **{**values, **changes})


def part(name="all", words=(), quote="", years=None, years_quote="") -> AdPart:
    return AdPart(
        name=name, level_words=list(words), level_quote=quote, min_years=years,
        years_quote=years_quote,
    )  # fmt: skip


def need(name, quote="", part="all", **changes) -> Requirement:
    values = {"type": "tool_or_skill", "required": True, "level_words": "", **changes}
    return Requirement(name=name, quote=quote or name, part=part, **values)


def facts(**changes) -> AdFacts:
    values = {"ad": 1, "match": "target", "match_quote": "Test our app", "parts": [part()]}
    values |= {"junior_signs": [], "senior_signs": [], "requirements": []}
    return AdFacts(**{**values, **changes})


# --- Reports ------------------------------------------------------------------------------


def in_cv(name, level_words="", years=None, type="tool_or_skill"):
    quote = f"{level_words} {name}".strip()
    return CvSkill(
        name=name, type=type, quote=quote, level_words=level_words, years=years, proof=""
    )


def report_with(*cv, level=Level.ENTRY, ads=(), cv_text="", **counts):
    """A report with 20 ads. With Playwright=10, ten of them require Playwright."""
    requirements = [
        [need(name.replace("_", " ")) for name, count in counts.items() if number <= count]
        for number in range(1, 21)
    ]
    requirements += ads
    used = [
        JudgedAd(Job(ad(number)), True, "Entry level.", "Entry", tuple(items), "target new")
        for number, items in enumerate(requirements, start=1)
    ]
    request = ReportRequest(
        target_job="QA Engineer", level=level, country="EG", titles=("QA Engineer",)
    )
    return build_report(
        request=request,
        market="Egypt",
        selections=[Selection(tuple(used), used_older=False, related_titles=())],
        names={},
        cv=CvForReport(skills=list(cv), text=cv_text, checks=[]),
        today=TODAY,
    )


# --- Whole reports with the demo data -----------------------------------------------------


def order_for(app, country="EG", level=Level.ENTRY, mode="fixed", **changes):
    result = app.check_cv(DEMO_CV.name, DEMO_CV.read_bytes(), "QA Engineer", country, level)
    request = result.names.request(level, country)
    return ReportOrder(request=request, cv=result.cv, mode=mode, **changes)


def make_report(app, **changes):
    return app.run(app.start(order_for(app, **changes)), lambda message: None)
