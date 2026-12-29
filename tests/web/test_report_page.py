"""The report: every number leads to its ads, and nothing gets lost on the way to the page."""

from collections import Counter
from datetime import datetime

import pytest

from app.views import report_view
from core.compare import Status
from core.models import Level
from core.pipeline import ReportInfo
from core.score import ad_scores, percent
from tests.helpers import in_cv, report_with
from tests.web.site import EGYPT, JORDAN, NAMES, report_of


@pytest.mark.parametrize("number", [EGYPT, JORDAN])
def test_every_must_have_opens_the_ads_behind_it(demo, finished_reports, number):
    """The page has every ad and every sentence behind a number."""
    page, report = demo.get(f"reports/{number}"), report_of(finished_reports, number)
    skills = {skill["name"]: skill for skill in page["skills"]}
    ads = {ad["id"]: ad for ad in page["ads"]}
    assert report.must_haves
    for skill in report.must_haves:
        shown = skills[skill.name]
        required = [mention for mention in shown["mentions"] if mention["required"]]
        assert shown["required"] == skill.market.required_in.removesuffix(" ads")
        assert [(m["ad"], m["quote"]) for m in required] == [
            (mention.ad_id, mention.quote) for mention in skill.market.required
        ]
        assert all(ads[mention["ad"]]["used"] for mention in shown["mentions"])


def test_needs_improvement_shows_both_sentences(demo, finished_reports):
    """A skill to improve shows the sentence from the CV and the one from the ad."""
    page, report = demo.get(f"reports/{EGYPT}"), report_of(finished_reports, EGYPT)
    improve = [skill for skill in report.skills if skill.status is Status.IMPROVE]
    assert improve
    for skill in improve:
        [shown] = [one for one in page["skills"] if one["name"] == skill.name]
        assert shown["status"] == "improve"
        assert (shown["cv"], shown["ad"]) == (skill.cv_quote, skill.ad_quote)
        assert shown["cv"] and shown["ad"]


def test_the_scores_are_the_ones_of_the_core(demo, finished_reports):
    page, report = demo.get(f"reports/{EGYPT}"), report_of(finished_reports, EGYPT)
    assert page["match"] == {"percent": 63, "ads": 49} and page["nice"]["percent"] == 13
    assert (report.match.percent, report.nice_to_have.percent) == (63, 13)
    assert [(band["id"], band["ads"]) for band in page["bands"]] == [
        ("strong", 16), ("medium", 23), ("low", 10),
    ]  # fmt: skip
    for band in page["bands"]:
        ads = [ad for ad in page["ads"] if ad["band"] == band["id"]]
        assert len(ads) == band["ads"], "a click on the band opens exactly these ads"
    scores = ad_scores(report.skills, required=True)
    assert all(ad["match"] == percent(scores[ad["id"]]) for ad in page["ads"] if ad["band"])
    gains = [(one["name"], one["now"], one["then"]) for one in page["learn_first"]]
    assert gains == [("API testing", 63, 70), ("Selenium", 63, 70), ("Postman", 63, 67)]


def test_the_circles_of_the_home_page_show_the_same_numbers_as_the_pages(demo):
    page = demo.get(f"reports/{EGYPT}")
    assert page["circles"] == {
        "report": "63%", "ads": "50", "skills": "24", "nice": "13%", "insights": "3",
        "roadmap": "API testing", "next": "Mid",
    }  # fmt: skip
    assert page["match"]["percent"] == 63 and page["nice"]["percent"] == 13
    assert sum(ad["used"] for ad in page["ads"]) == 50 and len(page["insights"]) == 3
    assert page["learn_first"][0]["name"] == "API testing" and page["next"]["level"] == "Mid"
    few = demo.get(f"reports/{JORDAN}")["circles"]
    assert few["report"] == few["nice"] == "Not enough ads" and few["ads"] == "10"


@pytest.mark.parametrize(
    ("cv", "asked", "roadmap"),
    [((), {"Git": 20}, "Git"), ((in_cv("Git"),), {"Git": 20}, "All found"), ((), {}, "–")],
)
def test_the_circle_learn_first_is_never_empty(cv, asked, roadmap):
    info = ReportInfo(
        id=1, job="QA", level=Level.ENTRY, market="Egypt", created_at=datetime(2026, 12, 28),
        is_done=True, is_global=False,
    )  # fmt: skip
    page = report_view(report_with(*cv, **asked), info, [])
    assert page["circles"]["roadmap"] == roadmap and page["circles"]["next"] == "–"


