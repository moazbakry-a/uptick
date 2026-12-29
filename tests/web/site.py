"""The web app without a browser: it sends the same requests as the pages."""

from fastapi.testclient import TestClient

from app.main import make_web_app
from app.state import Services, Space
from core.pipeline import DEMO_CV, demo_app
from core.report import ReportData
from tests.helpers import TODAY

EGYPT, JORDAN = 1, 2  # the numbers of the two finished demo reports
NAMES = {"found": "Found", "improve": "Needs improvement", "none": "Not found"}


class Site:
    """The demo or the real app, as the pages see it."""

    def __init__(self, services: Services, space: str):
        self.services = services
        self.space = space
        web = make_web_app(services)
        self.client = TestClient(web, base_url="http://localhost", raise_server_exceptions=False)

    def _address(self, path: str) -> str:
        return path if path.startswith("/") else f"/api/{self.space}/{path}"

    def get(self, path: str, status: int = 200) -> dict:
        answer = self.client.get(self._address(path))
        assert answer.status_code == status, answer.text
        return answer.json()

    def post(self, path: str, json: dict | None = None, status: int = 200, **options) -> dict:
        body = {} if "data" in options else {"json": json or {}}
        answer = self.client.post(self._address(path), headers={"X-Uptick": "1"}, **body, **options)
        assert answer.status_code == status, answer.text
        return answer.json()

    def check_cv(self, file=DEMO_CV, status: int = 200, **changes) -> dict:
        data = {"job": "QA Engineer", "country": "EG", "level": "entry", **changes}
        files = {"file": (file.name, file.read_bytes())} if file else None
        return self.post("cv", data=data, files=files, status=status)

    def start_report(self, cv: dict, status: int = 200, **changes) -> dict:
        return self.post("reports", {"cv": cv["id"], "mode": "agent", **changes}, status=status)

    @property
    def data(self) -> Space:
        return self.services.demo() if self.space == "demo" else self.services.real()

    def wait(self) -> None:
        """The report is made in the background. The page asks again every second."""
        self.data.runs.wait()


def report_of(folder, number: int) -> ReportData:
    return demo_app(folder / "demo", TODAY).report(number)
