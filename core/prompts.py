"""Loads the prompt of an AI step from the prompts folder.

The first line of each file is "version: 1". Change the number when you change the text:
then the app reads the ads again with the new prompt.
"""

from dataclasses import dataclass
from functools import cache
from string import Template

from core.config import PROJECT_FOLDER


@dataclass(frozen=True)
class Prompt:
    step: str
    version: int
    text: str

    def fill(self, **values: object) -> str:
        """Replaces $names in the text. A forgotten value is an error, not a silent gap."""
        return Template(self.text).substitute(values)


@cache
def load_prompt(step: str) -> Prompt:
    content = (PROJECT_FOLDER / "prompts" / f"{step}.txt").read_text(encoding="utf-8")
    first_line, text = content.split("\n", 1)
    return Prompt(step, int(first_line.removeprefix("version:")), text.strip())
