"""How the players of a league build a hero: its sets and its Speed, as the publisher counts them.

What the figures mean, and how that was found out, is in docs/statistics.md. In short: each stat
comes as counts in ten ranges. The heroes counted without their gear stand together in the range of
the bare hero, and are taken out here. The first range also holds what is below it, the last one
what is above it, so of a very fast hero only "254 or more" is known.

One file for each league, beside the statistics, with the state before it. Nothing here uses the
internet (ingest/builds.py does) or touches the user's database.
"""

import json
import logging
import os
import re
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import CatalogError, write_safely
from draftiqe7.models.rta_stats import LEAGUES

SCHEMA_VERSION = 1
MAX_BYTES = 4 * 1024 * 1024
MAX_HEROES = 2000
MOST_COUNTED = 10**9
RANGES = 10
STATS = ("att", "def", "max_hp", "speed", "cri", "cri_dmg", "acc", "res")
# Where the ranges of Speed begin, from the script of the publisher's own page.
SPEED_EDGES = tuple(range(110, 255, 16))
SPEED_STEP = 16
FAST, SLOW = SPEED_EDGES[-1], SPEED_EDGES[1]  # from here on, and below this, nothing finer is known

# Gear only adds to these, so the bare hero stands in the lowest range that holds anybody.
_BARE_IN = ("att", "def", "max_hp", "speed")
STRAY = 0.01  # a range with less than this of all is a slip of the source, not the bare heroes
AGREE = 1.1  # two of the four stats have to give the same number of bare heroes, within 10%

ENOUGH = 100  # with fewer counted heroes nothing is said
USABLE = 35  # days after which a hero's figures no longer count as the present

# The sets by the names of the game. A code that is not here is shown without a name of its own.
SET_NAMES = {f"set_{code}": f"{name} Set" for code, name in {
    "max_hp": "Health", "att": "Attack", "cri": "Critical", "def": "Defense", "acc": "Hit",
    "speed": "Speed", "vampire": "Lifesteal", "cri_dmg": "Destruction", "res": "Resist",
    "immune": "Immunity", "counter": "Counter", "penetrate": "Penetration",
    "torrent": "Torrent", "scar": "Injury", "chase": "Pursuit", "might": "Fervor",
    "weak": "Weakening", "revenant": "Reversal", "revenge": "Revenge", "opener": "Warfare",
    "riposte": "Riposte", "shield": "Protection"}.items()}
_SET = re.compile(r"set_[a-z_]{1,30}")
_SEASON = re.compile(r"[a-z0-9_]{1,60}")
_HERO = re.compile(r"[a-z0-9]+:[a-z0-9-]{1,80}")

log = logging.getLogger(LOGGER_NAME)


@dataclass(frozen=True)
class SetUse:
    codes: tuple[str, ...]
    share: float  # of the heroes counted with their gear, 0 to 1
    win: float | None = None  # None: the publisher gives 0, which is no figure


@dataclass(frozen=True)
class HeroBuild:
    """The publisher's answer about one hero in one league. Without counts there was none."""

    hero: str
    asked: date  # by this PC's clock
    season: str = ""
    day: date | None = None  # of the figures
    counts: Mapping[str, tuple[int, ...]] = field(default_factory=dict)  # by STATS
    sets: tuple[SetUse, ...] = ()

    @property
    def speeds(self) -> "Speeds | None":
        """None: nothing can be said, for example because too few were counted."""
        bare = bare_heroes(self.counts)
        if bare is None:
            return None
        counts = list(self.counts["speed"])
        for place, count in enumerate(counts):
            taken = min(count, bare)
            counts[place], bare = count - taken, bare - taken
            if not bare:
                break
        found = Speeds(tuple(counts))
        return found if found.known >= ENOUGH else None


