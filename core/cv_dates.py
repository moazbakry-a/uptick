"""Code: reads the dates of jobs and degrees. Used for the date check and the level hint."""

import re
from datetime import date

from core.text_tools import normalize

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_FULL_MONTHS = (
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december",
)  # fmt: skip
_NOW = r"present|now|current(?:ly)?|today|ongoing|to date"
_MONTH_WORD = "|".join((*reversed(_FULL_MONTHS), "sept", *_MONTHS))
_WORD_DATE = rf"(?:{_MONTH_WORD})\.?,? ?\d{{4}}"
_ONE_DATE = re.compile(
    rf"\b(?:{_WORD_DATE}|\d{{1,2}}[/.]\d{{1,2}}[/.]\d{{4}}|\d{{1,2}}[/.]\d{{4}}|"
    rf"\d{{4}}[/.]\d{{1,2}}|\d{{4}}-(?:0[1-9]|1[0-2])(?!\d)|(?:19|20)\d{{2}}|{_NOW})\b",
    re.IGNORECASE,
)


def find_dates(text: str) -> list[str]:
    """ "Jan 2023 - Present" gives ["Jan 2023", "Present"]."""
    return _ONE_DATE.findall(normalize(text))


def date_formats(one_date: str) -> set[str]:
    """The formats that fit one date, shown as an example. "May 2024" fits two of them."""
    text = one_date.strip().lower()
    if re.fullmatch(_NOW, text):
        return set()  # "Present" fits every format
    if match := re.match(r"[a-z]+", text):
        short, full = match[0] in (*_MONTHS, "sept"), match[0] in _FULL_MONTHS
        return ({"Jan 2024"} if short else set()) | ({"January 2024"} if full else set())
    if re.fullmatch(r"\d{4}", text):
        return {"2024"}
    if re.fullmatch(r"\d{4}[/.-]\d{1,2}", text):
        return {"2024/01"}
    if re.fullmatch(r"\d{1,2}[/.]\d{4}", text):
        return {"01/2024"}
    return {"01/01/2024"}


def months_between(text: str, today: date) -> set[int]:
    """All months of a period as numbers. Sets make it easy to join overlapping jobs."""
    dates = find_dates(text)
    if len(dates) < 2:
        return set()
    start, end = (_month_number(value, today) for value in dates[:2])
    return set(range(start, end))


def _month_number(one_date: str, today: date) -> int:
    text = one_date.lower()
    if re.fullmatch(_NOW, text):
        return today.year * 12 + today.month
    year = int(re.search(r"\d{4}", text)[0])
    if text[:3] in _MONTHS:
        month = _MONTHS.index(text[:3]) + 1
    else:
        # "15/03/2024" and "03/2024": the month is next to the year.
        # No month at all: "2021 - 2023" counts as two years.
        numbers = [int(number) for number in re.findall(r"\b\d{1,2}\b", text)]
        month = next((number for number in reversed(numbers) if 1 <= number <= 12), 1)
    return year * 12 + month
