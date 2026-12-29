"""Creates the invented data of the demo mode: job ads, the answers of the AI and one CV.

Run it from the project folder with:  python -m demo.make_demo
The result is always the same, because the random numbers have a fixed start.
"""

import json
import random
import re
from datetime import datetime
from pathlib import Path

import docx

from demo import sentences as text
from demo.plans import ROADMAP

FOLDER = Path(__file__).parent

# Skill -> percent of the ads that require it, and percent of the ads in which it is a plus.
ENTRY = {
    "Test cases": (76, 0), "Manual testing": (67, 0), "Bug tracking": (62, 0), "SQL": (53, 10),
    "Jira": (52, 7), "API testing": (54, 6), "Agile": (47, 5), "Regression testing": (48, 0),
    "Selenium": (48, 14), "Postman": (29, 9), "Mobile testing": (20, 5), "Git": (16, 14),
    "Java": (17, 10), "Performance testing": (8, 14), "Python": (9, 12), "Playwright": (3, 9),
    "Cypress": (3, 7), "CI/CD": (5, 9), "Linux": (10, 0), "TestRail": (7, 0), "Excel": (10, 0),
    "HTML": (7, 0), "Appium": (5, 0), "Docker": (3, 0),
    "English": (60, 0), "Computer science degree": (64, 0), "ISTQB": (12, 28),
    "Communication": (55, 0), "Attention to detail": (43, 0), "Teamwork": (48, 0),
    "Problem solving": (30, 0),
}  # fmt: skip
HIGHER = {
    "Selenium": (85, 0), "API testing": (78, 0), "Test cases": (70, 0), "SQL": (65, 0),
    "Java": (60, 0), "Git": (65, 0), "CI/CD": (58, 0), "Agile": (60, 0), "Jira": (50, 0),
    "Test strategy": (50, 0), "Performance testing": (40, 0), "Mentoring": (35, 0),
    "Playwright": (30, 0), "Docker": (28, 0), "English": (60, 0),
    "Computer science degree": (60, 0), "Communication": (50, 0),
}  # fmt: skip
ENTRY_GLOBAL = {
    "Test cases": (72, 0), "Manual testing": (55, 0), "API testing": (62, 5), "Selenium": (52, 15),
    "SQL": (50, 8), "Jira": (58, 0), "Agile": (56, 0), "Git": (46, 8), "Bug tracking": (48, 0),
    "Playwright": (30, 14), "Cypress": (24, 8), "Python": (30, 10), "Java": (22, 6),
    "CI/CD": (28, 14), "Postman": (26, 0), "Regression testing": (38, 0),
    "Computer science degree": (44, 0), "ISTQB": (20, 24), "Communication": (60, 0),
    "Teamwork": (45, 0), "Work permit": (42, 0),
}  # fmt: skip

# These skills often stand in the same ad.
PARTNERS = {"Java": "Selenium", "Python": "Selenium", "Git": "Selenium", "Postman": "API testing"}

# Headings for tasks, needs, extras and benefits, and the sign before each item.
LAYOUTS = [
    ("Your tasks", "What you need", "Nice to have", "We offer", "- "),
    ("Responsibilities:", "Requirements:", "Preferred:", "Benefits:", "• "),
    ("What you will do", "Your profile", "Extra points", "Why join us", "* "),
]
_TASK = re.compile(
    r"^(?:Write|Prepare|Do|Take|Use|Track|Report|Daily|Work in|Run|Plan|Help|Automate|Check|Keep|"
    r"Create|Support|\w+ testing (?:of|on|with))\b"
)


