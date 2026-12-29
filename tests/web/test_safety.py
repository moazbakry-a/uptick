"""Only this computer and only our own pages can use the app, and texts never become HTML."""

import re

import pytest

from app.main import STATIC
from app.runs import UNEXPECTED
from tests.web.site import EGYPT

FILES = sorted(file.name for file in STATIC.iterdir())
SCRIPTS = {
    name: (STATIC / name).read_text(encoding="utf-8") for name in FILES if name.endswith(".js")
}


def test_another_website_can_not_start_anything(demo):
    for path in ("/api/ai", "/api/demo/reports", f"/api/demo/reports/{EGYPT}/roadmap"):
        assert demo.client.post(path, json={}).status_code == 403
    assert demo.client.get("/", headers={"host": "bad.example"}).status_code == 400


@pytest.mark.parametrize("path", ["/", "/api/ai", *(f"/{name}" for name in FILES)])
def test_pages_load_nothing_from_other_sites(demo, path):
    answer = demo.client.get(path)
    assert answer.status_code == 200
    rules = answer.headers["content-security-policy"]
    assert "default-src 'none'" in rules and "script-src 'self';" in rules
    assert "access-control-allow-origin" not in answer.headers


@pytest.mark.parametrize("name", SCRIPTS)
def test_every_script_can_start(demo, name):
    """A browser starts a file only if the server calls it a script and all its imports exist."""
    assert demo.client.get(f"/{name}").headers["content-type"].startswith("text/javascript")
    imports = re.findall(r'^import .+ from "\./(.+)";$', SCRIPTS[name], flags=re.MULTILINE)
    assert len(imports) == SCRIPTS[name].count("import ") and set(imports) <= SCRIPTS.keys()


@pytest.mark.parametrize("path", ["/.env", "/../.env", "/%2e%2e/%2e%2e/.env", "/docs", "/main.py"])
def test_files_outside_the_pages_stay_private(demo, path):
    assert demo.client.get(path).status_code == 404


def test_an_unexpected_error_shows_no_details(demo, monkeypatch):
    def broken():
        raise RuntimeError("a private detail")

    monkeypatch.setattr(demo.data.app, "reports", broken)
    assert demo.get("start", status=500) == {"error": UNEXPECTED}


# These values are numbers, or words that our own code writes. All others must go through esc().
OUR_OWN = {
    "id", "level", "date", "ads", "ads_used", "confidence", "years", "count", "range", "width",
    "width_now", "width_more", "required", "nice", "required_width", "page", "percent", "total",
    "status", "now", "then", "kind", "length", "found", "read", "approved", "credits_left",
    "max_requests", "start_with",
}  # fmt: skip


def test_texts_of_ads_never_become_html():
    """A text can stand in the page only as ${esc(text)}. The names above are the exceptions."""
    code = "".join(SCRIPTS.values())
    bare = set(re.findall(r"\$\{([a-z]\w*(?:\.\w+)+)\}", code))
    bare -= {"d.source", "d.used", "t.value"}  # they find a button on the page
    bare -= {"l.name"}  # our four levels
    assert len(bare) > 40
    assert {value.split(".")[-1] for value in bare} <= OUR_OWN
    assert "eval(" not in code and "document.write" not in code


def test_the_pages_use_only_their_own_files():
    pages = "".join((STATIC / name).read_text(encoding="utf-8") for name in FILES)
    pages = pages.replace("http://www.w3.org/2000/svg", "")  # not an address, only a name
    addresses = set(re.findall(r"https?://[\w.-]+", pages))
    assert addresses <= {"https://api.example.com"}, "the example on the AI page"
