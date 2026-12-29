"""The start page, the CV check and the choices before the search."""

import pytest

from core.config import PROJECT_FOLDER
from core.pipeline import ServiceError
from db.store import Store

CVS = PROJECT_FOLDER / "tests" / "fixtures" / "cvs"


def test_without_keys_the_app_says_what_is_missing_and_the_demo_works(real):
    site = real(keys=())
    start = site.get("start")
    assert not start["is_ready"] and start["needs_ads_key"]
    assert start["needs_ai"] == "Google Gemini needs a key."
    assert site.check_cv(status=409)["error"] == "The app needs your keys first."
    demo = site.get("/api/demo/start")
    assert demo["is_ready"] and not demo["needs_ads_key"] and not demo["needs_ai"]
    assert demo["cv"] == "demo_cv.docx" and list(demo["countries"]) == ["EG", "JO"]


@pytest.mark.parametrize("key", ["JSEARCH_API_KEY", "THEIRSTACK_API_KEY"])
def test_one_source_of_ads_is_enough(real, key):
    site = real(keys=("GEMINI_API_KEY", key))
    assert site.get("start")["is_ready"]
    assert len(site.check_cv()["sources"]) == 1


def test_the_page_asks_for_everything_that_is_missing(real):
    answer = real().check_cv(None, job=" ", country="", status=422)
    assert answer["error"] == "Please add: your CV, the job, the country."


@pytest.mark.parametrize(
    ("file", "message"),
    [
        ("scanned.pdf", "scanned image"),
        ("german.pdf", "seems to be in German"),
        ("not_a_cv.pdf", "does not look like a CV"),
    ],
)
def test_a_wrong_file_gets_a_clear_message(real, file, message):
    assert message in real().check_cv(CVS / file, status=422)["error"]


def test_a_very_large_file_is_refused(real, tmp_path):
    large = tmp_path / "large.pdf"
    large.write_bytes(b"%PDF" + b"0" * 10 * 1024 * 1024)
    assert "too large" in real().check_cv(large, status=422)["error"]


def test_the_cv_check_shows_checks_names_and_credits(real):
    cv = real().check_cv()
    failed = [check for check in cv["checks"] if not check["passed"]]
    assert (len(cv["checks"]), len(failed)) == (6, 1)
    assert "Use one date format everywhere" in failed[0]["note"]
    assert cv["titles"][0] == "QA Engineer" and "Software Tester" in cv["titles"]
    assert cv["sources"] == ["JSearch", "TheirStack"] and cv["credits_left"] == 350


def test_a_problem_with_the_credits_is_shown(real, monkeypatch):
    def no_answer():
        raise ServiceError("TheirStack does not answer.")

    site = real()
    monkeypatch.setattr(site.data.app, "credits_left", no_answer)
    cv = site.check_cv()
    assert cv["credits_left"] is None and cv["credits_problem"] == "TheirStack does not answer."


def test_the_text_for_the_ai_has_no_contact_details(real):
    cv = real().check_cv()
    assert "Mariam" in cv["whole_text"] and "@" in cv["whole_text"]
    assert "Mariam" not in cv["ai_text"] and "@" not in cv["ai_text"]


def test_a_search_needs_at_least_one_request_or_credit(real):
    site = real()
    answer = site.start_report(site.check_cv(), max_requests=0, max_credits=0, status=422)
    assert answer["error"] == "Allow at least one request or credit."
    assert site.get("start")["reports"] == []


@pytest.mark.parametrize("limit", [{"max_credits": 321}, {"max_requests": 41}, {"max_credits": -1}])
def test_nobody_can_go_over_the_highest_cost(real, limit):
    site = real()
    site.start_report(site.check_cv(), **limit, status=422)
    assert site.get("start")["reports"] == []


def test_the_choices_of_the_user_go_into_the_report(real, tmp_path):
    site = real()
    cv = site.check_cv()
    removed = ["Software Tester", *cv["related"]]
    site.start_report(cv, mode="fixed", removed=removed, max_requests=10, max_credits=20)
    site.wait()
    order = Store(tmp_path / "data" / "app.db").report(1).request
    assert "Software Tester" not in order["request"]["titles"]
    assert "Software Tester" in order["request"]["removed_titles"]
    assert order["request"]["related_titles"] == []
    assert order["request"]["max_requests"] == 10 and order["request"]["max_credits"] == 20
    assert order["mode"] == "fixed"


def test_saved_ads_are_offered_with_date_and_number_and_are_free(demo):
    cv = demo.check_cv()
    saved = demo.post(f"cv/{cv['id']}/saved-ads")["saved"]
    assert saved["count"] > 50 and saved["date"].endswith("2026")
    number = demo.start_report(cv, mode="saved")["id"]
    demo.wait()
    report = demo.get(f"reports/{number}")
    assert report["is_done"] and report["ads_used"] == 50
    assert not any("cost" in step["result"] for step in report["steps"])


def test_after_a_restart_the_app_asks_for_the_cv_again(demo):
    answer = demo.start_report({"id": "unknown"}, status=404)
    assert answer["error"] == "Please add your CV again."


def test_the_level_never_changes_by_itself(demo):
    """The CV of the demo shows about one year. The app only gives a hint for "Senior"."""
    cv = demo.check_cv(level="senior")
    assert "You chose Senior. The app keeps your choice." in cv["hint"]
    assert cv["level"] == "Senior"
    number = demo.start_report(cv)["id"]
    demo.wait()
    assert demo.get(f"reports/{number}")["level"] == "Senior"