class Maker:
    """Writes ads and, for each ad, the facts that the AI would copy from it."""

    def __init__(self):
        self.random = random.Random(7)
        self.ads: list[dict] = []
        self.next_company = dict.fromkeys(text.COMPANIES, 0)

    # --- Groups of ads --------------------------------------------------------------------

    def group(self, country: str, level: str, days: list[int | None], shares: dict) -> list[dict]:
        """One ad for each number of days. The shares are exact and not by chance."""
        return [
            self.ad(country, level, age, skills)
            for age, skills in zip(days, self._spread(shares, len(days)), strict=True)
        ]

    def _spread(self, shares: dict, count: int) -> list[dict[str, bool]]:
        """For each ad: skill -> True (required) or False (a plus)."""
        ads: list[dict[str, bool]] = [{} for _ in range(count)]
        for skill, (required, plus) in shares.items():
            order = self.random.sample(range(count), count)
            order.sort(key=lambda number: PARTNERS.get(skill, skill) not in ads[number])
            needed, extra = round(required * count / 100), round(plus * count / 100)
            for place, number in enumerate(order[: needed + extra]):
                ads[number][skill] = place < needed
        return ads

    # --- One ad ---------------------------------------------------------------------------

    def ad(self, country: str, level: str, days: int | None, skills: dict[str, bool]) -> dict:
        choose = self.random.choice
        company = self._company(country)
        product = choose(text.PRODUCTS)
        title = choose(text.TITLES[level])
        match = choose(text.MATCH).format(product=product)
        years_line, years = choose(list(text.YEARS[level].items()))
        if level == "entry" and self.random.random() < 0.25:
            years_line, years = "", None  # many real ads say nothing about experience
        needs = [
            self._need(choose((text.REQUIRED if required else text.PLUS)[skill]), skill, required)
            for skill, required in skills.items()
        ]
        facts = _facts(match, title, years_line, years, needs)
        about = choose(text.ABOUT).format(company=company, product=product)
        body = self._body([about, match], years_line, needs)
        return self._add(country, title, company, days, body, facts, level)

    def _need(self, line: str, skill: str, required: bool) -> dict:
        sentence, name = line.split(" | ")
        level_words = " ".join(re.findall(r"\[(.+?)\]", sentence))
        return {
            "name": name,
            "type": text.TYPES.get(skill, "tool_or_skill"),
            "required": required,
            "level_words": level_words,
            "quote": re.sub(r"[\[\]]", "", sentence),
            "part": "all",
        }

    def _body(self, start: list[str], years_line: str, needs: list[dict]) -> str:
        """The text of the ad in one of three layouts."""
        tasks_title, needs_title, extras_title, offer_title, sign = self.random.choice(LAYOUTS)
        tasks = [n["quote"] for n in needs if n["required"] and _TASK.match(n["quote"])]
        profile = [n["quote"] for n in needs if n["required"] and not _TASK.match(n["quote"])]
        extras = [n["quote"] for n in needs if not n["required"]]
        offer = self.random.sample(text.BENEFITS, 3)
        sections = [
            (tasks_title, tasks), (needs_title, [years_line, *profile]),
            (extras_title, extras), (offer_title, offer),
        ]  # fmt: skip
        lines = [*start]
        for heading, items in sections:
            if any(items):
                lines += ["", heading, *(f"{sign}{item}" for item in items if item)]
        return "\n".join(lines)

    def _company(self, country: str) -> str:
        names = text.COMPANIES[country]
        self.next_company[country] += 1
        return names[(self.next_company[country] - 1) % len(names)]

    def _add(
        self, country: str, title: str, company: str, days: int | None, body: str, facts: dict,
        level: str, source: str = "",
    ) -> dict:  # fmt: skip
        """Every job has its own code. The stand-in for the AI finds the facts with it."""
        number = 1001 + len(self.ads)
        initials = "".join(word[0] for word in company.split()).upper()
        code = f"{initials}-{number}"
        source = source or ("theirstack" if country == "EG" and number % 3 == 0 else "jsearch")
        seniority = {"entry": "mid_level", "mid": "mid_level", "senior": "senior"}.get(
            level, "staff"
        )
        if re.search(r"junior|trainee|entry", title, re.IGNORECASE):
            seniority = "junior"
        ad = {
            "code": code,
            "source": source,
            "source_id": str(number) if source == "theirstack" else f"demo-{number}",
            "country": country,
            "title": title,
            "company": company,
            "city": self.random.choice(text.CITIES[country]),
            "days": days,
            "closed_days": None,
            "seniority": seniority,
            "text": f"{body}\n\nJob code: {code}",
            "link": f"https://example.com/jobs/{number}",
            "facts": facts,
        }
        self.ads.append(ad)
        return ad

    # --- Special ads ----------------------------------------------------------------------

    def copy(self, ad: dict, days: int | None, company: str = "", first_line: str = "") -> None:
        """The same job again: on another site, later, or from a recruiting company."""
        number = 1001 + len(self.ads)
        source = "jsearch" if ad["source"] == "theirstack" else "theirstack"
        self.ads.append(
            {
                **ad,
                "source": source,
                "source_id": str(number) if source == "theirstack" else f"demo-{number}",
                "company": company or ad["company"],
                "days": days,
                "text": f"{first_line}\n{ad['text']}".strip(),
                "link": f"https://example.com/jobs/{number}",
                "facts": None,  # the AI reads only one copy
            }
        )

    def translated(self, country: str, title: str, days: int, intro: str, years: tuple, bank: dict,
                   skills: list[str]) -> None:  # fmt: skip
        """An ad in Arabic or German. The names of the skills are still English."""
        needs = [self._need(bank[skill], skill, True) for skill in skills]
        years_line, number = years
        body = "\n".join([intro, "", years_line, *(f"- {need['quote']}" for need in needs)])
        facts = _facts(intro, title, years_line, number, needs)
        self._add(country, title, self._company(country), days, body, facts, "entry", "jsearch")

    def other_job(self, country: str, days: int, title: str, duty: str, need: str) -> None:
        facts = _facts(duty, title, "", None, [self._need(f"{need} | {need}", "", True)], "other")
        company = self._company(country)
        body = f"{company} is hiring.\n\nYour tasks\n- {duty}\n\nWhat you need\n- {need}"
        self._add(country, title, company, days, body, facts, "entry", "jsearch")


