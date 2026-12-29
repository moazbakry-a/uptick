"""Compares the app with labels that a person writes by hand.

1. python -m tests.evaluation.labels make --job "QA Engineer" --country EG
   Creates files in data/evaluation. Fill in the two CSV files before you look at the results.
2. python -m tests.evaluation.labels compare --job "QA Engineer" --country EG --level entry
   Compares your labels with the app and lists every difference.

If a difference shows that the app is right, write "yes" in the last column of differences.csv
and run the second command again. No command here calls an outside service.
"""

import argparse
import csv
import html
import random
import sys
from datetime import date
from io import StringIO
from pathlib import Path

from rapidfuzz import fuzz

from core.ad_filter import levels_of_parts, select_ads
from core.ad_reader import CheckedFacts
from core.config import load_settings
from core.dedupe import Job, join_copies
from core.models import Level, ReportRequest, age_group
from core.prompts import load_prompt
from core.skill_names import different, skill_of
from core.text_tools import name_key
from core.titles import find_role
from db.store import Store

ADS_FOR_LEVELS = 30
ADS_FOR_REQUIREMENTS = 20
TARGET = 0.9

PAGE = """<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>Ads to label</title>
<style>body{{font:16px/1.5 sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem}}
article{{border-top:3px solid #999;padding:1rem 0;white-space:pre-line}}h2{{margin:0}}</style>
<h1>{count} ads to label</h1>{ads}</html>"""


def make_files(jobs: list[Job], folder: Path) -> None:
    """Chooses ads by chance and writes the empty label files. It never shows AI results."""
    chosen = random.Random(7).sample(jobs, min(ADS_FOR_LEVELS, len(jobs)))
    folder.mkdir(parents=True, exist_ok=True)
    articles = [
        f'<article dir="auto"><h2>{number}. {html.escape(job.main.title)}</h2>'
        f"<p>{html.escape(job.company)}</p>{html.escape(job.main.text)}</article>"
        for number, job in enumerate(chosen, 1)
    ]
    page = PAGE.format(count=len(chosen), ads="".join(articles))
    (folder / "ads.html").write_text(page, encoding="utf-8")
    rows = [
        {"number": number, "ad_id": job.id, "title": job.main.title}
        for number, job in enumerate(chosen, 1)
    ]
    write_csv(
        folder / "levels.csv",
        [
            {**row, "right job (yes/no)": "", "level (entry/mid/senior/expert/none)": ""}
            for row in rows
        ],
    )
    write_csv(
        folder / "requirements.csv",
        [{**row, "required": "", "nice to have": ""} for row in rows[:ADS_FOR_REQUIREMENTS]],
    )


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as file:  # Excel needs "-sig"
        writer = csv.DictWriter(file, fieldnames=list(rows[0]) if rows else ["empty"])
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path) -> list[list[str]]:
    """Rows without the header. The order of the columns is always the same.

    Excel can save the file with ";" and in an older encoding. Then only Arabic titles get lost.
    """
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    separator = ";" if ";" in text.split("\n", 1)[0] else ","
    return list(csv.reader(StringIO(text), delimiter=separator))[1:]


def compare_levels(
    rows: list[list[str]],
    jobs: dict[int, Job],
    facts: dict[int, CheckedFacts],
    request: ReportRequest,
) -> tuple[int, int, list[str]]:
    """Returns: correct, all, differences."""
    used = {ad.job.id for ad in select_ads(list(jobs.values()), facts, request, date.today()).used}
    correct, total, differences = 0, 0, []
    for number, ad_id, title, right_job, level, *_ in rows:
        ad_id, wanted, right_job = int(ad_id), _levels(level), right_job.strip().lower()
        if ad_id not in facts:
            continue
        if right_job and (right_job == "yes") != (facts[ad_id].match == "target"):
            differences.append(f"Ad {number} ({title}): you and the app disagree about the job.")
        if right_job == "no" or not level.strip():
            continue
        if wanted is None:
            hint = "Use entry, mid, senior, expert or none."
            differences.append(f"Ad {number} ({title}): “{level}” is not a level. {hint}")
            continue
        found = {
            level.value
            for _, levels in levels_of_parts(facts[ad_id], title, request)
            for level in levels
        }
        total += 1
        correct += found == wanted
        if found != wanted:
            you, app = (" + ".join(sorted(x)) or "none" for x in (wanted, found))
            differences.append(f"Ad {number} ({title}): you say {you}, the app says {app}.")
        if ad_id in used and wanted and request.level.value not in wanted:
            differences.append(f"SERIOUS: ad {number} ({title}) is used, but it is {level}.")
    return correct, total, differences


