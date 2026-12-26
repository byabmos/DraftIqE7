"""What a hero can do in a team, read from facts the app has, never from memory.

The owner fixed the seven roles; a hero may have several. Each rule below is about the facts of
its skills (`draftiqe7.skills`) or base stats, and each finding says which of them it rests on. A
role is missed rather than invented: basic attacks do not count, since their side effects
have small chances, and a hero no rule fits has no known role.
"""

import time
from bisect import bisect_left
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from draftiqe7.knowledge.entries import Entry, Role
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.skills.model import Fact, What, When, Who
from draftiqe7.skills.reader import facts, reading

HIGH, MIDDLE = 2 / 3, 1 / 2  # places among all heroes of the installed data


@dataclass(frozen=True)
class RoleFinding:
    role: Role
    why: str
    heals: bool = False  # of help for allies: whether it gives Health back, with any skill


# Effects by what they do to whoever has them.
_STOPS = {"Stun": "stun", "Sleep": "sleep", "Silence": "silence", "Provoke": "provoke",
          "Redirected Provoke": "provoke", "Fear": "fear", "Detain": "detain",
          "Immobilize": "immobilize", "Freeze": "freeze"}
_WEAKENS = {
    "Decreased Defense": "less Defense", "Decreased Attack": "less Attack",
    "Decreased Speed": "less Speed", "Decreased Hit Chance": "less Hit Chance",
    "Bleed": "bleed", "Burn": "burn", "Poison": "poison", "Bomb": "bomb", "Venom": "venom",
    "Unhealable": "no healing", "Cannot Buff": "no buffs", "Restrict": "restrict",
    "Seal": "seal", "Bind": "bind", "Curse": "curse", "Beguile": "beguile",
    "Collapse": "collapse", "Rupture": "rupture", "Barrier Inversion": "barrier inversion",
    "Target": "target"}
_HELPS = {
    What.CLEANSE: "cleanse", What.HEAL: "healing", What.BARRIER: "barrier",
    What.REVIVE: "revival", What.LESS_DAMAGE: "less damage", What.DAMAGE_SHARE: "less damage"}
_HELPFUL = {
    "Continuous Healing": "healing", "Immunity": "immunity", "Invincibility": "invincibility",
    "Immortality": "immortality", "Revive": "revival", "Skill Nullifier":
    "protection from skills", "Skill Effect Nullifier": "protection from skills",
    "Increased Defense": "Defense", "Damage Limit": "less damage"}
_STURDY = ("caster's max health", "caster's defense", "caster's lost health")
_ALL_OF_MINE = (Who.ALLIES, Who.OTHER_ALLIES)


def _helps(fact: Fact) -> str:
    """How a fact helps somebody else of its team, or nothing."""
    if not fact.who.friendly or fact.who is Who.SELF:
        return ""
    return _HELPFUL.get(fact.thing, "") if fact.what is What.BUFF else _HELPS.get(fact.what, "")


class RoleReader:
    """Reads the roles of the heroes of one catalogue, each once, when it is first asked for."""

    def __init__(self, catalog: HeroCatalog) -> None:
        self._sorted = {stat: sorted(value for hero in catalog.heroes
                                     if (value := _stat(hero, stat)) is not None)
                        for stat in ("Attack", "Health", "Defense", "Speed")}
        self.heroes = {hero.id: hero for hero in catalog.heroes}
        self.effects = catalog.effects or ()  # what the data says a named buff does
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


def _skills(hero: Hero) -> dict[int, list[Fact]]:
    """What every skill but the basic one does."""
    found: dict[int, list[Fact]] = {}
    for fact in facts(hero):
        if fact.slot > 1:
            found.setdefault(fact.slot, []).append(fact)
    return dict(sorted(found.items()))


def _passive(hero: Hero, slot: int) -> bool:
    return any(skill.slot == slot and bool(skill.passive) for skill in hero.skills or ())


def _stat(hero: Hero, name: str) -> float | None:
    return next((value for key, value in hero.stats or ()
                 if key.removeprefix("Sample ") == name), None)


def opening_move(hero: Hero) -> tuple[int, str] | None:
    """The first skill that moves a whole team in the turn order or strips it, and how."""
    for slot, does in _skills(hero).items():
        for fact in () if _passive(hero, slot) else does:
            if fact.when is not When.USE:
                continue
            if fact.what is What.PUSH and fact.who in _ALL_OF_MINE:
                return slot, "gives all allies Combat Readiness"
            if fact.what is What.PUSH_BACK and fact.who is Who.ENEMIES:
                return slot, "lowers Combat Readiness of all enemies"
            if fact.what is What.STRIP and fact.who is Who.ENEMIES:
                return slot, "strips buffs from all enemies"
    return None


def _opener(reader: RoleReader, hero: Hero) -> str:
    if not reader.at_least(hero, "Speed", HIGH) or not (move := opening_move(hero)):
        return ""
    return (f"Base Speed {_stat(hero, 'Speed'):.0f} is in the top third, and skill {move[0]} "
            f"{move[1]}.")


def _grows_with_body(does: list[Fact]) -> bool:
    return any((fact.what is What.GROWS and "damage" in fact.thing
                or fact.what is What.EXTRA_DAMAGE)
               and any(body in fact.grows for body in _STURDY) for fact in does)


