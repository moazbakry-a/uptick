"""Makes one report from the command line and saves it as two Markdown files.

python run_report.py --cv private/my_cv.pdf --job "QA Engineer" --country EG --level entry

Options:
  --demo             an invented CV and invented ads, works without keys
  --mode agent       the agent plans the search (default)
  --mode fixed       always the same steps, without an agent
  --mode saved       uses only saved ads and costs no requests or credits
  --max-credits 100  the most TheirStack credits that the report may use
  --continue 7       continues report 7 after a break
"""

import argparse
import sys
from pathlib import Path

from clients.errors import ServiceError
from core.config import load_settings
from core.cv_reader import CvProblem
from core.export import ads_markdown, report_markdown
from core.markets import COUNTRIES, country_code
from core.models import Level
from core.pipeline import DEMO_CV, DEMO_JOB, App, ReportOrder, app_from_settings, demo_app
from core.titles import JobProblem

MOST_CREDITS = 320


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    add_options(parser, max_credits=230)
    parser.add_argument("--mode", default="agent", choices=["agent", "fixed", "saved"])
    parser.add_argument("--continue", dest="report_id", type=int)
    options = parser.parse_args()

    app, folder = open_app(options)
    if app is None:
        return 1
    try:
        report_id = options.report_id
        if report_id is None:
            order = prepare_order(app, options)
            if order is None or not may_start(app, order, options):
                return 1
            report_id = app.start(order)
            print(f"Report {report_id} starts. Continue after a break: --continue {report_id}")
        report = app.run(report_id)
    except ServiceError as error:
        print(f"{error}\nEverything until here is saved. You can continue later.")
        return 1

    folder /= "reports"
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in (("report", report_markdown(report)), ("ads", ads_markdown(report))):
        path = folder / f"{report_id}_{name}.md"
        path.write_text(text, encoding="utf-8")
        print(f"Saved: {path}")
    return 0


# --- Also used by tests/evaluation/compare_agent.py ---------------------------------------


def add_options(parser: argparse.ArgumentParser, max_credits: int) -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # ads can contain Arabic letters
    parser.add_argument("--cv", type=Path)
    parser.add_argument("--job")
    parser.add_argument("--country", default="EG", help="two letters, for example EG")
    parser.add_argument("--level", default="entry", choices=[level.value for level in Level])
    parser.add_argument("--max-credits", type=int, default=max_credits, help="TheirStack credits")
    parser.add_argument("--demo", action="store_true")


def open_app(options: argparse.Namespace) -> tuple[App | None, Path]:
    """The app and the folder for its files. No app if the keys are missing."""
    settings = load_settings()
    if options.demo:
        folder = settings.data_folder / "demo"
        options.cv, options.job = DEMO_CV, DEMO_JOB
        return demo_app(folder), folder
    if settings.can_search:
        return app_from_settings(settings), settings.data_folder
    print("The keys are missing. Run: python check_apis.py\nOr try it without keys: --demo")
    return None, settings.data_folder


def prepare_order(app: App, options: argparse.Namespace) -> ReportOrder | None:
    """Reads the CV and suggests job titles. This uses AI calls, but no credits."""
    country = country_code(options.country)
    if not options.cv or not options.job or country is None:
        print(f"Please give --cv, --job and --country (one of: {', '.join(COUNTRIES)}).")
        return None
    level = Level(options.level)
    try:
        result = app.check_cv(options.cv.name, options.cv.read_bytes(), options.job, country, level)
    except (OSError, CvProblem, JobProblem) as problem:
        print(problem)
        return None
    for check in result.cv.checks:
        print(f"{'Passed  ' if check.passed else 'Fix this'}  {check.name}: {check.note}")
    if result.hint:
        print(result.hint)
    print(f"This job: {result.names.meaning}\nJob titles: {', '.join(result.names.titles)}")
    max_credits = max(0, min(MOST_CREDITS, options.max_credits))
    request = result.names.request(level, country, max_credits=max_credits)
    return ReportOrder(request=request, cv=result.cv, mode=getattr(options, "mode", "agent"))


def may_start(app: App, order: ReportOrder, options: argparse.Namespace, reports: int = 1) -> bool:
    """Shows the maximum price and asks. Nothing is spent before the answer is "y"."""
    if order.mode == "saved" or options.demo:
        return True
    credits = app.credits_left()
    price = f"{reports * order.request.max_requests} JSearch requests"
    if credits is not None:
        price += f" and {min(reports * order.request.max_credits, credits)} TheirStack credits"
        print(f"You have {credits} TheirStack credits left.")
    print(f"The most that this can use: {price}.")
    return input("Start? (y/n) ").strip().lower() == "y"


if __name__ == "__main__":
    sys.exit(main())