def _facts(match_quote: str, title: str, years_line: str, years: float | None, needs: list[dict],
           match: str = "target") -> dict:  # fmt: skip
    words = {"junior": "junior", "trainee": "trainee", "mid-level": "mid", "senior": "senior",
             "sr.": "senior", "lead": "lead", "head": "head"}  # fmt: skip
    in_title = [level for word, level in words.items() if word in title.lower().split()]
    part = {
        "name": "all", "level_words": in_title, "level_quote": title if in_title else "",
        "min_years": years, "years_quote": years_line,
    }  # fmt: skip
    return {
        "match": match, "match_quote": match_quote, "parts": [part], "junior_signs": [],
        "senior_signs": [], "requirements": needs,
    }  # fmt: skip


# --- The market ---------------------------------------------------------------------------


def make_ads() -> list[dict]:
    maker = Maker()
    days = maker.random

    def new(count: int) -> list[int | None]:
        return [days.randint(1, 88) for _ in range(count)]

    def older(count: int) -> list[int | None]:
        return [days.randint(95, 175) for _ in range(count)]

    entry = maker.group("EG", "entry", [*new(37), None, None, None, *older(22)], ENTRY)
    maker.group("EG", "mid", new(14), HIGHER)
    maker.group("EG", "senior", new(8), HIGHER)
    maker.group("EG", "expert", new(3), HIGHER)
    maker.group("EG", "entry", [214, 305, 760], ENTRY)  # too old
    for number, job in enumerate(text.OTHER_JOBS):
        maker.other_job("EG", 5 + 9 * number, *job)
    arabic = [
        (["Test cases", "Manual testing", "Bug tracking", "Jira", "English"], 12),
        (["Test cases", "SQL", "Computer science degree", "Teamwork"], 33),
        (["Manual testing", "Bug tracking", "SQL", "Jira", "Computer science degree"], 61),
    ]
    for skills, age in arabic:
        maker.translated(
            "EG", "مهندس اختبار برمجيات", age, "نبحث عن مهندس لاختبار تطبيقاتنا قبل إطلاقها",
            ("خبرة من 1 إلى 3 سنوات في اختبار البرمجيات", 1), text.ARABIC, skills,
        )  # fmt: skip
    _special_ads(maker, entry)

    maker.group("JO", "entry", [*new(7), *older(3)], ENTRY)
    maker.group("JO", "mid", new(3), HIGHER)
    maker.other_job("JO", 20, *text.OTHER_JOBS[0])

    for country, count in (("US", 14), ("GB", 12), ("CA", 10), ("DE", 6)):
        maker.group(country, "entry", new(count), ENTRY_GLOBAL)
        maker.group(country, "senior", new(3), HIGHER)
    german = ["Test cases", "Manual testing", "SQL", "Jira", "API testing", "Selenium", "Git"]
    for number in range(4):
        skills = [skill for skill in german if days.random() < 0.7]
        maker.translated(
            "DE", "Junior Softwaretester (m/w/d)", 10 + 15 * number,
            "Du testest unsere Software vor jedem Release",
            ("1-2 Jahre Berufserfahrung im Softwaretest", 1), text.GERMAN,
            [*skills, "German", "English", "Teamwork"],
        )  # fmt: skip
    return maker.ads


