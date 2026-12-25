"""Which two heroes of one team really change who acts, or fill what one of them lives on."""

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum

from draftiqe7.coach.board import (
    CRITICAL,
    FULL,
    OTHER,
    Board,
    Does,
    Event,
    Step,
    attacks,
    buff_name,
    is_buff,
    read_of,
    usable,
    wanted_buff,
    wanted_debuffs,
)
from draftiqe7.models.hero import Hero, Skill
from draftiqe7.skills.model import What, When, Who
from draftiqe7.skills.reader import facts


class Kind(StrEnum):
    """What one of a team does for another one's turn, the most important first."""

    ACTS = "acts right after"
    CHOSEN = "can be let act at once"
    TURNS = "acts with every turn"
    SETS_OFF = "is set off"
    READY = "has its skills ready"
    CLOSER = "gets closer to its turn"
    HELPS = "helps its team"


_RANK = tuple(Kind)
WORTH = 20.0  # percent of Combat Readiness below which a link is none
QUICK = 50.0  # from here on a push of its own soon brings a hero its next turn


@dataclass(frozen=True)
class Chain:
    kind: Kind
    giver: str
    slot: int  # the skill of the giver; 0: none in particular, or what it does at the start
    hero: str  # whose turn it is about
    step: Step


_PLAIN: dict[int, Hero] = {}


def _plain_hero(number: int, like: Hero) -> Hero:
    """Somebody who only attacks one enemy. What that sets off, anybody sets off."""
    if number not in _PLAIN:
        _PLAIN[number] = replace(like, id=f"plain:{number}", name="", version_of=None, skills=(
            Skill(1, None, "Attacks the enemy."),
            Skill(2, None, "Attacks the enemy.", cooldown=3)))
    return _PLAIN[number]


def _holds_back(hero: Hero) -> bool:
    """Whether a rule of this hero can take Combat Readiness or a resource from others."""
    return any(fact.what is What.STAT_DOWN and fact.who in (Who.ENEMIES, Who.EVERYBODY) and (
        fact.thing == "Combat Readiness increases" or fact.thing.endswith(" gained"))
        for fact in facts(hero))


