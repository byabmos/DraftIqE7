"""What two heroes' skills do to each other, read from the skill texts before the pick is made.

Three questions: whose passive does a hero set off on the other side, whom does it feed on its
own side, and whom does it hold back there. The facts of the skills say what a passive waits for;
this module only asks who does it. Counted matches hold all of it already, so a finding counts only
where the matches of the two say nothing clear (`weighed`).
"""

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace

from draftiqe7.coach.board import Does
from draftiqe7.coach.field import Field, Lasts, Rule, held_free, past_sharing, takes_front
from draftiqe7.coach.model import Basis, Reason
from draftiqe7.coach.pairs import Chain, Chains, Kind
from draftiqe7.coach.passives import (
    Reaction,
    comes_back,
    makes_immortal,
    pushes,
    revives,
    set_off,
    strikes_back,
)
from draftiqe7.coach.roles import Role, opening_move
from draftiqe7.models.hero import Hero
from draftiqe7.skills.model import Fact, What, When, Who
from draftiqe7.skills.reader import facts

FORBIDS = 9  # the weight of a passive that takes something away altogether
MOST = 3  # what all findings about one hero count together, each way
# The rules that can keep a passive from doing what it says.
STILLS = (Rule.COUNTER, Rule.REVIVAL, Rule.IMMORTALITY, Rule.READINESS, Rule.SPIRIT, Rule.FOCUS)


@dataclass(frozen=True)
class Link:
    text: str
    why: str  # the sentence of the skill
    points: int
    plain: str = ""  # as it is said on a card
    owner: str = ""  # whose skill it is
    broken: str = ""  # what is lost if `one` is banned, seen from the other side


# On one's own side: how it is said that one hero brings another one its turn. Which heroes do is
# worked out from their facts in chain.py.
_BY_TRIGGER = {
    When.ALLY_ATTACKS_ALL: "An attack on all enemies by {ally} sets off {hero}.",
    When.ALLY_NO_ATTACK: "A skill of {ally} that attacks nobody sets off {hero}.",
    When.ALLY_EXTRA_TURN: "An Extra Turn of {ally} helps {hero}.",
}
AT_ONCE = 2  # what it counts that somebody acts right after


def _chained(chain: Chain) -> str:
    slot, step = chain.slot, chain.step
    if not slot and chain.kind is not Kind.TURNS:
        return "What {ally} gives its team at the start sets off {hero}."
    if chain.kind is Kind.ACTS:
        if step.does is Does.FILLS:
            can = "can fill" if step.every else "fills"
            return (f"Skill {slot} of {{ally}} {can} the {step.thing} of {{hero}}, who acts "
                    "right after.")
        return f"After skill {slot} of {{ally}}, {{hero}} acts right away."
    if chain.kind is Kind.CHOSEN:
        return f"Skill {slot} of {{ally}} can let {{hero}} act at once."
    if chain.kind is Kind.TURNS:
        return "With {ally} in front, {hero} acts right after each of its turns."
    if chain.kind is Kind.READY:
        return f"Skill {slot} of {{ally}} helps {{hero}} to have its skills ready."
    return _BY_TRIGGER.get(step.when, f"Skill {slot} of {{ally}} sets off {{hero}}." if (
        chain.kind is not Kind.CLOSER) else f"Skill {slot} of {{ally}} brings {{hero}} closer to "
        "its turn.")


_ELEMENT = "(fire|ice|earth|light|dark|aether)"
_WANTS_ELEMENT = re.compile(
    rf"\b{_ELEMENT}(?: and {_ELEMENT})? elemental (?:ally uses|allies)|"
    rf"\bally\b[a-z ]* is an? {_ELEMENT} elemental|\ball allies are {_ELEMENT} elemental")
_WANTS_HERO = re.compile(r"\bwhen ([a-z' ]+) is on the ally team\b")

