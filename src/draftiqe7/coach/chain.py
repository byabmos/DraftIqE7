"""Who moves after whom: how a hero begins, and what one skill sets off in everybody else.

The facts of the skills say what each hero does and what it waits for. Here they are put
together: one hero lowers Combat Readiness, another gains Fighting Spirit from that, is full, and
acts at once. Everything is found by the facts, never by a name, and counted where the text
gives a number. Three things are kept apart: what is certain, what needs luck (`Step.chance`), and
what needs something nobody can see in the draft (`Step.needs`, in the words of the text).

What is not in the texts is not denied: they lack the last awakening, artifacts and sets. So
nothing here says that a hero has no Extra Turn. See docs/chains.md.
"""

import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum

from draftiqe7.calc.formulas import START
from draftiqe7.knowledge.openings import Cost, Opening, Openings, shipped
from draftiqe7.models.hero import Hero, Skill
from draftiqe7.skills.conditions import condition
from draftiqe7.skills.model import Fact, What, When, Who
from draftiqe7.skills.reader import facts, reading
from draftiqe7.skills.words import BUFFS, DEBUFFS

FULL = 100  # Combat Readiness and Fighting Spirit are full at this
DEEP = 4  # how many answers in a row are followed
ACTIONS = 5  # how many turns of the start are told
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


class Known(StrEnum):
    TEXT = "the skill texts decide it"
    ONLY = "no other skill is known to be ready"
    REVIEWED = "several sources say so"
    REPORTED = "one source says so"


@dataclass(frozen=True)
class First:
    """One of the first actions of a hero."""

    slot: int
    known: Known
    why: str
    soulburn: bool = False
    extra: bool = False  # it acts again right away


@dataclass(frozen=True)
class Begins:
    steps: tuple[First, ...]
    open: str = ""  # what nothing known decides, in words
    sources: tuple[str, ...] = ()  # the addresses, if the order was read somewhere


@dataclass(frozen=True)
class Turn:
    hero: str
    slot: int  # 0: open which skill
    by: Step | None = None  # what brought it its turn; None for the first
    extra: bool = False  # it acts again after this


@dataclass(frozen=True)
class Sequence:
    turns: tuple[Turn, ...]
    known: bool  # whether the Speeds decide who begins

    @property
    def helped(self) -> tuple[Turn, ...]:
        """Those another hero of the team brought their turn."""
        return tuple(turn for turn in self.turns if turn.by)


# --------------------------------------------------------------------- what a hero does by itself

@dataclass(frozen=True)
class _Read:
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


_READ: dict[int, tuple[Hero, _Read]] = {}


def _read(hero: Hero) -> _Read:
    kept = _READ.get(id(hero))
    if kept is None:
        if len(_READ) > 2000:
            _READ.clear()
        kept = _READ[id(hero)] = hero, _sorted(hero)
    return kept[1]


def _sorted(hero: Hero) -> _Read:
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
    return _Read(
        hero, {slot: tuple(found) for slot, found in sorted(active.items())},
        {when: tuple(map(tuple, groups.values())) for when, groups in waits.items()},
        tuple(fact for fact in said if fact.when is When.BATTLE_START), forms[0] if forms else "",
        frozenset(_name(fact) for fact in said if _is_buff(fact) and (
            fact.who.friendly and fact.who is not Who.OTHER_ALLIES)))


def _is_buff(fact: Fact) -> bool:
    return fact.what in (What.BUFF, What.BARRIER)


def _name(fact: Fact) -> str:
    return "barrier" if fact.what is What.BARRIER else fact.thing.casefold()


def _attacks(read: _Read, slot: int) -> bool | None:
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


def _usable(read: _Read, skill: Skill) -> bool:
    """A skill the player chooses on a turn. The data does not mark all passives: one that does
    nothing by itself, only what it sets off later, is none."""
    return skill.slot > 1 and not skill.passive and skill.slot in read.active and any(
        fact.what is not What.NOTE and not fact.skill and (
            not fact.if_.startswith("as ") or fact.if_.startswith(f"as {read.form}"))
        for fact in read.active[skill.slot])


