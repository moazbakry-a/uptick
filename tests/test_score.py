"""The match score: how many of the requested skills the CV covers, as the average of all ads."""

from fractions import Fraction

import pytest

from core.compare import Status
from core.pipeline import demo_app
from core.score import ad_scores, band, learn_first, percent, score
from tests.helpers import TODAY, in_cv, make_report, need, report_with


def plus(name):
    return need(name, required=False)


def test_the_example_of_the_user():
    """An ad with 5 main requirements and 4 that are nice to have."""
    main = [need(name) for name in ("SQL", "Jira", "Git", "Java", "Python")]
    nice = [plus("Docker"), plus("Kotlin"), plus("Figma"), plus("Linux")]
    report = report_with(in_cv("SQL"), in_cv("Jira"), in_cv("Docker"), ads=[[*main, *nice]] * 20)
    assert report.match.percent == 40  # 2 of 5
    assert report.nice_to_have.percent == 25  # 1 of 4
    assert (report.match.ads, report.nice_to_have.ads) == (20, 20)


def test_every_ad_is_equally_important():
    """The score is the average of the ads, not of the skills."""
    one, four = [need("SQL")], [need(name) for name in ("Java", "Kotlin", "Swift", "Rust")]
    report = report_with(in_cv("SQL"), ads=[*[one] * 10, *[four] * 10])
    assert report.match.percent == 50  # 10 ads with 100% and 10 ads with 0%


def test_needs_improvement_counts_half():
    ask = need("SQL", "Strong SQL", level_words="Strong")
    report = report_with(in_cv("SQL", "Basic"), ads=[[ask]] * 20)
    assert report.must_haves[0].status is Status.IMPROVE
    assert report.match.percent == 50


def test_other_requirements_do_not_count():
    """Only tools and skills: no degrees, languages, soft skills or years."""
    others = [need("English", type="spoken_language"), need("Teamwork", type="soft_skill")]
    others += [need("Bachelor's degree", type="education")]
    report = report_with(in_cv("SQL"), ads=[[need("SQL"), *others]] * 20)
    assert report.match.percent == 100


def test_rare_skills_count_too():
    ads = [[need("SQL"), need(f"Rare tool {number}")] for number in range(20)]
    assert report_with(in_cv("SQL"), ads=ads).match.percent == 50


def test_an_ad_without_required_skills_is_left_out():
    ads = [*[[need("SQL")]] * 20, *[[plus("Java")]] * 20, *[[]] * 5]
    report = report_with(in_cv("SQL"), ads=ads)
    assert (report.match.percent, report.match.ads) == (100, 20)
    assert (report.nice_to_have.percent, report.nice_to_have.ads) == (0, 20)


@pytest.mark.parametrize(("ads", "shown"), [(19, None), (20, 100)])
def test_no_score_with_fewer_than_20_ads(ads, shown):
    report = report_with(in_cv("SQL"), ads=[[need("SQL")]] * ads)
    assert report.match.percent == shown
    assert ("Not enough ads" in report.result) is (shown is None)


def test_the_score_is_rounded_down():
    assert percent(Fraction(2, 3)) == 66
    assert percent(Fraction(9999, 10000)) == 99


@pytest.mark.parametrize(
    ("result", "name"),
    [(Fraction(1), "strong"), (Fraction(3, 4), "strong"), (Fraction(74, 100), "medium"),
     (Fraction(1, 2), "medium"), (Fraction(49, 100), "low"), (Fraction(0), "low")],
)  # fmt: skip
def test_the_limits_of_the_three_groups(result, name):
    assert band(result) == name


def test_learn_first_shows_the_true_new_score():
    """If the CV had this skill, the report would really show the promised number."""
    counts = {"SQL": 20, "Java": 12, "Git": 8, "Docker": 4, "Figma": 1}
    report = report_with(in_cv("SQL"), **counts)
    first = report.learn_first
    assert [gain.skill.name for gain in first] == ["Java", "Git", "Docker"]
    for gain in first:
        better = report_with(in_cv("SQL"), in_cv(gain.skill.name), **counts)
        assert better.match.exact == report.match.exact + gain.exact


def test_learn_first_has_no_skill_that_is_found():
    report = report_with(in_cv("SQL"), in_cv("Git"), SQL=20, Git=20)
    assert report.learn_first == []
    assert learn_first([]) == []


def test_the_demo_report_has_the_numbers_of_the_test_guide(tmp_path):
    report = make_report(demo_app(tmp_path, TODAY), mode="agent")
    assert report.result == (
        "Match score: 63%. This is the average for 49 ads. Nice to have: 13%, for 37 ads."
    )
    results = ad_scores(report.skills, required=True).values()
    groups = [band(result) for result in results]
    assert [groups.count(name) for name in ("strong", "medium", "low")] == [16, 23, 10]
    new = [(g.skill.name, percent(report.match.exact + g.exact)) for g in report.learn_first]
    assert new == [("API testing", 70), ("Selenium", 70), ("Postman", 67)]


def test_a_report_without_ads_has_no_score():
    nothing = score([], required=True)
    assert (nothing.ads, nothing.percent) == (0, None)
