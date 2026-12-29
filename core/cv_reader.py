"""Reads a CV file and checks if an ATS can read it too.

ATS means applicant tracking system: the software that companies use to read CVs.
"""

import re
from io import BytesIO

import docx
import pdfplumber
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from pdfplumber.utils import cluster_objects
from pdfplumber.utils.exceptions import PdfminerException
from pydantic import BaseModel

from core.cv_dates import date_formats, find_dates
from core.models import Check
from core.text_tools import EMAIL, find_phone, name_key

LARGEST_FILE = 10 * 1024 * 1024  # bytes
MOST_PAGES = 12
BIG_IMAGE = 0.10  # share of the page. A normal photo or logo is smaller.
COLUMN_GAP = 10  # points of empty space between two columns. A normal space has about 3.
COLUMN_LINES = 8  # so many lines must start in the same strip to be a column
INDENT = 20  # points. Bullets start a bit further to the right than headings.

SECTIONS = {
    "Experience": (
        "experience", "work experience", "professional experience", "relevant experience",
        "employment", "employment history", "work history", "career history", "internships",
        "internship experience",
    ),
    "Education": (
        "education", "academic background", "academic qualifications", "educational background",
        "education and training", "education and certifications", "education and courses",
    ),
    "Skills": (
        "skills", "technical skills", "key skills", "core skills", "professional skills",
        "skills summary", "skills and tools", "technical skills and tools", "core competencies",
    ),
}  # fmt: skip

# Common short words. The language with the most of them is the language of the CV.
_COMMON_WORDS = {
    "English": "the and of to with for by from at",
    "German": "und der die das mit für von im bei",
    "French": "et de la le les des du pour avec",
    "Spanish": "y de la el los en para con por",
    "Portuguese": "e de da do para com em os",
    "Italian": "e di il per con della nel la",
}


class CvProblem(Exception):
    """The file can't be used. The message says why and what the user can do."""


class CvDocument(BaseModel):
    file_name: str
    text: str  # everything in reading order. The AI reads this.
    system_text: str  # what a simple ATS reads
    main_text: str  # without headers and footers
    layout_problems: list[str] = []


def read_cv(file_name: str, content: bytes) -> CvDocument:
    """Reads a PDF or Word file, or raises CvProblem with an explanation."""
    if len(content) > LARGEST_FILE:
        raise CvProblem("The file is larger than 10 MB. Please upload a smaller CV.")
    if content.startswith(b"%PDF"):
        cv = _read_pdf(file_name, content)
    elif content.startswith(b"PK") and b"word/document.xml" in content:
        cv = _read_docx(file_name, content)
    else:
        raise CvProblem(
            "This is not a PDF or Word (.docx) file. "
            "If you have an old .doc file, open it in Word and save it as .docx or PDF."
        )
    _stop_if_not_english(cv.text)
    _stop_if_not_a_cv(cv.text)
    return cv


# --- PDF ----------------------------------------------------------------------------------


def _read_pdf(file_name: str, content: bytes) -> CvDocument:
    try:
        with pdfplumber.open(BytesIO(content)) as pdf:
            if len(pdf.pages) > MOST_PAGES:
                raise CvProblem(f"This file has {len(pdf.pages)} pages, so it is not a CV.")
            pages = [_read_page(page) for page in pdf.pages]
    except PdfminerException as error:
        if "Password" in str(error):
            message = "This PDF has a password. Please upload a version without a password."
        else:
            message = "This PDF is damaged. Please export it again and upload the new file."
        raise CvProblem(message) from None

    text = "\n".join(page["text"] for page in pages)
    if len(re.findall(r"\w", text)) < 50:
        if any(page["image_share"] > 0.3 for page in pages):
            raise CvProblem(
                "This CV is a scanned image, so no system can read its text. "
                "Please upload a PDF or Word file in which you can select the text."
            )
        raise CvProblem("There is no readable text in this file. Please export it again.")

    problems = []
    if any(page["gutter"] for page in pages):
        problems.append("two columns")
    if any(page["table"] for page in pages):
        problems.append("a table")
    if any(page["image_share"] > BIG_IMAGE for page in pages):
        problems.append("a large image")
    repeated = _lines_on_every_page([page["margin_lines"] for page in pages])
    system_text = "\n".join(page["system_text"] for page in pages)
    main_text = "\n".join(line for line in system_text.splitlines() if line not in repeated)
    return CvDocument(
        file_name=file_name,
        text=text,
        system_text=system_text,
        main_text=main_text,
        layout_problems=problems,
    )


