"""What a hero can do in a team, read from facts the app has, never from memory.

The owner fixed the seven roles; a hero may have several. Each rule below is about skill
texts or base stats, and each finding says which of them it rests on. A
role is missed rather than invented: basic attacks do not count, since their side effects
have small chances, and a hero no rule fits has no known role.
"""

import re
import time
from bisect import bisect_left
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from draftiqe7.knowledge.entries import Entry, Role
from draftiqe7.models.hero import Hero, HeroCatalog, Skill

HIGH, MIDDLE = 2 / 3, 1 / 2  # places among all heroes of the installed data


@dataclass(frozen=True)
class RoleFinding:
    role: Role
    why: str
    heals: bool = False  # of help for allies: whether it gives Health back, with any skill


# What the texts say. Each pattern is looked for in one part of a sentence, so that the
# effect and the heroes it reaches belong together.
_ALL_ENEMIES = re.compile(r"\ball (?:the )?(?:other )?enemies\b")
_ENEMY = re.compile(r"\benem(?:y|ies)\b|\bthe target\b")
_ALLY = re.compile(r"\ball(?:y|ies)\b(?!['’]s)")
_ALL_ALLIES = re.compile(r"\ball (?:the )?(?:other )?allies\b")
_ON_ITSELF = re.compile(  # done to the caster: no strip or stun of an enemy
    r"\b(?:dispell?ing|inflicting) [^,.]*?\b(?:from|on) the caster(?:,? and inflicting [^,.]*)?")
_CONDITION = re.compile(  # when something happens, not what the skill does
    r"^(?:(?:when|whenever|if|upon|while|during|once|for (?:every|each)|at the (?:start|end) of)\b"
    r"|after (?:being|using|attacking|receiving|suffering|every|an?|the)\b|after \w+(?<!ing)\b)"
    r"[^,]*,\s*")
_NOT_DONE = re.compile(
    r"\b(?:immune to|immunity to (?:stun|sleep|fear|provoke|silence)|unaffected|"
    r"cannot(?! buff\b)|"  # "cannot buff" is the name of a debuff
    r"not (?:applied|activated))\b")

_STOPS = {"stun": r"stuns?\b|stunning", "sleep": r"\bsleep", "silence": r"silenc",
          "provoke": r"provok", "fear": r"\bfear", "detain": r"\bdetain",
          "immobilize": r"immobiliz", "freeze": r"\bfreez|\bfrozen",
          "longer cooldowns": r"increas\w* (?:\w+ )?cooldowns?"}
_WEAKENS = {
    "less Defense": r"decreas\w* defense", "less Attack": r"decreas\w* attack",
    "less Speed": r"decreas\w* speed", "less Hit Chance": r"decreas\w* hit chance",
    "bleed": r"\bbleed", "burn": r"\bburn", "poison": r"\bpoison\w*(?! mist)", "bomb": r"\bbomb",
    "venom": r"\bvenom", "no healing": r"unhealable|unable to be healed",
    "no buffs": r"unable to be buffed|cannot (?:be )?buff", "restrict": r"\brestrict",
    "seal": r"\bseal", "bind": r"\bbind", "curse": r"\bcurse", "beguile": r"beguil",
    "collapse": r"\bcollapse",
    "rupture": r"\brupture", "barrier inversion": r"barrier inversion",
    "target": r"inflict\w* target\b"}
_HEALING = r"recover\w* (?:[\w'’%]+ ){0,4}health|\bheal(?:s|ed|ing)?\b"  # and not "Health"
_HELPS = {
    "cleanse": r"dispel\w* (?:\w+ )?debuffs?", "healing": _HEALING,
    "barrier": r"\bbarrier\b(?! inversion)", "immunity": r"\bimmunity\b",
    "invincibility": r"invincib", "immortality": r"immortality", "revival": r"\breviv",
    "protection from skills": r"nullifier", "Defense": r"increas\w* defense",
    "less damage": r"damage (?:reduction|limit)|decreas\w* [^,]*damage[^,]* received"}
_STRIP = re.compile(r"dispel\w* (?:\w+ )?buffs?\b")
_LOWER = re.compile(r"decreas\w* (?:their )?combat readiness(?! increase)")
_PUSH = re.compile(r"(?:increas\w* (?:their )?|\band )combat readiness")
_STURDY_DAMAGE = re.compile(
    r"\bdamage\b[^.]*proportional to the caster['’]s (?:max health|defense|lost health)")
_ATTACKS = re.compile(r"\battack(?:s|ing)\b")
_HARD = re.compile(  # signs of a hero built to kill, for those with less Attack of their own
    r"penetrat\w* (?:[\w'’]+ ){0,4}defense|ignor\w* damage (?:sharing|reduction)|"
    r"as an extra attack|increases attack by \d+%|attack increases by \d+%")
_COUNTERS = re.compile(r"counterattack(?:s|ing)?\b(?! dealt)")


