"""Saves every raw answer from a real call, so we never pay twice for the same data."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

# The same request within this time is answered from the saved file.
REUSE_TIME = timedelta(hours=24)


@dataclass(frozen=True)
class SavedAnswer:
    received_at: datetime
    answer: dict


class RawStore:
    """Files look like data/raw/jsearch/<fingerprint of the request>_<time>.json"""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def save(self, service: str, request: dict, answer: dict) -> None:
        now = datetime.now()
        folder = self.folder / service
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{_fingerprint(request)}_{now:%Y%m%dT%H%M%S%f}.json"
        content = {"received_at": now.isoformat(), "request": request, "answer": answer}
        path.write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")

    def find(
        self, service: str, request: dict, paid_since: datetime | None = None
    ) -> SavedAnswer | None:
        """The newest saved answer to exactly the same request, if it is young enough.

        paid_since: the start of a report. If the report continues after a long break, its own
        answers are never too old, because it has paid for them.
        """
        oldest = min(datetime.now() - REUSE_TIME, paid_since or datetime.max)
        files = (self.folder / service).glob(f"{_fingerprint(request)}_*.json")
        for path in sorted(files, reverse=True):
            try:
                content = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                continue  # the app was closed while it wrote this file
            received_at = datetime.fromisoformat(content["received_at"])
            return SavedAnswer(received_at, content["answer"]) if received_at >= oldest else None
        return None


def _fingerprint(request: dict) -> str:
    text = json.dumps(request, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