def _read_page(page) -> dict:
    lines = cluster_objects(page.extract_words(), "bottom", 3)
    lines = [sorted(line, key=lambda word: word["x0"]) for line in lines]
    gutter = _find_gutter(lines, page.width)
    in_margin = (page.height * 0.1, page.height * 0.9)
    areas = [(i["x1"] - i["x0"]) * (i["bottom"] - i["top"]) for i in page.images]
    return {
        "text": _text_by_columns(lines, gutter),
        "system_text": "\n".join(_words_to_text(line) for line in lines),
        "margin_lines": {
            _words_to_text(line)
            for line in lines
            if line[0]["bottom"] < in_margin[0] or line[0]["top"] > in_margin[1]
        },
        "gutter": gutter,
        "table": any(_is_real_table(table) for table in page.find_tables()),
        "image_share": max(areas, default=0) / (page.width * page.height),
    }


def _words_to_text(words: list[dict]) -> str:
    # Many PDF files store the bullet sign in a way that pdfplumber shows as "(cid:127)".
    return " ".join(word["text"] for word in words).replace("(cid:127)", "•")


def _parts_of_line(line: list[dict]) -> list[list[dict]]:
    """Cuts a line where there is a wide empty space, for example between two columns."""
    parts = [[line[0]]]
    for word in line[1:]:
        if word["x0"] - parts[-1][-1]["x1"] > COLUMN_GAP:
            parts.append([])
        parts[-1].append(word)
    return parts


def _find_gutter(lines: list[list[dict]], page_width: float) -> float | None:
    """The left border of a second column, or None for a CV with one column.

    A second column exists if many lines start in the same narrow strip of the page, and almost
    no line around them goes across this strip.
    """
    starts = sorted(
        (part[0]["x0"], part[0]["top"])
        for line in lines
        for part in _parts_of_line(line)
        if part[0]["x0"] > page_width * 0.25
    )
    strips = [[start for start in starts if x <= start[0] <= x + INDENT] for x, _ in starts]
    largest = max(strips, key=len, default=[])
    if len(largest) < COLUMN_LINES:
        return None
    gutter = min(x for x, _ in largest) - 1
    top, bottom = min(y for _, y in largest), max(y for _, y in largest)
    nearby = [line for line in lines if top <= line[0]["top"] <= bottom]
    across = [line for line in nearby if _goes_across(line, gutter)]
    if len(across) > 0.35 * len(nearby):
        return None
    left = [[word for word in line if word["x0"] < gutter] for line in nearby]
    right = [[word for word in line if word["x0"] >= gutter] for line in nearby]
    return None if _mostly_dates(left) or _mostly_dates(right) else gutter


def _mostly_dates(lines: list[list[dict]]) -> bool:
    """Dates next to the jobs belong to the same line, so they are not a separate column."""
    texts = [_words_to_text(line) for line in lines if line]
    return sum(bool(find_dates(text)) for text in texts) > len(texts) / 2


def _goes_across(line: list[dict], gutter: float) -> bool:
    return any(part[0]["x0"] < gutter < part[-1]["x1"] for part in _parts_of_line(line))


def _text_by_columns(lines: list[list[dict]], gutter: float | None) -> str:
    """Reads the left column first, then the right one. Lines across the page stay in place."""
    if gutter is None:
        return "\n".join(_words_to_text(line) for line in lines)
    result, left, right = [], [], []
    for line in lines:
        if _goes_across(line, gutter):
            result += left + right + [_words_to_text(line)]
            left, right = [], []
            continue
        left.append(_words_to_text([word for word in line if word["x0"] < gutter]))
        right.append(_words_to_text([word for word in line if word["x0"] >= gutter]))
    return "\n".join(text for text in result + left + right if text)


def _is_real_table(table) -> bool:
    """Boxes and lines also look like tables. A real one has text in 2 rows and 2 columns."""
    rows = [[bool((cell or "").strip()) for cell in row] for row in table.extract()]
    full_rows = [row for row in rows if sum(row) >= 2]
    return len(full_rows) >= 2


