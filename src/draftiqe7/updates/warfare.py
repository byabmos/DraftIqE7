"""The Warfare Rules as an update channel.

It asks no source: it reads the notices that the hero channel has fetched from Steam, right
after each of its checks. What was read is kept here, so the last good list survives a look
that failed and posts that Steam no longer lists.
"""

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from draftiqe7.draft.warfare import Report, RuleList, current
from draftiqe7.ingest import warfare
from draftiqe7.ingest.fetch import Fetcher, FetchError
from draftiqe7.ingest.notices import NoticeError
from draftiqe7.ingest.sources import STEAMNEWS
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.updates.channel import (
    FAULT,
    REFUSED,
    UNREACHABLE,
    Changes,
    Found,
    Release,
    Task,
    UpdateError,
)
from draftiqe7.updates.files import FOLDER, JsonFile

FILE = "warfare.json"
SCHEMA_VERSION = 1
KEPT = 60  # notices, about five years of them
STALE = timedelta(days=2)  # the hero channel asks Steam daily, so older notices are a failure

log = logging.getLogger(LOGGER_NAME)


class WarfareChannel:
    id, name = "warfare", "Warfare Rules"
    automatic = daily = True
    follows = "heroes"

    def __init__(self, directory: Path,
                 now: Callable[[], datetime] = lambda: datetime.now().astimezone()) -> None:
        self._cache, self._now = directory / "import_cache", now
        self._file = JsonFile(directory / FOLDER / FILE, "The list of Warfare Rules")
        self._reports = self._load()
        self._staged: tuple[Report, ...] | None = None

    def _load(self) -> tuple[Report, ...]:
        """What was kept. A damaged file is set aside: the notices are here to be read anew."""
        raw = self._file.load()
        if not raw:
            return ()
        try:
            if raw["schema_version"] != SCHEMA_VERSION:
                raise ValueError("another format")
            return tuple(warfare.from_dict(report) for report in raw["reports"])
        except (KeyError, TypeError, ValueError, AttributeError):
            self._file.set_aside()
            return ()

    def _fetcher(self) -> Fetcher:
        return Fetcher(self._cache, offline=True, now=self._now)

    def _today(self) -> date:
        return self._now().date()

    # For the screens

    def current(self) -> RuleList:
        """The rules of today, or why they are unknown. Quick; ask again for each draft,
        because a new season can begin while the app is open."""
        age = self._fetcher().age(STEAMNEWS["url"])
        looked = None if age is None else (self._now() - age).date()
        return current(self._reports, self._today(), looked)

    def release(self) -> Release | None:
        rules = self.current()
        if not self._reports:
            return None
        names = ", ".join(rule.name for rule in rules.rules)
        said = f"{names}. {rules.doubt}".strip() if rules.known else rules.unknown
        return Release(rules.season or "between two seasons", rules.since, STEAMNEWS["name"], said)

    def needs_consent(self) -> bool:
        """The notices come with the hero data, for which the player is asked."""
        return self._fetcher().age(STEAMNEWS["url"]) is None

    # In the background

    def find(self, task: Task, held: str | None) -> Found:
        task.say("Reading the Warfare Rules")
        fetch = self._fetcher()
        try:
            content, age = fetch.get(STEAMNEWS["url"]), fetch.age(STEAMNEWS["url"])
        except FetchError as error:
            raise UpdateError("The publisher's notices are not here yet. They come with the "
                              "hero data", UNREACHABLE) from error
        try:
            read = warfare.read_all(content)
        except NoticeError as error:
            raise UpdateError("The publisher's notices have changed their format",
                              REFUSED) from error
        task.check()
        old = "" if age is not None and age <= STALE else (
            f"last read on {self._now() - age:%Y-%m-%d}" if age else "not read lately")
        reports = warfare.joined(self._reports, read, KEPT)
        before, after = (current(known, self._today()) for known in (self._reports, reports))
        problems = {"The publisher's notices": old} if old else {}
        # Worth a word only once a notice said something: before that "nothing yet" is enough.
        note = after.unknown.rstrip(".") if reports else ""
        if reports == self._reports:
            if old:
                raise UpdateError(f"The publisher's notices were {old}", UNREACHABLE)
            return Found(False, after.season, note=note)
        self._staged = reports
        return Found(True, after.season, changes=_changes(before, after), problems=problems,
                     note=note)

    def activate(self) -> None:
        if self._staged is None:
            raise UpdateError("Nothing is laid ready")
        reports, self._staged = self._staged, None
        if not self._file.save({"schema_version": SCHEMA_VERSION,
                                "reports": [warfare.to_dict(report) for report in reports]}):
            raise UpdateError(self._file.problem or "The list could not be saved", FAULT)
        self._reports = reports

    def drop(self) -> None:
        self._staged = None

    def earlier(self) -> str | None:
        return None

    def find_earlier(self, task: Task) -> Found:
        raise UpdateError("The Warfare Rules have no earlier version to go back to")

    def tidy(self, task: Task) -> None:
        """Nothing to tidy: `joined` keeps the file small."""


def _changes(before: RuleList, after: RuleList) -> Changes:
    old = {rule.name: rule for rule in before.rules}
    names = {rule.name for rule in after.rules}
    return Changes(
        new=tuple(rule.name for rule in after.rules if rule.name not in old),
        changed=(*(f"{rule.name} (its words)" for rule in after.rules
                   if rule.name in old and old[rule.name].id != rule.id),
                 *(f"{name} (no longer in the list)" for name in old if name not in names)))
