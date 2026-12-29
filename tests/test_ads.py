"""Facts from ads, level rules, the choice of ads and skill names."""

import json
from datetime import timedelta
from pathlib import Path

import pytest

from clients.errors import BadAnswer
from core.ad_filter import ENOUGH, select_ads
from core.ad_reader import AdReader, CheckedFacts, check_ad
from core.collect import JSEARCH
from core.dedupe import join_copies
from core.level_rules import is_about_others, level_of_ad
from core.models import Level, ReportRequest
from core.skill_names import NamesAnswer, SkillNames, different, merge, skill_of
from core.text_tools import clean_ad_text
from db.store import Store
from tests.helpers import TODAY, FakeAi, ad, facts, need, part

ANSWERS = Path(__file__).parent / "fixtures" / "answers"

REQUEST = ReportRequest(
    target_job="QA Engineer",
    meaning="Tests software.",
    level=Level.ENTRY,
    country="EG",
    titles=("QA Engineer", "Software Tester"),
    removed_titles=("Quality Controller",),
    related_titles=("Test Analyst",),
)


def load(name: str):
    return json.loads((ANSWERS / name).read_text(encoding="utf-8"))


# --- Level rules --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "years", "level"),
    [
        ("Associate QA Automation Tester", 0, "entry"),
        ("Software QA & Testing Engineers", 2, "entry"),
        ("Manual Software Testing", 3, "mid"),
        ("Senior Application Support Engineer", 3, "senior"),
        ("Middle Automation QA Engineer", 2, "mid"),
    ],
)
def test_level_of_typical_ads(title, years, level):
    assert level_of_ad(words=[], min_years=years, title=title) == {Level(level)}


def test_real_ad_with_junior_and_senior_signs_has_no_level():
    text = "You work under supervision. Guides junior team members."
    checked = check_ad(
        facts(
            match_quote="Test engineer",
            parts=[part(words=["junior"], quote="Guides junior team members")],
            junior_signs=["work under supervision"],
            senior_signs=["Guides junior team members"],
        ),
        ad(title="Test engineer", text=text),
    )
    assert checked.parts[0].level_words == []  # "junior" describes the colleagues
    assert level_of_ad(words=[], min_years=None, junior_signs=True, senior_signs=True) == set()


@pytest.mark.parametrize(
    ("words", "years", "levels"),
    [
        ([], 2.9, {"entry"}),
        ([], 3.5, {"mid"}),
        ([], 6, {"senior"}),
        ([], 10, {"expert"}),
        (["intern"], None, {"entry"}),
        (["intermediate"], None, {"mid"}),
        (["principal"], None, {"expert"}),
        (["junior"], 7, {"senior"}),  # the higher level wins
        (["lead"], 1, {"expert"}),
        (["junior", "mid"], 1, {"entry", "mid"}),  # the ad names two levels
        (["junior", "mid"], 4, {"mid"}),
        ([], None, set()),
    ],
)
def test_years_and_words(words, years, levels):
    assert {level.value for level in level_of_ad(words=words, min_years=years)} == levels


def test_senior_duties_count_only_without_years_words_and_junior_signs():
    assert level_of_ad(words=[], min_years=None, senior_signs=True) == {Level.SENIOR}
    assert level_of_ad(words=[], min_years=1, senior_signs=True) == {Level.ENTRY}


def test_the_title_is_stronger_than_the_text():
    levels = level_of_ad(words=["senior"], min_years=None, title="Junior Tester")
    assert levels == {Level.ENTRY}


def test_a_word_of_the_job_name_is_not_a_level():
    levels = level_of_ad(words=[], min_years=2, title="Head Chef", job_names=("Head Chef",))
    assert levels == {Level.ENTRY}


@pytest.mark.parametrize(
    ("word", "quote", "others"),
    [
        ("junior", "Mentor and train junior testers", True),
        ("senior", "You report to the Senior QA Manager", True),
        ("junior", "Work with us as a junior tester", False),
        ("senior", "We need a senior tester", False),
    ],
)
def test_words_about_other_people(word, quote, others):
    assert is_about_others(word, quote) is others


# --- Quote check of the facts -------------------------------------------------------------


def test_facts_without_a_real_quote_are_dropped():
    checked = check_ad(
        facts(
            parts=[part(words=["senior"], quote="senior expert", years=5, years_quote="5 years")],
            senior_signs=["lead the team"],
            requirements=[need("Jira"), need("Selenium", "must know Selenium"), need(" ", "Jira")],
        ),
        ad(text="Test our app with Jira."),
    )
    assert [item.name for item in checked.requirements] == ["Jira"]
    assert checked.parts == [part(quote="senior expert", years_quote="5 years")]
    assert checked.senior_signs == []
    assert checked.dropped == 5