def _lines_on_every_page(lines_of_pages: list[set[str]]) -> set[str]:
    """Text that repeats at the top or bottom of every page is a header or footer."""
    return set.intersection(*lines_of_pages) if len(lines_of_pages) > 1 else set()


# --- Word ---------------------------------------------------------------------------------


def _read_docx(file_name: str, content: bytes) -> CvDocument:
    try:
        document = docx.Document(BytesIO(content))
    except Exception:  # python-docx has many error types for damaged files
        raise CvProblem("This Word file is damaged. Please save it again.") from None

    body = document.element.body
    main_lines, has_table = _lines_of(document)
    boxes = [
        _paragraphs_text(box)
        for box in body.iter(qn("w:txbxContent"))
        if not any(parent.tag.endswith("}Fallback") for parent in box.iterancestors())
    ]
    boxes = [text for text in boxes if text]
    margins = _header_and_footer_lines(document)
    image_share = _largest_image_share(document)

    main_text = "\n".join(main_lines)
    text = "\n".join([*margins, main_text, *boxes])
    if len(re.findall(r"\w", text)) < 50:
        raise CvProblem(
            "There is no readable text in this Word file. If your CV is an image, "
            "please write the text in the document."
        )
    problems = []
    if any(int(cols.get(qn("w:num"), 1)) > 1 for cols in body.iter(qn("w:cols"))):
        problems.append("two columns")
    if has_table:
        problems.append("a table")
    if boxes:
        problems.append("text boxes")
    if image_share > BIG_IMAGE:
        problems.append("a large image")
    return CvDocument(
        file_name=file_name,
        text=text,
        system_text=main_text,
        main_text=main_text,
        layout_problems=problems,
    )


def _lines_of(container) -> tuple[list[str], bool]:
    """The text lines of a document, header or footer, and if it has a table with text."""
    lines, has_table = [], False
    for block in container.iter_inner_content():
        if isinstance(block, Paragraph):
            lines += block.text.splitlines()
            continue
        for row in block.rows:
            # A merged cell appears several times, so keep each text once.
            cells = list(dict.fromkeys(cell.text.strip() for cell in row.cells))
            line = "  ".join(cell for cell in cells if cell)
            has_table = has_table or bool(line)
            lines += line.splitlines()
    return [line.strip() for line in lines if line.strip()], has_table


def _header_and_footer_lines(document) -> list[str]:
    lines = []
    for section in document.sections:
        for part in (
            section.header, section.first_page_header, section.even_page_header,
            section.footer, section.first_page_footer, section.even_page_footer,
        ):  # fmt: skip
            if not part.is_linked_to_previous:
                lines += _lines_of(part)[0]
    return lines


def _paragraphs_text(element) -> str:
    paragraphs = element.iter(qn("w:p"))
    texts = ("".join(node.text or "" for node in p.iter(qn("w:t"))) for p in paragraphs)
    return "\n".join(text.strip() for text in texts if text.strip())


def _largest_image_share(document) -> float:
    section = document.sections[0]
    page_area = (section.page_width or 1) * (section.page_height or 1)
    areas = [0]
    for drawing in document.element.body.iter(qn("w:drawing")):
        if next(drawing.iter(qn("pic:pic")), None) is not None:
            size = next(drawing.iter(qn("wp:extent")))
            areas.append(int(size.get("cx")) * int(size.get("cy")))
    return max(areas) / page_area


# --- Is it an English CV? -----------------------------------------------------------------


def _stop_if_not_english(text: str) -> None:
    letters = [letter for letter in text if letter.isalpha()]
    latin = sum(letter < "\u0250" for letter in letters)
    words = re.findall(r"[^\W\d_]+", text.lower())
    counts = {
        language: sum(word in common.split() for word in words)
        for language, common in _COMMON_WORDS.items()
    }
    best = max(counts, key=counts.get)
    if latin < 0.7 * len(letters):
        raise CvProblem("This CV is not in English. The app can read only English CVs.")
    if counts[best] > 2 * counts["English"]:
        raise CvProblem(f"This CV seems to be in {best}. The app can read only English CVs.")


def _stop_if_not_a_cv(text: str) -> None:
    """A CV has at least two of these: contact details, dates and the usual sections."""
    signs = len(find_sections(text))
    signs += bool(EMAIL.search(text) or find_phone(text))
    signs += any(len(find_dates(line)) >= 2 for line in text.splitlines())
    if signs < 2:
        raise CvProblem(
            "This file does not look like a CV. The app found no contact details, "
            "no work dates and no sections such as Experience, Education or Skills."
        )


