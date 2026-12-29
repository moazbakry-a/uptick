"""Every invented CV must give the expected result."""

from io import BytesIO
from pathlib import Path

import pytest
from reportlab.pdfgen.canvas import Canvas

from core.cv_reader import CvProblem, ats_checks, check_dates, find_sections, read_cv
from tests.fixtures.make_cvs import EDUCATION, EXPERIENCE, SKILLS, SUMMARY, write_lines

CVS = Path(__file__).parent / "fixtures" / "cvs"

JOBS = [("Junior QA Tester", "Jan 2025 - Present"), ("Support Agent", "Jun 2023 - Dec 2024")]
DEGREES = [("Bachelor of Commerce", "Sep 2019 - Jun 2023")]


def read(name: str):
    return read_cv(name, (CVS / name).read_bytes())


def pdf(*columns: dict) -> bytes:
    buffer = BytesIO()
    canvas = Canvas(buffer)
    for column in columns:
        write_lines(canvas, **column)
    canvas.save()
    return buffer.getvalue()


def failed_checks(cv, jobs=JOBS, degrees=DEGREES) -> list[str]:
    return [check.name for check in ats_checks(cv, jobs, degrees) if not check.passed]


@pytest.mark.parametrize(
    "name",
    [
        "clean.pdf", "clean.docx", "basic_python.pdf", "python_without_level.pdf",
        "python_three_years.pdf", "no_python.pdf",
    ],
)  # fmt: skip
def test_clean_cvs_pass_all_checks(name):
    cv = read(name)
    assert cv.layout_problems == []
    assert failed_checks(cv) == []


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("scanned.pdf", "scanned image"),
        ("not_a_cv.pdf", "does not look like a CV"),
        ("german.pdf", "German"),
        ("password.pdf", "password"),
    ],
)
def test_wrong_files_stop_with_an_explanation(name, message):
    with pytest.raises(CvProblem, match=message):
        read(name)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"%PDF-1.4 broken", "damaged"),
        (b"PK\x03\x04 word/document.xml broken", "damaged"),
        (b"\xd0\xcf\x11\xe0 old Word file", "not a PDF or Word"),
        (b"", "not a PDF or Word"),
        (b"x" * (10 * 1024 * 1024 + 1), "larger than 10 MB"),
    ],
)
def test_broken_or_unknown_files(content, message):
    with pytest.raises(CvProblem, match=message):
        read_cv("file", content)


def test_two_columns_are_read_one_after_the_other():
    cv = read("two_columns.pdf")
    assert cv.layout_problems == ["two columns"]
    assert failed_checks(cv) == ["Simple layout"]
    lines = cv.text.splitlines()
    assert lines.index("Basic SQL") < lines.index("Summary")
    assert "Junior QA Tester, Nile Cart Jan 2025 - Present" in lines
    assert "Contact Summary" in cv.system_text  # a simple system mixes the columns


def test_a_column_on_the_right_is_found():
    content = pdf(
        {"lines": [*SUMMARY, *EXPERIENCE, *EDUCATION], "right": 390},
        {"lines": [*SKILLS, "mariam.samir@example.com", "Jira", "Excel", "Agile"], "x": 420},
    )
    assert read_cv("cv.pdf", content).layout_problems == ["two columns"]


def test_dates_on_one_side_are_not_a_column():
    jobs = [f"Tester, Company {number}\tJan 201{number} - Dec 201{number}" for number in range(9)]
    dates_right = pdf({"lines": [*SUMMARY, "# Experience", *jobs, *SKILLS]})
    assert read_cv("cv.pdf", dates_right).layout_problems == []

    names = [f"Tester at Company {number}" for number in range(9)]
    dates = [f"Jan 201{number} - Dec 201{number}" for number in range(9)]
    dates_left = pdf(
        {"lines": [*SUMMARY, "# Experience"]},
        {"lines": dates, "top": 700},
        {"lines": names, "top": 700, "x": 200},
        {"lines": SKILLS, "top": 500},
    )
    cv = read_cv("cv.pdf", dates_left)
    assert cv.layout_problems == []
    assert "Jan 2010 - Dec 2010 Tester at Company 0" in cv.text


def test_tables_and_text_boxes_in_word_are_found_and_still_read():
    cv = read("table_and_text_box.docx")
    assert cv.layout_problems == ["a table", "text boxes"]
    assert "Basic Python" in cv.text
    assert "English (B2)" in cv.text


def test_contacts_in_the_word_header_must_move():
    cv = read("contacts_in_header.docx")
    check = next(c for c in ats_checks(cv, JOBS, DEGREES) if c.name == "Contact details")
    assert not check.passed
    assert "email and phone number" in check.note
    assert "example.com" not in cv.system_text


@pytest.mark.parametrize(
    ("line", "section"),
    [
        ("EXPERIENCE", "Experience"),
        ("E X P E R I E N C E", "Experience"),
        ("Work Experience:", "Experience"),
        ("Education & Training", "Education"),
        ("Technical Skills", "Skills"),
    ],
)
def test_standard_section_names(line, section):
    assert find_sections(line) == {section}


@pytest.mark.parametrize("line", ["My journey", "I have experience in testing", "What I can do"])
def test_other_headings_are_not_standard(line):
    assert find_sections(line) == set()


def test_missing_section_is_reported():
    cv = read("clean.pdf")
    cv.text = cv.text.replace("Skills", "What I can do")
    check = next(c for c in ats_checks(cv, JOBS, DEGREES) if c.name == "Sections")
    assert not check.passed
    assert "“Skills”" in check.note


@pytest.mark.parametrize(
    ("jobs", "degrees", "passed", "words"),
    [
        (JOBS, DEGREES, True, "same format"),
        ([("Tester", "May 2024 - June 2025")], [("BSc", "January 2020")], True, "same format"),
        ([("Tester", "06/2023 - 12/2024"), *JOBS], [], False, "one date format"),
        ([("Tester", "Jan 2024")], [], False, "Add clear dates to: Tester"),
        (JOBS, [("Bachelor", "")], False, "Add clear dates to: Bachelor"),
        ([], [], False, "no jobs or degrees with dates"),
    ],
)
def test_date_check(jobs, degrees, passed, words):
    check = check_dates(jobs, degrees)
    assert check.passed is passed
    assert words in check.note
