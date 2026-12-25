"""The plan for the fight, once both final bans are made: a few lines to read in ten seconds.

Three kinds of proof only: the words of a skill, counted matches, and base stats. A line without
one of them is left out. Nobody knows the opponent's gear, so nothing here says who is faster.
"""

from collections.abc import Mapping

from draftiqe7.coach.enemies import Enemies
from draftiqe7.coach.evidence import listed
from draftiqe7.coach.model import FightPlan, Point, Reason, Spot, Threat
from draftiqe7.coach.passives import (
    Reaction,
    attacks_all,
    pushes,
    revives,
    sentences,
    set_off,
    when_attacked,
)
from draftiqe7.coach.places import aims_in_front, place, sturdiness
from draftiqe7.coach.roles import Role, RoleReader, opening_move, shields_allies
from draftiqe7.models.hero import Hero

WIDEST = 80  # letters of a line
MOST = 3  # lines about whom to leave alone and what to be careful with, together
WORTH_LEAVING = 7  # what a reaction has to matter, so that it is no first target
FRAIL, SOFT = 1 / 3, 1 / 2  # places of Health and Defense among all heroes


def _fitted(*texts: str) -> str:
    return next((text for text in texts if len(text) <= WIDEST), texts[-1])


class Fight:
    def __init__(self, enemies: Enemies, heroes: Mapping[str, Hero], reader: RoleReader) -> None:
        self._enemies, self._reader, self._name = enemies, reader, enemies.name
        self._mine = tuple(heroes[hero] for hero in enemies.mine if hero in heroes)
        self._theirs = tuple(heroes[hero] for hero in enemies.theirs if hero in heroes)
        self._threats = {threat.hero: threat for threat in enemies.threats()}
        self._hit = {hero.id: when_attacked(hero) for hero in self._theirs}

    def plan(self) -> FightPlan:
        places = place(self._mine, self._theirs, self._reader)
        danger = self._danger()
        first = self._first(danger.hero if danger else "")
        leave = self._leave(first.hero if first else "")
        careful = self._careful(next((p.hero for spot, p in places if spot is Spot.FRONT), ""))
        return FightPlan(places, danger, first, leave, self._start(),
                         careful[:MOST - len(leave)])

    def _against_me(self, threat: Threat) -> list[Reason]:
        mine = {hero.id for hero in self._mine}
        return [r for r in threat.against_you if r.points > 0 and set(r.heroes) <= mine]

    def _danger(self) -> Point | None:
        """Who does clearly better against my four, by what is reviewed or was counted."""
        found = [(sum(r.points for r in reasons), hero, reasons) for hero in self._theirs
                 if (reasons := self._against_me(self._threats[hero.id]))]
        if not found:
            return None
        _, hero, reasons = max(found, key=lambda entry: entry[0])
        hit = list(dict.fromkeys(self._name(one) for r in reasons for one in r.heroes))
        slot = attacks_all(hero)
        does = f"{hero.name} is strong against your "
        all_of_you = f", and hits all with skill {slot}." if slot else "."
        text = _fitted(*(f"{does}{listed(hit[:most])}{end}" for most in (2, 1)
                         for end in (all_of_you, ".")), f"{hero.name} is strong against your team.")
        return Point(hero.id, text, False, " ".join(_dated(r) for r in reasons))

    # Whom to attack

    def _first(self, danger: str) -> Point | None:
        """Who falls quickly or has somebody of mine against it. A guess, and called so."""
        found = []
        for hero in self._theirs:
            if any(reaction.weight >= WORTH_LEAVING for reaction in self._hit[hero.id]):
                continue
            weak, stats = self._frail(hero)
            pairs = [(mine.id, pair) for mine in self._mine
                     if (pair := self._enemies.seen.matchup(mine.id, hero.id))
                     and self._enemies.seen.effect(pair) > 0]
            pairs.sort(key=lambda entry: -self._enemies.seen.effect(entry[1]))
            helper = next((f for f in self._reader.of(hero.id) if f.role is Role.SUPPORT), None)
            heals = helper is not None and helper.heals
            points = weak + min(2, len(pairs)) + heals + revives(hero) + (hero.id == danger)
            if points < 2 or not (weak or pairs):
                continue
            quickly, who = weak == 2, listed(self._name(one) for one, _ in pairs[:1])
            does = "brings its team back" if revives(hero) else "heals its team" if heals else ""
            text = _fitted(*filter(None, (
                quickly and does and f"{hero.name} {does} and falls quickly.",
                quickly and who and f"{hero.name} falls quickly, and your {who} does well "
                "against it.",
                who and does and f"{hero.name} {does}, and your {who} does well against it.",
                who and f"Your {who} does well against {hero.name}.",
                does and f"{hero.name} {does} and is not very sturdy.",
                f"{hero.name} falls quickly." if quickly else
                f"{hero.name} is not very sturdy.")))
            why = [stats] if weak else []
            why += [helper.why] if heals else []
            why += [_dated(self._enemies.seen.reason(pair, f"Against it your {self._name(one)}"))
                    for one, pair in pairs[:2]]
            found.append((points, weak, hero.id, Point(hero.id, text, False, " ".join(why))))
        return max(found, key=lambda entry: entry[:2])[3] if found else None

    def _frail(self, hero: Hero) -> tuple[int, str]:
        """2 for little Health and Defense, 1 for less than most, by the base stats."""
        middle = sturdiness(self._reader, hero)
        if middle is None or middle > SOFT:
            return 0, ""
        return 2 if middle <= FRAIL else 1, (
            f"Its base Health and Defense are in the lower {'third' if middle <= FRAIL else 'half'} "
            "of all heroes. Its gear is not known.")

    def _leave(self, first: str) -> tuple[Point, ...]:
        """Whom it does not pay to attack at first, by the words of its own skill."""
        found = [(reactions[0], hero) for hero in self._theirs if hero.id != first
                 and (reactions := self._hit[hero.id])
                 and reactions[0].weight >= WORTH_LEAVING]
        found.sort(key=lambda entry: -entry[0].weight)
        return tuple(Point(hero.id, self._said(reaction, hero), True, reaction.why)
                     for reaction, hero in found[:MOST - 1])

    # What to be careful with

    def _careful(self, in_front: str) -> tuple[Point, ...]:
        found = []
        for hero in self._theirs:
            if in_front and (aimed := aims_in_front(hero)):
                found.append((10, Point(
                    hero.id, _fitted(f"Skill {aimed[0]} of {hero.name} hits whoever stands in "
                                     f"front: your {self._name(in_front)}.",
                                     f"Skill {aimed[0]} of {hero.name} hits whoever stands in "
                                     "front."), True, f"Skill {aimed[0]}: {aimed[1]}")))
            for reaction in set_off(hero):
                doers = [mine for mine in self._mine
                         if reaction.needs is None or reaction.needs(mine)]
                if doers:  # one line for each enemy hero is enough
                    mine = max(doers, key=lambda one: _pushes_all(one) if (
                        reaction.needs is pushes) else 0)
                    found.append((reaction.weight, Point(
                        hero.id, self._said(reaction, hero, mine), True, reaction.why)))
                    break
        found.sort(key=lambda entry: -entry[0])
        return tuple(point for _, point in found)

    @staticmethod
    def _said(reaction: Reaction, enemy: Hero, mine: Hero | None = None) -> str:
        name = mine.name if mine else ""
        return _fitted(reaction.text.format(enemy=enemy.name, mine=name),
                       reaction.text.format(enemy="it", mine=name)[:1].upper()
                       + reaction.text.format(enemy="it", mine=name)[1:])

    # The start

    def _start(self) -> str:
        """The order of my own four by their Speed, and what changes it. Base speeds say too
        little about a geared opponent, so nobody is called faster than another."""
        roster, found = self._enemies.table.situation.roster, []
        for hero in (*self._mine, *self._theirs):
            if _any_text(hero, "limited to a maximum of 90% of the caster's speed"):
                found.append(f"{hero.name} keeps everybody else slower, so "
                             + ("yours" if hero in self._mine else "it")
                             + " probably moves first.")
        speeds = {hero: roster[hero.id].speed for hero in self._mine
                  if hero.id in roster and roster[hero.id].speed}
        if not found and len(speeds) == len(self._mine) and speeds:
            fastest = max(speeds, key=lambda hero: speeds[hero])
            move = opening_move(fastest)
            found.append(f"{fastest.name} is your fastest ({speeds[fastest]} Speed)"
                         + (f", and skill {move[0]} {move[1]}." if move else "."))
        ahead = [hero for hero in self._theirs if _any_text(
            hero, "at the start of the first battle, increases combat readiness by")]
        found += [f"{hero.name} starts ahead of its Speed." for hero in ahead[:1]]
        if self._lives_on_healing():
            found.append("In a long fight healing fades: do not wait too long.")
        return " ".join(found)

    def _lives_on_healing(self) -> bool:
        """Battle Frenzy (docs/battle_rules.md): in a long fight in World Arena all heroes deal
        more damage, and maximum Health and healing go down. That matters to a team that wants
        to outlast: healing and more help of that kind, and no damage dealer to end the fight.
        When it begins is not known, so nothing is said about that."""
        findings = [self._reader.of(hero.id) for hero in self._mine]
        heal = {n for n, found in enumerate(findings) if any(f.heals for f in found)}
        keep = heal | {n for n, hero in enumerate(self._mine) if shields_allies(hero)}
        ends = sum(any(f.role is Role.DAMAGE for f in found) for found in findings)
        theirs = sum(any(f.role in (Role.DAMAGE, Role.BRUISER) for f in self._reader.of(hero.id))
                     for hero in self._theirs)
        return bool(heal) and len(keep) > 1 and not ends and theirs > 1


def _dated(reason: Reason) -> str:
    return reason.text + (f" Counted until {reason.day}." if reason.sample and reason.day else "")


def _any_text(hero: Hero, words: str) -> bool:
    return any(words in text for _, _, text in sentences(hero))


def _pushes_all(hero: Hero) -> bool:
    move = opening_move(hero)
    return bool(move) and "allies" in move[1]
