"""Looking statistics up. Every figure carries its scope, and unknown is None.

The coach (M10, M11) and the screen use this. A figure never comes from another group
than the one asked for: top players do not stand in for a league, nor one league for
another. Lookups are prepared once per snapshot, so a whole draft's worth is instant.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from draftiqe7.models.rta_stats import GROUPS, TOP, HeroRates, HeroRecord, Meeting, StatsSnapshot
from draftiqe7.stats.builds import BuildBook, BuildStore
from draftiqe7.stats.store import StatsStore

MIN_GAMES = 100  # below this a hero's win or ban rate is not worth showing
MIN_TOGETHER = 30  # the source itself publishes no pairing below this
RARE = 0.01  # without a number of matches, a hero picked less often is called rarely picked
NOTABLE = 1.96  # standard errors beyond which chance alone hardly explains a change
CURRENT_DAYS, OLD_DAYS = 3, 14  # both sources publish daily
GAP_DAYS = 8  # older history is kept weekly, so only a longer silence is a gap
_Z = 1.96  # for 95%
SOURCES = {"e7meta": "e7meta", "smilegate": "Smilegate, Hero Analysis"}


def group_name(group: str) -> str:
    return "Top players" if group == TOP else group.capitalize()


@dataclass(frozen=True)
class Scope:
    """Whose matches, and when."""

    group: str = TOP  # TOP or one of LEAGUES
    season: str | None = None  # its code; None: the newest one stored

    def __post_init__(self) -> None:
        if self.group not in GROUPS:
            raise ValueError(f"Unknown group: {self.group}")


@dataclass(frozen=True)
class Origin:
    """Where figures come from. Shown with every figure."""

    source: str
    group: str
    season: str
    season_code: str
    players: str
    since: date
    until: date
    battles: int | None  # None: the source does not say
    stamp: datetime | None = None  # as the source wrote it, without a time zone

    @property
    def source_name(self) -> str:
        return SOURCES.get(self.source, self.source)


@dataclass(frozen=True)
class Figure:
    """One share from 0 to 1."""

    value: float
    sample: int | None  # what it is a share of; None: the source does not say
    interval: tuple[float, float] | None  # 95%, chance alone; None without a sample
    origin: Origin

    @property
    def date(self) -> date:
        return self.origin.until

    @property
    def source(self) -> str:
        return self.origin.source

    @property
    def players(self) -> str:
        return self.origin.players


@dataclass(frozen=True)
class Share:
    """One hero in a ranking."""

    hero: str
    figure: Figure


@dataclass(frozen=True)
class Common:
    """Sets or an artifact, with how many of the known teams had it."""

    names: tuple[str, ...]
    figure: Figure


@dataclass(frozen=True)
class PairStats:
    """Two heroes in one team, or against each other. The win rate is the first one's."""

    hero: str
    other: str
    win: Figure
    gap: float  # the source's: above or below what both heroes' own win rates let expect

    @property
    def clear(self) -> bool:
        """Whether the gap is larger than chance alone explains."""
        low, high = self.win.interval
        return abs(self.gap) > (high - low) / 2


@dataclass(frozen=True)
class HeroStats:
    """What is known about one hero in one scope. None: not published, or too few matches."""

    hero: str
    origin: Origin
    pick: Figure  # share of matches in which it was picked; see docs for Smilegate's
    win: Figure | None
    ban: Figure | None  # of its picks, how often it was banned afterwards
    preban: Figure | None
    first: Figure | None  # share of matches in which it was the very first pick
    played: int | None  # matches behind the win rate, also when they are too few
    good_with: tuple[str, ...] = ()  # named by the source without any figure
    weak_against: tuple[str, ...] = ()
    sets: tuple[Common, ...] = ()
    artifacts: tuple[Common, ...] = ()

    @property
    def evidence(self) -> bool:
        """Whether the win rate rests on a known and sufficient number of matches.

        Advice (M10) may build on it only then. A league's rates come without any number.
        """
        return self.win is not None and self.win.sample is not None \
            and self.win.sample >= MIN_GAMES

    @property
    def rare(self) -> bool:
        """The win rate may rest on a handful of matches, and nobody can tell."""
        return self.pick.sample is None and self.pick.value < RARE


class Measure(StrEnum):
    """What heroes can be ranked by. Pick rate is popularity, never strength."""

    PICK = "pick"
    PREBAN = "preban"
    FIRST = "first"
    BAN = "ban"
    WIN = "win"


@dataclass(frozen=True)
class TrendPoint:
    day: date
    figure: Figure | None  # None: nothing known that day


