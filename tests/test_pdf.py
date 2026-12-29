"""The PDF files. The report always has one page, also with too much content."""

import io

import pdfplumber
import pytest

from core.compare import Status
from core.insights import Insight
from core.models import Check, Level
from core.page import SIZES, page_of
from core.pipeline import demo_app
from core.report import ReportData
from core.report_pdf import fit_page, report_pdf
from core.roadmap import Depth, KnownSkill, Roadmap, RoadmapItem
from core.roadmap_pdf import roadmap_pdf
from tests.helpers import TODAY, in_cv, make_report, need, report_with

LONG = "This sentence is much longer than a normal sentence in a job ad, " * 6


def pages_of(content: bytes):
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        return [
            (page.extract_text(), {round(c["size"], 1) for c in page.chars}) for page in pdf.pages
        ]


def text_of(content: bytes) -> str:
    return " ".join("\n".join(text for text, _ in pages_of(content)).split())


def huge_report(skills=30, language="") -> ReportData:
    """Far more than one page: many skills, long sentences and only failed checks."""
    names = [f"Very long name of a skill number {n} with many words" for n in range(skills)]
    asked = [
        need(name, f"Strong {name} {LONG}{language}", level_words="Strong", type=kind)
        for kind in ("tool_or_skill", "spoken_language")
        for name in (names if kind == "tool_or_skill" else ["English", "German", "French", "Dutch"])
    ]
    cv = [in_cv(name, "Basic") for name in names[::2]]
    cv += [in_cv(name, "Basic", type="spoken_language") for name in ("English", "German")]
    report = report_with(*cv, ads=[asked] * 20, Git=20, Jira=20, SQL=20, cv_text="Git, Jira, SQL")
    insights = [Insight(text=LONG, action=LONG, skills=["Git"], ad_ids=[1, 2, 3], total=40)] * 3
    checks = [Check(name=f"Check number {n}", passed=False, note=LONG) for n in range(7)]
    changes = {"insights": insights, "checks": checks, "notes": [LONG], "job": LONG}
    return report.model_copy(update=changes)


# --- One page -----------------------------------------------------------------------------


@pytest.mark.parametrize("country", ["EG", "JO"])
def test_the_demo_report_has_one_page_with_all_parts(tmp_path, country):
    report = make_report(demo_app(tmp_path, TODAY), country=country, mode="agent")
    ((text, sizes),) = pages_of(report_pdf(report))
    parts = [
        "QA Engineer", "Entry level (under 3 years)", report.market, "28 December 2026",
        report.basis, report.result.split(". ")[0], "Must-have skills",
        "Less often asked, not found", "Other requirements", "CV check",
    ]  # fmt: skip
    text = " ".join(text.split())
    places = [text.index(part) for part in parts]
    assert places[:7] == sorted(places[:7])
    assert "Your CV: “Basic SQL”" in text and "A job ad: “Good knowledge of SQL”" in text
    assert min(sizes) >= 9.5
    assert ("Fewer than 20 ads match" in text) is (country == "JO")


@pytest.mark.parametrize("skills", [0, 1, 5, 12, 30, 60])
def test_too_much_content_still_fits_on_one_page(skills):
    report = huge_report(skills)
    ((text, sizes),) = pages_of(report_pdf(report))
    assert min(sizes) >= 9.5
    assert {size for size in sizes if size < 11} == {9.5}  # only the small labels
    for number in range(7):
        assert f"Check number {number}" in text


def test_every_size_fits_better_than_the_one_before():
    report = huge_report()
    rows = [len(page_of(report, size).must_haves) for size in SIZES]
    assert rows == sorted(rows, reverse=True)
    page = fit_page(report)
    assert page.more.endswith("more must-have skills in the app")
    # The skills that need work stand on the page. Only then come the ones that are found.
    assert all(skill.status is not Status.FOUND for skill in page.must_haves)
    assert len(page.insights) == 1 and len(page.preferred) <= 3


def test_a_small_report_is_not_shortened():
    report = report_with(in_cv("SQL"), SQL=20, Selenium=10)
    page = fit_page(report)
    assert page == page_of(report, SIZES[0])
    assert page.more == ""
    assert [skill.name for skill in page.must_haves] == ["Selenium", "SQL"]


def test_a_report_without_ads_has_a_page(tmp_path):
    report = report_with().model_copy(update={"ads_used": 0, "skills": []})
    assert "No matching job ads were found" in text_of(report_pdf(report))


# --- Letters ------------------------------------------------------------------------------


def test_arabic_sentences_are_joined_and_ordered():
    quote = "خبرة جيدة في SQL"
    report = report_with(in_cv("SQL", "Basic"), ads=[[need("SQL", quote, level_words="good")]] * 20)
    text = text_of(report_pdf(report))
    assert "SQL" in text
    # The PDF has the joined forms of the letters, not the single ones.
    assert any("\ufe70" <= letter <= "\ufeff" for letter in text)


def test_letters_that_the_font_does_not_have_are_explained():
    quote = "SQLの良い知識"
    report = report_with(in_cv("SQL", "Basic"), ads=[[need("SQL", quote, level_words="good")]] * 20)
    assert "Please open it in the app" in text_of(report_pdf(report))


def test_special_signs_do_not_break_the_file():
    report = report_with(in_cv("C++ & <b>C</b>"), **{"C++ & <b>C</b>": 20})
    assert "C++ & <b>C</b>" in text_of(report_pdf(report))


# --- The roadmap --------------------------------------------------------------------------


def test_the_roadmap_file_has_everything():
    item = RoadmapItem(
        skill="Playwright", depth=Depth.USE, why="Required in 50% of the ads",
        topics=["Locators", "Waiting <fast>"], skip_for_now=["Component tests"],
        needed_first=["Java"], builds_on=["Git"],
    )  # fmt: skip
    many = [item.model_copy(update={"skill": f"Skill {n}"}) for n in range(20)]
    roadmap = Roadmap(
        job="QA Engineer", level=Level.ENTRY, market="Egypt", items=[item, *many],
        known=[KnownSkill(name="Python", step=None), KnownSkill(name="Git", step=3)],
    )  # fmt: skip
    pages = pages_of(roadmap_pdf(roadmap))
    assert len(pages) > 1
    assert min(min(sizes) for _, sizes in pages) >= 9.5
    text = text_of(roadmap_pdf(roadmap))
    for part in (
        "Target depth: 2 Use. Can do common tasks with some help.", "1. Playwright",
        "Required in 50% of the ads", "Locators", "Waiting <fast>",
        "Skip for now: Component tests", "Needed first: Java.",
        "You can use what you know already: Git.", "21. Skill 19",
        "Git (strong).", "but they count as known: Python.",
    ):  # fmt: skip
        assert part in text
