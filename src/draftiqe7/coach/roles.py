"""What a hero can do in a team, read from facts the app has, never from memory.

The owner fixed the seven roles; a hero may have several. Each rule below is about skill
texts, listed effects or base stats, and each finding says which of them it rests on. A
role is missed rather than invented: basic attacks do not count, since their side effects
have small chances, and a hero no rule fits has no known role.
"""

import re
from bisect import bisect_left
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum

from draftiqe7.knowledge.entries import Entry
from draftiqe7.models.hero import Effect, Hero, HeroCatalog, Skill

HIGH, MIDDLE = 2 / 3, 1 / 2  # places among all heroes of the installed data


class Role(StrEnum):
    """The words are also the ones reviewed entries use."""

    OPENER = "opener"
    DAMAGE_DEALER = "damage dealer"
    BRUISER = "bruiser"
    TANK = "tank"
    SUPPORT = "support"
    DEBUFFER = "debuffer"
    CROWD_CONTROL = "crowd control"


@dataclass(frozen=True)
class RoleFinding:
    role: Role
    why: str


# Effects by the name the hero data gives them.
_STOPS = {"stun": "stun", "sleep": "sleep", "silence": "silenc", "provoke": "provok",
          "redirected provoke": "provok", "fear": "fear"}
_WEAKENS = frozenset({
    "decrease defense", "decrease attack", "decrease speed", "decrease hit chance", "bleed",
    "burn", "poison", "bomb", "venom", "unhealable", "cannot buff", "restrict", "target", "seal",
    "bind", "curse", "frostbite", "magic nail", "rupture", "cannot counterattack", "vampiric touch",
    "stigma", "collapse"})
_HELPS = frozenset({
    "healing", "continuous heal", "cleanse", "barrier", "immunity", "invincible", "immortal",
    "revive", "resurrect", "skill nullifier", "increase defense", "debuff immunity"})
_DRAINS = frozenset({"decrease combat readiness", "dispel"})
_PUSH = "increase combat readiness"

_ENEMIES = re.compile(r"\ball (?:the )?enemies\b")
_ALLIES = re.compile(r"\ball (?:the )?(?:other )?allies\b|\b(?:to|of|from) (?:an|the|one) ally\b"
                     r"|\bally with the\b")
_ALL_ALLIES = re.compile(r"\bcombat readiness of all (?:the )?(?:other )?allies\b"
                         r"|\ball (?:the )?(?:other )?allies\b[^.]*\bcombat readiness\b")
_STURDY_DAMAGE = re.compile(
    r"damage dealt[^.]*proportional to the caster['’]s (?:max health|defense|lost health)")
_ATTACKS = re.compile(r"\battack(?:s|ing)\b")
_NOT_DONE_HERE = r"(?:immun[^.]*|(?:is|are|when|while|from|cannot be) (?:\w+ ){0,3})"


def _known_name(effect: Effect) -> str:
    """Plain and lower case, so that tests with invented effects use the same rules."""
    return effect.name.casefold().removeprefix("sample ").split(" (")[0]


class RoleReader:
    """Reads the roles of all heroes of one catalogue, once."""

    def __init__(self, catalog: HeroCatalog) -> None:
        self._effects = {effect.id: _known_name(effect) for effect in catalog.effects or ()}
        self._sorted = {stat: sorted(value for hero in catalog.heroes
                                     if (value := _stat(hero, stat)) is not None)
                        for stat in ("Attack", "Health", "Defense", "Speed")}
        self._found = {hero.id: self._read(hero) for hero in catalog.heroes}

    def of(self, hero_id: str) -> tuple[RoleFinding, ...]:
        """Empty means unknown, also for a hero the data does not have."""
        return self._found.get(hero_id, ())

    def _read(self, hero: Hero) -> tuple[RoleFinding, ...]:
        return tuple(RoleFinding(role, why) for role, rule in _RULES if (why := rule(self, hero)))

    def rank(self, hero: Hero, stat: str) -> float | None:
        """The share of heroes with a lower base value, or None if it is unknown."""
        value, all_values = _stat(hero, stat), self._sorted[stat]
        if value is None or len(all_values) < 3:
            return None  # nothing to compare with
        return bisect_left(all_values, value) / (len(all_values) - 1)

    def at_least(self, hero: Hero, stat: str, share: float) -> bool:
        rank = self.rank(hero, stat)
        return rank is not None and rank >= share

    def skills(self, hero: Hero) -> Iterable[tuple[Skill, str, frozenset[str]]]:
        """Every skill but the basic one, with its text and the names of its effects."""
        for skill in hero.skills or ():
            if skill.slot > 1 and skill.description:
                names = frozenset(self._effects.get(effect, "") for effect in skill.effects or ())
                yield skill, skill.description.casefold(), names


