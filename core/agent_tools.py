"""The tools of the market analyst agent. The texts here are the descriptions for the AI.

The market and the level are not arguments, so the agent can't change them.
"""

from typing import Literal

from pydantic import BaseModel, Field

from clients.ai import tool
from core.insights import Draft


class Tool(BaseModel):
    reason: str = Field("", description="Why you choose this step. One short sentence.")


class SearchJSearch(Tool):
    """Searches one job title with JSearch. A page has up to 10 ads and costs 1 request."""

    title: str = Field(description="One job title without level, city and country.")
    pages: int = Field(3, description="From 1 to 5.")
    language: str = Field(
        "", description='Normally empty. Two letters, for example "en", for ads in this language.'
    )


class SearchTheirStack(Tool):
    """Searches several job titles at once with TheirStack. Every new ad costs 1 credit."""

    titles: list[str] = Field(description="Job titles without level, city and country.")
    window: Literal["0-90", "91-180"] = Field(description="Age of the ads in days.")


class ReadAds(Tool):
    """Reads all new ads. After that you know how many of them match."""


class ReadAgain(Tool):
    """Reads one unclear ad again with a special question."""

    ad_id: int = Field(description="The number of the ad.")
    question: str = Field(description="What the app should check in this ad.")


class GetCounts(Tool):
    """Shows a table of all matching ads and their skills. You need it for the insights."""


class Finish(Tool):
    """Ends the analysis with your insights."""

    insights: list[Draft]


TOOLS: dict[str, type[Tool]] = {
    "search_jsearch": SearchJSearch,
    "search_theirstack": SearchTheirStack,
    "read_ads": ReadAds,
    "read_again": ReadAgain,
    "get_counts": GetCounts,
    "finish": Finish,
}
SEARCHES = ("search_jsearch", "search_theirstack")


def describe(names: list[str]) -> list[dict]:
    """The tools in a simple form that every AI service understands."""
    result = []
    for name in names:
        schema = TOOLS[name].model_json_schema()
        properties = _simple(schema["properties"], schema.get("$defs", {}))
        required = ["reason", *schema.get("required", [])]
        result.append(tool(name, TOOLS[name].__doc__, properties, required))
    return result


def _simple(schema, parts: dict):
    """One flat description: no references to other parts and no titles from Pydantic."""
    if isinstance(schema, list):
        return [_simple(item, parts) for item in schema]
    if not isinstance(schema, dict):
        return schema
    if "$ref" in schema:
        return _simple(parts[schema["$ref"].rsplit("/", 1)[1]], parts)
    return {
        key: _simple(value, parts)
        for key, value in schema.items()
        if not (key == "title" and isinstance(value, str))
    }
