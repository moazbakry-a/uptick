"""A report that is being made, that is stopped, and that has to wait for tomorrow."""

import threading

from clients.demo import DemoAi
from tests.test_other_reports import TiredAi


class WaitingAi(DemoAi):
    """Stops at the first ad until the test allows it to go on."""

    def __init__(self):
        super().__init__()
        self.may_go_on = threading.Event()
        self.is_reading = threading.Event()

    def read(self, prompt, answer_type, *, step, strong=False):
        if step == "ad_facts":
            self.is_reading.set()
            assert self.may_go_on.wait(timeout=20)
        return super().read(prompt, answer_type, step=step, strong=strong)


def started(ai: DemoAi, real):
    site = real(ai)
    number = site.start_report(site.check_cv())["id"]
    return site, f"reports/{number}"


def test_the_progress_is_shown_until_the_report_opens(real):
    ai = WaitingAi()
    site, address = started(ai, real)
    assert ai.is_reading.wait(timeout=20)
    page = site.get(address)
    assert not page["is_done"] and page["is_running"]
    assert page["phase"] == "analyze" and page["messages"]
    assert page["found"] > page["read"] == page["approved"] == 0
    assert page == site.get(f"{address}/progress")
    assert site.get("start")["reports"][0]["is_running"]
    second = site.start_report(site.check_cv(), status=409)
    assert second["error"] == "A report is being made. Please wait until it is ready."

    ai.may_go_on.set()
    site.wait()
    assert site.get(address)["match"]["percent"] == 63
    assert site.get("start")["reports"][0]["percent"] == 63


def test_the_last_step_shows_the_numbers_of_the_finished_report(demo):
    end = demo.get("reports/1/progress")
    assert end["is_done"] and end["phase"] == "match" and end["percent"] == 100
    assert (end["found"], end["read"], end["approved"]) == (81, 80, 50)
    assert demo.get("reports/1")["ads_used"] == 50


def test_a_report_can_be_stopped_and_continued(real):
    ai = WaitingAi()
    site, address = started(ai, real)
    assert ai.is_reading.wait(timeout=20)
    site.post(f"{address}/stop")
    assert site.get(address)["is_stopping"]
    ai.may_go_on.set()
    site.wait()
    page = site.get(address)
    assert not page["is_running"] and page["error"] == "Stopped. Everything until here is saved."
    assert page["was_stopped"] and page["phase"] == "analyze" and 0 < page["read"] < page["found"]
    site.post(f"{address}/continue")
    site.wait()
    assert site.get(address)["match"]["percent"] == 63


def test_a_report_can_continue_after_the_daily_limit(real):
    ai = TiredAi(calls=6)
    site, address = started(ai, real)
    site.wait()
    page = site.get(address)
    assert page["error"] == "The daily limit is reached." and not page["was_stopped"]
    [line] = site.get("start")["reports"]
    assert not line["is_done"] and not line["is_running"]
    site.get(f"{address}/roadmap", status=409)

    ai.calls = 1000
    site.post(f"{address}/continue")
    site.wait()
    assert site.get(address)["match"]["percent"] == 63