def _stat(hero: Hero, name: str) -> float | None:
    return next((value for key, value in hero.stats or ()
                 if key.removeprefix("Sample ") == name), None)


def _done_here(text: str, stem: str) -> bool:
    """Whether the skill does it, rather than only speaking of it."""
    return any(stem in part and not re.search(_NOT_DONE_HERE + stem, part)
               for part in text.split("."))


def _opener(reader: RoleReader, hero: Hero) -> str:
    if not reader.at_least(hero, "Speed", HIGH):
        return ""
    fast = f"Base Speed {_stat(hero, 'Speed'):.0f} is in the top third"
    for skill, text, names in reader.skills(hero):
        if skill.passive:
            continue
        if _PUSH in names and _ALL_ALLIES.search(text):
            return f"{fast}, and skill {skill.slot} gives all allies Combat Readiness."
        if names & _DRAINS and _ENEMIES.search(text):
            what = ("lowers Combat Readiness of" if "decrease combat readiness" in names
                    else "strips buffs from")
            return f"{fast}, and skill {skill.slot} {what} all enemies."
    return ""


def _damage_dealer(reader: RoleReader, hero: Hero) -> str:
    if not reader.at_least(hero, "Attack", HIGH):
        return ""
    for skill, text, _ in reader.skills(hero):
        if not skill.passive and _ATTACKS.search(text) and not _STURDY_DAMAGE.search(text):
            return (f"Base Attack {_stat(hero, 'Attack'):.0f} is in the top third, and "
                    f"skill {skill.slot} attacks.")
    return ""


def _bruiser(reader: RoleReader, hero: Hero) -> str:
    if not reader.at_least(hero, "Health", MIDDLE):
        return ""
    sturdy = f"Base Health {_stat(hero, 'Health'):.0f} is in the upper half"
    for skill, text, names in reader.skills(hero):
        if _STURDY_DAMAGE.search(text):
            return f"{sturdy}, and damage of skill {skill.slot} grows with Health or Defense."
        if "counterattack" in names and _done_here(text, "counterattack"):
            return f"{sturdy}, and skill {skill.slot} strikes back when attacked."
    return ""


def _tank(reader: RoleReader, hero: Hero) -> str:
    if reader.at_least(hero, "Health", HIGH) and reader.at_least(hero, "Defense", MIDDLE):
        return (f"Base Health {_stat(hero, 'Health'):.0f} is in the top third and Defense "
                f"{_stat(hero, 'Defense'):.0f} in the upper half.")
    return ""


def _support(reader: RoleReader, hero: Hero) -> str:
    for skill, text, names in reader.skills(hero):
        if names & _HELPS and _ALLIES.search(text):
            return f"Skill {skill.slot} brings allies {_listed(names & _HELPS)}."
    return ""


def _debuffer(reader: RoleReader, hero: Hero) -> str:
    placed: dict[str, int] = {}
    for skill, text, names in reader.skills(hero):
        weakening = {name for name in names & _WEAKENS if "enem" in text or "target" in text}
        if weakening and _ENEMIES.search(text):
            return f"Skill {skill.slot} puts {_listed(weakening)} on all enemies."
        placed |= {name: skill.slot for name in weakening}
    if len(placed) > 1:
        return f"Its skills weaken enemies in several ways: {_listed(placed)}."
    return ""


def _crowd_control(reader: RoleReader, hero: Hero) -> str:
    for skill, text, names in reader.skills(hero):
        found = [name for name in sorted(names & _STOPS.keys()) if _done_here(text, _STOPS[name])]
        if found and ("enem" in text or "target" in text):
            return f"Skill {skill.slot} stops enemies from acting freely: {_listed(found)}."
        if "decrease combat readiness" in names and _ENEMIES.search(text):
            return f"Skill {skill.slot} pushes all enemies back in the turn order."
    return ""


def _listed(names: Iterable[str]) -> str:
    return ", ".join(sorted(names))


_RULES: tuple[tuple[Role, Callable[[RoleReader, Hero], str]], ...] = (
    (Role.OPENER, _opener), (Role.DAMAGE_DEALER, _damage_dealer), (Role.BRUISER, _bruiser),
    (Role.TANK, _tank), (Role.SUPPORT, _support), (Role.DEBUFFER, _debuffer),
    (Role.CROWD_CONTROL, _crowd_control))


def reviewed_roles(entry: Entry, hero_id: str) -> tuple[Role, ...]:
    """The roles a reviewed entry gives a hero. A hero it leaves out is unknown to it."""
    said = dict(entry.roles).get(hero_id, ())
    words = (said,) if isinstance(said, str) else said
    return tuple(role for role in Role if role.value in words)
