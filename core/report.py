"""Builds the data of a report. Screens and exports only show it."""

from collections.abc import Iterable
from datetime import date

from pydantic import BaseModel

from core.ad_filter import JudgedAd, Selection
from core.collect import SOURCE_NAMES
from core.compare import ComparedSkill, CvText, Status, compare, words_check
from core.counting import FEW_ADS, MarketSkill, confidence, count_skills
from core.cv_skills import CvSkill
from core.insights import Insight
from core.models import Check, Kind, Level, ReportRequest
from core.score import Gain, Score, learn_first, score
from core.text_tools import count_of, name_key
from db.store import SavedAd

OTHER_KINDS: tuple[Kind, ...] = ("education", "certificate", "licence", "spoken_language")
# A global report can't say which language or permit the user needs in their own country.
NOT_GLOBAL: tuple[Kind, ...] = ("spoken_language", "licence")
TOP = 5
NEXT_LEVEL_SKILLS = 10


class CvForReport(BaseModel):
    """What the report needs from the CV. The text has no name and no contact details."""

    skills: list[CvSkill]
    text: str
    checks: list[Check]


class AdRow(BaseModel):
    """One found ad for the page "Ads", without its text."""

    id: int
    title: str
    company: str
    city: str
    country: str
    posted_on: date | None
    closed: bool
    level: str
    used: bool
    reason: str
    group: str = ""  # for ads that fit: "target" or "related", and "new" or "older"
    source: str
    links: list[str]  # an ad that counts has also the links of its copies


class AnalysisStep(BaseModel):
    """One step of the search, for "How this analysis was made"."""

    what: str
    reason: str
    result: str


class NextLevel(BaseModel):
    """Requirements of the next level. They are never a part of the statistics."""

    level: Level
    ads: int
    skills: list[ComparedSkill]


class ReportData(BaseModel):
    job: str
    level: Level
    market: str
    is_global: bool = False
    created_on: date
    ads_used: int
    dropped_facts: int = 0  # facts of the AI that failed the quote check
    confidence: str
    notes: list[str] = []
    skills: list[ComparedSkill]
    insights: list[Insight] = []
    steps: list[AnalysisStep] = []
    checks: list[Check]
    ads: list[AdRow]
    next_level: NextLevel | None = None
    cv_skills: list[CvSkill]
    ai: str = ""  # the AI service and the models that made this report

    def of(self, group: str, *kinds: Kind) -> list[ComparedSkill]:
        """Skills of one group, for example the must-have skills."""
        kinds = kinds or ("tool_or_skill",)
        return [s for s in self.skills if s.market.group == group and s.market.type in kinds]

    @property
    def must_haves(self) -> list[ComparedSkill]:
        """Not found first, then needs improvement, then found. Each group by share."""
        order = list(Status)
        return sorted(self.of("must-have"), key=lambda skill: order.index(skill.status))

    @property
    def preferred_not_found(self) -> list[ComparedSkill]:
        return [s for s in self.of("preferred") if s.status is Status.NOT_FOUND][:TOP]

    @property
    def other_requirements(self) -> list[ComparedSkill]:
        found = self.of("must-have", *OTHER_KINDS) + self.of("preferred", *OTHER_KINDS)
        return sorted(found, key=lambda skill: -len(skill.market.mentions))[:TOP]

    @property
    def match(self) -> Score:
        """How many of the required skills the CV covers, as the average of all ads."""
        return score(self.skills, required=True)

    @property
    def nice_to_have(self) -> Score:
        """The same for the skills that are only a plus. The two are never mixed."""
        return score(self.skills, required=False)

    @property
    def learn_first(self) -> list[Gain]:
        return learn_first(self.skills)

    @property
    def result(self) -> str:
        """The most important sentences of the report."""
        match, nice = self.match, self.nice_to_have
        if not self.ads_used:
            return "No matching job ads were found, so there is nothing to compare."
        if not match.ads:
            return "These ads name no required skills."
        if match.percent is None:
            return f"Not enough ads for a match score. It needs {FEW_ADS} ads with required skills."
        text = f"Match score: {match.percent}%. This is the average for {match.ads} ads."
        if nice.percent is not None:
            text += f" Nice to have: {nice.percent}%, for {nice.ads} ads."
        return text

    @property
    def can_go_global(self) -> bool:
        """Only if there are fewer than 20 local ads. The search has added older ads before."""
        return self.ads_used < FEW_ADS and not self.is_global

    @property
    def warning(self) -> str:
        if self.ads_used >= FEW_ADS:
            return ""
        return f"Fewer than {FEW_ADS} ads match, so these numbers are not reliable."

    @property
    def basis(self) -> str:
        return f"Based on {count_of(self.ads_used, 'job ad')}. {self.confidence} confidence."

    @property
    def checks_to_fix(self) -> list[Check]:
        return [check for check in self.checks if not check.passed]


