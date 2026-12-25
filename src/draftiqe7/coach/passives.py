"""What a hero's skills do in the fight when somebody acts, read from the skill texts.

Two questions: what happens when this hero is attacked, and what do my own heroes set off or
lose while it is there. Every finding quotes its sentence. Rather nothing than a guess: what no
rule reads is not said. Whether a skill is passive is read from its words, since the data does
not mark all of them.
"""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from draftiqe7.models.hero import Hero, Skill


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


def sentences(hero: Hero) -> Iterable[tuple[Skill, str, str]]:
    """Each skill with each of its sentences, as written and in small letters."""
    for skill in hero.skills or ():
        for part in re.split(r"(?<=[.!])\s+|\n", skill.description or ""):
            if part:
                yield skill, part, part.casefold().replace("’", "'")


def _any(hero: Hero, *patterns: str, without: str = "") -> bool:
    return any(all(re.search(pattern, text) for pattern in patterns)
               and not (without and re.search(without, text))
               for _, _, text in sentences(hero))


# What my own heroes do

# "Attack" is a stat as well: "inflict decreased Attack on all enemies" attacks nobody.
ATTACKS_ALL = (r"(?<!increase )(?<!increased )(?<!decrease )(?<!decreased )\battack(?:s|ing)?\b"
               r"(?:(?!\bbefore\b|\bdispel|\bdecreas|\binflict)[^.,])*\ball enemies\b")


def attacks_all(hero: Hero) -> int:
    """The skill that hits every enemy, the last one first. 0: none does."""
    return max((skill.slot for skill, _, text in sentences(hero) if re.search(ATTACKS_ALL, text)
                and not re.search(r"^after an ally|\ban ally (?:except for the caster )?uses",
                                  text)), default=0)


def takes_extra_turns(hero: Hero) -> bool:
    return _any(hero, r"\bextra turn\b", without=r"\b(?:enemy|ally)'s extra turn")


def strikes_back(hero: Hero) -> bool:
    return _any(hero, r"\bcounterattack(?:s|ing)?\b", without=(
        r"\bcannot\b|\bnot (?:activated|trigger|activate)|\b(?:a|extra attack,) counterattack\b"
        r"(?! from)|\benemy counterattacks"))


def revives(hero: Hero) -> bool:
    return _any(hero, r"\breviv(?:es|ing)\b|\bgrants? [^.]*\brevive\b|"
                r"\bto revive (?:them|all dead allies)\b", without=r"\bcannot\b|\benemy reviv")


def forbids_revival(hero: Hero, to_its_own: bool) -> bool:
    """Whether nobody can revive while it is there, on its own side or on the other one."""
    return _any(hero, r"\b(?:allies and enemies|all heroes) cannot revive\b" if to_its_own else
                r"\b(?:enemies|all heroes) cannot revive\b")


def makes_immortal(hero: Hero) -> bool:
    return _any(hero, r"\bgrant\w* [^.]*\bimmortality\b", without=r"\bcannot\b|\benemy is granted")


def pushes(hero: Hero) -> bool:
    """Whether it brings somebody of its own team closer to the next turn, basic skill aside."""
    return any(skill.slot > 1 and re.search(r"\bincreas\w* [^.]*\bcombat readiness\b", text)
               for skill, _, text in sentences(hero))


def extra_attacks(hero: Hero) -> bool:
    return strikes_back(hero) or _any(
        hero, r"\bas an extra attack\b|\btrigger\w* a dual attack\b",
        without=r"\bcannot\b|\bnot (?:activated|trigger)")


def skill_without_attack(hero: Hero) -> int:
    """The slot of a skill used on a turn that attacks nobody, or 0."""
    for skill in hero.skills or ():
        text = (skill.description or "").casefold()
        if skill.slot > 1 and not skill.passive and skill.cooldown and not re.match(
                r"when |after |upon |at the ", text) and not any(
                "damage dealt" in line.casefold() for line in skill.enhancements or ()) and (
                not re.search(r"\battacks (?!increas)|\battacking\b|\bto attack\b|"
                              r"\battack (?:all|the) enem|\bdeal\w* [^.]*damage", text)):
            return skill.slot
    return 0


# What an enemy does about it

_REACTS = (  # what follows in the same sentence, and how it is said: always, or only sometimes
    (r"\bincreas\w* (?:the )?(?:caster's )?combat readiness\b(?! of each)",
     ("gives {enemy} Combat Readiness", "can give {enemy} Combat Readiness")),
    (r"\bactivates?\b|\bcounterattacks?\b|\buses\b", ("sets off {enemy}", "can set off {enemy}")),
    (r"\bcooldowns?\b", ("shortens {enemy}'s cooldowns", "can shorten {enemy}'s cooldowns")),
)
_SOMETIMES = re.compile(r"\b(?:when|if)\b|\b(?!100%)\d+% chance")


def _reacts(text: str) -> str:
    sometimes = bool(_SOMETIMES.search(text))
    return next((said[sometimes] for pattern, said in _REACTS if re.search(pattern, text)),
                "can help {enemy}" if sometimes else "helps {enemy}")


