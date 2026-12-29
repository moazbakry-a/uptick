"""Chooses what stands on the one page of the report. The app shows everything else.

This is for the PDF. If the page is too long, core/pdf.py tries the next size.
"""

from dataclasses import dataclass

from core.compare import ComparedSkill, Status
from core.insights import Insight
from core.models import Check
from core.report import ReportData
from core.score import change
from core.text_tools import count_of, long_date, shorten


@dataclass(frozen=True)
class Size:
    """How much may stand on the page."""

    quote: int = 130  # letters
    text: int = 200  # letters of an insight or a note
    found_in_rows: bool = True  # False: all skills that the CV shows are in one line
    insights: int = 2
    list_rows: int = 5  # in "Preferred skills" and in "Other requirements"
    rows: int = 40  # must-have skills


# From much to little. First the texts get shorter, and only then something leaves the page.
SIZES = (
    Size(),
    Size(quote=80, text=140),
    Size(quote=80, text=140, found_in_rows=False),
    Size(quote=60, text=110, found_in_rows=False, insights=1),
    Size(quote=60, text=75, found_in_rows=False, insights=1, list_rows=3),
    *(
        Size(quote=60, text=75, found_in_rows=False, insights=1, list_rows=3, rows=rows)
        for rows in (12, 10, 8, 6, 4, 3)
    ),
)
TITLE, NAME = 45, 60  # letters of the longest job name and skill name


@dataclass(frozen=True)
class Page:
    """The texts of the page, already short enough."""

    label: str
    title: str
    subtitle: str
    basis: str
    warning: str
    notes: str
    result: str
    learn_first: list[tuple[str, str]]  # skill and "63% → 70%"
    must_haves: list[ComparedSkill]
    found: list[ComparedSkill]  # must-have skills that share one line
    more: str  # "3 more must-have skills in the app"
    preferred: list[ComparedSkill]
    other: list[ComparedSkill]
    insights: list[Insight]
    checks: str
    to_fix: list[Check]


def page_of(report: ReportData, size: Size) -> Page:
    rows = report.must_haves
    found = []
    if not size.found_in_rows:
        found = [skill for skill in rows if skill.status is Status.FOUND]
        rows = [skill for skill in rows if skill.status is not Status.FOUND]
    hidden = len(rows[size.rows :]) + len(found[size.rows * 2 :])
    passed = len(report.checks) - len(report.checks_to_fix)
    return Page(
        label=f"{'GLOBAL ' if report.is_global else ''}CV MARKET GAP REPORT",
        title=shorten(report.job, TITLE),
        subtitle=" · ".join(
            [
                f"{report.level.label} level ({report.level.years})",
                report.market,
                long_date(report.created_on),
            ]
        ),
        basis=report.basis,
        warning=report.warning,
        notes=shorten(" ".join(report.notes), size.text),
        result=report.result,
        learn_first=[(gain.skill.name, change(report.match, gain)) for gain in report.learn_first],
        must_haves=[_short(skill, size) for skill in rows[: size.rows]],
        found=[_short(skill, size) for skill in found[: size.rows * 2]],
        more=f"{count_of(hidden, 'more must-have skill')} in the app" if hidden else "",
        preferred=[_short(skill, size) for skill in report.preferred_not_found[: size.list_rows]],
        other=[_short(skill, size) for skill in report.other_requirements[: size.list_rows]],
        insights=[
            insight.model_copy(
                update={
                    "text": shorten(insight.text, size.text),
                    "action": shorten(insight.action, size.text),
                }
            )
            for insight in report.insights[: size.insights]
        ],
        checks=f"{passed} of {count_of(len(report.checks), 'check')} passed",
        to_fix=[
            check.model_copy(update={"note": shorten(check.note, size.text)})
            for check in report.checks_to_fix
        ],
    )


def _short(skill: ComparedSkill, size: Size) -> ComparedSkill:
    """The same skill with shorter sentences. The name stays, because it leads to the ads."""
    quotes = {
        "cv_quote": shorten(skill.cv_quote, size.quote),
        "ad_quote": shorten(skill.ad_quote, size.quote),
    }
    return skill.model_copy(update=quotes)
