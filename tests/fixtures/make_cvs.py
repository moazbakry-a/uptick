"""Creates the invented test CVs in tests/fixtures/cvs.

The person, the companies and the university do not exist.
Run it from the project folder with:  python -m tests.fixtures.make_cvs
"""

from io import BytesIO
from pathlib import Path

import docx
import pdfplumber
from docx.enum.section import WD_ORIENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

FOLDER = Path(__file__).parent / "cvs"
WIDTH, HEIGHT = A4

NAME = "Mariam Samir"
CONTACT = "Cairo, Egypt | mariam.samir@example.com | +20 100 555 0142"

# A line that starts with "#" is a heading, with "-" a bullet. "\t" puts the rest on the right.
SUMMARY = [
    "# Summary",
    "Junior software tester with experience in testing web shops and mobile apps.",
]
EXPERIENCE = [
    "# Experience",
    "Junior QA Tester, Nile Cart\tJan 2025 - Present",
    "- Write and run test cases for the web shop and the Android app.",
    "- Report bugs in Jira and check the fixes with the developers.",
    "- Test REST APIs with Postman before each release.",
    "- Run regression tests every two weeks with the whole team.",
    "Customer Support Agent, Delta Phone\tJun 2023 - Dec 2024",
    "- Answered 40 customer requests a day by phone and chat.",
    "- Wrote clear reports about technical problems for the network team.",
]
EDUCATION = [
    "# Education",
    "Bachelor of Commerce, Example University\tSep 2019 - Jun 2023",
]
SKILLS = [
    "# Skills",
    "Testing: manual testing, test cases, regression testing, bug reports",
    "Tools: Jira, Postman, MS Excel",
    "Methods: Agile",
]
MORE = [
    "# Certificates",
    "ISTQB Foundation Level, May 2024",
    "# Languages",
    "Arabic (native), English (B2)",
]


def cv_lines(python: str = "Basic Python and basic SQL") -> list[str]:
    skills = [*SKILLS, python] if python else SKILLS
    return [f"* {NAME}", CONTACT, *SUMMARY, *EXPERIENCE, *EDUCATION, *skills, *MORE]


# --- PDF ----------------------------------------------------------------------------------


def write_lines(
    canvas: Canvas, lines: list[str], x: float = 50, right: float = WIDTH - 50, top: float = 790
) -> None:
    y = top
    for line in lines:
        sign, text = (line[0], line[2:]) if line[:2] in ("* ", "# ", "- ") else ("", line)
        font, size, space = {
            "*": ("Helvetica-Bold", 20, 26),
            "#": ("Helvetica-Bold", 12, 24),
            "-": ("Helvetica", 10, 14),
            "": ("Helvetica", 10, 16),
        }[sign]
        y -= space
        canvas.setFont(font, size)
        left_text, _, right_text = text.partition("\t")
        if sign == "-":
            canvas.drawString(x + 6, y, "•")
        canvas.drawString(x + (16 if sign == "-" else 0), y, left_text)
        if right_text:
            canvas.drawRightString(right, y, right_text)


def make_pdf(name: str, *columns: dict, password: str | None = None) -> bytes:
    """Writes one page. Each column is a set of arguments for write_lines."""
    buffer = BytesIO()
    protection = StandardEncryption(password) if password else None
    # invariant=1: the file is the same every time, so Git shows no false changes.
    canvas = Canvas(buffer, pagesize=A4, encrypt=protection, invariant=1)
    canvas.setTitle(name)
    for column in columns:
        write_lines(canvas, **column)
    canvas.save()
    (FOLDER / name).write_bytes(buffer.getvalue())
    return buffer.getvalue()


def make_two_columns() -> None:
    left = [
        "# Contact", "Cairo, Egypt", "mariam.samir@example.com", "+20 100 555 0142",
        "# Skills", "Manual testing", "Test cases", "Regression testing", "Jira", "Postman",
        "MS Excel", "Basic Python", "Basic SQL", "Agile",
        "# Languages", "Arabic (native)", "English (B2)",
        "# Certificates", "ISTQB Foundation Level", "May 2024",
    ]  # fmt: skip
    right = [*SUMMARY, *EXPERIENCE, *EDUCATION]
    make_pdf(
        "two_columns.pdf",
        {"lines": [f"* {NAME}"]},
        {"lines": left, "top": 750, "right": 190},
        {"lines": right, "top": 750, "x": 215},
    )


