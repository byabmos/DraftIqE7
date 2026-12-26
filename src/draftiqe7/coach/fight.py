"""The plan for the fight, once both final bans are made: a few lines to read in ten seconds.

Four kinds of proof only: the words of a skill, counted matches, base stats, and how others build a
hero. A line without one of them is left out. Nobody knows this opponent's gear, so nothing here
says who is faster, only who usually is. What holds for everybody in this fight (coach/field.py)
and who probably moves first (coach/turns.py) is settled before any line is written.
"""

from dataclasses import replace
from functools import cached_property

from draftiqe7.coach.battle import FRENZY, WEAK_ELEMENT, strong_element, weak_element
from draftiqe7.coach.chain import begun, first_helped, opening, sequence, told
from draftiqe7.coach.builds import SAME_PLAYER
from draftiqe7.coach.check import Checker
from draftiqe7.coach.enemies import Enemies
from draftiqe7.coach.evidence import STRONG, listed
from draftiqe7.coach.field import (
    Field,
    Guards,
    Lasts,
    Rule,
    heals_or_cleanses,
    lives_on_buffs,
)
from draftiqe7.coach.interplay import Interplay
from draftiqe7.coach.model import Basis, FightPlan, Point, Reason, Spot, Threat
from draftiqe7.coach.passives import (
    Reaction,
    attacks_all,
    forbids_revival,
    pushes,
    revives,
    set_off,
    when_attacked,
)
from draftiqe7.coach.places import Needs, aims_in_front, place, sturdiness, takes_the_front_away
from draftiqe7.coach.roles import Role, RoleReader, opening_move, shields_allies
from draftiqe7.coach.strength import Strength
from draftiqe7.coach.turns import First, Turns, opens, order
from draftiqe7.coach.turns import told as who_first
from draftiqe7.coach.warfare import Kind
from draftiqe7.models.hero import Hero

WIDEST = 80  # letters of a line
MOST = 3  # lines about whom to leave alone and what to be careful with, together
WORTH_LEAVING = 7  # what a reaction has to matter, so that it is no first target
FADES = 6  # what the warning about a long fight matters
CHAIN = 9  # the same for somebody who acts right after another one
OPENING = 11  # and for what they probably begin with, before I have done anything
FOR_A_WHILE = 7  # that a skill of theirs can stop what my team rests on for some turns
SOONER = 8  # that skills of mine have to come before another one of mine
HELD = 8  # that one of mine keeps their plan from working, so it has to live; said after that
ACTED_ON = 5  # below this nobody could do anything about it, so it is no line
NOTHING_ARRIVES = 9  # that the first hits do no damage at all
RULED = 1.5  # points of a clear result that one point of such a loss weighs
ARRIVES = 0.5  # what part of a hit has to reach a hero, so that it is a first target
EVEN = 0.51  # and so often it "holds well"
SHIELD = 50  # percent of the damage somebody carries, from which the way past it comes first
ANY_ORDER = "any order is fine"
FRAIL, SOFT = 1 / 3, 1 / 2  # places of Health and Defense among all heroes

_MAY = {  # these two can be resisted, so nobody promises them
    "lowers Combat Readiness of all enemies": "may lower Combat Readiness of all enemies",
    "strips buffs from all enemies": "may strip buffs from all enemies"}


def _fitted(*texts: str) -> str:
    return next((text for text in texts if len(text) <= WIDEST), texts[-1])


