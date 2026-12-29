"""The roadmap. It never teaches a skill that is in the CV."""

import pytest

from core.ask import Ask
from core.models import Level
from core.pipeline import demo_app
from core.roadmap import Depth, choices
from core.roadmap_maker import make_roadmap, only_basics, teaches
from core.skill_names import SkillNames
from db.store import Store
from tests.helpers import TODAY, in_cv, need, order_for, report_with

TOPICS = ["First topic", "Second topic"]


def item(skill, *depends_on, topics=TOPICS, skip=()):
    return {
        "skill": skill,
        "topics": list(topics),
        "skip_for_now": list(skip),
        "depends_on": list(depends_on),
    }


class FakeAi:
    """Gives the prepared roadmaps one by one and repeats the last one."""

    reader_model = agent_model = "fake"

    def __init__(self, *roadmaps, same=()):
        self.roadmaps = list(roadmaps)
        self.same = [{"skill": skill, "names": list(names)} for skill, *names in same]
        self.prompts = []

    def read(self, prompt, answer_type, *, step, strong=False):
        if step == "skill_names":
            return answer_type.model_validate({"groups": self.same})
        assert (step, strong) == ("roadmap", True)
        self.prompts.append(prompt)
        skills = self.roadmaps.pop(0) if len(self.roadmaps) > 1 else self.roadmaps[0]
        return answer_type.model_validate({"skills": skills})


@pytest.fixture
def plan(tmp_path):
    """Makes a roadmap from prepared AI answers. Returns it with the prompts."""

    def make(report, ticked, *answers, same=(), **options):
        gemini = FakeAi(*answers, same=same)
        store = Store(tmp_path / "test.db")
        ask = Ask(gemini, store)
        roadmap = make_roadmap(
            ask, SkillNames(ask, store), report, ticked, "Tests software.", **options
        )
        return roadmap, gemini.prompts

    return make


def names(roadmap):
    return [one.skill for one in roadmap.items]


# --- Known skills -------------------------------------------------------------------------


def test_a_strong_skill_is_used_and_not_taught(plan):
    report = report_with(in_cv("Python", "Proficient in"), Playwright=10)
    good = [item("Playwright", "Python", topics=["Tests in Python", "Locators"])]
    roadmap, prompts = plan(report, ["Playwright"], good)

    assert names(roadmap) == ["Playwright"]
    assert roadmap.items[0].builds_on == ["Python"]
    assert roadmap.items[0].topics == ["Tests in Python", "Locators"]
    assert [(skill.name, skill.level) for skill in roadmap.known] == [("Python", "strong")]
    assert roadmap.problems == []
    assert len(prompts) == 1
    assert "What the person knows already:\n- Python | strong" in prompts[0]


@pytest.mark.parametrize("python", ["Python", "Python basics", "Learn Python", "Basics of python"])
def test_an_item_for_a_known_skill_is_a_mistake(plan, python):
    report = report_with(in_cv("Python", "Proficient in"), Playwright=10)
    bad = [item(python), item("Playwright", python)]
    good = [item("Playwright", "Python")]
    roadmap, prompts = plan(report, ["Playwright"], bad, good)

    assert names(roadmap) == ["Playwright"]
    assert roadmap.problems == []
    assert "- “Python” is in the CV, so it may not be taught." in prompts[1]
    assert f'"skill":"{python}"' in prompts[1]  # the AI sees its last answer


def test_a_second_wrong_answer_is_cleaned_and_gets_a_note(plan):
    report = report_with(in_cv("Python", "Proficient in"), Playwright=10)
    topics = ["Python basics", "Variables, conditions and loops", "Locators"]
    bad = [item("Python"), item("Playwright", "Python", topics=topics)]
    roadmap, prompts = plan(report, ["Playwright"], bad)

    assert len(prompts) == 2  # never a third try
    assert names(roadmap) == ["Playwright"]
    assert roadmap.items[0].topics == ["Locators"]
    assert len(roadmap.problems) == 3


def test_another_name_of_a_known_skill_is_found(plan):
    report = report_with(in_cv("Python", "Proficient in"), Playwright=10)
    bad = [item("Py scripting"), item("Playwright", "Py scripting")]
    roadmap, _ = plan(report, ["Playwright"], bad, same=[("Python", "Py scripting")])

    assert names(roadmap) == ["Playwright"]
    assert roadmap.problems == ["“Python” is in the CV, so it may not be taught."]


def test_python_without_a_level_counts_as_known(plan):
    report = report_with(in_cv("Python"), Playwright=10)
    bad = [item("Python"), item("Playwright", "Python")]
    roadmap, prompts = plan(report, ["Playwright"], bad, [item("Playwright", "Python")])

    assert names(roadmap) == ["Playwright"]
    assert [(skill.name, skill.level) for skill in roadmap.known] == [("Python", "no level")]
    assert "- Python | no level" in prompts[0]


