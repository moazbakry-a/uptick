"""Counting, comparison with the CV and the report data."""

from datetime import timedelta

import pytest

from core.ad_filter import JudgedAd, Selection, keep_newest
from core.compare import CvText, Status, compare, words_check
from core.counting import confidence, count_skills, share
from core.cv_skills import CvSkill
from core.dedupe import Job
from core.export import ads_markdown, report_markdown
from core.models import Check, Level, ReportRequest
from core.report import CvForReport, build_report, compare_reports
from tests.helpers import TODAY, ad, need

NAMES = {"ms excel": "Excel", "microsoft excel": "Excel", "excel": "Excel"}


def used(number, *requirements, company=None, **changes):
    """An ad that counts."""
    saved = ad(number, company=company or f"Company {number}", **changes)
    return JudgedAd(Job(saved), True, "Entry level.", "Entry", tuple(requirements), "target new")


def ads(total, **counts):
    """100 ads, for example with SQL=45: the first 45 require SQL."""
    return [
        used(number, *(need(name) for name, count in counts.items() if number <= count))
        for number in range(1, total + 1)
    ]


def skills(found, names=None):
    return {skill.name: skill for skill in count_skills(found, names or {})}


# --- Counting -----------------------------------------------------------------------------


def test_groups_have_exact_borders():
    found = skills(ads(100, A=40, B=39, C=20, D=19))
    assert {name: skill.group for name, skill in found.items()} == {
        "A": "must-have",
        "B": "preferred",
        "C": "preferred",
        "D": "rare",
    }


def test_the_share_is_rounded_down():
    assert share(399, 1000) == "39%"
    assert skills(ads(201, A=80))["A"].group == "preferred"  # 39.8% is not 40%


def test_a_must_have_needs_three_companies():
    def group(companies):
        found = [
            used(number, need("SAP"), company=company) for number, company in enumerate(companies)
        ]
        return skills(found)["SAP"].group

    assert group(["Sun Bank", "Sun Bank LLC", "Delta"] * 4) == "preferred"
    assert group(["Sun Bank", "Nile Cart", "Delta"] * 4) == "must-have"
    # Nobody knows how many companies "Confidential" is, so all of them count as one.
    assert group(["Confidential", "Confidential", "Delta"] * 4) == "preferred"


def test_only_required_mentions_make_a_must_have():
    nice = [used(number, need("Git", required=False)) for number in range(1, 31)]
    git = skills(nice)["Git"]
    assert (git.group, git.required_in, git.mentioned_in) == ("preferred", "0%", "100%")

    mixed = skills([*nice[:10], *(used(number, need("Git")) for number in range(11, 31))])["Git"]
    assert (mixed.group, mixed.required_in, mixed.mentioned_in) == ("must-have", "66%", "100%")
    assert (len(mixed.required), len(mixed.mentions)) == (20, 30)


def test_a_skill_counts_once_for_each_ad():
    twice = need("Excel", "Good Excel", level_words="Good", required=False)
    found = skills([used(1, need("MS Excel"), twice), used(2, need("Microsoft Excel"))], NAMES)
    assert list(found) == ["Excel"]
    excel = found["Excel"]
    assert [mention.required for mention in excel.mentions] == [True, True]
    assert excel.mentions[0].quote == "MS Excel"  # the sentence that requires it


def test_few_ads_show_counts_and_no_percentages():
    assert skills(ads(12, SQL=5))["SQL"].required_in == "5 of 12 ads"
    assert skills(ads(20, SQL=9))["SQL"].required_in == "45%"
    assert share(0, 0) == "0 of 0 ads"


def test_every_type_has_its_own_group():
    kinds = ["soft_skill", "soft_skill", "tool_or_skill"]
    found = [used(n, need("Teamwork", type=kind)) for n, kind in enumerate(kinds)]
    assert skills(found)["Teamwork"].type == "soft_skill"  # the most common type
    assert skills(found[1:])["Teamwork"].type == "soft_skill"  # a tie never goes to the skills