def usable(hero: Hero) -> tuple[int, ...]:
    """The skills beside the basic one that are used on a turn."""
    read = _read(hero)
    return tuple(skill.slot for skill in hero.skills or () if _usable(read, skill))


def _waits_first(read: _Read, slot: int) -> str:
    """The sentence that starts the skill on cooldown, or nothing."""
    noted = next((fact.quote for fact in read.active.get(slot, ())
                  if fact.what is What.NOTE and "starts with its cooldown" in fact.thing), "")
    # Also where the rest of the sentence is not understood.
    return noted or next((unread.quote for unread in reading(read.hero).unread
                          if unread.slot == slot and _ON_COOLDOWN.search(unread.quote)), "")


_ON_COOLDOWN = re.compile(r"\bbegins the first battle with (?:a )?full skill cooldown", re.IGNORECASE)


def _starts_with(read: _Read, thing: str) -> float:
    """How much of a resource a hero has when the fight begins, by its own words."""
    return sum((FULL if fact.times == -1 and thing == "Fighting Spirit" else fact.amount or 0)
               for fact in read.begins if fact.what is What.GAIN and fact.thing == thing
               and not fact.if_)


_COST = re.compile(r"\(-(\d+) souls?\)", re.IGNORECASE)
_FREE = re.compile(r"\binstead of soul\b", re.IGNORECASE)


def _burns(read: _Read, soul: int) -> Iterator[tuple[int, str]]:
    """Soulburns that give an Extra Turn and can be paid for at the very start."""
    free = next((fact for found in read.waits.get(When.USES_SKILL, ()) for fact in found
                 if fact.what is What.EXTRA_TURN and "soulburn" in fact.if_
                 and _FREE.search(fact.quote)), None)
    for skill in reversed(read.hero.skills or ()):
        text = skill.soulburn or ""
        cost = _COST.search(text)
        if not cost or skill.slot > 1 and not skill.cooldown:
            continue
        if free:
            yield skill.slot, free.quote
        elif int(cost[1]) <= soul and "extra turn" in text.casefold():
            yield skill.slot, f"Soulburn: {text}"


def opening(hero: Hero, soul: int | None = 0, known: Openings | None = None) -> Begins:
    """In which order a hero uses its skills at the start, as far as it is known.

    `soul`: how much there is to begin with, 0 as long as no Warfare Rule gives any; None where
    nobody uses a Soulburn, as in the Arena. What several sources say comes first. Of the texts
    only what decides something counts: a skill that gives an Extra Turn costs none, so it comes
    before the others, and so does one that brings the state another one asks for. What a single
    source says fills only what is open then.
    """
    known = known or shipped()
    said = known.of(hero.id)
    if said and soul is None and any(burn for _, burn in said.order):
        said = None
    if said and said.reviewed:
        return _as_read(said)
    found = _worked_out(hero, soul, known)
    if said and not found.steps:
        return _as_read(said)
    cases = [f"{one.when}, {'sources say' if one.reviewed else 'one source says'}, it begins with "
             f"skill {one.order[0][0]}" for one in known.cases(hero.id)]
    return replace(found, open="; ".join(filter(None, (found.open, *cases))))


def _as_read(said: Opening) -> Begins:
    how = Known.REVIEWED if said.reviewed else Known.REPORTED
    return Begins(tuple(First(slot, how, said.why, burn) for slot, burn in said.order),
                  sources=tuple(source.url for source in said.sources))


def _worked_out(hero: Hero, soul: int | None, known: Openings) -> Begins:
    read = _read(hero)
    ready, waits, costs = [], [], []
    for skill in hero.skills or ():
        if not _usable(read, skill):
            continue
        if _waits_first(read, skill.slot):
            waits.append(skill.slot)
        elif skill.cooldown:
            ready.append(skill.slot)
        elif (cost := known.cost(hero.id, skill.slot)) and cost.reviewed and (
                cost.amount <= _starts_with(read, cost.resource)):
            ready.append(skill.slot)
        else:
            costs.append(_priced(skill.slot, cost))
    again = {slot: fact for slot in ready if (fact := _again(read, slot))}
    steps: list[First] = []
    burns = list(_burns(read, soul)) if soul is not None else []
    if len(burns) == 1 or burns and burns[0][0] in ready:
        slot, why = burns[0]
        steps.append(First(slot, Known.TEXT, why, soulburn=True, extra=True))
        ready = [one for one in ready if one != slot]
        again.pop(slot, None)
    if len(again) == 1:
        (slot, fact), = again.items()
        steps.append(First(slot, Known.TEXT, fact.quote, extra=True))
        ready.remove(slot)
    elif not again and len(ready) > 1 and (pair := _prepares(read, ready)):
        slot, fact = pair
        steps.append(First(slot, Known.TEXT, fact.quote))
        ready.remove(slot)
    if len(ready) == 1:
        steps.append(First(ready[0], Known.ONLY, _said(read, ready[0])))
        ready = []
    return Begins(tuple(steps), _left_open(ready, waits, costs, bool(steps)))


