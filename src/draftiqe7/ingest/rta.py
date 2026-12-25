"""Turns outside RTA statistics into the app's own snapshots. See docs/statistics.md.

Two sources, kept apart: e7meta counts the matches of top players; Smilegate publishes
rates for each league without saying how many matches they rest on.

How it fits an update channel (M6): in the background, StatsUpdate.check() with a fetcher
made with download=rta.download, then install() what it returns; then the screen's own
thread calls StatsBook.reload(). Neither a screen nor the user's database is involved.
"""

import logging
import time
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from draftiqe7.ingest import fetch as _fetch
from draftiqe7.ingest.adapters import ALIASES
from draftiqe7.ingest.fetch import Fetcher, FetchError, Missing
from draftiqe7.ingest.merge import hero_id
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import CatalogError
from draftiqe7.models.rta_stats import (
    LEAGUES,
    TOP,
    HeroRates,
    HeroRecord,
    Meeting,
    Named,
    StatsSnapshot,
    Worn,
    check,
)
from draftiqe7.stats import StatsStore, group_name

_E7META = "https://raw.githubusercontent.com/Joordy18/e7meta/main/public/data/rta"
E7META_URL = f"{_E7META}/stats.json"
E7META_TABLE = f"{_E7META}/table.json"
E7META_BUILDS = f"{_E7META}/builds.json"

# The address behind the public page https://epic7.onstove.com/en/gg/herorecord. Only these
# two are used: which seasons there are, and one list per league. The page's lists of single
# players are never asked for.
OFFICIAL = "https://e7api.onstove.com/gameApi"
SEASONS_URL = f"{OFFICIAL}/getSeasonList?lang=en"
PAUSE = 3  # seconds between two requests to the official server

MOST_UNKNOWN = 0.1  # more unknown heroes than this means the format has changed
MOST_LOST = 0.5  # a season's list that shrinks by more than this is a fault, not news
# Ten heroes are picked in a match, two are banned and four of the others win. Each source
# is held against this, since a silent change of units would otherwise look like figures.
PICKS, PLAYED, WINS = 10, 8, 4
MOST_OFF = 0.05  # how far the totals of a source that counts may be off
MOST_DISAGREE = 0.02  # mean difference between pairs and the heroes' own win rates; now 0.0003
# Lists of the leagues add up to 3.4 to 5.5 picks; what they count as one is not stated.
LEAGUE_PICKS, LEAGUE_BANS, LEAGUE_WINS = (2, 10), (0.08, 0.4), (0.1, 0.9)
# What a source of another shape, or with something missing, leads to.
_BROKEN = (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError)

log = logging.getLogger(LOGGER_NAME)


def league_url(season_code: str, league: str) -> str:
    return f"{OFFICIAL}/getPopularHero?season_code={season_code}&grade_code={league}&lang=en"


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # then it counts as an error: only this one server was approved


def download(url: str) -> bytes:
    """For Fetcher(download=...): the official server answers only POST, as its page sends."""
    if not url.startswith(OFFICIAL):
        return _fetch._download(url)
    request = urllib.request.Request(
        url, data=b"", headers={"User-Agent": "hero-data-importer/1"})
    opener = urllib.request.build_opener(_NoRedirects)  # certificates are checked
    with opener.open(request, timeout=30) as answer:
        content = answer.read(_fetch.MAX_BYTES + 1)
    if len(content) > _fetch.MAX_BYTES:
        raise FetchError(f"Too large: {url}")
    return content


def _hero(code: str) -> str | None:
    """The hero ID, or None for a monster that some players field."""
    return None if code.startswith("m") else hero_id(ALIASES.get(code, code))


def _refuse_strangers(found: Iterable[str], known: frozenset[str]) -> None:
    found = set(found)
    strangers = found - known
    if len(strangers) > MOST_UNKNOWN * len(found):
        raise CatalogError(
            f"{len(strangers)} of {len(found)} heroes in the statistics are unknown, "
            f"such as {', '.join(sorted(strangers)[:3])}")