def compare_reports(this: ReportData, other: ReportData) -> list[dict[str, str]]:
    """The must-have and preferred skills of two reports, side by side."""
    here, there = ({name_key(skill.name): skill for skill in r.skills} for r in (this, other))
    keys = [
        key for table in (here, there) for key, skill in table.items()
        if skill.market.type == "tool_or_skill" and skill.market.group != "rare"
    ]  # fmt: skip
    return [
        {
            "Skill": (here.get(key) or there[key]).name,
            "This report": _in_market(here.get(key)),
            "CV in this report": str(here[key].status) if key in here else "-",
            "The other report": _in_market(there.get(key)),
            "CV in the other report": str(there[key].status) if key in there else "-",
        }
        for key in dict.fromkeys(keys)
    ]


def _in_market(skill: ComparedSkill | None) -> str:
    """The number, exactly as on the page of that report."""
    if skill is None:
        return "Not in the ads"
    market = skill.market
    number = market.required_in if market.group == "must-have" else market.mentioned_in
    return f"{'Required' if market.group == 'must-have' else 'Mentioned'}, {number}"


def build_report(
    *,
    request: ReportRequest,
    market: str,
    selections: list[Selection],
    names: dict[str, str],
    cv: CvForReport,
    today: date,
    insights: Iterable[Insight] = (),
    steps: Iterable[AnalysisStep] = (),
    sources: Iterable[str] = (),
    next_level_ads: list[JudgedAd] | None = None,
    is_global: bool = False,
    ai: str = "",
) -> ReportData:
    used = [ad for selection in selections for ad in selection.used]
    market_skills = count_skills(used, names)
    if is_global:
        market_skills = [skill for skill in market_skills if skill.type not in NOT_GLOBAL]
    cv_text = CvText(cv.skills, cv.text, names)
    skills = [compare(skill, cv_text) for skill in market_skills]
    judged = [ad for selection in selections for ad in selection.ads]
    return ReportData(
        job=request.target_job,
        level=request.level,
        market=market,
        is_global=is_global,
        created_on=today,
        ads_used=len(used),
        dropped_facts=sum(ad.dropped for ad in used),
        confidence=confidence(len(used)),
        notes=_notes(selections, sorted(set(sources))),
        skills=skills,
        insights=list(insights),
        steps=list(steps),
        checks=[*cv.checks, words_check(skills, cv.text)] if used else cv.checks,
        ads=[row for ad in sorted(judged, key=_newest_first) for row in _rows(ad)],
        next_level=_next_level(request, next_level_ads or [], names, cv_text, market_skills),
        cv_skills=cv.skills,
        ai=ai,
    )


def _notes(selections: list[Selection], sources: list[str]) -> list[str]:
    """Short sentences for the header, only if something is not as usual."""
    used = [ad for selection in selections for ad in selection.used]
    notes = []
    if any(selection.used_older for selection in selections):
        older = sum(ad.group.endswith("older") for ad in used)
        notes.append(f"{older} {'ad is' if older == 1 else 'ads are'} 91-180 days old.")
    related = list(dict.fromkeys(t for selection in selections for t in selection.related_titles))
    if related:
        notes.append(f"Related jobs are included: {', '.join(related)}.")
    if len(sources) == 1:
        notes.append(f"All ads come from {SOURCE_NAMES[sources[0]]}.")
    return notes


def _next_level(
    request: ReportRequest,
    ads: list[JudgedAd],
    names: dict[str, str],
    cv: CvText,
    now: list[MarketSkill],
) -> NextLevel | None:
    """What the next level asks for, and this level does not."""
    if not ads or request.level.next is None:
        return None
    known = {name_key(skill.name) for skill in now if skill.group == "must-have"}
    skills = [
        compare(skill, cv)
        for skill in count_skills(ads, names)
        if skill.type == "tool_or_skill"
        and name_key(skill.name) not in known
        and len(skill.mentions) > 1
    ]
    return NextLevel(level=request.level.next, ads=len(ads), skills=skills[:NEXT_LEVEL_SKILLS])


def _rows(ad: JudgedAd) -> list[AdRow]:
    """The job, and then every copy of it as an excluded ad."""
    job = ad.job
    company = job.company or "Company unknown"
    main = _row(job.main).model_copy(
        update={
            "company": company,
            "posted_on": job.posted_on,
            "closed": all(copy.closed_on for copy in job.all),
            "level": ad.level,
            "used": ad.used,
            "reason": ad.reason,
            "group": ad.group,
            "links": list(dict.fromkeys(copy.link for copy in job.all if copy.link)),
        }
    )
    reason = f"Copy of the same job: “{job.main.title}”, {company}."
    return [main, *(_row(copy, reason) for copy in job.copies)]


def _row(ad: SavedAd, reason: str = "") -> AdRow:
    return AdRow(
        id=ad.id,
        title=ad.title,
        company=ad.company or "Company unknown",
        city=ad.city,
        country=ad.country,
        posted_on=ad.posted_on,
        closed=ad.closed_on is not None,
        level="",
        used=False,
        reason=reason,
        source=SOURCE_NAMES.get(ad.source, ad.source),
        links=[ad.link] if ad.link else [],
    )


def _newest_first(ad: JudgedAd) -> tuple:
    posted_on = ad.job.posted_on
    return (not ad.used, -(posted_on.toordinal() if posted_on else 0), ad.job.id)
