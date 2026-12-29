"""The app can be closed at any moment. The report continues later, and nothing is paid twice."""

import json
import re
import shutil
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta

import pytest
from pydantic import SecretStr

from clients.jsearch import JSearchClient
from clients.raw_store import RawStore
from clients.theirstack import BALANCE_URL, TheirStackClient
from core.pipeline import App, ReportOrder
from db.store import Store
from tests.fake_market import COUNTS, CV, ENTRY, FINISH, NEW, READ, REQUEST, FakeAgent, call
from tests.helpers import TODAY, FakeResponse

KEY = SecretStr("invented")
STEPS = [call("search_jsearch", title="QA Engineer", pages=3), READ, NEW, READ, COUNTS, FINISH]
SAVING = (
    "save_search", "save_facts", "save_answer", "save_skill_names", "add_decision",
    "finish_decision", "finish_report",
)  # fmt: skip


class Services:
    """The connection to JSearch (25 ads) and TheirStack (30 ads). It counts what we pay."""

    def __init__(self, paid=()):
        self.paid = Counter(paid)
        self.before_request = lambda: None

    def request(self, method, url, *, params=None, json=None, **details):
        self.before_request()
        if url == BALANCE_URL:
            return FakeResponse(body={"credits_left": 350 - self.paid["theirstack"]})
        if params:
            self.paid["jsearch"] += 1
            start = int(params.get("cursor", 0))
            jobs = [_ad(number) for number in range(start, min(start + 10, 25))]
            cursor = str(start + 10) if start + 10 < 25 else None
            return FakeResponse(body={"data": {"jobs": jobs, "cursor": cursor}})
        jobs = [_ad(number) for number in range(100, 130) if number not in json["job_id_not"]]
        self.paid["theirstack"] += len(jobs[: json["limit"]])
        return FakeResponse(body={"data": jobs[: json["limit"]]})


def _ad(number: int) -> dict:
    """One ad with the field names of both services."""
    text, day = f"{ENTRY}\n1 years\nJob {number}", str(TODAY - timedelta(20))
    return {
        "job_id": f"js-{number}", "id": number, "job_title": "QA Engineer",
        "employer_name": f"Company {number}", "company": f"Company {number}",
        "job_description": text, "description": text,
        "job_posted_at_datetime_utc": day, "date_posted": day,
    }  # fmt: skip


class SteadyAgent(FakeAgent):
    """Chooses the next step from the situation, so it chooses the same step after a break."""

    def choose_tool(self, instructions, situation, tools):
        done = situation.split("Your decisions so far:")[1].split("Now:")[0]
        return self.decisions[len(re.findall(r"^\d+\. ", done, re.MULTILINE))]


def open_app(folder, services: Services) -> App:
    """The real clients, only the connection is a stand-in."""
    raw = RawStore(folder / "raw")
    jsearch, theirstack = JSearchClient(KEY, raw, services), TheirStackClient(KEY, raw, services)
    return App(Store(folder / "app.db"), SteadyAgent(*STEPS), jsearch, theirstack, TODAY)


def finish(app: App, number: int):
    """The report and its costs as the app counts them."""
    report, counted = app.run(number, lambda message: None), Counter()
    for search in app.store.searches_of_report(number):
        counted[search["source"]] += search["cost"]
    return report, counted


def make_older(folder, days: int) -> None:
    """The same files as after a break of some days."""

    def older(time: str) -> str:
        return (datetime.fromisoformat(time) - timedelta(days)).isoformat()

    for file in (folder / "raw").rglob("*.json"):
        saved = json.loads(file.read_text(encoding="utf-8"))
        saved["received_at"] = older(saved["received_at"])
        file.write_text(json.dumps(saved), encoding="utf-8")
    with closing(sqlite3.connect(folder / "app.db")) as database, database:
        database.create_function("older", 1, older)
        database.execute("UPDATE reports SET created_at = older(created_at)")


@pytest.mark.parametrize(
    ("kind", "days"), [("agent", 0), ("agent", 3), ("fixed", 0), ("fixed", 3), ("global", 3)]
)
def test_the_app_is_closed_at_any_moment(tmp_path, kind, days):
    """A normal run copies the folder of the app before every request and before every saving.

    Each copy is what stays on the disk if the computer stops at this moment. The report continues
    immediately or after some days.
    """
    options = {"mode": "fixed", "is_global": True} if kind == "global" else {"mode": kind}
    services, moments = Services(), []

    def copy_folder():
        folder = tmp_path / f"moment {len(moments) + 1}"
        shutil.copytree(tmp_path / "app", folder)
        moments.append((folder, Counter(services.paid)))

    def with_copy(method):
        return lambda *args, **more: (copy_folder(), method(*args, **more))[1]

    app = open_app(tmp_path / "app", services)
    number = app.start(ReportOrder(request=REQUEST, cv=CV, **options))
    services.before_request = copy_folder
    for name in SAVING:
        setattr(app.store, name, with_copy(getattr(app.store, name)))
    normal, counted = finish(app, number)
    assert normal.ads_used >= 50
    assert counted == services.paid
    assert len(moments) > 20

    # The global report is the fixed search for four countries, so some moments are enough.
    for folder, paid in moments[:: 5 if kind == "global" else 1]:
        make_older(folder, days)
        later = Services(paid)
        assert finish(open_app(folder, later), number) == (normal, counted), folder.name
        assert later.paid == services.paid, folder.name