def _check_totals(raw: dict) -> None:
    """In the source's own entries, so that monsters count too."""
    for name, key, per_match in (("picks", "pick", PICKS), ("teams", "played", PLAYED),
                                 ("wins", "win", WINS)):
        found = sum(hero[key] for hero in raw["heroes"].values()) / raw["battles"]
        if abs(found / per_match - 1) > MOST_OFF:
            raise CatalogError(f"The {name} of e7meta add up to {found:.1f} per match instead "
                               f"of {per_match}; it may count differently now")


def _check_pairs(s: StatsSnapshot) -> None:
    """The gap of a pair is its win rate minus what the heroes' own let expect."""
    own = {hero: r.won / r.played for hero, r in s.heroes.items() if r.played}
    for table, sign in ((s.partners, 1), (s.enemies, -1)):
        off = [abs(m.win - m.gap - own[a] - sign * (own[b] - 0.5))
               for a, row in table.items() for b, m in row.items() if a in own and b in own]
        if off and sum(off) / len(off) > MOST_DISAGREE:
            raise CatalogError("The pairings of e7meta do not agree with the heroes' own win "
                               "rates; it may count differently now")


def _check_league(heroes: dict[str, HeroRates], league: str) -> None:
    picks = sum(r.pick for r in heroes.values())
    for name, found, (low, high) in (
            ("picks", picks, LEAGUE_PICKS),
            ("bans", sum(r.pick * r.ban for r in heroes.values()) / picks, LEAGUE_BANS),
            ("wins", sum(r.pick * r.win for r in heroes.values()) / picks, LEAGUE_WINS)):
        if not low <= found <= high:
            raise CatalogError(f"The {name} of {league.title()} add up to {found:.0%}, which "
                               "cannot be; Smilegate may count differently now")


def _table(raw: dict, side: str) -> dict[str, dict[str, Meeting]]:
    result: dict[str, dict[str, Meeting]] = {}
    for code, sides in raw.items():
        if (hero := _hero(code)) is None:
            continue
        row = result.setdefault(hero, {})
        for other, games, win, gap, _ in sides[side]:
            partner = _hero(other)
            # Two codes of one hero: the one with more matches says more.
            if partner and partner != hero and (partner not in row
                                                or row[partner].games < games):
                row[partner] = Meeting(games, round(win / 100, 5), round(gap / 100, 5))
    return result


def _worn(entry: dict, choices: str, codes: Callable[[dict], list[str]]) -> Worn:
    return Worn(entry["n"], tuple((tuple(codes(c)), c["n"]) for c in entry[choices]))


def e7meta_stats(fetch: Fetcher, hero_ids: frozenset[str]) -> StatsSnapshot:
    """Counts of the matches of leading players, from three files published together."""
    raw, table, builds = map(fetch.json, (E7META_URL, E7META_TABLE, E7META_BUILDS))
    try:
        _check_totals(raw)
        states = {(part["code"], part["updated"]) for part in (raw, table, builds)}
        if len(states) != 1 or table["battles"] != raw["battles"]:
            raise CatalogError("The files of e7meta are from different days; try again later")
        heroes: dict[str, HeroRecord] = {}
        for code, h in raw["heroes"].items():
            if (hero := _hero(code)) is None:
                continue
            record = HeroRecord(h["pick"], h["played"], h["win"], h["ban"], h["preban"],
                                h["first"])
            if hero in heroes:  # one hero under two codes
                record = HeroRecord(*(a + b for a, b in zip(heroes[hero], record, strict=True)))
            heroes[hero] = record
        worn = {hero: entry for code, entry in builds["heroes"].items()
                if (hero := _hero(code))}
        snapshot = StatsSnapshot(
            source="e7meta", season=raw["season"], season_code=raw["code"],
            players=f"{raw['players']:,} players: leaderboard leaders and their frequent opponents",
            since=date.fromisoformat(raw["since"]), until=date.fromisoformat(raw["until"]),
            battles=raw["battles"], heroes=heroes,
            partners=_table(table["heroes"], "with"), enemies=_table(table["heroes"], "versus"),
            sets={hero: _worn(entry["sets"], "combos", lambda c: c["sets"])
                  for hero, entry in worn.items()},
            artifacts={hero: _worn(entry["artifacts"], "top", lambda c: [c["code"]])
                       for hero, entry in worn.items()},
            names=builds["setNames"] | builds["artifactNames"],
        )
        check(snapshot)
        _check_pairs(snapshot)
    except CatalogError:
        raise
    except _BROKEN as error:
        raise CatalogError(f"e7meta has changed its format ({type(error).__name__})") from error
    _refuse_strangers(heroes, hero_ids)
    return snapshot


