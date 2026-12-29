"""Turns the data of the app into simple JSON for the pages. The pages calculate nothing."""

from datetime import date

from app.runs import TEMPORARY, Run
from app.state import CheckedCv, Space
from core.ai_services import AiChoice
from core.compare import ComparedSkill, Status
from core.config import Settings
from core.counting import FEW_ADS, share
from core.markets import country_name
from core.model_test import CALLS
from core.models import KIND_NAMES, Check, Level
from core.pipeline import ReportInfo, SavedAds
from core.report import AdRow, ReportData, compare_reports
from core.roadmap import DEPTH_OF_LEVEL, START_WITH, Choices, Roadmap, choices, why
from core.score import BANDS, Score, ad_scores, band, percent
from core.text_tools import count_of

STATUS = {Status.FOUND: "found", Status.IMPROVE: "improve", Status.NOT_FOUND: "none"}
STOPS = 4  # skills on the way at the end of the home page


def short_date(day: date | None) -> str:
    return f"{day.day} {day:%b %Y}" if day else "Date unknown"


def levels() -> list[dict]:
    return [{"id": level, "name": level.label, "years": level.years} for level in Level]


def info_view(info: ReportInfo, active: Run | None) -> dict:
    """One line in the list of reports."""
    return {
        "id": info.id,
        "job": info.job,
        "level": info.level.label,
        "market": info.market,
        "date": short_date(info.created_at.date()),
        "is_done": info.is_done,
        "is_running": active is not None and active.report_id == info.id,
        "percent": info.percent,
    }


# --- The CV check -------------------------------------------------------------------------


def cv_view(name: str, cv: CheckedCv, space: Space) -> dict:
    names = cv.result.names
    return {
        "id": name,
        "job": names.target_job,
        "meaning": names.meaning,
        "level": cv.level.label,
        "country": country_name(cv.country),
        "hint": cv.result.hint or "",
        "checks": [_check(check) for check in cv.result.cv.checks],
        "titles": names.titles,
        "related": names.related_titles,
        "whole_text": cv.result.document.text,
        "ai_text": cv.result.cv.text,
        "sources": space.app.sources,
        "credits_left": cv.credits_left,
        "credits_problem": cv.credits_problem,
    }


def saved_ads_view(saved: SavedAds | None) -> dict | None:
    if saved is None:
        return None
    return {"count": saved.count, "date": short_date(saved.searched_at.date())}


def _check(check: Check) -> dict:
    return {"name": check.name, "passed": check.passed, "note": check.note}


# --- A report that is not ready -----------------------------------------------------------


def progress_view(info: ReportInfo, space: Space) -> dict:
    run, active = space.runs.last(info.id), space.runs.active
    is_running = run is not None and run.is_active
    messages = list(run.messages) if run else []
    numbers = space.app.numbers(info.id)
    last = messages[-1] if is_running and messages else ""
    if info.is_done or last.startswith(("Joining", "Counting")):
        phase = "match"
    elif TEMPORARY[1] in last or (not is_running and numbers.read):
        phase = "analyze"
    else:
        phase = "collect"
    percent = 100 if info.is_done else 95 if phase == "match" else round(8 + 82 * numbers.share)
    return {
        **info_view(info, active),
        "is_running": is_running,
        "is_stopping": is_running and not run.may_go_on,
        "was_stopped": run is not None and not is_running and not run.may_go_on,
        "phase": phase,
        "percent": percent,
        "messages": messages,
        "error": run.error if run else "",
        "other_is_running": active is not None and not is_running,
        "found": numbers.found,
        "read": numbers.read,
        "approved": numbers.approved,
    }


# --- The report ---------------------------------------------------------------------------


