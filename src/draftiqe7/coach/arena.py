"""A team of four against a fixed defence in the Arena: what the skill texts, the elements and
the base stats say, and nothing else.

There are no public results of attacking teams, and World Arena is another game with other
teams, so its figures are not used here. The player's own battles against the very same defence
are counted and said with their number. Nothing in this module may be called a chance to win.
Both sides are fought by the computer (Auto): nobody aims, waits for a moment or uses Soulburn.
docs/arena.md says what is known about the mode.
"""

import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import combinations

from draftiqe7.calc.formulas import effective_health
from draftiqe7.coach.battle import ELEMENTS, beats, strong_element, weak_element
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.evidence import listed
from draftiqe7.coach.model import Point, Spot
from draftiqe7.coach.passives import (
    Reaction,
    forbids_revival,
    makes_immortal,
    revives,
    sentences,
    set_off,
    strikes_back,
    when_attacked,
)
from draftiqe7.coach.places import _read as named_places
from draftiqe7.coach.places import aims_in_front, place
from draftiqe7.coach.roles import HIGH, Role, RoleFinding, RoleReader, _stat
from draftiqe7.coach.shape import NEEDS, WANTED, Roles
from draftiqe7.models.hero import Hero, Skill
from draftiqe7.roster import Playstyle

TEAM = 4
TRIED = 22  # how many of the best single heroes are combined, to stay quick
LOOKED_AT = 2500  # fours for whom it is worked out who hits whom
TEAMS = 3  # the best one, and others with at least DIFFERENT heroes changed
DIFFERENT = 2
ANSWER, LACK, LINK, STYLE = 3, 4, 1, 1  # what each counts; a team without damage is no team
STRONG, MOST_BY_ITSELF, ONE_SIDED = 7, 5, 2  # for a defence; see Arena.defend
# On Auto: a sturdy hero who draws the first hits; the first to fall is the only one of its kind;
# the first one my team hits gets stronger by it. And the share left of what needs its moment.
BAIT, ALONE, FED, HALF = 2, 2, 1, 0.5
MOST_SET_OFF = 2  # for one hero, from what all enemies do; and the same against it
STRONGER = 6  # reactions from this weight on make a hero stronger; below it is only hard to beat
HITS = {Role.DAMAGE, Role.BRUISER}
SPOTS = (Spot.FRONT, Spot.TOP, Spot.BOTTOM, Spot.BACK)  # the order in which places are given
TELLING = 3  # own battles from which on "3 of 4" is said; fewer are only counted


def _says(hero: Hero, pattern: str, without: str = "") -> bool:
    return any(re.search(pattern, text) and not (without and re.search(without, text))
               for _, _, text in sentences(hero))


def _strips(hero: Hero) -> bool:
    return _says(hero, r"\bdispel\w* [^.,]*\bbuffs?\b[^.]*", without=(
        r"\bdispel\w* [^.,]*\bbuffs? (?:granted to|from) (?:the caster|allies|all allies)"))


@dataclass(frozen=True)
class Danger:
    """Something this defence can do, and who of one's own takes it away."""

    text: str  # with {who}
    several: str  # the same of more than one hero
    does: Callable[[Hero], bool]
    answers: Callable[[Hero], bool]
    how: str  # how the answer is said, with {who} for the enemies
    # Whose own rule for all heroes takes it from the others of the defence.
    spoils: Callable[[Hero], bool] = lambda hero: False


def _forbids_counters(hero: Hero) -> bool:
    return _says(hero, r"\ball heroes except for the caster cannot counterattack")


def _forbids_immortality(hero: Hero) -> bool:
    return _says(hero, r"\ball heroes [^.]*\bcannot be granted immortality")