def official_season(fetch: Fetcher) -> tuple[str, str, date]:
    """Code, name and first day of the current season."""
    try:
        seasons = fetch.json(SEASONS_URL)["value"]["result_body"]
        now = next((s for s in seasons if s["is_now_season"] == 1),
                   max(seasons, key=lambda s: s["startDate"]))
        code, name = now["season_code"], now["name"]
        if not code.replace("_", "").isalnum():  # it becomes part of an address
            raise ValueError
        return code, name, date.fromisoformat(now["startDate"][:10])
    except _BROKEN as error:
        raise CatalogError("Smilegate's list of seasons has changed its format") from error


def _time(written: str) -> datetime | None:
    """The moment as Smilegate wrote it. It states no time zone, so nothing is converted; a
    value without a time of day is no time."""
    if len(written) <= 10:
        return None
    return datetime.fromisoformat(written).replace(tzinfo=None, microsecond=0)


def league_stats(fetch: Fetcher, season: tuple[str, str, date], league: str,
                 hero_ids: frozenset[str]) -> StatsSnapshot:
    """The published rates of one league. The page gives no number of matches."""
    if league not in LEAGUES:
        raise ValueError(league)
    code, name, since = season
    try:
        answer = fetch.json(league_url(code, league))
        entries = answer["value"]["result_body"]
        if not entries:
            raise CatalogError(f"Smilegate has no figures for {league.title()} yet")
        heroes: dict[str, HeroRates] = {}
        named: dict[str, Named] = {}
        for entry in entries:
            if (entry["seasonCode"], entry["seasonTierCode"]) != (code, league):
                raise CatalogError("Smilegate answered for another season or league")
            hero, pick = _hero(entry["hero_code"]), entry["pick_rate"] / 100
            # The page leaves out heroes whose share rounds to nothing. Of one hero under two
            # codes, the entry with more picks counts: without numbers they cannot be joined.
            if hero is None or pick <= 0 or hero in heroes and heroes[hero].pick >= pick:
                continue
            heroes[hero] = HeroRates(*(round(share, 6) for share in (
                pick, entry["win_rate"] / 100, entry["ban_rate"] / 100)))
            named[hero] = Named(*(
                tuple(h for other in entry[side] if (h := _hero(other)))
                for side in ("with_heroes", "hard_heroes")))
        if heroes:
            _check_league(heroes, league)
        times = [_time(entry["regDate"]) for entry in entries]
        snapshot = check(StatsSnapshot(
            source="smilegate", season=name, season_code=code, group=league,
            players=f"Players in {league.title()} league", since=since,
            until=max(date.fromisoformat(entry["regDate"][:10]) for entry in entries),
            stamp=max((t for t in times if t), default=None),
            battles=None, heroes=heroes, named=named))
    except CatalogError:
        raise
    except _BROKEN as error:
        raise CatalogError(
            f"Smilegate's figures have changed their format ({type(error).__name__})") from error
    _refuse_strangers(heroes, hero_ids)
    return snapshot


@dataclass(frozen=True)
class Outcome:
    snapshots: tuple[StatsSnapshot, ...] = ()  # new ones, checked but not yet stored
    unchanged: tuple[str, ...] = ()  # groups whose newest figures are already here
    problems: dict[str, str] = field(default_factory=dict)  # group and the plain reason
    stamp: datetime | None = None  # the latest time Smilegate gave, also for what is not new

    @property
    def ok(self) -> bool:
        """Everything that was asked for is here or was already here."""
        return not self.problems

    @property
    def version(self) -> str | None:
        """The newest day covered by what is new."""
        return max((s.until.isoformat() for s in self.snapshots), default=None)

    @property
    def text(self) -> str:
        said = []
        if self.snapshots:
            said.append(f"New statistics for {_names(s.group for s in self.snapshots)}")
        if self.unchanged:
            said.append(f"No newer figures for {_names(self.unchanged)}")
        # One reason often holds for several leagues, such as no connection.
        reasons: dict[str, list[str]] = {}
        for group, reason in self.problems.items():
            reasons.setdefault(reason, []).append(group)
        said += [f"Not updated: {_names(groups)} ({reason})" for reason, groups in reasons.items()]
        return ". ".join(said) + "." if said else "Nothing was asked for."


