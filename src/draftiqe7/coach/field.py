"""The state of the fight: what holds for everybody before anything else is judged.

Some skills change the rules for all: nobody may be faster than one hero, nobody else
counterattacks, a whole team cannot be buffed, or one hero carries most of the damage of its team.
Every other module asks here first, and none may conclude past it. What is read comes from the
facts of the skills (`draftiqe7.skills`) and from what the hero data says a named buff does. A rule
holds only as long as the hero who brings it lives, so each one names that hero.

Three strengths are told apart (`Lasts`): from the first second on, only on the turns of one hero,
and for some turns once a skill was used. Only the first may silence another line altogether.
See docs/thinking.md.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from draftiqe7.coach.passives import (
    OTHERS_OF_MINE,
    comes_back,
    gains,
    has,
    heals_somebody,
    makes_immortal,
    pushes,
    revives,
    strikes_back,
)
from draftiqe7.coach.roles import opening_move
from draftiqe7.models.hero import Hero
from draftiqe7.skills.model import Fact, What, When, Who
from draftiqe7.skills.reader import facts, reading

WHOLLY = 100


class Rule(StrEnum):
    """What is taken from somebody."""

    SPEED = "Speed"
    READINESS = "Combat Readiness"
    COUNTER = "counterattacks"
    REVIVAL = "revival"
    IMMORTALITY = "Immortality"
    BUFFS = "buffs"
    DEBUFFS = "debuffs"
    HEALING = "healing"
    SPIRIT = "Fighting Spirit"
    FOCUS = "Focus"
    SOUL = "Soul"


class Lasts(StrEnum):
    STANDS = "as long as it lives"  # from the start of the battle on
    ITS_TURN = "on its own turn"
    LATER = "for some turns, after a skill"


_STRENGTH = {lasts: place for place, lasts in enumerate(Lasts)}


@dataclass(frozen=True)
class Standing:
    """One rule, and the hero with whom it ends."""

    rule: Rule
    by: str
    reach: Who  # EVERYBODY, OTHERS or ENEMIES, seen from `by`
    lasts: Lasts
    slot: int
    quote: str
    percent: float = WHOLLY  # how much is taken; for SPEED: the share of its own that is left
    lands: bool = False  # the opponent can resist it
    ready: bool = True  # False: the skill starts on cooldown, so it comes late

    @property
    def why(self) -> str:
        return f"Skill {self.slot}: {self.quote}"

    @property
    def whole(self) -> bool:
        return self.percent >= WHOLLY or self.rule is Rule.SPEED


@dataclass(frozen=True)
class Carry:
    """Damage of a whole team that somebody else takes."""

    by: str
    front: bool  # the foremost of its team carries it; else `by` does
    percent: float
    slot: int
    quote: str

    @property
    def why(self) -> str:
        return f"Skill {self.slot}: {self.quote}"


class Guards(StrEnum):
    LESS = "takes less damage"
    NOTHING = "takes nothing from the first hits"
    HIDDEN = "cannot be chosen as a target"


@dataclass(frozen=True)
class Guard:
    """What keeps a hit on one hero from arriving."""

    kind: Guards
    percent: float  # of the damage that does not arrive
    start: bool  # from the start of the battle; else once its skill was used
    slot: int
    quote: str

    @property
    def why(self) -> str:
        return f"Skill {self.slot}: {self.quote}"


@dataclass(frozen=True)
class Loss:
    """What a hero rests on and cannot do here."""

    hero: str
    rule: Standing
    text: str  # as it is said, with the names in it
    points: int  # 2: it never works here; 1: only for a while, or in part
    short: str = ""  # the same without whose rule it is


# What a battlefield or a buff does, where the hero data only gives its name. In our own words, from
# the publisher's texts as they were read on 2026-12-24: the game record of the publisher for the
# first (Notos, skill 3) and a copy of its notice for the second (Kawerik, skill 3).
MEANINGS: Mapping[str, str] = {
    "sanctuary of battle": "All Heroes are immune to buffs and debuffs.",
    "mana field": "When attacked, consumes 10 Fighting Spirit, nullifying damage from skills.",
}

_FIELD = re.compile(r"\bchanges the battlefield into the ([A-Za-z' ]+)")
_FASTER = re.compile(r"be faster than (\d+)%")
_SHARES = re.compile(r"(\d+)% damage shar", re.IGNORECASE)
_LESS = re.compile(r"when attacked,? (?:grants )?(\d+)% damage reduction", re.IGNORECASE)
_NOTHING = re.compile(r"nullif\w+ (?:all )?(?:the )?damage|neutralizes all the damage|"
                      r"negates damage", re.IGNORECASE)
_HIDDEN = re.compile(r"\bcannot be (?:targeted|selected)\b", re.IGNORECASE)
_NOT_ITSELF = re.compile(r"allies except", re.IGNORECASE)
# The same said by a debuff on the whole other team, by its name in the facts, and in sentences no
# rule reads yet.
_TAKEN = {"Cannot Buff": Rule.BUFFS, "Block": Rule.BUFFS, "Cannot Counterattack": Rule.COUNTER,
          "Bind": Rule.COUNTER, "Restrict": Rule.READINESS, "Unhealable": Rule.HEALING}
_SAID = ((re.compile(r"\bunable to be buffed\b"), Rule.BUFFS),
         (re.compile(r"\bunable to counterattack\b"), Rule.COUNTER))
_FORBIDDEN = {"counterattack": Rule.COUNTER, "revive": Rule.REVIVAL,
              "be granted Immortality": Rule.IMMORTALITY}
_LOWERED = {"Combat Readiness increases": (Rule.READINESS,), "Health recovered": (Rule.HEALING,),
            "Fighting Spirit gained": (Rule.SPIRIT,), "Focus gained": (Rule.FOCUS,),
            "Soul gained": (Rule.SOUL,),
            "every resource gained": (Rule.SPIRIT, Rule.FOCUS, Rule.SOUL)}
_IMMUNE = {Rule.READINESS: ("Combat Readiness increases", "fewer Combat Readiness increases"),
           Rule.BUFFS: ("buffs",), Rule.DEBUFFS: ("debuffs",)}
_ALL = (Who.EVERYBODY, Who.OTHERS, Who.ENEMIES)


def plainly(name: str) -> str:
    """The name of a buff without what the data adds in brackets."""
    return re.sub(r" \(.*", "", name).casefold()


def _form(hero: Hero) -> str:
    """Of a hero with two forms the one it starts in."""
    return next((match[1] for fact in facts(hero) if (match := re.match(r"as ([^,]+)", fact.if_))),
                "")


def _waits(hero: Hero, slot: int) -> bool:
    return any(fact.slot == slot and fact.what is What.NOTE and "cooldown" in fact.thing
               and "starts" in fact.thing for fact in facts(hero))


def _when(hero: Hero, fact: Fact) -> Lasts | None:
    """How long a rule in the text of a skill holds. None: only in a case nobody can foresee."""
    if fact.when not in (When.ALWAYS, When.BATTLE_START):
        return Lasts.LATER if fact.when is When.USE else None
    if not fact.if_ or "elite or boss" in fact.if_ or fact.if_ == f"as {_form(hero)}":
        return Lasts.STANDS
    return Lasts.ITS_TURN if "on the caster's turn" in fact.if_ else Lasts.LATER


def rules_of(hero: Hero, meanings: Mapping[str, str] = MEANINGS) -> tuple[Standing, ...]:
    """Every rule this hero brings for others, on both sides, the lasting ones first."""
    found: dict[tuple[Rule, Lasts], Standing] = {}

    def add(rule: Rule, reach: Who, lasts: Lasts, slot: int, quote: str, percent=WHOLLY,
            lands=False) -> None:
        found.setdefault((rule, lasts), Standing(
            rule, hero.id, reach, lasts, slot, quote, percent, lands, not _waits(hero, slot)))

    for fact in facts(hero):
        if fact.who not in _ALL or (lasts := _when(hero, fact)) is None or fact.skill:
            continue
        if fact.what is What.FORBIDS:
            if limit := _FASTER.search(fact.thing):
                add(Rule.SPEED, fact.who, lasts, fact.slot, fact.quote, float(limit[1]))
            elif rule := _FORBIDDEN.get(fact.thing):
                add(rule, fact.who, lasts, fact.slot, fact.quote)
        elif fact.what is What.STAT_DOWN:
            for rule in _LOWERED.get(fact.thing, ()):
                add(rule, fact.who, lasts, fact.slot, fact.quote, fact.amount or 0)
        elif fact.what is What.DEBUFF and fact.when is When.USE and (
                rule := _TAKEN.get(fact.thing)):
            add(rule, fact.who, Lasts.LATER, fact.slot, fact.quote, lands=True)
    for unread in reading(hero).unread:
        if match := _FIELD.search(unread.quote):
            meaning = meanings.get(plainly(match[1].strip()), "")
            if "all heroes are immune to buffs" in meaning.casefold():
                quote = f"{unread.quote} {match[1].strip()}: {meaning}"
                add(Rule.BUFFS, Who.EVERYBODY, Lasts.LATER, unread.slot, quote)
                if "debuffs" in meaning:
                    add(Rule.DEBUFFS, Who.EVERYBODY, Lasts.LATER, unread.slot, quote)
        elif "all enemies" in unread.quote.casefold():
            for words, rule in _SAID:
                if words.search(unread.quote):
                    add(rule, Who.ENEMIES, Lasts.LATER, unread.slot, unread.quote, lands=True)
    return tuple(sorted(found.values(), key=lambda one: _STRENGTH[one.lasts]))


def carried_by(hero: Hero, meanings: Mapping[str, str] = MEANINGS) -> Carry | None:
    """The damage of its team this hero moves to somebody, from the start of the battle on."""
    for fact in facts(hero):
        if fact.when not in (When.ALWAYS, When.BATTLE_START) or fact.if_:
            continue
        if fact.what is What.DAMAGE_SHARE and fact.who in OTHERS_OF_MINE:
            return Carry(hero.id, False, fact.amount or 0, fact.slot, fact.quote)
        if fact.what is What.BUFF and (
                share := _SHARES.search(meanings.get(fact.thing.casefold(), ""))):
            if fact.who in (Who.SELF, Who.FRONT_ALLY):
                return Carry(hero.id, fact.who is Who.FRONT_ALLY, float(share[1]), fact.slot,
                             f"{fact.quote} {fact.thing.capitalize()}: "
                             f"{meanings[fact.thing.casefold()]}")
    return None


def past_sharing(hero: Hero) -> int:
    """The skill that hits past damage sharing, or 0."""
    return max((fact.slot for fact in facts(hero) if fact.what is What.IGNORES
                and fact.thing == "damage sharing"), default=0)


def guards_of(hero: Hero, meanings: Mapping[str, str] = MEANINGS) -> tuple[Guard, ...]:
    """What makes hits on this hero worth less. Only what a named buff or a number says."""
    found: dict[Guards, Guard] = {}
    for fact in facts(hero):
        if fact.who not in (Who.SELF, Who.ALLIES):
            continue
        start = fact.when in (When.ALWAYS, When.BATTLE_START)
        if fact.what is What.LESS_DAMAGE and fact.when in (When.ALWAYS, When.ATTACKED) and (
                fact.who is Who.SELF and fact.amount and not fact.if_):
            guard = Guard(Guards.LESS, fact.amount, True, fact.slot, fact.quote)
        elif fact.what is What.BUFF and (start or fact.when is When.USE and fact.slot > 1):
            means = meanings.get(fact.thing.casefold(), "")
            said = f"{fact.quote} {fact.thing}: {means}"
            if less := _LESS.search(means):
                guard = Guard(Guards.LESS, float(less[1]), start, fact.slot, said)
            elif _NOTHING.search(means):
                guard = Guard(Guards.NOTHING, WHOLLY, start, fact.slot, said)
            elif _HIDDEN.search(means) and not _NOT_ITSELF.search(means) and (
                    fact.who is Who.SELF):
                guard = Guard(Guards.HIDDEN, WHOLLY, start, fact.slot, said)
            else:
                continue
        else:
            continue
        kept = found.get(guard.kind)
        if kept is None or guard.start and not kept.start:
            found[guard.kind] = guard
    return tuple(found.values())


# What a hero rests on

_WIDE = (Who.ALLIES, Who.OTHER_ALLIES)
_ASKED = re.compile(r"\b(?:is|has|had) (?:already )?(?:granted |in )?(?:a |an )?([a-z' ]+)")
_GRANTS = re.compile(r"\bgrant(?:s|ing) ([a-z' ]+) to all (?:other )?allies\b")
_NAMED = {"immortality": "immortal", "deify": "deified", "rage": "enraged"}


def lives_on_buffs(hero: Hero) -> tuple[int, str]:
    """The skill whose point is a buff for the whole team, or one that another of its skills asks
    for, and that buff. A buff beside something else is no such thing: nearly everybody has one."""
    asked = " ".join(fact.if_ for fact in facts(hero))
    for fact in facts(hero):
        if fact.what is not What.BUFF or fact.when not in (When.USE, When.TURN_START) or (
                fact.slot < 2):
            continue
        name = fact.thing.casefold()
        if fact.who in _WIDE and name not in ("skill nullifier", "immunity"):
            return fact.slot, fact.thing
        if fact.who is Who.SELF and plainly(name) in _NAMED and any(
                re.search(rf"\b{word}\b", asked) for word in (name, _NAMED[plainly(name)])):
            return fact.slot, fact.thing
    for unread in reading(hero).unread:
        if unread.slot > 1 and (match := _GRANTS.search(unread.quote)):
            return unread.slot, match[1]
    return 0, ""


def lives_on_debuffs(hero: Hero) -> int:
    """The skill that weakens or stops all enemies by debuffs, or 0."""
    return max((fact.slot for fact in facts(hero) if fact.what is What.DEBUFF
                and fact.who is Who.ENEMIES and fact.slot > 1 and fact.when is When.USE), default=0)


def lives_on_soul(hero: Hero) -> bool:
    """Whether a skill needs Soul beyond a Soulburn, which nearly everybody has."""
    return has(hero, What.GAIN, What.SPEND, thing="Soul")


def _gives_readiness(hero: Hero) -> bool:
    return pushes(hero) and any(fact.what is What.PUSH and fact.who in OTHERS_OF_MINE
                                and fact.slot > 1 for fact in facts(hero))


# Which rule takes what from whom, how it is said, and whether a rule in part (half the gains)
# or for a while still matters.
_RESTS: tuple[tuple[Rule, object, str], ...] = (
    (Rule.COUNTER, strikes_back, "{hero} cannot counterattack"),
    (Rule.REVIVAL, revives, "{hero} cannot revive anybody"),
    (Rule.REVIVAL, comes_back, "{hero} cannot come back to life"),
    (Rule.IMMORTALITY, makes_immortal, "{hero} cannot grant Immortality"),
    (Rule.SPEED, opening_move, "{hero} cannot move first"),
    (Rule.READINESS, _gives_readiness, "{hero} gives no Combat Readiness"),
    (Rule.SPIRIT, gains("Fighting Spirit"), "{hero} gains no Fighting Spirit"),
    (Rule.FOCUS, gains("Focus"), "{hero} gains no Focus"),
    (Rule.SOUL, lives_on_soul, "{hero} gets no Soul for its skills"),
)
_LESS_OF = {Rule.READINESS: "{hero} gives less Combat Readiness",
            Rule.HEALING: "{hero} heals less", Rule.SPIRIT: "{hero} gains less Fighting Spirit",
            Rule.FOCUS: "{hero} gains less Focus", Rule.SOUL: "{hero} gets less out of Soul"}
_SOONER = "Skill {slot} of {hero} works only before skill {last} of {by}"


@dataclass
class Field:
    """Both teams as far as they are known. The first one is the player's."""

    mine: tuple[Hero, ...]
    theirs: tuple[Hero, ...] = ()
    meanings: Mapping[str, str] = field(default_factory=lambda: MEANINGS)
    openers: frozenset[str] | None = None  # who is made to move first; None: by the skills only
    readers: dict[str, tuple] = field(default_factory=dict)  # shared, so nobody is read twice

    def __post_init__(self) -> None:
        self.heroes = {hero.id: hero for hero in (*self.theirs, *self.mine)}
        self.own = {hero.id: hero in self.mine for hero in self.heroes.values()}
        self.rules = tuple(rule for hero in self.heroes.values() for rule in self._read(hero)[0])
        self.standing = {one.rule for one in self.rules if one.lasts is Lasts.STANDS}

    def _read(self, hero: Hero) -> tuple[tuple[Standing, ...], Carry | None, tuple[Guard, ...]]:
        kept = self.readers.get(hero.id)
        if kept is None:
            kept = self.readers[hero.id] = (
                rules_of(hero, self.meanings), carried_by(hero, self.meanings),
                guards_of(hero, self.meanings))
        return kept

    def without(self, *gone: str) -> "Field":
        """The same without somebody: what only held while it was there is over."""
        return Field(tuple(hero for hero in self.mine if hero.id not in gone),
                     tuple(hero for hero in self.theirs if hero.id not in gone),
                     self.meanings, self.openers, self.readers)

    # Rules

    def reaches(self, rule: Standing, hero: str) -> bool:
        if rule.reach is Who.OTHERS and rule.by == hero:
            return False
        if rule.reach is Who.ENEMIES and self.own.get(rule.by) == self.own.get(hero):
            return False
        known = self.heroes.get(hero)
        return known is None or not any(
            fact.what is What.IMMUNE and fact.when is When.ALWAYS and fact.who is Who.SELF
            and fact.thing in _IMMUNE.get(rule.rule, ()) and (
                not fact.if_ or fact.if_ == f"as {_form(known)}") for fact in facts(known))

    def over(self, hero: str, rule: Rule, *lasts: Lasts) -> Standing | None:
        """What takes this from a hero, the strongest first; of the named strengths only."""
        found = [one for one in self.rules if one.rule is rule
                 and (not lasts or one.lasts in lasts) and self.reaches(one, hero)]
        return min(found, key=lambda one: (_STRENGTH[one.lasts], -one.percent), default=None)

    def forbidden(self, hero: str, rule: Rule) -> Standing | None:
        """What takes this from a hero altogether, from the first second on."""
        found = self.over(hero, rule, Lasts.STANDS)
        return found if found and found.whole else None

    @property
    def limit(self) -> Standing | None:
        """Who keeps everybody else slower."""
        return next((one for one in self.rules if one.rule is Rule.SPEED
                     and one.lasts is Lasts.STANDS), None)

    def happens(self, hero: str, fact: Fact) -> bool:
        """Whether something a skill says can happen here at all."""
        if fact.what is What.COUNTERATTACK or fact.what is What.BUFF and (
                fact.thing == "Counterattack"):
            return not self.forbidden(hero, Rule.COUNTER)
        if fact.what is What.REVIVE or fact.what is What.BUFF and fact.thing == "Revive":
            return not self.forbidden(hero, Rule.REVIVAL)
        if fact.what is What.BUFF and fact.thing == "Immortality" and self.forbidden(
                hero, Rule.IMMORTALITY):
            return False
        if fact.what in (What.BUFF, What.BARRIER) and self.forbidden(hero, Rule.BUFFS):
            return False
        if fact.what is What.PUSH and fact.who.friendly:
            reached = [hero] if fact.who is Who.SELF else [
                one for one in self.own if self.own[one] == self.own.get(hero)] or [hero]
            return any(not self.forbidden(one, Rule.READINESS) for one in reached)
        if fact.what is What.GAIN and fact.thing in (Rule.SPIRIT, Rule.FOCUS):
            return not self.forbidden(hero, Rule(fact.thing))
        return True

    def able(self, hero: str, does: object, against: str = "") -> bool:
        """Whether a hero whose skills do this can do it here. `against`: the one enemy whose
        own rule is the news, so it does not count."""
        rule = next((rule for rule, what, _ in _RESTS if what is does), None) or (
            Rule.READINESS if does is pushes else None)
        return rule is None or not (taken := self.forbidden(hero, rule)) or taken.by == against

    # What rests on it

    def losses(self, hero: str) -> tuple[Loss, ...]:
        """What of this hero does not work beside or against the others, the worst first."""
        found, known = [], self.heroes.get(hero)
        if known is None:
            return ()
        name = known.name

        def by(rule: Standing) -> str:
            return self.heroes[rule.by].name

        for rule, rests, said in _RESTS:
            if not rests(known) or rule is Rule.SPEED and self.openers is not None and (
                    hero not in self.openers):
                continue
            taken = self.over(hero, rule, Lasts.STANDS)
            if taken and taken.by != hero and taken.whole:
                found.append(Loss(hero, taken, f"{said.format(hero=name)} while {by(taken)} is "
                                  "there", 2, said.format(hero=name)))
            elif taken and taken.by != hero and rule in _LESS_OF:
                found.append(Loss(hero, taken, f"{_LESS_OF[rule].format(hero=name)} while "
                                  f"{by(taken)} is there", 1, _LESS_OF[rule].format(hero=name)))
        if heals_somebody(known) and (taken := self.over(hero, Rule.HEALING, Lasts.STANDS)):
            found.append(Loss(hero, taken, f"{_LESS_OF[Rule.HEALING].format(hero=name)} while "
                              f"{by(taken)} is there", 1))
        buff, _ = lives_on_buffs(known)
        for slot, rule in ((buff, Rule.BUFFS), (lives_on_debuffs(known), Rule.DEBUFFS)):
            if slot and (taken := self.over(hero, rule, Lasts.LATER)) and taken.by != hero:
                found.append(Loss(hero, taken, _SOONER.format(
                    slot=slot, hero=name, last=taken.slot, by=by(taken)), 1))
        return tuple(sorted(found, key=lambda loss: -loss.points))

    # Damage

    def carries(self, own: bool) -> tuple[Carry, ...]:
        """Who carries the damage of one team, the largest share first."""
        found = [carry for hero in (self.mine if own else self.theirs)
                 if (carry := self._read(hero)[1])]
        return tuple(sorted(found, key=lambda carry: -carry.percent))

    def carry_of(self, hero: str) -> Carry | None:
        """What this hero does for the others of its team."""
        return self._read(self.heroes[hero])[1]

    def shielded(self, hero: str) -> Carry | None:
        """Who takes most of what is aimed at this hero, if it is somebody else for sure or, for
        whoever stands in front, probably."""
        return next((carry for carry in self.carries(self.own.get(hero, False))
                     if carry.front or carry.by != hero), None)

    def guards(self, hero: str) -> tuple[Guard, ...]:
        known = self.heroes.get(hero)
        return self._read(known)[2] if known else ()

    def past_sharing(self, own: bool = True) -> tuple[tuple[str, int], ...]:
        """Who of a team hits past damage sharing, and with which skill."""
        return tuple((hero.id, slot) for hero in (self.mine if own else self.theirs)
                     if (slot := past_sharing(hero)))


