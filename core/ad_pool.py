"""Code: all ads of one market. Joins copies, reads new ads and decides which ones count.

The agent and the fixed search both work with this pool.
"""

from collections.abc import Callable, Collection
from datetime import date

from core.ad_filter import ENOUGH, JudgedAd, Selection, select_ads
from core.ad_reader import AdReader
from core.counting import MarketSkill, count_skills
from core.dedupe import Job, join_copies
from core.models import AgeGroup, ReportRequest, age_group
from core.skill_names import SkillNames
from db.store import SavedAd, Store

Progress = Callable[[str], None]


class AdPool:
    def __init__(
        self,
        request: ReportRequest,
        store: Store,
        role_id: int,
        reader: AdReader,
        names: SkillNames,
        *,
        today: date,
        country: str | None = None,
    ):
        self.request = request
        self.country = country or request.country
        self.today = today
        self.names = names
        self.reader = reader
        self._store = store
        self._role_id = role_id
        # Limits the pool to some ads. It is used to compare two ways of searching.
        self.only: Callable[[], Collection[int]] | None = None
        self._ads: list[SavedAd] = []
        self._jobs: list[Job] = []
        self._selected: tuple[list[Job], dict, Selection] | None = None

    def ads(self) -> list[SavedAd]:
        """All saved ads of this role in this market."""
        ads = self._store.ads_of_role(self._role_id, self.country)
        if self.only is None:
            return ads
        allowed = set(self.only())
        return [ad for ad in ads if ad.id in allowed]

    def jobs(self) -> list[Job]:
        """The ads without copies."""
        ads = self.ads()
        if ads != self._ads:  # joining takes time, so it is done only after a change
            self._ads, self._jobs = ads, join_copies(ads)
        return self._jobs

    def selection(self, request: ReportRequest | None = None) -> Selection:
        """Which ads count, and why. It is calculated again only after a change."""
        jobs, facts = self.jobs(), self.reader.facts()
        if request is not None:
            return select_ads(jobs, facts, request, self.today)
        last = self._selected
        if last is None or last[0] is not jobs or last[1] is not facts:
            last = self._selected = jobs, facts, select_ads(jobs, facts, self.request, self.today)
        return last[2]

    def unread(self, age: AgeGroup) -> list[Job]:
        facts = self.reader.facts()
        return [
            job
            for job in self.jobs()
            if job.id not in facts and age_group(job.age(self.today)) == age
        ]

    def waiting(self) -> list[Job]:
        """The ads to read next. Older ads only if there are fewer than 50 matching ads."""
        if new := self.unread("new"):
            return new
        return self.unread("older") if len(self.selection().used) < ENOUGH else []

    def read_new(self, progress: Progress = print) -> int:
        """Reads all ads that are waiting. Returns how many ads of this market are read by now."""
        while waiting := self.waiting():
            self._read(waiting, progress)
        facts = self.reader.facts()
        return sum(job.id in facts for job in self.jobs())

    def skills(self, used: list[JudgedAd]) -> list[MarketSkill]:
        """The requirements in the ads that count, with one name for each skill."""
        self.names.learn([item.name for ad in used for item in ad.requirements])
        return count_skills(used, self.names.table())

    def _read(self, jobs: list[Job], progress: Progress) -> None:
        def show(done: int, total: int) -> None:
            progress(f"Reading ads: {done} of {total}")

        self.reader.read_new([job.main for job in jobs], show)