def test_a_skill_that_only_the_text_of_the_cv_shows_is_known(plan):
    """The AI forgot Git, but the second look of the comparison found it."""
    report = report_with(cv_text="Tools: Git, Trello", Git=10, Playwright=10)
    roadmap, _ = plan(report, ["Playwright"], [item("Playwright", "Git")])
    assert [(skill.name, skill.level) for skill in roadmap.known] == [("Git", "no level")]
    assert roadmap.items[0].builds_on == ["Git"]


def test_basic_python_gets_only_the_missing_topics(plan):
    better = [[need("Python", "Strong Python skills", level_words="Strong")]] * 20
    report = report_with(in_cv("Python", "Basic"), ads=better)
    assert [skill.name for skill in choices(report).improve] == ["Python"]

    bad = [item("Python", topics=["Python basics", "Variables and loops", "Decorators"])]
    good = [item("Python", topics=["Decorators", "Tests with pytest"])]
    roadmap, prompts = plan(report, ["Python"], bad, good)

    assert roadmap.items[0].topics == ["Decorators", "Tests with pytest"]
    assert roadmap.items[0].only_missing
    assert roadmap.known == []  # it is in the roadmap, so it is not in "You already know"
    assert "The CV says “Basic Python”, but ads ask for more: “Strong Python skills”" in prompts[0]
    assert "- Remove the topic “Python basics” of “Python”" in prompts[1]
    assert "- Remove the topic “Variables and loops” of “Python”" in prompts[1]


def test_basic_python_is_not_enough_for_playwright(plan):
    report = report_with(in_cv("Python", "Basic"), Playwright=10)
    forgotten = [item("Playwright", "Python")]
    good = [item("Playwright", "Python"), item("Python", topics=["Functions", "Decorators"])]
    roadmap, prompts = plan(report, ["Playwright"], forgotten, good)

    assert "“Playwright” needs “Python”, but the CV shows only its basics." in prompts[1]
    assert names(roadmap) == ["Python", "Playwright"]
    python = roadmap.items[0]
    assert (python.is_extra, python.only_missing) == (True, True)
    assert python.topics == ["Decorators"]


def test_a_cv_without_python_gets_it_first(plan):
    """Nobody ticked Python, but Playwright needs a programming language."""
    report = report_with(Playwright=10, Python=5)
    roadmap, prompts = plan(
        report, ["Playwright"], [item("Playwright", "Python"), item("Python", topics=["Loops"])]
    )
    assert names(roadmap) == ["Python", "Playwright"]
    python, playwright = roadmap.items
    assert (python.is_extra, python.why) == (True, "Needed first for Playwright")
    assert playwright.needed_first == ["Python"]
    assert roadmap.known == []
    assert "What the person knows already:\nnothing" in prompts[0]
    assert "Other skills that the ads mention:\n- Python | 25%" in prompts[0]


# --- Other checks of the answer -----------------------------------------------------------


def problems_of(plan, report, ticked, answer):
    return " ".join(plan(report, ticked, answer)[0].problems)


def test_every_ticked_skill_appears_exactly_once(plan):
    report = report_with(SQL=10, Git=9)
    answer = [item("SQL"), item("sql")]
    roadmap, _ = plan(report, ["SQL", "Git"], answer)
    assert names(roadmap) == ["SQL", "Git"]
    assert roadmap.items[1].topics == []
    assert roadmap.problems == [
        "“sql” is in the roadmap twice.",
        "“Git” is missing.",
        "“Git” has no topics.",
    ]


def test_the_order_follows_the_ads_and_the_dependencies(plan):
    report = report_with(Git=9, SQL=18, Selenium=16, Java=8, Postman=5)
    answer = [item("Git"), item("Postman"), item("Java"), item("Selenium", "Java"), item("SQL")]
    ticked = ["Postman", "Java", "Git", "Selenium", "SQL"]
    roadmap, _ = plan(report, ticked, answer)
    assert names(roadmap) == ["SQL", "Java", "Selenium", "Git", "Postman"]
    assert roadmap.problems == []


def test_a_loop_is_a_mistake(plan):
    report = report_with(A1=10, B1=9, C1=8)
    answer = [item("A1", "B1"), item("B1", "C1"), item("C1", "A1")]
    roadmap, _ = plan(report, ["A1", "B1", "C1"], answer)
    assert roadmap.problems == ["“C1” and “A1” need each other. Remove one of the two."]
    assert names(roadmap) == ["C1", "B1", "A1"]


