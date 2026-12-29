"""Small markets, the global report, breaks and saved ads, with the demo data."""

from itertools import pairwise

import pytest

from clients.demo import DemoAi, DemoJSearch, DemoTheirStack
from clients.errors import LimitReached
from core.models import Level
from core.pipeline import App, demo_app
from db.store import Store
from tests.helpers import TODAY, make_report, order_for

# --- Few ads and Go global ----------------------------------------------------------------


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    return demo_app(tmp_path_factory.mktemp("jordan"), TODAY)


@pytest.fixture(scope="module")
def small_market(app):
    return make_report(app, country="JO")


def test_a_small_market_shows_counts(small_market):
    assert small_market.confidence == "Very low"
    assert small_market.ads_used < 20
    assert all(
        f"of {small_market.ads_used} ads" in s.market.required_in for s in small_market.skills
    )
    assert {row.country for row in small_market.ads} == {"JO"}


def test_the_global_report_is_separate(app, small_market):
    world = make_report(app, country="JO", is_global=True)
    assert world.market == "USA, UK, Canada and Germany"
    assert {row.country for row in world.ads} == {"US", "GB", "CA", "DE"}
    assert {row.source for row in world.ads} == {"JSearch"}
    assert not {row.id for row in world.ads} & {row.id for row in small_market.ads}
    names = {skill.name for skill in world.skills}
    assert "SQL" in names
    assert not names & {"Work permit", "German", "English"}
    assert make_report(app, country="JO", mode="saved").skills == small_market.skills


def the_way(app, order) -> list[float]:
    """How far the report is, before each of its steps."""
    number, way = app.start(order), []
    app.run(number, lambda message: way.append(app.numbers(number).share))
    return way


@pytest.mark.parametrize("country", ["EG", "JO"])
def test_the_progress_goes_from_the_start_to_the_end(tmp_path, country):
    app = demo_app(tmp_path, TODAY)
    way = the_way(app, order_for(app, country=country, mode="agent"))
    assert way[0] == 0 and way[-1] == 1
    # The ring always moves a little. It never waits at the end while the app still works.
    places = sorted({round(share, 2) for share in way})
    assert max(b - a for a, b in pairwise(places)) < 0.2
    assert sum(share == 1 for share in way) < len(way) / 4


def test_every_market_is_one_part_of_the_way(tmp_path):
    app = demo_app(tmp_path, TODAY)
    make_report(app, country="JO")
    way = the_way(app, app.global_order(1))
    assert way == sorted(way) and way[0] == 0
    assert {0.25, 0.5, 0.75} <= {share // 0.25 * 0.25 for share in way}


def test_go_global_keeps_the_job_and_the_level(app, small_market):
    local, order = order_for(app, country="JO"), app.global_order(1)
    assert (order.is_global, order.mode, order.start_ads) == (True, "fixed", None)
    assert (order.request, order.cv) == (local.request, local.cv)


def test_the_list_of_reports_starts_with_the_newest(app, small_market):
    number = app.start(app.global_order(1))
    newest, *others = app.reports()
    assert newest == app.info(number)
    assert newest.title == "QA Engineer, Entry level, USA, UK, Canada and Germany"
    assert (newest.is_done, newest.is_global) == (False, True)
    assert (others[-1].title, others[-1].is_done) == ("QA Engineer, Entry level, Jordan", True)
    assert app.report(number) is None
    assert app.info(999) is None


# --- Breaks and saved ads -----------------------------------------------------------------


class TiredAi(DemoAi):
    """Stops after some calls, like the real service at its daily limit."""

    def __init__(self, calls):
        super().__init__()
        self.calls = calls

    def read(self, *args, **options):
        if self.calls == 0:
            raise LimitReached("The daily limit is reached.")
        self.calls -= 1
        return super().read(*args, **options)


class CountingJSearch(DemoJSearch):
    calls = 0

    def search_page(self, *args):
        self.calls += 1
        return super().search_page(*args)


@pytest.fixture(scope="module")
def egypt(tmp_path_factory):
    """An app with one finished report for Egypt."""
    app = demo_app(tmp_path_factory.mktemp("egypt"), TODAY)
    return app, make_report(app)


def test_a_report_continues_after_a_daily_limit(tmp_path, egypt):
    _, report = egypt
    gemini, jsearch = TiredAi(calls=9), CountingJSearch(TODAY)
    app = App(Store(tmp_path / "app.db"), gemini, jsearch, DemoTheirStack(TODAY), TODAY)
    report_id = app.start(order_for(app))
    with pytest.raises(LimitReached):
        app.run(report_id, lambda message: None)
    assert app.store.report(report_id).status == "paused"
    searches = jsearch.calls

    gemini.calls = 100
    assert app.run(report_id, lambda message: None).skills == report.skills
    assert app.store.report(report_id).status == "done"
    assert jsearch.calls == searches  # finished searches are not repeated
    assert app.report(report_id).skills == report.skills


def test_saved_ads_belong_to_one_role_level_and_market(egypt):
    app, _ = egypt
    saved = app.saved_ads(["Software Tester"], Level.ENTRY, ["EG"])
    assert saved.count > 80
    assert app.saved_ads(["QA Engineer"], Level.SENIOR, ["EG"]) is None
    assert app.saved_ads(["QA Engineer"], Level.ENTRY, ["AE"]) is None
    assert app.saved_ads(["Cook"], Level.ENTRY, ["EG"]) is None


def test_the_same_ads_for_a_higher_level(egypt):
    app, _ = egypt
    senior = make_report(app, level=Level.SENIOR)
    assert {row.level for row in senior.ads if row.used} <= {"Senior", "No level"}
    assert "Selenium" in {skill.name for skill in senior.must_haves}