def report_view(report: ReportData, info: ReportInfo, others: list[ReportInfo]) -> dict:
    match, nice = report.match, report.nice_to_have
    required = ad_scores(report.skills, required=True)
    optional = ad_scores(report.skills, required=False)
    groups = [band(result) for result in required.values()]
    # The bars show the most requested skills first.
    skills = sorted(
        report.skills, key=lambda s: (-len(s.market.required), -len(s.market.mentions), s.name)
    )
    tools = [skill for skill in skills if skill.market.type == "tool_or_skill"]
    following = report.next_level
    return {
        "id": info.id,
        "is_done": True,
        "circles": _circles(report, tools),
        "job": report.job,
        "level": report.level.label,
        "market": report.market,
        "is_global": report.is_global,
        "date": short_date(report.created_on),
        "ads_used": report.ads_used,
        "confidence": report.confidence,
        "warning": report.warning,
        "result": report.result,
        "few_ads": FEW_ADS,
        "notes": report.notes,
        "ai": report.ai,
        "dropped": _dropped(report),
        "match": {"percent": match.percent, "ads": match.ads},
        "nice": {"percent": nice.percent, "ads": nice.ads},
        "bands": [
            {"id": name, "range": text, "ads": groups.count(name), "width": _width(name, groups)}
            for name, text, _ in BANDS
        ],
        "learn_first": [
            {
                "name": gain.skill.name,
                "required": gain.skill.market.required_in,
                "now": match.percent,
                "then": None if match.percent is None else percent(match.exact + gain.exact),
                "width_now": float(match.exact * 100),
                "width_more": float(gain.exact * 100),
            }
            for gain in report.learn_first
        ],
        "skills": [_skill(skill) for skill in skills],
        "in_cv": {
            "skills": _in_cv(tools),
            "nice": _in_cv([skill for skill in tools if _is_nice(skill)]),
            "next": _in_cv(following.skills if following else []),
        },
        "insights": [
            {
                "text": i.text,
                "action": i.action,
                "found_in": i.found_in,
                "ads": i.ad_ids,
                "skills": i.skills,
            }
            for i in report.insights
        ],
        "checks": [_check(check) for check in report.checks_to_fix],
        "steps": [step.model_dump() for step in report.steps],
        "next": None
        if following is None or not following.skills
        else {
            "level": following.level.label,
            "years": following.level.years,
            "ads": following.ads,
            "skills": [_skill(skill) for skill in following.skills],
        },
        "ads": [_ad(ad, required, optional) for ad in report.ads],
        "others": [{"id": other.id, "title": _title(other)} for other in others],
        "can_go_global": report.can_go_global,
    }


def _circles(report: ReportData, tools: list[ComparedSkill]) -> dict:
    """The value in each circle of the home page. The keys are the names of the pages."""
    first, following = report.learn_first, report.next_level
    nothing_to_learn = "All found" if tools else "–"
    return {
        "report": _score(report.match),
        "ads": str(report.ads_used),
        "skills": str(len(tools)),
        "nice": _score(report.nice_to_have),
        "insights": str(len(report.insights)),
        "roadmap": first[0].skill.name if first else nothing_to_learn,
        "next": following.level.label if following and following.skills else "–",
    }


def _score(score: Score) -> str:
    return "Not enough ads" if score.percent is None else f"{score.percent}%"


def _is_nice(skill: ComparedSkill) -> bool:
    return len(skill.market.mentions) > len(skill.market.required)


def _in_cv(skills: list[ComparedSkill]) -> list[dict]:
    """How many of these skills are found, to improve and not found."""
    found = [STATUS[skill.status] for skill in skills]
    return [
        {"id": status, "count": found.count(status), "width": _width(status, found)}
        for status in STATUS.values()
    ]


def _title(info: ReportInfo) -> str:
    return f"{info.title}, {short_date(info.created_at.date())}"


def _dropped(report: ReportData) -> str:
    if not report.dropped_facts:
        return ""
    return (
        f"The AI also wrote {count_of(report.dropped_facts, 'fact')} without a real sentence from "
        "the ad. The app did not use them."
    )


def _width(name: str, groups: list[str]) -> float:
    return groups.count(name) * 100 / len(groups) if groups else 0


def _skill(skill: ComparedSkill) -> dict:
    market = skill.market
    required = len(market.required)
    nice = len(market.mentions) - required
    return {
        "name": skill.name,
        "is_tool": market.type == "tool_or_skill",
        "kind": KIND_NAMES[market.type],
        "status": STATUS[skill.status],
        "cv": skill.cv_quote,
        "ad": skill.ad_quote,
        "tip": skill.tip,
        "required": _short_share(required, market.total),
        "nice": _short_share(nice, market.total),
        "mentioned": market.mentioned_in,
        "required_width": required * 100 / market.total,
        "nice_width": nice * 100 / market.total,
        "total": market.total,
        "mentions": [
            {"ad": m.ad_id, "required": m.required, "quote": m.quote} for m in market.mentions
        ],
    }


