"""What a hero's skills do in the fight when somebody acts, asked of the facts of its skills.

Two questions: what happens when this hero is attacked, and what do my own heroes set off or
lose while it is there. Every finding quotes its sentence. Nothing here reads a text itself:
`draftiqe7.skills` does, and what it does not understand is not said.
"""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

from draftiqe7.models.hero import Hero
from draftiqe7.skills.conditions import condition
from draftiqe7.skills.model import Fact, What, When, Who
from draftiqe7.skills.reader import facts, reading


@dataclass(frozen=True)
class Reaction:
    slot: int  # 0: no skill, but a rule of every fight
    quote: str  # the sentence of the skill
    text: str  # with {enemy} for the hero who has it, and {mine} for the one who sets it off
    weight: int  # what is worth saying first
    needs: Callable[[Hero], bool] | None = None  # which of my heroes set it off; None: anybody

    @property
    def why(self) -> str:
        return f"Skill {self.slot}: {self.quote}" if self.slot else self.quote


def has(hero: Hero, *kinds: What, thing: str = "", who: Iterable[Who] = ()) -> bool:
    """Whether a skill does one of these, with this thing and for one of these."""
    who = tuple(who)
    return any(fact.what in kinds and (not thing or fact.thing == thing)
               and (not who or fact.who in who) for fact in facts(hero))


# What my own heroes do

OTHERS_OF_MINE = tuple(who for who in Who if who.friendly and who is not Who.SELF)
FOES = tuple(who for who in Who if who.hostile)


def attacks_all(hero: Hero) -> int:
    """The skill that hits every enemy, the last one first. 0: none does."""
    return max((fact.slot for fact in facts(hero)
                if fact.what is What.ATTACK and fact.who is Who.ENEMIES), default=0)


def takes_extra_turns(hero: Hero) -> bool:
    return has(hero, What.EXTRA_TURN)


def strikes_back(hero: Hero) -> bool:
    return has(hero, What.COUNTERATTACK) or has(hero, What.BUFF, thing="Counterattack")


def revives(hero: Hero) -> bool:
    """Whether it brings others of its team back. Whoever only comes back itself does not."""
    return has(hero, What.REVIVE, who=OTHERS_OF_MINE) or has(
        hero, What.BUFF, thing="Revive", who=OTHERS_OF_MINE)


def comes_back(hero: Hero) -> bool:
    """Whether it returns by itself once it has died."""
    return has(hero, What.REVIVE, who=(Who.SELF,))


def forbids(hero: Hero, thing: str, to_its_own: bool = False) -> bool:
    """Whether nobody may do that while it is there, on its own side or on the other one."""
    return has(hero, What.FORBIDS, thing=thing, who=(
        Who.EVERYBODY, Who.OTHERS, *(() if to_its_own else (Who.ENEMIES,))))


def forbids_revival(hero: Hero, to_its_own: bool) -> bool:
    return forbids(hero, "revive", to_its_own)


def makes_immortal(hero: Hero) -> bool:
    return has(hero, What.BUFF, thing="Immortality")


def hides(hero: Hero) -> bool:
    return has(hero, What.BUFF, thing="Stealth")


def pushes(hero: Hero) -> bool:
    """Whether it brings somebody of its own team closer to the next turn, basic skill aside."""
    return any(fact.what is What.PUSH and fact.slot > 1 for fact in facts(hero))


def pushes_back(hero: Hero) -> bool:
    """Whether it takes Combat Readiness from the other team, basic skill aside."""
    return any(fact.what is What.PUSH_BACK and fact.slot > 1 for fact in facts(hero))


def extra_attacks(hero: Hero) -> bool:
    return strikes_back(hero) or has(hero, What.EXTRA_ATTACK, What.DUAL_ATTACK) or any(
        fact.what is What.ACTIVATE and "extra attack" in fact.quote or (
            fact.what is What.ATTACK and fact.thing == "extra attack") for fact in facts(hero))


def heals_somebody(hero: Hero) -> bool:
    return has(hero, What.HEAL) or has(hero, What.BUFF, thing="Continuous Healing")


def gains(thing: str) -> Callable[[Hero], bool]:
    """Whoever lives on Focus or Fighting Spirit gains it by a skill and spends it."""
    return _GAINS.setdefault(thing, lambda hero: has(hero, What.GAIN, thing=thing))


