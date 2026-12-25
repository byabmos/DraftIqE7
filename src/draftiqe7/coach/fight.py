"""The plan for the fight, once both final bans are made: a few lines to read in ten seconds.

Four kinds of proof only: the words of a skill, counted matches, base stats, and how others build a
hero. A line without one of them is left out. Nobody knows this opponent's gear, so nothing here
says who is faster, only who usually is.
"""

from draftiqe7.coach.battle import (
    FRENZY,
    WEAK_ELEMENT,
    either,
    strong_element,
    turn_order,
    weak_element,
)
from draftiqe7.coach.board import FULL
from draftiqe7.coach.chain import ahead, begun, opening, sequence, told
from draftiqe7.coach.enemies import Enemies
from draftiqe7.coach.evidence import listed
from draftiqe7.coach.interplay import Interplay
from draftiqe7.coach.model import FightPlan, Point, Reason, Spot, Threat
from draftiqe7.coach.passives import (
    Reaction,
    attacks_all,
    forbids_revival,
    pushes,
    revives,
    set_off,
    when_attacked,
)
from draftiqe7.coach.places import aims_in_front, place, sturdiness
from draftiqe7.coach.roles import Role, RoleReader, opening_move, shields_allies
from draftiqe7.coach.warfare import Kind
from draftiqe7.models.hero import Hero
from draftiqe7.skills.model import What, When
from draftiqe7.skills.reader import facts

WIDEST = 80  # letters of a line
MOST = 3  # lines about whom to leave alone and what to be careful with, together
WORTH_LEAVING = 7  # what a reaction has to matter, so that it is no first target
FADES = 6  # what the warning about a long fight matters
CHAIN = 9  # the same for somebody who acts right after another one
FRAIL, SOFT = 1 / 3, 1 / 2  # places of Health and Defense among all heroes

_MAY = {  # these two can be resisted, so nobody promises them
    "lowers Combat Readiness of all enemies": "may lower Combat Readiness of all enemies",
    "strips buffs from all enemies": "may strip buffs from all enemies"}


def _fitted(*texts: str) -> str:
    return next((text for text in texts if len(text) <= WIDEST), texts[-1])