def _short_share(count: int, total: int) -> str:
    """ "5 of 12" stands in a narrow column."""
    return share(count, total).removesuffix(" ads")


def _ad(ad: AdRow, required: dict, optional: dict) -> dict:
    match, nice = required.get(ad.id), optional.get(ad.id)
    return {
        "id": ad.id,
        "title": ad.title,
        "company": ad.company,
        "place": ", ".join(part for part in (ad.city, country_name(ad.country)) if part),
        "date": short_date(ad.posted_on),
        "closed": ad.closed,
        "level": ad.level,
        "used": ad.used,
        "reason": ad.reason,
        "source": ad.source,
        "links": [link for link in ad.links if link.startswith(("https://", "http://"))],
        "match": None if match is None else percent(match),
        "nice": None if nice is None else percent(nice),
        "band": None if match is None else band(match),
    }


def compare_view(this: ReportData, other: ReportData) -> dict:
    return {
        "this": f"{this.result} {this.basis}",
        "other": f"{other.result} {other.basis}",
        "rows": [
            ["To improve" if cell == Status.IMPROVE else cell for cell in row.values()]
            for row in compare_reports(this, other)
        ],
    }


# --- The roadmap --------------------------------------------------------------------------


def roadmap_view(report: ReportData, info: ReportInfo, roadmap: Roadmap | None) -> dict:
    groups = choices(report)
    names = (
        ("Required, not found", groups.must_have, True),
        ("To improve", groups.improve, False),
        ("Less often asked, not found", groups.preferred, False),
    )
    return {
        "id": info.id,
        "job": report.job,
        "level": report.level.label,
        "start_with": START_WITH,
        "order": [s.name for s in report.skills if s.name in {one.name for one in groups.all}],
        "groups": [
            {
                "title": title,
                "skills": [{"name": s.name, "why": why(s), "ticked": ticked} for s in skills],
            }
            for title, skills, ticked in names
            if skills
        ],
        "roadmap": roadmap and _roadmap(roadmap),
        "stops": _stops(report, groups, roadmap),
    }


def _stops(report: ReportData, groups: Choices, roadmap: Roadmap | None) -> list[dict]:
    """The way on the home page: the saved roadmap, or else the most requested skills."""
    if roadmap:
        return [{"name": item.skill, "why": item.why} for item in roadmap.items[:STOPS]]
    names = {skill.name for skill in groups.all}
    first = [skill for skill in report.skills if skill.name in names][:STOPS]
    return [{"name": skill.name, "why": why(skill)} for skill in first]


def _roadmap(roadmap: Roadmap) -> dict:
    goal = DEPTH_OF_LEVEL[roadmap.level].meaning
    return {
        "goal": f"you {goal[0].lower()}{goal[1:]}",
        "problems": roadmap.problems,
        "known": roadmap.known_texts,
        "items": [
            {
                "skill": item.skill,
                "why": item.why,
                "hints": item.hints,
                "topics": item.topics,
                "skip": item.skip_for_now,
                "is_extra": item.is_extra,
            }
            for item in roadmap.items
        ],
    }


# --- The AI model -------------------------------------------------------------------------


def ai_view(settings: Settings, is_busy: bool) -> dict:
    """A key never goes to the page. The page only knows if there is one."""
    return {
        "chosen": settings.ai_service,
        "is_busy": is_busy,
        "test_calls": CALLS,
        "services": [_service(choice) for choice in settings.ai.values()],
    }


def ai_name(choice: AiChoice) -> str:
    """For sentences like "Your CV text goes to ...\"."""
    return "your AI service" if choice.service.id == "other" else choice.service.name


def _service(choice: AiChoice) -> dict:
    service = choice.service
    return {
        "id": service.id,
        "name": service.name,
        "price": service.price,
        "privacy": service.privacy,
        "keys_at": service.keys_at,
        "has_key": choice.key is not None,
        "address": choice.address if service.id == "other" else "",
        "reader_model": choice.reader_model,
        "agent_model": choice.agent_model,
        "suggestions": [m for m in (service.reader_model, service.agent_model) if m],
    }
