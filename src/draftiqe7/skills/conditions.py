"""When a skill does something: the parts of a sentence that begin with "when", "after" or "at".

A trigger becomes a `When`. A state ("when the caster is stealthed") keeps its words. Words that
fit neither list are no known condition, and the sentence stays unread.
"""

import re
from functools import lru_cache
from typing import NamedTuple

from draftiqe7.skills.model import When, Who
from draftiqe7.skills.words import VERBS

STARTS = frozenset({"when", "whenever", "if", "after", "upon", "at", "every", "each", "while",
                    "for", "during", "each", "as", "until", "regardless", "unless", "per", "on"})


class Condition(NamedTuple):
    whens: tuple[When, ...]
    state: str = ""  # what else has to be so, in the words of the text
    about: Who | None = None  # who "the target" is, if the condition names somebody


_ALLY = r"(?:an ally|all allies|the ally(?: with the [a-z ]+?| in the back row)?|" \
        r"the foremost ally)(?: except for the caster)?"
_ENEMY = r"(?:an|the|any) enem(?:y|ies)"

# Each whole condition, in small letters.
_TRIGGERS: tuple[tuple[str, When], ...] = (
    (r"at the start of (?:the )?(?:first )?battle", When.BATTLE_START),
    (r"at the (?:start|beginning) of (?:the |each |every |the caster's )?turn", When.TURN_START),
    (r"(?:at the end of|after) (?:the |the caster's )turn", When.TURN_END),
    (r"at the (?:start|beginning) of an ally's extra turn", When.ALLY_EXTRA_TURN),
    (r"at the (?:start|beginning) of an enemy's extra turn", When.ENEMY_EXTRA_TURN),
    (r"at the start of (?:an ally's|the foremost ally's) turn(?: except for the caster)?",
     When.ALLY_TURN_START),
    (r"when the ally with the highest attack starts their turn", When.ALLY_TURN_START),
    (r"at the end of (?:an ally's|an ally except for the caster's) turn", When.ALLY_TURN_END),
    (r"at the start of (?:an|the) enemy's turn", When.ENEMY_TURN_START),
    (r"at the end of (?:an|the) enemy's turn|when an enemy's turn ends", When.ENEMY_TURN_END),
    (r"at the start of someone's turn", When.ANY_TURN_START),
    (r"at the end of (?:someone's|a) turn", When.ANY_TURN_END),
    (r"(?:when|after|after being|when being) attacked(?: by (?:a hero|an enemy(?: inflicted with"
     r" [a-z ]+)?))?|at the moment (?:of being|the caster is) attacked", When.ATTACKED),
    # "all enemies" is said from the attacker's side.
    (r"(?:when|after) suffering an attack that targets all (?:allies|enemies)",
     When.ATTACKED_WITH_ALL),
    (r"(?:when|after) suffering a critical hit|(?:when|at the moment) the caster suffers a "
     r"critical hit", When.CRIT_SUFFERED),
    (r"(?:upon receiving|when the caster receives) lethal damage", When.LETHAL),
    (r"upon dying|when the caster dies", When.DIES),
    (r"when (?:successfully )?evading|if the caster successfully evades", When.EVADES),
    (r"(?:when|after|after the caster is) attacking(?: the enemy)?|"
     r"(?:each|every) time the caster attacks"
     r"(?: an enemy)?", When.ATTACKS),
    (r"when (?:the|an|a) (?:enemy|target) is defeated", When.KILLS),
    (r"when counterattacking|when triggered as a counterattack", When.COUNTERS),
    (r"after using (?:a skill|§\d+)", When.USES_SKILL),
    (r"when using soulburn", When.USES_SKILL),  # its own
    (r"after using a basic skill", When.USES_BASIC),
    (r"(?:when|after|every time) (?:using this skill|this skill is used)", When.USE),
    (rf"(?:when|after|every time|at the moment) {_ALLY} is attacked"
     r"(?: by (?:a single attack|a dual attack|an enemy who has a buff|an enemy "
     r"inflicted with [a-z ]+))?|after every attack suffered by an ally(?: except "
     r"for the caster)?",
     When.ALLY_ATTACKED),
    (rf"(?:when|after) {_ALLY} suffers an attack that targets all (?:allies|enemies)",
     When.ATTACKED_WITH_ALL),
    (rf"(?:when|after) {_ALLY} suffers a critical hit", When.ALLY_CRIT_SUFFERED),
    (rf"(?:when|after) {_ALLY} suffers a counterattack", When.ALLY_COUNTERED),
    (rf"(?:when|after) {_ALLY} (?:suffers|is attacked by) an extra attack(?: or counterattack or "
     r"dual attack)?", When.ALLY_EXTRA_ATTACKED),
    (rf"when {_ALLY} receives lethal damage", When.ALLY_LETHAL),
    (rf"when {_ALLY} (?:dies|is defeated)", When.ALLY_DIES),
    (rf"when {_ALLY} evades", When.ALLY_EVADES),
    (rf"after {_ALLY} (?:attacks|uses a single attack)", When.ALLY_ATTACKS),
    (rf"after {_ALLY} uses an attack that targets all enemies", When.ALLY_ATTACKS_ALL),
    (rf"(?:when|after) {_ALLY} uses a skill|when an? [a-z]+ elemental ally uses a skill",
     When.ALLY_USES_SKILL),
    (rf"after {_ALLY} uses a basic skill", When.ALLY_USES_BASIC),
    (rf"(?:when|if|after) {_ALLY} uses a non-attack skill", When.ALLY_NO_ATTACK),
    (rf"(?:when|after) {_ALLY} makes a critical hit", When.ALLY_CRITS),
    (rf"when {_ALLY} defeats an enemy", When.ALLY_KILLS),
    (rf"(?:when|after) {_ENEMY} uses a non-attack skill", When.ENEMY_NO_ATTACK),
    (rf"after {_ENEMY} uses a skill", When.ENEMY_USES_SKILL),
    (rf"after {_ENEMY} counterattacks", When.ENEMY_COUNTERS),
    (rf"when {_ENEMY} revives", When.ENEMY_REVIVES),
    (r"when combat readiness of an enemy increases(?: during battle)?", When.ENEMY_PUSHED),
    (r"when combat readiness of an enemy is decreased", When.ENEMY_PUSHED_BACK),
    (rf"(?:when|every time) {_ENEMY} dies", When.ENEMY_DIES),
    (r"(?:when|every time) (?:someone|somebody) dies", When.ANYBODY_DIES),
    (r"when (?:someone|an ally) uses a soulburn", When.SOULBURN),
    (r"after suffering a counterattack", When.ATTACKED),
    (r"after (?:successfully )?evading", When.EVADES),
    (r"after (?:delivering|making) a critical hit", When.CRITS),
    (r"when attacking with an extra attack|after attacking with a (?:non-)?basic skill",
     When.ATTACKS),
    (r"after a successful attack", When.ATTACKS),
    (r"after any ally is attacked", When.ALLY_ATTACKED),
    (r"when the ally granted [a-z ]+ dies", When.ALLY_DIES),
    (r"when an enemy is defeated by §\d+(?: or §\d+)?", When.KILLS),
    (r"at the start of every turn", When.TURN_START),
    (r"when an enemy dies", When.ENEMY_DIES),
    # Rare ones, which keep their words
    (r"after attacking or being attacked|when focus is at \d+ after attacking or being attacked|"
     r"after attacking (?:[a-z]+|\d+) times|when a mission is complete|"
     r"at the end of every \d+ ally turns|at the moment of every [a-z]+ attack suffered|"
     r"when an ally's health decreases|when a dual attack is triggered|"
     r"at the start of [a-z]+(?: and [a-z]+)? elemental allies' turns|when dispelled",
     When.OTHER),
)
_TRIGGERS_READ = tuple((re.compile(pattern), when) for pattern, when in _TRIGGERS)
# These say more than the `When` they become, so the words are kept beside it.
_KEEPS_WORDS = re.compile(
    r"\bin the back row\b|\bforemost\b|\bwith the\b|\belemental\b|\binflicted with\b|"
    r"\bwho has\b|\bsingle attack\b|\bdual attack\b|\bextra attack\b|\bby a hero\b|"
    r"\bexcept for the caster\b|\bever(?:y|ything)\b|\beach time\b|\ban ally uses a soulburn\b|"
    r"\bwith an extra attack\b|\btriggered as\b|\bbasic skill\b|\bgranted\b|§|"
    r"\bsuffering a counterattack\b|\btimes\b|\bmission\b|\bevery \d|\bfourth\b|"
    r"\bdecreases\b|\bhas a buff\b|\bwhen using soulburn\b|"
    r"\bor being attacked\b|\btriggered\b|\bdispelled\b|\bsuccessful attack\b")

