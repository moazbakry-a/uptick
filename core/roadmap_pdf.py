"""The roadmap as a PDF file. It may have more than one page."""

from reportlab.platypus import KeepTogether, Spacer, Table

from core import pdf
from core.page import TITLE
from core.roadmap import Roadmap, RoadmapItem
from core.text_tools import shorten


def roadmap_pdf(roadmap: Roadmap) -> bytes:
    job = shorten(roadmap.job, TITLE)
    subtitle = f"{roadmap.level.label} level ({roadmap.level.years}) · {roadmap.market}"
    parts = [
        pdf.text("STUDY ROADMAP", pdf.SMALL, pdf.ACCENT, bold=True),
        pdf.text(pdf.safe(job), 20, bold=True),
        pdf.text(pdf.safe(subtitle), color=pdf.GRAY),
        pdf.text(f"<b>Target depth:</b> {roadmap.depth_text}", spaceBefore=6, spaceAfter=10),
        pdf.heading("Learn in this order"),
        *(_item(number, item) for number, item in enumerate(roadmap.items, start=1)),
    ]
    if roadmap.known:
        known = [
            pdf.heading("You already know"),
            *(pdf.text(pdf.safe(text), spaceBefore=3) for text in roadmap.known_texts),
        ]
        parts += [Spacer(0, 12), KeepTogether(known)]
    title = f"{job}: study roadmap"
    return pdf.build(parts, title, f"{title.replace('#', '')}, page #")[0]


def _item(number: int, item: RoadmapItem) -> Table:
    """The skill on the left, its topics on the right."""
    left, right = 170, pdf.WIDTH - 170
    skill = [
        pdf.text(f"{number}. {pdf.safe(item.skill, left)}", 12, bold=True),
        pdf.text(pdf.safe(item.why, left, pdf.SMALL), pdf.SMALL, pdf.GRAY),
    ]
    topics = [pdf.text(pdf.safe(hint, right), color=pdf.GRAY) for hint in item.hints]
    topics += [
        pdf.text(f"• {pdf.safe(topic, right - 20)}", leftIndent=9, firstLineIndent=-9)
        for topic in item.topics
    ]
    if item.skip_for_now:
        skip = pdf.safe(", ".join(item.skip_for_now), right)
        topics.append(pdf.text(f"<b>Skip for now:</b> {skip}", spaceBefore=3))
    return pdf.table([[skill, topics]], [left, right])
