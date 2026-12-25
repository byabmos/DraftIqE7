"""How a hero is usually built, and whether it is usually faster than one of the player's.

Everything here is counted by others: the publisher's figures of the player's league, and for the
sets, where the publisher's list does not hold them, those of the top players. It says what is
usual among many. How the one opponent of this match built the hero nobody knows, so no
line here says it.
"""

from collections.abc import Callable, Iterable, Mapping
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
class Sign:
    """A hint of a written guide which build it is. It is no count, and says so."""

    set: str  # by the name of the game
    beside: frozenset[str]  # any of these in the same team
    why: str
    source: str
    read_on: date


# Only signs that tell two counted builds apart and that somebody has written down. Most hints
# found on 2026-12-25 name only the usual build, an Artifact or a place, which nobody can see.
SIGNS: Mapping[str, tuple[Sign, ...]] = {
    "e7:c2007": (Sign(  # Arbiter Vildred beside Conqueror Lilias, Briar Witch Iseria, Ran, Lua
        "Speed Set", frozenset({"e7:c2089", "e7:c2024", "e7:c1118", "e7:c1126"}),
        "fast behind an opener", "https://e7baron.com/guides/arbiter-vildred-build-guide",
        date(2026, 12, 25)),),
}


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
    def open(self) -> bool:
        """Whether both are so fast that the publisher does not tell them apart."""
        return self.least < CAN_BE <= self.most and self.least < self.most

    @property
    def often(self) -> str:
        """"7 of 10", never more exact than such figures are."""
        return f"{round(10 * (self.most if self.open else self.least))} of 10"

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
                 name: Callable[[str], str],
                 signs: Mapping[str, tuple[Sign, ...]] = SIGNS) -> None:
        self._stats, self._league, self.name, self._signs = stats, league, name, signs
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

        Nobody counts builds by teammates or by pick. So one build that most use is called
        usual, a sign of a guide only adds "maybe" to a build that is common anyway, and
        otherwise all stay possible. The pick changes nothing yet.
        """
        builds = self.usual(hero).builds
        if not builds:
            return Likely((), "")
        if builds[0].share >= MOSTLY or len(builds) == 1:
            return Likely(builds[:1], f"Usually {builds[0].text}.")
        said = "Both are common" if len(builds) == 2 else "All of these are common"
        said = f"{said}: {', '.join(build.text for build in builds)}."
        team = set(team)
        for sign in self._signs.get(hero, ()):
            if (beside := sorted(sign.beside & team)) and (
                    hinted := [build for build in builds if sign.set in build.sets]):
                rest = tuple(build for build in builds if build not in hinted)
                return Likely((*hinted, *rest), f"{said} Beside {self.name(beside[0])} maybe the "
                              f"{sign.set}: {sign.why}, says a guide.")
        return Likely(builds, said)

    # In words

    def start(self, own: str, speed: int, enemies: Iterable[str]) -> tuple[str, str]:
        """Who of the enemies is usually faster than this own hero, or can be, and the figures
        that rests on."""
        enemies = list(enemies)
        found = [faster for enemy in enemies if (faster := self.faster(speed, enemy))]
        found.sort(key=lambda faster: (-faster.least, -faster.most, faster.enemy))

        def than(others: Iterable[str]) -> str:
            return "yours" if own in others else f"your {self.name(own)}"

        def who(enemy: str) -> str:
            return f"Their {self.name(enemy)}" if enemy == own else self.name(enemy)

        if named := [faster for faster in found if faster.usually][:2]:
            text = (" and ".join(f"{who(f.enemy)} ({f.often})" for f in named)
                    + f" {'is' if len(named) == 1 else 'are'} usually faster than "
                    + than(f.enemy for f in named) + ".")
        elif named := [faster for faster in found if faster.can_be][:1]:
            first = named[0]
            text = f"{who(first.enemy)} can be faster than {than([first.enemy])}" + (
                f", which has {speed}: {first.often} have {FAST} Speed or more."
                if first.open else f" ({first.often}).")
        elif found and len(found) == len(enemies):
            text, named = f"Theirs are usually slower than your {self.name(own)}.", found
        else:
            return "", ""
        return text, " ".join((f"Your {self.name(own)} has {speed} Speed.",
                               *(f"{self.name(f.enemy)}: {f.why}" for f in named), SAME_PLAYER))

    def beside_others(self, hero: str, speed: int | None) -> str:
        """How the player's own hero stands beside the same hero of others: everybody brings
        it fully awakened with all skills enhanced, so the gear makes the difference."""
        found = self.faster(speed, hero) if speed else None
        if found is None:
            return ""
        if found.open:
            return f"Yours has {speed} Speed; {found.often} of others have {FAST} or more."
        return (f"Yours has {speed} Speed; that of others is faster in "
                f"{found.often} cases.")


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