def _priced(slot: int, cost: Cost | None) -> str:
    if cost is None:
        return f"what skill {slot} costs is not known"
    price = f"costs {cost.amount} {cost.resource}" if cost.resource else (
        "has a cooldown and costs nothing")
    return f"skill {slot} {price}" + ("" if cost.reviewed else ", one source says")


def _left_open(ready: list[int], waits: list[int], costs: list[str], begun: bool) -> str:
    said = []
    if len(ready) > 1:
        said.append(f"which of its skills {' and '.join(map(str, ready))} comes first")
    if waits:
        said.append(f"when skill {waits[0]} is ready: it starts on cooldown, unless its gear "
                    "changes that")
    said += costs
    if not said and not begun:
        said.append("with what it begins")
    return "; ".join(said)


def _said(read: _Read, slot: int) -> str:
    return next((fact.quote for fact in read.active.get(slot, ())), "")


def _again(read: _Read, slot: int) -> Fact | None:
    """The fact that gives the hero another turn after this skill, right at the start."""
    alone = _Board((read.hero,), ())
    return next((fact for fact in read.active[slot] if fact.what is What.EXTRA_TURN
                 and fact.who is Who.SELF and fact.chance is None
                 and alone.holds(fact, read, _Event(When.USE, read.id, slot)) == ()), None)


def _prepares(read: _Read, ready: list[int]) -> tuple[int, Fact] | None:
    """A skill that attacks nobody and gives the hero what another one asks for."""
    for slot in ready:
        if _attacks(read, slot) is not False:
            continue
        for fact in read.active[slot]:
            if _is_buff(fact) and fact.who in (Who.SELF, Who.ALLIES) and any(
                    _wanted(part) == _name(fact) for other in ready if other != slot
                    for asked in read.active[other] for part in asked.if_.split(", ")):
                return slot, fact
    return None


# ------------------------------------------------------------------------------- the conditions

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


def _wanted(part: str) -> str:
    """The buff of its own a condition asks for, or nothing."""
    found = _HAS.fullmatch(part)
    if not found:
        return ""
    name = _LIKE.get(found[1], found[1])
    name = _LIKE.get(name.removeprefix("a ").removeprefix("an "), name)
    return name if name == "a buff" else name.removeprefix("a ").removeprefix("an ")


