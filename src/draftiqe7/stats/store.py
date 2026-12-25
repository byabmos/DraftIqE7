"""Snapshots as files in the user data folder, with their history.

One file per group of players, season and day. A file is checked before it is written
and again when it is read; a damaged one is passed over for the one before it.
Nothing here touches the user's database.
"""

import json
import logging
import os
import re
from collections.abc import Iterable
from contextlib import suppress
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import CatalogError
from draftiqe7.models.rta_stats import (
    GROUPS,
    HeroRates,
    HeroRecord,
    Meeting,
    Named,
    StatsSnapshot,
    Worn,
    check,
)

FOLDER = "statistics"
LOOKS = "looked.json"  # when the sources were last asked; no figures, so no snapshot name
SCHEMA_VERSION = 1
MAX_BYTES = 10 * 1024 * 1024
KEEP_DAILY = 14  # days before the newest snapshot; of older weeks only the last day stays
ASIDE = ".damaged"  # the ending of a file that was refused; the next update removes it
FULL = 2  # snapshots that keep pairings and equipment; older ones are only for trends
_NAME = re.compile(rf"({'|'.join(GROUPS)})-([a-z0-9_]{{1,60}})-(\d{{4}}-\d\d-\d\d)\.json")

log = logging.getLogger(LOGGER_NAME)


class _Newer(CatalogError):
    """Not damaged: a later version of the app can read it."""


