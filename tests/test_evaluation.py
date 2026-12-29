"""The scripts for the labels must count correctly, or the measured quality is worthless."""

import csv

import pytest

from core.ad_reader import CheckedFacts
from core.dedupe import join_copies
from core.models import Level, ReportRequest
from tests.evaluation.labels import (
    compare_levels,
    compare_requirements,
    make_files,
    read_csv,
    result_text,
)
from tests.helpers import ad, facts, need, part

REQUEST = ReportRequest(
    target_job="QA Engineer", level=Level.ENTRY, country="EG", titles=("QA Engineer",)
)


def checked(**changes) -> CheckedFacts:
    return CheckedFacts(**facts(**changes).model_dump())


def test_label_files_are_empty_and_hold_the_full_ad(tmp_path):
    jobs = join_copies([ad(n, text=f"Text <b>{n}</b>", company=f"C{n}") for n in range(1, 41)])
    make_files(jobs, tmp_path)
    levels, requirements = (
        read_csv(tmp_path / "levels.csv"),
        read_csv(tmp_path / "requirements.csv"),
    )
    assert (len(levels), len(requirements)) == (30, 20)
    assert all(row[3:] == ["", ""] for row in levels + requirements)
    page = (tmp_path / "ads.html").read_text(encoding="utf-8")
    assert page.count("<article") == 30
    assert "Text &lt;b&gt;" in page


def test_levels_are_compared_and_senior_ads_in_the_report_are_serious():
    jobs = {job.id: job for job in join_copies([ad(n, text=f"Text {n}") for n in range(1, 5)])}
    all_facts = {
        1: checked(parts=[part(years=1)]),
        2: checked(parts=[part(years=6)]),
        3: checked(parts=[part(years=1)]),
        4: checked(),
    }
    rows = [
        ["1", "1", "Tester", "yes", "entry"],
        ["2", "2", "Tester", "yes", "Senior"],
        ["3", "3", "Tester", "", "senior"],
        ["4", "4", "Tester", "", ""],  # not labelled yet
    ]
    correct, total, differences = compare_levels(rows, jobs, all_facts, REQUEST)
    assert (correct, total) == (2, 3)
    assert differences == [
        "Ad 3 (Tester): you say senior, the app says entry.",
        "SERIOUS: ad 3 (Tester) is used, but it is senior.",
    ]


def test_the_level_of_another_job_does_not_matter():
    jobs = {job.id: job for job in join_copies([ad(n, text=f"Text {n}") for n in range(1, 5)])}
    all_facts = {n: checked(parts=[part(years=1)]) for n in (1, 2)} | {
        3: checked(match="other"),
        4: checked(match="other"),
    }
    rows = [
        ["1", "1", "Tester", "no", ""],
        ["2", "2", "Tester", "no", "senior"],
        ["3", "3", "Tester", "no", ""],
        ["4", "4", "Tester", "yes", "entry"],
    ]
    correct, total, differences = compare_levels(rows, jobs, all_facts, REQUEST)
    assert (correct, total) == (0, 1)
    assert differences == [
        "Ad 1 (Tester): you and the app disagree about the job.",
        "Ad 2 (Tester): you and the app disagree about the job.",
        "Ad 4 (Tester): you and the app disagree about the job.",
        "Ad 4 (Tester): you say entry, the app says none.",
    ]


def test_a_word_that_is_not_a_level_is_reported():
    jobs = {job.id: job for job in join_copies([ad(1)])}
    rows = [["1", "1", "Tester", "yes", "junior"]]
    correct, total, differences = compare_levels(rows, jobs, {1: checked()}, REQUEST)
    assert (correct, total) == (0, 0)
    assert differences == [
        "Ad 1 (Tester): “junior” is not a level. Use entry, mid, senior, expert or none."
    ]


def test_requirements_are_compared_by_skill_and_not_by_spelling():
    all_facts = {
        1: checked(
            requirements=[
                need("Microsoft Excel"), need("MySQL"), need("Cypress"), need("Jira"),
            ]
        )
    }  # fmt: skip
    rows = [["1", "1", "Tester", "Excel; SQL", "Cypress"], ["2", "2", "Tester", "", ""]]
    names = {"microsoft excel": "Excel"}
    correct, total, differences = compare_requirements(rows, all_facts, names, set())
    assert (correct, total) == (1, 4)
    assert [(row["name"], row["problem"]) for row in differences] == [
        ("MySQL", "only the app found it"),
        ("Cypress", "the app says required, you say the opposite"),
        ("Jira", "only the app found it"),
        ("SQL", "only you found it"),
    ]
    correct, total, _ = compare_requirements(rows, all_facts, names, {("1", "Jira")})
    assert (correct, total) == (2, 4)


def test_an_ad_without_requirements_gets_the_label_none():
    all_facts = {1: checked(requirements=[need("Jira")])}
    correct, total, differences = compare_requirements(
        [["1", "1", "Tester", "None", ""]], all_facts, {}, set()
    )
    assert (correct, total) == (0, 1)
    assert [row["name"] for row in differences] == ["Jira"]


def test_result_text():
    assert result_text(27, 30, "Levels") == "Levels: 27 of 30 correct (90%). Target of 90% reached."
    assert "NOT reached" in result_text(26, 30, "Levels")
    assert result_text(0, 0, "Levels") == "Levels: no labels yet."


@pytest.mark.parametrize("encoding", ["utf-8-sig", "cp1256"])
@pytest.mark.parametrize("separator", [",", ";"])
def test_excel_can_save_the_file_in_different_ways(tmp_path, encoding, separator):
    lines = [
        ["number", "ad_id", "title", "required", "nice to have"],
        ["1", "7", "مختبر برمجيات", '"SQL; Jira\r\nGit"', "Java"],
    ]
    text = "\r\n".join(separator.join(line) for line in lines)
    (tmp_path / "file.csv").write_bytes(text.encode(encoding))
    [[number, ad_id, _, required, nice]] = read_csv(tmp_path / "file.csv")
    assert (number, ad_id, required.split(), nice) == ("1", "7", ["SQL;", "Jira", "Git"], "Java")


def test_files_open_correctly_in_excel(tmp_path):
    make_files(join_copies([ad(1, title="مختبر برمجيات", text="x")]), tmp_path)
    assert (tmp_path / "levels.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    with (tmp_path / "levels.csv").open(encoding="utf-8-sig", newline="") as file:
        assert next(csv.DictReader(file))["title"] == "مختبر برمجيات"
