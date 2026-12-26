"""What a hero gains from which stat, read from the facts of its skills, never from memory.

Three things stay apart: what the texts say (a `Need`, with its sentence), what they leave open
(`Needs.unknown`), and the ways to build a hero (`Way`). There is no one right build, so nothing
here says so. The first way is always how the player has built the hero: that is the reference
for everything the facts cannot decide. The other ways follow its roles and what players of the
league usually wear. How much each aim counts in them is a choice of this app, not a rule of the
game. Everybody is taken as fully awakened with all skills enhanced, as in World Arena.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum, StrEnum

from draftiqe7.coach.builds import Usual
from draftiqe7.coach.roles import RoleReader
from draftiqe7.gear.heroes import GearHero
from draftiqe7.gear.sets import SETS
from draftiqe7.gear.stats import VALUES, Value, piece_adds, set_adds
from draftiqe7.knowledge.entries import Role
from draftiqe7.models.hero import Hero
from draftiqe7.skills.model import Fact, Reading, What, When, Who
from draftiqe7.skills.reader import reading


class Aim(StrEnum):
    """What gear can make better."""

    DAMAGE = "damage"
    SURVIVAL = "survival"  # how much damage it takes to bring the hero down
    SPEED = "Speed"
    EFFECTIVENESS = "Effectiveness"
    RESISTANCE = "Effect Resistance"
    HELP = "healing and barriers"


AIMS = tuple(Aim)


class Critical(Enum):
    COUNTS = "counts"
    ALWAYS = "every attack is one"  # so the chance is of no use, the damage is
    NEVER = "no attack can be one"


@dataclass(frozen=True)
class Need:
    aim: Aim
    values: tuple[Value, ...]
    why: str  # in the app's words
    quote: str = ""  # the sentence of the skill; empty if it is about something else
    slot: int | None = None


@dataclass(frozen=True)
class Way:
    """One way to build a hero: how much each aim counts. The shares make 1 together."""

    name: str
    shares: Mapping[Aim, float]
    why: str
    now: bool = False  # as the player has built it
    sets: tuple[str, ...] = ()  # those the way is about, as the import calls them
    critical: bool = True  # False: the player has built the hero without critical hits


@dataclass(frozen=True)
class Needs:
    needs: tuple[Need, ...]
    no_use: tuple[Need, ...]  # stats that do nothing for this hero, as far as the texts say
    unknown: tuple[str, ...]
    ways: tuple[Way, ...]
    # How damage and help grow, as shares that make 1 together. Empty: not known to.
    damage: Mapping[Value, float] = field(default_factory=dict)
    help: Mapping[Value, float] = field(default_factory=dict)
    critical: Critical = Critical.COUNTS
    chance_of_its_own: float = 0.0  # Critical Hit Chance a passive skill always gives
    usual: str = ""  # what players of the league usually wear, counted by others
    usual_from: str = ""

    def way(self, name: str | None = None) -> Way | None:
        if name is None:
            return self.ways[0] if self.ways else None
        return next((way for way in self.ways if way.name.casefold() == name.casefold()), None)


# What a skill grows with, in the words of the texts.
_GROWS: tuple[tuple[str, Value], ...] = (
    ("caster's max health", Value.HEALTH), ("caster's defense", Value.DEFENSE),
    ("caster's attack", Value.ATTACK), ("caster's speed", Value.SPEED))
_WITHOUT_OWNER = {"attack": Value.ATTACK, "max health": Value.HEALTH}
# Whether Effectiveness counts for each of these is written nowhere we read. All may be resisted.
_RESISTED = frozenset({What.DEBUFF, What.STRIP, What.STEAL, What.PUSH_BACK, What.COOLDOWN_UP,
                       What.BUFFS_SHORTER, What.DEBUFFS_LONGER, What.TRANSFER, What.TAKE})
_OVER_TIME = ("Bleed", "Bomb", "Burn", "Poison", "Venom")
_SHARED_HELP = frozenset({What.HEAL, What.BARRIER})

NOW = "as it is built now"
# Our choice of what counts how much for a role. Not from the game and not measured.
_WAYS: Mapping[Role, Mapping[Aim, float]] = {
    Role.OPENER: {Aim.SPEED: 5, Aim.SURVIVAL: 3, Aim.EFFECTIVENESS: 1, Aim.RESISTANCE: 1},
    Role.DAMAGE: {Aim.DAMAGE: 6, Aim.SPEED: 3, Aim.SURVIVAL: 1},
    Role.BRUISER: {Aim.DAMAGE: 3, Aim.SURVIVAL: 4, Aim.SPEED: 3},
    Role.TANK: {Aim.SURVIVAL: 6, Aim.SPEED: 2, Aim.RESISTANCE: 2},
    Role.SUPPORT: {Aim.SURVIVAL: 4, Aim.SPEED: 3, Aim.HELP: 2, Aim.RESISTANCE: 1},
    Role.DEBUFFER: {Aim.EFFECTIVENESS: 3, Aim.SPEED: 3, Aim.SURVIVAL: 3, Aim.DAMAGE: 1},
    Role.CONTROL: {Aim.EFFECTIVENESS: 3, Aim.SPEED: 4, Aim.SURVIVAL: 3},
}
# Points of gear that weigh about the same: one good roll gives 8% of a stat, 8% Effectiveness or
# Effect Resistance, 4 Speed, 5% Critical Hit Chance or 7% Critical Hit Damage. The other
# program weighs them the same way.
ROLL: Mapping[Value, float] = {
    Value.ATTACK: 8, Value.HEALTH: 8, Value.DEFENSE: 8, Value.SPEED: 4,
    Value.CRITICAL_CHANCE: 5, Value.CRITICAL_DAMAGE: 7, Value.EFFECTIVENESS: 8,
    Value.RESISTANCE: 8}
PIECES = 6
WITHOUT = 0.1  # below this share of all gear, critical hits are not what a build is for
TILT = 0.1  # how much more an aim counts for each two pieces of a set that serves it
_LEAST = {Aim.SPEED: 0.15, Aim.SURVIVAL: 0.10}  # nobody can do without either


def _grown(fact: Fact) -> Value | None:
    grows = fact.grows.casefold()
    return next((value for words, value in _GROWS if words in grows),
                _WITHOUT_OWNER.get(grows))


def _passive(hero: Hero) -> frozenset[int]:
    return frozenset(skill.slot for skill in hero.skills or () if skill.passive)


def _mean(shares: Sequence[Mapping[Value, float]]) -> dict[Value, float]:
    return {value: total / len(shares) for value in VALUES
            if (total := sum(share.get(value, 0.0) for share in shares))}


class _Read:
    """What the skills of one hero say about its stats."""

    def __init__(self, hero: Hero, found: Reading) -> None:
        self.facts = found.facts
        self.whole = found.whole
        self.needs: list[Need] = []
        self.no_use: list[Need] = []
        self.unknown: list[str] = []
        self.attacks = {fact.slot: fact for fact in reversed(found.facts)
                        if fact.what is What.ATTACK and fact.who.hostile}
        self.active = {slot: fact for slot, fact in self.attacks.items()
                       if slot not in _passive(hero)}

    def damage(self) -> dict[Value, float]:
        """What its attacks grow with. The texts name the stats but not the proportion, so
        stats named for the same attack count alike."""
        shares = []
        for slot in sorted(self.attacks):
            also = {}
            for fact in self.facts:
                if fact.slot == slot and fact.what in (What.GROWS, What.EXTRA_DAMAGE) and (
                        "damage" in fact.thing or fact.what is What.EXTRA_DAMAGE):
                    if value := _grown(fact):
                        also.setdefault(value, fact)
            for value, fact in also.items():
                self.needs.append(Need(Aim.SPEED if value is Value.SPEED else Aim.DAMAGE,
                                       (value,), f"Damage of skill {slot} grows with {value}",
                                       fact.quote, slot))
            # How much Speed adds is not in the texts, so it is said but not calculated.
            stats = {Value.ATTACK, *also} - {Value.SPEED}
            shares.append(dict.fromkeys(stats, 1 / len(stats)))
        if self.attacks:
            slot = min(self.attacks)
            self.needs.insert(0, Need(Aim.DAMAGE, (Value.ATTACK,), "It attacks",
                                      self.attacks[slot].quote, slot))
            if len({frozenset(share) for share in shares}) > 1 or any(
                    len(share) > 1 for share in shares):
                self.unknown.append("in what proportion its damage grows with each stat")
        over_time = sorted({fact.thing for fact in self.facts if fact.what in (
            What.DEBUFF, What.DETONATE) and fact.who.hostile and fact.thing in _OVER_TIME})
        if over_time:
            self.unknown.append(f"how much its {', '.join(over_time)} does, and with what it "
                                "grows")
        return _mean(shares)

    def helps(self) -> dict[Value, float]:
        shares, said = [], set()
        for fact in self.facts:
            helping = fact.what in _SHARED_HELP or (
                fact.what is What.GROWS and fact.thing in ("healing", "barrier"))
            value = _grown(fact) if helping else None
            if value is None or (fact.slot, value) in said:
                continue
            said.add((fact.slot, value))
            shares.append({value: 1.0})
            kind = fact.thing or ("barrier" if fact.what is What.BARRIER else "healing")
            self.needs.append(Need(Aim.HELP, (value,), f"The {kind} of skill {fact.slot} grows "
                                   f"with {value}", fact.quote, fact.slot))
        return _mean(shares)

    def critical(self) -> tuple[Critical, float]:
        """Whether critical hits count for its attacks, and what chance it always has."""
        rules = {What.NOTE: {"always makes a critical hit": Critical.ALWAYS,
                             "cannot make a critical hit": Critical.NEVER}}
        by_slot: dict[int, tuple[Critical, Fact]] = {}
        for fact in self.facts:
            if rule := rules.get(fact.what, {}).get(fact.thing):
                if fact.slot in self.attacks and not fact.if_ and not fact.skill:
                    by_slot[fact.slot] = rule, fact
        kinds = {by_slot[slot][0] if slot in by_slot else Critical.COUNTS
                 for slot in self.active or self.attacks}
        own = max((fact.amount or 0.0 for fact in self.facts
                   if fact.what is What.STAT_UP and fact.thing == Value.CRITICAL_CHANCE
                   and fact.who is Who.SELF and fact.when is When.ALWAYS and fact.percent
                   and fact.sure and not fact.grows and fact.most is None), default=0.0)
        both = (Value.CRITICAL_CHANCE, Value.CRITICAL_DAMAGE)
        if not self.attacks:
            return Critical.NEVER, 0.0
        if kinds in ({Critical.ALWAYS}, {Critical.NEVER}):
            kind, (_, fact) = kinds.pop(), next(iter(by_slot.values()))
            if kind is Critical.ALWAYS:
                self.needs.append(Need(Aim.DAMAGE, both[1:], "Its attacks are critical hits",
                                       fact.quote, fact.slot))
                self.no_use.append(Need(Aim.DAMAGE, both[:1], "Its attacks are critical hits "
                                        "without it", fact.quote, fact.slot))
            else:
                self.no_use.append(Need(Aim.DAMAGE, both, "Its attacks cannot be critical hits",
                                        fact.quote, fact.slot))
            return kind, own
        self.needs.append(Need(Aim.DAMAGE, both, "Its attacks can be critical hits"))
        for slot, (kind, fact) in sorted(by_slot.items()):
            self.no_use.append(Need(
                Aim.DAMAGE, both[:1] if kind is Critical.ALWAYS else both,
                f"For skill {slot} only: {kind.value}", fact.quote, slot))
        return Critical.COUNTS, own

    def effects(self) -> bool:
        """Whether Effectiveness is of use, as far as it is known."""
        found = [fact for fact in self.facts if fact.what in _RESISTED and fact.who.hostile]
        for fact in found[:1]:
            name = fact.thing if fact.what is What.DEBUFF and fact.thing else fact.what.value
            self.needs.append(Need(Aim.EFFECTIVENESS, (Value.EFFECTIVENESS,),
                                   f"Skill {fact.slot} does something an enemy can resist: "
                                   f"{name}", fact.quote, fact.slot))
        if not found and self.whole:
            self.no_use.append(Need(Aim.EFFECTIVENESS, (Value.EFFECTIVENESS,),
                                    "None of its skills does anything an enemy could resist; "
                                    "its artifact might"))
        elif not found:
            self.unknown.append("whether a skill does something an enemy can resist: parts of "
                                "its texts are not understood")
        return bool(found) or not self.whole


def _invested(hero: GearHero) -> dict[Value, float]:
    """What the gear of a hero goes into, in good rolls. Weapon, helmet and armor have the same
    main stat for everybody, so these say nothing."""
    base = hero.base.values
    total = [0.0] * len(VALUES)
    for piece in hero.worn:
        fixed = piece.slot.value in ("weapon", "helmet", "armor")
        counted = replace(piece, main_stat=None) if fixed else piece
        total = [a + b for a, b in zip(total, piece_adds(counted, base), strict=True)]
    from_sets, _ = set_adds((piece.gear_set for piece in hero.worn), base)
    found = {}
    for value, amount in zip(VALUES, map(sum, zip(total, from_sets, strict=True)), strict=True):
        points = 100 * amount / base[value] if value in VALUES[:3] and base[value] else amount
        found[value] = max(0.0, points / ROLL[value])
    return found


def _as_now(hero: GearHero, needs: Needs, effective: bool) -> Way | None:
    """The way the player has chosen, from where the gear has gone."""
    if len(hero.worn) < PIECES:
        return None
    put = _invested(hero)
    aims = dict.fromkeys(AIMS, 0.0)
    aims[Aim.SURVIVAL] = put[Value.HEALTH] + put[Value.DEFENSE]
    aims[Aim.SPEED] = put[Value.SPEED]
    aims[Aim.RESISTANCE] = put[Value.RESISTANCE]
    if effective:
        aims[Aim.EFFECTIVENESS] = put[Value.EFFECTIVENESS]
    hits = sum(put[value] * share for value, share in needs.damage.items())
    critical = (put[Value.CRITICAL_CHANCE] * (needs.critical is Critical.COUNTS)
                + put[Value.CRITICAL_DAMAGE] * (needs.critical is not Critical.NEVER))
    # Hardly anything put into critical hits is a decision too, for example for burn effects.
    without = needs.critical is Critical.COUNTS and critical < WITHOUT * sum(put.values())
    if not without:
        hits += critical
    aims[Aim.DAMAGE] = hits if needs.damage else 0.0
    # Health that heals is survival already; only Attack that heals would else be missed.
    aims[Aim.HELP] = sum(put[value] * share for value, share in needs.help.items()) / 2
    total = sum(aims.values())
    if not total:
        return None
    shares = {aim: max(amount / total, _LEAST.get(aim, 0.0)) for aim, amount in aims.items()}
    why = "Counts what your gear on it goes into now"
    if without:
        why += ". You put next to nothing into critical hits, so they do not count"
    return Way(NOW, _whole(shares), why, now=True, critical=not without)


def _whole(shares: Mapping[Aim, float]) -> dict[Aim, float]:
    """Shares that make 1. What counts for less than one part in fifty is left out."""
    total = sum(shares.values())
    kept = {aim: share for aim, share in shares.items() if share >= total / 50}
    return {aim: share / sum(kept.values()) for aim, share in kept.items()}


def _served(name: str) -> Aim | None:
    """The aim that the stats of a set are for."""
    bonus = SETS[name]
    if bonus.speed:
        return Aim.SPEED
    if bonus.attack or bonus.critical_chance or bonus.critical_damage or bonus.damage:
        return Aim.DAMAGE
    if bonus.health or bonus.defense:
        return Aim.SURVIVAL
    if bonus.effectiveness:
        return Aim.EFFECTIVENESS
    return Aim.RESISTANCE if bonus.resistance else None


def _usual_ways(usual: Usual, start: Way | None) -> list[Way]:
    """A way for each build that is common. The publisher counts sets, not what they are worn
    for, so the shares are those of the first way, tilted towards what the sets give."""
    if start is None:
        return []
    ways = []
    for build in usual.builds:
        names = tuple(name.removesuffix(" Set").lower() for name in build.sets)
        if not set(names) <= SETS.keys():
            continue
        shares = dict(start.shares)
        for name in names:
            if aim := _served(name):
                shares[aim] = shares.get(aim, 0.0) + TILT * SETS[name].pieces / 2
        ways.append(Way("usual: " + " + ".join(build.sets), _whole(shares),
                        f"{build.share:.0%} of those counted wear it ({usual.of})", sets=names,
                        critical=start.critical or not {"critical", "destruction"}.isdisjoint(
                            names)))
    return ways


def _against(usual: Usual, needs: Needs) -> list[str]:
    """Where what is usually worn does not fit what the skills say. Then something is missing
    here, such as the artifact, and nothing is ruled out."""
    said = []
    for need in needs.no_use:
        if need.why.startswith("For skill"):
            continue  # of use for the others
        if need.values == (Value.CRITICAL_CHANCE,):
            continue  # Critical Hit Damage counts all the same
        names = ("hit",) if need.aim is Aim.EFFECTIVENESS else ("critical", "destruction")
        share = sum(build.share for build in usual.builds
                    if any(SETS[name].title in build.sets for name in names))
        if share:
            titles = " or ".join(SETS[name].title for name in names)
            said.append(f"why {share:.0%} wear the {titles}, though: {need.why}")
    return said


def needs_of(hero: GearHero, roles: RoleReader, usual: Usual | None = None) -> Needs:
    """Everything known about what this hero gains from gear."""
    usual = usual or Usual(hero.hero.id)
    found = reading(hero.hero)
    read = _Read(hero.hero, found)
    damage, helps = read.damage(), read.helps()
    critical, own = read.critical()
    effective = read.effects()
    read.needs.append(Need(Aim.SURVIVAL, (Value.HEALTH, Value.DEFENSE),
                           "Everybody can be attacked"))
    read.needs.append(Need(Aim.SPEED, (Value.SPEED,), "More Speed, more turns"))
    read.needs.append(Need(Aim.RESISTANCE, (Value.RESISTANCE,), "Enemies may inflict debuffs"))
    if not hero.hero.skills:
        read.unknown.append("its skills: the hero data has none")
    if own:
        read.needs.append(Need(Aim.DAMAGE, (Value.CRITICAL_CHANCE,), f"A skill always gives "
                               f"{own:g}% of its own, so {100 - own:g}% on the stats is enough"))
    needs = Needs(tuple(read.needs), tuple(read.no_use), (), (), damage, helps, critical, own,
                  usual.text, usual.origin)
    read.unknown.extend(_against(usual, needs))
    if any("Hit Set" in build.sets for build in usual.builds):
        effective = True
    ways = [way] if (way := _as_now(hero, needs, effective)) else []
    for role in roles.of(hero.hero.id):
        shares = dict(_WAYS[role.role])
        if not damage:
            shares.pop(Aim.DAMAGE, None)
        if not helps:
            shares.pop(Aim.HELP, None)
        if not effective:
            shares.pop(Aim.EFFECTIVENESS, None)
        ways.append(Way(role.role.value, _whole(shares), role.why))
    ways += _usual_ways(usual, ways[0] if ways else None)
    return replace(needs, unknown=tuple(read.unknown), ways=tuple(ways))
