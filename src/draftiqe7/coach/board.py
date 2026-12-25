"""The fight right after its start, as far as the texts tell it: one skill, and all answers to it.

The facts of the skills say what each hero does and what it waits for. A `Board` puts them
together: one hero lowers Combat Readiness, another gains Fighting Spirit from that, is full, and
acts at once. Everything is found by the facts, never by a name, and counted where the text
gives a number. Three things are kept apart: what is certain, what needs luck (`Step.chance`), and
what needs something nobody can see in the draft (`Step.needs`, in the words of the text).
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from enum import StrEnum

from draftiqe7.models.hero import Hero, Skill
from draftiqe7.skills.conditions import condition
from draftiqe7.skills.model import Fact, What, When, Who
from draftiqe7.skills.reader import facts, reading
from draftiqe7.skills.words import BUFFS, DEBUFFS

FULL = 100  # Combat Readiness and Fighting Spirit are full at this
DEEP = 4  # how many answers in a row are followed
FOES = 4  # who fights on the other side, as long as nobody knows them

CRITICAL = "if it is a Critical Hit"

OWN, OTHER = 0, 1  # the side of whoever acts, and the other one


class Does(StrEnum):
    ACTS = "acts at once"
    EXTRA_TURN = "gets an Extra Turn"
    FILLS = "has its resource full"
    GAINS = "gains a resource"
    CLOSER = "gains Combat Readiness"
    ATTACKS = "is set off"
    READY = "has its skills ready sooner"
    HELPS = "helps its team"


@dataclass(frozen=True)
class Step:
    """What one action does to one hero."""

    hero: str
    does: Does
    slot: int  # its own skill that answers, or the skill of the actor that reaches it
    quote: str
    when: When  # what its skill waited for; USE: the actor's skill reaches it directly
    source: str = ""  # whose skill it is: the hero's own, or the actor's
    thing: str = ""  # the resource
    amount: float | None = None  # after this step, for a resource; else how much it gains
    chance: int | None = None  # percent; None: no chance is named
    needs: tuple[str, ...] = ()  # what else has to be so
    lands: bool = False  # it rests on an effect the opponent can resist
    every: bool = False  # it is only enough if it counts for every enemy hit

    @property
    def sure(self) -> bool:
        return self.chance is None and not self.needs and not self.every

    @property
    def why(self) -> str:
        return f"Skill {self.slot}: {self.quote}"


# What a hero does by itself

@dataclass(frozen=True)
class Read:
    """The facts of a hero, sorted once for everybody who asks."""

    hero: Hero
    active: dict[int, tuple[Fact, ...]]  # by the skill, what happens when it is used
    waits: dict[When, tuple[tuple[Fact, ...], ...]]  # by the trigger, sentence by sentence
    begins: tuple[Fact, ...]
    form: str  # of a hero with two forms: the one it starts in
    gives: frozenset[str]  # the buffs it can have by itself

    @property
    def id(self) -> str:
        return self.hero.id


_READ: dict[int, tuple[Hero, Read]] = {}


def read_of(hero: Hero) -> Read:
    kept = _READ.get(id(hero))
    if kept is None:
        if len(_READ) > 2000:
            _READ.clear()
        kept = _READ[id(hero)] = hero, _sorted(hero)
    return kept[1]


def _sorted(hero: Hero) -> Read:
    active: dict[int, list[Fact]] = {}
    waits: dict[When, dict[tuple[int, str], list[Fact]]] = {}
    said, forms = facts(hero), []
    for fact in said:
        if match := re.match(r"as ([^,]+)", fact.if_):
            forms.append(match[1])
        if fact.when is When.USE:
            active.setdefault(fact.slot, []).append(fact)
        elif fact.when not in (When.ALWAYS, When.BATTLE_START):
            # A sentence is one answer, and what it sets off belongs to it.
            groups = waits.setdefault(fact.when, {})
            starter = next((key for key, found in groups.items() if fact.skill and key[0] == (
                fact.slot) and any(one.thing == fact.skill for one in found)), None)
            groups.setdefault(starter or (fact.slot, fact.quote), []).append(fact)
    return Read(
        hero, {slot: tuple(found) for slot, found in sorted(active.items())},
        {when: tuple(map(tuple, groups.values())) for when, groups in waits.items()},
        tuple(fact for fact in said if fact.when is When.BATTLE_START), forms[0] if forms else "",
        frozenset(buff_name(fact) for fact in said if is_buff(fact) and (
            fact.who.friendly and fact.who is not Who.OTHER_ALLIES)))


def is_buff(fact: Fact) -> bool:
    return fact.what in (What.BUFF, What.BARRIER)


def buff_name(fact: Fact) -> str:
    return "barrier" if fact.what is What.BARRIER else fact.thing.casefold()


def attacks(read: Read, slot: int) -> bool | None:
    """Whether the skill attacks. None: a part of it is not understood and could be that."""
    if any(fact.what in (What.ATTACK, What.EXTRA_DAMAGE) for fact in read.active.get(slot, ())):
        return True
    skill = next(skill for skill in read.hero.skills or () if skill.slot == slot)
    if any("damage dealt" in line.casefold() for line in skill.enhancements or () if line):
        return True
    left = any(unread.slot == slot and (not skill.enhancements or "attacks" in
                                        unread.quote.casefold())
               for unread in reading(read.hero).unread)
    return None if left else False


def chosen(read: Read, skill: Skill) -> bool:
    """A skill the player chooses on a turn. The data does not mark all passives: one that does
    nothing by itself, only what it sets off later, is none."""
    return skill.slot > 1 and not skill.passive and skill.slot in read.active and any(
        fact.what is not What.NOTE and not fact.skill and (
            not fact.if_.startswith("as ") or fact.if_.startswith(f"as {read.form}"))
        for fact in read.active[skill.slot])


def usable(hero: Hero) -> tuple[int, ...]:
    """The skills beside the basic one that are used on a turn."""
    read = read_of(hero)
    return tuple(skill.slot for skill in hero.skills or () if chosen(read, skill))


def starts_with(read: Read, thing: str) -> float:
    """How much of a resource a hero has when the fight begins, by its own words."""
    return sum((FULL if fact.times == -1 and thing == "Fighting Spirit" else fact.amount or 0)
               for fact in read.begins if fact.what is What.GAIN and fact.thing == thing
               and not fact.if_)


# The conditions

_LIKE = {"immortal": "immortality", "enraged": "rage", "deified": "deify", "a barrier": "barrier",
         "stunned": "stun", "sealed": "seal", "asleep": "sleep", "burned": "burn",
         "silenced": "silence", "poisoned": "poison", "targeted": "target", "bleeding": "bleed",
         "stealthed": "stealth", "invincible": "invincibility", "buffed": "a buff",
         "debuffed": "a debuff", "any buff": "a buff"}
_HAS = re.compile(r"(?:when|if)(?: the caster (?:is|has))?(?: already)?(?: granted)? "
                  r"([a-z' ()]+)")
_ON_THEM = re.compile(r"(?:when|if)(?: used against)? (?:the|an) (?:target|enemy) "
                      r"(?:is|has|had|inflicted)(?: inflicted)?(?: with)? ([a-z' ()]+)")
_BY_WHOM = re.compile(r"by an enemy inflicted with ([a-z' ]+)")
_PLACE = re.compile(r"\bforemost\b|\bin the (?:front|back) row\b|\bwith the (?:high|low)est\b|"
                    r"\bwith the most\b")
_IS_FULL = re.compile(r"when (?:the caster's )?fighting spirit is (?:full|100)")
_ENOUGH = re.compile(r"when (?:the caster's )?(?:stacked )?(fighting spirit|focus) is (?:at )?"
                     r"(\d+)(?: or (?:more|higher))?(?: after attacking or being attacked)?")
_ALWAYS_SO = re.compile(
    r"regardless of .*|if the attack hits|when the enemy is not an elite or boss monster|"
    r"during battle|when (?:the target|the enemy) is a hero|if the target is a hero|"
    r"when this skill is (?:available according to cooldown count|not on cooldown)|"
    r"if it was not triggered by a dual attack|instead")
_FOR_EACH_DEBUFF = re.compile(r"for each debuff inflicted on (?:the target|all enemies|an enemy|"
                              r"the enemy)")
_OWN_TURN = frozenset({"on the caster's turn", "when it is the caster's turn",
                       "when used on the caster's turn", "at the end of the turn"})


def wanted_buff(part: str) -> str:
    """The buff of its own a condition asks for, or nothing."""
    found = _HAS.fullmatch(part)
    if not found:
        return ""
    name = _LIKE.get(found[1], found[1])
    name = _LIKE.get(name.removeprefix("a ").removeprefix("an "), name)
    return name if name == "a buff" else name.removeprefix("a ").removeprefix("an ")


def wanted_debuffs(part: str) -> tuple[str, ...]:
    """The debuffs on an enemy one of which a condition asks for, or nothing."""
    found = _BY_WHOM.search(part) or _ON_THEM.fullmatch(part)
    if not found:
        return ()
    name = found[1].removesuffix(" after the attack")
    if name in ("a debuff", "debuffed"):
        return ("a debuff",)
    names = [_LIKE.get(one.removeprefix("a "), one) for one in name.split(" or ")]
    return tuple(DEBUFFS[one].casefold() for one in names) if all(
        one in DEBUFFS for one in names) else ()


@dataclass(frozen=True)
class Event:
    """Something that has happened, for everybody whose skill waits for it."""

    when: When
    doer: str
    slot: int = 0
    single: bool = False  # an attack on one enemy
    amount: float | None = None  # of Combat Readiness, for one of those hit
    hit: int = 1  # how many
    chance: int | None = None
    needs: tuple[str, ...] = ()
    lands: bool = False
    follows: bool = False  # it happens because of an answer, not by the skill that was used


@dataclass
class Board:
    """The fight right after its start, as far as the texts tell it. Side 0 acts."""

    team: tuple[Hero, ...]
    enemies: tuple[Hero, ...]
    has: dict[str, set[str]] = field(default_factory=dict)  # buffs, by hero
    on: tuple[set[str], set[str]] = field(default_factory=lambda: (set(), set()))  # debuffs
    bare: set[int] = field(default_factory=set)  # sides that were stripped of their buffs
    points: dict[tuple[str, str], float] = field(default_factory=dict)
    filled: dict[str, Step] = field(default_factory=dict)  # what made Fighting Spirit full
    ahead: dict[str, float] = field(default_factory=dict)  # Combat Readiness given at the start
    done: set[int] = field(default_factory=set)  # answers of this action
    steps: list[Step] = field(default_factory=list)
    no_buffs: bool = False
    later: bool = False  # not the first turn: what lasts one turn only is over

    def __post_init__(self) -> None:
        self.sides = tuple(tuple(map(read_of, side)) for side in (self.team, self.enemies))
        self.side = {read.id: n for n, side in enumerate(self.sides) for read in side}
        rules = [(n, read, fact) for n, side in enumerate(self.sides) for read in side
                 for fact in reading(read.hero).facts if fact.when in (
                     When.ALWAYS, When.BATTLE_START) and fact.what in (
                     What.STAT_DOWN, What.STAT_UP, What.IMMUNE)]
        self.rules = rules
        for read in (*self.sides[OWN], *self.sides[OTHER]):
            for fact in read.begins:
                if fact.if_ or (fact.chance or 100) < 100:
                    continue
                everybody = self._reached(fact.who, read.id)
                if is_buff(fact):
                    for hero in () if self.later and fact.turns == 1 else everybody:
                        self.has.setdefault(hero, set()).add(buff_name(fact))
                elif fact.what is What.PUSH:
                    for hero in everybody:
                        self.ahead[hero] = self.ahead.get(hero, 0) + (fact.amount or 0)
            for thing in ("Fighting Spirit", "Focus"):
                if amount := starts_with(read, thing):
                    self.points[read.id, thing] = amount

    def copy(self) -> "Board":
        """The same moment once more, with nothing told yet."""
        found = replace(self, steps=[], done=set())
        found.has = {hero: set(names) for hero, names in self.has.items()}
        found.on = (set(self.on[OWN]), set(self.on[OTHER]))
        found.bare, found.points = set(self.bare), dict(self.points)
        found.filled = dict(self.filled)
        found.no_buffs = self.no_buffs
        return found

    # Whom something reaches

    def _reached(self, who: Who, doer: str) -> tuple[str, ...]:
        """Those a text names for certain. Whoever the player picks or a stat decides is not."""
        own = [read.id for read in self.sides[self.side[doer]]]
        if who is Who.SELF:
            return (doer,)
        if who in (Who.ALLIES, Who.EVERYBODY):
            return tuple(own)
        if who is Who.OTHER_ALLIES:
            return tuple(hero for hero in own if hero != doer)
        return ()

    def rule(self, hero: str, thing: str, doer: str) -> float:
        """By what a gain of this hero is multiplied, by the rules of everybody there."""
        side, share = self.side[hero], 1.0
        held = [fact for _, read, fact in self.rules if read.id == hero]
        if any(fact.what is What.IMMUNE and fact.thing == thing for fact in held):
            return 0.0
        free = any(fact.what is What.IMMUNE and fact.thing == f"fewer {thing}" for fact in held)
        for n, read, fact in self.rules:
            if fact.thing not in (thing, "every resource gained" if thing.endswith(
                    " gained") else thing) or fact.what is What.IMMUNE:
                continue
            reaches = (fact.who is Who.EVERYBODY or fact.who is Who.ENEMIES and n != side
                       or fact.who is Who.ALLIES and n == side
                       or fact.who is Who.SELF and read.id == hero)
            if not reaches or free and fact.what is What.STAT_DOWN:
                continue
            if "on the caster's turn" in fact.if_ and read.id != doer:
                continue
            if fact.if_.startswith("as ") and not fact.if_.startswith(f"as {read.form}"):
                continue
            part = (fact.amount or 0) / 100
            share *= 1 + part if fact.what is What.STAT_UP else max(0.0, 1 - part)
        return share

    # Conditions

    def holds(self, fact: Fact, read: Read, event: Event) -> tuple[str, ...] | None:
        """None: it is not so. Else what remains open, in the words of the text."""
        needs = []
        for part in filter(None, fact.if_.split(", ")):
            for one in part.split(" and the caster ") if part.startswith("if it was not") else (
                    part,):
                one = f"if the caster {one}" if one is not part and not one.startswith(
                    "if ") else one
                so = self._so(one, read, event)
                if so is False:
                    return None
                if so is None:
                    needs.append(one)
        return tuple(dict.fromkeys(needs))

    def _so(self, part: str, read: Read, event: Event) -> bool | None:
        mine, theirs = self.side[read.id], 1 - self.side[read.id]
        if part.startswith("as "):
            return part == f"as {read.form}"
        if part.startswith("with a ") and part.endswith("% chance"):
            return True  # counted in `_chance`
        if "except for the caster" in part and event.doer == read.id:
            return False
        if part in _OWN_TURN:
            return event.doer == read.id and not event.follows
        if _ALWAYS_SO.fullmatch(part):
            return True
        if _IS_FULL.fullmatch(part):
            return self.points.get((read.id, "Fighting Spirit"), 0) >= FULL
        if enough := _ENOUGH.fullmatch(part):
            thing = "Focus" if enough[1] == "focus" else "Fighting Spirit"
            return self.points.get((read.id, thing), 0) >= int(enough[2])
        if asked := wanted_debuffs(part):
            return bool(self.on[theirs] & {*asked}) or "a debuff" in asked and bool(
                self.on[theirs])
        if part in ("when the target does not have a buff", "when the target had no prior buffs"):
            return theirs in self.bare
        if _FOR_EACH_DEBUFF.fullmatch(part):
            return bool(self.on[theirs])
        if wanted := wanted_buff(part):
            had = self.has.get(read.id, set())
            if wanted in had or wanted == "a buff" and had:
                return not self.no_buffs
            if self.later and (wanted in read.gives or wanted == "a buff" and read.gives):
                return None  # later on it may have given itself that
            if wanted == "a buff":
                return False
            if wanted in read.gives or wanted in BUFFS or wanted == "barrier":
                return False
        if "single attack" in part:
            return event.single
        if _PLACE.search(part):
            return None
        if (said := condition(part)) and said.whens:
            return True  # the trigger itself
        return None

    # What happens

    def use(self, hero: str, slot: int) -> None:
        """The hero uses a skill on its turn, and everybody answers."""
        read = next(one for one in self.sides[self.side[hero]] if one.id == hero)
        self.done, self.steps = set(), []
        event = Event(When.USE, hero, slot)
        found: list[Event] = []
        does = read.active.get(slot, ())
        for fact in does:
            self._do(fact, read, event, found)
        if any(unread.slot == slot and "immune to buffs" in unread.quote
               for unread in reading(read.hero).unread):
            self.no_buffs = True  # a battlefield on which no buff works
        found += self._of_use(read, slot, does)
        self.answer(found, 0)
        self.answer([Event(When.TURN_END, hero), Event(When.ANY_TURN_END, hero),
                      Event(When.ALLY_TURN_END, hero)], 0)

    def _of_use(self, read: Read, slot: int, does: tuple[Fact, ...]) -> Iterator[Event]:
        """What using the skill is to others, whatever it does."""
        attack = attacks(read, slot)
        yield Event(When.USES_SKILL, read.id, slot)
        yield Event(When.ALLY_USES_SKILL, read.id, slot)
        if slot == 1:
            yield Event(When.USES_BASIC, read.id, slot)
            yield Event(When.ALLY_USES_BASIC, read.id, slot)
        if attack is False:
            yield Event(When.ALLY_NO_ATTACK, read.id, slot)
        if not attack:
            return
        hits = [fact for fact in does if fact.what is What.ATTACK and not fact.skill
                and self.holds(fact, read, Event(When.USE, read.id, slot)) == ()]
        everybody = any(fact.who is Who.ENEMIES for fact in hits)
        yield Event(When.ATTACKS, read.id, slot)
        yield Event(When.ALLY_ATTACKS, read.id, slot, single=bool(hits) and all(
            fact.who is Who.ENEMY for fact in hits))
        if everybody:
            yield Event(When.ALLY_ATTACKS_ALL, read.id, slot)
        notes = {fact.thing for fact in does if fact.what is What.NOTE}
        if "cannot make a critical hit" not in notes:
            needs = () if "always makes a critical hit" in notes else (CRITICAL,)
            yield Event(When.CRITS, read.id, slot, needs=needs)
            yield Event(When.ALLY_CRITS, read.id, slot, needs=needs)
        if any("extra attack" in fact.quote and fact.skill and self.holds(
                fact, read, Event(When.USE, read.id, slot)) == () for fact in does):
            yield Event(When.ALLY_EXTRA_ATTACKED, read.id, slot)

    # For the other side the same event has another name.
    _ACROSS = {When.ALLY_USES_SKILL: When.ENEMY_USES_SKILL,
               When.ALLY_NO_ATTACK: When.ENEMY_NO_ATTACK,
               When.ALLY_ATTACKS_ALL: When.ATTACKED_WITH_ALL,
               When.ALLY_EXTRA_TURN: When.ENEMY_EXTRA_TURN,
               When.ALLY_TURN_END: When.ENEMY_TURN_END}
    _GLOBAL = frozenset({When.ANY_TURN_END})
    _TO_THEM = frozenset({When.ENEMY_PUSHED, When.ALLY_EXTRA_ATTACKED})  # only they notice
    _SELF_TOO = frozenset({When.ENEMY_PUSHED_BACK})  # what its own skill does to an enemy counts
    _OWN = frozenset({When.ATTACKS, When.USES_SKILL, When.USES_BASIC, When.CRITS, When.TURN_END,
                      When.TURN_START})  # only whoever does it

    def answer(self, events: list[Event], depth: int) -> None:
        if depth >= DEEP:
            return
        further: list[Event] = []
        for event in events:
            mine = self.side[event.doer]
            across = self._ACROSS.get(event.when)
            for n, side in enumerate(self.sides):
                when = event.when if n == mine or event.when in self._GLOBAL else across
                if event.when in self._TO_THEM:
                    when = event.when if n != mine else None
                if when is None:
                    continue
                for read in side:
                    if event.when in self._OWN:
                        if read.id != event.doer:
                            continue
                    elif read.id == event.doer and event.when not in self._GLOBAL and (
                            event.when not in self._SELF_TOO):
                        continue
                    for sentence in read.waits.get(when, ()):
                        self._sentence(sentence, read, event, further)
        if further:
            self.answer(further, depth + 1)

    def _sentence(self, sentence: tuple[Fact, ...], read: Read, event: Event,
                  further: list[Event]) -> None:
        """One answer. What it uses up is taken away only once all of it has been looked at."""
        spent = []
        for fact in sentence:
            key = id(fact)
            if key in self.done:
                continue
            if fact.what is What.SPEND:
                if self.holds(fact, read, event) == ():
                    spent.append(fact)
                continue
            if self._do(fact, read, event, further) and (
                    fact.what is not What.GAIN):
                self.done.add(key)
        for fact in spent:
            key = read.id, fact.thing
            self.points[key] = 0 if fact.times == -1 or fact.amount is None else max(
                0, self.points.get(key, 0) - fact.amount)

    def _do(self, fact: Fact, read: Read, event: Event, further: list[Event]) -> bool:
        """Whether the fact came true. Then its effect holds, and what follows is noted."""
        needs = self.holds(fact, read, event)
        if needs is None:
            return False
        needs = tuple(dict.fromkeys((*event.needs, *needs)))
        chance = _chance(event.chance, fact)
        mine = self.side[read.id]
        answers = event.when is not When.USE
        doer = event.doer
        lands, every = event.lands, False
        if (full := self.filled.get(read.id)) and any(map(_IS_FULL.fullmatch,
                                                          fact.if_.split(", "))):
            # It rests on whatever filled it.
            lands, every, chance = full.lands, full.every, full.chance or chance
            needs = tuple(dict.fromkeys((*full.needs, *needs)))
        step = dict(slot=fact.slot, quote=fact.quote, when=event.when if answers else When.USE,
                    source=read.id, chance=chance, needs=needs, lands=lands, every=every)
        given = dict(chance=chance, needs=needs, lands=lands, follows=answers)
        certain = not needs and chance is None
        match fact.what:
            case What.HEAL | What.CLEANSE if answers and fact.who.friendly:
                self.steps.append(Step(read.id, Does.HELPS, **step))
            case What.BUFF | What.BARRIER:
                if answers and fact.who is not Who.SELF:
                    self.steps.append(Step(read.id, Does.HELPS, thing=fact.thing, **step))
                for hero in self._reached(fact.who, read.id) if certain else ():
                    self.has.setdefault(hero, set()).add(buff_name(fact))
            case What.DEBUFF if fact.who.hostile:
                self.on[1 - mine].add(fact.thing.casefold())
            case What.STRIP if fact.who.hostile and not fact.thing:
                self.bare.add(1 - mine)
            case What.PUSH:
                self._push(fact, read, event, step, given, further)
            case What.PUSH_BACK if fact.who.hostile:
                hit = self._pushed_back(fact, 1 - mine)
                if hit:
                    further.append(Event(
                        When.ENEMY_PUSHED_BACK, read.id, fact.slot, amount=fact.amount, hit=hit,
                        **{**given, "lands": True}))
            case What.EXTRA_TURN if fact.who is Who.SELF:
                self.steps.append(Step(read.id, Does.EXTRA_TURN, **step))
                further.append(Event(When.ALLY_EXTRA_TURN, read.id, fact.slot, **given))
            case What.GAIN if fact.who is Who.SELF and fact.thing in ("Fighting Spirit", "Focus"):
                self._gain(fact, read, event, step)
            case What.ACTIVATE | What.EXTRA_ATTACK | What.DUAL_ATTACK if (
                    fact.who is Who.SELF and answers):
                self.steps.append(Step(read.id, Does.ATTACKS, thing=fact.thing, **step))
            case What.EXTRA_ATTACK if fact.who in (Who.ALLIES, Who.OTHER_ALLIES):
                for hero in self._reached(fact.who, read.id):  # each of them attacks
                    further.append(Event(When.ALLY_USES_BASIC, hero, 1, **given))
            case What.COOLDOWN_RESET | What.COOLDOWN_DOWN if not fact.skill or answers:
                for hero in self._reached(fact.who, read.id):
                    if hero != doer or answers:
                        self.steps.append(Step(hero, Does.READY, amount=fact.amount, **step))
        return True

    def _push(self, fact: Fact, read: Read, event: Event, step: dict, given: dict,
              further: list[Event]) -> None:
        doer, base = event.doer, fact.amount or 0
        if "combat readiness increased" in fact.grows:  # a share of what somebody gained
            base *= (event.amount or 0) / 100
        for hero in self._reached(fact.who, read.id):
            amount = base * self.rule(hero, "Combat Readiness increases", doer)
            if not amount:
                continue
            self.steps.append(Step(hero, Does.ACTS if amount >= FULL else Does.CLOSER,
                                   amount=amount, **step))
        if self.rule(read.id, "Combat Readiness increases", doer):
            further.append(Event(When.ENEMY_PUSHED, read.id, fact.slot, amount=fact.amount,
                                  **given))

    def _pushed_back(self, fact: Fact, side: int) -> int:
        """How many of that side can lose Combat Readiness by it."""
        there = self.sides[side]
        can = [read for read in there if self.rule(read.id, "Combat Readiness decreases", "")]
        many = len(can) + max(0, FOES - len(there))  # those not yet known can lose some
        return many if fact.who is Who.ENEMIES else min(many, 1)

    def _gain(self, fact: Fact, read: Read, event: Event, step: dict) -> None:
        taken = "combat readiness" in fact.grows  # as much as somebody lost
        one = event.amount if taken else fact.amount
        if one is None:
            return
        one *= self.rule(read.id, f"{fact.thing} gained", event.doer)
        if not one:
            return
        key, before = (read.id, fact.thing), self.points.get((read.id, fact.thing), 0)
        many = event.hit if taken else 1
        # One of several heard of, or all of them: the text does not say which is counted.
        self.points[key] = before + one * many
        full = fact.thing == "Fighting Spirit" and before < FULL <= self.points[key]
        every = full and before + one < FULL
        step = {**step, "every": every}
        found = Step(read.id, Does.FILLS if full else Does.GAINS, thing=fact.thing,
                     amount=min(FULL, self.points[key]) if fact.thing == "Fighting Spirit"
                     else self.points[key], **step)
        self.steps.append(found)
        if full:
            self.filled[read.id] = found


def _chance(before: int | None, fact: Fact) -> int | None:
    """Two chances in a row."""
    named = re.search(r"\bwith a (\d+)% chance", fact.if_)
    parts = [part for part in (before, fact.chance, int(named[1]) if named else None)
             if part is not None and part < 100]
    if not parts:
        return None
    share = 1.0
    for part in parts:
        share *= part / 100
    return round(share * 100)