def _asked_of_them(part: str) -> tuple[str, ...]:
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
class _Event:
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
class _Board:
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
        self.sides = tuple(tuple(map(_read, side)) for side in (self.team, self.enemies))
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
                if _is_buff(fact):
                    for hero in () if self.later and fact.turns == 1 else everybody:
                        self.has.setdefault(hero, set()).add(_name(fact))
                elif fact.what is What.PUSH:
                    for hero in everybody:
                        self.ahead[hero] = self.ahead.get(hero, 0) + (fact.amount or 0)
            for thing in ("Fighting Spirit", "Focus"):
                if amount := _starts_with(read, thing):
                    self.points[read.id, thing] = amount

    def copy(self) -> "_Board":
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

    def _rule(self, hero: str, thing: str, doer: str) -> float:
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

    def holds(self, fact: Fact, read: _Read, event: _Event) -> tuple[str, ...] | None:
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

    def _so(self, part: str, read: _Read, event: _Event) -> bool | None:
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
        if asked := _asked_of_them(part):
            return bool(self.on[theirs] & {*asked}) or "a debuff" in asked and bool(
                self.on[theirs])
        if part in ("when the target does not have a buff", "when the target had no prior buffs"):
            return theirs in self.bare
        if _FOR_EACH_DEBUFF.fullmatch(part):
            return bool(self.on[theirs])
        if wanted := _wanted(part):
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
        event = _Event(When.USE, hero, slot)
        found: list[_Event] = []
        does = read.active.get(slot, ())
        for fact in does:
            self._do(fact, read, event, found)
        if any(unread.slot == slot and "immune to buffs" in unread.quote
               for unread in reading(read.hero).unread):
            self.no_buffs = True  # a battlefield on which no buff works
        found += self._of_use(read, slot, does)
        self._answer(found, 0)
        self._answer([_Event(When.TURN_END, hero), _Event(When.ANY_TURN_END, hero),
                      _Event(When.ALLY_TURN_END, hero)], 0)

    def _of_use(self, read: _Read, slot: int, does: tuple[Fact, ...]) -> Iterator[_Event]:
        """What using the skill is to others, whatever it does."""
        attack = _attacks(read, slot)
        yield _Event(When.USES_SKILL, read.id, slot)
        yield _Event(When.ALLY_USES_SKILL, read.id, slot)
        if slot == 1:
            yield _Event(When.USES_BASIC, read.id, slot)
            yield _Event(When.ALLY_USES_BASIC, read.id, slot)
        if attack is False:
            yield _Event(When.ALLY_NO_ATTACK, read.id, slot)
        if not attack:
            return
        hits = [fact for fact in does if fact.what is What.ATTACK and not fact.skill
                and self.holds(fact, read, _Event(When.USE, read.id, slot)) == ()]
        everybody = any(fact.who is Who.ENEMIES for fact in hits)
        yield _Event(When.ATTACKS, read.id, slot)
        yield _Event(When.ALLY_ATTACKS, read.id, slot, single=bool(hits) and all(
            fact.who is Who.ENEMY for fact in hits))
        if everybody:
            yield _Event(When.ALLY_ATTACKS_ALL, read.id, slot)
        notes = {fact.thing for fact in does if fact.what is What.NOTE}
        if "cannot make a critical hit" not in notes:
            needs = () if "always makes a critical hit" in notes else (CRITICAL,)
            yield _Event(When.CRITS, read.id, slot, needs=needs)
            yield _Event(When.ALLY_CRITS, read.id, slot, needs=needs)
        if any("extra attack" in fact.quote and fact.skill and self.holds(
                fact, read, _Event(When.USE, read.id, slot)) == () for fact in does):
            yield _Event(When.ALLY_EXTRA_ATTACKED, read.id, slot)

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

    def _answer(self, events: list[_Event], depth: int) -> None:
        if depth >= DEEP:
            return
        further: list[_Event] = []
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
            self._answer(further, depth + 1)

    def _sentence(self, sentence: tuple[Fact, ...], read: _Read, event: _Event,
                  further: list[_Event]) -> None:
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

    def _do(self, fact: Fact, read: _Read, event: _Event, further: list[_Event]) -> bool:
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
            case What.BUFF | What.BARRIER:
                for hero in self._reached(fact.who, read.id) if certain else ():
                    self.has.setdefault(hero, set()).add(_name(fact))
            case What.DEBUFF if fact.who.hostile:
                self.on[1 - mine].add(fact.thing.casefold())
            case What.STRIP if fact.who.hostile and not fact.thing:
                self.bare.add(1 - mine)
            case What.PUSH:
                self._push(fact, read, event, step, given, further)
            case What.PUSH_BACK if fact.who.hostile:
                hit = self._pushed_back(fact, 1 - mine)
                if hit:
                    further.append(_Event(
                        When.ENEMY_PUSHED_BACK, read.id, fact.slot, amount=fact.amount, hit=hit,
                        **{**given, "lands": True}))
            case What.EXTRA_TURN if fact.who is Who.SELF:
                self.steps.append(Step(read.id, Does.EXTRA_TURN, **step))
                further.append(_Event(When.ALLY_EXTRA_TURN, read.id, fact.slot, **given))
            case What.GAIN if fact.who is Who.SELF and fact.thing in ("Fighting Spirit", "Focus"):
                self._gain(fact, read, event, step)
            case What.ACTIVATE | What.EXTRA_ATTACK | What.DUAL_ATTACK if (
                    fact.who is Who.SELF and answers):
                self.steps.append(Step(read.id, Does.ATTACKS, thing=fact.thing, **step))
            case What.EXTRA_ATTACK if fact.who in (Who.ALLIES, Who.OTHER_ALLIES):
                for hero in self._reached(fact.who, read.id):  # each of them attacks
                    further.append(_Event(When.ALLY_USES_BASIC, hero, 1, **given))
            case What.COOLDOWN_RESET | What.COOLDOWN_DOWN if not fact.skill or answers:
                for hero in self._reached(fact.who, read.id):
                    if hero != doer or answers:
                        self.steps.append(Step(hero, Does.READY, amount=fact.amount, **step))
        return True

    def _push(self, fact: Fact, read: _Read, event: _Event, step: dict, given: dict,
              further: list[_Event]) -> None:
        doer, base = event.doer, fact.amount or 0
        if "combat readiness increased" in fact.grows:  # a share of what somebody gained
            base *= (event.amount or 0) / 100
        for hero in self._reached(fact.who, read.id):
            amount = base * self._rule(hero, "Combat Readiness increases", doer)
            if not amount:
                continue
            self.steps.append(Step(hero, Does.ACTS if amount >= FULL else Does.CLOSER,
                                   amount=amount, **step))
        if self._rule(read.id, "Combat Readiness increases", doer):
            further.append(_Event(When.ENEMY_PUSHED, read.id, fact.slot, amount=fact.amount,
                                  **given))

    def _pushed_back(self, fact: Fact, side: int) -> int:
        """How many of that side can lose Combat Readiness by it."""
        there = self.sides[side]
        can = [read for read in there if self._rule(read.id, "Combat Readiness decreases", "")]
        many = len(can) + max(0, FOES - len(there))  # those not yet known can lose some
        return many if fact.who is Who.ENEMIES else min(many, 1)

    def _gain(self, fact: Fact, read: _Read, event: _Event, step: dict) -> None:
        taken = "combat readiness" in fact.grows  # as much as somebody lost
        one = event.amount if taken else fact.amount
        if one is None:
            return
        one *= self._rule(read.id, f"{fact.thing} gained", event.doer)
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


