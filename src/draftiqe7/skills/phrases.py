"""Set phrases of the skill texts: rules about a skill that always stand in the same words.

Each entry is a pattern for the words from here on and what it means. A phrase counts only if a
part of a sentence ends behind it, so that no word is passed over.
"""

import re
from collections.abc import Callable
from typing import NamedTuple

from draftiqe7.skills.cursor import Draft
from draftiqe7.skills.model import What, When, Who

NO_DUAL, NO_COUNTER = "does not trigger a Dual Attack", "cannot be counterattacked"
NO_CRIT = "cannot make a critical hit"
STRONGEST_ONLY = "of several such effects only the strongest counts"
FIXED_COOLDOWN = "its cooldown cannot be changed"
FULL_COOLDOWN = "starts with its cooldown running"
ALWAYS_CRITS = "always makes a critical hit"
MISSES = "always misses"

_THIS = r"(?:this|the|the changed|changed) (?:attack|skill|effect)"
_SIDE = {"all heroes": Who.EVERYBODY, "all heroes except for the caster": Who.OTHERS,
         "enemies": Who.ENEMIES, "enemy heroes": Who.ENEMIES, "allies and enemies": Who.EVERYBODY,
         "allies": Who.ALLIES}
_SIDES = "|".join(sorted(_SIDE, key=len, reverse=True))


def _notes(*things: str) -> Callable[[re.Match], list[Draft]]:
    return lambda match: [Draft(What.NOTE, Who.SELF, thing=thing) for thing in things]


def _forbids(match: re.Match) -> list[Draft]:
    names = {"counterattack": "counterattack", "revive": "revive",
             "be granted immortality": "be granted Immortality"}
    return [Draft(What.FORBIDS, _SIDE[match[1]], thing=names[thing])
            for thing in re.split(r" and cannot | or | and ", match[2])]


def _push_effect(match: re.Match) -> list[Draft]:
    """How much Combat Readiness effects of others count, as in "halves the increases"."""
    said = match[0]
    who = (Who.EVERYBODY if "all heroes" in said else Who.ENEMIES if "the enemy" in said
           else Who.ALLIES if "all allies" in said else Who.SELF)
    much = re.search(r"(\d+)%", said)
    return [Draft(What.STAT_UP if said.startswith("amplifies") else What.STAT_DOWN, who,
                  thing="Combat Readiness decreases" if re.search(
                      "decreased|readiness decreases", said)
                  else "Combat Readiness increases" + (" by Speed" if "by speed" in said else ""),
                  percent=True, amount=int(much[1]) if much else 100)]


def _less_gain(match: re.Match) -> list[Draft]:
    thing = {"soul": "Soul", "focus": "Focus", "fighting spirit": "Fighting Spirit",
             "resources": "every resource"}[match[1]]
    return [Draft(What.STAT_DOWN, Who.ENEMIES, thing=thing + " gained", percent=True,
                  amount=int(match[2]))]


def _share(match: re.Match) -> list[Draft]:
    who = Who.BACK_ALLY if "back row" in match[0] else Who.OTHER_ALLIES
    return [Draft(What.DAMAGE_SHARE, who, percent=True, amount=int(match[1]))]


def _reflect(match: re.Match) -> list[Draft]:
    return [Draft(What.EXTRA_DAMAGE, Who.ATTACKER, thing="reflected", percent=True,
                  amount=int(match[1]), grows="damage suffered",
                  whens=(When.CRIT_SUFFERED if match[2] else When.ATTACKED,))]


def _all_instead(match: re.Match) -> list[Draft]:
    return [Draft(What.ATTACK, Who.ENEMIES, thing="instead")]


def _stacks(match: re.Match) -> list[Draft]:
    said = next(filter(None, match.groups()))
    count = {"three": 3, "five": 5}.get(said) or int(said)
    return [Draft(What.NOTE, Who.SELF, thing=f"adds up to {count} times", times=count)]


def _change(match: re.Match) -> list[Draft]:
    return [Draft(What.CHANGE, Who.SELF, thing=match[0])]


def _turns_into(match: re.Match) -> list[Draft]:
    """ "When Focus is full, changes to X": then the skill is X."""
    return [Draft(What.REPLACE, Who.SELF, thing=match[1], whens=(When.USE,))]


def _resource_start(match: re.Match) -> list[Draft]:
    return [Draft(What.GAIN, Who.SELF, thing="Fighting Spirit", amount=int(match[1]),
                  whens=(When.BATTLE_START,))]


def _bracketed(match: re.Match) -> list[Draft]:
    """ "[Acquire 25 Fighting Spirit]" before the text of a skill."""
    names = {"soul": "Soul", "focus": "Focus", "fighting spirit": "Fighting Spirit"}
    gains = match[1].startswith(("acquire", "gain"))
    return [Draft(What.GAIN if gains else What.SPEND, Who.SELF, thing=names[match[3]],
                  amount=int(match[2]))]