def make_scanned(clean: bytes) -> None:
    """A photo of the clean CV: it looks the same, but it has no text."""
    with pdfplumber.open(BytesIO(clean)) as pdf:
        picture = BytesIO()
        pdf.pages[0].to_image(resolution=70).original.convert("L").save(picture, "JPEG", quality=60)
    picture.seek(0)
    canvas = Canvas(str(FOLDER / "scanned.pdf"), pagesize=A4, invariant=1)
    canvas.drawImage(ImageReader(picture), 0, 0, WIDTH, HEIGHT)
    canvas.save()


# --- Word ---------------------------------------------------------------------------------


def new_document(lines: list[str]):
    document = docx.Document()
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    section = document.sections[0]
    section.orientation = WD_ORIENT.PORTRAIT
    for line in lines:
        if line.startswith("* "):
            document.add_heading(line[2:], level=0)
        elif line.startswith("# "):
            document.add_heading(line[2:], level=1)
        elif line.startswith("- "):
            document.add_paragraph(line[2:], style="List Bullet")
        else:
            document.add_paragraph(line)
    return document


def make_word_with_header() -> None:
    """The contact details are only in the header, so many systems don't see them."""
    lines = [line for line in cv_lines() if line != CONTACT]
    document = new_document(lines)
    document.sections[0].header.paragraphs[0].text = CONTACT
    document.save(FOLDER / "contacts_in_header.docx")


def make_word_with_table() -> None:
    """The skills are in a table and the languages in a text box."""
    lines = [*cv_lines("")[: -len(MORE) - len(SKILLS)], "# Skills"]
    document = new_document(lines)
    table = document.add_table(rows=2, cols=2)
    texts = ("Manual testing", "Jira", "Basic Python", "Postman")
    for number, text in enumerate(texts):
        table.cell(number // 2, number % 2).text = text
    paragraph = document.add_paragraph()
    paragraph._p.append(
        parse_xml(
            f"<w:r {nsdecls('w')}><w:pict>"
            '<v:shape xmlns:v="urn:schemas-microsoft-com:vml" style="width:200pt;height:40pt">'
            "<v:textbox><w:txbxContent>"
            "<w:p><w:r><w:t>Arabic (native), English (B2)</w:t></w:r></w:p>"
            "</w:txbxContent></v:textbox></v:shape></w:pict></w:r>"
        )
    )
    document.save(FOLDER / "table_and_text_box.docx")


# --- All files ----------------------------------------------------------------------------

RECIPE = [
    "* Lentil soup",
    "A simple soup for four people. It is ready in 40 minutes.",
    "# What you need",
    "- 300 g of red lentils and one onion",
    "- Two carrots, one tomato and some garlic",
    "- One spoon of cumin and a little salt",
    "# How to cook it",
    "Wash the lentils. Cut the onion, the carrots and the tomato and fry them for five minutes.",
    "Add the lentils and one litre of water. Cook the soup for 30 minutes and mix it.",
]

GERMAN = [
    "* Mariam Samir",
    "Kairo, Ägypten | mariam.samir@example.com | +20 100 555 0142",
    "# Berufserfahrung",
    "Junior Testerin, Nile Cart\tJan 2025 - Present",
    "- Ich schreibe Testfälle für den Webshop und die App und teste mit dem Team.",
    "- Ich melde die Fehler in Jira und prüfe sie mit den Entwicklern.",
    "# Ausbildung",
    "Bachelor in Handel, Example University\tSep 2019 - Jun 2023",
    "# Kenntnisse",
    "Manuelles Testen, Jira, Postman und SQL für die Arbeit mit der Datenbank",
]


def main() -> None:
    FOLDER.mkdir(exist_ok=True)
    clean = make_pdf("clean.pdf", {"lines": cv_lines()})
    new_document(cv_lines()).save(FOLDER / "clean.docx")
    make_two_columns()
    make_scanned(clean)
    make_pdf("not_a_cv.pdf", {"lines": RECIPE})
    make_pdf("basic_python.pdf", {"lines": cv_lines("Basic Python")})
    make_pdf("python_without_level.pdf", {"lines": cv_lines("Python")})
    make_pdf(
        "python_three_years.pdf",
        {"lines": cv_lines("Python, 3 years, built a test framework")},
    )
    make_pdf("no_python.pdf", {"lines": cv_lines("")})
    mixed = [
        line.replace("Jun 2023 - Dec 2024", "06/2023 - 12/2024").replace("Sep 2019 - Jun 2023", "")
        for line in cv_lines()
    ]
    make_pdf("mixed_dates.pdf", {"lines": mixed})
    make_pdf("german.pdf", {"lines": GERMAN})
    make_pdf("password.pdf", {"lines": cv_lines()}, password="secret")
    make_word_with_header()
    make_word_with_table()
    print(f"{len(list(FOLDER.iterdir()))} files in {FOLDER}")


if __name__ == "__main__":
    main()