# On one's own side: what a rule for all heroes takes from an ally.
_SPOILT: tuple[tuple[Callable[[Fact], bool], Callable[[Hero], object], str, int], ...] = (
    (lambda fact: _everybody(fact, "counterattack"), strikes_back,
     "{ally} cannot counterattack beside {hero}.", 2),
    (lambda fact: _everybody(fact, "revive"), revives,
     "{ally} cannot revive anybody beside {hero}.", 2),
    (lambda fact: _everybody(fact, "revive"), comes_back,
     "{ally} cannot come back to life beside {hero}.", 2),
    (lambda fact: _everybody(fact, "be granted Immortality"), makes_immortal,
     "{ally} cannot grant Immortality beside {hero}.", 2),
    (lambda fact: fact.what is What.FORBIDS and fact.thing.startswith("be faster than"),
     opening_move, "{hero} also keeps {ally} slower.", 1),
    (lambda fact: fact.what is What.STAT_DOWN and fact.who is Who.EVERYBODY
     and fact.thing == "Combat Readiness increases" and fact.amount == 100, pushes,
     "{hero} can also stop the Combat Readiness {ally} gives.", 1),
)


def _everybody(fact: Fact, thing: str) -> bool:
    return fact.what is What.FORBIDS and fact.thing == thing and fact.who in (
        Who.EVERYBODY, Who.OTHERS)


