"""Reports that are being made right now.

A report can take many minutes. It runs in its own thread, so a closed or reloaded page does not
stop it, and a second click can't start it twice.
"""

import threading
import traceback
from dataclasses import dataclass, field

from core.pipeline import App, ServiceError

TEMPORARY = ("The agent plans", "Reading ads")  # messages that the next message replaces
STOPPED = "Stopped. Everything until here is saved."
UNEXPECTED = (
    "Something went wrong. The exact error is in the window where the app was started. "
    "Everything until here is saved."
)


class Stopped(ServiceError):
    """The user clicked on "Stop"."""


@dataclass
class Run:
    report_id: int
    messages: list[str] = field(default_factory=list)
    error: str = ""
    is_active: bool = True
    may_go_on: bool = True

    def add(self, message: str) -> None:
        """The report says what it does next. Before every step, it can also be stopped."""
        if not self.may_go_on:
            raise Stopped(STOPPED)
        if self.messages and any(text in self.messages[-1] for text in TEMPORARY):
            self.messages.pop()
        self.messages.append(message)


class Runs:
    """Only one report at a time: two reports would use up the same free limits."""

    def __init__(self, app: App):
        self._app = app
        self._lock = threading.Lock()
        self._last: Run | None = None
        self._thread: threading.Thread | None = None

    @property
    def active(self) -> Run | None:
        return self._last if self._last and self._last.is_active else None

    def last(self, report_id: int) -> Run | None:
        return self._last if self._last and self._last.report_id == report_id else None

    def start(self, report_id: int) -> bool:
        """Starts or continues a report. False means that another report is still running."""
        with self._lock:
            if self.active:
                return self.active.report_id == report_id
            self._last = run = Run(report_id)
        self._thread = threading.Thread(target=self._work, args=(run,), daemon=True)
        self._thread.start()
        return True

    def stop(self, report_id: int) -> None:
        """The step that runs now still ends, so a paid search is never lost."""
        if self.active and self.active.report_id == report_id:
            self.active.may_go_on = False

    def wait(self) -> None:
        """For tests."""
        if self._thread:
            self._thread.join()

    def _work(self, run: Run) -> None:
        try:
            self._app.run(run.report_id, run.add)
        except ServiceError as error:
            run.error = str(error)
        except Exception:
            traceback.print_exc()
            run.error = UNEXPECTED
        finally:
            run.is_active = False