@dataclass(frozen=True)
class _Text:
    """One skill, taken apart. Conditions are left out: they say when, not what."""

    slot: int
    passive: bool
    whole: str
    sentences: tuple[str, ...]

    @property
    def parts(self) -> Iterable[str]:
        for sentence in self.sentences:
            yield from re.split(r",|\bbefore\b", sentence)


def _taken_apart(skill: Skill) -> _Text:
    text = skill.description.casefold()
    sentences = []
    for sentence in re.split(r"[.:!]+(?:\s|$)", text):
        sentence = sentence.strip()
        while (rest := _CONDITION.sub("", sentence, count=1)) != sentence:
            sentence = rest
        sentences.append(_ON_ITSELF.sub("", sentence))
    return _Text(skill.slot, bool(skill.passive), text, tuple(filter(None, sentences)))


class RoleReader:
    """Reads the roles of the heroes of one catalogue, each once, when it is first asked for."""

    def __init__(self, catalog: HeroCatalog) -> None:
        self._sorted = {stat: sorted(value for hero in catalog.heroes
                                     if (value := _stat(hero, stat)) is not None)
                        for stat in ("Attack", "Health", "Defense", "Speed")}
        self.heroes = {hero.id: hero for hero in catalog.heroes}
        self._found: dict[str, tuple[RoleFinding, ...]] = {}
        self._ahead = iter(tuple(self.heroes))

    def of(self, hero_id: str) -> tuple[RoleFinding, ...]:
        """Empty means unknown, also for a hero the data does not have."""
        if hero_id not in self._found:
            hero = self.heroes.get(hero_id)
            self._found[hero_id] = self._read(hero) if hero else ()
        return self._found[hero_id]

    def read_ahead(self, seconds: float) -> bool:
        """Read some of the others in a quiet moment. False once all are read."""
        until = time.perf_counter() + seconds
        for hero_id in self._ahead:
            self.of(hero_id)
            if time.perf_counter() >= until:
                return True
        return False

    def _read(self, hero: Hero) -> tuple[RoleFinding, ...]:
        return tuple(RoleFinding(role, why, role is Role.SUPPORT and _heals(hero))
                     for role, rule in _RULES if (why := rule(self, hero)))

    def rank(self, hero: Hero, stat: str) -> float | None:
        """The share of heroes with a lower base value, or None if it is unknown."""
        value, all_values = _stat(hero, stat), self._sorted[stat]
        if value is None or len(all_values) < 3:
            return None  # nothing to compare with
        return bisect_left(all_values, value) / (len(all_values) - 1)

    def at_least(self, hero: Hero, stat: str, share: float) -> bool:
        rank = self.rank(hero, stat)
        return rank is not None and rank >= share

    @staticmethod
    def skills(hero: Hero) -> tuple[_Text, ...]:
        """Every skill but the basic one."""
        return tuple(_taken_apart(skill) for skill in hero.skills or ()
                     if skill.slot > 1 and skill.description)


def _stat(hero: Hero, name: str) -> float | None:
    return next((value for key, value in hero.stats or ()
                 if key.removeprefix("Sample ") == name), None)


def _named(patterns: dict[str, str], part: str) -> list[str]:
    return [name for name, pattern in patterns.items() if re.search(pattern, part)]


def opening_move(hero: Hero) -> tuple[int, str] | None:
    """The first skill that moves a whole team in the turn order or strips it, and how."""
    for skill in RoleReader.skills(hero):
        for sentence in () if skill.passive else skill.sentences:
            if _ALL_ALLIES.search(sentence) and _PUSH.search(sentence):
                return skill.slot, "gives all allies Combat Readiness"
            if _ALL_ENEMIES.search(sentence) and _LOWER.search(sentence):
                return skill.slot, "lowers Combat Readiness of all enemies"
            if _ALL_ENEMIES.search(sentence) and _STRIP.search(sentence):
                return skill.slot, "strips buffs from all enemies"
    return None


def _opener(reader: RoleReader, hero: Hero) -> str:
    if not reader.at_least(hero, "Speed", HIGH) or not (move := opening_move(hero)):
        return ""
    return (f"Base Speed {_stat(hero, 'Speed'):.0f} is in the top third, and skill {move[0]} "
            f"{move[1]}.")


def _damage_dealer(reader: RoleReader, hero: Hero) -> str:
    skills = reader.skills(hero)
    attacks = [skill for skill in skills
               if _ATTACKS.search(skill.whole) and not _STURDY_DAMAGE.search(skill.whole)
               and not skill.passive]
    if not attacks:
        return ""
    attack = f"Base Attack {_stat(hero, 'Attack') or 0:.0f} is in the"
    if reader.at_least(hero, "Attack", HIGH):
        return f"{attack} top third, and skill {attacks[0].slot} attacks."
    hard = [skill for skill in skills if _HARD.search(skill.whole)]
    if hard and reader.at_least(hero, "Attack", 1 - HIGH):
        return (f"{attack} upper two thirds, skill {attacks[0].slot} attacks, and skill "
                f"{hard[0].slot} adds an extra attack, more Attack, or gets past protection.")
    return ""