_SOMEBODY = (r"(?:the caster(?: and the target)?|the target|the enemy|an enemy|an ally|all allies|"
             r"the ally(?: in the back row)?|the foremost ally|the penetration target|"
             r"the attacker)(?: except for the caster)?")
_NUMBER = (r"(?:(?:at |greater than |less than |higher than )?\d+%?"
           r"(?: (?:or|of) (?:more|less|higher))?|full)")
_VALUE = (r"(?:current health|max health|health|attack|defense|speed|combat readiness|focus|"
          r"stacked focus|"
          r"fighting spirit|soul|mana|omen)")
_STATES = tuple(map(re.compile, (
    # who has what
    rf"(?:when|if) {_SOMEBODY} (?:is|is not|was|is already) (?:granted|inflicted with) "
    r"[a-z§0-9 '()\-]+",
    rf"(?:when|if|while) {_SOMEBODY} (?:is|is not) (?:stealthed|enraged|immortal|invincible|"
    r"buffed|debuffed|stunned|asleep|bleeding|burned|sealed|silenced|targeted|deified|poisoned|"
    r"provoked|dead|already dead|a hero|not a hero|an elite or boss monster|at max health|"
    r"in the (?:front|back) row|of the [a-z]+ element|an? [a-z]+ elemental (?:hero|enemy))"
    r"(?: after the attack)?",
    rf"(?:when|if) {_SOMEBODY} (?:has|does not have|had no|had) (?:an? |no )?(?:prior )?"
    r"(?:buffs?|debuffs?|perception|immortality|debuff which prevents movement|debuffs|"
    r"dirge bullet)",
    r"when (?:not )?(?:stealthed|granted [a-z§0-9 ]+)",
    # values
    rf"(?:when|if) (?:the caster's |the target's |the enemy's |the ally's |an ally's |an "
    rf"enemy's |the foremost ally's )?{_VALUE} (?:is|exceeds) (?:stacked to )?{_NUMBER}",
    rf"when {_VALUE} of {_SOMEBODY} is {_NUMBER}",
    r"when combat readiness of the ally with the highest attack except for the caster is "
    rf"{_NUMBER}",
    rf"when (?:the caster's|the enemy's|the target's) {_VALUE} is greater than "
    rf"(?:the target's|the caster's|the penetration target's) {_VALUE}",
    r"when the speed of the caster is greater than the speed of the target",
    r"(?:when|if) (?:the |expected )?damage suffered is (?:equivalent to )?\d+% or more of max "
    r"health",
    r"if the target's combat readiness decreases to 0",
    r"when [a-z§0-9' ]+ is stacked to \d+",
    # turns, skills and how they are used
    r"when it is (?:not )?the caster's turn",
    r"when used on the caster's turn",
    r"when (?:used|activated|triggered) (?:against|as|by) [a-z§0-9' ]+",
    r"(?:when|if) (?:§\d+|this skill|the skill) is (?:not )?(?:on cooldown|available according to "
    r"cooldown count|unavailable due to cooldown count)",
    r"when (?:the )?§\d+ is triggered by §\d+",
    r"if it was not triggered by a dual attack(?: and the caster (?:has a buff|is granted "
    r"[a-z ]+))?",
    r"when (?:the )?(?:detain is inflicted)",
    r"when there are three or fewer enemies",
    r"when more than one damage (?:reduction|sharing) effect(?: of the same kind)? is granted",
    # the team
    r"when all allies are (?:[a-z]+ elemental(?: heroes)?|of different elements)",
    r"when [a-z ]+ is on the ally team",
    r"if an? (?:enemy|ally) takes the first turn",
    r"if the caster has perception and when the enemy is not an elite of boss monster",
    r"when the target is (?:not )?an? [a-z]+(?: elemental hero)?",
    r"when the caster has an? §\d+",
    r"if it was not triggered by a dual attack , and the caster has a buff",
    r"when in the (?:front|back) row",
    r"while in the §\d+ state",
    r"on the caster's turn",
    r"when dispelling the target's buff",
    r"when using this skill",
    r"when the enemy is not a hero",
    r"when the enemy is not an elite or boss monster(?: and the caster is granted [a-z ]+)?",
    r"during battle",
    r"on the next attack",
    r"for allies that are not dead",
    r"with fewer enemies|as enemies become fewer|with a critical hit|with (?:the )?caster's lost "
    r"health",
    r"per (?:critical hit|target|surviving ally|[a-z]+ (?:debuff|effect) inflicted(?: on the target)?|"
    r"attacked ally|ally attacked)|per every "
    r"[a-z]+ effect inflicted(?: on the enemy)?",
    r"when a buff is dispelled",
    r"if the target was [a-z]+",
    r"if the caster suffers a non-critical hit",
    r"while [a-z ]+ is maintained",
    r"regardless of whether the attack hits",
    r"for (?:each|every) (?:critical hit made|surviving ally|target|focus|(?:de)?buff (?:dispelled|"
    r"(?:inflicted on|granted to) (?:the caster|the target|the enemy|an enemy|all enemies|an "
    r"ally))|[a-z]+ inflicted|attacked ally(?: except for the caster)?)",
)))
_TOGETHER = re.compile(r" and (?=at |when |if )")
_AFTER = re.compile(r"(.+) (after being attacked|on the caster's turn|during battle|"
                    r"at the start of the turn|at the end of the turn)")