class Interplay:
    """Asked for every hero in every step, so each text is read only once."""

    def __init__(self, heroes: Mapping[str, Hero],
                 roles: Callable[[str], frozenset[Role]]) -> None:
        self._heroes = heroes
        self._reactions: dict[tuple[str, tuple[Rule, ...]], tuple[Reaction, ...]] = {}
        self._does: dict[tuple[Callable, str], bool] = {}
        self._chains = Chains(heroes, lambda hero: Role.DAMAGE in roles(hero))
        self._lost: dict[tuple[str, str, bool], tuple[tuple[Link, str, str], ...]] = {}
        self._openers = lambda hero: Role.OPENER in roles(hero)
        self._waits: dict[str, tuple[tuple[str, Callable[[str], bool], str, int], ...]] = {}

    def _doing(self, what: Callable[[Hero], object], hero: str) -> bool:
        key = what, hero
        if key not in self._does:
            self._does[key] = bool(what(self._heroes[hero]))
        return self._does[key]

    def _set_off(self, owner: str, field: Field | None) -> tuple[Reaction, ...]:
        """What can be set off in this hero, as far as the rules of this fight leave it."""
        held = () if field is None else tuple(
            rule for rule in STILLS if rule in field.standing and field.forbidden(owner, rule))
        key = owner, held
        if key not in self._reactions:
            self._reactions[key] = set_off(self._heroes[owner], (
                lambda fact: field.happens(owner, fact)) if held else None)
        return self._reactions[key]

    def reacts(self, owner: str, doer: str, field: Field | None = None) -> Link | None:
        """What `owner`, on the other side, gets out of what `doer` does. The strongest only.
        `field`: the state of the fight, which can keep either of them from it."""
        if owner not in self._heroes or doer not in self._heroes:
            return None
        for reaction in self._set_off(owner, field):
            # What any team sets off says nothing about this hero.
            if reaction.needs is not None and self._doing(reaction.needs, doer) and (
                    field is None or field.able(doer, reaction.needs, owner)):
                name = self._heroes[doer].name
                said = reaction.text.format(enemy=self._heroes[owner].name, mine=name)
                return Link(said, reaction.why, 2 if reaction.weight >= FORBIDS else 1,
                            f"With it, {said.split(' while ')[0]}" if reaction.weight >= FORBIDS
                            else f"Its skills punish {name}", owner)
        return None

    def punished(self, owner: str, pool: Iterable[str]) -> tuple[Reaction, tuple[str, ...]] | None:
        """Before the picks: which passive of `owner` most of these heroes would set off or be
        held back by, and who they are. Of equally many the one that matters more."""
        if owner not in self._heroes:
            return None
        best = None
        for reaction in self._set_off(owner, None):
            if reaction.needs is None:
                continue
            hit = tuple(hero for hero in pool if hero in self._heroes
                        and self._doing(reaction.needs, hero))
            if hit and (best is None or len(hit) > len(best[1])):
                best = reaction, hit
        return best

    def lost(self, field: Field, hero: str) -> tuple[tuple[Link, str, str], ...]:
        """What the rules of this fight take from this hero, and what its own rules take from
        others, beyond what `reacts` and `beside` say: whose loss it is, and by whom."""
        if hero not in field.own:
            return ()
        found = []
        for other in field.heroes:
            if other == hero:
                continue
            key = hero, other, field.own[hero] == field.own[other]
            if key not in self._lost:  # asked for every hero in every step
                self._lost[key] = self._losses(Field(
                    (field.heroes[hero], field.heroes[other]) if key[2] else (field.heroes[hero],),
                    () if key[2] else (field.heroes[other],), field.meanings, frozenset(filter(
                        self._openers, (hero, other))), field.readers), hero)
            found += self._lost[key]
        return tuple(found)

    def _losses(self, field: Field, hero: str) -> tuple[tuple[Link, str, str], ...]:
        """The same for two heroes by themselves."""
        found = []
        for one in field.heroes:
            for loss in field.losses(one):
                by = loss.rule.by
                # What an enemy can resist, nearly every team has somebody for: no argument.
                if hero not in (one, by) or one == by or loss.rule.lands:
                    continue
                across = field.own[one] != field.own[by]
                if loss.rule.lasts is not Lasts.LATER and not (across and (
                        loss.rule.rule in (Rule.SPEED, Rule.SOUL) or not loss.rule.whole)):
                    continue  # said there already
                found.append((Link(
                    f"{loss.text}.", loss.rule.why, loss.points,
                    f"With it, {loss.short}" if loss.short else "", by), one, by))
        return (*found, *self._ways_past(field, hero))

    @staticmethod
    def _ways_past(field: Field, hero: str) -> tuple[tuple[Link, str, str], ...]:
        """What one team relies on and the other one gets around: damage that is shared, and
        whoever cannot be held by what the opponent begins with."""
        found = []
        for one in field.heroes.values():
            for other in field.heroes.values():
                if field.own[one.id] == field.own[other.id] or hero not in (one.id, other.id):
                    continue
                if (carry := field.carry_of(other.id)) and (slot := past_sharing(one)):
                    found.append((Link(
                        f"Skill {slot} of {one.name} gets past the damage sharing of {other.name}.",
                        carry.why, AT_ONCE, f"Skill {slot} gets past the sharing of {other.name}",
                        one.id), other.id, one.id))
                elif carry and carry.front and (taken := takes_front(one)):
                    found.append((Link(
                        f"Skill {taken} of {one.name} takes out whoever carries the damage for "
                        f"{other.name}.", carry.why, AT_ONCE,
                        f"Skill {taken} takes out who protects their team", one.id),
                        other.id, one.id))
                if what := held_free(one, other):
                    found.append((Link(
                        f"{one.name} is immune to what {other.name} does to a whole team: {what}.",
                        "", 1, f"{other.name} cannot {what} it", one.id), other.id, one.id))
        return tuple(found)

    def beside(self, one: str, other: str, team: Iterable[str] = (),
               enemies: Iterable[str] = ()) -> tuple[Link, ...]:
        """What two heroes of one team do for or to each other, seen from `one`. Somebody else
        on either side can keep them from it."""
        if one not in self._heroes or other not in self._heroes:
            return ()
        found = (self._does_for(hero, ally, one, team, enemies)
                 for hero, ally in ((one, other), (other, one)))
        return tuple(filter(None, found))

    def leads(self, one: str, other: str) -> str:
        """The sentence by which `other` acts whenever `one` does, if `one` stands in front."""
        chain = self._chains.between(one, other)
        return chain.step.why if chain and chain.kind is Kind.TURNS else ""

    def _does_for(self, hero: str, ally: str, one: str, team: Iterable[str],
                  enemies: Iterable[str]) -> Link | None:
        """What `ally` does to `hero`: what it takes from it first, then for its turn."""
        names = {"hero": self._heroes[hero].name, "ally": self._heroes[ally].name}
        waits = [(said, why, points) for said, does, why, points in self._waiting(hero)
                 if does(ally)]
        taken = next((entry for entry in waits if entry[2] < 0), None)
        chain = None if taken else self._chains.between(ally, hero)
        if chain and self._chains.stopped(chain, team, enemies):
            chain = None
        if chain:
            return self._linked(chain, one, names)
        if not waits:
            return None
        said, why, points = taken or waits[0]
        mate = names["ally" if hero == one else "hero"]
        plain = f"Its skills work with your {mate}"
        if "gets stronger" in said:
            plain = f"Stronger beside your {mate}" if hero == one else f"Makes your {mate} stronger"
        return Link(said.format(**names), why, points, "" if points < 0 else plain, hero)

    def _linked(self, chain: Chain, one: str, names: dict[str, str]) -> Link:
        soon, mine = chain.kind is Kind.ACTS, chain.hero == one
        mate = names["ally" if mine else "hero"]
        plain = f"Its skills work with your {mate}"
        if soon or chain.kind is Kind.TURNS:
            plain = f"Moves right after your {mate}" if mine else (
                f"Your {mate} moves right after it")
        broken = f"Without {names['ally']}, {names['hero']} starts slowly" if soon else ""
        return Link(_chained(chain).format(**names), chain.step.why,
                    AT_ONCE if soon and not chain.step.every else 1,
                    plain, chain.hero, broken)

    def _waiting(self, hero: str) -> tuple[tuple[str, Callable[[str], bool], str, int], ...]:
        """What an ally has to do so that something happens at this hero."""
        if hero not in self._waits:
            self._waits[hero] = tuple(self._read(self._heroes[hero]))
        return self._waits[hero]

    def _read(self, hero: Hero):
        def doing(what):
            return lambda ally: self._doing(what, ally)

        spoils, feeds = [], []
        for fact in facts(hero):
            if fact.skill:
                continue  # it follows from what sets it off, which is a fact of its own
            why = f"Skill {fact.slot}: {fact.quote}"
            spoils += [(said, doing(who), why, -cost)
                       for fits, who, said, cost in _SPOILT if fits(fact)]
            if match := _WANTS_ELEMENT.search(f"{fact.if_} {fact.whom}"):
                wanted = {element.capitalize() for element in match.groups() if element}
                feeds.append(("{hero} gets stronger with {ally}, by the element.",
                              lambda ally, wanted=wanted: self._heroes[ally].element in wanted,
                              why, 1))
            if fact.who is Who.ALLY and fact.whom[:1].isupper():  # an ally by its name
                name = fact.whom.casefold()
            elif match := _WANTS_HERO.search(fact.if_):
                name = match[1]
            else:
                continue
            feeds.append(("{hero} and {ally} fight as a pair.", lambda ally, name=name:
                          self._heroes[ally].name.casefold() == name, why, 1))
        return [*spoils, *feeds]


def weighed(found: Iterable[tuple[Link | None, int, float | None, str]]
            ) -> tuple[list[Reason], list[Reason]]:
    """The findings about one hero as reasons for it and against it. Each comes with whether it
    is good (1) or bad (-1) news, how the matches of the two clearly went for the hero, above or
    below 0, or None if they say nothing clear, and who the other is."""
    good, bad = [], []
    for link, sign, went, other in found:
        if link is None:
            continue
        points = sign * link.points
        if went is not None and went * points < 0:
            continue  # what happened says otherwise
        (good if points > 0 else bad).append(Reason(
            Basis.SKILLS, link.text + (
                "" if went is None else " The counted matches hold that already."),
            points if went is None else 0, (other,), why=link.why, brief=link.text,
            plain=link.plain if points > 0 else ""))
    return _limited(good), _limited(bad)


def _limited(reasons: list[Reason]) -> list[Reason]:
    """At most MOST points together, the strongest first."""
    left, found = MOST, []
    for reason in sorted(reasons, key=lambda r: -abs(r.points)):
        points = min(left, abs(reason.points))
        left -= points
        found.append(replace(reason, points=points if reason.points > 0 else -points))
    return found
