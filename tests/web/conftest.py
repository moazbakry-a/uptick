"""Opens the demo or the real app. All reports come from the demo data."""

import shutil

import pytest

from app.state import Services
from clients.demo import DemoAi, DemoJSearch, DemoTheirStack
from core.pipeline import App, demo_app
from db.store import Store
from tests.helpers import TODAY, make_report
from tests.web.site import Site

KEYS = ("GEMINI_API_KEY", "JSEARCH_API_KEY", "THEIRSTACK_API_KEY")


@pytest.fixture(scope="session")
def finished_reports(tmp_path_factory):
    """A data folder with two finished demo reports. Making them only once saves time."""
    folder = tmp_path_factory.mktemp("finished")
    app = demo_app(folder / "demo", TODAY)
    make_report(app, country="EG", mode="agent")
    make_report(app, country="JO", mode="agent")
    return folder


@pytest.fixture
def env_file(tmp_path, no_other_settings):
    """Writes an invented .env with these keys."""

    def write(*keys):
        lines = [f"DATA_FOLDER={(tmp_path / 'data').as_posix()}", *(f"{k}=invented" for k in keys)]
        (tmp_path / ".env").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return tmp_path / ".env"

    return write


@pytest.fixture
def demo(tmp_path, env_file, finished_reports) -> Site:
    """The demo, which already has two finished reports. There are no keys."""
    shutil.copytree(finished_reports, tmp_path / "data", dirs_exist_ok=True)
    return Site(Services(env_file(), demo_pause=0), "demo")


@pytest.fixture
def real(tmp_path, env_file):
    """The real app with invented keys and with stand-ins for the services."""

    def open_app(ai: DemoAi | None = None, keys=KEYS) -> Site:
        def make_app(settings):
            jsearch = DemoJSearch(TODAY) if settings.jsearch_key else None
            theirstack = DemoTheirStack(TODAY) if settings.theirstack_key else None
            store = Store(settings.data_folder / "app.db")
            return App(store, ai or DemoAi(), jsearch, theirstack, TODAY)

        return Site(Services(env_file(*keys), make_app, demo_pause=0), "real")

    return open_app
