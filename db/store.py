"""All database queries. No rules here: the store only saves and finds things."""

import json
import sqlite3
import threading
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")


@dataclass(frozen=True)
class SavedAd:
    id: int
    source: str
    source_id: str
    country: str
    title: str
    company: str
    text: str
    city: str
    posted_on: date | None
    closed_on: date | None
    link: str
    publisher: str


@dataclass(frozen=True)
class SavedReport:
    id: int
    role_id: int
    status: str
    request: dict
    data: dict | None
    roadmap: dict | None
    created_at: datetime


class Store:
    """Every method opens its own short connection, because a report runs in its own thread."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._shared = threading.local()  # the open connection of together()
        with self._open() as db:
            db.executescript(f"BEGIN; {SCHEMA.read_text(encoding='utf-8')} COMMIT;")

    @contextmanager
    def together(self) -> Iterator[None]:
        """Saves all changes inside in one go. If the app is closed before the end: none of them."""
        with self._open() as db:
            self._shared.db = db
            try:
                yield
            finally:
                self._shared.db = None

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        if shared := getattr(self._shared, "db", None):
            yield shared
            return
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:  # saves everything, or nothing if there is an error
                yield db
        finally:
            db.close()

    # --- Roles ----------------------------------------------------------------------------

    def roles_of_names(self, name_keys: Iterable[str]) -> list[int]:
        """The role of every known name, for example [1, 1, 1] for three names of role 1."""
        with self._open() as db:
            rows = db.execute(
                f"SELECT role_id FROM role_names WHERE name_key IN ({_marks(name_keys)})",
                tuple(name_keys),
            )
            return [row["role_id"] for row in rows]

    def role(self, role_id: int) -> tuple[str, str]:
        """Name and meaning of a role."""
        with self._open() as db:
            row = db.execute("SELECT name, meaning FROM roles WHERE id = ?", (role_id,)).fetchone()
            return row["name"], row["meaning"]

    def add_role(self, name: str, meaning: str) -> int:
        with self._open() as db:
            sql = "INSERT INTO roles (name, meaning) VALUES (?, ?)"
            return db.execute(sql, (name, meaning)).lastrowid

    def add_role_names(self, role_id: int, name_keys: Iterable[str]) -> None:
        """A name that already belongs to a role stays there."""
        with self._open() as db:
            db.executemany(
                "INSERT OR IGNORE INTO role_names (name_key, role_id) VALUES (?, ?)",
                [(key, role_id) for key in name_keys],
            )

    # --- Ads and searches -----------------------------------------------------------------

    def save_search(
        self,
        *,
        role_id: int,
        report_id: int | None,
        source: str,
        country: str,
        level: str,
        query: str,
        cost: int,
        ads: list[dict],
        saved_ad_ids: Iterable[int] = (),
    ) -> None:
        """Saves one search with its ads. saved_ad_ids are older ads that also fit the search."""
        with self._open() as db:
            search_id = db.execute(
                "INSERT INTO searches (role_id, report_id, source, country, level, query, cost,"
                " created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (role_id, report_id, source, country, level, query, cost, _now()),
            ).lastrowid
            ad_ids = [_save_ad(db, ad) for ad in ads]
            db.executemany(
                "INSERT OR IGNORE INTO search_ads (search_id, ad_id) VALUES (?, ?)",
                [(search_id, ad_id) for ad_id in (*ad_ids, *saved_ad_ids)],
            )

    def ads_of_role(self, role_id: int, country: str) -> list[SavedAd]:
        """All ads that any search for this role found in this country."""
        return self._ads(
            "WHERE country = ? AND id IN (SELECT ad_id FROM search_ads JOIN searches"
            " ON searches.id = search_id WHERE role_id = ?)",
            (country, role_id),
        )

    def ads_of_report(self, report_id: int, country: str) -> list[SavedAd]:
        """Only the ads that the searches of one report found."""
        return self._ads(
            "WHERE country = ? AND id IN (SELECT ad_id FROM search_ads JOIN searches"
            " ON searches.id = search_id WHERE report_id = ?)",
            (country, report_id),
        )

    def ads_of_country(self, country: str) -> list[SavedAd]:
        return self._ads("WHERE country = ?", (country,))

    def _ads(self, condition: str, values: tuple) -> list[SavedAd]:
        with self._open() as db:
            rows = db.execute(f"SELECT * FROM ads {condition} ORDER BY id", values).fetchall()
        return [
            SavedAd(
                **{
                    **row,
                    "posted_on": _date(row["posted_on"]),
                    "closed_on": _date(row["closed_on"]),
                }
            )
            for row in map(dict, rows)
        ]

    def searches_of_report(self, report_id: int) -> list[dict]:
        """Every search of a report: source, country, query, cost and the ids of its ads."""
        with self._open() as db:
            sql = (
                "SELECT source, country, query, cost, (SELECT GROUP_CONCAT(ad_id) FROM search_ads"
                " WHERE search_id = searches.id) AS ad_ids"
                " FROM searches WHERE report_id = ? ORDER BY id"
            )
            rows = [dict(row) for row in db.execute(sql, (report_id,))]
        for row in rows:
            row["ad_ids"] = [int(ad_id) for ad_id in (row["ad_ids"] or "").split(",") if ad_id]
        return rows

    def cost_of_report(self, report_id: int, source: str, country: str) -> int:
        """JSearch requests or TheirStack credits that a report has used so far."""
        with self._open() as db:
            sql = (
                "SELECT COALESCE(SUM(cost), 0) FROM searches"
                " WHERE report_id = ? AND source = ? AND country = ?"
            )
            return db.execute(sql, (report_id, source, country)).fetchone()[0]

    def last_search(self, role_id: int, country: str, level: str) -> datetime | None:
        """When this role was last searched at this level in this country."""
        with self._open() as db:
            sql = (
                "SELECT MAX(created_at) FROM searches"
                " WHERE role_id = ? AND country = ? AND level = ?"
            )
            newest = db.execute(sql, (role_id, country, level)).fetchone()[0]
        return datetime.fromisoformat(newest) if newest else None

    # --- AI results -----------------------------------------------------------------------

    def facts(self, role_id: int, prompt_version: int, model: str) -> dict[int, str]:
        """Ad id -> facts as JSON text."""
        with self._open() as db:
            sql = "SELECT ad_id, facts FROM ad_readings WHERE (role_id, prompt_version, model) = "
            return {
                row["ad_id"]: row["facts"]
                for row in db.execute(f"{sql} (?, ?, ?)", (role_id, prompt_version, model))
            }

    def save_facts(
        self, role_id: int, prompt_version: int, model: str, facts: dict[int, str]
    ) -> None:
        """facts: ad id -> facts as JSON text."""
        with self._open() as db:
            db.executemany(
                "INSERT OR REPLACE INTO ad_readings VALUES (?, ?, ?, ?, ?)",
                [(ad_id, role_id, prompt_version, model, text) for ad_id, text in facts.items()],
            )

    def skill_names(self) -> dict[str, str]:
        with self._open() as db:
            rows = db.execute("SELECT name_key, skill FROM skill_names")
            return {row["name_key"]: row["skill"] for row in rows}

    def save_skill_names(self, names: dict[str, str]) -> None:
        with self._open() as db:
            sql = "INSERT OR REPLACE INTO skill_names (name_key, skill) VALUES (?, ?)"
            db.executemany(sql, names.items())

    def answer(self, question_key: str) -> str | None:
        with self._open() as db:
            sql = "SELECT answer FROM ai_answers WHERE question_key = ?"
            row = db.execute(sql, (question_key,)).fetchone()
            return row["answer"] if row else None

    def save_answer(self, question_key: str, step: str, answer: str) -> None:
        with self._open() as db:
            sql = "INSERT OR REPLACE INTO ai_answers VALUES (?, ?, ?, ?)"
            db.execute(sql, (question_key, step, answer, _now()))

    # --- Reports and decisions ------------------------------------------------------------

    def add_report(self, role_id: int, request: dict) -> int:
        with self._open() as db:
            sql = (
                "INSERT INTO reports (role_id, status, request, created_at)"
                " VALUES (?, 'running', ?, ?)"
            )
            return db.execute(sql, (role_id, _json(request), _now())).lastrowid

    def set_report_status(self, report_id: int, status: str) -> None:
        with self._open() as db:
            db.execute("UPDATE reports SET status = ? WHERE id = ?", (status, report_id))

    def finish_report(self, report_id: int, data: dict) -> None:
        with self._open() as db:
            sql = "UPDATE reports SET status = 'done', data = ? WHERE id = ?"
            db.execute(sql, (_json(data), report_id))

    def save_roadmap(self, report_id: int, roadmap: dict) -> None:
        with self._open() as db:
            sql = "UPDATE reports SET roadmap = ? WHERE id = ?"
            db.execute(sql, (_json(roadmap), report_id))

    def report(self, report_id: int) -> SavedReport | None:
        with self._open() as db:
            row = db.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        return _report(row) if row else None

    def reports(self) -> list[SavedReport]:
        """All reports, the newest first."""
        with self._open() as db:
            rows = db.execute("SELECT * FROM reports ORDER BY id DESC").fetchall()
        return [_report(row) for row in rows]

    def add_decision(
        self, report_id: int, number: int, tool: str, arguments: dict, reason: str
    ) -> None:
        """The next step of the agent. It is saved before its work starts."""
        with self._open() as db:
            sql = "INSERT INTO decisions VALUES (?, ?, ?, ?, ?, NULL)"
            db.execute(sql, (report_id, number, tool, _json(arguments), reason))

    def finish_decision(self, report_id: int, number: int, arguments: dict, result: dict) -> None:
        with self._open() as db:
            db.execute(
                "UPDATE decisions SET arguments = ?, result = ? WHERE report_id = ? AND number = ?",
                (_json(arguments), _json(result), report_id, number),
            )

    def decisions(self, report_id: int) -> list[dict]:
        """The result is None if the work of a step is not finished."""
        with self._open() as db:
            sql = "SELECT * FROM decisions WHERE report_id = ? ORDER BY number"
            rows = [dict(row) for row in db.execute(sql, (report_id,))]
        for row in rows:
            row["arguments"] = json.loads(row["arguments"])
            row["result"] = json.loads(row["result"] or "null")
        return rows


def _save_ad(db: sqlite3.Connection, ad: dict) -> int:
    """Adds an ad. If we have it already, the longer text and the newer dates win."""
    columns = [
        "source", "source_id", "country", "title", "company", "text", "city", "posted_on",
        "closed_on", "link", "publisher",
    ]  # fmt: skip
    values = [_text(ad[column]) for column in columns]
    row = db.execute(
        f"INSERT INTO ads ({', '.join(columns)}) VALUES ({_marks(columns)})"
        " ON CONFLICT (source, source_id, country) DO UPDATE SET"
        "  text = CASE WHEN LENGTH(excluded.text) > LENGTH(text) THEN excluded.text ELSE text END,"
        "  posted_on = COALESCE(MAX(excluded.posted_on, posted_on), excluded.posted_on, posted_on),"
        "  closed_on = COALESCE(excluded.closed_on, closed_on)"
        " RETURNING id",
        values,
    ).fetchone()
    return row["id"]


def _report(row: sqlite3.Row) -> SavedReport:
    return SavedReport(
        id=row["id"],
        role_id=row["role_id"],
        status=row["status"],
        request=json.loads(row["request"]),
        data=json.loads(row["data"]) if row["data"] else None,
        roadmap=json.loads(row["roadmap"]) if row["roadmap"] else None,
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def _marks(values: Iterable) -> str:
    return ", ".join("?" for _ in values)


def _text(value):
    return value.isoformat() if isinstance(value, date) else value


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _json(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