def _special_ads(maker: Maker, entry: list[dict]) -> None:
    """Everything that makes real data difficult."""
    # One job that was posted five times, and some copies on other sites.
    for number, age in enumerate((3, 17, 31, 52)):
        maker.copy(entry[0], age, first_line=["", "New!", "Urgent", "Apply today"][number])
    for number in (4, 9, 14, 20):
        maker.copy(entry[number], 8 + number)
    maker.copy(entry[27], 25, company="Bright Bridge Recruiting")

    # Two related jobs and an ad that says nothing.
    for age, duty in (
        (14, "Help our customers with technical problems"),
        (40, "Answer support tickets"),
    ):
        facts = _facts(duty, "Technical Support Engineer", "", None, [], "related")
        body = f"Join our support team.\n\nYour tasks\n- {duty}"
        maker._add(
            "EG", "Technical Support Engineer", maker._company("EG"), age, body, facts, "entry"
        )
    facts = _facts("QA person", "QA", "", None, [], "other")
    body = "We are hiring now. Send us your CV."
    maker._add("EG", "QA", "Confidential", 6, body, facts, "entry", "jsearch")

    # One ad for two levels.
    junior = {**maker._need(text.REQUIRED["Manual testing"][2], "", True), "part": "junior"}
    senior = {**maker._need(text.REQUIRED["Test strategy"][0], "", True), "part": "senior"}
    both = maker._need(text.REQUIRED["Jira"][0], "", True)
    title, match = "QA Engineers (Junior and Senior)", "You will test our two mobile apps."
    lines = {
        "junior": "Junior: 0-2 years of experience",
        "senior": "Senior: 6+ years of experience",
    }
    facts = _facts(match, title, "", None, [both, junior, senior])
    facts["parts"] = [
        {"name": level, "level_words": [level], "level_quote": line, "min_years": years,
         "years_quote": line}
        for (level, line), years in zip(lines.items(), (0, 6), strict=True)
    ]  # fmt: skip
    body = (
        f"{match}\n\nFor both jobs\n- {both['quote']}\n\n{lines['junior']}\n- {junior['quote']}"
        f"\n\n{lines['senior']}\n- {senior['quote']}"
    )
    maker._add("EG", title, "Two Rivers Apps", 22, body, facts, "entry", "jsearch")

    # Mistakes of the AI: sentences that are not in the ad. The quote check must drop them.
    for number, name, quote in (
        (2, "Docker", "Experience with Docker"),
        (6, "Kubernetes", "Knowledge of Kubernetes"),
        (11, "SQL", "Expert SQL knowledge"),
        (23, "Selenium", "Strong Selenium skills"),
    ):
        wrong = maker._need(f"{quote} | {name}", "", True)
        entry[number]["facts"]["requirements"].append(wrong)


# --- CV and the other answers -------------------------------------------------------------