class Fight:
    def __init__(self, enemies: Enemies, reader: RoleReader,
                 interplay: Interplay | None = None) -> None:
        heroes = reader.heroes
        self._enemies, self._reader, self._name = enemies, reader, enemies.name
        self._interplay = interplay
        self._mine = tuple(heroes[hero] for hero in enemies.mine if hero in heroes)
        self._theirs = tuple(heroes[hero] for hero in enemies.theirs if hero in heroes)
        self._threats = {threat.hero: threat for threat in enemies.threats()}
        self._hit = {hero.id: (*when_attacked(hero), *self._elements(hero))
                     for hero in self._theirs}

    def plan(self) -> FightPlan:
        places = place(self._mine, self._theirs, self._reader, self._interplay, self._starts())
        danger = self._danger()
        first = self._first(danger.hero if danger else "")
        leave = self._leave(first.hero if first else "")
        careful = self._careful(next((p.hero for spot, p in places if spot is Spot.FRONT), ""))
        start, why = self._start()
        return FightPlan(places, danger, first, leave, start, careful[:MOST - len(leave)], why)

    def _attackers(self) -> list[Hero]:
        """Those of mine who are there to deal damage."""
        return [hero for hero in self._mine if any(
            f.role in (Role.DAMAGE, Role.BRUISER) for f in self._reader.of(hero.id))]

    def _elements(self, enemy: Hero) -> tuple[Reaction, ...]:
        """All of mine who deal damage have the weaker element against it."""
        mine = self._attackers()
        if not mine or not all(weak_element(hero, enemy) for hero in mine):
            return ()
        names = listed(hero.name for hero in mine[:2])
        has = "has" if len(mine) == 1 else "have"
        return (Reaction(0, WEAK_ELEMENT, _fitted(
            f"Your {names} {has} the weaker element against {enemy.name}.",
            f"Your attackers have the weaker element against {enemy.name}."), WORTH_LEAVING),)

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
        does = f"{hero.name} does well against your "
        all_of_you = f", and hits all with skill {slot}." if slot else "."
        text = _fitted(*(f"{does}{listed(hit[:most])}{end}" for most in (2, 1)
                         for end in (all_of_you, ".")), f"{hero.name} does well against your team.")
        return Point(hero.id, text, False, " ".join(_dated(r) for r in reasons))

    # Whom to attack

    def _first(self, danger: str) -> Point | None:
        """Who falls quickly or has somebody of mine against it. A guess, and called so."""
        found = []
        no_revival = any(forbids_revival(hero, hero in self._theirs)
                         for hero in (*self._mine, *self._theirs))
        for hero in self._theirs:
            if any(reaction.weight >= WORTH_LEAVING for reaction in self._hit[hero.id]):
                continue
            # Who survives the first deadly hit does not fall quickly, whatever its Health.
            weak, stats = self._frail(hero) if not self._hit[hero.id] else (0, "")
            pairs = [(mine.id, pair) for mine in self._mine
                     if (pair := self._enemies.seen.matchup(mine.id, hero.id))
                     and self._enemies.seen.effect(pair) > 0]
            pairs.sort(key=lambda entry: -self._enemies.seen.effect(entry[1]))
            helper = next((f for f in self._reader.of(hero.id) if f.role is Role.SUPPORT), None)
            heals = helper is not None and helper.heals
            back = revives(hero) and not no_revival
            better = next((mine for mine in self._attackers() if strong_element(mine, hero)), None)
            points = (weak + min(2, len(pairs)) + heals + back + (hero.id == danger)
                      + (better is not None))
            if points < 2 or not (weak or pairs):
                continue
            quickly, who = weak == 2, listed(self._name(one) for one, _ in pairs[:1])
            does = "can revive its team" if back else "heals its team" if heals else ""
            text = _fitted(*filter(None, (
                quickly and does and f"{hero.name} {does} and falls quickly.",
                quickly and who and f"{hero.name} falls quickly, and your {who} does well "
                "against it.",
                who and does and f"{hero.name} {does}, and your {who} does well against it.",
                who and f"Your {who} does well against {hero.name}.",
                does and f"{hero.name} {does} and is not very sturdy.",
                better and f"{hero.name} {'falls quickly' if quickly else 'is not very sturdy'}, "
                f"and your {better.name} has the better element.",
                f"{hero.name} falls quickly." if quickly else
                f"{hero.name} is not very sturdy.")))
            why = [stats] if weak else []
            why += [helper.why if "healing" in helper.why else "Its skills heal allies."
                    ] if heals else []
            why += [f"{better.name} is {better.element}, {hero.name} {hero.element}."
                    ] if better else []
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
            "Its base Health and Defense are in the lower "
            f"{'third' if middle <= FRAIL else 'half'} of all heroes. Its gear is not known.")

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
        found = [(FADES, fades)] if (fades := self._healing_fades()) else []
        found += [(CHAIN, chain)] if (chain := self._their_chain()) else []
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

    def _slowed(self) -> list[Hero]:
        """Who keeps everybody else slower, on either side. Then own Speed decides nothing."""
        return [hero for hero in (*self._mine, *self._theirs) if any(
            fact.what is What.FORBIDS and fact.thing.startswith("be faster than")
            for fact in facts(hero))]

    def _starts(self) -> str:
        """The one of mine who is clearly the fastest and has something to open with."""
        if self._slowed():
            return ""
        roster = self._enemies.table.situation.roster
        speeds = {hero.id: roster[hero.id].speed for hero in self._mine
                  if hero.id in roster and roster[hero.id].speed}
        if len(speeds) < len(self._mine) or not speeds:
            return ""
        first = turn_order(speeds)[0]
        return first[0] if len(first) == 1 and any(
            hero.id == first[0] and opening_move(hero) for hero in self._mine) else ""

    def _start(self) -> tuple[str, str]:
        """Who of my own four moves first by their Speed, what changes the order, and who of
        theirs is usually faster still, with the figures behind that."""
        why = ""
        roster = self._enemies.table.situation.roster
        found = [f"{hero.name} keeps everybody else slower, so "
                 + ("yours" if hero in self._mine else "it") + " probably moves first."
                 for hero in self._slowed()]
        speeds = {hero: roster[hero.id].speed for hero in self._mine
                  if hero.id in roster and roster[hero.id].speed}
        limited = bool(found)
        if not limited and len(speeds) == len(self._mine) and speeds:
            start = ahead(self._mine)  # as if it were Speed: less way to go
            first = turn_order({hero.id: speed * FULL / max(1, FULL - start.get(hero.id, 0))
                                for hero, speed in speeds.items()})[0]
            if len(first) == 1:
                fastest = next(hero for hero in speeds if hero.id == first[0])
                move = opening_move(fastest)
                found.append(f"Of your four, {fastest.name} moves first" + (
                    f": skill {move[0]} {_MAY.get(move[1], move[1])}." if move else "."))
                found.append(begun(opening(fastest, self._soul())))
            elif len(first) == 2:
                found.append(f"Of your four, {either(map(self._name, first))} moves first: too "
                             "close to tell.")
            if self._enemies.table.builds:
                said, why = self._enemies.table.builds.start(
                    first[0], speeds[self._reader.heroes[first[0]]], [e.id for e in self._theirs])
                found += [said] * bool(said)
        sooner = [hero for hero in self._theirs if any(
            fact.what is What.PUSH and fact.when is When.BATTLE_START for fact in facts(hero))]
        found += [f"{hero.name} starts ahead of its Speed." for hero in sooner[:1]]
        if chain := sequence(self._mine, self._theirs, {} if limited else {
                hero.id: speed for hero, speed in speeds.items()}, self._soul()):
            found.append(told(chain, self._name))
        return " ".join(filter(None, found)), why

    def _soul(self) -> int:
        """What everybody starts with. Only a Warfare Rule is known to give any."""
        meaning = self._enemies.table.warfare and self._enemies.table.warfare.meaning
        return meaning.amount if meaning and meaning.kind is Kind.SOUL else 0

    def _their_chain(self) -> Point | None:
        """Who of the other team acts right after whom, if nothing here stops it."""
        chain = sequence(self._theirs, self._mine, soul=self._soul())
        if not chain or not chain.helped:
            return None
        turn = chain.helped[0]
        first = chain.turns[chain.turns.index(turn) - 1]
        name = self._name(turn.hero)
        return Point(first.hero, _fitted(
            f"Skill {first.slot} of {self._name(first.hero)} brings {name} its turn at once.",
            f"{name} acts right after skill {first.slot} of {self._name(first.hero)}.",
            f"{name} can act right after its team."), True, turn.by.why)

    def _healing_fades(self) -> Point | None:
        """Battle Frenzy matters to a team that wants to outlast: healing and more help of that
        kind, no damage dealer to end the fight, and an opponent who has some."""
        findings = [self._reader.of(hero.id) for hero in self._mine]
        heal = {n for n, found in enumerate(findings) if any(f.heals for f in found)}
        keep = heal | {n for n, hero in enumerate(self._mine) if shields_allies(hero)}
        ends = sum(any(f.role is Role.DAMAGE for f in found) for found in findings)
        theirs = sum(any(f.role in (Role.DAMAGE, Role.BRUISER) for f in self._reader.of(hero.id))
                     for hero in self._theirs)
        if not heal or len(keep) < 2 or ends or theirs < 2:
            return None
        return Point(self._mine[min(heal)].id,
                     "Battle Frenzy weakens healing in a long fight: do not wait too long.", True,
                     FRENZY)


def _dated(reason: Reason) -> str:
    return reason.text + (f" Counted until {reason.day}." if reason.sample and reason.day else "")


def _pushes_all(hero: Hero) -> bool:
    move = opening_move(hero)
    return bool(move) and "allies" in move[1]