@dataclass(frozen=True)
class Trend:
    """One figure in snapshots that may be compared. Each counts from the season's start."""

    points: tuple[TrendPoint, ...]

    def gap_after(self, index: int) -> bool:
        """Whether the line must break between this point and the next."""
        a, b = self.points[index:index + 2]
        return a.figure is None or b.figure is None or (b.day - a.day).days > GAP_DAYS


@dataclass(frozen=True)
class Change:
    """One hero's figure in an earlier and the newest comparable snapshot."""

    hero: str
    before: Figure
    now: Figure

    @property
    def points(self) -> float:
        return self.now.value - self.before.value

    @property
    def clear(self) -> bool | None:
        """Whether it is larger than chance alone explains. None: nobody can tell.

        The later figure contains the earlier matches, so those since then are compared
        with those before.
        """
        a, b = self.before, self.now
        if a.sample is None or b.sample is None or b.sample <= a.sample:
            return None
        hits, more = a.value * a.sample, b.sample - a.sample
        since = (b.value * b.sample - hits) / more
        both = b.value * (1 - b.value) * (1 / a.sample + 1 / more)
        return abs(since - a.value) > NOTABLE * both ** 0.5


class Age(StrEnum):
    CURRENT = "current"
    OVERDUE = "overdue"  # a daily source has brought nothing new for days
    OLD = "old"
    MISSING = "missing"
    FUTURE = "future"  # this PC's clock, or the source, is wrong


@dataclass(frozen=True)
class Freshness:
    age: Age
    days: int | None
    past_season: bool = False

    @property
    def usable(self) -> bool:
        """Whether advice may treat the figures as the present state of the game."""
        return self.age in (Age.CURRENT, Age.OVERDUE) and not self.past_season

    @property
    def text(self) -> str:
        if self.age is Age.MISSING:
            return "No figures on this PC"
        ago = {0: "today", 1: "1 day ago"}.get(self.days, f"{self.days} days ago")
        said = {
            Age.CURRENT: f"Up to date ({ago})",
            Age.OVERDUE: f"Update overdue: the newest figures are {self.days} days old",
            Age.OLD: f"Out of date: {self.days} days old",
            Age.FUTURE: "Dated in the future: check this PC's date",
        }[self.age]
        return f"Past season. {said}" if self.past_season else said


def interval(hits: int, total: int) -> tuple[float, float]:
    """Wilson's 95% interval. It stays within 0 and 1, and is honest for few matches."""
    share, z2 = hits / total, _Z * _Z
    middle = (share + z2 / (2 * total)) / (1 + z2 / total)
    half = _Z * (share * (1 - share) / total + z2 / (4 * total * total)) ** 0.5 / (1 + z2 / total)
    return max(0.0, middle - half), min(1.0, middle + half)


def origin_of(s: StatsSnapshot) -> Origin:
    return Origin(s.source, s.group, s.season, s.season_code, s.players, s.since, s.until,
                  s.battles, s.stamp)


def comparable(a: StatsSnapshot, b: StatsSnapshot) -> bool:
    """Same source, players, season and first day; then the later one contains the earlier."""
    if (a.source, a.group, a.season_code, a.since, a.counted) != (
            b.source, b.group, b.season_code, b.since, b.counted):
        return False
    first, last = sorted((a, b), key=lambda s: s.until)
    return not a.counted or first.battles <= last.battles