@pytest.mark.parametrize(
    ("years", "quote", "result"),
    [
        (3, "1-3 years", 1),
        (1, "1-3 years", 1),
        (5, "2+ years", 2),
        (10, "10 years in testing and 2 years with Java", 10),
        (0, "No experience needed", 0),
        (2, "No experience needed", None),
        (25, "For 25 years we build software", None),
    ],
)
def test_code_reads_the_years_again(years, quote, result):
    checked = check_ad(facts(parts=[part(years=years, years_quote=quote)]), ad(text=quote))
    assert checked.parts[0].min_years == result


def test_level_words_must_be_in_the_quote_of_the_skill():
    checked = check_ad(
        facts(
            requirements=[
                need("SQL", "strong SQL", level_words="strong"),
                need("Java", "Java and SQL", level_words="strong"),
            ]
        ),
        ad(text="You need strong SQL. Java and SQL are important."),
    )
    assert [item.level_words for item in checked.requirements] == ["strong", ""]


def test_the_title_can_be_a_quote():
    assert check_ad(facts(match_quote="Software Tester"), ad(text="Nice job")).match_is_clear
    assert not check_ad(facts(match_quote="Baker"), ad(text="Nice job")).match_is_clear


# --- Reading ads --------------------------------------------------------------------------


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "app.db")


@pytest.fixture
def ads(store):
    """All sample ads from both sources."""
    role = store.add_role("QA Engineer", "Tests software")
    pages = [load("jsearch_page1.json"), load("jsearch_page2.json")]
    found = [job for page in pages for job in page["data"]["jobs"]]
    rows = [
        {
            "source": JSEARCH, "source_id": job["job_id"], "country": job["job_country"],
            "title": job["job_title"], "company": job["employer_name"],
            "text": clean_ad_text(job["job_description"]), "city": "", "closed_on": None,
            "posted_on": (job["job_posted_at_datetime_utc"] or "")[:10] or None,
            "link": job["job_apply_link"], "publisher": "",
        }
        for job in found
    ]  # fmt: skip
    rows += [
        {
            "source": "theirstack", "source_id": str(job["id"]), "country": "EG",
            "title": job["job_title"], "company": job["company"],
            "text": clean_ad_text(job["description"]), "city": "", "closed_on": None,
            "posted_on": job["date_posted"], "link": job["url"], "publisher": "",
        }
        for job in load("theirstack.json")["data"]
    ]  # fmt: skip
    store.save_search(
        role_id=role, report_id=None, source=JSEARCH, country="EG", level="entry", query="",
        cost=0, ads=rows,
    )  # fmt: skip
    return store.ads_of_role(role, "EG")


@pytest.fixture
def gemini():
    return FakeAi(load("ad_facts.json"))


@pytest.fixture
def reader(gemini, store, ads):
    return AdReader(gemini, store, 1, REQUEST)


def test_five_ads_per_call_and_no_ad_twice(reader, gemini, ads):
    jobs = [job.main for job in join_copies(ads)]
    assert len(jobs) == 9
    steps = []
    assert reader.read_new(jobs, lambda done, total: steps.append((done, total))) == 9
    assert gemini.calls == [5, 4]
    assert steps == [(0, 9), (5, 9), (9, 9)]
    assert reader.read_new(jobs) == 0
    assert gemini.calls == [5, 4]


def test_an_ad_that_is_missing_in_the_answer_is_read_alone(reader, gemini, ads):
    gemini.forget = {"Sun Bank is looking for a software test engineer"}
    reader.read_new([job.main for job in join_copies(ads)])
    assert sorted(gemini.calls) == [1, 4, 5]
    assert len(reader.facts()) == 9


def test_a_broken_answer_is_read_one_by_one(reader, gemini, ads):
    read = gemini.read

    def fails_with_several_ads(prompt, answer_type, **options):
        if prompt.count("</ad>") > 2:  # one more is in the instructions
            raise BadAnswer("broken")
        return read(prompt, answer_type, **options)

    gemini.read = fails_with_several_ads
    reader.read_new(ads[4:8])
    assert gemini.calls == [1, 1, 1, 1]
    assert len(reader.facts()) == 4