@pytest.mark.parametrize(
    ("number", "label"),
    [(0, "Very low"), (19, "Very low"), (20, "Low"), (49, "Low"), (50, "Medium"), (99, "Medium"),
     (100, "High"), (250, "High")],
)  # fmt: skip
def test_confidence(number, label):
    assert confidence(number) == label


# --- Comparison ---------------------------------------------------------------------------


def cv_skill(name, quote=None, level="", years=None, proof="", kind="tool_or_skill"):
    return CvSkill(
        name=name, type=kind, quote=quote or name, level_words=level, years=years, proof=proof
    )


def compared(cv, *levels, name="Python", kind="tool_or_skill", text="", names=None):
    """The market: one ad for each of the levels, for example "Strong" or ""."""
    market = [
        used(n, need(name, f"{level} {name}".strip(), level_words=level, type=kind))
        for n, level in enumerate(levels, 1)
    ]
    return compare(count_skills(market, names or {})[0], CvText(cv, text, names or {}))


@pytest.mark.parametrize(
    ("in_cv", "ad_level", "status", "tip"),
    [
        (cv_skill("Python", "Basic Python", "Basic"), "Strong", Status.IMPROVE, False),
        (cv_skill("Python", "Python, 3 years, built a test framework", years=3), "Strong",
         Status.FOUND, False),
        (cv_skill("Python"), "Strong", Status.FOUND, True),
        (cv_skill("Python", proof="Wrote scripts in Python."), "Strong", Status.FOUND, False),
        (cv_skill("Python", "Basic Python", "Basic"), "", Status.FOUND, False),
        (cv_skill("Python"), "", Status.FOUND, False),
    ],
)  # fmt: skip
def test_status_and_tip_of_a_skill(in_cv, ad_level, status, tip):
    skill = compared([in_cv], ad_level, ad_level, ad_level)
    assert (skill.status, bool(skill.tip)) == (status, tip)


def test_improvement_shows_both_sentences():
    skill = compared([cv_skill("Python", "Basic Python", "Basic")], "Strong", "Strong", "")
    assert (skill.cv_quote, skill.ad_quote) == ("Basic Python", "Strong Python")
    assert skill.ad_id in {mention.ad_id for mention in skill.market.mentions}


def test_more_than_half_of_the_ads_with_a_level_must_ask_for_more():
    basic = [cv_skill("Python", "Basic Python", "Basic")]
    assert compared(basic, "Good", "Good", "Basic", "", "").status is Status.IMPROVE
    assert compared(basic, "Good", "Basic", "", "").status is Status.FOUND


def test_only_a_must_have_can_need_improvement():
    basic = CvText([cv_skill("Python", "Basic Python", "Basic")], "", {})
    strong = need("Python", "Strong Python", level_words="Strong")
    market = [used(n, *([strong] if n <= 3 else [])) for n in range(1, 11)]
    assert compare(count_skills(market, {})[0], basic).status is Status.FOUND


def test_english_with_very_good_can_be_b2():
    b2 = [cv_skill("English", "English (B2)", "B2", kind="spoken_language")]
    language = {"name": "English", "kind": "spoken_language"}
    assert compared(b2, *["Very good"] * 3, **language).status is Status.FOUND
    assert compared(b2, *["Fluent"] * 3, **language).status is Status.IMPROVE


def test_other_names_of_a_skill_are_found():
    skill = compared([cv_skill("MS Excel")], "", "", "", name="Excel", names=NAMES)
    assert skill.status is Status.FOUND


@pytest.mark.parametrize(
    ("name", "text", "found"),
    [
        ("Regression testing", "• Ran regression testing every week.", True),
        ("SQL", "Reports with SQL and Tableau", True),
        ("Git", "Tools: Git, Trello", True),
        ("Ant", "Not even an ant is too small", False),
        ("Excel", "Reports in Excel", True),
        ("Excel", "I excel at teamwork", False),
        ("Java", "Tests in JavaScript", False),
        ("Go", "Go to market plan", False),  # too short to be sure
        ("Selenium", "Manual testing only", False),
    ],
)
def test_the_app_looks_in_the_text_before_it_says_not_found(name, text, found):
    skill = compared([], "", "", "", name=name, text=f"Mariam\n{text}\nEnd")
    assert skill.status is (Status.FOUND if found else Status.NOT_FOUND)
    assert skill.cv_quote == (text.strip("• ") if found else "")