_TABLE: tuple[tuple[str, Callable[[re.Match], list[Draft]]], ...] = (
    (rf"(?:{_THIS} )?(?:cannot|does not|will not|do not) trigger a critical hit"
     r"(?: or (?:a )?heavy blow)?", _notes(NO_CRIT)),
    (rf"(?:{_THIS} )?(?:cannot|does not) trigger a dual attack or counterattack",
     _notes(NO_DUAL, NO_COUNTER)),
    (rf"(?:{_THIS} )?(?:cannot|does not) trigger a dual attack", _notes(NO_DUAL)),
    (rf"(?:{_THIS} )?(?:cannot|does not) trigger a counterattack", _notes(NO_COUNTER)),
    (r"always results in a critical hit|a successful (?:attack|hit) always results in a critical "
     r"hit", _notes(ALWAYS_CRITS)),
    (r"the attack misses", _notes(MISSES)),
    (rf"(?:{_THIS} (?:is )?)?unaffected by cooldown increase and decrease effects",
     _notes(FIXED_COOLDOWN)),
    (rf"(?:{_THIS} )?(?:is )?unaffected by elemental disadvantage",
     lambda match: [Draft(What.IGNORES, Who.SELF, thing="elemental disadvantage")]),
    (r"unaffected by combat readiness increase and decrease effects",
     lambda match: [Draft(What.IMMUNE, Who.SELF, thing=thing) for thing in (
         "Combat Readiness increases", "Combat Readiness decreases")]),
    (r"unaffected by decreases to combat readiness",
     lambda match: [Draft(What.IMMUNE, Who.SELF, thing="Combat Readiness decreases")]),
    (r"unaffected by effects that reduce combat readiness increases(?: the caster receives)?",
     lambda match: [Draft(What.IMMUNE, Who.SELF, thing="fewer Combat Readiness increases")]),
    (r"begins the first battle with (?:a )?full (?:skill )?cooldown count",
     _notes(FULL_COOLDOWN)),
    (r"starts the first battle with (\d+) fighting spirit", _resource_start),
    (r"only the strongest effect is applied|only the highest damage distribution effect will be "
     r"applied", _notes(STRONGEST_ONLY)),
    (r"(?:this effect|this skill|§\d+|it)? ?(?:is not activated by|cannot be triggered by|does "
     r"not activate when) (?:an |a )?(?:extra attacks?|counterattacks?|counterattacking)"
     r"(?:(?: ,)? (?:or )?(?:a |an )?(?:extra attacks?|counterattacks?|dual attacks?))*",
     _notes("not set off by extra attacks, counterattacks or Dual Attacks")),
    (r"does not cost any soul", _notes("costs no Soul")),
    (r"does not cost any souls? to activate the caster's first soulburn",
     _notes("its first Soulburn costs no Soul")),
    (r"(?:§\d+ )?only applies to pvp", _notes("only against other players")),
    (r"only activates when the enemy is a hero", _notes("only against heroes")),
    (r"[a-z' ]+ will remain (?:on all heroes except for the caster )?throughout the battle",
     _notes("stays for the whole battle")),
    (r"the rate of (?:this|the [a-z ]+?) effect does not change after it is activated",
     _notes("its strength is fixed when it begins")),
    (r"this (?:effect|stackable increased attack) is dispelled after attacking", _notes("ends after an attack")),
    (r"this effect is dispelled only when the ally in the back row is defeated",
     _notes("ends when the ally in the back row is defeated")),
    (r"this effect is activated after all of the attacker's effects have occurred",
     _notes("after everything the attack does")),
    (r"this effect will not be applied to the combat readiness increase effect triggered by the "
     r"same skill", _notes("not for Combat Readiness from the same skill")),
    (r"consumes (\d+)% of the current health of (the ally granted [a-z]+)",
     lambda match: [Draft(What.HEALTH_COST, Who.ALLY, whom=match[2], amount=int(match[1]),
                          percent=True)]),
    (r"changes to (§\d+)", _turns_into),
    (r"the lower stat between attack and defense becomes equal to the higher stat", _change),
    (r"inflicts damage according to the attack of the ally with the highest attack",
     lambda match: [Draft(What.GROWS, Who.SELF, thing="damage",
                          grows="Attack of the ally with the highest Attack")]),
    (r"triggers all the bleeding effects currently inflicted on the enemy",
     lambda match: [Draft(What.DETONATE, Who.ENEMY, thing="Bleed", helps=False)]),
    (r"(?:the )?caster's skill cooldown is reset",
     lambda match: [Draft(What.COOLDOWN_RESET, Who.SELF, helps=True)]),
    (r"the effect is not activated", _notes("does nothing")),
    (r"this skill effect does not stack with other passive skills of the same name",
     _notes("does not add up with the same skill of another hero")),
    (r"this attack receives effects that are applied to the basic skill",
     _notes("counts as a basic skill")),
    (r"reflected damage (?:cannot|can't) be higher than (?:the )?caster's max health",
     _notes("reflects at most its max Health")),
    (r"§\d+ takes priority over a counterattack with a basic skill",
     _notes("comes before a counterattack with the basic skill")),
    (r"this effect is not applied to undispellable buffs",
     _notes("not for undispellable buffs")),
    (r"can only take one stance at a time", _notes("one stance at a time")),
    (r"cooldown does not occur", _notes("no cooldown")),
    (r"attacks using an elemental advantage", _notes("always has the better element")),
    (r"(?:is |are )?applied as undispellable|buffs granted to the caster are applied as "
     r"undispellable", _notes("its buffs cannot be dispelled")),
    (r"cannot receive recover health effects and damage sharing effects",
     lambda match: [Draft(What.FORBIDS, Who.SELF, thing=thing) for thing in (
         "recover Health", "have its damage shared")]),
    (rf"({_SIDES}) cannot ((?:counterattack|revive|be granted immortality)(?:(?: and cannot| or| "
     r"and) (?:counterattack|revive|be granted immortality))*)", _forbids),
    (r"(?:reduces|decreases) the effect of (?:combat readiness increases (?:granted to the enemy|"
     r"provided by speed)|(?:decreased combat readiness debuffs|combat readiness decreases) "
     r"inflicted on (?:all allies|the caster)) by \d+%|decreases combat readiness increase effects of all heroes by \d+%|"
     r"amplifies the effect of combat readiness increases the caster receives by \d+%|"
     r"combat readiness increase effects of all heroes is not applied", _push_effect),
    (r"decreases the amount of (soul|focus|fighting spirit|resources) (?:gained|acquired) by the "
     r"enemy by (\d+)%", _less_gain),
    (r"(?:the caster )?receives (\d+)% of (?:the )?damage (?:taken by an ally|suffered by the "
     r"ally in the back row) in their place", _share),
    (r"(?:the caster )?reflects (\d+)% of the damage suffered( from a critical hit)? to the "
     r"attacker", _reflect),
    (r"(?:this attack|this skill|§\d+)? ?(?:changes into|becomes) an attack that target'?s all "
     r"enemies", _all_instead),
    (r"(?:(?:this|increased attack|the caster's increased defense|penetration increase|the fixed "
     r"damage increase|promotion|§\d+|(?:the )?(?:[a-z]+ ){1,2}increase) )?(?:effect )?"
     r"(?:of the caster )?can (?:only )?(?:stack|be applied) up to "
     r"(\d+|three|five) times|stacking up to (\d+) times", _stacks),
    (r"nullifying damage from skills",
     lambda match: [Draft(What.IMMUNE, Who.SELF, thing="damage from skills")]),
    (r"doubles effect chance|doubles the effects of combat readiness increase and fighting spirit "
     r"gained|doubles amount recovered|doubles (?:the )?(?:effects?|amount)(?: of [a-z ]+?(?: gained| decrease)?)?"
     r"(?= ,| and|$)", _change),
    (r"(?:chance to activate §\d+|effect chance|acquired fighting spirit|amount recovered|combat readiness increase amount|all "
     r"counterattack chances of the caster|the amount of fighting spirit gained|damage dealt and "
     r"injuries) (?:is|are) doubled", _change),
    (r"double the amount of focus gained", _change),
    (r"injuries decrease max health of the target by up to (\d+)% every time this skill is used",
     lambda match: [Draft(What.INJURY, Who.ENEMY, most=int(match[1]), percent=True)]),
    (r"as health decreases , attack , defense , and speed increase",
     lambda match: [Draft(What.STAT_UP, Who.SELF, thing=thing, grows="its lost Health")
                    for thing in ("Attack", "Defense", "Speed")]),
    (r"decreases additional damage and fixed damage received by allies from heroes by (\d+)%",
     lambda match: [Draft(What.LESS_DAMAGE, Who.ALLIES, thing="additional and fixed damage",
                          amount=int(match[1]), percent=True)]),
    (r"damage sharing effects are ignored",
     lambda match: [Draft(What.IGNORES, Who.SELF, thing="damage sharing")]),
    (r"speed of the caster is fixed [a-z ]+, and speed of all heroes except for the "
     r"caster is limited to a maximum of (\d+)% of the caster's speed", lambda match: [
         Draft(What.NOTE, Who.SELF, thing="its Speed stays as it is at the start of battle"),
         Draft(What.FORBIDS, Who.OTHERS, amount=int(match[1]), percent=True,
               thing=f"be faster than {match[1]}% of its Speed")]),
    (r"swaps with §\d+", _change),
    (r"speed of all heroes except for the caster is limited to a maximum of (\d+)% of the "
     r"caster's speed", lambda match: [
         Draft(What.FORBIDS, Who.OTHERS, amount=int(match[1]), percent=True,
               thing=f"be faster than {match[1]}% of its Speed")]),
    (r"the same effect is applied", _notes("the same happens as for a living ally")),
    (r"spreading the selected target's debuffs",
     lambda match: [Draft(What.CHANGE, Who.ENEMIES, thing="spreads the target's debuffs")]),
    (r"increases health ratios of an ally and the caster to the higher [a-z ]+? two",
     lambda match: [Draft(What.CHANGE, who, thing="lifts Health to the higher share of the two",
                          helps=True, people=((Who.ALLY, ""), (Who.SELF, "")))
                    for who in (Who.ALLY, Who.SELF)]),
    (r"redistributes health so that [a-z ]+? equal health ratio",
     lambda match: [Draft(What.CHANGE, Who.ALLIES, thing="shares Health out evenly",
                          helps=True)]),
    (r"health ratio increase effect is unaffected by [a-z ]+? healing effects",
     _notes("not changed by what raises or lowers healing")),
    (r"some of the damage dealt is absorbed to heal all allies",
     lambda match: [Draft(What.HEAL, Who.ALLIES, grows="damage dealt")]),
    (r"one bleeding effect ignores effect resistance",
     lambda match: [Draft(What.IGNORES, Who.SELF, thing="Effect Resistance", times=1,
                          if_="for one bleeding effect")]),
    (r"(?:increases )?burn damage suffered by enemies by (\d+)%",
     lambda match: [Draft(What.MORE_DAMAGE, Who.ENEMIES, thing="burn", percent=True,
                          amount=int(match[1]))]),
    (r"elite or boss monsters cannot be cursed", _notes("not against monsters")),
    (r"(?:poison )?effects can be stacked up to (\d+) times", _stacks),
    (r"effects upon death are only [a-z ]+? a hero's death",
     _notes("only when a hero dies")),
    (r"\[ ((?:acquire|gain|consume)s?) (\d+) (soul|focus|fighting spirit) \]", _bracketed),
)