def to_bytes(snapshot: StatsSnapshot) -> bytes:
    check(snapshot)
    s = snapshot
    # Absent from older files and ignored by older versions of the app, so no new format.
    stamped = {"stamped": s.stamp.isoformat(timespec="seconds")} if s.stamp else {}
    return json.dumps({
        "schema_version": SCHEMA_VERSION, "source": s.source, "group": s.group,
        "season": s.season, "season_code": s.season_code, "players": s.players,
        "since": s.since.isoformat(), "until": s.until.isoformat(), "battles": s.battles,
        "heroes": s.heroes, "partners": s.partners, "enemies": s.enemies, "sets": s.sets,
        "artifacts": s.artifacts, "names": s.names, "named": s.named, **stamped,
    }, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _meetings(table: dict) -> dict:
    return {hero: {other: Meeting(*m) for other, m in row.items()}
            for hero, row in table.items()}


def _worn(table: dict) -> dict:
    return {hero: Worn(known, tuple((tuple(codes), n) for codes, n in choices))
            for hero, (known, choices) in table.items()}


def from_bytes(content: bytes) -> StatsSnapshot:
    if len(content) > MAX_BYTES:
        raise CatalogError("The statistics file is too large")
    try:
        raw = json.loads(content.decode("utf-8"))
        version = raw["schema_version"]
        if type(version) is int and version > SCHEMA_VERSION:
            raise _Newer("These statistics need a newer version of the app")
        if type(version) is not int or version != SCHEMA_VERSION:
            raise CatalogError("These statistics have an unknown format")
        entry = HeroRates if raw["battles"] is None else HeroRecord
        return check(StatsSnapshot(
            source=raw["source"], group=raw["group"], season=raw["season"],
            season_code=raw["season_code"], players=raw["players"],
            since=date.fromisoformat(raw["since"]), until=date.fromisoformat(raw["until"]),
            battles=raw["battles"], heroes={h: entry(*v) for h, v in raw["heroes"].items()},
            partners=_meetings(raw["partners"]), enemies=_meetings(raw["enemies"]),
            sets=_worn(raw["sets"]), artifacts=_worn(raw["artifacts"]), names=raw["names"],
            named={h: Named(*map(tuple, v)) for h, v in raw["named"].items()},
            stamp=datetime.fromisoformat(raw["stamped"]) if raw.get("stamped") else None))
    except CatalogError:
        raise
    except (ArithmeticError, AttributeError, LookupError, RecursionError, TypeError,
            ValueError) as error:
        raise CatalogError(f"The statistics file is damaged ({type(error).__name__})") from error


def _slim(snapshot: StatsSnapshot) -> StatsSnapshot:
    return replace(snapshot, partners={}, enemies={}, sets={}, artifacts={}, names={}, named={})


class StatsStore:
    def __init__(self, directory: Path) -> None:
        """directory is the user data folder."""
        self.folder = self._folder = directory / FOLDER
        self.problems: dict[str, str] = {}  # by file name: files that had to be refused

    def days(self) -> dict[tuple[str, str], list[date]]:
        """What is stored: the days for each group and season, oldest first."""
        found: dict[tuple[str, str], list[date]] = {}
        try:
            names = sorted(path.name for path in self._folder.iterdir())
        except OSError:
            return {}  # nothing collected yet
        for name in names:
            if match := _NAME.fullmatch(name):
                try:
                    day = date.fromisoformat(match[3])
                except ValueError:
                    continue
                found.setdefault((match[1], match[2]), []).append(day)
        return found

    def _path(self, group: str, season_code: str, day: date) -> Path:
        return self._folder / f"{group}-{season_code}-{day.isoformat()}.json"

    def read(self, group: str, season_code: str, day: date) -> StatsSnapshot | None:
        """None if the file is damaged; why is in `problems`."""
        path = self._path(group, season_code, day)
        try:
            with path.open("rb") as file:
                snapshot = from_bytes(file.read(MAX_BYTES + 1))
            if (snapshot.group, snapshot.season_code, snapshot.until) != (group, season_code, day):
                raise CatalogError("The file name does not fit its content")
        except (OSError, CatalogError) as error:
            reason = getattr(error, "strerror", None) or str(error)
            if path.name not in self.problems:
                log.warning("Statistics %s refused: %s", path.name, reason)
            self.problems[path.name] = reason
            if isinstance(error, CatalogError) and not isinstance(error, _Newer):
                with suppress(OSError):
                    os.replace(path, path.with_suffix(ASIDE))
            return None
        return snapshot

    def looks(self) -> dict:
        """What was noted about asking the sources. Empty if nothing or unreadable."""
        try:
            with (self._folder / LOOKS).open("rb") as file:
                found = json.loads(file.read(64 * 1024).decode("utf-8"))
        except (OSError, ValueError, RecursionError):
            return {}
        return found if isinstance(found, dict) else {}

    def note_looks(self, looks: dict) -> None:
        """A failure only loses a time on the screen, so it is logged and passed over."""
        try:
            self._write(self._folder / LOOKS, json.dumps(looks).encode("utf-8"))
        except OSError:
            log.warning("The time of the last look could not be saved", exc_info=True)

    def newest(self, group: str, season_code: str) -> StatsSnapshot | None:
        for day in reversed(self.days().get((group, season_code), [])):
            if snapshot := self.read(group, season_code, day):
                return snapshot
        return None

    def history(self, group: str, season_code: str) -> list[StatsSnapshot]:
        """All readable snapshots of one group and season, oldest first."""
        days = self.days().get((group, season_code), [])
        return [s for day in days if (s := self.read(group, season_code, day))]

    def save(self, snapshots: Iterable[StatsSnapshot]) -> None:
        """Write each completely or not at all. Raises CatalogError; what was there stays."""
        for snapshot in snapshots:
            content = to_bytes(snapshot)
            try:
                self._write(self._path(snapshot.group, snapshot.season_code, snapshot.until),
                            content)
            except OSError as error:
                raise CatalogError("The statistics could not be saved: "
                                   f"{error.strerror or error}") from error
            try:
                self._tidy(snapshot.group, snapshot.season_code)
            except OSError:  # only space is lost
                log.warning("Old statistics could not be tidied", exc_info=True)

    def _write(self, path: Path, content: bytes) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        try:
            with temporary.open("wb") as file:
                file.write(content)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, path)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise

    def _tidy(self, group: str, season_code: str) -> None:
        """Keep the history small: a season stays far below 10 MB."""
        for refused in self._folder.glob(f"{group}-{season_code}-*{ASIDE}"):
            refused.unlink(missing_ok=True)
        days = self.days()[(group, season_code)]
        limit = days[-1] - timedelta(days=KEEP_DAILY)
        last_of_week = {day.isocalendar()[:2]: day for day in days}
        # The first of each month stays whole. Figures count from the season's start, so what
        # is newer than it are other matches: the only fair test of advice given from it.
        months = {(day.year, day.month): day for day in reversed(days)}
        for day in days[:-FULL]:
            if months[day.year, day.month] == day:
                continue
            path = self._path(group, season_code, day)
            if day < limit and last_of_week[day.isocalendar()[:2]] != day:
                path.unlink(missing_ok=True)
            elif (snapshot := self.read(group, season_code, day)) and _slim(snapshot) != snapshot:
                self._write(path, to_bytes(_slim(snapshot)))
