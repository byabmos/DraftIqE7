"""What a team has and lacks, by the roles of its heroes.

These are general drafting ideas, like the explanations of the playstyles, not facts about
the game and not counters. So they never support a suggestion alone; they only decide
between heroes for whom there is evidence.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from draftiqe7.coach.evidence import Library, Observations, listed
from draftiqe7.coach.field import Field, known_meanings
from draftiqe7.coach.interplay import Interplay
from draftiqe7.coach.roles import Role, RoleFinding, RoleReader, reviewed_roles
from draftiqe7.models.hero import Hero
from draftiqe7.roster import Playstyle


@dataclass(frozen=True)
class Need:
    name: str
    roles: tuple[Role, ...]  # any one of them meets it
    plain: str  # as it is said in a match


NEEDS = (
    Need("damage", (Role.DAMAGE, Role.BRUISER), "damage"),
    Need("a front line", (Role.TANK, Role.BRUISER), "somebody sturdy in front"),
    Need("help for allies", (Role.SUPPORT,), "a healer or protector"),
)
# What each playstyle asks for. "Standard" and "Flexible" are in `fitting`.
WANTED: dict[Playstyle, tuple[Role, ...]] = {
    Playstyle.TANK_TURN_TWO: (Role.TANK, Role.SUPPORT),
    Playstyle.AGGRESSIVE_TEMPO: (Role.OPENER, Role.DAMAGE),
    Playstyle.CONTROL: (Role.CONTROL, Role.DEBUFFER),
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
        self.interplay = Interplay(reader.heroes, self.set)
        self._meanings, self._read = known_meanings(getattr(reader, "effects", ())), {}

    def of(self, hero: str) -> tuple[RoleFinding, ...]:
        if hero not in self._known:
            found = {finding.role: finding for finding in self._reader.of(hero)}
            for item in self._library.does.get(hero, ()):
                for role in reviewed_roles(item.entry, hero):
                    found.setdefault(role, RoleFinding(
                        role, f"A reviewed entry says so: {item.entry.claim}"))
            self._known[hero] = tuple(found[role] for role in Role if role in found)
        return self._known[hero]

    def short(self, hero: str, name: Callable[[str], str]) -> dict:
        """What the shorter praise of a card may name: any hero, or the job of this one."""
        return {"names": tuple(map(name, self._reader.heroes)),
                "job": self.of(hero)[0].role if self.of(hero) else ""}

    @property
    def reader(self) -> RoleReader:
        return self._reader

    def hero(self, hero: str) -> Hero | None:
        """Its facts, or None if the hero data does not have it."""
        return self._reader.heroes.get(hero)

    def field(self, mine: Iterable[str], theirs: Iterable[str] = ()) -> Field:
        """The state of the fight between these; whoever the data does not have is left out."""
        def known(heroes: Iterable[str]) -> tuple[Hero, ...]:
            return tuple(hero for one in heroes if (hero := self.hero(one)))

        ours, others = known(mine), known(theirs)
        return Field(ours, others, self._meanings, frozenset(
            hero.id for hero in (*ours, *others) if Role.OPENER in self.set(hero.id)), self._read)

    def set(self, hero: str) -> frozenset[Role]:
        return frozenset(finding.role for finding in self.of(hero))


def fitting(style: Playstyle, has: frozenset[Role], gaps: tuple[Need, ...]
            ) -> str:
    """Why a hero with these roles fits the style, or nothing. `gaps`: what its team lacks."""
    if style is Playstyle.STANDARD:  # balanced: what is missing, and at first two things at once
        met = [need.name for need in gaps if has & set(need.roles)]
        enough = 2 if len(gaps) == len(NEEDS) else 1
        return (f"Standard asks for a balanced team: it brings {listed(met)}."
                if len(met) >= enough else "")
    if style is Playstyle.FLEXIBLE:
        return (f"Flexible asks for heroes with several roles; it has {len(has)}."
                if len(has) >= VERSATILE else "")
    wanted = [role for role in WANTED[style] if role in has]
    return f"{STYLE_NAMES[style]} asks for this role: {listed(wanted)}." if wanted else ""


def fitting_plainly(style: Playstyle, has: frozenset[Role], gaps: tuple[Need, ...]) -> str:
    """The same for a card. "Fits your playstyle" says nothing to somebody who plays balanced."""
    if style is Playstyle.STANDARD:
        return f"Brings {listed([need.name for need in gaps if has & set(need.roles)])}"
    return "Fits your playstyle"


def broken_plainly(style: Playstyle, who: str) -> str:
    """What a hero does who beats those a style rests on. `who`: as `style_groups` calls them."""
    if style in WANTED:
        return f"Breaks your {STYLE_NAMES[style]} style"
    return f"Strong against your heroes {who}"


def style_groups(styles: Iterable[Playstyle], pool: Iterable[str], roles: Roles
                 ) -> tuple[tuple[Playstyle, str, frozenset[str]], ...]:
    """The ready heroes a chosen style rests on. A balanced team rests on each of its parts."""
    has = {hero: roles.set(hero) for hero in pool}

    def of(wanted: Iterable[Role]) -> frozenset[str]:
        return frozenset(hero for hero in has if has[hero] & set(wanted))

    found = []
    for style in sorted(styles, key=list(Playstyle).index):
        if style is Playstyle.STANDARD:
            wanted = [(f"who bring {need.name}", of(need.roles)) for need in NEEDS]
        elif style is Playstyle.FLEXIBLE:
            wanted = [("with several roles", frozenset(
                hero for hero in has if len(has[hero]) >= VERSATILE))]
        else:
            wanted = [(f"who fit {STYLE_NAMES[style]}", of(WANTED[style]))]
        found += [(style, who, heroes) for who, heroes in wanted if heroes]
    return tuple(found)


def missing(team: Iterable[str], roles: Roles) -> tuple[Need, ...]:
    """What nobody in the team is known to bring."""
    has = frozenset().union(*(roles.set(hero) for hero in team))
    return tuple(need for need in NEEDS if not has & set(need.roles))


def said_plainly(need: Need, findings: Iterable[RoleFinding]) -> str:
    """What a hero brings, as the player says it. Not everybody who helps allies is a healer."""
    if need.roles != (Role.SUPPORT,):
        return need.plain
    heals = any(finding.heals for finding in findings if finding.role is Role.SUPPORT)
    return "a healer" if heals else "help for your allies"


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