_GAINS: dict[str, Callable[[Hero], bool]] = {}  # the same question is the same function


def skill_without_attack(hero: Hero) -> int:
    """The slot of a skill used on a turn that attacks nobody, or 0."""
    found = reading(hero)
    for skill in hero.skills or ():
        if skill.slot < 2 or skill.passive or not skill.cooldown:
            continue
        does = [fact for fact in found.facts if fact.slot == skill.slot]
        # What is not understood could be the attack, unless the enhancements are known: an
        # attack can be enhanced by "+5% damage dealt".
        if not does or any(unread.slot == skill.slot and (
                not skill.enhancements or "attacks" in unread.quote.casefold())
                for unread in found.unread) or any(
                "damage dealt" in line.casefold() for line in skill.enhancements or () if line):
            continue
        if any(fact.when is When.USE and fact.what is not What.NOTE for fact in does) and not any(
                fact.what in (What.ATTACK, What.EXTRA_DAMAGE) for fact in does):
            return skill.slot
    return 0


# What an enemy does about it

def _does(set_free: list[Fact]) -> str:
    """What such a reaction comes to: always, or only sometimes."""
    best = ""
    for kinds, always, maybe in (
            ((What.PUSH,), "gives {enemy} Combat Readiness", "can give {enemy} Combat Readiness"),
            ((What.ACTIVATE, What.COUNTERATTACK, What.REPLACE, What.ATTACK), "sets off {enemy}",
             "can set off {enemy}"),
            ((What.COOLDOWN_DOWN, What.COOLDOWN_RESET), "shortens {enemy}'s cooldowns",
             "can shorten {enemy}'s cooldowns")):
        if of_kind := [fact for fact in set_free if fact.what in kinds]:
            if not all(map(_only_sometimes, of_kind)):
                return always
            best = best or maybe
    return best or ("can help {enemy}" if all(map(_only_sometimes, set_free))
                    else "helps {enemy}")


def _only_sometimes(fact: Fact) -> bool:
    """Whether more has to be so than that somebody sets it off, or chance decides."""
    if fact.chance is not None and fact.chance < 100:
        return True
    return any(part.startswith(("when ", "if ", "with a ")) and "immortality" not in part and not (
        (known := condition(part)) and known.whens) for part in fact.if_.split(", "))


def _denied(thing: str) -> Callable[[Fact], bool]:
    return lambda fact: (fact.what is What.FORBIDS and fact.thing == thing and not fact.if_
                         and fact.who in (Who.EVERYBODY, Who.OTHERS, Who.ENEMIES))


def _at(*whens: When, words: str = "", without: str = "") -> Callable[[Fact], bool]:
    return lambda fact: fact.when in whens and words in fact.if_ and not (
        without and without in fact.if_)


def _less(thing: str, at_least: int, below: int = 1000) -> Callable[[Fact], bool]:
    return lambda fact: (fact.what is What.STAT_DOWN and fact.thing == thing
                         and fact.who in (Who.ENEMIES, Who.EVERYBODY)
                         and "on the caster's turn" not in fact.if_
                         and at_least <= (fact.amount or 0) < below)


def _takes(thing: str) -> Callable[[Fact], bool]:
    return lambda fact: (fact.what is What.STRIP and fact.thing == thing
                         and fact.who is Who.ENEMIES)


