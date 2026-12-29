"""The report as a PDF file with exactly one A4 page."""

from reportlab.platypus import Paragraph, Spacer, Table

from core import pdf
from core.compare import ComparedSkill, Status
from core.models import KIND_NAMES
from core.page import NAME, SIZES, Page, page_of
from core.report import ReportData
from core.text_tools import shorten

STATUS_COLORS = {
    Status.NOT_FOUND: "#55626E",
    Status.IMPROVE: "#A34A06",
    Status.FOUND: pdf.ACCENT,
}
WARNING = "#B42318"
MUST_HAVE_HINT = "Required in 40% or more of the ads, by 3 or more companies"
FOOTER = "“Not found” means: not found in your CV. The ads behind every number are in the app."
FIRST = 190  # width of the list "Learn first"


def report_pdf(report: ReportData) -> bytes:
    return _fit(report)[1]


def fit_page(report: ReportData) -> Page:
    """The largest version of the page that fits on one A4 page. The screen shows the same."""
    return _fit(report)[0]


def _fit(report: ReportData) -> tuple[Page, bytes]:
    for size in SIZES:
        page = page_of(report, size)
        content, pages = pdf.build(_parts(page), f"{page.title}: CV market gap report", FOOTER)
        if pages == 1:
            break
    return page, content


def _parts(page: Page) -> list:
    parts = [
        pdf.text(page.label, pdf.SMALL, pdf.ACCENT, bold=True),
        pdf.text(pdf.safe(page.title), 20, bold=True),
        pdf.text(pdf.safe(page.subtitle), color=pdf.GRAY),
        pdf.text(
            f"<b>{pdf.safe(page.basis)}</b> "
            f"{pdf.paint(page.warning, WARNING, bold=True)} "
            f"{pdf.paint(pdf.safe(page.notes), pdf.GRAY)}",
            spaceBefore=5,
            spaceAfter=8,
        ),
        _result(page),
    ]
    if page.must_haves or page.found:
        parts += _must_haves(page)
    if page.preferred or page.other:
        parts += [Spacer(0, 10), _two_lists(page)]
    if page.insights:
        parts += [Spacer(0, 10), pdf.heading("What the market shows")]
        parts += [
            pdf.text(
                f"{pdf.safe(insight.text)} {pdf.paint(f'({insight.found_in})', pdf.GRAY)} "
                f"<b>{pdf.safe(insight.action)}</b>",
                spaceBefore=3,
            )
            for insight in page.insights
        ]
    parts += [Spacer(0, 10), pdf.heading("CV check", page.checks)]
    parts += [
        pdf.text(f"<b>{pdf.safe(check.name)}:</b> {pdf.safe(check.note)}", spaceBefore=3)
        for check in page.to_fix
    ]
    return parts


def _result(page: Page) -> Table:
    """The match score and the skills to learn first, on a colored background."""
    first, _, rest = page.result.partition(". ")
    sentences = [pdf.text(f"{first.rstrip('.')}.", 14, bold=True)]
    if rest:
        sentences.append(pdf.text(rest, spaceBefore=2))
    learn = []
    if page.learn_first:
        learn.append(pdf.text("Learn first", pdf.SMALL, pdf.GRAY))
        learn += [
            pdf.text(f"<b>{pdf.safe(shorten(name, 22))}</b> {change}")
            for name, change in page.learn_first
        ]
    style = [
        ("BACKGROUND", (0, 0), (-1, -1), pdf.TINT),
        ("LINEBEFORE", (0, 0), (0, -1), 3, pdf.GOLD, "butt"),  # no round ends
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (0, 0), 12),
        ("LEFTPADDING", (1, 0), (1, 0), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]
    return Table([[sentences, learn]], colWidths=[pdf.WIDTH - FIRST, FIRST], style=style)


def _name(skill: ComparedSkill, kind: str = "") -> Paragraph:
    return pdf.text(f"<b>{pdf.safe(shorten(skill.name, NAME))}</b> {pdf.small(kind)}")


def _status(skill: ComparedSkill) -> str:
    status = pdf.paint(f"● {skill.status}", STATUS_COLORS[skill.status], bold=True)
    return f"{status} {pdf.paint(f'· Tip: {skill.tip.lower()}', pdf.GRAY)}" if skill.tip else status


def _both_sentences(skill: ComparedSkill, width: float) -> list[str]:
    """Every "needs improvement" shows a sentence from the CV and one from an ad."""
    if skill.status is not Status.IMPROVE:
        return []
    return [
        pdf.quote("Your CV", skill.cv_quote, width),
        pdf.quote("A job ad", skill.ad_quote, width),
    ]


def _must_haves(page: Page) -> list:
    parts = [Spacer(0, 10), pdf.heading("Must-have skills", MUST_HAVE_HINT)]
    widths = [165, 80, pdf.WIDTH - 245]
    rows = [
        [
            _name(skill),
            pdf.text(skill.market.required_in),
            pdf.text("<br/>".join([_status(skill), *_both_sentences(skill, widths[2] - 8)])),
        ]
        for skill in page.must_haves
    ]
    if rows:
        parts.append(pdf.table_with_head(("Skill", "Required in", "Your CV"), rows, widths))
    if page.found:
        names = ", ".join(f"{pdf.safe(s.name)} ({s.market.required_in})" for s in page.found)
        label = pdf.paint(f"● {Status.FOUND}:", STATUS_COLORS[Status.FOUND], bold=True)
        parts.append(pdf.text(f"{label} {names}", spaceBefore=4))
    if page.more:
        parts.append(pdf.text(page.more, color=pdf.GRAY, spaceBefore=3))
    return parts


_HEAD = ("Name", "Mentioned in", "Your CV")


def _two_lists(page: Page) -> Table:
    """Skills that are asked less often on the left, other requirements on the right."""
    left, space, share, status = 180, 20, 68, 130
    right = pdf.WIDTH - left - space
    preferred = [[_name(skill), pdf.text(skill.market.mentioned_in)] for skill in page.preferred]
    other = []
    for skill in page.other:
        name = _name(skill, KIND_NAMES[skill.market.type])
        other.append([name, pdf.text(skill.market.mentioned_in), pdf.text(_status(skill))])
        if quotes := _both_sentences(skill, right):
            other.append([pdf.text("<br/>".join(quotes))])
    lists = [
        _list("Less often asked, not found", _HEAD[:2], preferred, [left - share, share]),
        _list("Other requirements", _HEAD, other, [right - share - status, share, status]),
    ]
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (0, 0), 0),
        ("LEFTPADDING", (1, 0), (1, 0), space),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]
    return Table([lists], colWidths=[left, space + right], style=style)


def _list(title: str, head: tuple[str, ...], rows: list[list], widths: list[float]) -> list:
    if not rows:
        return [pdf.heading(title), pdf.text("None", color=pdf.GRAY, spaceBefore=3)]
    return [pdf.heading(title), pdf.table_with_head(head, rows, widths)]