CV = """* Mariam Samir
Cairo, Egypt | mariam.samir@example.com | +20 100 555 0142
# Summary
Junior software tester with experience in testing web shops and mobile apps.
# Experience
Junior QA Tester, Nile Cart, Jan 2026 - Nov 2026
- Write and run test cases for the web shop and the Android app.
- Do manual testing of new features before every release.
- Report bugs in Jira and check the fixes with the developers.
- Run regression testing every two weeks with the whole team.
Customer Support Agent, Delta Phone, 06/2024 - 12/2025
- Answered 40 customer requests a day by phone and chat.
- Wrote clear reports about technical problems for the network team.
# Education
Bachelor of Commerce, Example University, Sep 2020 - Jun 2024
# Skills
Testing: manual testing, test cases, regression testing, bug reports
Tools: Jira, MS Excel
Methods: Agile
Basic SQL
# Certificates
ISTQB Foundation Level, May 2025
# Languages
Arabic (native), English (B2)"""


ALL_TITLES = [
    "QA Engineer", "Software Tester", "QA Tester", "Test Engineer", "Quality Assurance Engineer",
    "Software Testing Engineer",
]  # fmt: skip


def _search(title: str, pages: int, reason: str) -> tuple[str, dict]:
    return "search_jsearch", {"title": title, "pages": pages, "reason": reason}


def _search_all(window: str, reason: str) -> tuple[str, dict]:
    return "search_theirstack", {"titles": ALL_TITLES, "window": window, "reason": reason}


def _read(reason: str) -> tuple[str, dict]:
    return "read_ads", {"reason": reason}


# The plan of the demo agent. It stops the search as soon as 50 ads match.
AGENT = {
    "steps": [
        _search("QA Engineer", 5, "Most employers in this market use this title."),
        _read("Now I can see how many of these ads really match."),
        _search_all("0-90", "The second source has other ads, and one search covers all names."),
        _search("Software Tester", 3, "Smaller companies often use this name for the same job."),
        _read("I need the new number of matching ads."),
        _search_all("91-180", "Fewer than 50 ads match, so older ads are allowed."),
        _search("Test Engineer", 3, "This name can find ads that the first two searches missed."),
        _read("I need the new number of matching ads."),
        _search("Technical Support Engineer", 1, "A related job is the last option."),
        _read("I check if the related job brought good ads."),
    ],
    "get_counts": {"reason": "The search is finished. Now I study which skills stand together."},
    "finish": {"reason": "These patterns are not visible in a simple list of skills."},
}
INSIGHTS = [
    {
        "text": "Employers who ask for Selenium often ask for Java too, so test automation here "
        "means real programming.",
        "action": "Learn the basics of Java together with Selenium.",
        "skills": ["Selenium", "Java"],
    },
    {
        "text": "Postman stands in the same ads as API testing, so it is the usual tool for it.",
        "action": "Practise API testing with Postman and name the tool in your CV.",
        "skills": ["API testing", "Postman"],
    },
    {
        "text": "Git is asked together with Selenium, because automated tests are shared as code.",
        "action": "Save your first automated tests in Git.",
        "skills": ["Git", "Selenium"],
    },
    # Wrong on purpose, because the agent may not write numbers. Code drops this one.
    {
        "text": "Half of all employers want Jira and SQL.",
        "action": "Learn both.",
        "skills": ["Jira", "SQL"],
    },
]


def _cv_skill(name, quote, proof="", level="", kind="tool_or_skill") -> dict:
    return {
        "name": name, "type": kind, "quote": quote, "level_words": level, "years": None,
        "proof": proof,
    }  # fmt: skip


