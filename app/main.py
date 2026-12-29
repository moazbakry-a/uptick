"""The web server. It gives the pages in app/static small JSON answers.

Only this computer can open it, because it shows a private CV and can spend credits.
"""

import mimetypes
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as WebProblem
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import views
from app.runs import UNEXPECTED
from app.state import CheckedCv, Services, Space
from core.ai_services import LONGEST_NAME, SERVICES, AiChoice, save_choice
from core.cv_reader import CvProblem
from core.export import file_name, report_markdown, roadmap_csv
from core.markets import COUNTRIES, GLOBAL_MARKET_NAME, GLOBAL_MARKETS
from core.models import Level
from core.pipeline import (
    DEMO_CV,
    DEMO_JOB,
    DEMO_MARKETS,
    Mode,
    ReportInfo,
    ReportOrder,
    ServiceError,
    try_ai,
)
from core.report import ReportData
from core.report_pdf import report_pdf
from core.roadmap import Roadmap
from core.roadmap_pdf import roadmap_pdf
from core.titles import JobProblem

STATIC = Path(__file__).with_name("static")
mimetypes.add_type("text/javascript", ".js")  # some Windows computers say "text/plain"
LARGEST_CV = 10 * 1024 * 1024
OUR_HEADER = "x-uptick"  # another website can't send it, so it can't start anything here
SAFE = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}
BUSY = "A report is being made. Please wait until it is ready."


class Titles(BaseModel):
    removed: list[str] = []


class NewReport(Titles):
    cv: str
    mode: Mode
    max_requests: int = Field(40, ge=0, le=40)
    max_credits: int = Field(320, ge=0, le=320)


class GoGlobal(BaseModel):
    saved: bool = False


class Ticked(BaseModel):
    skills: list[str] = Field(min_length=1)
    fresh: bool = False


class NewAi(BaseModel):
    service: Literal["gemini", "openrouter", "openai", "claude", "other"]
    key: str = Field("", max_length=500)
    address: str = Field("", max_length=500)
    reader_model: str = Field("", max_length=LONGEST_NAME)
    agent_model: str = Field("", max_length=LONGEST_NAME)


