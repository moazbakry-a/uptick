"""Code check: is the sentence really in the text?

The AI must copy a sentence for every fact. If the sentence is not in the text, the fact is
dropped. This protects the report from invented facts.
"""

import re

from core.text_tools import normalize


def quote_is_in_text(quote: str, text: str) -> bool:
    """Spaces, quotation marks and dashes may differ. Everything else must be the same."""
    wanted = normalize(quote).strip(" .,;:*•-\"'")
    if not wanted:
        return False
    # Whole words only: "Java" is not in "JavaScript".
    start = r"(?<!\w)" if wanted[0].isalnum() else ""
    end = r"(?!\w)" if wanted[-1].isalnum() else ""
    return re.search(start + re.escape(wanted) + end, normalize(text)) is not None
