"""Whole reports with the invented ads of the demo mode."""

from datetime import timedelta

import pytest

from core.compare import Status
from core.pipeline import demo_app
from core.quote_check import quote_is_in_text
from tests.helpers import TODAY, make_report


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    return demo_app(tmp_path_factory.mktemp("demo"), TODAY)


@pytest.fixture(scope="module")
def report(app):
    return make_report(app)


@pytest.fixture(scope="module")
def texts(app, report):
    """Ad id -> the whole ad."""
    return {ad.id: f"{ad.title}\n{ad.text}" for ad in app.store.ads_of_country("EG")}


def test_every_must_have_leads_to_its_ads(report, texts):
    rows = {row.id: row for row in report.ads}
    assert len(report.must_haves) >= 5
    for skill in report.must_haves:
        behind = skill.market.required
        assert skill.market.required_in == f"{len(behind) * 100 // report.ads_used}%"
        assert len({mention.ad_id for mention in behind}) == len(behind)
        for mention in behind:
            assert rows[mention.ad_id].used
            assert rows[mention.ad_id].links
            assert quote_is_in_text(mention.quote, texts[mention.ad_id])


def test_needs_improvement_shows_both_sentences(report, texts):
    improve = [skill for skill in report.skills if skill.status is Status.IMPROVE]
    assert [skill.name for skill in improve] == ["SQL"]
    for skill in improve:
        assert quote_is_in_text(skill.cv_quote, "Methods: Agile\nBasic SQL\nCertificates")
        assert quote_is_in_text(skill.ad_quote, texts[skill.ad_id])


def test_the_same_ads_give_the_same_report_three_times(app, report):
    results = [make_report(app, mode="saved") for _ in range(3)]
    assert results[0] == results[1] == results[2]
    assert results[0].skills == report.skills


def test_the_same_report_on_a_new_computer(tmp_path, report):
    assert make_report(demo_app(tmp_path, TODAY)).skills == report.skills


def test_only_ads_of_the_right_level_count(report):
    used = {row.level for row in report.ads if row.used}
    assert used == {"Entry", "No level"}
    excluded = {row.level for row in report.ads if not row.used}
    assert {"Mid", "Senior", "Expert"} <= excluded


def test_every_ad_has_a_reason(report):
    reasons = " ".join(row.reason for row in report.ads)
    assert all(row.reason for row in report.ads)
    for part in (
        "Other profession: “Check the quality of ceramic tiles", "Copy of the same job",
        "Older than 180 days", "Mid level: “", "date unknown", "Related job.",
        "could not find out which profession",
    ):  # fmt: skip
        assert part in reasons


def test_facts_without_a_real_sentence_are_not_in_the_report(report):
    assert report.dropped_facts >= 2
    assert not {"Docker", "Kubernetes"} & {s.name for s in report.of("must-have")}
    assert "Kubernetes" not in {skill.name for skill in report.skills}


def test_older_ads_are_used_and_named(report):
    older = [
        r for r in report.ads if r.used and r.posted_on and r.posted_on < TODAY - timedelta(90)
    ]
    assert older
    assert report.notes == [f"{len(older)} ads are 91-180 days old."]


def test_check_seven_is_part_of_the_report(report):
    assert len(report.checks) == 7
    assert [check.name for check in report.checks_to_fix] == ["Dates", "Words of the ads"]
