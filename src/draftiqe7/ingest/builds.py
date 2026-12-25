"""Asks the publisher how a league builds its heroes. See docs/statistics.md.

The address is the one behind the page of a single hero under
https://epic7.onstove.com/en/gg/herorecord. It answers for one hero at a time, so only a few are
asked each day: the most picked first, then the rest in turn.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from draftiqe7.ingest.fetch import Fetcher, FetchError
from draftiqe7.ingest.rta import OFFICIAL, PAUSE, official_season
from draftiqe7.models.hero import CatalogError
from draftiqe7.stats.builds import (
    STATS,
    HeroBuild,
    SetUse,
    bare_speed_range,
    check,
    speed_range,
)

A_DAY = 30  # heroes asked about in a day on one PC, whatever the league
OFTEN = 100  # so many of the most picked are asked about again soonest
AGAIN, AGAIN_OTHERS = 7, 28  # days until then, and for all others
MOST_BROKEN = 3  # in a row: then the format has changed, and nobody else is asked about
MOST_LOST = 0.5  # figures of a season only grow; this much less than before is a fault
AWAKENED = 20  # more Speed than its base value a bare hero has at most, by awakening and imprint

_CODE = re.compile(r"c\d{4}")
_BROKEN = (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError)


def build_url(code: str, season_code: str, league: str) -> str:
    return (f"{OFFICIAL}/getHeroAnalysis?hero_code={code}&season_code={season_code}"
            f"&grade_code={league}&lang=en")


def read_build(raw: dict, hero: str, season_code: str, league: str, asked: date,
               base_speed: float | None = None, last: HeroBuild | None = None) -> HeroBuild:
    """One answer, checked. Raises CatalogError if it cannot be right."""
    code = hero.partition(":")[2]
    try:
        body = raw["value"]["result_body"]
        if raw["code"] != 0:
            raise CatalogError(f"The publisher refused to answer about {hero}")
        if not body or not body["abillity"]:  # the publisher's own spelling
            return HeroBuild(hero, asked)
        if (body["heroCode"], body["seasonCode"], body["seasonTierCode"]) != (
                code, season_code, league):
            raise CatalogError("The publisher answered about another hero, season or league")
        build = check(HeroBuild(
            hero, asked, season_code, date.fromisoformat(body["regDate"][:10]),
            {stat: tuple(int(n) for n in body["abillity"][stat].split(",")) for stat in STATS},
            tuple(SetUse(tuple(one["equip_list"]), round(one["rate"] / 100, 6),
                         round(one["win_rate"] / 100, 6) or None)
                  for one in body["equip"] or ())))
    except CatalogError:
        raise
    except _BROKEN as error:
        raise CatalogError(
            f"The publisher's builds have changed their format ({type(error).__name__})") from error
    if build.day > asked + timedelta(days=1):  # one day for time zones
        raise CatalogError(f"The build of {hero} is dated in the future")
    # The ranges themselves are not in the answer. If the publisher moved them, the bare heroes
    # would no longer stand where their base Speed belongs.
    there = bare_speed_range(build.counts)
    if there is not None and base_speed and not (
            speed_range(base_speed) <= there <= speed_range(base_speed + AWAKENED)):
        raise CatalogError(f"The Speed of {hero} without gear does not fit its base Speed")
    if last and last.counts and last.season == build.season and (
            build.day < last.day or _counted(build) < MOST_LOST * _counted(last)):
        raise CatalogError(f"The build of {hero} is older or rests on fewer battles than before")
    return build


def _counted(build: HeroBuild) -> int:
    return sum(build.counts["att"])


def in_turn(popular: Sequence[str], heroes: Iterable[str], known: Mapping[str, HeroBuild],
            today: date) -> list[str]:
    """Whom to ask about, the most urgent first: often picked and never asked, then often picked
    and asked long ago, then the others in the same way."""
    order = {hero: place for place, hero in enumerate(dict.fromkeys((*popular, *sorted(heroes))))}
    often = set(popular[:OFTEN])
    due = []
    for hero in set(order) & set(heroes):
        if not _CODE.fullmatch(hero.partition(":")[2]):
            continue
        waited = (today - known[hero].asked).days if hero in known else None
        if waited is None or waited < 0 or waited >= (AGAIN if hero in often else AGAIN_OTHERS):
            due.append((hero not in often, waited is not None, -(waited or 0), order[hero], hero))
    return [entry[-1] for entry in sorted(due)]


@dataclass(frozen=True)
class Read:
    """What was asked. A broken answer leaves the earlier build, asked again later."""

    builds: dict[str, HeroBuild] = field(default_factory=dict)
    new: tuple[str, ...] = ()  # heroes with new figures
    broken: dict[str, str] = field(default_factory=dict)  # hero and the reason
    stopped: str = ""  # why the others were not asked


def read_builds(fetch: Fetcher, league: str, wanted: Sequence[str],
                known: Mapping[str, HeroBuild], today: date,
                base_speeds: Mapping[str, float], pause: Callable[[float], None],
                keep: Callable[[Read], None] = lambda read: None) -> Read:
    """Ask about these heroes, one after the other, 3 seconds apart. Writes nothing itself.

    Raises FetchError or CatalogError if already the season is not known. `keep` is told of
    everything so far when the work is broken off by `pause`.
    """
    season = official_season(fetch)[0]
    builds, new, broken, stopped, in_a_row = {}, [], {}, "", 0
    try:
        for hero in wanted:
            pause(PAUSE)
            last = known.get(hero)
            try:
                raw = fetch.json(build_url(hero.partition(":")[2], season, league))
                build = read_build(raw, hero, season, league, today, base_speeds.get(hero), last)
            except FetchError:  # a server that refuses or fails is not asked about the others
                stopped = "the publisher's service could not be reached or refused to answer"
                break
            except CatalogError as error:
                broken[hero] = str(error)
                builds[hero] = _asked(last, hero, today)
                in_a_row += 1
                if in_a_row == MOST_BROKEN:
                    stopped = str(error)
                    break
                continue
            in_a_row = 0
            # A season that has just begun says less than the end of the one before, whose
            # figures count until they are too old.
            thin = last is not None and last.speeds is not None and build.speeds is None
            if build.counts and not (thin and last.season != build.season):
                new.append(hero)
                builds[hero] = build
            else:
                builds[hero] = _asked(last, hero, today)
    except BaseException:
        keep(Read(builds, tuple(new), broken))
        raise
    return Read(builds, tuple(new), broken, stopped)


def _asked(last: HeroBuild | None, hero: str, today: date) -> HeroBuild:
    return HeroBuild(hero, today, last.season, last.day, last.counts, last.sets) if last else (
        HeroBuild(hero, today))
