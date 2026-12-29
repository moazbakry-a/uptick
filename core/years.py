"""Code: reads numbers of years in a text, such as "0-2 years" or "at least three years"."""

import re

from core.text_tools import normalize

_NUMBER_WORDS = {
    word: number
    for number, words in {
        1: "one ein eine einem un une uno una",
        2: "two zwei deux dos due",
        3: "three drei trois tres tre",
        4: "four vier quatre cuatro",
        5: "five fünf cinq cinco",
        6: "six sechs seis",
        7: "seven sieben sept siete",
        8: "eight acht huit ocho",
        9: "nine neun neuf nueve",
        10: "ten zehn dix diez",
    }.items()
    for word in words.split()
}
_NUMBER = rf"(?:\d{{1,2}}(?:[.,]\d)?|\b(?:{'|'.join(_NUMBER_WORDS)})\b)"
_YEARS = (
    r"(?:years?|yrs?|yoe|jahren?|ans|années?|años?|anos?|anni|jaar|lat|سنوات|سنة|سنين|أعوام|عام)"
)
_MONTHS = r"(?:months?|mos|monaten?|mois|meses|mesi|شهور|أشهر|شهر)"
_TO = r"(?:-|/|to|until|till|or|and|bis|oder|à|a|ou|o|الى|إلى|او|أو)"
_UP_TO = re.compile(
    r"(?:up to|less than|under|below|max(?:imum)?(?: of)?|no more than|not more than|bis zu|"
    r"jusqu'à|moins de|hasta|حتى|أقل من|اقل من)[ (]*$"
)
_PERIOD = re.compile(
    rf"(?P<first>{_NUMBER})\)?[ +]*(?:(?P<first_unit>{_YEARS}|{_MONTHS})?\+? ?{_TO} ?\(?"
    rf"(?P<second>{_NUMBER})\)?)?[ +]*(?:or more |und mehr |ou plus )?-?"
    rf"(?P<unit>{_YEARS}|{_MONTHS})(?!\w)"
)


def find_years(text: str) -> list[float]:
    """The lowest number of every period in the text: "1-3 years" gives 1, "18 months" 1.5."""
    text = normalize(text).lower()
    text = re.sub(r"سنتين|سنتان|عامين|عامان", "2 سنوات", text)  # Arabic has one word for "2 years"
    found = []
    for match in _PERIOD.finditer(text):
        if match["second"] is None and _UP_TO.search(text[: match.start()]):
            found.append(0.0)  # "up to 2 years" starts at zero
            continue
        number = _to_number(match["first"])
        is_months = re.fullmatch(_MONTHS, match["first_unit"] or match["unit"])
        found.append(round(number / 12, 2) if is_months else number)
    return found


def _to_number(text: str) -> float:
    return float(_NUMBER_WORDS.get(text) or text.replace(",", "."))
