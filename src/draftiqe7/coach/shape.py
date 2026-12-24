"""What a team has and lacks, by the roles of its heroes.

These are general drafting ideas, like the explanations of the playstyles, not facts about
the game and not counters. So they never support a suggestion alone; they only decide
between heroes for whom there is evidence.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from draftiqe7.coach.evidence import Library, Observations, listed
from draftiqe7.coach.roles import Role, RoleFinding, RoleReader, reviewed_roles
from draftiqe7.roster import Playstyle


@dataclass(frozen=True)
class Need:
    name: str
    roles: tuple[Role, ...]  # any one of them meets it


NEEDS = (
    Need("damage", (Role.DAMAGE_DEALER, Role.BRUISER)),
    Need("a front line", (Role.TANK, Role.BRUISER)),
    Need("help for allies", (Role.SUPPORT,)),
)
# What each playstyle asks for. "Standard" covers gaps and "Flexible" keeps options open,
# which is counted in picks.py.
WANTED: dict[Playstyle, tuple[Role, ...]] = {
    Playstyle.TANK_TURN_TWO: (Role.TANK, Role.SUPPORT),
    Playstyle.AGGRESSIVE_TEMPO: (Role.OPENER, Role.DAMAGE_DEALER),
    Playstyle.CONTROL: (Role.CROWD_CONTROL, Role.DEBUFFER),
    Playstyle.COUNTERATTACK_BRUISER: (Role.BRUISER,),
}
STYLE_NAMES = {
    Playstyle.STANDARD: "Standard", Playstyle.TANK_TURN_TWO: "Tank / turn two",
    Playstyle.AGGRESSIVE_TEMPO: "Aggressive / tempo", Playstyle.CONTROL: "Control",
    Playstyle.COUNTERATTACK_BRUISER: "Counterattack / bruiser", Playstyle.FLEXIBLE: "Flexible",
}
VERSATILE = 3  # roles a hero needs to count as keeping options open
TEAM = 5
SEEN = 20  # how many of the most picked heroes the roster is held against


class Roles:
    """The roles of every hero, from the hero data and from reviewed entries."""

    def __init__(self, reader: RoleReader, library: Library) -> None:
        self._reader, self._library = reader, library
        self._known: dict[str, tuple[RoleFinding, ...]] = {}

    def of(self, hero: str) -> tuple[RoleFinding, ...]:
        if hero not in self._known:
            found = {finding.role: finding for finding in self._reader.of(hero)}
            for item in self._library.does.get(hero, ()):
                for role in reviewed_roles(item.entry, hero):
                    found.setdefault(role, RoleFinding(
                        role, f"A reviewed entry says so: {item.entry.claim}"))
            self._known[hero] = tuple(found[role] for role in Role if role in found)
        return self._known[hero]

    def set(self, hero: str) -> frozenset[Role]:
        return frozenset(finding.role for finding in self.of(hero))


def missing(team: Iterable[str], roles: Roles) -> tuple[Need, ...]:
    """What nobody in the team is known to bring."""
    has = frozenset().union(*(roles.set(hero) for hero in team))
    return tuple(need for need in NEEDS if not has & set(need.roles))


def weaknesses(eligible: Iterable[str], roles: Roles, library: Library, seen: Observations,
               popular: Iterable[str], names: Mapping[str, str]) -> tuple[str, ...]:
    """What the player's ready heroes lack, whatever the draft."""
    pool = set(eligible)
    if not pool:
        return ("No hero is marked Ready yet, so nothing can be suggested.",)
    found = []
    if len(pool) < TEAM:
        found.append(f"Only {len(pool)} of your heroes can be drafted. A team needs {TEAM}, and "
                     "bans and the opponent's picks can take some of them.")
    unknown = [hero for hero in pool if not roles.of(hero)]
    for need in NEEDS:
        have = sorted((hero for hero in pool if roles.set(hero) & set(need.roles)),
                      key=lambda hero: names.get(hero, hero))
        if not have:
            found.append(f"None of your ready heroes is known to bring {need.name} "
                         f"({' or '.join(need.roles)}).")
        elif len(have) == 1 and len(pool) >= TEAM:
            found.append(f"Only {names.get(have[0], have[0])} brings {need.name}. If that hero is "
                         "banned or picked, nobody does.")
    open_threats = [
        hero for hero in popular if library.against.get(hero)
        and not any(pool.issuperset(item.entry.heroes) for item in library.against[hero])]
    if open_threats:
        found.append(
            f"{seen.players} pick {listed(names.get(h, h) for h in open_threats[:4])} often. There "
            "are reviewed answers, but none with your ready heroes.")
    if unknown:
        found.append(f"The role of {len(unknown)} of your {len(pool)} ready heroes is unknown, so "
                     "they count for none of this.")
    return tuple(found)