DANGERS = (
    Danger("{who} can revive others.", "{who} can revive others.", revives,
           lambda hero: forbids_revival(hero, False), "stops the revival by {who}",
           lambda hero: forbids_revival(hero, True)),
    Danger("{who} grants Immortality.", "{who} grant Immortality.", makes_immortal,
           lambda hero: _forbids_immortality(hero) or _strips(hero),
           "can take away the Immortality from {who}", _forbids_immortality),
    Danger("{who} counterattacks.", "{who} counterattack.", strikes_back, _forbids_counters,
           "stops the counterattacks of {who}", _forbids_counters),
    Danger("{who} heals the team.", "{who} heal the team.", lambda hero: False, lambda hero: _says(
        hero, r"\bunhealable\b|\bunable to be healed\b"), "can stop the healing of {who}"),
)
HEALING = DANGERS[-1]  # who heals is known from the roles, not from one pattern


# What Auto makes of a hero

_FOR_SOULBURN = re.compile(r"\b(?:using|uses?|for|activate\w*) (?:a |the )?(?:caster's )?(?:first )?"
                           r"soulburn\b|\bwhen soul is \d+", re.IGNORECASE)
_BY_ITSELF = re.compile(r"\s*(?:when\b|while\b|upon\b|at the (?:start|end|moment)\b|"
                        r"after (?:being|an? (?:ally|enemy)|someone)\b)", re.IGNORECASE)


def without_soulburn(hero: Hero) -> Hero:
    """The hero as Auto plays it: whatever waits for a Soulburn or for Soul never happens."""
    if not any(skill.soulburn or _FOR_SOULBURN.search(skill.description or "")
               for skill in hero.skills or ()):
        return hero
    return replace(hero, skills=tuple(replace(skill, soulburn=None, description=" ".join(
        part for part in re.split(r"(?<=[.!])\s+|\n", skill.description)
        if not _FOR_SOULBURN.search(part)) if skill.description else skill.description)
        for skill in hero.skills))


def _waits(skill: Skill) -> bool:
    """Whether it is used on a turn of its own, whenever it is ready. The basic skill is used
    all the time, and what begins with "When ..." needs nobody."""
    return (skill.slot > 1 and not skill.passive and bool(skill.cooldown or skill.slot == 3)
            and not _BY_ITSELF.match(skill.description or ""))


class _AutoReader(RoleReader):
    """The same reader, with the few heroes changed whom Soulburn is for."""

    def __init__(self, reader: RoleReader) -> None:
        self._sorted, self._plain, self._found = reader._sorted, reader, {}
        self.heroes = {key: without_soulburn(hero) for key, hero in reader.heroes.items()}

    def of(self, hero_id: str) -> tuple[RoleFinding, ...]:
        if (hero := self.heroes.get(hero_id)) is None or hero is self._plain.heroes[hero_id]:
            return self._plain.of(hero_id)
        return super().of(hero_id)


@dataclass(frozen=True)
class Own:
    """The player's own battles with one team against exactly this defence."""

    team: tuple[str, ...]
    won: int
    lost: int

    @property
    def said(self) -> str:
        """What happened, always with the numbers. It says nothing about the next battle."""
        battles = self.won + self.lost
        if battles < TELLING:
            return (f"Against this defense with this team: {self.won} won, {self.lost} lost. "
                    "So few battles say little.")
        if not self.won:
            return f"Against this defense you lost all {battles} battles with this team."
        return f"Against this defense you won {self.won} of {battles} with this team."


@dataclass(frozen=True)
class Member:
    hero: str
    why: tuple[str, ...]  # the strongest first; empty: it only completes the team


@dataclass(frozen=True)
class ArenaTeam:
    members: tuple[Member, ...]
    lacks: tuple[str, ...]  # what no one in it brings
    places: tuple[tuple[Spot, Point], ...]
    own: Own | None = None  # if the player has fought this defence with it
    first: Point | None = None  # whom the others probably hit first, and why
    bait: bool = False  # that is good: it is sturdy, and its element draws them
    alone: bool = False  # that is bad: nobody else brings what it brings
    target: Point | None = None  # whom this team probably hits first


