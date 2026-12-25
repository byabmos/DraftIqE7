"""What one skill does, in a small closed vocabulary.

A fact is never more than its sentence says. Whatever no rule reads becomes `Unread`, so that the
app can say what it does not understand instead of guessing. Facts about heroes only: how good
something is, is decided elsewhere.
"""

from dataclasses import dataclass
from enum import StrEnum

ALL = -1  # as a number of buffs or debuffs: every one of them
UNKNOWN_CHANCE = 0  # the text speaks of a chance without its number


class When(StrEnum):
    """What sets it off."""

    USE = "when the skill is used"
    ALWAYS = "all the time"
    BATTLE_START = "at the start of battle"
    TURN_START = "at the start of its turn"
    TURN_END = "at the end of its turn"
    ALLY_TURN_START = "at the start of an ally's turn"
    ALLY_TURN_END = "at the end of an ally's turn"
    ENEMY_TURN_START = "at the start of an enemy's turn"
    ENEMY_TURN_END = "at the end of an enemy's turn"
    ANY_TURN_START = "at the start of anybody's turn"
    ANY_TURN_END = "at the end of anybody's turn"
    ALLY_EXTRA_TURN = "at an ally's extra turn"
    ENEMY_EXTRA_TURN = "at an enemy's extra turn"
    # What is done to the hero itself
    ATTACKED = "when attacked"
    ATTACKED_WITH_ALL = "when an attack hits the whole team"
    CRIT_SUFFERED = "when it suffers a critical hit"
    LETHAL = "when it receives lethal damage"
    DIES = "when it dies"
    EVADES = "when it evades"
    # What it does itself
    ATTACKS = "when it attacks"
    CRITS = "when it makes a critical hit"
    KILLS = "when it defeats an enemy"
    COUNTERS = "when it counterattacks"
    USES_SKILL = "after it uses a skill"
    USES_BASIC = "after it uses its basic skill"
    # What happens to its team
    ALLY_ATTACKED = "when an ally is attacked"
    ALLY_CRIT_SUFFERED = "when an ally suffers a critical hit"
    ALLY_COUNTERED = "when an ally suffers a counterattack"
    ALLY_EXTRA_ATTACKED = "when an ally suffers an extra attack"
    ALLY_LETHAL = "when an ally receives lethal damage"
    ALLY_DIES = "when an ally dies"
    ALLY_EVADES = "when an ally evades"
    # What its team does
    ALLY_ATTACKS = "after an ally attacks"
    ALLY_ATTACKS_ALL = "after an ally attacks all enemies"
    ALLY_USES_SKILL = "after an ally uses a skill"
    ALLY_USES_BASIC = "after an ally uses a basic skill"
    ALLY_NO_ATTACK = "after an ally uses a non-attack skill"
    ALLY_CRITS = "when an ally makes a critical hit"
    ALLY_KILLS = "when an ally defeats an enemy"
    # What the other team does, and what happens to it
    ENEMY_NO_ATTACK = "after an enemy uses a non-attack skill"
    ENEMY_USES_SKILL = "after an enemy uses a skill"
    ENEMY_COUNTERS = "after an enemy counterattacks"
    ENEMY_REVIVES = "when an enemy revives"
    ENEMY_PUSHED = "when an enemy gains Combat Readiness"
    ENEMY_PUSHED_BACK = "when an enemy loses Combat Readiness"
    ENEMY_DIES = "when an enemy dies"
    ANYBODY_DIES = "when anybody dies"
    SOULBURN = "when somebody uses a Soulburn"
    OTHER = "in another case"  # its words are in `Fact.if_`


class Who(StrEnum):
    """Whom it reaches. `Fact.whom` keeps the words when they say more."""

    SELF = "itself"
    ALLY = "an ally"
    OTHER_ALLY = "an ally but not itself"
    RANDOM_ALLY = "a random ally"
    FRONT_ALLY = "the foremost ally"
    BACK_ALLY = "the ally in the back row"
    ALLY_BY_STAT = "one ally, by a stat"
    SOME_ALLIES = "some allies"
    ALLIES = "all allies"
    OTHER_ALLIES = "all allies but itself"
    DEAD_ALLY = "a dead ally"
    DEAD_ALLIES = "all dead allies"
    ENEMY = "one enemy"
    RANDOM_ENEMY = "a random enemy"
    FRONT_ENEMY = "the foremost enemy"
    BACK_ENEMY = "the enemy in the back row"
    ENEMY_BY_STAT = "one enemy, by a stat"
    SOME_ENEMIES = "some enemies"
    ENEMIES = "all enemies"
    ATTACKER = "the attacker"
    EVERYBODY = "all heroes"
    OTHERS = "all heroes but itself"

    @property
    def friendly(self) -> bool:
        return self in _FRIENDS

    @property
    def hostile(self) -> bool:
        return self in _FOES