def _levels(text: str) -> set[str] | None:
    """ "junior/mid" is not a label. "entry/mid" is one, for an ad with two levels."""
    words = {word.strip().lower() for word in text.replace("+", "/").split("/") if word.strip()}
    if words == {"none"}:
        return set()
    return words if words and words <= {level.value for level in Level} else None


def compare_requirements(
    rows: list[list[str]],
    facts: dict[int, CheckedFacts],
    names: dict[str, str],
    app_is_right: set[tuple[str, str]],
) -> tuple[int, int, list[dict]]:
    """Returns: correct, all, differences."""
    correct, total, differences = 0, 0, []

    def add(number: str, name: str, problem: str, **more) -> None:
        differences.append({"number": number, "name": name, "problem": problem, **more})

    for number, ad_id, _, required, nice, *_ in rows:
        if int(ad_id) not in facts or not (required + nice).strip():
            continue
        wanted = dict.fromkeys(_names(required), True) | dict.fromkeys(_names(nice), False)
        open_names = set(wanted)
        for item in facts[int(ad_id)].requirements:
            total += 1
            match = next((name for name in wanted if _same(name, item.name, names)), None)
            open_names.discard(match)
            if (match and wanted[match] == item.required) or (number, item.name) in app_is_right:
                correct += 1
            elif match:
                kind = "required" if item.required else "nice to have"
                add(number, item.name, f"the app says {kind}, you say the opposite")
            else:
                add(number, item.name, "only the app found it")
        for name in sorted(open_names):
            add(number, name, "only you found it")
    return correct, total, differences


def _names(text: str) -> list[str]:
    """The label "none" means that the person found no requirement in this ad."""
    names = [name.strip() for name in text.replace("\n", ";").split(";")]
    return [name for name in names if name and name.lower() != "none"]


def _same(a: str, b: str, names: dict[str, str]) -> bool:
    a, b = name_key(skill_of(a, names)), name_key(skill_of(b, names))
    return a == b or (not different(a, b) and fuzz.token_set_ratio(a, b) >= 90)


def result_text(correct: int, total: int, target: str) -> str:
    if not total:
        return f"{target}: no labels yet."
    share = correct / total
    verdict = "reached" if share >= TARGET else "NOT reached"
    return f"{target}: {correct} of {total} correct ({share:.0%}). Target of 90% {verdict}."


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # titles can contain Arabic letters
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("step", choices=["make", "compare"])
    parser.add_argument("--job", default="QA Engineer")
    parser.add_argument("--country", default="EG")
    parser.add_argument("--level", default="entry", choices=[level.value for level in Level])
    options = parser.parse_args()

    settings = load_settings()
    store, folder = Store(settings.data_folder / "app.db"), settings.data_folder / "evaluation"
    role_id = find_role(store, [options.job])
    jobs = join_copies(store.ads_of_role(role_id, options.country)) if role_id else []
    jobs = [job for job in jobs if age_group(job.age(date.today())) != "too old"]
    if not jobs:
        raise SystemExit("There are no saved ads for this job and country. Make a report first.")

    if options.step == "make":
        if (folder / "levels.csv").exists():
            raise SystemExit(f"{folder} already has label files. Move them away first.")
        make_files(jobs, folder)
        print(f"Read {folder / 'ads.html'} and fill in levels.csv and requirements.csv.")
        return

    request = ReportRequest(
        target_job=options.job, level=options.level, country=options.country, titles=(options.job,)
    )
    model = settings.chosen_ai.reader_model
    saved = store.facts(role_id, load_prompt("ad_facts").version, model)
    facts = {ad_id: CheckedFacts.model_validate_json(text) for ad_id, text in saved.items()}
    by_id = {job.id: job for job in jobs}
    correct, total, differences = compare_levels(
        read_csv(folder / "levels.csv"), by_id, facts, request
    )
    print(result_text(correct, total, "Levels"), *differences, sep="\n  ")

    right = {(row[0], row[1]) for row in read_csv(folder / "differences.csv") if row[3] == "yes"}
    correct, total, rows = compare_requirements(
        read_csv(folder / "requirements.csv"), facts, store.skill_names(), right
    )
    print(result_text(correct, total, "Requirements"))
    for row in rows:
        print(f"  Ad {row['number']}: {row['name']}: {row['problem']}")
        row["app is right (yes)"] = "yes" if (row["number"], row["name"]) in right else ""
    old = [
        {
            "number": n,
            "name": name,
            "problem": "you agreed with the app",
            "app is right (yes)": "yes",
        }
        for n, name in sorted(right)
    ]
    try:
        write_csv(folder / "differences.csv", rows + old)
    except PermissionError:
        raise SystemExit("Please close differences.csv in Excel, and run this again.") from None


if __name__ == "__main__":
    main()
