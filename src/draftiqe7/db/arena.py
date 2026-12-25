"""What the player enters about the Arena: battles, weeks of the own Defense Team, and what the
game's Attack Guide said. Every query is scoped to one profile.

It is kept apart from the drafts: the Arena is another mode with other teams, so nothing here
counts for World Arena, and no draft counts here.
"""

import json
import logging
import re
import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from draftiqe7.db.drafts import LOST, WON

log = logging.getLogger("draftiqe7")

TEAM = 4
MOST_MATCHES = 99_999_999
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass(frozen=True)
class TeamRecord:
    """How one team of the player's did against one defence."""

    team: tuple[str, ...]  # sorted
    won: int
    lost: int
    last: str  # local date and time of the newest battle
    newest: int  # its number, to take it back
    newest_won: bool


@dataclass(frozen=True)
class GuideEntry:
    """What the player read in the Attack Guide about one attacking team."""

    id: int
    entered: str  # the day, for example 2026-12-25
    team: tuple[str, ...]
    win_rate: float  # in percent, as the game shows it
    matches: int


@dataclass(frozen=True)
class Week:
    monday: str
    won: int | None  # None: the question was left
    lost: int | None


def key_of(heroes: Iterable[str]) -> str:
    """Four heroes in any order. Anything else is no team, and nothing is kept about it."""
    team = sorted(set(heroes))
    if len(team) != TEAM or not all(isinstance(one, str) and one for one in team):
        raise ValueError("A team in the Arena has four different heroes")
    return json.dumps(team, ensure_ascii=False)


def read_team(text: str, empty: bool = False) -> tuple[str | None, ...] | None:
    """The four IDs, or None if this is no team. `empty`: whether places may be empty."""
    try:
        team = json.loads(text)
    except (ValueError, RecursionError):
        return None
    if not isinstance(team, list) or len(team) != TEAM:
        return None
    there = [one for one in team if one is not None]
    if (len(there) < TEAM and not empty or len(set(map(str, there))) != len(there)
            or not all(isinstance(one, str) and one for one in there)):
        return None
    return tuple(team)


def is_day(text: str) -> bool:
    try:
        return bool(_DAY.fullmatch(text)) and bool(date.fromisoformat(text))
    except ValueError:
        return False


def monday_of(day: date) -> str:
    """The week a day belongs to. When exactly the game's week turns is not known, so the
    calendar's is used and the page says "this week"."""
    return (day - timedelta(days=day.weekday())).isoformat()


class ArenaRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    # Battles on offence

    def add(self, profile_id: int, defence: Iterable[str], team: Iterable[str], won: bool,
            now: datetime | None = None) -> int:
        """Keep one battle. Returns its number, with which it can be taken back."""
        with self._db:
            return self._db.execute(
                "INSERT INTO arena_battles (profile_id, fought, defense, team, result) "
                "VALUES (?, ?, ?, ?, ?)",
                (profile_id, f"{now or datetime.now():%Y-%m-%d %H:%M}", key_of(defence),
                 key_of(team), WON if won else LOST)).lastrowid

    def remove(self, profile_id: int, battle: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM arena_battles WHERE profile_id = ? AND id = ?",
                             (profile_id, battle))

    def against(self, profile_id: int, defence: Sequence[str]) -> tuple[TeamRecord, ...]:
        """Every own team that met exactly these four, the newest first."""
        if len(set(defence)) != TEAM:
            return ()
        found: dict[tuple[str, ...], TeamRecord] = {}
        for number, fought, text, result in self._db.execute(
                "SELECT id, fought, team, result FROM arena_battles "
                "WHERE profile_id = ? AND defense = ? ORDER BY id DESC",
                (profile_id, key_of(defence))):
            team = read_team(text)
            if team is None:
                log.warning("An Arena result could not be read")
                continue
            won = result == WON
            old = found.get(team) or TeamRecord(team, 0, 0, fought, number, won)
            found[team] = TeamRecord(team, old.won + won, old.lost + (not won), old.last,
                                     old.newest, old.newest_won)
        return tuple(found.values())

    def attacks(self, profile_id: int, day: date) -> tuple[int, int]:
        """Won and lost on offence in the week of this day, as far as entered here."""
        monday = monday_of(day)
        after = (date.fromisoformat(monday) + timedelta(days=7)).isoformat()
        row = self._db.execute(
            "SELECT COUNT(*) FILTER (WHERE result = 'won'), "
            "COUNT(*) FILTER (WHERE result = 'lost') FROM arena_battles "
            "WHERE profile_id = ? AND fought >= ? AND fought < ?",
            (profile_id, monday, after)).fetchone()
        return row[0], row[1]

    def seen(self, profile_id: int, most: int = 40) -> tuple[str, ...]:
        """The heroes met most often in defences, to be offered first."""
        met: dict[str, int] = {}
        for (text,) in self._db.execute(
                "SELECT defense FROM arena_battles WHERE profile_id = ? "
                "ORDER BY id DESC LIMIT 300", (profile_id,)):
            for hero in read_team(text) or ():
                met[hero] = met.get(hero, 0) + 1
        return tuple(sorted(met, key=lambda hero: (-met[hero], hero))[:most])

    # The own Defense Team

    def defence(self, profile_id: int) -> tuple[str | None, ...]:
        """Front, Top, Bottom, Back; None where nobody was entered."""
        row = self._db.execute("SELECT team FROM arena_defenses WHERE profile_id = ?",
                               (profile_id,)).fetchone()
        return (read_team(row[0], empty=True) if row else None) or (None,) * TEAM

    def set_defence(self, profile_id: int, team: Sequence[str | None]) -> None:
        text = json.dumps(list(team), ensure_ascii=False)
        if read_team(text, empty=True) is None:
            raise ValueError("A Defense Team has four places and nobody twice")
        with self._db:
            self._db.execute(
                "INSERT INTO arena_defenses (profile_id, team) VALUES (?, ?) "
                "ON CONFLICT (profile_id) DO UPDATE SET team = excluded.team",
                (profile_id, text))

    def week(self, profile_id: int, day: date) -> Week | None:
        """What was said about the week of this day, or None if the question is still open."""
        row = self._db.execute(
            "SELECT week, won, lost FROM arena_weeks WHERE profile_id = ? AND week = ?",
            (profile_id, monday_of(day))).fetchone()
        return Week(*row) if row else None

    def weeks(self, profile_id: int) -> tuple[Week, ...]:
        """The weeks with numbers, the newest first."""
        return tuple(Week(*row) for row in self._db.execute(
            "SELECT week, won, lost FROM arena_weeks WHERE profile_id = ? AND won IS NOT NULL "
            "ORDER BY week DESC", (profile_id,)))

    def set_week(self, profile_id: int, day: date, won: int | None, lost: int | None) -> None:
        """Without numbers the question counts as left, until the next week."""
        with self._db:
            self._db.execute(
                "INSERT INTO arena_weeks (profile_id, week, won, lost) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (profile_id, week) DO UPDATE SET won = excluded.won, "
                "lost = excluded.lost", (profile_id, monday_of(day), won, lost))

    # The Attack Guide

    def guide(self, profile_id: int, defence: Sequence[str]) -> tuple[GuideEntry, ...]:
        """What the player entered about these four: the highest win rate first, as there."""
        if len(set(defence)) != TEAM:
            return ()
        return tuple(
            GuideEntry(number, entered, team, rate / 10, matches)
            for number, entered, text, rate, matches in self._db.execute(
                "SELECT id, entered, team, win_rate, matches FROM arena_guide "
                "WHERE profile_id = ? AND defense = ? ORDER BY win_rate DESC, matches DESC",
                (profile_id, key_of(defence)))
            if (team := read_team(text)) is not None)

    def enter_guide(self, profile_id: int, defence: Iterable[str], team: Iterable[str],
                    win_rate: float, matches: int, day: date | None = None) -> None:
        """The same team entered again takes the place of the older entry."""
        with self._db:
            self._db.execute(
                "INSERT INTO arena_guide (profile_id, entered, defense, team, win_rate, matches) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (profile_id, defense, team) DO UPDATE "
                "SET entered = excluded.entered, win_rate = excluded.win_rate, "
                "matches = excluded.matches",
                (profile_id, (day or date.today()).isoformat(), key_of(defence), key_of(team),
                 round(win_rate * 10), matches))

    def remove_guide(self, profile_id: int, entry: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM arena_guide WHERE profile_id = ? AND id = ?",
                             (profile_id, entry))