def test_an_ad_that_nobody_can_read_is_not_tried_forever(reader, gemini, ads):
    def always_broken(*args, **options):
        gemini.calls.append(1)
        raise BadAnswer("broken")

    gemini.read = always_broken
    two = [ads[4], ads[6]]
    reader.read_new(two)
    reader.read_new(two)
    assert len(gemini.calls) == 3  # once together and once each alone
    for judged in select_ads(join_copies(two), reader.facts(), REQUEST, TODAY).ads:
        assert "could not find out which profession" in judged.reason


def test_a_question_reads_an_ad_again(reader, gemini, ads):
    reader.read_new(ads[4:5])
    postman = "You need 1-3 years of experience, Postman and SQL."
    gemini.answers[postman]["requirements"].pop()
    assert len(reader.read_again(ads[4], "Is API testing\nreally required?").requirements) == 2


def test_very_long_ads_get_their_own_call(gemini, store, ads):
    long_ads = [ad(n, text="Blue Falcon Games makes mobile games " * 800) for n in range(1, 4)]
    reader = AdReader(gemini, store, 1, REQUEST)
    reader.read_new(long_ads)
    assert gemini.calls == [1, 1, 1]


# --- Which ads count ----------------------------------------------------------------------


def test_every_sample_ad_gets_the_right_reason(reader, ads):
    jobs = join_copies(ads)
    reader.read_new([job.main for job in jobs])
    result = select_ads(jobs, reader.facts(), REQUEST, TODAY)
    reasons = {judged.job.main.source_id: (judged.used, judged.reason) for judged in result.ads}
    assert reasons == {
        "js-4": (True, "Entry level."),
        "js-5": (True, "Entry level, date unknown."),
        "js-6": (False, "Senior level: “You need 6 years of experience”"),
        "js-7": (
            False,
            "Other profession: “You check the quality of ceramic tiles in our factory”",
        ),
        "js-8": (False, "Older than 180 days."),
        "js-10": (True, "Entry level."),
        "js-11": (True, "Entry level, date unknown."),
        "9002": (True, "Entry level."),
        "9003": (False, "Mid level: “3-5 years of experience”"),
    }
    assert result.used_older
    assert result.related_titles == ()


def many(count, start=1, **changes):
    """Ads that differ enough to be different jobs, with facts that fit."""
    group = [ad(n, text=f"Test our app {n}", **changes) for n in range(start, start + count)]
    return join_copies(group)


def fitting(jobs, **changes):
    return {job.id: check_ad(facts(**changes), job.main) for job in jobs}


def test_older_ads_count_only_below_fifty():
    old = TODAY - timedelta(days=120)
    new_jobs, old_jobs = many(ENOUGH), many(5, start=500, posted_on=old)
    all_facts = fitting(new_jobs) | fitting(old_jobs)
    enough = select_ads(new_jobs + old_jobs, all_facts, REQUEST, TODAY)
    assert (len(enough.used), enough.used_older) == (50, False)
    assert enough.ads[-1].reason == "Older than 90 days. There are enough newer ads."
    fewer = select_ads(new_jobs[1:] + old_jobs, all_facts, REQUEST, TODAY)
    assert (len(fewer.used), fewer.used_older) == (54, True)


def test_related_jobs_come_last_and_must_be_confirmed_by_the_user():
    old = TODAY - timedelta(days=120)
    jobs = many(40) + many(9, start=100, posted_on=old)
    related = many(3, start=200, title="Test Analyst") + many(
        2, start=300, title="Business Analyst"
    )
    all_facts = fitting(jobs) | fitting(related, match="related")
    result = select_ads(jobs + related, all_facts, REQUEST, TODAY)
    assert len(result.used) == 52
    assert result.related_titles == ("Test Analyst",)
    assert "Close to your job, but not the same" in result.ads[-1].reason

    with_fifty = jobs + many(1, start=400)
    all_facts |= fitting(with_fifty)
    result = select_ads(with_fifty + related, all_facts, REQUEST, TODAY)
    assert len(result.used) == 50
    assert result.related_titles == ()


def test_a_removed_title_never_counts():
    jobs = many(1, title="Quality Controller") + many(1, start=2, title="QA Engineer")
    result = select_ads(jobs, fitting(jobs), REQUEST, TODAY)
    assert [judged.used for judged in result.ads] == [False, True]
    assert result.ads[0].reason == "You removed this job title."


def test_only_senior_ads_give_no_entry_report():
    jobs = many(60, title="Senior QA Engineer")
    assert select_ads(jobs, fitting(jobs), REQUEST, TODAY).used == []