# ------------------------------------------------------------------------------- the questions

def after(actor: str, slot: int, team: tuple[Hero, ...], enemies: tuple[Hero, ...] = ()
          ) -> tuple[Step, ...]:
    """What it sets off in everybody when `actor`, one of `team`, uses this skill at the start,
    the next answers included."""
    board = _Board(team, enemies)
    board.use(actor, slot)
    return tuple(board.steps)


def ahead(team: Iterable[Hero]) -> dict[str, float]:
    """The Combat Readiness each of a team starts with by a skill, beyond chance."""
    return {hero: min(FULL, amount) for hero, amount in _Board(tuple(team), ()).ahead.items()}


def begins_first(team: Iterable[Hero], speeds: Mapping[str, float]) -> str:
    """Who of one team is certain to act first, by the Speeds and what they start ahead with.
    Empty if a Speed is missing or two are too close."""
    team = tuple(team)
    if not team or any(not speeds.get(hero.id) for hero in team):
        return ""
    start = ahead(team)
    ways = {hero.id: (FULL - start.get(hero.id, 0)) / speeds[hero.id] for hero in team}
    first = min(ways, key=ways.get)
    # Everybody may start up to 5% further by chance.
    luck = {hero: START * FULL / speeds[hero] for hero in ways}
    return first if all(ways[first] < ways[hero] - luck[hero]
                        for hero in ways if hero != first) else ""


def sequence(team: tuple[Hero, ...], enemies: tuple[Hero, ...] = (),
             speeds: Mapping[str, float] | None = None, soul: int | None = 0,
             known: Openings | None = None) -> Sequence | None:
    """The likely start of one team: who begins, and who gets a turn from that.

    It is told from a hero whose first skill brings another one its turn: from whoever is
    certain to begin, if that is such a hero. None if there is none."""
    first = begins_first(team, speeds or {})
    ways = [Sequence(_play(hero.id, team, enemies, soul, known), hero.id == first)
            for hero in team]
    return max((one for one in ways if one.helped),
               key=lambda one: (one.known, len(one.helped), -len(one.turns)), default=None)


