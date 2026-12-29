"""One job ad in the same shape for every source."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class FoundAd:
    source: str  # "jsearch" or "theirstack"
    source_id: str
    title: str
    company: str
    text: str
    country: str  # two letters, for example "EG"
    city: str = ""
    posted_on: date | None = None  # None means "date unknown"
    closed_on: date | None = None
    link: str = ""
    publisher: str = ""


def web_link(*links: str | None) -> str:
    """The first normal web link. Anything else, such as "javascript:...", is not used."""
    return next((link for link in links if (link or "").startswith(("https://", "http://"))), "")


def parse_date(value: str | None) -> date | None:
    """Reads "2026-12-01" or "2026-12-01T08:00:00.000Z". Anything else is an unknown date."""
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None
