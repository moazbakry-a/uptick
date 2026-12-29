"""The files for Notion. The PDF files are tested in test_pdf.py."""

import csv
import io
import re

import pytest

from core.compare import Status
from core.export import file_name, report_markdown, roadmap_csv
from core.models import Level
from core.pipeline import demo_app
from core.roadmap import Depth, Roadmap, RoadmapItem
from tests.helpers import TODAY, make_report, report_with


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    app = demo_app(tmp_path_factory.mktemp("export"), TODAY)
    make_report(app, country="EG", mode="agent")
    return app


def test_the_markdown_page_has_everything_from_the_report(app):
    report = app.report(1)
    page = report_markdown(report)
    for skill in report.must_haves:
        assert f"| {skill.name} | {skill.market.required_in} | {skill.status}" in page
        if skill.status is Status.IMPROVE:
            assert f"Your CV: “{skill.cv_quote}”. A job ad: “{skill.ad_quote}”" in page
    for skill in report.preferred_not_found:
        assert f"| {skill.name} | {skill.market.mentioned_in} |" in page
    for skill in report.other_requirements:
        assert f"| {skill.name} | " in page
    for check in report.checks_to_fix:
        assert check.note in page
    for insight in report.insights[:2]:
        assert f"{insight.text} ({insight.found_in}) **{insight.action}**" in page
    assert re.findall("^## (.+)$", page, re.MULTILINE) == [
        "Must-have skills", "Less often asked, not found in your CV", "Other requirements",
        "What the market shows", "CV check",
    ]  # fmt: skip


def rows_of(roadmap: Roadmap) -> list[dict]:
    return list(csv.DictReader(io.StringIO(roadmap_csv(roadmap))))


def test_the_roadmap_table_has_the_columns_for_notion(app):
    missing = [skill.name for skill in app.report(1).must_haves if skill.status is Status.NOT_FOUND]
    roadmap = app.make_roadmap(1, missing)
    rows = rows_of(roadmap)
    assert list(rows[0]) == [
        "Order", "Skill", "Target depth", "Topics", "Skip for now", "Needed first", "Status",
    ]  # fmt: skip
    assert [row["Order"] for row in rows] == [str(n + 1) for n in range(len(roadmap.items))]
    for row, item in zip(rows, roadmap.items, strict=True):
        assert (row["Skill"], row["Target depth"]) == (item.skill, item.depth.label)
        assert row["Topics"].split("; ") == item.topics
        assert row["Needed first"] == ", ".join(item.needed_first)
        assert row["Status"] == "Not started"


def test_a_skill_name_is_never_a_formula_in_excel():
    item = RoadmapItem(
        skill='=HYPERLINK("https://bad.test", "SQL")', depth=Depth.USE, why="",
        topics=["Joins, groups", 'The "having" part'], skip_for_now=["-1 as a value"],
    )  # fmt: skip
    roadmap = Roadmap(job="QA Engineer", level=Level.ENTRY, market="Egypt", items=[item], known=[])
    (row,) = rows_of(roadmap)
    assert row["Skill"] == "'" + item.skill
    assert row["Skip for now"] == "'-1 as a value"
    assert row["Topics"] == 'Joins, groups; The "having" part'


def test_the_file_name_works_on_every_computer():
    report = report_with(SQL=20)
    assert file_name(report) == "QA_Engineer_entry_Egypt_2026-12-28"
    strange = report.model_copy(update={"job": 'C++/C# Developer: "R&D" <Cairo>?'})
    assert re.fullmatch(r"[\w-]+", file_name(strange))