def make_answers() -> dict:
    testing = "Testing: manual testing, test cases, regression testing, bug reports"
    languages, language = "Arabic (native), English (B2)", "spoken_language"
    return {
        "titles": {
            "is_a_job": True,
            "meaning": "Tests software before it is released and reports the bugs.",
            "same_job": [
                "Software Tester", "QA Tester", "Test Engineer", "Quality Assurance Engineer",
                "Software Testing Engineer",
            ],
            "local_names": ["مهندس اختبار برمجيات"],
            "related_jobs": ["Technical Support Engineer", "Business Analyst"],
            "ad_phrases": [
                "test cases", "software testing", "regression testing", "bug tracking",
                "manual testing", "API testing",
            ],
        },
        "cv_skills": {
            "document": "cv",
            "language": "English",
            "skills": [
                _cv_skill("Manual testing", testing,
                          "Do manual testing of new features before every release."),
                _cv_skill("Test cases", testing,
                          "Write and run test cases for the web shop and the Android app."),
                _cv_skill("Regression testing", testing,
                          "Run regression testing every two weeks with the whole team."),
                _cv_skill("Bug reports", testing,
                          "Report bugs in Jira and check the fixes with the developers."),
                _cv_skill("Jira", "Tools: Jira, MS Excel",
                          "Report bugs in Jira and check the fixes with the developers."),
                _cv_skill("MS Excel", "Tools: Jira, MS Excel"),
                _cv_skill("Agile", "Methods: Agile"),
                _cv_skill("SQL", "Basic SQL", level="Basic"),
                _cv_skill("ISTQB Foundation Level", "ISTQB Foundation Level, May 2025",
                          kind="certificate"),
                _cv_skill("Arabic", languages, level="native", kind=language),
                _cv_skill("English", languages, level="B2", kind=language),
                _cv_skill("Bachelor of Commerce",
                          "Bachelor of Commerce, Example University, Sep 2020 - Jun 2024",
                          kind="education"),
            ],
            "jobs": [
                {"name": "Junior QA Tester", "dates": "Jan 2026 - Nov 2026", "is_target_job": True},
                {"name": "Customer Support Agent", "dates": "06/2024 - 12/2025",
                 "is_target_job": False},
            ],
            "degrees": [{"name": "Bachelor of Commerce", "dates": "Sep 2020 - Jun 2024"}],
        },
        "skill_names": [
            {"skill": "Test cases", "names": ["Test cases", "Writing test cases"]},
            {"skill": "Manual testing", "names": ["Manual testing", "Manual software testing"]},
            {"skill": "Bug tracking", "names": ["Bug tracking", "Defect tracking", "Bug reports"]},
            {"skill": "API testing", "names": ["API testing", "REST API testing"]},
            {"skill": "Regression testing", "names": ["Regression testing", "Regression tests"]},
            {"skill": "Selenium", "names": ["Selenium", "Selenium WebDriver"]},
            {"skill": "Excel", "names": ["Excel", "MS Excel"]},
            {"skill": "ISTQB Foundation Level",
             "names": ["ISTQB Foundation Level", "ISTQB certificate"]},
            {"skill": "Bachelor's degree in Computer Science",
             "names": ["Bachelor's degree in Computer Science", "BSc in Computer Science"]},
        ],
        "agent": AGENT,
        "insights": INSIGHTS,
        "roadmap": ROADMAP,
    }  # fmt: skip


def write_cv(path: Path) -> None:
    """A Word file contains the time, so it is written only if the text has changed."""
    text = [re.sub(r"^(?:\* |# |- )", "", line) for line in CV.splitlines()]
    if path.exists() and [p.text for p in docx.Document(path).paragraphs] == text:
        return
    document = docx.Document()
    document.core_properties.created = document.core_properties.modified = datetime(2026, 12, 1)
    document.core_properties.author = "Invented demo CV"
    styles = {"* ": "Title", "# ": "Heading 1", "- ": "List Bullet"}
    for line in CV.splitlines():
        style = styles.get(line[:2])
        document.add_paragraph(line[2:] if style else line, style=style)
    document.save(path)


def main() -> None:
    ads = make_ads()
    lines = [json.dumps(ad, ensure_ascii=False) for ad in ads]
    (FOLDER / "ads.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    answers = json.dumps(make_answers(), ensure_ascii=False, indent=1)
    (FOLDER / "answers.json").write_text(answers + "\n", encoding="utf-8", newline="\n")
    write_cv(FOLDER / "demo_cv.docx")
    print(f"{len(ads)} ads in {FOLDER}")


if __name__ == "__main__":
    main()