class Fight:
    def __init__(self, enemies: Enemies, reader: RoleReader,
                 interplay: Interplay | None = None, strength: Strength | None = None) -> None:
        heroes = reader.heroes
        self._enemies, self._reader, self._name = enemies, reader, enemies.name
        self._interplay = interplay
        self._strength = strength or Strength(enemies.seen, enemies.roles)
        self._mine = tuple(heroes[hero] for hero in enemies.mine if hero in heroes)
        self._theirs = tuple(heroes[hero] for hero in enemies.theirs if hero in heroes)
        self._threats = {threat.hero: threat for threat in enemies.threats()}
        self.field: Field = enemies.roles.field(enemies.mine, enemies.theirs)
        self._hit = {hero.id: tuple(sorted(
            (*self._no_damage(hero), *when_attacked(
                hero, lambda fact, one=hero.id: self.field.happens(one, fact)),
             *self._elements(hero)), key=lambda reaction: -reaction.weight))
            for hero in self._theirs}

    @cached_property
    def turns(self) -> Turns:
        """Who probably moves first, by my own Speeds and how others build theirs."""
        roster = self._enemies.table.situation.roster
        return order(self.field, {hero.id: roster[hero.id].speed if hero.id in roster else None
                                  for hero in self._mine}, self._enemies.table.builds)

    def checked(self, checker: Checker) -> FightPlan:
        """The plan as it may be shown."""
        return checker.plan(self.plan(), self.field, self.turns)

    def plan(self) -> FightPlan:
        places = self._any_order(place(self._mine, self._theirs, self._reader, self._interplay,
                                       self._needs(), self.field))
        danger = self._danger()
        first = self._first(danger.hero if danger else "")
        leave = self._leave(first.hero if first else "")
        careful = self._careful(next((p for spot, p in places if spot is Spot.FRONT), None))
        start, why = self._start()
        return FightPlan(places, danger, first, leave, start, careful[:MOST - len(leave)], why)

    @staticmethod
    def _any_order(places: tuple[tuple[Spot, Point], ...]) -> tuple[tuple[Spot, Point], ...]:
        """Where no skill speaks for a place at the top or the bottom, it is said once that the
        rest makes no difference, instead of leaving the player with empty places."""
        free = [n for n, (spot, point) in enumerate(places)
                if spot in (Spot.TOP, Spot.BOTTOM) and not point.text]
        if len(free) < 2:
            return places
        found = list(places)
        spot, point = found[free[0]]
        found[free[0]] = spot, replace(point, text=ANY_ORDER, why=(
            "No skill of these eight names Top or Bottom, so the two can change places."))
        return tuple(found)

    def _no_damage(self, enemy: Hero) -> tuple[Reaction, ...]:
        """Hits that do nothing at first: a few of them only wear the protection down."""
        return tuple(Reaction(guard.slot, guard.quote, "The first hits on {enemy} do no damage.",
                              NOTHING_ARRIVES)
                     for guard in self.field.guards(enemy.id)
                     if guard.kind is Guards.NOTHING and guard.start)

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
        """What is reviewed, and what was won clearly more often than not: better than expected
        and still only every second match is no danger."""
        mine, seen = {hero.id for hero in self._mine}, self._enemies.seen
        return [r for r in threat.against_you if r.points > 0 and set(r.heroes) <= mine and (
            r.basis is not Basis.OBSERVED or any(
                (pair := seen.matchup(threat.hero, one)) and pair.win.value >= STRONG
                for one in r.heroes))]

    def _danger(self) -> Point | None:
        """Who does clearly better against my four, by what is reviewed or was counted, or whose
        rule takes from them what they are there for."""
        found = [(sum(r.points for r in reasons), hero, reasons) for hero in self._theirs
                 if (reasons := self._against_me(self._threats[hero.id]))]
        taken: dict[str, list] = {}
        for mine in self._mine:
            for loss in self.field.losses(mine.id):
                if loss.rule.lasts is Lasts.STANDS and not self.field.own[loss.rule.by]:
                    taken.setdefault(loss.rule.by, []).append(loss)
        if taken:
            by = max(taken, key=lambda one: sum(loss.points for loss in taken[one]))
            if RULED * sum(loss.points for loss in taken[by]) > max(
                    (points for points, _, _ in found), default=0):
                loss = taken[by][0]
                return Point(by, _fitted(f"{loss.text}.", f"{self._name(by)} takes from "
                                         f"{self._name(loss.hero)} what it is there for."),
                             True, loss.rule.why)
        if not found:
            return self._holds_well()
        _, hero, reasons = max(found, key=lambda entry: entry[0])
        hit = list(dict.fromkeys(self._name(one) for r in reasons for one in r.heroes))
        slot = attacks_all(hero)
        does = f"{hero.name} does well against your "
        all_of_you = f", and hits all with skill {slot}." if slot else "."
        text = _fitted(*(f"{does}{listed(hit[:most])}{end}" for most in (2, 1)
                         for end in (all_of_you, ".")), f"{hero.name} does well against your team.")
        return Point(hero.id, text, False, " ".join(_dated(r) for r in reasons))

    def _holds_well(self) -> Point | None:
        """Nobody beats mine clearly, so the one who does better than expected and is not behind."""
        seen, found = self._enemies.seen, []
        for enemy in self._theirs:
            found += [(seen.effect(pair), enemy, mine) for mine in self._mine
                      if (pair := seen.matchup(enemy.id, mine.id)) and seen.effect(pair) > 0
                      and pair.win.value >= EVEN]
        if not found:
            return None
        _, enemy, mine = max(found, key=lambda entry: entry[0])
        slot, says = attacks_all(enemy), f"{enemy.name} holds well against your {mine.name}"
        return Point(enemy.id, _fitted(
            *([f"{says}, and hits all with skill {slot}."] if slot else []), f"{says}.",
            f"{enemy.name} holds well against your team."), False, _dated(seen.reason(
                seen.matchup(enemy.id, mine.id), f"Against your {mine.name} it")))

    # Whom to attack

    def _arrives(self, enemy: str) -> float:
        """The part of a hit on this hero that reaches it by the time I can act."""
        part = 1.0
        if (carry := self.field.shielded(enemy)) and not self.field.past_sharing():
            part *= 1 - carry.percent / 100
        for guard in self.field.guards(enemy):
            if guard.kind is Guards.HIDDEN and guard.start:
                return 0.0
            if guard.kind is Guards.LESS and (guard.start or self._sooner(enemy)):
                part *= 1 - guard.percent / 100
        return part

    def _sooner(self, enemy: str) -> bool:
        """Whether this one probably acts before anybody of mine."""
        turns = self.turns
        return turns.rival == enemy and turns.first in (First.THEY, First.UNKNOWN) or any(
            one.enemy == enemy and one.usually for one in turns.faster)

    def _way_in(self) -> Point | None:
        """Where one hero carries most of the damage of its team, everything else is wasted until
        that is dealt with: by a skill that goes past it, one that takes it away, or by force."""
        carry = next((one for one in self.field.carries(own=False)
                      if one.front and one.percent >= SHIELD), None)
        if carry is None:
            return None
        share = f"{carry.percent:.0f}%"
        if past := self.field.past_sharing():
            hero, slot = past[0]
            who = self._name(hero)
            return Point(hero, _fitted(
                f"Skill {slot} of your {who} gets past the damage {self._name(carry.by)} shares.",
                f"Only skill {slot} of your {who} gets past their damage sharing."), True,
                carry.why, later=True)
        taker = next((one for one in self._mine if takes_the_front_away(one)), None)
        if taker:
            slot, _ = aims_in_front(taker)
            return Point(taker.id, _fitted(
                f"Skill {slot} of {taker.name} on their front hero, who takes {share} of all "
                "damage.",
                f"First their front hero, with skill {slot} of {taker.name}."), True, carry.why,
                later=True)
        return Point(carry.by, f"First their front hero, who takes {share} of the damage.", True,
                     carry.why)

    def _first(self, danger: str) -> Point | None:
        """Who falls quickly or has somebody of mine against it, as far as hitting it does
        anything. A guess, and called so."""
        if way := self._way_in():
            return way
        found = []
        no_revival = any(forbids_revival(hero, hero in self._theirs)
                         for hero in (*self._mine, *self._theirs))
        for hero in self._theirs:
            if any(reaction.weight >= WORTH_LEAVING for reaction in self._hit[hero.id]) or (
                    arrives := self._arrives(hero.id)) <= ARRIVES:
                continue
            # Who survives the first deadly hit does not fall quickly, whatever its Health.
            weak, stats = self._frail(hero) if not self._hit[hero.id] else (0, "")
            pairs = [(mine.id, pair) for mine in self._mine
                     if (pair := self._enemies.seen.matchup(mine.id, hero.id))
                     and self._enemies.seen.effect(pair) > 0 and pair.win.value >= STRONG]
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
            found.append((points * arrives, weak, hero.id,
                          Point(hero.id, text, False, " ".join(why))))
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

    def _careful(self, in_front: Point | None) -> tuple[Point, ...]:
        found = [(FADES, fades)] if (fades := self._healing_fades()) else []
        found += [(CHAIN, chain)] if (chain := self._their_chain()) else []
        found += [(OPENING, begins)] if (begins := self._their_opening()) else []
        found += [(SOONER, waits)] if (waits := self._own_order(
            in_front.hero if in_front else "")) else []
        held = self._held_only_by()
        if held and not (in_front and held.hero == in_front.hero and any(
                map(takes_the_front_away, self._theirs))):
            found.append((HELD, held))
        found += [(FOR_A_WHILE, line) for line in self._for_a_while()[:1]]
        for hero in self._theirs:
            # Whoever stands there because of it has it written on the place already.
            if in_front and hero.name not in in_front.text and (aimed := aims_in_front(hero)):
                found.append((10, Point(
                    hero.id, _fitted(f"Skill {aimed[0]} of {hero.name} hits whoever stands in "
                                     f"front: your {self._name(in_front.hero)}.",
                                     f"Skill {aimed[0]} of {hero.name} hits whoever stands in "
                                     "front."), True, f"Skill {aimed[0]}: {aimed[1]}")))
            for reaction in set_off(hero, lambda fact, one=hero.id: self.field.happens(one, fact)):
                if reaction.weight < ACTED_ON:
                    continue  # one cannot fight without it, so there is nothing to be careful with
                doers = [mine for mine in self._mine if reaction.needs is None or (
                    reaction.needs(mine) and self.field.able(mine.id, reaction.needs, hero.id))]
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

    def _needs(self) -> Needs:
        """What the four lose without each of them, and whom this very plan counts on later."""
        mine, theirs = [h.id for h in self._mine], [h.id for h in self._theirs]
        whole = self._strength.value(mine, theirs)
        starts, counted = self._starts()
        later = [p.hero for p in (self._way_in(), self._own_order(),
                                    self._held_only_by()) if p and p.later]
        return Needs({hero: whole - self._strength.value([one for one in mine if one != hero],
                                                         theirs) for hero in mine},
                     starts, counted, frozenset(later) & set(mine))

    def _starts(self) -> tuple[str, bool]:
        """The one of mine who acts before the others and has something to open with, and whether
        its first turn can be counted on: not where the opponent probably moves first. Nobody,
        where one hero keeps everybody slower."""
        turns = self.turns
        if turns.limited or len(turns.mine) != 1:
            return "", False
        first = turns.mine[0]
        return first if opening_move(self.field.heroes[first]) else "", (
            turns.first is not First.THEY)

    def _start(self) -> tuple[str, str]:
        """Who probably takes the first turn, how the first of mine begins, and who of my team
        acts right after, with the figures behind that."""
        turns, soul = self.turns, self._soul()
        said = who_first(turns, self.field)
        found = [said]
        if len(turns.mine) == 1 and not turns.limited:
            fastest = self.field.heroes[turns.mine[0]]
            move = opening_move(fastest)
            if move and turns.first is First.UNKNOWN and said.endswith("moves first."):
                found = [f"{said[:-1]}: skill {move[0]} {_MAY.get(move[1], move[1])}."]
            elif move and not begun(opening(fastest, soul)):
                found.append(f"Begin with skill {move[0]}: it {_MAY.get(move[1], move[1])}.")
            found.append(begun(opening(fastest, soul)).replace("It begins", "Begin"))
        why = " ".join((*(f"Your {self._name(hero)} has {speed} Speed." for hero in turns.mine[:1]
                          if (speed := self._speed(hero))),
                        *(f"{self._name(one.enemy)}: {one.often} are faster. {one.why}"
                          for one in turns.faster[:2]),
                        *([SAME_PLAYER] if turns.faster else [])))
        speeds = {} if turns.limited else {hero.id: speed for hero in self._mine
                                           if (speed := self._speed(hero.id))}
        if chain := sequence(self._mine, self._theirs, speeds, soul):
            found.append(told(chain, self._name))
        return " ".join(filter(None, found)), why if turns.faster else ""

    def _speed(self, hero: str) -> int | None:
        entry = self._enemies.table.situation.roster.get(hero)
        return entry.speed if entry else None

    def _their_opening(self) -> Point | None:
        """What the other team probably begins with, unless mine surely moves before it."""
        rival = self.turns.may_open
        if not rival:
            return None
        begins = opens(self.field.heroes[rival], self._soul())
        if not begins.does:
            return None
        name = self._name(rival)
        may = "can open" if self.turns.first is First.OPEN else "probably opens"
        return Point(rival, _fitted(
            f"{name} {may}: skill {begins.slot} {begins.does}.",
            f"{name} {may} with skill {begins.slot}."), False, begins.why)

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

    def _held_only_by(self) -> Point | None:
        """Whom of mine they have to get rid of before their own plan works: a chain that starts
        as soon as he is gone, or something his rule forbids them."""
        found = []
        now = first_helped(sequence(self._theirs, self._mine, soul=self._soul()))
        for mine in self._mine:
            others = tuple(one for one in self._mine if one is not mine)
            then = first_helped(sequence(self._theirs, others, soul=self._soul()))
            if then and then != now:
                giver, helped = map(self._name, then)
                found.append((3, Point(mine.id, _fitted(
                    f"Keep {mine.name} alive: without it {helped} acts right after {giver}.",
                    f"Keep {mine.name} alive: it breaks their start.",
                    f"Keep {mine.name} alive."), True, "Worked out from the skills of these "
                    "eight.", later=True)))
            for enemy in self._theirs:
                found += [(loss.points, Point(mine.id, _fitted(
                    f"Keep {mine.name} alive: with it {loss.short}.",
                    f"Keep {mine.name} alive."), True, loss.rule.why))
                    for loss in self.field.losses(enemy.id)
                    if loss.rule.by == mine.id and loss.points > 1]
        return max(found, key=lambda entry: entry[0])[1] if found else None

    def _for_a_while(self) -> list[Point]:
        """What a skill of theirs can take from my whole team for some turns, where my team rests
        on it."""
        rests = {Rule.HEALING: any(map(heals_or_cleanses, self._mine)),
                 Rule.READINESS: any(self.field.able(mine.id, pushes) and _pushes_all(mine)
                                     for mine in self._mine),
                 Rule.BUFFS: any(lives_on_buffs(mine)[0] for mine in self._mine)}
        found = []
        for enemy in self._theirs:
            by: dict[int, list] = {}
            for rule in self.field.rules:
                if rule.by == enemy.id and rule.lasts is Lasts.LATER and rests.get(rule.rule):
                    by.setdefault(rule.slot, []).append(rule)
            for slot, rules in by.items():
                what = listed(rule.rule.value for rule in rules)
                found.append((len(rules), Point(enemy.id, _fitted(
                    f"Skill {slot} of {enemy.name} can stop {what} of your team for a while.",
                    f"Skill {slot} of {enemy.name} can stop your {what}."), True, rules[0].why)))
        return [point for _, point in sorted(found, key=lambda entry: -entry[0])]

    def _own_order(self, spared: str = "") -> Point | None:
        """Skills of my own team that work only until another one of mine is used. `spared`: who
        stands in front, where a skill may take him away first."""
        found: dict[tuple[str, int], list[str]] = {}
        why = {}
        taken = any(map(takes_the_front_away, self._theirs))
        for mine in self._mine:
            if taken and mine.id == spared:
                continue
            for loss in self.field.losses(mine.id):
                if loss.rule.lasts is Lasts.LATER and self.field.own[loss.rule.by] and (
                        not loss.rule.lands):
                    key = loss.rule.by, loss.rule.slot
                    if mine.name not in found.setdefault(key, []):
                        found[key].append(mine.name)
                    why[key] = loss.rule.why
        if not found:
            return None
        (by, slot), names = max(found.items(), key=lambda entry: len(entry[1]))
        return Point(by, _fitted(
            f"First {listed(names)}, then skill {slot} of {self._name(by)}.",
            f"Skill {slot} of {self._name(by)} last: it forbids buffs and debuffs."), True,
            why[by, slot], later=True)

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