def make_web_app(services: Services) -> FastAPI:
    web = FastAPI(title="Uptick", docs_url=None, redoc_url=None, openapi_url=None)
    web.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    _protect(web)
    _explain_errors(web)

    # --- The demo and the real app --------------------------------------------------------

    def space_of(space: Literal["demo", "real"]) -> Space:
        found = services.demo() if space == "demo" else services.real()
        if found is None:
            raise HTTPException(409, "The app needs your keys first.")
        return found

    Here = Annotated[Space, Depends(space_of)]

    def info_of(here: Here, number: int) -> ReportInfo:
        info = here.app.info(number)
        if info is None:
            raise HTTPException(404, "This report does not exist.")
        return info

    Info = Annotated[ReportInfo, Depends(info_of)]

    def report_of(here: Here, info: Info) -> ReportData:
        report = here.app.report(info.id)
        if report is None:
            raise HTTPException(409, "This report is not ready.")
        return report

    Report = Annotated[ReportData, Depends(report_of)]

    def start(here: Space, order: ReportOrder) -> dict:
        """The report is saved before it starts, so it can continue after a break."""
        if here.runs.active:
            raise HTTPException(409, BUSY)
        number = here.app.start(order)
        here.runs.start(number)
        return {"id": number}

    # --- New report -----------------------------------------------------------------------

    @web.get("/api/{space}/start")
    def start_page(space: Literal["demo", "real"]) -> dict:
        is_demo = space == "demo"
        settings = services.settings()
        here = services.demo() if is_demo else services.real()
        ai = settings.chosen_ai
        countries = {code: COUNTRIES[code] for code in DEMO_MARKETS} if is_demo else COUNTRIES
        return {
            "is_ready": here is not None,
            "needs_ads_key": not is_demo and not settings.has_ads_key,
            "needs_ai": "" if is_demo else ai.missing or "",
            "ai": "the AI" if is_demo else views.ai_name(ai),
            "privacy": "" if is_demo else ai.service.privacy,
            "cv": DEMO_CV.name if is_demo else "",
            "job": DEMO_JOB if is_demo else "",
            "countries": countries,
            "levels": views.levels(),
            "reports": [views.info_view(info, here.runs.active) for info in here.app.reports()]
            if here
            else [],
        }

    @web.post("/api/{space}/cv")
    def check_cv(
        space: Literal["demo", "real"],
        here: Here,
        level: Annotated[Level, Form()],
        country: Annotated[str, Form()] = "",
        job: Annotated[str, Form()] = "",
        file: Annotated[UploadFile | None, File()] = None,
    ) -> dict:
        if space == "demo":
            name, content, job = DEMO_CV.name, DEMO_CV.read_bytes(), DEMO_JOB
        else:
            name = file.filename or "" if file else ""
            content = file.file.read(LARGEST_CV + 1) if file else b""
        needed = {"your CV": content, "the job": job.strip(), "the country": country}
        if missing := [text for text, value in needed.items() if not value]:
            raise HTTPException(422, f"Please add: {', '.join(missing)}.")
        if len(content) > LARGEST_CV:
            raise HTTPException(422, "This file is too large. The limit is 10 MB.")
        if country not in (DEMO_MARKETS if space == "demo" else COUNTRIES):
            raise HTTPException(422, "Please choose a country from the list.")
        result = here.app.check_cv(name, content, job, country, level)
        credits_left, problem = None, ""
        try:
            credits_left = here.app.credits_left()
        except ServiceError as error:
            problem = str(error)
        checked = CheckedCv(result, country, level, credits_left, problem)
        return views.cv_view(here.keep(checked), checked, here)

    def cv_of(here: Space, name: str) -> CheckedCv:
        if name not in here.cvs:
            raise HTTPException(404, "Please add your CV again.")
        return here.cvs[name]

    @web.post("/api/{space}/cv/{cv}/saved-ads")
    def saved_ads(here: Here, cv: str, titles: Titles) -> dict:
        checked = cv_of(here, cv)
        names = [name for name in checked.result.names.titles if name not in titles.removed]
        saved = here.app.saved_ads(names, checked.level, [checked.country])
        return {"saved": views.saved_ads_view(saved)}

    @web.post("/api/{space}/reports")
    def new_report(here: Here, new: NewReport) -> dict:
        checked = cv_of(here, new.cv)
        limits = {}
        if new.mode != "saved":
            limits = {"max_requests": new.max_requests, "max_credits": new.max_credits}
            if "JSearch" not in here.app.sources:
                limits["max_requests"] = 0
            if "TheirStack" not in here.app.sources:
                limits["max_credits"] = 0
            if not any(limits.values()):
                raise HTTPException(422, "Allow at least one request or credit.")
        request = checked.result.names.request(
            checked.level, checked.country, removed=new.removed, **limits
        )
        return start(here, ReportOrder(request=request, cv=checked.result.cv, mode=new.mode))

    # --- One report -----------------------------------------------------------------------

    @web.get("/api/{space}/reports/{number}")
    def report(here: Here, info: Info) -> dict:
        data = here.app.report(info.id)
        if data is None:
            return views.progress_view(info, here)
        others = [
            other
            for other in here.app.reports()
            if other.id != info.id and other.is_done and other.is_global == info.is_global
        ]
        return views.report_view(data, info, others)

    @web.get("/api/{space}/reports/{number}/progress")
    def progress(here: Here, info: Info) -> dict:
        return views.progress_view(info, here)

    @web.post("/api/{space}/reports/{number}/continue")
    def continue_report(here: Here, info: Info) -> dict:
        if not info.is_done and not here.runs.start(info.id):
            raise HTTPException(409, BUSY)
        return {"id": info.id}

    @web.post("/api/{space}/reports/{number}/stop")
    def stop_report(here: Here, info: Info) -> dict:
        here.runs.stop(info.id)
        return {"id": info.id}

    @web.get("/api/{space}/reports/{number}/global")
    def global_offer(here: Here, info: Info) -> dict:
        """What "Go global" costs, before the user starts it."""
        request = here.app.global_order(info.id).request
        saved = here.app.saved_ads(request.titles, request.level, GLOBAL_MARKETS)
        return {
            "market": GLOBAL_MARKET_NAME,
            "can_search": "JSearch" in here.app.sources,
            "max_requests": request.max_requests,
            "saved": views.saved_ads_view(saved),
        }

    @web.post("/api/{space}/reports/{number}/global")
    def go_global(here: Here, info: Info, data: Report, choice: GoGlobal) -> dict:
        if not data.can_go_global:
            raise HTTPException(409, "This report has enough ads, or it is already global.")
        if not choice.saved and "JSearch" not in here.app.sources:
            raise HTTPException(409, "The global search needs a JSearch key.")
        order = here.app.global_order(info.id)
        return start(here, order.model_copy(update={"mode": "saved"}) if choice.saved else order)

    @web.get("/api/{space}/reports/{number}/compare/{other}")
    def compare(here: Here, info: Info, data: Report, other: int) -> dict:
        """Local reports are compared only with local ones, and global reports with global ones."""
        second = here.app.report(other)
        if second is None or second.is_global != data.is_global or other == info.id:
            raise HTTPException(404, "These reports can't be compared.")
        return views.compare_view(data, second)

    # --- The roadmap ----------------------------------------------------------------------

    @web.get("/api/{space}/reports/{number}/roadmap")
    def roadmap(here: Here, info: Info, data: Report) -> dict:
        return views.roadmap_view(data, info, here.app.roadmap(info.id))

    @web.post("/api/{space}/reports/{number}/roadmap")
    def make_roadmap(here: Here, info: Info, data: Report, ticked: Ticked) -> dict:
        made = here.app.make_roadmap(info.id, ticked.skills, fresh=ticked.fresh)
        return views.roadmap_view(data, info, made)

    # --- Files ----------------------------------------------------------------------------

    @web.get("/api/{space}/reports/{number}/report.pdf")
    def report_as_pdf(data: Report) -> Response:
        return _download(report_pdf(data), f"{file_name(data)}.pdf", "application/pdf")

    @web.get("/api/{space}/reports/{number}/report.md")
    def report_for_notion(data: Report) -> Response:
        return _download(report_markdown(data), f"{file_name(data)}.md", "text/markdown")

    @web.get("/api/{space}/reports/{number}/roadmap.{kind}")
    def roadmap_file(here: Here, info: Info, data: Report, kind: Literal["pdf", "csv"]) -> Response:
        made: Roadmap | None = here.app.roadmap(info.id)
        if made is None:
            raise HTTPException(404, "This report has no roadmap yet.")
        name = f"{file_name(data)}_roadmap.{kind}"
        if kind == "pdf":
            return _download(roadmap_pdf(made), name, "application/pdf")
        return _download(roadmap_csv(made), name, "text/csv")

    # --- The AI model ---------------------------------------------------------------------

    def is_busy() -> bool:
        real = services.real()
        return real is not None and real.runs.active is not None

    def choice_of(new: NewAi) -> AiChoice:
        """The choice on the page. An empty key means: use the saved one."""
        saved = services.settings().ai[new.service]
        address = new.address.strip() if new.service == "other" else saved.address
        key = "".join(new.key.split())
        if not key and saved.key and address == saved.address:  # a key never goes elsewhere
            key = saved.key.get_secret_value()
        choice = AiChoice(
            service=SERVICES[new.service],
            key=key or None,
            address=address,
            reader_model=new.reader_model.strip(),
            agent_model=new.agent_model.strip(),
            reader_calls=saved.reader_calls,
            agent_calls=saved.agent_calls,
        )
        if choice.missing:
            raise HTTPException(422, choice.missing)
        return choice

    @web.get("/api/ai")
    def ai() -> dict:
        return views.ai_view(services.settings(), is_busy())

    @web.post("/api/ai")
    def save_ai(new: NewAi) -> dict:
        choice = choice_of(new)
        if is_busy():
            raise HTTPException(409, BUSY)
        save_choice(services.env_file, choice, new_key=bool(new.key.strip()))
        return views.ai_view(services.settings(), False)

    @web.post("/api/ai/test")
    def test_model(new: NewAi) -> dict:
        """Sends three invented ads. Nothing is saved in the settings."""
        result = try_ai(choice_of(new), services.settings())
        return {"text": result.text, "is_good": result.is_good, "problems": result.problems}

    # --- The pages ------------------------------------------------------------------------

    @web.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    web.mount("/", StaticFiles(directory=STATIC))
    return web