# ------------------------------------------------------------------------------- two of one team

class Kind(StrEnum):
    """What one of a team does for another one's turn, the most important first."""

    ACTS = "acts right after"
    CHOSEN = "can be let act at once"
    TURNS = "acts with every turn"
    SETS_OFF = "is set off"
    READY = "has its skills ready"
    CLOSER = "gets closer to its turn"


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
            return not _Board((giver, hero, *beside), against)._rule(
                hero.id, "Combat Readiness increases", giver.id)
        found = _gets(giver, chain.slot, hero, beside, against).get(_key(chain.step))
        if found is None:
            return True
        # A full resource helps nobody whose Combat Readiness cannot rise.
        return chain.kind is Kind.ACTS and chain.step.does is Does.FILLS and not _Board(
            (giver, hero, *beside), against)._rule(
                hero.id, "Combat Readiness increases", giver.id)

    def _find(self, giver: Hero, hero: Hero) -> Chain | None:
        found = [*self._chosen(giver, hero), *self._every_turn(giver, hero)]
        if _asks(hero) & _offers(giver):
            usual = self._usual.get(hero.id)
            if usual is None:
                usual = self._usual[hero.id] = _gets(_plain_hero(1, hero), 2, hero)
            for slot in (0, *usable(giver)):  # 0: only what it gives when the fight begins
                for key, step in _gets(giver, slot, hero).items():
                    if key not in usual and _good_enough(step) and (kind := _kind(step)):
                        found.append(Chain(kind, giver.id, slot, hero.id, step))
        return min(found, key=lambda chain: _RANK.index(chain.kind), default=None)

    def _chosen(self, giver: Hero, hero: Hero) -> Iterator[Chain]:
        """A skill that brings an ally of the player's choice its turn: best for who hits."""
        if not self._deals_damage(hero.id):
            return
        board = _Board((giver, hero), ())
        for slot in usable(giver):
            for fact in _read(giver).active[slot]:
                if fact.what is What.PUSH and fact.who in (Who.ALLY, Who.OTHER_ALLY) and (
                        not fact.if_ and fact.chance is None) and (fact.amount or 0) * (
                        board._rule(hero.id, "Combat Readiness increases", giver.id)) >= FULL:
                    yield Chain(Kind.CHOSEN, giver.id, slot, hero.id, Step(
                        hero.id, Does.ACTS, slot, fact.quote, When.USE, giver.id))

    def _every_turn(self, giver: Hero, hero: Hero) -> Iterator[Chain]:
        """Who acts whenever the one in front does, beside somebody who soon acts again."""
        for sentence in _read(hero).waits.get(When.ALLY_TURN_START, ()):
            for fact in sentence:
                if fact.what is What.PUSH and (fact.amount or 0) >= FULL and (
                        "foremost ally" in fact.if_) and _soon_again(giver) and _Board(
                        (giver, hero), ())._rule(hero.id, "Combat Readiness increases", giver.id):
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
            elif them := _asked_of_them(part):
                yield from them
            elif wanted := _wanted(part):
                yield wanted


def _offers(hero: Hero) -> frozenset[str]:
    return _once(_OFFERS, hero, _offered)


def _offered(hero: Hero) -> Iterator[str]:
    read = _read(hero)
    if any(_attacks(read, slot) is False for slot in usable(hero)):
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
        elif _is_buff(fact) and fact.who in (Who.ALLIES, Who.OTHER_ALLIES, Who.EVERYBODY):
            yield from (_name(fact), "a buff")


def _soon_again(hero: Hero) -> bool:
    return any(fact.who is Who.SELF and (fact.what is What.EXTRA_TURN or (
        fact.what is What.PUSH and (fact.amount or 0) >= QUICK))
        for slot in usable(hero) for fact in _read(hero).active[slot])


def _good_enough(step: Step) -> bool:
    """For a link nothing may be left to luck but a Critical Hit, for which attackers are built.
    That a resource may need several of those hit is said in its words."""
    return step.chance is None and not {*step.needs} - {CRITICAL} and (
        not step.every or step.does is Does.FILLS)