class Chains:
    """Which two heroes of one team really change who acts. Each pair is worked out once.

    A skill of one hero is used, then the other one takes a turn and an enemy does. What the
    other one gets out of that counts, if it does not get it beside anybody who attacks."""

    def __init__(self, heroes: Mapping[str, Hero], deals_damage: Callable[[str], bool]) -> None:
        self._heroes, self._deals_damage = heroes, deals_damage
        self._kept: dict[tuple[str, str], Chain | None] = {}
        self._stops: dict[tuple[str, str, str, bool], bool] = {}
        self._usual: dict[str, dict[tuple, Step]] = {}

    def between(self, giver: str, hero: str) -> Chain | None:
        """The strongest of what `giver` does for the turn of `hero`."""
        key = giver, hero
        if key not in self._kept:
            self._kept[key] = self._find(self._heroes[giver], self._heroes[hero])
        return self._kept[key]

    def stopped(self, chain: Chain, team: Iterable[str], enemies: Iterable[str]) -> str:
        """Who else there keeps it from happening, or nobody."""
        there = (*((one, True) for one in team), *((one, False) for one in enemies))
        for other, own in there:
            if other in (chain.giver, chain.hero) or other not in self._heroes:
                continue
            key = chain.giver, chain.hero, other, own
            if key not in self._stops:
                self._stops[key] = self._is_stopped(chain, self._heroes[other], own)
            if self._stops[key]:
                return other
        return ""

    def _is_stopped(self, chain: Chain, other: Hero, own: bool) -> bool:
        if not _holds_back(other):
            return False
        giver, hero = self._heroes[chain.giver], self._heroes[chain.hero]
        beside, against = ((other,), ()) if own else ((), (other,))
        if chain.kind in (Kind.CHOSEN, Kind.TURNS):
            return not Board((giver, hero, *beside), against).rule(
                hero.id, "Combat Readiness increases", giver.id)
        found = _gets(giver, chain.slot, hero, beside, against).get(_key(chain.step))
        if found is None:
            return True
        # A full resource helps nobody whose Combat Readiness cannot rise.
        return chain.kind is Kind.ACTS and chain.step.does is Does.FILLS and not Board(
            (giver, hero, *beside), against).rule(
                hero.id, "Combat Readiness increases", giver.id)

    def _find(self, giver: Hero, hero: Hero) -> Chain | None:
        found = [*self._chosen(giver, hero), *self._every_turn(giver, hero)]
        if _asks(hero) & _offers(giver):
            usual = self._usual.get(hero.id)
            if usual is None:
                plain = _plain_hero(1, hero)
                usual = self._usual[hero.id] = _gets(plain, 1, hero) | _gets(plain, 2, hero)
            # 0: only what it gives when the fight begins
            for slot in (0, *usable(giver), *((1,) if 1 in read_of(giver).active else ())):
                for key, step in _gets(giver, slot, hero).items():
                    if key not in usual and _good_enough(step) and (kind := _kind(step)):
                        found.append(Chain(kind, giver.id, slot, hero.id, step))
        return min(found, key=lambda chain: _RANK.index(chain.kind), default=None)

    def _chosen(self, giver: Hero, hero: Hero) -> Iterator[Chain]:
        """A skill that brings an ally of the player's choice its turn: best for who hits."""
        if not self._deals_damage(hero.id):
            return
        board = Board((giver, hero), ())
        for slot in usable(giver):
            for fact in read_of(giver).active[slot]:
                if fact.what is What.PUSH and fact.who in (Who.ALLY, Who.OTHER_ALLY) and (
                        not fact.if_ and fact.chance is None) and (fact.amount or 0) * (
                        board.rule(hero.id, "Combat Readiness increases", giver.id)) >= FULL:
                    yield Chain(Kind.CHOSEN, giver.id, slot, hero.id, Step(
                        hero.id, Does.ACTS, slot, fact.quote, When.USE, giver.id))

    def _every_turn(self, giver: Hero, hero: Hero) -> Iterator[Chain]:
        """Who acts whenever the one in front does, beside somebody who soon acts again."""
        for sentence in read_of(hero).waits.get(When.ALLY_TURN_START, ()):
            for fact in sentence:
                if fact.what is What.PUSH and (fact.amount or 0) >= FULL and (
                        "foremost ally" in fact.if_) and _soon_again(giver) and Board(
                        (giver, hero), ()).rule(hero.id, "Combat Readiness increases", giver.id):
                    yield Chain(Kind.TURNS, giver.id, 0, hero.id, Step(
                        hero.id, Does.ACTS, fact.slot, fact.quote, fact.when, hero.id,
                        needs=(fact.if_,)))


# What one hero does that another one can wait for. Only a quick look, so that nobody has to be
# played through with somebody who offers nothing: thousands of pairs are asked about.
_HEARS = {When.ALLY_NO_ATTACK: "no attack", When.ALLY_ATTACKS_ALL: "attack on all",
          When.ALLY_EXTRA_TURN: "extra turn", When.ENEMY_PUSHED_BACK: "pushed back",
          When.ALLY_CRITS: "critical", When.ALLY_USES_BASIC: "basic"}
_ASKS: dict[int, tuple[Hero, frozenset[str]]] = {}
_OFFERS: dict[int, tuple[Hero, frozenset[str]]] = {}


def _once(kept: dict, hero: Hero, work: Callable[[Hero], Iterable[str]]) -> frozenset[str]:
    if (found := kept.get(id(hero))) is None:
        if len(kept) > 2000:
            kept.clear()
        found = kept[id(hero)] = hero, frozenset(work(hero))
    return found[1]


def _asks(hero: Hero) -> frozenset[str]:
    return _once(_ASKS, hero, _asked)


def _asked(hero: Hero) -> Iterator[str]:
    for fact in facts(hero):
        if fact.when in _HEARS:
            yield _HEARS[fact.when]
        for part in filter(None, fact.if_.split(", ")):
            if part in ("when the target does not have a buff", "when the target had no prior "
                        "buffs"):
                yield "bare"
            elif them := wanted_debuffs(part):
                yield from them
            elif wanted := wanted_buff(part):
                yield wanted


