"""Search without an agent: always the same steps. It is the baseline for the agent."""

from core.ad_filter import ENOUGH
from core.ad_pool import AdPool, Progress
from core.collect import JSEARCH, MOST_PAGES, NEW, OLDER, SOURCE_NAMES, THEIRSTACK, Collector
from core.report import AnalysisStep
from core.text_tools import count_of

SKIP_THEIRSTACK = 200  # matching ads from JSearch alone


def fixed_search(collector: Collector, pool: AdPool, progress: Progress) -> None:
    """All confirmed titles in both sources, with the same age rules as the agent."""
    request = collector.request
    _jsearch(collector, request.titles, progress)
    pool.read_new(progress)
    if _matching(pool) < SKIP_THEIRSTACK:
        _theirstack(collector, request.titles, NEW, progress)
        pool.read_new(progress)
    if _matching(pool) < ENOUGH:
        _theirstack(collector, request.titles, OLDER, progress)
        pool.read_new(progress)
    if _matching(pool) < ENOUGH and request.related_titles:
        _jsearch(collector, request.related_titles, progress)
        _theirstack(collector, request.related_titles, NEW, progress)
        _theirstack(collector, request.related_titles, OLDER, progress)
        pool.read_new(progress)


def search_steps(searches: list[dict]) -> list[AnalysisStep]:
    """For "How this analysis was made"."""
    return [
        AnalysisStep(
            what=f"Search {SOURCE_NAMES[search['source']]}: {search['query']}",
            reason="Fixed search: always the same steps, without an agent.",
            result=f"{count_of(len(search['ad_ids']), 'ad')} found, cost {search['cost']}.",
        )
        for search in searches
    ]


def _matching(pool: AdPool) -> int:
    return len(pool.selection().used)


def _jsearch(collector: Collector, titles: tuple[str, ...], progress: Progress) -> None:
    # The same number after a break, so finished searches are not repeated.
    pages = max(1, min(MOST_PAGES, collector.limits[JSEARCH] // max(1, len(titles))))
    for title in titles:
        if collector.left(JSEARCH):
            progress(f"Searching JSearch: {title}")
            collector.search_jsearch(title, pages)


def _theirstack(
    collector: Collector, titles: tuple[str, ...], window: str, progress: Progress
) -> None:
    if collector.left(THEIRSTACK):
        progress(f"Searching TheirStack: ads that are {window} days old")
        collector.search_theirstack(list(titles), window)