@dataclass(frozen=True)
class ArenaAdvice:
    teams: tuple[ArenaTeam, ...]  # the best first
    dangers: tuple[tuple[str, tuple[str, ...]], ...]  # each with one's own heroes who answer it
    stronger: tuple[Point, ...]  # who of the defence gains by being hit, by its own skill
    tough: tuple[Point, ...] = ()  # and who is hard to bring down
    places: tuple[tuple[Spot, Point], ...] = ()  # what skills say about where they stand
    nothing: str = ""  # why there is no team


def _different(teams: Iterable[tuple[str, ...]]) -> list[tuple[str, ...]]:
    """The first few that are real alternatives to each other."""
    chosen: list[tuple[str, ...]] = []
    for team in teams:
        if all(len(set(team) - set(other)) >= DIFFERENT for other in chosen):
            chosen.append(team)
            if len(chosen) == TEAMS:
                break
    return chosen


class Arena:
    def __init__(self, reader: RoleReader, roles: Roles) -> None:
        self.roles = roles  # the coach's own, to see whether these are still the ones
        self._reader = _AutoReader(reader)
        self._roles = Roles(self._reader, roles._library)
        self._both = self._roles.interplay
        self._can: dict[tuple[int, str], float] = {}
        self._alone: dict[str, Hero] = {}
        self._shares: dict[Callable, float] = {}

    @classmethod
    def of(cls, coach: Coach) -> "Arena":
        """With what the coach of the drafts has read from the skill texts, and nothing of
        its statistics."""
        return cls(coach._reader, coach.roles)

    def advise(self, places: Sequence[str | None], pool: Iterable[str],
               styles: Iterable[Playstyle] = (), own: Iterable[Own] = ()) -> ArenaAdvice:
        """`places`: the defenders as they stand, Front, Top, Bottom, Back; None where nobody was
        entered yet. `pool`: the player's geared heroes. The same hero may stand on both sides.
        `own`: the player's battles against exactly this defence. A team of the pool that won
        at least as often as it lost comes first, the best record before the others; any other
        keeps its place and carries its record. Heroes the data does not have are passed over."""
        heroes: Mapping[str, Hero] = self._reader.heroes
        own, theirs = tuple(own), self._known(places)
        mine = [one for one in sorted(set(pool)) if one in heroes]
        dangers = self._dangers(theirs)
        said = (self.answered(places, mine), *self._when_hit(theirs), self._where(places))
        if not any(places):
            return ArenaAdvice((), (), (), nothing="Enter the heroes of the defense.")
        if len(mine) < TEAM:
            return ArenaAdvice((), *said, "You need four heroes marked Ready.")
        wanted = {role for style in styles for role in WANTED.get(style, ())}
        front = heroes.get(places[0])
        judged = {one: self._judged(one, theirs, dangers, wanted, front) for one in mine}
        auto = _Auto(self, theirs, mine, judged)
        best = sorted(mine, key=lambda one: (-judged[one][0], heroes[one].name))[:TRIED]
        best = self._with_every_need(best, mine, judged)
        best += [one for one in sorted(auto.baits, key=lambda one: (-judged[one][0], one))
                 if one not in best][:2]
        before = sorted((one for one in own if one.won and one.won >= one.lost
                         and set(one.team) <= set(mine)),
                        key=lambda one: (one.lost - one.won, -one.won, one.team))
        chosen = _different((*(one.team for one in before),
                             *self._ranked(best, judged, auto.worth, _Auto.SWING)))
        return ArenaAdvice(tuple(self._team(team, theirs, judged, own, auto)
                                 for team in chosen), *said)

    def _known(self, team: Iterable[str | None]) -> tuple[Hero, ...]:
        heroes = self._reader.heroes
        return tuple(heroes[one] for one in dict.fromkeys(team) if one in heroes)

    def answered(self, defence: Iterable[str | None], by: Iterable[str]
                 ) -> tuple[tuple[str, tuple[str, ...]], ...]:
        """What is dangerous in this defence, and who of these heroes answers it."""
        theirs, by = self._known(defence), [one for one in by if one in self._reader.heroes]
        return tuple(((danger.several if who[1:] else danger.text).format(
            who=listed(h.name for h in who)), tuple(
            one for one in by if self._answers(danger, one)))
            for danger, who in self._dangers(theirs))

    def judge(self, team: Iterable[str], places: Sequence[str | None], own: Iterable[Own] = ()
              ) -> ArenaTeam:
        """The same about four heroes the player has chosen, geared or not."""
        heroes = self._reader.heroes
        theirs, front = self._known(places), heroes.get(places[0]) if places else None
        dangers, team = self._dangers(theirs), tuple(one for one in team if one in heroes)
        judged = {one: self._judged(one, theirs, dangers, set(), front) for one in team}
        return self._team(team, theirs, judged, own, _Auto(self, theirs, team, judged))

    # Who hits whom on Auto

    def _hitters(self, side: Iterable[Hero]) -> tuple[Hero, ...]:
        """Those whose damage matters, or everybody if nobody is known for it."""
        side = tuple(side)
        return tuple(h for h in side if self._roles.set(h.id) & HITS) or side

    def _sturdy(self, hero: Hero) -> bool:
        return Role.TANK in self._roles.set(hero.id) or all(
            self._reader.at_least(hero, stat, HIGH) for stat in ("Health", "Defense"))

    def _when_hit(self, theirs: Iterable[Hero]) -> tuple[tuple[Point, ...], tuple[Point, ...]]:
        """Who of the defence gets stronger by being hit, and who is only hard to bring down.
        On Auto nobody can leave them alone."""
        stronger, tough = [], []
        for hero in theirs:
            for reaction in when_attacked(hero)[:1]:
                (stronger if reaction.weight >= STRONGER else tough).append(Point(
                    hero.id, reaction.text.format(enemy=hero.name), True, reaction.why))
        return tuple(stronger), tuple(tough)

    def _where(self, places: Sequence[str | None]) -> tuple[tuple[Spot, Point], ...]:
        """What skills of the defenders say about a place, for those who stand there. Nothing
        else about places is sure."""
        heroes, found = self._reader.heroes, []
        at = {spot: heroes[one] for spot, one in zip(SPOTS, places, strict=False)
              if one in heroes}
        for spot, hero in at.items():
            for says in named_places(hero):
                if says.own and says.worth > 0 and says.spot is not spot and not any(
                        other.own and other.spot is spot and other.worth > 0
                        for other in named_places(hero)):
                    found.append((spot, Point(hero.id, f"{says.text}, so not here", True,
                                              says.why)))
                elif says.own and says.spot is spot:
                    found.append((spot, Point(hero.id, says.text, True, says.why)))
                elif not says.own and says.spot in at and at[says.spot] is not hero:
                    found.append((says.spot, Point(at[says.spot].id, says.text, True, says.why)))
            if aimed := aims_in_front(hero):
                found.append((spot, Point(hero.id, f"skill {aimed[0]} hits whoever stands in "
                                          "your Front", True, f"Skill {aimed[0]}: {aimed[1]}")))
        return tuple(dict.fromkeys(found))

    # A Defense Team of one's own

    def defend(self, pool: Iterable[str], styles: Iterable[Playstyle] = ()
               ) -> tuple[ArenaTeam, ...]:
        """Up to three teams to leave behind as a defence, the best first; none with fewer than
        four heroes. Nobody plays it, so what counts is what happens by itself: passives that
        answer an attack, revival, Immortality, healing. And no attacker of one element should
        have the better of three. A judgement from skill texts, never held against results."""
        mine = [one for one in sorted(set(pool)) if one in self._reader.heroes]
        if len(mine) < TEAM:
            return ()
        wanted = {role for style in styles for role in WANTED.get(style, ())}
        judged = {one: self._guards(one, wanted) for one in mine}
        best = sorted(mine, key=lambda one: (-judged[one][0], self._reader.heroes[one].name))
        best = self._with_every_need(best[:TRIED], mine, judged)
        auto = _Auto(self, (), mine, judged)
        return tuple(self._team(team, (), judged, (), auto) for team in _different(self._ranked(
            best, judged, lambda team: auto.worth(team) - self._one_sided(team),
            _Auto.SWING + 2 * ONE_SIDED)))

    def guard(self, team: Iterable[str]) -> ArenaTeam:
        """The same about four heroes the player has chosen for the defence."""
        team = tuple(one for one in team if one in self._reader.heroes)
        judged = {one: self._guards(one, set()) for one in team}
        return self._team(team, (), judged, (), _Auto(self, (), team, judged))

    def _guards(self, one: str, wanted: set[Role]
                ) -> tuple[float, tuple[str, ...], dict[int, float]]:
        """What a hero does in a defence without anybody playing it, and why."""
        hero, said = self._reader.heroes[one], []
        for reaction in when_attacked(hero)[:1]:
            said.append((2 if reaction.weight >= STRONG else 1, self._told(reaction, hero)))
        for reaction in set_off(hero):
            if points := self._common(reaction):
                said.append((points, self._told(reaction, hero)))
        if share := self._share(revives, hero):
            said.append((2 * share, "can revive others"))
        if share := self._share(makes_immortal, hero):
            said.append((share, "grants Immortality"))
        if any(finding.heals for finding in self._roles.of(one)):
            said.append((1, "heals the team"))
        said.sort(key=lambda entry: -entry[0])
        points = min(MOST_BY_ITSELF, sum(points for points, _ in said))
        return (points + STYLE * bool(self._roles.set(one) & wanted),
                tuple(text for _, text in said), {})

    def _share(self, does: Callable[[Hero], bool], hero: Hero) -> float:
        """1 for what happens by itself, HALF for what Auto does whenever a skill is ready,
        whether it is the moment or not, 0 for what the hero cannot do."""
        if not does(hero):
            return 0.0
        if hero.id not in self._alone:
            self._alone[hero.id] = replace(hero, skills=tuple(
                skill for skill in hero.skills or () if not _waits(skill)))
        return 1.0 if does(self._alone[hero.id]) else HALF

    @staticmethod
    def _told(reaction: Reaction, hero: Hero) -> str:
        return reaction.text.format(enemy=hero.name, mine="an attacker").rstrip(".")

    def _common(self, reaction: Reaction) -> int:
        """Nobody knows who attacks. So a passive counts by how many of all heroes set it off:
        2 for a third of them, 1 for a tenth, else nothing."""
        if reaction.needs is None:
            return 1
        if reaction.needs not in self._shares:
            heroes = self._reader.heroes.values()
            self._shares[reaction.needs] = sum(
                bool(reaction.needs(hero)) for hero in heroes) / max(1, len(heroes))
        share = self._shares[reaction.needs]
        return 2 if share >= 1 / 3 else 1 if share >= 0.1 else 0

    def _one_sided(self, team: tuple[str, ...]) -> float:
        """What it costs that attackers of one element would have the better of three or four."""
        heroes = [self._reader.heroes[one] for one in team]
        weakest = max((sum(beats(element, hero.element) for hero in heroes)
                       for element in ELEMENTS), default=0)
        return ONE_SIDED * max(0, weakest - 2)

    # The defence of the opponent

    def _dangers(self, theirs: tuple[Hero, ...]) -> list[tuple[Danger, tuple[Hero, ...]]]:
        found = [(danger, tuple(hero for hero in theirs if (
            any(f.heals for f in self._roles.of(hero.id)) if danger is HEALING
            else danger.does(hero)) and not any(
                other is not hero and danger.spoils(other) for other in theirs)))
            for danger in DANGERS]
        return [(danger, who) for danger, who in found if who]

    def _answers(self, danger: Danger, hero: str) -> float:
        key = DANGERS.index(danger), hero
        if key not in self._can:
            self._can[key] = self._share(danger.answers, self._reader.heroes[hero])
        return self._can[key]

    # One hero against it

    def _judged(self, one: str, theirs: tuple[Hero, ...],
                dangers: list[tuple[Danger, tuple[Hero, ...]]], wanted: set[Role],
                front: Hero | None) -> tuple[float, tuple[str, ...], dict[int, float]]:
        """What it adds by itself, why, and how well it answers which danger. `front`: who
        stands there on the other side."""
        hero, roles = self._reader.heroes[one], self._roles.set(one)
        said: list[tuple[float, str]] = []
        answers = {}
        for n, (danger, who) in enumerate(dangers):
            if share := self._answers(danger, one):
                # A danger that waits for its moment is only half of one, as is such an answer.
                answers[n] = share * max(self._share(danger.does, enemy) or 1 for enemy in who)
                said.append((ANSWER * answers[n], danger.how.format(
                    who=listed(h.name for h in who))))
        points = 0.0
        if roles & HITS:
            good = [h.name for h in theirs if strong_element(hero, h)]
            bad = [h.name for h in theirs if weak_element(hero, h)]
            points += len(good) - len(bad)
            if good:
                said.append((len(good), f"has the better element against {listed(good)}"))
            if front is not None and front.id != one and aims_in_front(hero):
                if strong_element(hero, front):  # the only aim there is on Auto
                    points += 1
                    said.append((1, f"always hits their Front, {front.name}, and has the better "
                                 "element"))
                points -= weak_element(hero, front)
        helped = hurt = 0
        for enemy in theirs:
            if enemy.id == one:
                continue
            # What a rule for all heroes forbids is one of the dangers already.
            if (link := self._both.reacts(one, enemy.id)) and link.points < 2:
                helped += link.points
                said.append((link.points, link.text.rstrip(".")))
            if link := self._both.reacts(enemy.id, one):
                hurt += link.points
        # A passive that four enemies set off is not four times as good.
        points += min(MOST_SET_OFF, helped) - min(MOST_SET_OFF, hurt)
        points += STYLE * bool(roles & wanted)
        said.sort(key=lambda entry: -entry[0])
        return points, tuple(text for _, text in said), answers

    def _with_every_need(self, best: list[str], mine: list[str], judged: Mapping) -> list[str]:
        """The best few might all deal damage or answer nothing, so the two best for each need
        and for each danger are tried too."""
        for need in NEEDS:
            able = [one for one in mine if self._roles.set(one) & set(need.roles)]
            able.sort(key=lambda one: -judged[one][0])
            best += [one for one in able[:2] if one not in best]
        for danger in {n for one in mine for n in judged[one][2]}:
            able = sorted((one for one in mine if danger in judged[one][2]),
                          key=lambda one: (-judged[one][2][danger], -judged[one][0], one))
            best += [one for one in able[:2] if one not in best]
        return best

    # Four together

    def _lacks(self, team: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(need.name for need in NEEDS
                     if not any(self._roles.set(one) & set(need.roles) for one in team))

    def _ranked(self, heroes: list[str], judged: Mapping,
                more: Callable[[tuple[str, ...]], float], swing: float) -> list[tuple[str, ...]]:
        """All fours of these heroes, the best first. There are thousands, so what two heroes do
        for each other and who meets which need is looked up once. `more` is slower and changes a
        four by at most `swing`, so it is asked only for those who can still be the best, and of
        them for the first LOOKED_AT."""
        beside = {(a, b): LINK * max(-2, min(2, sum(
            link.points for link in self._beside(a, b)))) for a, b in combinations(heroes, 2)}
        meets = {one: frozenset(need.name for need in NEEDS
                                if self._roles.set(one) & set(need.roles)) for one in heroes}

        def worth(team: tuple[str, ...]) -> float:
            answered: dict[int, float] = {}
            for one in team:
                for n, share in judged[one][2].items():
                    answered[n] = max(share, answered.get(n, 0.0))
            met = frozenset().union(*(meets[one] for one in team))
            return (sum(judged[one][0] for one in team) + ANSWER * sum(answered.values())
                    - LACK * (len(NEEDS) - len(met))
                    + sum(beside[pair] for pair in combinations(team, 2)))

        ranked = sorted((-worth(team), team) for team in combinations(heroes, TEAM))
        least = ranked[0][0] + swing
        near = [entry for entry in ranked[:LOOKED_AT] if entry[0] <= least]
        return [team for _, team in (*sorted((worth - more(team), team) for worth, team in near),
                                     *ranked[len(near):])]

    def _beside(self, one: str, other: str):
        return self._both.beside(one, other)

    def _team(self, team: tuple[str, ...], theirs: tuple[Hero, ...], judged: Mapping,
              own: Iterable[Own], auto: "_Auto") -> ArenaTeam:
        heroes = self._reader.heroes
        first, members = auto.first(team), []
        for one in sorted(team, key=lambda one: -judged[one][0]):
            why = [text[:1].upper() + text[1:] for text in judged[one][1]]
            if first and first.bait and one == first.hero:
                why.insert(0, "Draws their first hits, and is sturdy")
            why += [link.text.rstrip(".") for other in team if other != one
                    for link in self._beside(one, other) if link.points > 0]
            why += [f"Brings {need.name}" for need in NEEDS
                    if self._roles.set(one) & set(need.roles) and not any(
                        self._roles.set(other) & set(need.roles) for other in team
                        if other != one)]
            members.append(Member(one, tuple(dict.fromkeys(why))))
        return ArenaTeam(tuple(members), self._lacks(team), place(
            tuple(heroes[one] for one in team), theirs, self._reader),
            next((one for one in own if set(one.team) == set(team)), None),
            *(first.told(auto) if first else (None, False, False)), auto.target(team))


@dataclass(frozen=True)
class _First:
    """Who of a team is probably hit first."""

    hero: str
    by: tuple[Hero, ...]  # attackers whose better element leads them there
    bait: bool
    alone: tuple[str, ...]  # what nobody else of the team brings
    feeds: Reaction | None  # what being hit does for it

    def told(self, auto: "_Auto") -> tuple[Point, bool, bool]:
        name = auto.heroes[self.hero].name
        why = (f"{listed(hero.name for hero in self.by)} {'have' if self.by[1:] else 'has'} "
               "the better element" if self.by else "it takes the least to bring down")
        text = (f"They probably hit {name} first: {why}." if auto.theirs else
                f"Whoever has the better element against nobody here probably hits {name} "
                f"first: {why}.")
        if self.bait:
            text += " It is sturdy, so that is good for the others."
        elif self.alone:
            text += f" Nobody else here brings {' or '.join(self.alone)}."
        if self.feeds:
            text += f" {self.feeds.text.format(enemy=name)}"
        return Point(self.hero, text, False, RULE), self.bait, bool(
            self.alone and not self.bait)


RULE = ("How Auto chooses its target, as several players' guides describe it: first a hero it has "
        "the better element against, then one without a better element, and of these whoever has "
        "the smaller share of Health left. The publisher has not published it. Who can take the "
        "least is told by base Health and Defense, without gear.")


class _Auto:
    """Who probably hits whom when the computer plays both sides, for many fours of one pool.

    Without a known enemy only the last part of the rule is left: whoever can take the least.
    """

    SWING = BAIT + 2 + ALONE + FED  # the most `worth` can move a team, up and down together

    def __init__(self, arena: Arena, theirs: tuple[Hero, ...], pool: Iterable[str],
                 judged: Mapping) -> None:
        self.heroes, self.theirs, self._judged = arena._reader.heroes, theirs, judged
        pool = [self.heroes[one] for one in pool]
        self._health = {hero.id: self._takes(hero) for hero in (*pool, *theirs)}
        hitters = arena._hitters(theirs) if theirs else ()
        self._hitters = hitters
        # For each attacker the pool in the order in which it would be hit.
        self._order = [{hero.id: place for place, hero in enumerate(sorted(
            pool, key=lambda hero: self._key(attacker, hero)))} for attacker in hitters or (None,)]
        self._sturdy = {hero.id for hero in pool if arena._sturdy(hero)}
        self._draws = {hero.id: {enemy.id for enemy in hitters if strong_element(enemy, hero)}
                       for hero in pool}
        self.baits = tuple(one for one in self._sturdy if self._draws[one])
        self._hits = {hero.id for hero in pool if arena._roles.set(hero.id) & HITS}
        self._weak = {hero.id for hero in pool if hero.id in self._hits
                      and any(weak_element(hero, enemy) for enemy in hitters)}
        self._meets = {hero.id: {need.name for need in NEEDS if arena._roles.set(hero.id)
                                 & set(need.roles)} for hero in pool}
        self._feeds = {hero.id: next(iter(when_attacked(hero)), None) for hero in (*pool, *theirs)}
        self._aim = {hero.id: min(theirs, key=lambda enemy: self._key(hero, enemy)).id
                     for hero in pool} if theirs else {}

    @staticmethod
    def _takes(hero: Hero) -> float:
        """How much it takes to bring it down at its base stats. Unknown: as if it were a lot,
        so that nothing is claimed."""
        health, defense = _stat(hero, "Health"), _stat(hero, "Defense")
        return float("inf") if None in (health, defense) else effective_health(health, defense)

    def _key(self, attacker: Hero | None, hero: Hero) -> tuple[int, float, str]:
        kind = (1 if attacker is None else 0 if strong_element(attacker, hero)
                else 2 if weak_element(attacker, hero) else 1)
        return kind, self._health[hero.id], hero.id

    def first(self, team: tuple[str, ...]) -> _First | None:
        """The one most of their damage goes to; of several the one who can take less."""
        votes = Counter(min(team, key=order.__getitem__) for order in self._order)
        most = max(votes.values(), default=0)
        hit = min((one for one, count in votes.items() if count == most),
                  key=lambda one: (self._health[one], one), default=None)
        if hit is None:
            return None
        others = [one for one in team if one != hit]
        by = tuple(enemy for enemy in self._hitters if enemy.id in self._draws[hit])
        bait = bool(by) and hit in self._sturdy and not any(one in self._weak for one in others)
        alone: tuple[str, ...] = ()
        if hit not in self._sturdy:
            alone = tuple(sorted(self._meets[hit].difference(
                *(self._meets[one] for one in others))))
            if not alone and set(self._judged[hit][2]).difference(
                    *(self._judged[one][2] for one in others)):
                alone = ("the answer to a danger",)
        return _First(hit, by, bait, alone, self._feeds[hit])

    def _mine(self, team: tuple[str, ...]) -> list[str]:
        return [one for one in team if one in self._hits] or list(team)

    def _target(self, team: tuple[str, ...]) -> str | None:
        """Whom most of this team's damage goes to first."""
        if not self._aim or not team:
            return None
        votes = Counter(map(self._aim.__getitem__, self._mine(team)))
        most = max(votes.values())
        return min((one for one, count in votes.items() if count == most),
                   key=lambda one: (self._health[one], one))

    def target(self, team: tuple[str, ...]) -> Point | None:
        if (aimed := self._target(team)) is None:
            return None
        hit, hitters = self.heroes[aimed], self._mine(team)
        good = [self.heroes[one].name for one in hitters
                if self._aim[one] == hit.id and strong_element(self.heroes[one], hit)]
        why = (f"{listed(good)} {'have' if good[1:] else 'has'} the better element" if good
               else "it takes the least to bring down")
        text = f"Your team probably hits {hit.name} first: {why}."
        if feeds := self._stronger(hit.id):
            text += f" {feeds.text.format(enemy=hit.name)}"
        return Point(hit.id, text, False, RULE)

    def _stronger(self, hero: str) -> Reaction | None:
        feeds = self._feeds[hero]
        return feeds if feeds is not None and feeds.weight >= STRONGER else None

    def worth(self, team: tuple[str, ...]) -> float:
        """What this adds to a four, or takes from it."""
        points, first = 0.0, self.first(team)
        if first is not None:
            points += BAIT * first.bait - ALONE * bool(first.alone)
            if self.theirs and first.feeds:  # a defence has counted it already
                points += 2 if first.feeds.weight >= STRONG else 1
        target = self._target(team)
        return points - FED * bool(target and self._stronger(target))