def _offers(hero: Hero) -> frozenset[str]:
    return _once(_OFFERS, hero, _offered)


def _offered(hero: Hero) -> Iterator[str]:
    read = read_of(hero)
    if any(attacks(read, slot) is False for slot in usable(hero)):
        yield "no attack"
    for fact in facts(hero):
        if fact.what is What.EXTRA_TURN:
            yield "extra turn"
        elif fact.what is What.PUSH_BACK:
            yield "pushed back"
        elif fact.what is What.ATTACK and fact.who is Who.ENEMIES:
            yield "attack on all"
        elif fact.what is What.STRIP and not fact.thing:
            yield "bare"
        elif fact.what is What.EXTRA_ATTACK and fact.who is not Who.SELF:
            yield "basic"
        elif fact.what is What.NOTE and fact.thing == "always makes a critical hit":
            yield "critical"
        elif fact.what is What.DEBUFF:
            yield fact.thing.casefold()
        elif is_buff(fact) and fact.who in (Who.ALLIES, Who.OTHER_ALLIES, Who.EVERYBODY):
            yield from (buff_name(fact), "a buff")


def _soon_again(hero: Hero) -> bool:
    return any(fact.who is Who.SELF and (fact.what is What.EXTRA_TURN or (
        fact.what is What.PUSH and (fact.amount or 0) >= QUICK))
        for slot in usable(hero) for fact in read_of(hero).active[slot])


def _good_enough(step: Step) -> bool:
    """For a link nothing may be left to luck but a Critical Hit, for which attackers are built.
    That a resource may need several of those hit is said in its words."""
    return step.chance is None and not {*step.needs} - {CRITICAL} and (
        not step.every or step.does is Does.FILLS)


# Triggers only some heroes give. What helps the team without anybody acting counts only here.
_OWN_TRIGGERS = frozenset({When.ALLY_ATTACKS_ALL, When.ALLY_NO_ATTACK, When.ALLY_EXTRA_TURN})


def _kind(step: Step) -> Kind | None:
    if step.does in (Does.ACTS, Does.FILLS) or (
            step.does is Does.EXTRA_TURN and step.when is not When.USE):
        return Kind.ACTS
    if step.does in (Does.ATTACKS, Does.EXTRA_TURN):
        return Kind.SETS_OFF
    if step.does is Does.READY:
        return Kind.READY
    if step.does is Does.HELPS:
        return Kind.HELPS if step.when in _OWN_TRIGGERS else None
    return Kind.CLOSER if step.does is Does.CLOSER and (step.amount or 0) >= WORTH else None


def _gets(giver: Hero, slot: int, hero: Hero, beside: tuple[Hero, ...] = (),
          against: tuple[Hero, ...] = ()) -> dict[tuple, Step]:
    """What the own skills of `hero` do because of this skill: at once, when an enemy uses a
    skill next, and when the hero takes its turn."""
    foe = _plain_hero(2, hero)
    board = Board((giver, hero, *beside), (foe, *against), later=True)
    if giver.id in {plain.id for plain in _PLAIN.values()}:
        board.on[OTHER].add("some debuff")  # which almost every team places
    if slot:
        board.use(giver.id, slot)
    steps = list(board.steps)
    theirs = board.copy()
    theirs.use(foe.id, 2)
    steps += theirs.steps
    for own in (1, *usable(hero)):
        if own in read_of(hero).active:
            turn = board.copy()
            turn.answer([Event(When.TURN_START, hero.id)], 0)
            begun = list(turn.steps)
            turn.use(hero.id, own)
            steps += [*begun, *turn.steps]
    found: dict[tuple, Step] = {}
    for step in steps:
        if step.hero == step.source == hero.id:
            found.setdefault(_key(step), step)
    return found


def _key(step: Step) -> tuple:
    return step.does, step.slot, step.when, step.quote
