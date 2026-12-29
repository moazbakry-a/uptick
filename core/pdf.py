"""Basic parts for all PDF files: letters, text styles, tables and pages."""

import io
import re
from functools import cache
from pathlib import Path
from xml.sax.saxutils import escape

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table

SIDE = 40  # empty space left and right
WIDTH = A4[0] - 2 * SIDE
MAIN = 11  # size of the main text, never smaller
SMALL = 9.5  # small labels, never smaller

INK, GRAY, LINE = "#1F2933", "#55626E", "#D5DBE1"
ACCENT, GOLD, TINT = "#16335F", "#D39A3A", "#FBF4E6"  # the colors of the app, on paper

# --- Letters ------------------------------------------------------------------------------

# Fonts that are already on the computer and have Arabic letters: normal and bold.
_FONTS = (
    ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    ("Vera.ttf", "VeraBd.ttf"),  # a part of reportlab, without Arabic letters
)
_RIGHT_TO_LEFT = re.compile("[\u0590-\u08ff]")
_UNKNOWN_LETTERS = "(This text has letters that the PDF can't show. Please open it in the app.)"


@cache
def load_fonts() -> set[int]:
    """Prepares the first font that exists. Returns the letters that it has."""
    for normal, bold in _FONTS:
        if "/" in normal and not Path(normal).exists():
            continue
        try:
            pdfmetrics.registerFont(TTFont("Text", normal))
            pdfmetrics.registerFont(TTFont("Text-Bold", bold))
        except TTFError:
            continue
        pdfmetrics.registerFontFamily(
            "Text", normal="Text", bold="Text-Bold", italic="Text", boldItalic="Text-Bold"
        )
        return set(pdfmetrics.getFont("Text").face.charToGlyph)
    raise RuntimeError("No font found for the PDF.")


def safe(text: str, width: float = WIDTH, size: float = MAIN) -> str:
    """Prepares a text for reportlab, which can't join and order Arabic letters itself."""
    text = " ".join(text.split())
    if not _RIGHT_TO_LEFT.search(text):
        return escape(text) if _can_show(text) else _UNKNOWN_LETTERS
    text = arabic_reshaper.reshape(text)
    if not _can_show(text):
        return _UNKNOWN_LETTERS
    lines = simpleSplit(text, "Text", size, width - 6)
    return "<br/>".join(escape(get_display(line, base_dir="L")) for line in lines)


def quote(label: str, sentence: str, width: float) -> str:
    """'A job ad: “...”' An Arabic sentence goes from right to left, and its label does not."""
    label = f"{label}: “"
    first_letter = next((letter for letter in sentence if letter.isalpha()), "")
    if not _RIGHT_TO_LEFT.match(first_letter):
        return safe(f"{label}{sentence}”", width)
    text = arabic_reshaper.reshape(label + " ".join(sentence.split()))
    if not _can_show(text):
        return escape(label) + _UNKNOWN_LETTERS
    lines = simpleSplit(text, "Text", MAIN, width - 6)
    lines[0] = lines[0].removeprefix(label)
    lines = [escape(get_display(line, base_dir="R")) for line in lines]
    return f"{label}{'<br/>'.join(lines)}”"


def _can_show(text: str) -> bool:
    return all(ord(letter) in load_fonts() for letter in text)


# --- Texts and tables ---------------------------------------------------------------------


def text(content: str, size: float = MAIN, color: str = INK, *, bold=False, **options) -> Paragraph:
    """One paragraph. The content is already safe and may have <b> and <br/>."""
    load_fonts()
    style = ParagraphStyle(
        "text",
        fontName="Text-Bold" if bold else "Text",
        fontSize=size,
        leading=round(size * 1.3, 1),
        textColor=color,
        **options,
    )
    return Paragraph(content, style)


def paint(content: str, color: str, *, bold: bool = False) -> str:
    content = f'<font color="{color}">{content}</font>'
    return f"<b>{content}</b>" if bold else content


def small(content: str) -> str:
    return f'<font name="Text" size="{SMALL}" color="{GRAY}">{content}</font>'


def heading(content: str, hint: str = "") -> Paragraph:
    return text(f"{content}&nbsp;&nbsp; {small(hint)}", 12, ACCENT, bold=True)


def table(rows: list[list], widths: list[float]) -> Table:
    """A row with only one cell belongs to the row above and has the full width."""
    wide = [number for number, row in enumerate(rows) if len(row) == 1]
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (0, -1), 0),
        ("LEFTPADDING", (1, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        *(("SPAN", (0, number), (-1, number)) for number in wide),
        *(
            ("LINEBELOW", (0, number), (-1, number), 0.5, LINE)
            for number in range(len(rows))
            if number + 1 not in wide
        ),
    ]
    rows = [[*row, *[""] * (len(widths) - len(row))] for row in rows]
    return Table(rows, colWidths=widths, style=style, hAlign="LEFT")


def table_with_head(names: tuple[str, ...], rows: list[list], widths: list[float]) -> Table:
    return table([[text(name, SMALL, GRAY) for name in names], *rows], widths)


# --- The file -----------------------------------------------------------------------------


def build(parts: list, title: str, footer: str) -> tuple[bytes, int]:
    """The PDF file and its number of pages."""

    def draw_first(canvas, document) -> None:
        _draw_logo(canvas)
        draw_footer(canvas, document)

    def draw_footer(canvas, document) -> None:
        canvas.setFont("Text", SMALL)
        canvas.setFillColor(colors.HexColor(GRAY))
        canvas.drawString(SIDE, 24, footer.replace("#", str(document.page)))

    file = io.BytesIO()
    side = SIDE - 6  # reportlab adds 6 points itself
    document = SimpleDocTemplate(
        file, pagesize=A4, leftMargin=side, rightMargin=side, topMargin=30, bottomMargin=38,
        title=title, author="Uptick",
    )  # fmt: skip
    document.build(parts, onFirstPage=draw_first, onLaterPages=draw_footer)
    return file.getvalue(), document.page


def _draw_logo(canvas) -> None:
    """The name in the top right corner, with the same tick as app/static/logo.svg."""
    width = pdfmetrics.stringWidth("Uptick", "Text-Bold", MAIN)
    right, top = A4[0] - SIDE, A4[1] - 32
    canvas.saveState()
    canvas.setFillColor(colors.HexColor(INK))
    canvas.setFont("Text-Bold", MAIN)
    canvas.drawString(right - width, top - 11, "Uptick")
    canvas.translate(right - width - 20, top)
    canvas.scale(16 / 48, -16 / 48)
    canvas.setStrokeColor(colors.HexColor(GOLD))
    canvas.setLineWidth(7)
    canvas.setLineCap(1)
    canvas.setLineJoin(1)
    for points in (((6, 27), (17, 38), (39, 12)), ((27, 9), (42, 9), (42, 24))):
        path = canvas.beginPath()
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)
        canvas.drawPath(path)
    canvas.restoreState()