_FRIENDS = frozenset({
    Who.SELF, Who.ALLY, Who.OTHER_ALLY, Who.RANDOM_ALLY, Who.FRONT_ALLY, Who.BACK_ALLY,
    Who.ALLY_BY_STAT, Who.SOME_ALLIES, Who.ALLIES, Who.OTHER_ALLIES, Who.DEAD_ALLY,
    Who.DEAD_ALLIES})
_FOES = frozenset({
    Who.ENEMY, Who.RANDOM_ENEMY, Who.FRONT_ENEMY, Who.BACK_ENEMY, Who.ENEMY_BY_STAT,
    Who.SOME_ENEMIES, Who.ENEMIES, Who.ATTACKER})


class What(StrEnum):
    """What is done. `Fact.thing` names the buff, the stat, the skill or whatever it is about."""

    ATTACK = "attacks"
    EXTRA_DAMAGE = "deals additional damage"
    GROWS = "grows with"  # thing: damage, healing, barrier ...; grows: with what
    PENETRATES = "gets past Defense"
    IGNORES = "ignores"  # Effect Resistance, damage sharing, damage reduction ...
    HEAL = "gives Health back"
    BARRIER = "grants a barrier"
    BUFF = "grants"
    DEBUFF = "inflicts"
    STRIP = "dispels buffs"
    STEAL = "steals buffs"
    CLEANSE = "dispels debuffs"
    TRANSFER = "transfers debuffs"
    PUSH = "raises Combat Readiness"
    PUSH_BACK = "lowers Combat Readiness"
    EXTRA_TURN = "gives an extra turn"
    REVIVE = "revives"
    COOLDOWN_DOWN = "shortens cooldowns"
    COOLDOWN_UP = "lengthens cooldowns"
    COOLDOWN_RESET = "resets cooldowns"
    BUFFS_LONGER = "makes buffs longer"
    BUFFS_SHORTER = "makes buffs shorter"
    DEBUFFS_LONGER = "makes debuffs longer"
    DEBUFFS_SHORTER = "makes debuffs shorter"
    DETONATE = "detonates"
    INJURY = "inflicts injuries"
    HEALTH_COST = "pays with Health"
    STAT_UP = "raises"  # not a buff: a value that counts by itself
    STAT_DOWN = "lowers"
    ACTIVATE = "sets off"  # a skill named in the text
    REPLACE = "uses instead"
    EXTRA_ATTACK = "attacks once more"
    COUNTERATTACK = "counterattacks"
    DUAL_ATTACK = "sets off a Dual Attack"
    LESS_DAMAGE = "suffers less damage"
    MORE_DAMAGE = "suffers more damage"
    DAMAGE_CAP = "loses at most so much Health in one attack"
    DAMAGE_SHARE = "takes part of the damage for"
    IMMUNE = "is immune to"
    FORBIDS = "cannot"  # who: whom it is taken from
    GAIN = "gains"  # Focus, Fighting Spirit, Soul ...
    SPEND = "consumes"
    TAKE = "takes away"  # Soul, Focus, Fighting Spirit
    CHANCE_UP = "raises the chance of its effects"
    CHANGE = "changes a skill"  # in words of its own, in `thing`
    NOTE = "is limited"  # a rule about the skill itself, in words, in `thing`


@dataclass(frozen=True)
class Fact:
    slot: int
    what: What
    who: Who
    quote: str  # the sentence it was read from
    when: When = When.USE
    thing: str = ""
    amount: float | None = None  # None: the text gives no number
    most: float | None = None  # the upper end, where the text names a range
    percent: bool = False
    turns: int | None = None
    chance: int | None = None  # None: the text names no chance
    times: int | None = None  # how many buffs, uses or hits; ALL
    grows: str = ""  # what the strength is proportional to
    if_: str = ""  # further conditions, in the words of the text
    limit: str = ""  # how often it can happen
    whom: str = ""  # the words for `who`, where they say more
    skill: str = ""  # the follow-up skill it belongs to, if not the skill itself

    @property
    def sure(self) -> bool:
        """Whether it always happens when it is set off, as far as the text says."""
        return not self.if_ and (self.chance is None or self.chance >= 100)


@dataclass(frozen=True)
class Unread:
    """A part of a text that no rule reads."""

    slot: int
    quote: str


@dataclass(frozen=True)
class Reading:
    """Everything read from the skills of one hero."""

    facts: tuple[Fact, ...]
    unread: tuple[Unread, ...]
    sentences: int  # how many there were
    missing: tuple[int, ...] = ()  # skills without a text

    @property
    def whole(self) -> bool:
        return not self.unread and not self.missing
