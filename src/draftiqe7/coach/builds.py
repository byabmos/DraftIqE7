"""How a hero is usually built, and whether it is usually faster than one of the player's.

Everything here is counted by others: the publisher's figures of the player's league, and for the
sets, where the publisher's list does not hold them, those of the top players. It says what is
usual among many. How the one opponent of this match built the hero nobody knows, so no
line here says it.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date

from draftiqe7.models.rta_stats import TOP
from draftiqe7.stats.book import Scope, StatsBook, group_name
from draftiqe7.stats.builds import FAST, SET_NAMES, HeroBuild, Speeds

COMMON = 0.1  # a build is named from this share on
MOST_NAMED = 3
WHOLE = 0.5  # the publisher's list of five is used if it covers so much; else it is not whole
MOSTLY = 0.6  # one build is the usual one from here on; below it several are
USUALLY, CAN_BE = 0.5, 0.2  # from when on a hero is called faster, and "can be" faster
# What a set says about how the hero is played, only where that is beyond doubt.
MEANS = {"Speed Set": "fast", "Counter Set": "strikes back"}
SAME_PLAYER = ("A player counts again in every battle. How this opponent built the hero is not "
               "known.")


@dataclass(frozen=True)
class Build:
    sets: tuple[str, ...]  # by the names of the game
    share: float

    @property
    def text(self) -> str:
        means = [MEANS[name] for name in dict.fromkeys(self.sets) if name in MEANS]
        return f"{' + '.join(self.sets)} {self.share:.0%}" + (
            f" ({', '.join(means)})" if means else "")


@dataclass(frozen=True)
class Usual:
    """Several builds stay several."""

    hero: str
    builds: tuple[Build, ...] = ()  # the most common first
    of: str = ""  # whose sets: a league or the top players
    speeds: Speeds | None = None
    league: str = ""  # whose Speed
    day: date | None = None  # of the Speed

    @property
    def text(self) -> str:
        """For one line: "Counter Set + Immunity Set 54% (strikes back). Speed mostly ..."."""
        said = []
        if self.builds:
            said.append(", ".join(build.text for build in self.builds))
        if self.speeds:
            said.append(f"Speed {self.speeds.text}")
        return ". ".join(said) + "." if said else ""

    @property
    def origin(self) -> str:
        said = []
        if self.speeds:
            said.append(f"Speed: {self.league}, counted {self.speeds.known:,} times until "
                        f"{self.day}; \"mostly\" is the middle half")
        if self.builds:
            said.append(f"Sets: {self.of}")
        return ". ".join(said) + "." if said else ""


@dataclass(frozen=True)
class Faster:
    """How many of an enemy hero are faster than one of the player's own."""

    enemy: str
    least: float  # the share that surely is
    most: float  # and that may be: above 254 the publisher does not count finer
    sample: int
    league: str
    day: date

    @property
    def usually(self) -> bool:
        return self.least >= USUALLY

    @property
    def can_be(self) -> bool:
        return self.most >= CAN_BE

    @property
    def often(self) -> str:
        """"7 of 10", never more exact than such figures are."""
        return f"{round(10 * (self.least if self.least >= CAN_BE else self.most))} of 10"

    @property
    def why(self) -> str:
        return f"{self.league}, counted {self.sample:,} times until {self.day}."


@dataclass(frozen=True)
class Likely:
    """Which build it probably is in this team."""

    builds: tuple[Build, ...]
    text: str  # empty if nothing is known


class Builds:
    """The usual builds for one draft: those of the player's league."""

    def __init__(self, stats: StatsBook | None, league: str | None,
                 name: Callable[[str], str]) -> None:
        self._stats, self._league, self.name = stats, league, name
        self._found: dict[str, Usual] = {}

    def usual(self, hero: str) -> Usual:
        """Without anything known it is empty, and so is its text."""
        if hero not in self._found:
            self._found[hero] = self._read(hero)
        return self._found[hero]

    def _read(self, hero: str) -> Usual:
        if self._stats is None:
            return Usual(hero)
        found = self._stats.builds.of(hero, self._league)
        league = group_name(self._league) if self._league else ""
        builds, of = _common(_sets(found)), league
        if not builds:
            top = self._stats.hero(hero, Scope(TOP))
            fresh = top is not None and self._stats.freshness(Scope(TOP)).usable
            builds, of = _common([Build(one.names, one.figure.value) for one in top.sets]
                                 if fresh else ()), group_name(TOP)
        speeds = found.speeds if found else None
        return Usual(hero, builds, of if builds else "", speeds, league if speeds else "",
                     found.day if speeds else None)

    def faster(self, speed: int, enemy: str) -> Faster | None:
        """How many of this enemy hero are faster than the Speed of an own one. None: unknown."""
        usual = self.usual(enemy)
        if usual.speeds is None:
            return None
        least, most = usual.speeds.above(speed)
        return Faster(enemy, least, most, usual.speeds.known, usual.league, usual.day)

    def likely(self, hero: str, team: Iterable[str] = (), slot: int | None = None) -> Likely:
        """Which build is the likelier one beside these teammates and in this pick.

        Nobody publishes builds by teammates or by pick, so today both change nothing: one build
        that most use is called usual, and otherwise all stay possible. Signs that tell
        them apart join here.
        """
        builds = self.usual(hero).builds
        if not builds:
            return Likely((), "")
        if builds[0].share >= MOSTLY or len(builds) == 1:
            return Likely(builds[:1], f"Usually {builds[0].text}.")
        said = "Both are common" if len(builds) == 2 else "All of these are common"
        return Likely(builds, f"{said}: {', '.join(build.text for build in builds)}.")

    # In words

    def start(self, own: str, speed: int, enemies: Iterable[str]) -> tuple[str, str]:
        """Who of the enemies is usually faster than this own hero, or can be, and the figures
        that rests on."""
        enemies = list(enemies)
        found = [faster for enemy in enemies if (faster := self.faster(speed, enemy))]
        found.sort(key=lambda faster: (-faster.least, -faster.most, faster.enemy))
        if named := [faster for faster in found if faster.usually][:2]:
            who = " and ".join(f"{self.name(f.enemy)} ({f.often})" for f in named)
            text = (f"{who} {'is' if len(named) == 1 else 'are'} usually faster than your "
                    f"{self.name(own)}.")
        elif named := [faster for faster in found if faster.can_be][:1]:
            first = named[0]
            text = (f"{self.name(first.enemy)} can be faster: {first.often} have {FAST} Speed or "
                    "more." if first.least < first.most else
                    f"{self.name(first.enemy)} can be faster than your {self.name(own)} "
                    f"({first.often}).")
        elif found and len(found) == len(enemies):
            text, named = f"Theirs are usually slower than your {self.name(own)}.", found
        else:
            return "", ""
        return text, " ".join((f"Your {self.name(own)} has {speed} Speed.",
                               *(f"{self.name(f.enemy)}: {f.why}" for f in named), SAME_PLAYER))


def _sets(found: HeroBuild | None) -> list[Build]:
    """What the publisher lists, without the entries that have no win rate: they are single
    heroes, and its list puts them first, so that the common builds often are pushed out."""
    listed = [use for use in found.sets if use.win is not None] if found else []
    if sum(use.share for use in listed) < WHOLE:
        return []
    return [Build(tuple(SET_NAMES.get(code, "Unknown set") for code in use.codes), use.share)
            for use in listed]


def _common(builds: Iterable[Build]) -> tuple[Build, ...]:
    found = sorted((b for b in builds if b.share >= COMMON), key=lambda b: (-b.share, b.sets))
    return tuple(found[:MOST_NAMED])