def find_sections(text: str) -> set[str]:
    """The standard sections that have a clear heading."""
    found = set()
    for line in text.splitlines():
        if len(line) > 60:
            continue
        # "E X P E R I E N C E", "Experience:" and "EXPERIENCE" are the same heading.
        heading = re.sub(r"[^a-z]", "", name_key(line).replace("&", "and"))
        for section, names in SECTIONS.items():
            if heading in {name.replace(" ", "") for name in names}:
                found.add(section)
    return found


# --- ATS checks ---------------------------------------------------------------------------


def ats_checks(
    cv: CvDocument, jobs: list[tuple[str, str]], degrees: list[tuple[str, str]]
) -> list[Check]:
    """Checks 1-6. Jobs and degrees are pairs: (name, dates as written in the CV)."""
    return [
        Check(name="Readable text", passed=True, note="The text of your CV can be selected."),
        _check_layout(cv),
        _check_contacts(cv),
        _check_sections(cv),
        check_dates(jobs, degrees),
        _check_preview(cv),
    ]


def _check_layout(cv: CvDocument) -> Check:
    if not cv.layout_problems:
        return Check(name="Simple layout", passed=True, note="One column with normal text.")
    found = " and ".join(cv.layout_problems)
    return Check(
        name="Simple layout",
        passed=False,
        note=f"Your CV has {found}. Use one column and move this text into normal paragraphs.",
    )


def _check_contacts(cv: CvDocument) -> Check:
    name = "Contact details"
    contacts = {
        "email": (EMAIL.search(cv.main_text), EMAIL.search(cv.text)),
        "phone number": (find_phone(cv.main_text), find_phone(cv.text)),
    }
    hidden = [contact for contact, (main, all_text) in contacts.items() if all_text and not main]
    found = [contact for contact, (main, _) in contacts.items() if main]
    if hidden:
        what = " and ".join(hidden)
        note = f"Move your {what} from the header, footer or text box into the main text."
        return Check(name=name, passed=False, note=note)
    if not found:
        return Check(name=name, passed=False, note="Add your email and phone number at the top.")
    return Check(name=name, passed=True, note=f"In the main text: {' and '.join(found)}.")


def _check_sections(cv: CvDocument) -> Check:
    missing = [section for section in SECTIONS if section not in find_sections(cv.text)]
    if missing:
        names = " and ".join(f"“{section}”" for section in missing)
        note = f"Add a heading with the standard name {names}, so a system can find this part."
        return Check(name="Sections", passed=False, note=note)
    return Check(name="Sections", passed=True, note="Experience, Education and Skills are there.")


def check_dates(jobs: list[tuple[str, str]], degrees: list[tuple[str, str]]) -> Check:
    """Every job needs a start and an end, every degree at least one date, all in one format."""
    unclear = [name for name, dates in jobs if len(find_dates(dates)) < 2]
    unclear += [name for name, dates in degrees if not find_dates(dates)]
    if unclear:
        note = f"Add clear dates to: {', '.join(unclear[:3])}. Example: Jan 2024 - Mar 2025."
        return Check(name="Dates", passed=False, note=note)
    formats = [date_formats(one) for _, dates in jobs + degrees for one in find_dates(dates)]
    formats = [fitting for fitting in formats if fitting]
    if not formats:
        note = "The app found no jobs or degrees with dates. Add dates such as Jan 2024 - Mar 2025."
        return Check(name="Dates", passed=False, note=note)
    if not set.intersection(*formats):
        used = sorted({min(fitting) for fitting in formats})
        note = f"Use one date format everywhere. Now your CV mixes: {', '.join(used)}."
        return Check(name="Dates", passed=False, note=note)
    return Check(name="Dates", passed=True, note="All dates are clear and have the same format.")


def _check_preview(cv: CvDocument) -> Check:
    unreadable = len(re.findall(r"\(cid:\d+\)|\ufffd", cv.system_text))
    if unreadable > 3:
        note = "Some letters can't be read. Use a common font and export the file again."
        return Check(name="Text preview", passed=False, note=note)
    note = "This is the text that a system reads. Check that nothing is missing."
    return Check(name="Text preview", passed=True, note=note)
