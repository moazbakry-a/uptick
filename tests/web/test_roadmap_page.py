"""The study roadmap."""

from clients.demo import DemoAi
from core.roadmap import START_WITH
from tests.web.site import EGYPT

ROADMAP = f"reports/{EGYPT}/roadmap"


def test_must_haves_are_ticked_and_the_order_shows_the_most_requested(demo):
    page = demo.get(ROADMAP)
    skills = [skill for group in page["groups"] for skill in group["skills"]]
    assert [skill["name"] for skill in skills if skill["ticked"]] == ["API testing", "Selenium"]
    assert page["roadmap"] is None and page["start_with"] == START_WITH == 5
    assert sorted(page["order"]) == sorted(skill["name"] for skill in skills)
    assert page["order"][:2] == ["API testing", "SQL"]


def test_the_way_on_the_home_page_follows_the_saved_roadmap(demo):
    page = demo.get(ROADMAP)
    assert [stop["name"] for stop in page["stops"]] == page["order"][:4], "nothing is saved yet"
    assert page["stops"][0]["why"] == "Required in 50% of the ads"
    demo.post(ROADMAP, {"skills": ["Selenium"]})
    page = demo.get(ROADMAP)
    assert [stop["name"] for stop in page["stops"]] == ["Java", "Selenium"]
    assert [stop["why"] for stop in page["stops"]] == [
        item["why"] for item in page["roadmap"]["items"]
    ]


def test_a_roadmap_needs_at_least_one_skill(demo):
    demo.post(ROADMAP, {"skills": []}, status=422)
    assert demo.get(ROADMAP)["roadmap"] is None


def test_the_roadmap_is_saved_and_can_be_made_again(demo):
    assert demo.client.get(f"/api/demo/{ROADMAP}.pdf").status_code == 404
    demo.post(ROADMAP, {"skills": ["API testing", "Selenium"]})
    made = demo.get(ROADMAP)["roadmap"]
    assert made["items"][0]["skill"] == "API testing" and made["items"][0]["skip"]
    assert made["known"] and not made["problems"]
    assert made["goal"] == "you can do common tasks with some help"
    assert demo.client.get(f"/api/demo/{ROADMAP}.pdf").content.startswith(b"%PDF")
    assert "API testing" in demo.client.get(f"/api/demo/{ROADMAP}.csv").text

    demo.post(ROADMAP, {"skills": ["Git"]})
    assert [item["skill"] for item in demo.get(ROADMAP)["roadmap"]["items"]] == ["Git"]


class TeachingAi(DemoAi):
    """Teaches a skill that the CV already shows, until the test makes it better."""

    is_wrong = True

    def _roadmap(self, prompt):
        items = super()._roadmap(prompt)
        extra = {"skill": "Jira", "topics": ["Jira basics"], "skip_for_now": [], "depends_on": []}
        return [*items, extra] if self.is_wrong else items


def test_mistakes_in_a_roadmap_are_listed_and_the_user_can_try_again(real):
    ai = TeachingAi()
    site = real(ai)
    site.start_report(site.check_cv())
    site.wait()
    made = site.post(ROADMAP, {"skills": ["API testing"]})["roadmap"]
    assert made["problems"]
    assert "Jira" not in [item["skill"] for item in made["items"]]
    ai.is_wrong = False
    assert not site.post(ROADMAP, {"skills": ["API testing"], "fresh": True})["roadmap"]["problems"]