def check(build: HeroBuild) -> HeroBuild:
    """The same if it can be true. Raises CatalogError."""
    def whole(counts) -> bool:
        return (isinstance(counts, tuple) and len(counts) == RANGES
                and all(type(n) is int and 0 <= n <= MOST_COUNTED for n in counts))

    if not _HERO.fullmatch(build.hero):
        raise CatalogError("A build has a wrong hero")
    if not build.counts and not build.sets:
        return build  # the publisher had nothing
    if build.day is None or not _SEASON.fullmatch(build.season):
        raise CatalogError(f"The build of {build.hero} has no season or day")
    if set(build.counts) != set(STATS) or not all(map(whole, build.counts.values())):
        raise CatalogError(f"The stats of {build.hero} are not counted in ten ranges")
    # Effectiveness and Effect Resistance leave out those who have none.
    totals = {sum(build.counts[stat]) for stat in STATS[:-2]}
    if len(totals) != 1 or max(sum(build.counts[stat]) for stat in STATS[-2:]) > min(totals):
        raise CatalogError(f"The stats of {build.hero} do not add up to the same number")
    if not all(use.codes and len(use.codes) <= 6 and all(map(_SET.fullmatch, use.codes))
               and 0 <= use.share <= 1 and (use.win is None or 0 < use.win <= 1)
               for use in build.sets) or sum(use.share for use in build.sets) > 1.01:
        raise CatalogError(f"The sets of {build.hero} are no shares")
    return build


def _lowest(counts: tuple[int, ...]) -> tuple[int, int]:
    """The lowest range that holds more than a few strays, and how many stand up to there."""
    least, together = STRAY * sum(counts), 0
    for place, count in enumerate(counts):
        together += count
        if count and count >= least:
            return place, together
    return 0, 0


def bare_heroes(counts: Mapping[str, tuple[int, ...]]) -> int | None:
    """How many were counted without gear. None: it cannot be told.

    They all have the same stats, so they fill one range of each stat, and gear only adds to it.
    In three or four of the stats hardly anybody else is that low. One stat may lie at the border
    of two ranges and one may be shared with slow builds, so two that agree are enough.
    """
    if not counts:
        return None
    found = sorted(_lowest(counts[stat])[1] for stat in _BARE_IN)
    return next((less for less, more in zip(found, found[1:], strict=False)
                 if less and more <= less * AGREE), None)


def bare_speed_range(counts: Mapping[str, tuple[int, ...]]) -> int | None:
    """The place of the range the bare heroes stand in, to hold it against the base Speed."""
    return None if bare_heroes(counts) is None else _lowest(counts["speed"])[0]


