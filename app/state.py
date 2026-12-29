"""What the app remembers while it runs: the demo, the real app and the CVs that were checked."""

import secrets
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.runs import Runs
from core.config import ENV_FILE, Settings, load_settings
from core.models import Level
from core.pipeline import App, CvResult, app_from_settings, demo_app

DEMO_PAUSE = 0.15  # seconds for each invented AI answer, so the progress can be seen
KEPT_CVS = 5


@dataclass(frozen=True)
class CheckedCv:
    """The result of the CV check, until the report starts. It is only in the memory."""

    result: CvResult
    country: str
    level: Level
    credits_left: int | None  # None: unknown
    credits_problem: str = ""


@dataclass
class Space:
    """The demo or the real app. Their reports are never mixed."""

    app: App
    runs: Runs = field(init=False)
    cvs: OrderedDict[str, CheckedCv] = field(default_factory=OrderedDict)

    def __post_init__(self) -> None:
        self.runs = Runs(self.app)

    def keep(self, cv: CheckedCv) -> str:
        """Returns a name for this CV. Only the newest ones are kept."""
        name = secrets.token_urlsafe(12)
        self.cvs[name] = cv
        while len(self.cvs) > KEPT_CVS:
            self.cvs.popitem(last=False)
        return name


class Services:
    def __init__(
        self,
        env_file: Path = ENV_FILE,
        make_app: Callable[[Settings], App] = app_from_settings,
        demo_pause: float = DEMO_PAUSE,
    ):
        self.env_file = env_file
        self._make_app = make_app
        self._demo_pause = demo_pause
        self._lock = threading.Lock()
        self._demo: Space | None = None
        self._real: Space | None = None
        self._version: int | None = None

    def settings(self) -> Settings:
        return load_settings(self.env_file)

    def demo(self) -> Space:
        with self._lock:
            if self._demo is None:
                folder = self.settings().data_folder / "demo"
                self._demo = Space(demo_app(folder, pause=self._demo_pause))
            return self._demo

    def real(self) -> Space | None:
        """None means that a key is missing. New settings count after the running report."""
        with self._lock:
            version = self.env_file.stat().st_mtime_ns if self.env_file.exists() else 0
            is_busy = self._real is not None and self._real.runs.active is not None
            if version != self._version and not is_busy:
                settings, before = self.settings(), self._real
                self._real = Space(self._make_app(settings)) if settings.can_search else None
                if self._real and before:
                    self._real.cvs = before.cvs
                self._version = version
            return self._real