class _Page:
    """One snapshot, with its answers prepared as they are asked for."""

    def __init__(self, snapshot: StatsSnapshot) -> None:
        self.snapshot = snapshot
        self.origin = origin_of(snapshot)
        self._heroes: dict[str, HeroStats | None] = {}
        self._rankings: dict[Measure, tuple[Share, ...] | None] = {}

    def _count(self, hits: int, total: int) -> Figure:
        return Figure(hits / total, total, interval(hits, total), self.origin)

    def _rate(self, value: float) -> Figure:
        return Figure(value, None, None, self.origin)

    def hero(self, hero: str) -> HeroStats | None:
        if hero not in self._heroes:
            record = self.snapshot.heroes.get(hero)
            self._heroes[hero] = None if record is None else self._build(hero, record)
        return self._heroes[hero]

    def _build(self, hero: str, r: HeroRecord | HeroRates) -> HeroStats:
        s = self.snapshot
        if isinstance(r, HeroRates):
            named = s.named.get(hero)
            return HeroStats(hero, self.origin, self._rate(r.pick), self._rate(r.win),
                             self._rate(r.ban), None, None, None,
                             *(named if named else ((), ())))
        return HeroStats(
            hero, self.origin, self._count(r.picked, s.battles),
            self._count(r.won, r.played) if r.played >= MIN_GAMES else None,
            self._count(r.banned, r.picked) if r.picked >= MIN_GAMES else None,
            self._count(r.prebanned, s.battles), self._count(r.first, s.battles), r.played,
            sets=self._common(s.sets.get(hero)), artifacts=self._common(s.artifacts.get(hero)))

    def _common(self, worn) -> tuple[Common, ...]:
        if worn is None or worn.known < MIN_TOGETHER:
            return ()
        names = self.snapshot.names
        return tuple(Common(tuple(names.get(code, code) for code in codes),
                            self._count(teams, worn.known)) for codes, teams in worn.choices)

    def ranking(self, measure: Measure) -> tuple[Share, ...] | None:
        """None if the source does not publish this figure, or no number of matches for it.

        Without that number, a hero who won 8 of 9 matches would lead a list of win rates.
        """
        if measure in (Measure.WIN, Measure.BAN) and not self.snapshot.counted:
            return None
        if measure not in self._rankings:
            known, found = False, []
            for hero in self.snapshot.heroes:
                stats = self.hero(hero)
                figure = getattr(stats, measure)
                known |= figure is not None or stats.pick.sample is not None
                if figure and figure.value:
                    found.append(Share(hero, figure))
            found.sort(key=lambda share: (-share.figure.value, share.hero))
            self._rankings[measure] = tuple(found) if known else None
        return self._rankings[measure]

    def average(self) -> Figure | None:
        """The win rate of all heroes together, each counting as often as it played."""
        s = self.snapshot
        if s.counted:
            played = sum(r.played for r in s.heroes.values())
            won = sum(r.won for r in s.heroes.values())
        else:
            played = sum(r.pick * (1 - r.ban) for r in s.heroes.values())
            won = sum(r.pick * (1 - r.ban) * r.win for r in s.heroes.values())
        if not played:
            return None
        # Teams of a match win and lose together, so an interval would claim too much.
        return Figure(min(1.0, won / played), played if s.counted else None, None, self.origin)

    def pair(self, hero: str, other: str, table) -> PairStats | None:
        found: Meeting | None = table.get(hero, {}).get(other)
        if found is None or found.games < MIN_TOGETHER:
            return None
        win = Figure(found.win, found.games, interval(found.win * found.games, found.games),
                     self.origin)
        return PairStats(hero, other, win, found.gap)

    def pairs(self, hero: str, table) -> tuple[PairStats, ...]:
        found = [p for other in table.get(hero, {}) if (p := self.pair(hero, other, table))]
        return tuple(sorted(found, key=lambda p: (-p.win.sample, p.other)))