@pytest.mark.parametrize("number", [EGYPT, JORDAN])
def test_a_click_on_found_shows_as_many_skills_as_the_row_says(demo, number):
    page = demo.get(f"reports/{number}")
    tools = [skill for skill in page["skills"] if skill["is_tool"]]
    lists = {
        "skills": tools,
        "nice": [skill for skill in tools if skill["nice_width"]],
        "next": page["next"]["skills"] if page["next"] else [],
    }
    assert page["circles"]["skills"] == str(len(tools)) and lists["nice"]
    for name, skills in lists.items():
        shown = Counter(skill["status"] for skill in skills)
        rows = page["in_cv"][name]
        assert {row["id"]: row["count"] for row in rows} == {one: shown[one] for one in NAMES}
        assert not skills or sum(row["width"] for row in rows) == pytest.approx(100)


def test_with_few_ads_there_are_no_percentages(demo):
    page = demo.get(f"reports/{JORDAN}")
    assert page["match"]["percent"] is None and page["nice"]["percent"] is None
    assert all(one["then"] is None for one in page["learn_first"])
    assert page["warning"] and page["confidence"] == "Very low"
    assert not any("%" in skill["required"] + skill["nice"] for skill in page["skills"])


def test_the_page_has_every_part_of_the_report(demo, finished_reports):
    page, report = demo.get(f"reports/{EGYPT}"), report_of(finished_reports, EGYPT)
    assert {(s["name"], NAMES[s["status"]]) for s in page["skills"]} == {
        (skill.name, skill.status) for skill in report.skills
    }
    assert [i["text"] for i in page["insights"]] == [i.text for i in report.insights]
    assert [i["ads"] for i in page["insights"]] == [i.ad_ids for i in report.insights]
    assert [c["note"] for c in page["checks"]] == [c.note for c in report.checks_to_fix]
    assert page["steps"] == [step.model_dump() for step in report.steps]
    assert page["notes"] == report.notes and page["ai"] == report.ai
    assert "without a real sentence" in page["dropped"]
    assert page["next"]["level"] == "Mid"
    assert [s["name"] for s in page["next"]["skills"]] == [
        skill.name for skill in report.next_level.skills
    ]


def test_every_ad_has_a_reason(demo, finished_reports):
    page, report = demo.get(f"reports/{EGYPT}"), report_of(finished_reports, EGYPT)
    assert len(page["ads"]) == len(report.ads)
    assert sum(ad["used"] for ad in page["ads"]) == report.ads_used
    assert all(ad["reason"] and ad["date"] and ad["source"] for ad in page["ads"])


def test_go_global_is_only_for_small_markets_and_makes_a_separate_report(demo):
    assert not demo.get(f"reports/{EGYPT}")["can_go_global"]
    demo.post(f"reports/{EGYPT}/global", status=409)

    assert demo.get(f"reports/{JORDAN}")["can_go_global"]
    offer = demo.get(f"reports/{JORDAN}/global")
    assert offer["max_requests"] == 40 and offer["can_search"] and offer["saved"] is None
    number = demo.post(f"reports/{JORDAN}/global")["id"]
    demo.wait()
    report = demo.get(f"reports/{number}")
    assert report["is_global"] and report["market"] == "USA, UK, Canada and Germany"
    assert not report["can_go_global"] and report["others"] == []
    assert demo.get(f"reports/{JORDAN}")["market"] == "Jordan", "the local report is still there"
    assert demo.get(f"reports/{JORDAN}/global")["saved"]["count"] > 0

    # A global report is never compared with a local one.
    demo.get(f"reports/{EGYPT}/compare/{number}", status=404)
    assert [other["id"] for other in demo.get(f"reports/{EGYPT}")["others"]] == [JORDAN]


def test_two_local_reports_can_be_compared(demo):
    table = demo.get(f"reports/{EGYPT}/compare/{JORDAN}")
    assert table["this"].startswith("Match score: 63%.")
    assert ["SQL", "Required, 50%", "To improve", "Required, 5 of 10 ads", "To improve"] in (
        table["rows"]
    )


def test_old_reports_are_on_the_start_page(demo):
    lines = demo.get("start")["reports"]
    assert [(line["id"], line["market"], line["percent"]) for line in lines] == [
        (JORDAN, "Jordan", None),
        (EGYPT, "Egypt", 63),
    ]


@pytest.mark.parametrize("address", ["99", "abc", "0", "-1"])
def test_a_wrong_address_gets_a_message(demo, address):
    assert demo.get(f"reports/{address}", 404)["error"] == "This report does not exist."


def test_the_demo_and_real_reports_are_separate(demo, real):
    assert demo.get("start")["reports"]
    site = real()
    assert site.get("start")["reports"] == []
    site.get(f"reports/{EGYPT}", 404)


@pytest.mark.parametrize(
    ("file", "start"), [("report.pdf", b"%PDF"), ("report.md", b"# QA Engineer")]
)
def test_the_report_can_be_downloaded(demo, file, start):
    answer = demo.client.get(f"/api/demo/reports/{EGYPT}/{file}")
    assert answer.status_code == 200 and answer.content.startswith(start)
    assert "attachment" in answer.headers["content-disposition"]
