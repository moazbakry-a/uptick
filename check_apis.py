"""One small real call to each service.

It costs 1 JSearch request, 1 TheirStack credit and 2 calls of the AI service that you chose. If
you run it again within 24 hours, JSearch and TheirStack use the saved answers and cost nothing.
Run it with:  python check_apis.py
"""

import sys

from clients.ai import AiClient
from clients.errors import ServiceError
from clients.jsearch import JSearchClient
from clients.raw_store import RawStore
from clients.theirstack import TheirStackClient
from core.ai_services import ai_client
from core.config import load_settings
from core.model_test import check_models

WHERE_TO_GET_KEYS = {
    "JSearch": ("JSEARCH_API_KEY", "https://www.openwebninja.com/api/jsearch"),
    "TheirStack": ("THEIRSTACK_API_KEY", "https://app.theirstack.com (Settings, API keys)"),
}


def check_jsearch(client: JSearchClient) -> str:
    page = client.search_page("QA Engineer in Egypt", "EG", "en")
    ads = page.ads
    with_link = sum(bool(ad.link) for ad in ads)
    with_date = sum(bool(ad.posted_on) for ad in ads)
    if not ads:
        raise ServiceError("JSearch answered, but it sent no ads.")
    if not with_link:
        raise ServiceError("JSearch sent ads without a link. We need to choose another field.")
    note = "" if page.saved_at is None else " This is the saved answer of the last check."
    return f"{len(ads)} ads, {with_link} with a link, {with_date} with a date.{note}"


def check_theirstack(client: TheirStackClient) -> str:
    before = client.credits_left()
    if before < 1:
        raise ServiceError("There are no TheirStack credits left this month.")
    ads = client.search(
        {
            "job_country_code_or": ["EG"],
            "job_title_or": ["software tester", "QA engineer"],
            "job_seniority_or": ["junior", "mid_level"],
            "posted_at_max_age_days": 90,
            "limit": 1,
            "page": 0,
        }
    ).ads
    if not ads:
        raise ServiceError("TheirStack answered, but it sent no ads.")
    text = ads[0].text.strip()
    if len(text) < 300 or text.endswith(("...", "…")):
        raise ServiceError(
            f"The ad text has only {len(text)} characters and looks cut. "
            "Stop here: the app needs the full text."
        )
    return f"Full ad text ({len(text)} characters). Credits left: {client.credits_left()}."


def check_ai(client: AiClient) -> str:
    result = check_models(client)
    if not result.is_good:
        raise ServiceError(" ".join([result.text, *result.problems]))
    return f"{client.reader_model}, {client.agent_model}: {result.text}"


def main() -> int:
    settings = load_settings()
    raw = RawStore(settings.data_folder / "raw")
    ai = settings.chosen_ai
    checks = {
        "JSearch": settings.jsearch_key
        and (lambda: check_jsearch(JSearchClient(settings.jsearch_key, raw))),
        "TheirStack": settings.theirstack_key
        and (lambda: check_theirstack(TheirStackClient(settings.theirstack_key, raw))),
        ai.service.name: not ai.missing and (lambda: check_ai(ai_client(ai, raw))),
    }
    problems = 0
    for service, check in checks.items():
        if not check and service == ai.service.name:
            print(f"MISSING  {service}: {ai.missing} See .env.example. {ai.service.keys_at}")
            problems += 1
            continue
        if not check:
            name, place = WHERE_TO_GET_KEYS[service]
            print(f"MISSING  {service}: no key. Get one at {place} and put it in .env as {name}.")
            problems += 1
            continue
        try:
            print(f"OK       {service}: {check()}")
        except ServiceError as error:
            print(f"PROBLEM  {service}: {error}")
            problems += 1
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
