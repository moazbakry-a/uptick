"""The README must stay true: its links and its pictures."""

import re

from core.config import PROJECT_FOLDER

README = (PROJECT_FOLDER / "README.md").read_text(encoding="utf-8")


def test_every_link_leads_to_a_file():
    links = re.findall(r"\]\(([^)]+)\)", README) + re.findall(r'src(?:set)?="([^"]+)"', README)
    assert links
    for link in links:
        if not link.startswith("http"):
            assert (PROJECT_FOLDER / link).exists(), link


def test_every_picture_is_used():
    pictures = {f"docs/images/{path.name}" for path in (PROJECT_FOLDER / "docs/images").iterdir()}
    assert pictures == set(re.findall(r"docs/images/[\w.]+", README))