def _download(content: bytes | str, name: str, kind: str) -> Response:
    """The name has only letters, numbers, "_" and "-", but the letters can be Arabic."""
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"}
    return Response(content, media_type=kind, headers=headers)


def _protect(web: FastAPI) -> None:
    @web.middleware("http")
    async def protect(request: Request, call_next: Callable) -> Response:
        if request.method not in ("GET", "HEAD") and OUR_HEADER not in request.headers:
            return JSONResponse({"error": "Only the pages of Uptick may do this."}, 403)
        response = await call_next(request)
        response.headers.update(SAFE)
        is_api = request.url.path.startswith("/api/")
        response.headers["Cache-Control"] = "no-store" if is_api else "no-cache"
        return response


def _explain_errors(web: FastAPI) -> None:
    """Every problem arrives as {"error": "a sentence for the user"}."""

    @web.exception_handler(WebProblem)
    def known(request: Request, problem: WebProblem) -> JSONResponse:
        return JSONResponse({"error": problem.detail}, problem.status_code)

    @web.exception_handler(CvProblem)
    @web.exception_handler(JobProblem)
    @web.exception_handler(ServiceError)
    def explained(request: Request, problem: Exception) -> JSONResponse:
        return JSONResponse({"error": str(problem)}, 422)

    @web.exception_handler(RequestValidationError)
    def wrong_request(request: Request, problem: RequestValidationError) -> JSONResponse:
        is_address = any("path" in error["loc"] for error in problem.errors())
        text = "This report does not exist." if is_address else "Please check your input."
        return JSONResponse({"error": text}, 404 if is_address else 422)

    @web.exception_handler(Exception)
    def unexpected(request: Request, problem: Exception) -> JSONResponse:
        return JSONResponse({"error": UNEXPECTED}, 500)
