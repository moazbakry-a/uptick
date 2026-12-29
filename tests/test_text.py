"""Small text tools, the quote check, dates, years and skill levels."""

from datetime import date

import pytest

from core.cv_dates import date_formats, find_dates, months_between
from core.prompts import load_prompt
from core.quote_check import quote_is_in_text
from core.skill_level import level_step
from core.text_tools import clean_ad_text, find_phone, hide_contacts, shorten
from core.years import find_years

AD = "We are hiring a “QA Engineer” – 2–4 years.\nMust know Java & SQL (basic)."


@pytest.mark.parametrize(
    "quote",
    [
        'We are hiring a "QA Engineer" - 2-4 years',
        "2 - 4 years.",
        "Must  know\nJava & SQL",
        "“SQL (basic)”",
    ],
)
def test_quote_may_differ_in_spaces_quotation_marks_and_dashes(quote):
    assert quote_is_in_text(quote, AD)


@pytest.mark.parametrize(
    "quote",
    [
        "", " . ", "3-5 years", "Must know JavaScript", "must know java", "2-4 year",
        "We are hiring a Test Engineer",
    ],
)  # fmt: skip
def test_invented_quotes_are_refused(quote):
    assert not quote_is_in_text(quote, AD)


def test_quote_needs_whole_words():
    assert not quote_is_in_text("Java", "We use JavaScript")
    assert quote_is_in_text("C++", "We use C++, Go and C#")


def test_ad_text_without_html_and_markdown():
    text = "<p>You need:</p><ul><li>Jira</li><li>**SQL** &amp; Excel</li></ul>\n\\- 2 years\n---\n"
    assert clean_ad_text(text) == "You need:\nJira\nSQL & Excel\n2 years"
    assert clean_ad_text("less < more\n• C++ \n1. Python") == "less < more\nC++\n1. Python"


@pytest.mark.parametrize(
    ("text", "phone"),
    [
        ("Call +20 100 555 0142 now", "+20 100 555 0142"),
        ("Phone: 01005550142", "01005550142"),
        ("(02) 2555-0142", "(02) 2555-0142"),
        ("2019 - 2021", None),
        ("01.2020 - 03.2022", None),
        ("ISO 9001:2015", None),
    ],
)
def test_phone_numbers_are_not_dates(text, phone):
    assert find_phone(text) == phone


@pytest.mark.parametrize(
    "start",
    [
        "Mariam Samir\nCairo | mariam.samir@example.com",
        "MARIAM SAMIR\nmariam.samir@example.com",
        "Curriculum Vitae\nMariam Samir\nmariamsamir92@example.com",
        "Cairo, Egypt | mariam.samir@example.com\nMariam Samir",
        "Mariam Samir - Junior QA Tester\nmariam.samir@example.com",
        "Mariam El Samir\n+20 100 555 0142",
    ],
)
def test_name_and_contacts_are_hidden(start):
    text = hide_contacts(f"{start}\nlinkedin.com/in/mariam-samir\nJunior QA Tester at Nile Cart")
    assert "samir" not in text.lower()
    assert "mariam" not in text.lower()
    assert "555" not in text
    assert "Junior QA Tester at Nile Cart" in text


def test_a_job_title_in_the_first_line_is_not_lost():
    text = hide_contacts(
        "Software Tester, Cairo\nmona.tester@example.com\nSoftware Tester since 2024"
    )
    assert "Software Tester since 2024" in text


def test_shorten_cuts_between_words():
    assert shorten("Strong knowledge of SQL databases", 22) == "Strong knowledge of…"
    assert shorten("Short", 22) == "Short"


@pytest.mark.parametrize(
    ("text", "dates"),
    [
        ("Jan 2023 - Present", ["Jan 2023", "Present"]),
        ("September 2019 – June 2023", ["September 2019", "June 2023"]),
        ("03/2020 to 11/2021", ["03/2020", "11/2021"]),
        ("2019 - 2021", ["2019", "2021"]),
        ("2024-01 – 2025-06", ["2024-01", "2025-06"]),
        ("Room 1204", []),
    ],
)
def test_find_dates(text, dates):
    assert find_dates(text) == dates


def test_one_date_can_fit_two_formats():
    assert date_formats("May 2024") == {"Jan 2024", "January 2024"}
    assert date_formats("Present") == set()
    assert date_formats("03/2020") != date_formats("Mar 2020")


def test_overlapping_jobs_count_once():
    today = date(2026, 12, 28)
    first = months_between("Jan 2025 - Jan 2026", today)
    second = months_between("Jul 2025 - Present", today)
    assert len(first) == 12
    assert len(first | second) == 23


@pytest.mark.parametrize(
    ("text", "years"),
    [
        ("0-2 years", [0]),
        ("2–7 years of experience", [2]),
        ("at least three (3) years", [3]),
        ("2+ years", [2]),
        ("3.5 years", [3.5]),
        ("1 year to 3 years", [1]),
        ("up to 2 years", [0]),
        ("18 months", [1.5]),
        ("10 years in testing and 2 years with Java", [10, 2]),
        ("mindestens zwei Jahre", [2]),
        ("خبرة من 1 الى 3 سنوات", [1]),
        ("خبرة سنتين", [2]),
        ("24/7 support, ISO 9001, since 2019", []),
    ],
)
def test_find_years(text, years):
    assert find_years(text) == years


@pytest.mark.parametrize(
    ("words", "years", "step"),
    [
        ("Basic", None, 1),
        ("good knowledge", None, 2),
        ("proficient", None, 3),
        ("very good", None, 3),
        ("B2", None, 2),
        ("", 0.5, 1),
        ("", 2, 2),
        ("", 3, 3),
        ("basic", 4, 3),
        ("", None, None),
        ("nice", None, None),
    ],
)
def test_level_words_and_years_give_one_step(words, years, step):
    assert level_step(words, years) == step


def test_a_prompt_needs_all_its_values():
    prompt = load_prompt("cv_skills")
    assert prompt.version >= 1
    with pytest.raises(KeyError):
        prompt.fill(target_job="QA Engineer")
