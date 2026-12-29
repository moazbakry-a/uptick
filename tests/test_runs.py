"""Reports in the background: one at a time, and an error never loses anything."""

import threading

import pytest

from app.runs import STOPPED, UNEXPECTED, Runs
from core.pipeline import ServiceError


class SlowApp:
    """Stands in for the app. A report ends when the test allows it."""

    def __init__(self, error: Exception | None = None):
        self.error = error
        self.started: list[int] = []
        self.may_end = threading.Event()

    def run(self, report_id, progress):
        self.started.append(report_id)
        for message in (
            "The agent plans step 1", "Step 1: Read the new ads",
            "Reading ads: 5 of 10", "Reading ads: 10 of 10",
        ):  # fmt: skip
            progress(message)
        assert self.may_end.wait(timeout=10)
        if self.error:
            raise self.error


def finished(runs: Runs, app: SlowApp) -> Runs:
    app.may_end.set()
    runs.wait()
    return runs


def test_only_one_report_runs_at_a_time():
    app = SlowApp()
    runs = Runs(app)
    assert runs.active is None
    assert runs.start(1)
    assert not runs.start(2), "another report is running"
    assert runs.start(1), "a second click on the same report is fine"
    assert runs.active.report_id == 1
    assert runs.last(2) is None

    finished(runs, app)
    assert runs.active is None
    assert not runs.last(1).error
    assert runs.start(2)
    finished(runs, app)
    assert app.started == [1, 2], "the second click did not start the report again"


def test_old_progress_numbers_disappear():
    app = SlowApp()
    runs = Runs(app)
    runs.start(1)
    finished(runs, app)
    assert runs.last(1).messages == ["Step 1: Read the new ads", "Reading ads: 10 of 10"]


def test_a_known_problem_is_explained():
    app = SlowApp(ServiceError("The daily limit is reached."))
    runs = Runs(app)
    runs.start(1)
    assert finished(runs, app).last(1).error == "The daily limit is reached."


def test_an_unexpected_error_is_not_shown_on_the_screen(capsys):
    app = SlowApp(ValueError("strange detail"))
    runs = Runs(app)
    runs.start(1)
    assert finished(runs, app).last(1).error == UNEXPECTED
    assert "strange detail" in capsys.readouterr().err, "but the window of the app shows it"


def test_a_report_can_be_stopped_and_continued():
    class LongApp(SlowApp):
        def run(self, report_id, progress):
            super().run(report_id, progress)
            progress("The next step")
            self.finished = True

    app = LongApp()
    runs = Runs(app)
    runs.start(1)
    runs.stop(2)  # another report: nothing happens
    assert runs.active.may_go_on
    runs.stop(1)
    finished(runs, app)
    assert runs.last(1).error == STOPPED
    assert not hasattr(app, "finished")
    runs.start(1)
    assert not finished(runs, app).last(1).error
    assert app.finished


@pytest.mark.parametrize("error", [ServiceError("Limit"), ValueError("strange")])
def test_a_report_can_continue_after_an_error(error):
    app = SlowApp(error)
    runs = Runs(app)
    runs.start(1)
    finished(runs, app)
    app.error = None
    assert runs.start(1)
    assert not finished(runs, app).last(1).error