def test_an_ad_for_two_levels_gives_only_its_own_part():
    text = "Test our app. Junior: 1 year, Jira. Senior: 6 years, Java. All: English."
    two_levels = facts(
        parts=[
            part("junior", ["junior"], "Junior", 1, "1 year"),
            part("senior", ["senior"], "Senior", 6, "6 years"),
        ],
        requirements=[
            need("Jira", part="junior"),
            need("Java", part="senior"),
            need("English", part="all"),
        ],
    )
    (job,) = join_copies([ad(text=text, title="Junior and Senior Tester")])
    all_facts = {job.id: check_ad(two_levels, job.main)}
    for level, skills in ((Level.ENTRY, ["Jira", "English"]), (Level.SENIOR, ["Java", "English"])):
        request = REQUEST.model_copy(update={"level": level})
        (judged,) = select_ads([job], all_facts, request, TODAY).ads
        assert judged.used
        assert [item.name for item in judged.requirements] == skills
    request = REQUEST.model_copy(update={"level": Level.MID})
    (judged,) = select_ads([job], all_facts, request, TODAY).ads
    assert not judged.used


def test_an_ad_without_facts_is_not_used():
    (judged,) = select_ads(many(1), {}, REQUEST, TODAY).ads
    assert (judged.used, judged.reason) == (False, "Not read yet.")


def test_facts_survive_saving():
    checked = check_ad(facts(requirements=[need("Jira")]), ad(text="Test our app, Jira"))
    assert CheckedFacts.model_validate_json(checked.model_dump_json()) == checked


# --- Skill names --------------------------------------------------------------------------


def group(skill, *names):
    return {"skill": skill, "names": list(names)}


def merged(names, *groups, known=()):
    new = {name.lower(): name for name in names}
    return merge(new, NamesAnswer.model_validate({"groups": list(groups)}), set(known))


def test_excel_is_one_skill_and_mysql_is_not_sql():
    table = merged(
        ["Excel", "MS Excel", "Microsoft Excel", "SQL", "MySQL"],
        group("Excel", "Excel", "MS Excel", "Microsoft Excel"),
        group("SQL", "SQL", "MySQL"),  # a mistake of the AI
    )
    assert {skill_of(name, table) for name in ("Excel", "ms excel", "Microsoft  Excel")} == {
        "Excel"
    }
    assert skill_of("SQL", table) == "SQL"
    assert skill_of("MySQL", table) == "MySQL"


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Java", "JavaScript"), ("C", "C++"), ("C++", "C#"), ("SQL", "Microsoft SQL Server"),
        ("Git", "GitHub"), ("Manual testing", "Test automation"), ("Excel 2019", "Power BI"),
    ],
)  # fmt: skip
def test_look_alikes_never_merge(a, b):
    assert different(a, b)
    table = merged([a, b], group(a, a, b))
    assert skill_of(a, table) != skill_of(b, table)


def test_different_spellings_of_one_name_are_not_different_skills():
    assert not different("MS Excel", "Excel")
    assert not different("Python", "Python 3")


def test_a_group_can_leave_out_its_own_name():
    table = merged(["excel", "MS Excel"], group("Excel", "MS Excel"))
    assert skill_of("excel", table) == skill_of("MS Excel", table)


def test_a_known_name_stays_the_same():
    table = merged(["ms excel", "EXCEL"], group("Microsoft Excel", "ms excel"), known=["Excel"])
    assert skill_of("EXCEL", table) == "Excel"
    table = merged(["ms excel"], group("excel", "ms excel"), known=["Excel"])
    assert skill_of("ms excel", table) == "Excel"


def test_invented_and_repeated_names_are_ignored():
    table = merged(["Jira", "Atlassian Jira"], group("Jira", "Jira", "Atlassian Jira", "Trello"),
                   group("Confluence", "Atlassian Jira"))  # fmt: skip
    assert table == {"jira": "Jira", "atlassian jira": "Jira"}


def test_names_are_asked_only_once(store):
    asked = []

    def ask(prompt, answer_type, **values):
        asked.append(values)
        return answer_type(groups=[{"skill": "Excel", "names": ["MS Excel"]}])

    names = SkillNames(ask, store)
    names.learn(["JIRA", "Jira", "Jira", "MS Excel", "Excel"])
    assert names.table() == {"jira": "Jira", "ms excel": "Excel", "excel": "Excel"}
    names.learn(["Jira", "Excel"])
    assert len(asked) == 1
    names.learn(["Excel", "Postman"])
    assert asked[1] == {"known": "Excel", "names": "Postman"}