class _Phrase(NamedTuple):
    pattern: re.Pattern
    make: Callable[[re.Match], list[Draft]]


_PHRASES = tuple(_Phrase(re.compile(pattern + r"(?= ,| and\b| before\b| but\b| when\b|$)"), make)
                 for pattern, make in _TABLE)
STARTS = frozenset({
    "this", "the", "changed", "cannot", "does", "always", "a", "unaffected", "is", "begins",
    "starts", "only", "it", "reflected", "can", "cooldown", "attacks", "are", "applied",
    "buffs", "all", "enemies", "enemy", "allies", "reduces", "decreases", "receives",
    "reflects", "changes", "becomes", "increased", "penetration", "promotion", "effect",
    "stacking", "doubles", "chance", "acquired", "amount", "damage", "[", "will", "concealment",
    "illusion", "volatility", "one", "double", "poison", "amplifies", "combat", "as", "some",
    "spreading", "redistributes", "health", "increases", "swaps", "speed", "nullifying",
    "elite", "injuries", "effects", "inflicts", "triggers", "caster's", "attack", "defense",
    "additional", "consumes"})


def phrase(rest: str) -> tuple[list[Draft], int] | None:
    """What the set phrase at the beginning of these words means, and how many words it has."""
    for one in _PHRASES:
        if match := one.pattern.match(rest):
            return one.make(match), len(match[0].split())
    return None


_LIMIT = re.compile(
    r"(?:(?P<what>.+?) )?can (?:only )?be (?:only )?(?:activated|triggered|granted)"
    r"(?: (?P<often>once|up to \d+ times))?(?: (?P<per>per turn|per battle|every \d+ turns?"
    r"(?: \( s \))?))?(?P<own>(?: ,)? (?:during|of) the caster(?:'s turn)?)?")


def limit(sentence: str) -> tuple[str, str] | None:
    """Of "X can only be activated once every 3 turns": what is limited, and how."""
    match = _LIMIT.fullmatch(sentence)
    if not match or not (match["often"] or match["per"]):
        return None
    return match["what"] or "", " ".join(filter(None, (
        match["often"], (match["per"] or "").replace("turn ( s )", "turn"),
        "in its own turn" if match["own"] else "")))