def speed_range(speed: float) -> int:
    """The place of the range a Speed falls into."""
    return max(0, min(RANGES - 1, int((speed - SPEED_EDGES[0]) // SPEED_STEP)))


@dataclass(frozen=True)
class Speeds:
    """The Speed of the heroes counted with their gear."""

    counts: tuple[int, ...]

    @property
    def known(self) -> int:
        return sum(self.counts)

    def at(self, share: float) -> float | None:
        """The Speed that this share of them stays below. 0 and None stand for the open ends:
        somewhere below SLOW, and somewhere from FAST on."""
        left = share * self.known
        for place, count in enumerate(self.counts):
            if count and left <= count:
                if place == RANGES - 1:
                    return None
                return 0 if not place else SPEED_EDGES[place] + SPEED_STEP * left / count
            left -= count
        return None

    def above(self, speed: float) -> tuple[float, float]:
        """What share of them is faster, at least and at most. Within a range they are taken as
        spread evenly; at the open ends nothing is known, so there the two differ."""
        place = speed_range(speed)
        higher, here = sum(self.counts[place + 1:]), self.counts[place]
        if place in (0, RANGES - 1):
            return higher / self.known, (higher + here) / self.known
        share = (higher + here * (1 - (speed - SPEED_EDGES[place]) / SPEED_STEP)) / self.known
        return share, share

    @property
    def fast(self) -> float:
        """The share from FAST on, where the publisher's ranges end."""
        return self.counts[-1] / self.known

    @property
    def text(self) -> str:
        """The middle half of them, in words."""
        low, high = self.at(0.25), self.at(0.75)
        if low is None:
            return f"{FAST} or more"
        if high is None:
            return f"mostly {low:.0f} or more" if low else "anything"
        if not high:
            return f"mostly below {SLOW}"
        return (f"mostly {low:.0f} to {high:.0f}" if low else f"mostly below {high:.0f}")


# Files


def _to_dict(build: HeroBuild) -> dict:
    raw = {"asked": build.asked.isoformat()}
    if build.counts:
        raw |= {"season": build.season, "day": build.day.isoformat(),
                "counts": {stat: list(counts) for stat, counts in build.counts.items()},
                "sets": [[list(use.codes), use.share, use.win] for use in build.sets]}
    return raw


def _from_dict(hero: str, raw: dict) -> HeroBuild:
    asked = date.fromisoformat(raw["asked"])
    if "counts" not in raw:
        return check(HeroBuild(hero, asked))
    return check(HeroBuild(
        hero, asked, raw["season"], date.fromisoformat(raw["day"]),
        {stat: tuple(counts) for stat, counts in raw["counts"].items()},
        tuple(SetUse(tuple(codes), share, win) for codes, share, win in raw["sets"])))


def from_bytes(content: bytes, league: str) -> dict[str, HeroBuild]:
    """Everything or nothing. Raises CatalogError."""
    if len(content) > MAX_BYTES:
        raise CatalogError("The file of builds is too large")
    try:
        raw = json.loads(content.decode("utf-8"))
        if raw["schema_version"] != SCHEMA_VERSION or raw["league"] != league:
            raise CatalogError("The builds have another format or league")
        if len(raw["heroes"]) > MAX_HEROES:
            raise CatalogError("The builds have too many heroes")
        return {hero: _from_dict(hero, entry) for hero, entry in raw["heroes"].items()}
    except CatalogError:
        raise
    except (ArithmeticError, AttributeError, LookupError, RecursionError, TypeError,
            ValueError) as error:
        raise CatalogError(f"The file of builds is damaged ({type(error).__name__})") from error


class BuildStore:
    def __init__(self, folder: Path | None) -> None:
        """folder is the one of the statistics. Without one nothing is known."""
        self._folder = folder

    def _path(self, league: str, which: str = "") -> Path:
        if league not in LEAGUES:
            raise ValueError(league)
        return self._folder / f"builds-{league}{which}.json"

    def read(self, league: str) -> dict[str, HeroBuild]:
        """What is known. A damaged file is set aside and gives way to the state before it."""
        if self._folder is None:
            return {}
        for path in (self._path(league), self._path(league, ".before")):
            try:
                with path.open("rb") as file:
                    return from_bytes(file.read(MAX_BYTES + 1), league)
            except FileNotFoundError:
                continue
            except OSError:
                log.warning("%s could not be read", path.name, exc_info=True)
            except CatalogError as error:
                log.warning("%s refused: %s", path.name, error)
                with suppress(OSError):
                    os.replace(path, path.with_suffix(".damaged"))
        return {}

    def save(self, league: str, builds: Mapping[str, HeroBuild]) -> None:
        """All of them, or the file stays as it was. Raises CatalogError."""
        path = self._path(league)
        content = json.dumps({
            "schema_version": SCHEMA_VERSION, "league": league,
            "heroes": {hero: _to_dict(check(build)) for hero, build in builds.items()},
        }, separators=(",", ":"), allow_nan=False).encode("utf-8")
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            if path.exists():
                write_safely(self._path(league, ".before"), path.read_bytes())
            write_safely(path, content)
        except OSError as error:
            raise CatalogError("The builds could not be saved: "
                               f"{error.strerror or error}") from error

    def asked_on(self, day: date) -> int:
        """How many heroes this PC has asked about on a day, in all leagues."""
        return sum(build.asked == day for league in LEAGUES
                   if self._path(league).exists() or self._path(league, ".before").exists()
                   for build in self.read(league).values())


class BuildBook:
    """The builds on this PC. Reads a league's file when it is first asked, and after reload()."""

    def __init__(self, store: BuildStore, today: Callable[[], date] = date.today) -> None:
        self._store, self._today = store, today
        self.reload()

    def reload(self) -> None:
        self._leagues: dict[str, dict[str, HeroBuild]] = {}

    def all(self, league: str) -> Mapping[str, HeroBuild]:
        if league not in self._leagues:
            self._leagues[league] = self._store.read(league) if league in LEAGUES else {}
        return self._leagues[league]

    def of(self, hero: str, league: str | None) -> HeroBuild | None:
        """The figures of a hero if there are any of the present. Another league never stands in."""
        found = self.all(league).get(hero) if league else None
        fresh = found and found.day and (self._today() - found.day).days <= USABLE
        return found if fresh else None