def _kills(fact: Fact) -> bool:
    """A sign of a hero built to kill, for those with less Attack of their own."""
    return fact.what in (What.PENETRATES, What.EXTRA_ATTACK) or (
        fact.what is What.IGNORES and fact.thing in ("damage sharing", "damage reduction")) or (
        fact.what is What.STAT_UP and fact.thing == "Attack" and fact.who is Who.SELF
        and bool(fact.amount)) or (
        fact.what is What.ACTIVATE and "as an extra attack" in fact.quote)


def _damage_dealer(reader: RoleReader, hero: Hero) -> str:
    skills = _skills(hero)
    attacks = [slot for slot, does in skills.items()
               if any(fact.what is What.ATTACK for fact in does) and not _grows_with_body(does)
               and not _passive(hero, slot)]
    if not attacks:
        return ""
    attack = f"Base Attack {_stat(hero, 'Attack') or 0:.0f} is in the"
    if reader.at_least(hero, "Attack", HIGH):
        return f"{attack} top third, and skill {attacks[0]} attacks."
    hard = [slot for slot, does in skills.items() if any(map(_kills, does))]
    if hard and reader.at_least(hero, "Attack", 1 - HIGH):
        return (f"{attack} upper two thirds, skill {attacks[0]} attacks, and skill "
                f"{hard[0]} adds an extra attack, more Attack, or gets past protection.")
    return ""


def _bruiser(reader: RoleReader, hero: Hero) -> str:
    if not reader.at_least(hero, "Health", MIDDLE):
        return ""
    sturdy = f"Base Health {_stat(hero, 'Health'):.0f} is in the upper half"
    basic = _grows_with_body([fact for fact in facts(hero) if fact.slot == 1])
    waits = {unread.slot for unread in reading(hero).unread  # what it does then is not known
             if unread.quote.casefold().startswith("when counterattacking")}
    skills = {slot: _skills(hero).get(slot, []) for slot in sorted({*_skills(hero), *waits})}
    for slot, does in skills.items():
        if _grows_with_body(does):
            return f"{sturdy}, and damage of skill {slot} grows with Health or Defense."
        if slot in waits or any(fact.what is What.COUNTERATTACK or fact.when is When.COUNTERS or (
                fact.what is What.BUFF and fact.thing == "Counterattack") for fact in does):
            return f"{sturdy}, and skill {slot} counterattacks."
        if basic and any(fact.what is What.PUSH and fact.who is Who.SELF for fact in does):
            return (f"{sturdy}, basic damage grows with Health or Defense, and skill {slot} "
                    "gives it Combat Readiness.")
    return ""


def _tank(reader: RoleReader, hero: Hero) -> str:
    if reader.at_least(hero, "Health", HIGH) and reader.at_least(hero, "Defense", MIDDLE):
        return (f"Base Health {_stat(hero, 'Health'):.0f} is in the top third and Defense "
                f"{_stat(hero, 'Defense'):.0f} in the upper half.")
    return ""


def _support(reader: RoleReader, hero: Hero) -> str:
    for slot, does in _skills(hero).items():
        if found := {name for fact in does if (name := _helps(fact))}:
            return f"Skill {slot} brings allies {_listed(found)}."
    # The one use of the basic skill: what always reaches the whole team is no side effect.
    found = {name for fact in facts(hero) if fact.slot == 1 and fact.who in _ALL_OF_MINE
             and fact.chance is None and (name := _helps(fact))}
    return f"Its basic skill brings all allies {_listed(found)}." if found else ""


def _heals(hero: Hero) -> bool:
    """Whether any skill, the basic one too, gives Health back to an ally."""
    return any(_helps(fact) == "healing" for fact in facts(hero))


def shields_allies(hero: Hero) -> bool:
    """Whether a skill gives a barrier to an ally or the whole team."""
    return any(_helps(fact) == "barrier" for fact in facts(hero) if fact.slot > 1)


def _debuffer(reader: RoleReader, hero: Hero) -> str:
    placed: set[str] = set()
    for slot, does in _skills(hero).items():
        weakening = [(fact, name) for fact in does if fact.who.hostile and (name := (
            _WEAKENS.get(fact.thing, "") if fact.what is What.DEBUFF else
            _WEAKENS.get(f"Decreased {fact.thing}", "") if fact.what is What.STAT_DOWN else ""))]
        if everybody := {name for fact, name in weakening if fact.who is Who.ENEMIES
                         or fact.whom.startswith("all enemies")}:
            return f"Skill {slot} puts {_listed(everybody)} on all enemies."
        placed.update(name for _, name in weakening)
    if len(placed) > 1:
        return f"Its skills weaken enemies in several ways: {_listed(placed)}."
    return ""


def _crowd_control(reader: RoleReader, hero: Hero) -> str:
    for slot, does in _skills(hero).items():
        if found := {name for fact in does if fact.who.hostile and (
                name := _STOPS.get(fact.thing, "") if fact.what is What.DEBUFF else
                "longer cooldowns" if fact.what is What.COOLDOWN_UP else "")}:
            return f"Skill {slot} stops enemies from acting freely: {_listed(found)}."
        if any(fact.what is What.PUSH_BACK and fact.who is Who.ENEMIES for fact in does):
            return f"Skill {slot} lowers Combat Readiness of all enemies."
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