def test_the_best_line_of_the_cv_counts():
    lines = [cv_skill("Python"), cv_skill("Python", "Python, 4 years", years=4), cv_skill("Python")]
    assert compared(lines, "Strong", "Strong", "Strong").cv_quote == "Python, 4 years"


def test_check_seven_compares_the_words():
    names = {**NAMES, "bug reports": "Bug tracking", "bug tracking": "Bug tracking"}
    cv = [cv_skill("Bug reports"), cv_skill("MS Excel")]
    text = "Bug reports and MS Excel"
    market = [used(n, need("Bug tracking"), need("Excel")) for n in range(1, 4)]
    found = [compare(skill, CvText(cv, text, names)) for skill in count_skills(market, names)]
    check = words_check(found, text)
    assert not check.passed
    assert "“Bug tracking”" in check.note
    assert "Excel" not in check.note  # "MS Excel" contains the word of the ads
    assert words_check(found, text + ", bug tracking").passed


# --- Report -------------------------------------------------------------------------------

REQUEST = ReportRequest(
    target_job="QA Engineer", level=Level.ENTRY, country="EG", titles=("QA Engineer",)
)


def report(
    found, cv=(), text="", older=False, related=(), sources=("jsearch", "theirstack"), **more
):
    selection = Selection(tuple(found), older, tuple(related))
    checks = [Check(name="Dates", passed=False, note="Use one format.")]
    return build_report(
        request=REQUEST, market="Egypt", selections=[selection], names={},
        cv=CvForReport(skills=list(cv), text=text, checks=checks), today=TODAY,
        sources=sources, **more,
    )  # fmt: skip


def test_result_and_order_of_the_must_haves():
    strong = need("SQL", "Strong SQL", level_words="Strong")
    market = [
        used(n, strong, need("Jira"), *([need("Selenium"), need("Git")] if n <= 40 else []))
        for n in range(1, 53)
    ]
    data = report(market, [cv_skill("SQL", "Basic SQL", "Basic"), cv_skill("Jira")])
    assert data.basis == "Based on 52 job ads. Medium confidence."
    assert [(s.name, str(s.status)) for s in data.must_haves] == [
        ("Git", "Not found"),
        ("Selenium", "Not found"),
        ("SQL", "Needs improvement"),
        ("Jira", "Found"),
    ]
    # 40 ads with 1.5 of 4 points and 12 ads with 1.5 of 2 points: 46.15%
    assert data.result == "Match score: 46%. This is the average for 52 ads."


def test_soft_skills_and_degrees_are_never_among_the_skills():
    degree = need("Bachelor's degree", type="education")
    data = report([used(n, degree, need("Teamwork", type="soft_skill")) for n in range(1, 31)])
    assert data.must_haves == []
    assert [skill.name for skill in data.other_requirements] == ["Bachelor's degree"]
    assert [skill.name for skill in data.of("must-have", "soft_skill")] == ["Teamwork"]


def test_a_report_without_ads():
    data = report([])
    assert data.result == "No matching job ads were found, so there is nothing to compare."
    assert data.basis == "Based on 0 job ads. Very low confidence."
    assert [check.name for check in data.checks] == ["Dates"]  # check 7 needs ads
    assert "nothing to compare" in report_markdown(data)
    assert "Used ads (0)" in ads_markdown(data)


def test_the_header_names_everything_unusual():
    old = JudgedAd(Job(ad(1)), True, "Entry level.", "Entry", (), "target older")
    data = report([old, used(2)], older=True, related=["Test Analyst"], sources=["jsearch"])
    assert data.notes == [
        "1 ad is 91-180 days old.",
        "Related jobs are included: Test Analyst.",
        "All ads come from JSearch.",
    ]
    assert report([used(1)]).notes == []


