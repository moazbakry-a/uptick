"""Code checks the insights of the agent and adds the numbers."""

import pytest

from core.ad_filter import JudgedAd
from core.dedupe import Job
from core.insights import Draft, WrongInsight, check_insight, market_table
from tests.helpers import ad, need

NAMES = {"selenium webdriver": "Selenium"}


def judged(number: int, *skills: str, plus: tuple[str, ...] = ()) -> JudgedAd:
    needs = [need(name) for name in skills] + [need(name, required=False) for name in plus]
    return JudgedAd(
        Job(ad(number)), used=True, reason="", requirements=tuple(needs), group="target new"
    )


ADS = [
    judged(1, "Selenium", "Java", "SQL"),
    judged(2, "Selenium WebDriver", "Java"),
    judged(3, "Selenium", plus=("Java",)),
    judged(4, "SQL", "JavaScript"),
    judged(5, "SQL"),
]


def draft(**changes) -> Draft:
    values = {
        "text": "Selenium and Java are asked together.",
        "action": "Learn the basics of Java.",
        "skills": ["Selenium", "Java"],
        "ad_ids": [1, 2, 3],
    }
    return Draft(**{**values, **changes})


def test_code_adds_the_number_of_ads():
    insight = check_insight(draft(), ADS, NAMES)
    assert insight.ad_ids == [1, 2, 3]
    assert insight.found_in == "3 of 5 ads"  # under 20 ads the report shows no percentages


def test_from_twenty_ads_the_number_is_a_percentage():
    many = [judged(number, *(["Selenium", "Java"] if number <= 5 else ["SQL"]))
            for number in range(1, 21)]  # fmt: skip
    assert check_insight(draft(), many, NAMES).found_in == "25% of the ads"


def test_all_ads_with_the_skills_count_and_not_only_the_named_ones():
    more = [*ADS, judged(6, "Java", "Selenium")]
    assert check_insight(draft(ad_ids=[1, 2, 6]), more, NAMES).ad_ids == [1, 2, 3, 6]


def test_another_name_of_a_skill_is_accepted():
    skills = ["selenium webdriver", "java"]
    assert check_insight(draft(skills=skills), ADS, NAMES).skills == ["Java", "Selenium"]


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"text": "60% of the ads ask for Selenium and Java."}, "number"),
        ({"text": "Half of the employers want Selenium and Java."}, "“half”"),
        ({"text": "Most employers want Selenium and Java."}, "“most employers”"),
        ({"action": "Learn Java in two weeks."}, "“two”"),
        ({"ad_ids": [1, 2]}, "at least 3 ads"),
        ({"ad_ids": [1, 2, 4]}, "at least 3 ads"),  # ad 4 has no Selenium
        ({"ad_ids": [1, 2, 99]}, "at least 3 ads"),  # there is no ad 99
        ({"skills": ["Selenium", "Docker"]}, "exactly as they are written"),
        ({"skills": []}, "one to three skills"),
        ({"skills": ["Selenium", "Java", "SQL", "JavaScript"]}, "one to three skills"),
        ({"text": "SQL is the best start for Selenium."}, "also about SQL"),
        ({"text": "You lack Selenium and Java."}, "not about the user"),
        ({"action": "Your CV misses Java."}, "not about the user"),
        ({"action": "Java is not in your CV."}, "not about the user"),
    ],
)
def test_a_wrong_insight_is_refused(changes, problem):
    with pytest.raises(WrongInsight, match=problem):
        check_insight(draft(**changes), ADS, NAMES)


@pytest.mark.parametrize(
    "action",
    [
        "Learn Java first, because it is the most useful partner of Selenium.",
        "Test third-party services with Java.",
        "Double-check your Java basics and name Java in your CV.",
    ],
)
def test_words_that_only_look_like_numbers_are_fine(action):
    assert check_insight(draft(action=action), ADS, NAMES).action == action


def test_a_number_inside_a_skill_name_is_fine():
    ads = [judged(number, "Web3", "Selenium") for number in range(1, 4)]
    text = "Web3 stands together with Selenium."
    insight = check_insight(draft(text=text, skills=["Web3", "Selenium"]), ads, {})
    assert insight.text == text


def test_the_table_for_the_agent():
    table = market_table(ADS, NAMES)
    assert "- Selenium: required in 3 ads, a plus in 0" in table
    assert "- Java and Selenium: 3 ads" in table
    assert "#3 | new | Company 3 | Selenium, +Java" in table
    assert "JavaScript: required" not in table  # it is in only one ad
