"""Exports for Notion: the report as Markdown and the roadmap as a CSV table."""

import csv
import io
import re

from core.compare import ComparedSkill, Status
from core.models import KIND_NAMES
from core.report import AdRow, ReportData
from core.roadmap import Roadmap
from core.score import change
from core.text_tools import long_date


def title_of(report: ReportData) -> str:
    return f"{report.job}, {report.level.label} level, {report.market}"


def file_name(report: ReportData) -> str:
    """ "QA_Engineer_entry_Egypt_2026-12-28"."""
    parts = (report.job, report.level, report.market, report.created_on.isoformat())
    return re.sub(r"[^\w-]+", "_", " ".join(parts))


def status_text(skill: ComparedSkill) -> str:
    """The text of the column "Your CV"."""
    if skill.status is Status.IMPROVE:
        return f"{skill.status}. Your CV: “{skill.cv_quote}”. A job ad: “{skill.ad_quote}”"
    return f"{skill.status}. Tip: {skill.tip.lower()}" if skill.tip else str(skill.status)


def report_markdown(report: ReportData) -> str:
    """The same content as the page on the screen."""
    lines = [
        f"# {title_of(report)}",
        "",
        " ".join([f"{long_date(report.created_on)}.", report.basis, *report.notes]),
        "",
        f"**{report.result}**",
    ]
    if first := report.learn_first:
        skills = [f"{gain.skill.name} {change(report.match, gain)}".strip() for gain in first]
        lines += ["", f"Learn first: {', '.join(skills)}."]
    if report.must_haves:
        lines += ["", "## Must-have skills", ""]
        lines += _table(
            ("Skill", "Required in", "Your CV"),
            [(s.name, s.market.required_in, status_text(s)) for s in report.must_haves],
        )
    if report.preferred_not_found:
        lines += ["", "## Less often asked, not found in your CV", ""]
        lines += _table(
            ("Skill", "Mentioned in"),
            [(s.name, s.market.mentioned_in) for s in report.preferred_not_found],
        )
    if report.other_requirements:
        lines += ["", "## Other requirements", ""]
        lines += _table(
            ("Requirement", "Type", "Mentioned in", "Your CV"),
            [
                (s.name, KIND_NAMES[s.market.type], s.market.mentioned_in, status_text(s))
                for s in report.other_requirements
            ],
        )
    if report.insights:
        lines += ["", "## What the market shows", ""]
        lines += [f"- {i.text} ({i.found_in}) **{i.action}**" for i in report.insights[:2]]
    passed = len(report.checks) - len(report.checks_to_fix)
    lines += ["", "## CV check", "", f"{passed} of {len(report.checks)} checks passed."]
    lines += [f"- **{check.name}:** {check.note}" for check in report.checks_to_fix]
    return "\n".join(lines) + "\n"


def ads_markdown(report: ReportData) -> str:
    """All ads, and for every must-have skill the ads behind the number."""
    by_id = {ad.id: ad for ad in report.ads}
    lines = [f"# Ads for: {title_of(report)}", ""]
    lines += [f"{len(report.ads)} ads were found. {report.ads_used} of them count in the report."]
    lines += ["", "## Ads behind the must-have skills"]
    for skill in report.must_haves:
        lines += ["", f"### {skill.name}: required in {skill.market.required_in}", ""]
        for mention in skill.market.required:
            ad = by_id[mention.ad_id]
            lines.append(f"- {_link(ad)}, {_cell(ad.company)}: “{mention.quote}”")
    for used, heading in ((True, "Used ads"), (False, "Excluded ads")):
        rows = [
            (_link(ad), ad.company, _posted(ad), ad.reason, ad.source)
            for ad in report.ads
            if ad.used is used
        ]
        lines += ["", f"## {heading} ({len(rows)})", ""]
        lines += _table(("Ad", "Company", "Posted", "Reason", "Source"), rows)
    return "\n".join(lines) + "\n"


def roadmap_csv(roadmap: Roadmap) -> str:
    """One line for each skill. The user changes the status in Notion."""
    file = io.StringIO()
    table = csv.writer(file, lineterminator="\n")
    table.writerow(
        ("Order", "Skill", "Target depth", "Topics", "Skip for now", "Needed first", "Status")
    )
    for number, item in enumerate(roadmap.items, start=1):
        texts = (
            item.skill, item.depth.label, "; ".join(item.topics), "; ".join(item.skip_for_now),
            ", ".join(item.needed_first), "Not started",
        )  # fmt: skip
        table.writerow((number, *map(_no_formula, texts)))
    return file.getvalue()


def _no_formula(text: str) -> str:
    """Excel would run a text such as "=HYPERLINK(...)", and skill names come from strangers."""
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


def _table(head: tuple[str, ...], rows: list[tuple[str, ...]]) -> list[str]:
    lines = [f"| {' | '.join(head)} |", f"|{' --- |' * len(head)}"]
    return lines + [f"| {' | '.join(map(_cell, row))} |" for row in rows]


def _cell(text: str) -> str:
    """A "|" or a new line would break the table."""
    return " ".join(text.replace("|", "/").split())


def _link(ad: AdRow) -> str:
    title = _cell(ad.title).replace("[", "(").replace("]", ")")
    return f"[{title}]({ad.links[0]})" if ad.links else title


def _posted(ad: AdRow) -> str:
    return ad.posted_on.isoformat() if ad.posted_on else "date unknown"