# When, who of mine does that, how it is said, and how much it matters.
_SET_OFF: tuple[tuple[str, Callable[[Hero], object] | None, str, int], ...] = (
    (r"\ball heroes except for the caster cannot counterattack", strikes_back,
     "{mine} cannot counterattack while {enemy} is there.", 9),
    (r"\b(?:enemies|all heroes) cannot revive", revives,
     "{mine} cannot revive anybody while {enemy} is there.", 9),
    (r"\ball heroes [^.]*\bcannot be granted immortality", makes_immortal,
     "{mine} cannot grant Immortality while {enemy} is there.", 9),
    (r"\bif an enemy takes the first turn, grants immunity", None,
     "If you move first, {enemy} grants its team Immunity.", 8),
    (r"^at the start of an enemy's extra turn\b(.*)", takes_extra_turns,
     "An Extra Turn of {mine} {does}.", 8),
    (r"^(?:after|when) suffering an attack that targets all allies\b(.*)", attacks_all,
     "An attack on all by {mine} {does}.", 8),
    (r"^when combat readiness of an enemy increases\b(.*)", pushes,
     "Combat Readiness from {mine} also gives {enemy} some.", 7),
    (r"\bcombat readiness increase effects of all heroes by 100%", pushes,
     "{enemy} can stop all Combat Readiness from {mine}.", 7),
    (r"^(?:after|when) (?:an|the) enemy uses a non-attack skill\b(.*)", skill_without_attack,
     "A skill of {mine} that attacks nobody {does}.", 7),
    (r"^after an enemy counterattacks\b(.*)", strikes_back, "A counterattack of {mine} {does}.", 7),
    (r"^when an ally suffers a counterattack\b(.*)", strikes_back,
     "A counterattack of {mine} {does}.", 7),
    (r"^(?:after|when) an ally (?:suffers|is attacked by) an extra attack, counterattack\b(.*)",
     extra_attacks, "An extra attack of {mine} {does}.", 7),
    (r"^when an ally suffers an attack that targets all allies\b(.*)", attacks_all,
     "An attack on all by {mine} {does}.", 6),
    (r"\breduces the effect of combat readiness increases granted to the enemy by 50%", pushes,
     "{enemy} halves the Combat Readiness {mine} gives.", 6),
    (r"^when an enemy revives\b(.*)", revives, "A revival by {mine} {does}.", 6),
    (r"^at the end of someone's turn, when (?:an|the) enemy (?:has|is granted) immortality\b(.*)",
     makes_immortal, "Immortality from {mine} {does}.", 6),
    (r"\bfor each buff granted to (?:an|the) enemy\b", None,
     "Every buff on your team helps {enemy}.", 5),
    (r"^when an ally is attacked by an enemy who has a buff\b(.*)", None,
     "Whoever attacks with a buff {does}.", 4),
    (r"^when an ally (?:except for the caster )?suffers a critical hit"
     r"(?=.*\b(?:counterattacks|activates?)\b)(.*)", None,
     "A Critical Hit on its team {does}.", 3),
)


def set_off(enemy: Hero) -> tuple[Reaction, ...]:
    """What my heroes could set off in this enemy, or cannot do while it is there, the most
    important first."""
    found = []
    for pattern, needs, said, weight in _SET_OFF:
        for skill, quote, text in sentences(enemy):
            if match := re.search(pattern, text):
                rest = match.group(1).lstrip(", ") if match.groups() else ""
                found.append(Reaction(skill.slot, quote, said.replace("{does}", _reacts(rest)),
                                      weight, needs))
                break
    return tuple(sorted(found, key=lambda reaction: -reaction.weight))


_HIT = re.compile(r"^(?:after|when) (?:being )?attacked\b(?! by an enemy)|"
                  r"^at the moment (?:the caster is|of being) attacked\b|"
                  r"\bwhen the caster is debuffed after being attacked\b")
_WHEN_HIT = (  # what the sentence does then, how it is said, and how much that matters
    (r"\bmaking them counterattack|\btriggers a counterattack from",
     "Hits on {enemy} can make others of its team counterattack.", 7),
    (r"\bcounterattack\b", "{enemy} may counterattack when attacked.", 8),
    (r"\bincreas\w* combat readiness of all allies",
     "Hits on {enemy} give its whole team Combat Readiness.", 8),
    (r"\bwhen the caster does not\b.*\bincreas\w* combat readiness",
     "Hits can give {enemy} Combat Readiness.", 7),
    (r"\bincreas\w* combat readiness", "Hits give {enemy} Combat Readiness.", 8),
    (r"^(?!.*evade).*\bdecreas\w* (?:skill )?cooldowns?", "Hits shorten {enemy}'s cooldowns.",
     7),
    (r"\breflects\b|\binflicts damage on the attacker", "{enemy} can hurt whoever attacks it.", 6),
)


def when_attacked(hero: Hero) -> tuple[Reaction, ...]:
    """Why it may be better to leave this hero alone at first, the strongest reason first."""
    found = {}
    for skill, quote, text in sentences(hero):
        said = weight = None
        if limit := re.search(r"\bdamage suffered in one attack does not exceed (\d+)% ", text):
            said, weight = f"One hit takes at most {limit[1]}% of {{enemy}}'s Health.", 4
        elif _HIT.search(text):
            said, weight = next(((said, weight) for pattern, said, weight in _WHEN_HIT
                                 if re.search(pattern, text)), (None, None))
        elif "start of battle" in text and "adopts a counterattacking stance" in text:
            said, weight = "{enemy} counterattacks when attacked.", 9
        elif re.search(r"\breceiv\w* lethal damage", text) and re.search(
                r"\bimmortality\b|\brevives\b", text) and "ally" not in text:
            said, weight = "{enemy} survives the first deadly hit.", 5
        if said:
            found.setdefault(said, Reaction(skill.slot, quote, said, weight))
    return tuple(sorted(found.values(), key=lambda reaction: -reaction.weight))