def _kind(step: Step) -> Kind | None:
    if step.does in (Does.ACTS, Does.FILLS) or (
            step.does is Does.EXTRA_TURN and step.when is not When.USE):
        return Kind.ACTS
    if step.does in (Does.ATTACKS, Does.EXTRA_TURN):
        return Kind.SETS_OFF
    if step.does is Does.READY:
        return Kind.READY
    return Kind.CLOSER if step.does is Does.CLOSER and (step.amount or 0) >= WORTH else None


def _gets(giver: Hero, slot: int, hero: Hero, beside: tuple[Hero, ...] = (),
          against: tuple[Hero, ...] = ()) -> dict[tuple, Step]:
    """What the own skills of `hero` do because of this skill: at once, when an enemy uses a
    skill next, and when the hero takes its turn."""
    foe = _plain_hero(2, hero)
    board = _Board((giver, hero, *beside), (foe, *against), later=True)
    if giver.id in {plain.id for plain in _PLAIN.values()}:
        board.on[OTHER].add("some debuff")  # which almost every team places
    if slot:
        board.use(giver.id, slot)
    steps = list(board.steps)
    theirs = board.copy()
    theirs.use(foe.id, 2)
    steps += theirs.steps
    for own in (1, *usable(hero)):
        if own in _read(hero).active:
            turn = board.copy()
            turn._answer([_Event(When.TURN_START, hero.id)], 0)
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


def _play(first: str, team: tuple[Hero, ...], enemies: tuple[Hero, ...], soul: int | None,
          known: Openings | None) -> tuple[Turn, ...]:
    board = _Board(team, enemies)
    left = {hero.id: list(opening(hero, soul, known).steps) for hero in team}
    turns: list[Turn] = []
    waiting: list[tuple[str, Step | None]] = [(first, None)]
    while waiting and len(turns) < ACTIONS:
        hero, by = waiting.pop(0)
        step = left[hero].pop(0) if left[hero] else None
        if step is None:
            turns.append(Turn(hero, 0, by))
            continue  # which skill is open, so what follows is not known either
        board.use(hero, step.slot)
        extra = step.soulburn or any(one.hero == hero and one.does is Does.EXTRA_TURN and one.sure
                                     for one in board.steps)
        turns.append(Turn(hero, step.slot, by, extra))
        if extra and left[hero]:
            waiting.insert(0, (hero, None))
        for one in board.steps:
            if one.hero != hero and board.side[one.hero] == OWN and one.does in (
                    Does.ACTS, Does.EXTRA_TURN) and not one.needs and one.chance is None and all(
                    one.hero != waits for waits, _ in waiting):
                waiting.append((one.hero, one))
    return tuple(turns)


# ------------------------------------------------------------------------------------- in words

def begun(found: Begins) -> str:
    """The first skills of a hero in words, where more than habit decides their order."""
    if len(found.steps) < 2 or found.steps[0].known is Known.ONLY:
        return ""
    said = [f"skill {step.slot}" + (" with a Soulburn" if step.soulburn else "") + (
        " and an Extra Turn" if step.extra else "") for step in found.steps]
    by = ", one source says" if found.steps[0].known is Known.REPORTED else ""
    return f"It begins with {', then '.join(said)}{by}."


def told(found: Sequence, name: Callable[[str], str]) -> str:
    """The start of a team in one or two short sentences, or nothing if nobody helps another."""
    said, before = [], None
    for n, turn in enumerate(found.turns):
        then = f"skill {turn.slot}" if turn.slot else ""
        if turn.extra:
            then += " and an Extra Turn"
        if turn.by:
            how = ("can act right after" if turn.by.every else "acts right after"
                   ) if turn.by.does is Does.ACTS else "gets an Extra Turn"
            lead = f"If skill {before.slot} of {name(before.hero)} lands, " if turn.by.lands else (
                f"After skill {before.slot} of {name(before.hero)}, ")
            said.append(f"{lead}{name(turn.hero)} {how}{': ' + then if then else ''}.")
        if turn.slot:
            before = turn
    return " ".join(said)