class StatsBook:
    """All statistics on this PC. Reads files only when first asked, and after reload()."""

    def __init__(self, store: StatsStore, today: Callable[[], date] = date.today) -> None:
        self._store = store
        self._today = today
        self.builds = BuildBook(BuildStore(store.folder), today)  # how heroes are built
        self.reload()

    def reload(self) -> None:
        """Use what an update has just stored. Files refused before are no longer news."""
        self._store.problems.clear()
        self.builds.reload()
        self._days = self._store.days()
        self._pages: dict[tuple[str, str], _Page | None] = {}
        self._history: dict[tuple[str, str], list[_Page]] = {}

    @property
    def problems(self) -> dict[str, str]:
        """Files that had to be refused, and why."""
        return dict(self._store.problems)

    def groups(self) -> tuple[str, ...]:
        """Those with any figures on this PC."""
        stored = {group for group, _ in self._days}
        return tuple(group for group in GROUPS if group in stored)

    def seasons(self, group: str) -> tuple[Origin, ...]:
        """The seasons stored for a group, newest first."""
        codes = sorted((code for g, code in self._days if g == group),
                       key=lambda code: self._days[group, code][-1], reverse=True)
        return tuple(page.origin for code in codes if (page := self._stored(group, code)))

    def _stored(self, group: str, season: str) -> _Page | None:
        key = group, season
        if key not in self._pages:
            snapshot = self._store.newest(*key)
            self._pages[key] = _Page(snapshot) if snapshot else None
        return self._pages[key]

    def _page(self, scope: Scope) -> _Page | None:
        if scope.season is not None:
            return (self._stored(scope.group, scope.season)
                    if (scope.group, scope.season) in self._days else None)
        codes = [code for group, code in self._days if group == scope.group]
        for code in sorted(codes, key=lambda c: self._days[scope.group, c][-1], reverse=True):
            if page := self._stored(scope.group, code):
                return page
        return None

    def origin(self, scope: Scope) -> Origin | None:
        page = self._page(scope)
        return page.origin if page else None

    def looked(self, group: str) -> datetime | None:
        """When this group's source was last asked and answered, by this PC's clock."""
        try:
            return datetime.fromisoformat(self._store.looks()["groups"][group])
        except (KeyError, TypeError, ValueError):
            return None

    def freshness(self, scope: Scope) -> Freshness:
        origin = self.origin(scope)
        if origin is None:
            return Freshness(Age.MISSING, None)
        days = (self._today() - origin.until).days
        age = (Age.FUTURE if days < -1 else Age.CURRENT if days <= CURRENT_DAYS
               else Age.OVERDUE if days <= OLD_DAYS else Age.OLD)
        # Another group may already have figures of a newer season.
        newer = any(
            page.origin.since > origin.since for (group, code), stored in self._days.items()
            if code != origin.season_code and stored[-1] > origin.until
            and (page := self._stored(group, code)))
        return Freshness(age, max(days, 0), newer)

    def average(self, scope: Scope) -> Figure | None:
        """What a hero of average success wins in this group. Not 50% in every league:
        the players of a high league mostly win, those of a low one mostly lose.
        """
        page = self._page(scope)
        return page.average() if page else None

    def hero(self, hero_id: str, scope: Scope) -> HeroStats | None:
        page = self._page(scope)
        return page.hero(hero_id) if page else None

    def pair(self, a: str, b: str, scope: Scope) -> PairStats | None:
        """Both in one team. The win rate is the team's."""
        page = self._page(scope)
        return page.pair(a, b, page.snapshot.partners) if page else None

    def matchup(self, hero: str, enemy: str, scope: Scope) -> PairStats | None:
        """Against each other. The win rate is the first hero's."""
        page = self._page(scope)
        return page.pair(hero, enemy, page.snapshot.enemies) if page else None

    def partners(self, hero: str, scope: Scope) -> tuple[PairStats, ...]:
        """All published partners, most matches first."""
        page = self._page(scope)
        return page.pairs(hero, page.snapshot.partners) if page else ()

    def matchups(self, hero: str, scope: Scope) -> tuple[PairStats, ...]:
        page = self._page(scope)
        return page.pairs(hero, page.snapshot.enemies) if page else ()

    def ranking(self, measure: Measure, scope: Scope) -> tuple[Share, ...] | None:
        """Heroes by one figure, highest first. None: not collected, or nothing to judge it by."""
        page = self._page(scope)
        return page.ranking(Measure(measure)) if page else None

    def top_prebans(self, scope: Scope, most: int = 10) -> tuple[Share, ...] | None:
        """The most pre-banned heroes, or None where that is not published."""
        found = self.ranking(Measure.PREBAN, scope)
        return None if found is None else found[:most]

    def heroes_covering(self, share: float, scope: Scope) -> tuple[str, ...] | None:
        """The fewest heroes that together make up this share of all picks."""
        if not 0 < share <= 1:
            raise ValueError("The share must be above 0 and at most 1")
        found = self.ranking(Measure.PICK, scope)
        if not found:
            return None
        wanted = share * sum(entry.figure.value for entry in found)
        heroes, sofar = [], 0.0
        for entry in found:
            heroes.append(entry.hero)
            sofar += entry.figure.value
            if sofar >= wanted - 1e-9:
                break
        return tuple(heroes)

    def _comparable(self, scope: Scope) -> list[_Page]:
        page = self._page(scope)
        if page is None:
            return []
        newest = page.snapshot
        key = newest.group, newest.season_code
        if key not in self._history:
            self._history[key] = [
                _Page(s) for s in self._store.history(*key) if comparable(s, newest)]
        return self._history[key]

    def trend(self, hero_id: str, measure: Measure, scope: Scope) -> Trend:
        """Without anything to compare, a trend of one point or none."""
        points = []
        for page in self._comparable(scope):
            stats = page.hero(hero_id)
            points.append(TrendPoint(page.origin.until, stats and getattr(stats, measure)))
        return Trend(tuple(points))

    def changes(self, measure: Measure, scope: Scope, days: int = 7) -> tuple[Change, ...] | None:
        """What moved most since the last comparable snapshot at least this many days older.

        None: there is nothing to compare with yet, or the figure is not published.
        """
        history = self._comparable(scope)
        now = self.ranking(measure, scope)
        if not history or now is None:
            return None
        last = history[-1].origin.until
        earlier = [page for page in history if (last - page.origin.until).days >= days]
        if not earlier:
            return None
        before = earlier[-1]
        found = [Change(entry.hero, old, entry.figure) for entry in now
                 if (stats := before.hero(entry.hero)) and (old := getattr(stats, measure))]
        return tuple(sorted(found, key=lambda c: (-abs(c.points), c.hero)))
