"""Code: which ads count? Every ad gets a reason, and the page "Ads" shows all of them."""

from dataclasses import dataclass, replace
from datetime import date

from core.ad_reader import AdPart, CheckedFacts, Requirement
from core.dedupe import Job
from core.level_rules import level_of_ad, level_of_years, title_levels
from core.models import NEW_DAYS, OLDEST_DAYS, Level, ReportRequest, age_group
from core.text_tools import shorten
from core.titles import title_matches

ENOUGH = 50  # matching ads. With fewer, older ads and then related jobs are allowed.


@dataclass(frozen=True)
class JudgedAd:
    job: Job
    used: bool
    reason: str
    level: str = ""  # "Entry", "Entry and Mid" or "No level"
    requirements: tuple[Requirement, ...] = ()  # only from the part for the level of the user
    group: str = ""  # for ads that fit: "target" or "related", and "new" or "older"
    dropped: int = 0  # facts of the AI without a real sentence in the ad


@dataclass(frozen=True)
class Selection:
    ads: tuple[JudgedAd, ...]
    used_older: bool  # ads that are 91-180 days old were needed
    related_titles: tuple[str, ...]  # related jobs that were needed

    @property
    def used(self) -> list[JudgedAd]:
        return [ad for ad in self.ads if ad.used]


def select_ads(
    jobs: list[Job], facts: dict[int, CheckedFacts], request: ReportRequest, today: date
) -> Selection:
    """New ads first. Older ads and related jobs count only if there are fewer than 50 ads."""
    judged = [_judge(job, facts.get(job.id), request, today) for job in jobs]
    fitting = [ad for ad in judged if ad.group]
    groups = [["target new"], ["target older"], ["related new", "related older"]]
    allowed: set[str] = set()
    for group in groups:
        if sum(ad.group in allowed for ad in fitting) < ENOUGH:
            allowed.update(group)

    result = [_finish(ad, allowed) if ad.group else ad for ad in judged]
    used_groups = {ad.group for ad in result if ad.used}
    related = [ad.job.main.title for ad in result if ad.used and ad.group.startswith("related")]
    names = [
        name for name in request.related_titles if any(title_matches(t, [name]) for t in related)
    ]
    return Selection(
        ads=tuple(result),
        used_older=bool(used_groups & {"target older", "related older"}),
        related_titles=tuple(names),
    )


def keep_newest(selection: Selection, most: int) -> Selection:
    """The global report uses at most 50 ads from each country."""
    unknown = date.min
    newest = sorted(selection.used, key=lambda ad: ad.job.posted_on or unknown, reverse=True)
    too_many = {ad.job.id for ad in newest[most:]}
    reason = f"There are already {most} newer ads from this country."
    ads = [
        replace(ad, used=False, reason=reason) if ad.job.id in too_many else ad
        for ad in selection.ads
    ]
    return replace(selection, ads=tuple(ads))


def _finish(ad: JudgedAd, allowed: set[str]) -> JudgedAd:
    if ad.group in allowed:
        return replace(ad, used=True)
    if ad.group == "target older":
        return replace(ad, reason=f"Older than {NEW_DAYS} days. There are enough newer ads.")
    return replace(ad, reason="Related job. There are enough ads without it.")


def _judge(job: Job, facts: CheckedFacts | None, request: ReportRequest, today: date) -> JudgedAd:
    title, age = job.main.title, age_group(job.age(today))

    def excluded(reason: str, level: str = "") -> JudgedAd:
        return JudgedAd(job, used=False, reason=reason, level=level)

    if age == "too old":
        return excluded(f"Older than {OLDEST_DAYS} days.")
    if title_matches(title, request.removed_titles) and not title_matches(title, request.titles):
        return excluded("You removed this job title.")
    if facts is None:
        return excluded("Not read yet.")
    if not facts.match_is_clear:
        return excluded("The app could not find out which profession this ad is for.")
    quote = f"“{shorten(facts.match_quote, 90)}”"
    if facts.match == "other":
        return excluded(f"Other profession: {quote}")
    if facts.match == "related" and not title_matches(title, request.related_titles):
        return excluded(f"Close to your job, but not the same: {quote}")

    levels, parts, evidence = _fitting_parts(facts, title, request)
    level = _level_name(levels)
    if not parts:
        return excluded(f"{level} level: {evidence}", level)
    names = {part.name for part in parts} | {"all"}
    notes = [f"{level} level" if levels else "No level in the ad"]
    notes += ["date unknown"] if job.posted_on is None else []
    notes += ["related job"] if facts.match == "related" else []
    return JudgedAd(
        job,
        used=False,
        reason=", ".join(notes) + ".",
        level=level,
        requirements=tuple(item for item in facts.requirements if item.part in names),
        group=f"{facts.match} {age}",
        dropped=facts.dropped,
    )


def levels_of_parts(
    facts: CheckedFacts, title: str, request: ReportRequest
) -> list[tuple[AdPart, frozenset[Level]]]:
    """Every part of the ad with its levels. Normally an ad has only one part."""
    one_part = len(facts.parts) == 1
    return [
        (
            part,
            level_of_ad(
                words=part.level_words,
                min_years=part.min_years,
                title=title if one_part else "",
                job_names=(request.target_job, *request.titles),
                junior_signs=bool(facts.junior_signs) and one_part,
                senior_signs=bool(facts.senior_signs) and one_part,
            ),
        )
        for part in facts.parts
    ]


def _fitting_parts(
    facts: CheckedFacts, title: str, request: ReportRequest
) -> tuple[frozenset[Level], list[AdPart], str]:
    """The level, the parts for the user's level (an ad without a level fits), and the evidence."""
    parts = levels_of_parts(facts, title, request)
    fitting = [(part, levels) for part, levels in parts if not levels or request.level in levels]
    all_levels = frozenset(level for _, levels in fitting or parts for level in levels)
    first_part, first_levels = parts[0]
    evidence = _evidence(first_part, first_levels, facts, title, request)
    return all_levels, [part for part, _ in fitting], evidence


def _evidence(
    part: AdPart,
    levels: frozenset[Level],
    facts: CheckedFacts,
    title: str,
    request: ReportRequest,
) -> str:
    """The sentence that decided the level."""
    if part.min_years is not None and level_of_years(part.min_years) in levels:
        quote = part.years_quote
    elif title_levels(title, (request.target_job, *request.titles)) & levels:
        quote = title
    else:
        quote = part.level_quote or next(iter(facts.senior_signs), "")
    return f"“{shorten(quote, 90)}”"


def _level_name(levels: frozenset[Level]) -> str:
    ordered = sorted(levels, key=lambda level: level.number)
    return " and ".join(level.label for level in ordered) or "No level"