def _bruiser(reader: RoleReader, hero: Hero) -> str:
    if not reader.at_least(hero, "Health", MIDDLE):
        return ""
    sturdy = f"Base Health {_stat(hero, 'Health'):.0f} is in the upper half"
    basic = any(skill.slot == 1 and _STURDY_DAMAGE.search((skill.description or "").casefold())
                for skill in hero.skills or ())
    for skill in reader.skills(hero):
        if _STURDY_DAMAGE.search(skill.whole):
            return f"{sturdy}, and damage of skill {skill.slot} grows with Health or Defense."
        if any(_COUNTERS.search(sentence) and not re.search(
                r"cannot|activated by|triggered by", sentence)
               for sentence in re.split(r"\.", skill.whole)):
            return f"{sturdy}, and skill {skill.slot} counterattacks."
        if basic and any(_PUSH.search(part) and not _ALLY.search(part) for part in skill.parts):
            return (f"{sturdy}, basic damage grows with Health or Defense, and skill {skill.slot} "
                    "gives it Combat Readiness.")
    return ""


def _tank(reader: RoleReader, hero: Hero) -> str:
    if reader.at_least(hero, "Health", HIGH) and reader.at_least(hero, "Defense", MIDDLE):
        return (f"Base Health {_stat(hero, 'Health'):.0f} is in the top third and Defense "
                f"{_stat(hero, 'Defense'):.0f} in the upper half.")
    return ""


def _support(reader: RoleReader, hero: Hero) -> str:
    heals = _heals(hero)  # who only heals itself does not help others with it
    for skill in reader.skills(hero):
        found = [name for part in skill.parts if _ALLY.search(part)
                 and not _NOT_DONE.search(part) for name in _named(_HELPS, part)
                 if heals or name != "healing"]
        if found:
            return f"Skill {skill.slot} brings allies {_listed(set(found))}."
    # The one use of the basic skill: what always reaches the whole team is no side effect.
    for skill in hero.skills or ():
        text = _taken_apart(skill) if skill.slot == 1 and skill.description else None
        found = [name for part in (text.parts if text else ()) if _ALL_ALLIES.search(part)
                 and "chance" not in part for name in _named(_HELPS, part)
                 if heals or name != "healing"]
        if found:
            return f"Its basic skill brings all allies {_listed(set(found))}."
    return ""


def _heals(hero: Hero) -> bool:
    """Whether any skill, the basic one too, gives Health back to an ally."""
    for skill in hero.skills or ():
        for sentence in re.split(r"[.:]", (skill.description or "").casefold()):
            for part in re.split(r",|\bbefore\b|\band (?=dispel|grant|increas)", sentence):
                part = re.sub(r"\bproportional to .*", "", part)  # how much, not whom
                if re.search(_HEALING, part) and not _NOT_DONE.search(part) and (
                        _ALLY.search(part) or _ALLY.search(sentence) and "caster" not in part):
                    return True
    return False


def shields_allies(hero: Hero) -> bool:
    """Whether a skill gives a barrier to an ally or the whole team."""
    return any(_ALLY.search(part) and not _NOT_DONE.search(part)
               and re.search(_HELPS["barrier"], part)
               and not re.search(r"\bbarrier[^.]* to the caster\b(?! and)", part)
               for skill in RoleReader.skills(hero) for part in skill.parts)


def _debuffer(reader: RoleReader, hero: Hero) -> str:
    placed: set[str] = set()
    for skill in reader.skills(hero):
        for sentence in skill.sentences:
            if _NOT_DONE.search(sentence) or not _ENEMY.search(sentence):
                continue
            weakening = _named(_WEAKENS, sentence)
            if weakening and _ALL_ENEMIES.search(sentence):
                return f"Skill {skill.slot} puts {_listed(weakening)} on all enemies."
            placed.update(weakening)
    if len(placed) > 1:
        return f"Its skills weaken enemies in several ways: {_listed(placed)}."
    return ""


def _crowd_control(reader: RoleReader, hero: Hero) -> str:
    for skill in reader.skills(hero):
        for sentence in skill.sentences:
            if _NOT_DONE.search(sentence) or not _ENEMY.search(sentence):
                continue
            if found := _named(_STOPS, sentence):
                return f"Skill {skill.slot} stops enemies from acting freely: {_listed(found)}."
            if _ALL_ENEMIES.search(sentence) and _LOWER.search(sentence):
                return f"Skill {skill.slot} lowers Combat Readiness of all enemies."
    return ""


def _listed(names: Iterable[str]) -> str:
    return ", ".join(sorted(names))


_RULES: tuple[tuple[Role, Callable[[RoleReader, Hero], str]], ...] = (
    (Role.OPENER, _opener), (Role.DAMAGE, _damage_dealer), (Role.BRUISER, _bruiser),
    (Role.TANK, _tank), (Role.SUPPORT, _support), (Role.DEBUFFER, _debuffer),
    (Role.CONTROL, _crowd_control))


def reviewed_roles(entry: Entry, hero_id: str) -> tuple[Role, ...]:
    """The roles a reviewed entry gives a hero. A hero it leaves out is unknown to it."""
    return dict(entry.roles).get(hero_id, ())