def _names(groups: Iterable[str]) -> str:
    return ", ".join(map(group_name, groups))


def _plain(error: FetchError) -> str:
    """For the player. The address and the server's answer go to the log only."""
    log.warning("Statistics could not be fetched: %s", error)
    return ("the source refused or no longer has these figures" if isinstance(error, Missing)
            else "the source could not be reached or read")


class StatsUpdate:
    def __init__(self, store: StatsStore, hero_ids: frozenset[str],
                 groups: Iterable[str] = (TOP, *LEAGUES),
                 pause: Callable[[float], None] = time.sleep) -> None:
        """pause may raise to cancel; it runs between the requests to Smilegate."""
        self._store = store
        self._hero_ids = hero_ids
        self._groups = tuple(groups)
        self._pause = pause

    def check(self, fetch: Fetcher, today: date, probe: str | None = None) -> Outcome:
        """Ask the sources. Writes nothing. One source failing does not stop the other.

        With probe, a league, only Smilegate is asked, and that league first: the others
        are asked only if its figures have moved. So a look during the day costs two requests.
        """
        if not self._hero_ids:
            return Outcome(problems=dict.fromkeys(self._groups, "hero data is needed first"))
        new, unchanged, problems, stamps = [], [], {}, []

        def take(group: str, read: Callable[[], StatsSnapshot]) -> bool:
            """Whether the server answered."""
            try:
                snapshot = read()
                if snapshot.stamp:
                    stamps.append(snapshot.stamp)
                if self._is_new(snapshot, today):
                    new.append(snapshot)
                else:
                    unchanged.append(group)
            except CatalogError as error:
                problems[group] = str(error)
            except FetchError as error:
                problems[group] = _plain(error)
                return False
            return True

        if TOP in self._groups and probe is None:
            take(TOP, lambda: e7meta_stats(fetch, self._hero_ids))
        leagues = [group for group in self._groups if group != TOP]
        if probe in leagues:
            leagues.sort(key=lambda group: group != probe)
        if leagues:
            try:
                season = official_season(fetch)
            except (FetchError, CatalogError) as error:
                reason = _plain(error) if isinstance(error, FetchError) else str(error)
                problems |= dict.fromkeys(leagues, reason)
                leagues = []
        while leagues:
            self._pause(PAUSE)
            league = leagues.pop(0)
            if not take(league, lambda: league_stats(fetch, season, league, self._hero_ids)):
                # A server that refuses or fails is not asked again for the others.
                problems |= dict.fromkeys(leagues, problems[league])
                break
            if league == probe and league in unchanged:
                break
        return Outcome(tuple(new), tuple(unchanged), problems, max(stamps, default=None))

    def _is_new(self, snapshot: StatsSnapshot, today: date) -> bool:
        if snapshot.until > today + timedelta(days=1):  # one day for time zones
            raise CatalogError("The figures are dated in the future")
        last = self._store.newest(snapshot.group, snapshot.season_code)
        if last is None:
            return True
        # Of one day, only a later time is news. A stored file without a time counts as
        # earlier, which fills the time in once.
        later = snapshot.stamp is not None and (last.stamp is None or snapshot.stamp > last.stamp)
        if snapshot.until < last.until or snapshot.until == last.until and not later:
            return False
        if len(snapshot.heroes) < len(last.heroes) * MOST_LOST:
            raise CatalogError(f"only {len(snapshot.heroes)} heroes instead of "
                               f"{len(last.heroes)}; the earlier figures are kept")
        if last.counted and snapshot.battles < last.battles:
            raise CatalogError("fewer matches than before; the earlier figures are kept")
        return True

    def install(self, outcome: Outcome) -> None:
        """Store what check() found. Raises CatalogError; earlier figures stay."""
        self._store.save(outcome.snapshots)