def test_every_found_ad_has_a_row_with_a_reason():
    copy = ad(2, posted_on=TODAY - timedelta(9), link="https://b.test")
    main = ad(1, title="Tester", posted_on=None, link="https://a.test", company="Nile Cart")
    joined = JudgedAd(Job(main, (copy,)), True, "Entry level.", "Entry", (), "target new")
    other = JudgedAd(Job(ad(3)), False, "Other profession.")
    rows = {row.id: row for row in report([joined, other]).ads}
    assert [row.used for row in rows.values()] == [True, False, False]
    assert rows[1].posted_on == copy.posted_on
    assert rows[1].links == ["https://a.test", "https://b.test"]
    assert rows[2].reason == "Copy of the same job: “Tester”, Nile Cart."
    assert all(row.reason for row in rows.values())


def test_next_level_is_never_in_the_statistics():
    market = [used(n, need("Jira")) for n in range(1, 31)]
    next_ads = [used(n, need("Jira"), need("Mentoring")) for n in range(31, 41)]
    data = report(market, next_level_ads=next_ads)
    assert (data.next_level.level, data.next_level.ads) == (Level.MID, 10)
    assert [skill.name for skill in data.next_level.skills] == ["Mentoring"]
    assert [skill.name for skill in data.skills] == ["Jira"]
    assert data.ads_used == 30


def test_two_reports_side_by_side():
    """The numbers are the ones on the page: "required in" for must-haves, else "mentioned in"."""
    plus = need("SQL", required=False)
    this = report(
        [used(n, need("Jira") if n <= 15 else plus) for n in range(1, 31)], [cv_skill("Jira")]
    )
    other = report([used(n, need("SQL"), need("Git")) for n in range(1, 11)])
    assert [list(row.values()) for row in compare_reports(this, other)] == [
        ["Jira", "Required, 50%", "Found", "Not in the ads", "-"],
        ["SQL", "Mentioned, 50%", "Not found", "Required, 10 of 10 ads", "Not found"],
        ["Git", "Not in the ads", "-", "Required, 10 of 10 ads", "Not found"],
    ]


def test_a_global_report_has_no_languages_and_licences():
    items = [
        need("SQL"), need("German", type="spoken_language"), need("Work permit", type="licence"),
        need("Bachelor's degree", type="education"),
    ]  # fmt: skip
    data = report([used(n, *items) for n in range(1, 31)], is_global=True)
    assert {skill.name for skill in data.skills} == {"SQL", "Bachelor's degree"}


def test_a_country_of_the_global_report_has_at_most_50_ads():
    found = [used(n, posted_on=TODAY - timedelta(n)) for n in range(1, 61)]
    selection = keep_newest(Selection(tuple(found), False, ()), 50)
    assert [item.job.id for item in selection.used] == list(range(1, 51))
    assert "already 50 newer ads" in selection.ads[-1].reason


# --- Markdown -----------------------------------------------------------------------------


def test_markdown_shows_the_ads_behind_every_must_have():
    tricky = {"title": "Tester | QA [m/f]", "link": "https://a.test"}
    market = [used(n, need("SQL", "Know SQL | joins"), **tricky) for n in range(1, 31)]
    data = report(market, [cv_skill("SQL", "Basic SQL", "Basic")])
    page = report_markdown(data)
    assert page.startswith("# QA Engineer, Entry level, Egypt\n\n28 December 2026. Based on 30")
    assert "| SQL | 100% | Found |" in page
    ads_page = ads_markdown(data)
    assert ads_page.count("“Know SQL | joins”") == 30
    assert "[Tester / QA (m/f)](https://a.test)" in ads_page


def test_the_report_never_says_that_the_user_lacks_a_skill():
    data = report([used(n, need("SQL")) for n in range(1, 31)])
    page = report_markdown(data).lower()
    assert "not found" in page
    assert not any(word in page for word in ("lack", "missing", "you don't have"))
