"""What an account file can tell, in the app's own words.

Every reader turns its format into these shapes, so that nothing after it depends on one
program. None always means "the file does not say"; it is never filled with a guess.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from draftiqe7.roster import Readiness

MAX_SPEED = 999  # what the roster screen can show
MAX_LISTED = 30  # words or names kept with one remark; the count is always complete


class ImportRefused(ValueError):
    """The file cannot be used at all. The message is written for the player."""


class Slot(StrEnum):
    WEAPON = "weapon"
    HELMET = "helmet"
    ARMOR = "armor"
    NECKLACE = "necklace"
    RING = "ring"
    BOOTS = "boots"


class Stat(StrEnum):
    ATTACK = "attack"
    ATTACK_PERCENT = "attack_percent"
    HEALTH = "health"
    HEALTH_PERCENT = "health_percent"
    DEFENSE = "defense"
    DEFENSE_PERCENT = "defense_percent"
    SPEED = "speed"
    CRITICAL_CHANCE = "critical_chance"
    CRITICAL_DAMAGE = "critical_damage"
    EFFECTIVENESS = "effectiveness"
    EFFECT_RESISTANCE = "effect_resistance"


@dataclass(frozen=True)
class Substat:
    stat: Stat | None
    value: int
    rolls: int | None = None
    modified: bool = False  # changed with a modification gem


@dataclass(frozen=True)
class GearPiece:
    place: int  # position in the file, which is all that tells two alike pieces apart
    slot: Slot
    gear_set: str | None
    rarity: str | None
    level: int | None
    enhance: int
    main_stat: Stat | None
    main_value: int | None
    substats: tuple[Substat, ...] = ()
    locked: bool | None = None  # locked in the other program, not in the game
    worn_by: int | None = None  # the place of a hero


@dataclass(frozen=True)
class SavedBuild:
    """A build kept in the other program, which nobody has to be wearing."""

    name: str | None
    gear: tuple[int, ...]  # places of the pieces
    planned_changes: bool  # it counts on substats that the pieces do not have yet


@dataclass(frozen=True)
class AccountHero:
    place: int
    name: str
    stars: int | None = None
    speed: int | None = None  # worked out by the other program, not read from the game
    artifact: str | None = None
    artifact_level: int | None = None
    imprint: str | None = None  # a number whose kind of bonus the file does not name
    equipment_value: str | None = None  # the same for exclusive equipment
    saved_builds: tuple[SavedBuild, ...] = ()


class Kind(StrEnum):
    CONFLICT = "conflict"
    LEFT_OUT = "left_out"
    UNKNOWN = "unknown"
    MISSING = "missing"


@dataclass(frozen=True)
class Remark:
    """Something about the file that the player should know.

    `text` never holds anything from the file. `words` are the file's own technical terms,
    `heroes` are names. The check command leaves names out.
    """

    kind: Kind
    text: str
    count: int = 1
    words: tuple[str, ...] = ()
    heroes: tuple[str, ...] = ()


class Remarks:
    """Collects remarks, counting the same one instead of repeating it."""

    def __init__(self) -> None:
        self._counts: Counter[tuple[Kind, str]] = Counter()
        self._words: dict[tuple[Kind, str], dict[str, None]] = {}
        self._heroes: dict[tuple[Kind, str], dict[str, None]] = {}

    def add(self, kind: Kind, text: str, *, words: Iterable[str] = (), hero: str | None = None,
            count: int = 1) -> None:
        entry = (kind, text)
        self._counts[entry] += count
        listed = self._words.setdefault(entry, {})
        for word in words:
            if len(listed) < MAX_LISTED:
                listed[word] = None
        named = self._heroes.setdefault(entry, {})
        if hero is not None and len(named) < MAX_LISTED:
            named[hero] = None

    def all(self) -> tuple[Remark, ...]:
        order = list(Kind)
        return tuple(
            Remark(kind, text, count, tuple(self._words[kind, text]),
                   tuple(self._heroes[kind, text]))
            for (kind, text), count in sorted(
                self._counts.items(), key=lambda item: order.index(item[0][0])))


@dataclass(frozen=True)
class Account:
    format: str  # the ID of the reader
    heroes: tuple[AccountHero, ...]
    gear: tuple[GearPiece, ...]
    remarks: tuple[Remark, ...] = ()

    def worn(self, hero_place: int) -> tuple[GearPiece, ...]:
        order = list(Slot)
        return tuple(sorted((piece for piece in self.gear if piece.worn_by == hero_place),
                            key=lambda piece: order.index(piece.slot)))


class Speeds(StrEnum):
    """What to do with the speeds in the file."""

    LEAVE = "leave"
    FILL_GAPS = "fill_gaps"  # only where the player has entered none
    REPLACE = "replace"


@dataclass(frozen=True)
class Choices:
    """What the player allowed. Without any, an import stores the gear and fills empty speeds."""

    readiness: Readiness | None = None  # one for all ticked heroes; None: as their gear says
    add: frozenset[str] = field(default_factory=frozenset)  # hero IDs not owned so far
    replace_readiness: frozenset[str] = field(default_factory=frozenset)
    speeds: Speeds = Speeds.FILL_GAPS
    chosen: Mapping[str, Readiness] = field(default_factory=dict)  # picked for one hero
