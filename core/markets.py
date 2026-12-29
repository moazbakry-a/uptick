"""Countries that the user can choose, and small facts about each market."""

_LIST = """
DZ Algeria|AR Argentina|AM Armenia|AU Australia|AT Austria|AZ Azerbaijan|BH Bahrain
BD Bangladesh|BY Belarus|BE Belgium|BO Bolivia|BA Bosnia and Herzegovina|BR Brazil|BG Bulgaria
KH Cambodia|CM Cameroon|CA Canada|CL Chile|CO Colombia|CR Costa Rica|HR Croatia|CY Cyprus
CZ Czechia|DK Denmark|DO Dominican Republic|EC Ecuador|EG Egypt|SV El Salvador|EE Estonia
ET Ethiopia|FI Finland|FR France|GE Georgia|DE Germany|GH Ghana|GR Greece|GT Guatemala
HN Honduras|HK Hong Kong|HU Hungary|IS Iceland|IN India|ID Indonesia|IQ Iraq|IE Ireland
IL Israel|IT Italy|CI Ivory Coast|JM Jamaica|JP Japan|JO Jordan|KZ Kazakhstan|KE Kenya
KW Kuwait|LV Latvia|LB Lebanon|LY Libya|LT Lithuania|LU Luxembourg|MY Malaysia|MT Malta
MU Mauritius|MX Mexico|MD Moldova|MA Morocco|NP Nepal|NL Netherlands|NZ New Zealand|NG Nigeria
MK North Macedonia|NO Norway|OM Oman|PK Pakistan|PS Palestine|PA Panama|PY Paraguay|PE Peru
PH Philippines|PL Poland|PT Portugal|QA Qatar|RO Romania|RW Rwanda|SA Saudi Arabia|SN Senegal
RS Serbia|SG Singapore|SK Slovakia|SI Slovenia|ZA South Africa|KR South Korea|ES Spain
LK Sri Lanka|SE Sweden|CH Switzerland|TW Taiwan|TZ Tanzania|TH Thailand|TN Tunisia|TR Turkey
UG Uganda|UA Ukraine|AE United Arab Emirates|GB United Kingdom|US United States|UY Uruguay
UZ Uzbekistan|VE Venezuela|VN Vietnam|ZM Zambia|ZW Zimbabwe
"""
COUNTRIES = {
    entry.strip()[:2]: entry.strip()[3:] for entry in _LIST.replace("\n", "|").split("|") if entry
}
_OTHER_NAMES = {"USA": "US", "UK": "GB", "UAE": "AE", "TÜRKIYE": "TR", "CZECH REPUBLIC": "CZ"}
_CODES = {name.upper(): code for code, name in COUNTRIES.items()} | _OTHER_NAMES

# The four markets of the "Go global" report.
GLOBAL_MARKETS = ("US", "GB", "CA", "DE")
GLOBAL_MARKET_NAME = "USA, UK, Canada and Germany"

# Tested on 28 December 2026: without "en", JSearch answers in Arabic and many dates are missing.
_JSEARCH_LANGUAGE = {"EG": "en"}


def country_name(code: str) -> str:
    return COUNTRIES[code]


def country_code(text: str) -> str | None:
    """Reads "eg", "EG" or "Egypt". None means that the country is unknown."""
    text = text.strip().upper()
    return text if text in COUNTRIES else _CODES.get(text)


def jsearch_language(code: str) -> str:
    """An empty text means that JSearch chooses the language itself."""
    return _JSEARCH_LANGUAGE.get(code, "")