def test_unknown_unneeded_and_vague_skills_are_mistakes(plan):
    report = report_with(Selenium=10)
    answer = [item("Selenium", "Java", "Programming basics"), item("Docker")]
    problems = problems_of(plan, report, ["Selenium"], answer)
    assert "“Selenium” needs “Java”, but it is not in the CV and not in the roadmap" in problems
    assert "“Programming basics” is not one exact skill" in problems
    assert "Nothing in the roadmap needs “Docker”" in problems

    vague = [item("A programming language"), item("Selenium", "A programming language")]
    roadmap, _ = plan(report, ["Selenium"], vague)
    assert names(roadmap) == ["Selenium"]


@pytest.mark.parametrize(
    "topic",
    ["See https://example.com", "Udemy course for SQL", "Week 1: joins", "Joins, 10 hours",
     "Final project"],
)  # fmt: skip
def test_no_links_projects_and_time_plans(plan, topic):
    roadmap, _ = plan(report_with(SQL=10), ["SQL"], [item("SQL", topics=[topic, "Joins"])])
    assert roadmap.items[0].topics == ["Joins"]
    assert "links, projects and time plans are not allowed" in roadmap.problems[0]


@pytest.mark.parametrize(
    ("text", "names", "expected"),
    [
        ("Python basics", ["Python"], True),
        ("Introduction to Python", ["Python"], True),
        ("Python: variables, loops and functions", ["Python"], True),
        ("Installing Python", ["Python"], True),
        ("MS Excel basics", ["Excel", "ms excel"], True),
        ("Tests in Python", ["Python"], False),
        ("Python for test automation", ["Python"], False),
        ("JavaScript basics", ["Java"], False),
        ("C# basics", ["C"], False),
        ("Variables and loops", ["Python"], False),
        ("Joins", ["SQL"], False),
    ],
)
def test_which_texts_teach_a_skill(text, names, expected):
    assert teaches(text, names) is expected


def test_basics_without_a_name():
    assert only_basics("Variables, data types and loops")
    assert not only_basics("Environments and variables")


# --- What the user can choose -------------------------------------------------------------


def test_three_groups_without_degrees_licences_and_soft_skills():
    strong = [need("SQL", "Strong SQL", level_words="Strong")]
    other = [
        need("Degree", type="education"),
        need("Driving licence", type="licence"),
        need("Teamwork", type="soft_skill"),
        need("ISTQB", type="certificate"),
        need("German", type="spoken_language"),
    ]
    report = report_with(
        in_cv("SQL", "Basic"), in_cv("Jira"), ads=[[*strong, *other]] * 20,
        Jira=10, Selenium=20, Git=10,
    )  # fmt: skip
    groups = choices(report)
    assert [skill.name for skill in groups.must_have] == ["German", "ISTQB", "Selenium"]
    assert [skill.name for skill in groups.improve] == ["SQL"]
    assert [skill.name for skill in groups.preferred] == ["Git"]


@pytest.mark.parametrize(
    ("level", "depth"),
    [(Level.ENTRY, 2), (Level.MID, 3), (Level.SENIOR, 4), (Level.EXPERT, 4)],
)
def test_the_depth_belongs_to_the_level(plan, level, depth):
    roadmap, prompts = plan(report_with(SQL=10, level=level), ["SQL"], [item("SQL")])
    assert roadmap.items[0].depth == Depth(depth)
    assert f"Depth for every skill: {Depth(depth).label}. {Depth(depth).meaning}." in prompts[0]


def test_try_again_asks_the_ai_again(plan):
    report = report_with(SQL=10)
    assert len(plan(report, ["SQL"], [item("SQL")])[1]) == 1
    assert len(plan(report, ["SQL"], [item("SQL")])[1]) == 0  # the saved answer
    assert len(plan(report, ["SQL"], [item("SQL")], fresh=True)[1]) == 1


# --- The whole way with the demo data -----------------------------------------------------


def test_the_roadmap_is_saved_with_the_report(tmp_path):
    app = demo_app(tmp_path, TODAY)
    number = app.start(order_for(app))
    report = app.run(number, lambda message: None)
    assert app.roadmap(number) is None

    ticked = [skill.name for skill in choices(report).must_have]
    assert ticked == ["Selenium", "API testing"]
    roadmap = app.make_roadmap(number, ticked)
    assert names(roadmap) == ["Java", "Selenium", "API testing"]
    assert roadmap.items[0].why == "Needed first for Selenium"
    assert roadmap.problems == []
    assert demo_app(tmp_path, TODAY).roadmap(number) == roadmap


@pytest.mark.parametrize("level", [Level.ENTRY, Level.MID, Level.SENIOR])
def test_the_demo_has_topics_for_every_skill(tmp_path, level):
    app = demo_app(tmp_path, TODAY)
    for country in ("EG", "JO"):
        number = app.start(order_for(app, country=country, level=level))
        report = app.run(number, lambda message: None)
        for skill in choices(report).all:
            roadmap = app.make_roadmap(number, [skill.name])
            assert roadmap.problems == []