# Which facts of an enemy, who of mine does that, how it is said, and how much it matters.
FORBIDDEN = 9
_SET_OFF: tuple[tuple[Callable[[Fact], bool], Callable[[Hero], object] | None, str, int], ...] = (
    (_denied("counterattack"), strikes_back,
     "{mine} cannot counterattack while {enemy} is there.", FORBIDDEN),
    (lambda fact: fact.what is What.FORBIDS and fact.thing == "counterattack" and bool(fact.if_),
     strikes_back, "{enemy} can keep {mine} from counterattacking.", 7),
    (_denied("revive"), revives,
     "{mine} cannot revive anybody while {enemy} is there.", FORBIDDEN),
    (_denied("revive"), comes_back,
     "{mine} cannot come back to life while {enemy} is there.", FORBIDDEN),
    (_denied("be granted Immortality"), makes_immortal,
     "{mine} cannot grant Immortality while {enemy} is there.", FORBIDDEN),
    (_less("Fighting Spirit gained", 100), gains("Fighting Spirit"),
     "{mine} gains no Fighting Spirit while {enemy} is there.", FORBIDDEN),
    (_less("Focus gained", 100), gains("Focus"),
     "{mine} gains no Focus while {enemy} is there.", FORBIDDEN),
    (lambda fact: fact.what is What.BUFF and fact.thing == "Immunity"
     and "enemy takes the first turn" in fact.if_, None,
     "If you move first, {enemy} grants its team Immunity.", 8),
    (_at(When.ENEMY_EXTRA_TURN), takes_extra_turns, "An Extra Turn of {mine} {does}.", 8),
    (_at(When.ATTACKED_WITH_ALL), attacks_all, "An attack on all by {mine} {does}.", 8),
    (_at(When.ENEMY_PUSHED), pushes,
     "Combat Readiness from {mine} also gives {enemy} some.", 7),
    (_less("Combat Readiness increases", 100), pushes,
     "{enemy} can stop all Combat Readiness from {mine}.", 7),
    (_at(When.ENEMY_PUSHED_BACK), pushes_back,
     "Taking Combat Readiness away with {mine} {does}.", 7),
    (_at(When.ENEMY_NO_ATTACK), skill_without_attack,
     "A skill of {mine} that attacks nobody {does}.", 7),
    (_at(When.ENEMY_COUNTERS, When.ALLY_COUNTERED), strikes_back,
     "A counterattack of {mine} {does}.", 7),
    (_at(When.ALLY_EXTRA_ATTACKED), extra_attacks, "An extra attack of {mine} {does}.", 7),
    (_takes("Immortality"), makes_immortal, "{enemy} dispels Immortality from {mine}.", 5),
    (_takes("Stealth"), hides, "{enemy} dispels Stealth from {mine}.", 6),
    (_less("Combat Readiness increases", 1, 100), pushes,
     "{enemy} halves the Combat Readiness {mine} gives.", 6),
    (_less("Health recovered", 50), heals_somebody, "{enemy} halves the healing of {mine}.", 6),
    (_at(When.ENEMY_REVIVES), revives, "A revival by {mine} {does}.", 6),
    (_at(When.ANY_TURN_END, words="immortality"), makes_immortal,
     "Immortality from {mine} {does}.", 6),
    (lambda fact: "for each buff granted to an enemy" in fact.if_
     or "for each buff granted to the enemy" in fact.if_, None,
     "Every buff on your team helps {enemy}.", 5),
    (_at(When.SOULBURN, words="", without="ally uses"), None, "A Soulburn {does}.", 5),
    (_at(When.ALLY_ATTACKED, words="who has a buff"), None,
     "Whoever attacks with a buff {does}.", 4),
    (_at(When.ENEMY_USES_SKILL), None, "Every skill of your team {does}.", 4),
    (_at(When.ALLY_DIES, When.ANYBODY_DIES), None, "Defeating somebody of its team {does}.", 4),
    (_at(When.ALLY_CRIT_SUFFERED), None, "A Critical Hit on its team {does}.", 3),
    (_at(When.ALLY_ATTACKED, without="who has a buff"), None, "An attack on its team {does}.", 3),
)
# Of these only what the other side feels is worth a line: not that somebody suffers less.
_FELT = frozenset({What.PUSH, What.ACTIVATE, What.COUNTERATTACK, What.COOLDOWN_DOWN,
                   What.COOLDOWN_RESET, What.EXTRA_TURN, What.GAIN, What.BUFF, What.BARRIER,
                   What.REVIVE, What.CLEANSE, What.STAT_UP})
_LOUD = frozenset({What.PUSH, What.ACTIVATE, What.COUNTERATTACK, What.COOLDOWN_RESET,
                   What.EXTRA_TURN})


Happens = Callable[[Fact], bool]  # whether something can happen in this fight: coach/field.py