_ABOUT = ((re.compile(r"\bthe foremost ally\b"), Who.FRONT_ALLY),
          (re.compile(r"\bthe ally in the back row\b"), Who.BACK_ALLY),
          (re.compile(r"\bthe ally with the\b"), Who.ALLY_BY_STAT),
          (re.compile(r"\ball(?:y|ies)\b"), Who.ALLY),
          (re.compile(r"\benemy\b|\battacker\b"), Who.ENEMY))


_IN_STATES = frozenset({"has", "takes", "suffers", "decreases", "burns"})


def unknown(text: str) -> Condition | None:
    """A condition in words the app has never seen: kept as it is, as `When.OTHER`. None if a
    verb inside shows that no condition ends there."""
    if text.split()[0] not in ("when", "whenever", "if", "after", "upon", "while", "during") or any(
            VERBS.get(word, ("", ""))[0] in _DOES and VERBS[word][1] in ("s", "ing")
            for word in text.split()) or re.search(r"^after \w+ing\b| and \w+ing\b", text):
        return None
    return Condition((When.OTHER,), text, _about(text))


# Verbs of effects, which no condition contains except as something somebody does.
_DOES = frozenset({
    "increase", "decrease", "reduce", "inflict", "grant", "gain", "recover", "heal", "revive",
    "activate", "trigger", "counterattack", "consume", "extend", "detonate", "ignore",
    "penetrate", "absorb", "dispel", "transfer", "deal", "steal", "make", "put", "reset"})


