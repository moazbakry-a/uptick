"""Small text helpers: cleaning ads, comparing texts and hiding contact details."""

import html
import re
import unicodedata
from datetime import date

_INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")
_SAME_SIGNS = str.maketrans(
    {**dict.fromkeys("‐‑‒–—―−", "-"), **dict.fromkeys("“”„«»″", '"'), **dict.fromkeys("‘’‚′`", "'")}
)

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
LINK = re.compile(r"(?:https?://|www\.)\S+|\b(?:linkedin|github)\.com/\S+", re.IGNORECASE)
_LONG_NUMBER = re.compile(r"(?<![\w/])\+?\(?\d[\d \u00a0().-]{7,}\d(?!\w)")
_YEAR = re.compile(r"(?:19|20)\d\d")
_FILE_TITLES = {"cv", "resume", "résumé", "curriculum vitae"}


def normalize(text: str) -> str:
    """The same spaces, quotation marks and dashes everywhere, so two texts can be compared."""
    text = _INVISIBLE.sub("", unicodedata.normalize("NFKC", text)).translate(_SAME_SIGNS)
    text = " ".join(text.split())
    return re.sub(r" ?- ?", "-", text)


def name_key(name: str) -> str:
    """One spelling for comparing names: "QA  Engineer " and "qa engineer" are the same."""
    return normalize(name).casefold().strip(" .,;:")


def clean_ad_text(text: str) -> str:
    """Removes HTML, Markdown signs and bullets, and keeps one line for each item.

    The AI reads this clean text, and the quote check searches in the same clean text.
    """
    text = _INVISIBLE.sub("", html.unescape(text))
    text = re.sub(r"<(?:br|/p|/div|/li|/h\d|/tr)[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</?[a-zA-Z!][^>]{0,300}>", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # [words](link) -> words
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!&])", r"\1", text)  # \- -> -
    text = re.sub(r"\*\*|__|`", "", text)
    lines = []
    for line in text.splitlines():
        line = " ".join(line.split())
        line = re.sub(r"^(?:[-=_*]{3,}$|#{1,6} |[•·▪●○◦‣⁃*+-] ?)", "", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def find_phone(text: str) -> str | None:
    """The first phone number. "2019 - 2021" and "01.2020 - 03.2022" are dates, not phones."""
    for match in _LONG_NUMBER.finditer(text):
        digits = re.sub(r"\D", "", match[0])
        looks_like_phone = match[0][0] in "+(0" or len(digits) >= 10
        if looks_like_phone and 9 <= len(digits) <= 15 and len(_YEAR.findall(match[0])) < 2:
            return match[0]
    return None


def hide_contacts(text: str) -> str:
    """Replaces the name, email, phone and links before the CV goes to the AI.

    Google uses the content of the free tier to improve its products.
    """
    email = EMAIL.search(text)
    text = LINK.sub("[link]", EMAIL.sub("[email]", text))
    while phone := find_phone(text):
        text = text.replace(phone, "[phone]")
    if name := _find_name(text, email[0].split("@")[0].lower() if email else ""):
        text = re.sub(re.escape(name), "[name]", text, flags=re.IGNORECASE)
    return text


def _find_name(text: str, account: str) -> str | None:
    """Two words that are also in the email account, or else a short first line."""
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line and name_key(line) not in _FILE_TITLES]
    for line in lines:
        for match in re.finditer(r"(?=\b([^\W\d_]{3,})\W+([^\W\d_]{3,})\b)", line):
            if match[1].lower() in account and match[2].lower() in account:
                two_words = line[match.start(1) : match.end(2)]
                return line if _looks_like_name(line) else two_words
    return lines[0] if lines and _looks_like_name(lines[0]) else None


def _looks_like_name(line: str) -> bool:
    return 2 <= len(line.split()) <= 5 and not re.search(r"[\d\[:|,/]| - ", line)


def count_of(number: int, one: str, many: str = "") -> str:
    """ "1 page" or "3 pages"."""
    return f"{number} {one if number == 1 else many or f'{one}s'}"


def long_date(day: date) -> str:
    """ "5 January 2027"."""
    return f"{day.day} {day:%B %Y}"


def shorten(text: str, length: int) -> str:
    """Cuts a long text between two words and adds "…"."""
    text = " ".join(text.split())
    if len(text) <= length:
        return text
    return text[: length - 1].rsplit(" ", 1)[0].rstrip(" ,;:.-") + "…"