def set_off(enemy: Hero, happens: Happens | None = None) -> tuple[Reaction, ...]:
    """What my heroes could set off in this enemy, or cannot do while it is there, the most
    important first. `happens`: what the state of the fight allows; without it everything."""
    found = []
    all_facts = [fact for fact in facts(enemy) if happens is None or happens(fact)]
    for fits, needs, said, weight in _SET_OFF:
        matching = [fact for fact in all_facts if fits(fact)]
        if "{does}" in said:
            matching = [fact for fact in matching if not fact.skill and fact.what in (
                _FELT if weight > 4 else _LOUD)]
        if not matching:
            continue
        first = matching[0]
        together = [fact for fact in matching if fact.quote == first.quote]
        found.append(Reaction(first.slot, first.quote, said.replace("{does}", _does(together)),
                              weight, needs))
    return tuple(sorted(found, key=lambda reaction: -reaction.weight))


# What happens to whoever attacks it

def _when_hit(hero: Hero) -> Iterator[tuple[Fact, str, int]]:
    """Each fact that answers a hit, how it is said, and how much that matters."""
    for fact in facts(hero):
        mine, may = fact.who is Who.SELF, _only_sometimes(fact) or "does not" in fact.if_
        if fact.what is What.DAMAGE_CAP:
            yield fact, f"One hit takes at most {fact.amount:g}% of {{enemy}}'s Health.", 4
        elif fact.what is What.BUFF and fact.thing == "Counterattack" and mine and (
                fact.when is When.BATTLE_START):
            yield fact, "{enemy} counterattacks when attacked.", 9
        elif fact.when is When.LETHAL and mine and (
                fact.what is What.REVIVE or fact.thing == "Immortality"):
            yield fact, "{enemy} survives the first deadly hit.", 5
        elif fact.when is When.DIES and mine and fact.what is What.REVIVE:
            yield fact, "{enemy} comes back to life after its first death.", 5
        elif fact.when is When.EVADES and fact.what is What.COUNTERATTACK:
            yield fact, "{enemy} counterattacks when it evades a hit.", 6
        elif fact.when is When.CRIT_SUFFERED and mine:
            if fact.what is What.COUNTERATTACK:
                yield fact, "{enemy} counterattacks after a Critical Hit.", 7
            elif fact.what is What.PUSH:
                yield fact, "Critical Hits give {enemy} Combat Readiness.", 7
        elif fact.when is When.CRIT_SUFFERED and fact.what is What.EXTRA_DAMAGE:
            yield fact, "{enemy} can hurt whoever attacks it.", 6
        elif fact.when is When.ATTACKED:
            if fact.what is What.COUNTERATTACK:
                yield fact, *(("{enemy} may counterattack when attacked.", 8) if mine else (
                    "Hits on {enemy} can make others of its team counterattack.", 7))
            elif fact.what is What.PUSH and fact.who in (Who.ALLIES, Who.OTHER_ALLIES):
                yield fact, "Hits on {enemy} give its whole team Combat Readiness.", 8
            elif fact.what is What.PUSH and mine:
                yield fact, *(("Hits can give {enemy} Combat Readiness.", 7) if may else (
                    "Hits give {enemy} Combat Readiness.", 8))
            elif fact.what is What.COOLDOWN_DOWN and mine and "counterattack" not in fact.if_:
                yield fact, "Hits shorten {enemy}'s cooldowns.", 7
            elif fact.what is What.EXTRA_DAMAGE:
                yield fact, "{enemy} can hurt whoever attacks it.", 6
            elif fact.what is What.DEBUFF and fact.who is Who.ATTACKER:
                yield fact, f"Whoever attacks {{enemy}} can suffer {fact.thing}.", 6
            elif fact.what is What.ACTIVATE:
                yield fact, "Hits can set off {enemy}.", 7


def when_attacked(hero: Hero, happens: Happens | None = None) -> tuple[Reaction, ...]:
    """Why it may be better to leave this hero alone at first, the strongest reason first."""
    found: dict[str, Reaction] = {}
    for fact, said, weight in _when_hit(hero):
        if happens is not None and not happens(fact):
            continue
        found.setdefault(said, Reaction(fact.slot, fact.quote, said, weight))
    sure = "Hits give {enemy} Combat Readiness."
    if sure in found:
        found.pop("Hits can give {enemy} Combat Readiness.", None)
    return tuple(sorted(found.values(), key=lambda reaction: -reaction.weight))
