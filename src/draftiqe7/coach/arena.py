"""A team of four against a fixed defence in the Arena: what the skill texts, the elements and
the base stats say, and nothing else.

There are no public results of attacking teams, and World Arena is another game with other
teams, so its figures are not used here. The player's own battles against the very same defence
are counted and said with their number. Nothing in this module may be called a chance to win.
docs/arena.md says what is known about the mode.
"""

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from itertools import combinations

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
from draftiqe7.coach.places import place
from draftiqe7.coach.roles import Role, RoleReader
from draftiqe7.coach.shape import NEEDS, WANTED, Roles
from draftiqe7.models.hero import Hero
from draftiqe7.roster import Playstyle

TEAM = 4
TRIED = 22  # how many of the best single heroes are combined, to stay quick
TEAMS = 3  # the best one, and others with at least DIFFERENT heroes changed
DIFFERENT = 2
ANSWER, LACK, LINK, STYLE = 3, 4, 1, 1  # what each counts; a team without damage is no team
STRONG, MOST_BY_ITSELF, ONE_SIDED = 7, 5, 2  # for a defence; see Arena.defend
HITS = {Role.DAMAGE, Role.BRUISER}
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


@dataclass(frozen=True)
class ArenaAdvice:
    teams: tuple[ArenaTeam, ...]  # the best first
    dangers: tuple[tuple[str, tuple[str, ...]], ...]  # each with one's own heroes who answer it
    leave: tuple[Point, ...]  # whom not to hit first, by its own skill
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
        self._reader, self.roles, self._both = reader, roles, roles.interplay
        self._can: dict[tuple[int, str], bool] = {}
        self._shares: dict[Callable, float] = {}

    @classmethod
    def of(cls, coach: Coach) -> "Arena":
        """With what the coach of the drafts has read from the skill texts, and nothing of
        its statistics."""
        return cls(coach._reader, coach.roles)

    def advise(self, defence: Iterable[str], pool: Iterable[str],
               styles: Iterable[Playstyle] = (), own: Iterable[Own] = ()) -> ArenaAdvice:
        """`pool`: the player's geared heroes. The same hero may stand on both sides.
        `own`: the player's battles against exactly this defence. A team of the pool that won
        at least as often as it lost comes first, the best record before the others; any other
        keeps its place and carries its record. Heroes the data does not have are passed over."""
        heroes: Mapping[str, Hero] = self._reader.heroes
        defence, own = tuple(dict.fromkeys(defence)), tuple(own)
        theirs = tuple(heroes[one] for one in defence if one in heroes)
        mine = [one for one in sorted(set(pool)) if one in heroes]
        dangers = self._dangers(theirs)
        told = self.answered(defence, mine)
        leave = tuple(Point(hero.id, reactions[0].text.format(enemy=hero.name), True,
                            reactions[0].why)
                      for hero in theirs if (reactions := when_attacked(hero)))
        if not defence:
            return ArenaAdvice((), (), (), "Enter the heroes of the defense.")
        if len(mine) < TEAM:
            return ArenaAdvice((), told, leave, "You need four heroes marked Ready.")
        wanted = {role for style in styles for role in WANTED.get(style, ())}
        judged = {one: self._judged(one, theirs, dangers, wanted) for one in mine}
        best = sorted(mine, key=lambda one: (-judged[one][0], heroes[one].name))[:TRIED]
        best = self._with_every_need(best, mine, judged)
        before = sorted((one for one in own if one.won and one.won >= one.lost
                         and set(one.team) <= set(mine)),
                        key=lambda one: (one.lost - one.won, -one.won, one.team))
        chosen = _different((*(one.team for one in before), *self._ranked(best, judged)))
        return ArenaAdvice(tuple(self._team(team, theirs, judged, own) for team in chosen),
                           told, leave)

    def answered(self, defence: Iterable[str], by: Iterable[str]
                 ) -> tuple[tuple[str, tuple[str, ...]], ...]:
        """What is dangerous in this defence, and who of these heroes answers it."""
        heroes = self._reader.heroes
        theirs = tuple(heroes[one] for one in dict.fromkeys(defence) if one in heroes)
        by = [one for one in by if one in heroes]
        return tuple(((danger.several if who[1:] else danger.text).format(
            who=listed(h.name for h in who)), tuple(
            one for one in by if self._answers(danger, one)))
            for danger, who in self._dangers(theirs))

    def judge(self, team: Iterable[str], defence: Iterable[str], own: Iterable[Own] = ()
              ) -> ArenaTeam:
        """The same about four heroes the player has chosen, geared or not."""
        heroes = self._reader.heroes
        theirs = tuple(heroes[one] for one in dict.fromkeys(defence) if one in heroes)
        dangers, team = self._dangers(theirs), tuple(one for one in team if one in heroes)
        judged = {one: self._judged(one, theirs, dangers, set()) for one in team}
        return self._team(team, theirs, judged, own)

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
        return tuple(self._team(team, (), judged, ())
                     for team in _different(self._ranked(best, judged, self._one_sided)))

    def guard(self, team: Iterable[str]) -> ArenaTeam:
        """The same about four heroes the player has chosen for the defence."""
        team = tuple(one for one in team if one in self._reader.heroes)
        return self._team(team, (), {one: self._guards(one, set()) for one in team}, ())

    def _guards(self, one: str, wanted: set[Role]
                ) -> tuple[float, tuple[str, ...], frozenset[int]]:
        """What a hero does in a defence without anybody playing it, and why."""
        hero, said = self._reader.heroes[one], []
        for reaction in when_attacked(hero)[:1]:
            said.append((2 if reaction.weight >= STRONG else 1, self._told(reaction, hero)))
        for reaction in set_off(hero):
            if points := self._common(reaction):
                said.append((points, self._told(reaction, hero)))
        if revives(hero):
            said.append((2, "can revive others"))
        if makes_immortal(hero):
            said.append((1, "grants Immortality"))
        if any(finding.heals for finding in self.roles.of(one)):
            said.append((1, "heals the team"))
        said.sort(key=lambda entry: -entry[0])
        points = min(MOST_BY_ITSELF, sum(points for points, _ in said))
        return (points + STYLE * bool(self.roles.set(one) & wanted),
                tuple(text for _, text in said), frozenset())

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
            any(f.heals for f in self.roles.of(hero.id)) if danger is HEALING
            else danger.does(hero)) and not any(
                other is not hero and danger.spoils(other) for other in theirs)))
            for danger in DANGERS]
        return [(danger, who) for danger, who in found if who]

    def _answers(self, danger: Danger, hero: str) -> bool:
        key = DANGERS.index(danger), hero
        if key not in self._can:
            self._can[key] = danger.answers(self._reader.heroes[hero])
        return self._can[key]

    # One hero against it

    def _judged(self, one: str, theirs: tuple[Hero, ...],
                dangers: list[tuple[Danger, tuple[Hero, ...]]], wanted: set[Role]
                ) -> tuple[float, tuple[str, ...], frozenset[int]]:
        """What it adds by itself, why, and which dangers it answers."""
        hero, roles = self._reader.heroes[one], self.roles.set(one)
        said: list[tuple[float, str]] = []
        answers = frozenset(n for n, (danger, _) in enumerate(dangers)
                            if self._answers(danger, one))
        for n in answers:
            danger, who = dangers[n]
            said.append((ANSWER, danger.how.format(who=listed(h.name for h in who))))
        points = 0.0
        if roles & HITS:
            good = [h.name for h in theirs if strong_element(hero, h)]
            bad = [h.name for h in theirs if weak_element(hero, h)]
            points += len(good) - len(bad)
            if good:
                said.append((len(good), f"has the better element against {listed(good)}"))
        for enemy in theirs:
            if enemy.id == one:
                continue
            # What a rule for all heroes forbids is one of the dangers already.
            if (link := self._both.reacts(one, enemy.id)) and link.points < 2:
                points += link.points
                said.append((link.points, link.text.rstrip(".")))
            if link := self._both.reacts(enemy.id, one):
                points -= link.points
        points += STYLE * bool(roles & wanted)
        said.sort(key=lambda entry: -entry[0])
        return points, tuple(text for _, text in said), answers

    def _with_every_need(self, best: list[str], mine: list[str], judged: Mapping) -> list[str]:
        """The best few might all deal damage, so the two best for each need are tried too."""
        for need in NEEDS:
            able = [one for one in mine if self.roles.set(one) & set(need.roles)]
            able.sort(key=lambda one: -judged[one][0])
            best += [one for one in able[:2] if one not in best]
        return best

    # Four together

    def _lacks(self, team: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(need.name for need in NEEDS
                     if not any(self.roles.set(one) & set(need.roles) for one in team))

    def _ranked(self, heroes: list[str], judged: Mapping,
                cost: Callable[[tuple[str, ...]], float] = lambda team: 0.0
                ) -> list[tuple[str, ...]]:
        """All fours of these heroes, the best first. There are thousands, so what two heroes do
        for each other and who meets which need is looked up once."""
        beside = {(a, b): LINK * max(-2, min(2, sum(
            link.points for link in self._beside(a, b)))) for a, b in combinations(heroes, 2)}
        meets = {one: frozenset(need.name for need in NEEDS
                                if self.roles.set(one) & set(need.roles)) for one in heroes}

        def worth(team: tuple[str, ...]) -> float:
            answered = frozenset().union(*(judged[one][2] for one in team))
            met = frozenset().union(*(meets[one] for one in team))
            return (sum(judged[one][0] for one in team) + ANSWER * len(answered)
                    - LACK * (len(NEEDS) - len(met))
                    + sum(beside[pair] for pair in combinations(team, 2)) - cost(team))

        ranked = sorted((-worth(team), team) for team in combinations(heroes, TEAM))
        return [team for _, team in ranked]

    def _beside(self, one: str, other: str):
        return self._both.beside(one, other)

    def _team(self, team: tuple[str, ...], theirs: tuple[Hero, ...], judged: Mapping,
              own: Iterable[Own]) -> ArenaTeam:
        heroes = self._reader.heroes
        members = []
        for one in sorted(team, key=lambda one: -judged[one][0]):
            why = [text[:1].upper() + text[1:] for text in judged[one][1]]
            why += [link.text.rstrip(".") for other in team if other != one
                    for link in self._beside(one, other) if link.points > 0]
            why += [f"Brings {need.name}" for need in NEEDS
                    if self.roles.set(one) & set(need.roles) and not any(
                        self.roles.set(other) & set(need.roles) for other in team
                        if other != one)]
            members.append(Member(one, tuple(dict.fromkeys(why))))
        return ArenaTeam(tuple(members), self._lacks(team), place(
            tuple(heroes[one] for one in team), theirs, self._reader),
            next((one for one in own if set(one.team) == set(team)), None))