def _about(text: str) -> Who | None:
    if text == "for allies that are not dead":
        return Who.ALLIES
    if text.startswith(("for ", "per ")):
        return None  # that is how often, not whom
    return next((who for pattern, who in _ABOUT if pattern.search(text)), None)


@lru_cache(maxsize=2000)
def condition(text: str) -> Condition | None:
    """What a condition means, or None if it is none the app knows."""
    for pattern, when in _TRIGGERS_READ:
        if pattern.fullmatch(text):
            return Condition((when,), text if _KEEPS_WORDS.search(text) else "", _about(text))
    # A verb inside means that a comma is missing and an action was taken in.
    acts = any(VERBS.get(word, ("", ""))[1] == "s" and word not in _IN_STATES
               for word in text.split())
    if not acts and any(pattern.fullmatch(text) for pattern in _STATES):
        return Condition((), text, _about(text))
    parts = _TOGETHER.split(text)
    if len(parts) > 1 and not text.startswith("if it was not"):
        found = [condition(part) for part in parts]
        if None in found:
            return None
        whens = tuple(dict.fromkeys(when for one in found for when in one.whens))
        states = [one.state for one in found if one.state]
        if whens and states:
            return None  # which belongs to which is not said
        return Condition(whens, " and ".join(states), found[0].about)
    at = text.find(" when ")  # "upon receiving lethal damage when the skill is available ..."
    if at > 0 and (first := condition(text[:at])) and (state := condition(text[at + 1:])) and (
            first.whens and not state.whens):
        return Condition(first.whens, state.state, first.about)
    if match := _AFTER.fullmatch(text):
        first, tail = condition(match[1]), match[2]
        if first is None:
            return None
        if tail == "after being attacked" and not first.whens:
            hurt = When.ALLY_ATTACKED if first.about and first.about.friendly else When.ATTACKED
            return Condition((hurt,), first.state, first.about)
        if tail == "at the start of the turn":
            return None if first.whens else Condition((When.TURN_START,), first.state, first.about)
        if tail == "at the end of the turn":
            return None if first.whens else Condition((), f"{first.state}, {tail}", first.about)
        if tail in ("on the caster's turn", "during battle"):
            return Condition(first.whens, " ".join(filter(None, (first.state, tail))),
                             first.about)
    return None