def takes_front(hero: Hero) -> int:
    """The skill that gets rid of the foremost enemy without killing it, or 0."""
    return next((fact.slot for fact in facts(hero) if fact.who is Who.FRONT_ENEMY
                 and fact.what is What.DEBUFF), 0)


# Only what the word itself says is counted as preventing movement; for the rest nobody knows.
_PREVENTS = {"Immobilize": "debuffs which prevent movement"}


def held_free(hero: Hero, enemy: Hero) -> str:
    """The debuff an enemy puts on a whole team that this hero is immune to by its own words."""
    immune = {fact.thing for fact in facts(hero) if fact.what is What.IMMUNE
              and fact.when is When.ALWAYS and fact.who is Who.SELF and not fact.if_}
    return next((fact.thing.casefold() for fact in facts(enemy) if immune
                 and fact.what is What.DEBUFF and fact.who is Who.ENEMIES and (
                     fact.thing in immune or _PREVENTS.get(fact.thing) in immune)), "")


def heals_or_cleanses(hero: Hero) -> bool:
    """Whether it keeps others of its team alive or free: a job of its own, unlike a barrier."""
    return has(hero, What.HEAL, What.CLEANSE, who=OTHERS_OF_MINE)


def known_meanings(effects: Iterable) -> Mapping[str, str]:
    """What the hero data says about each buff and debuff, by its plain name; ours where it is
    silent."""
    found = dict(MEANINGS)
    for effect in effects:
        if effect.description:
            found[plainly(effect.name)] = effect.description
    return found
