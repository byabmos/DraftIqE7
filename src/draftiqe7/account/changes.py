"""What a new import changed, compared with the one before it in the same profile.

The file gives gear no number that stays from one save to the next (the reader keeps only the
place in the file, which shifts whenever a piece is added or sold). So a set of worn gear is
recognised by what its pieces are: slot, set, rarity, level, enhancement, main stat and
substats. Two sets are the same if they hold the same pieces, wherever these stand in the
file. A piece swapped for one that is alike in all of these cannot be told from the old one,
and plays the same.
"""

from collections.abc import Mapping
from dataclasses import asdict, dataclass

from draftiqe7.account.model import Account, GearPiece, Kind

_NAMES = 12  # names no hero has that one line lists


@dataclass(frozen=True)
class SpeedChange:
    hero_id: str
    before: int | None  # what the last file said
    now: int | None
    kept: int | None  # what the roster holds, if it is not what this file says


@dataclass(frozen=True)
class Changes:
    """Heroes are named by their IDs; what could not be read is already in words."""

    previous: str | None  # when the import compared with was made; None: this was the first
    new: tuple[str, ...] = ()  # added to the player's heroes by this import
    gear: tuple[str, ...] = ()
    speed: tuple[SpeedChange, ...] = ()
    readiness: tuple[tuple[str, str, str], ...] = ()  # hero, before, after
    gone: tuple[str, ...] = ()  # in the last file and not in this one
    unread: tuple[tuple[str, int], ...] = ()  # what, and how many

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, stored: Mapping) -> "Changes":
        """Raises ValueError or TypeError if it is not what `to_dict` wrote."""
        return cls(
            None if stored["previous"] is None else str(stored["previous"]),
            tuple(map(str, stored["new"])), tuple(map(str, stored["gear"])),
            tuple(SpeedChange(**one) for one in stored["speed"]),
            tuple((str(hero), str(old), str(new)) for hero, old, new in stored["readiness"]),
            tuple(map(str, stored["gone"])),
            tuple((str(text), int(count)) for text, count in stored["unread"]))


def _piece(piece: GearPiece) -> tuple:
    """Everything that makes a piece what it is, and nothing about where it is listed.

    The number of rolls is left out: some versions of the program write it and some do not,
    and a real change of a substat changes its value.
    """
    return (str(piece.slot), piece.gear_set or "", piece.rarity or "", piece.level or 0,
            piece.enhance, str(piece.main_stat or ""), piece.main_value or 0,
            tuple(sorted((str(sub.stat or ""), sub.value) for sub in piece.substats)))


def _by_hero(account: Account, hero_ids: Mapping[int, str]) -> dict[str, list]:
    """For each recognised hero, what each copy of it wears; copies without gear do not count."""
    worn: dict[int, list[tuple]] = {}
    for piece in account.gear:
        if piece.worn_by is not None:
            worn.setdefault(piece.worn_by, []).append(_piece(piece))
    found: dict[str, list] = {}
    for place, hero_id in hero_ids.items():
        sets = found.setdefault(hero_id, [])
        if place in worn:
            sets.append(sorted(worn[place]))
    return {hero_id: sorted(sets) for hero_id, sets in found.items()}


def changed_gear(before: Account, before_ids: Mapping[int, str],
                 after: Account, after_ids: Mapping[int, str]) -> set[str]:
    old, new = _by_hero(before, before_ids), _by_hero(after, after_ids)
    return {hero_id for hero_id in old.keys() & new.keys() if old[hero_id] != new[hero_id]}


def file_speeds(account: Account, hero_ids: Mapping[int, str]) -> dict[str, int | None]:
    """One speed for each recognised hero; None if the file gives none or its copies differ."""
    found: dict[str, set[int | None]] = {}
    for hero in account.heroes:
        if hero.place in hero_ids:
            found.setdefault(hero_ids[hero.place], set()).add(hero.speed)
    return {hero_id: values.pop() if len(values) == 1 else None
            for hero_id, values in found.items()}


def unread(account: Account, unmatched: tuple[str, ...],
           ambiguous: tuple[str, ...]) -> tuple[tuple[str, int], ...]:
    """What the app could not take from the file, in the reader's own words."""
    lines = []
    for names, text in ((unmatched, "Names that no hero has"),
                        (ambiguous, "Names that more than one hero has")):
        if names:
            more = f" and {len(names) - _NAMES} more" if len(names) > _NAMES else ""
            lines.append((f"{text}: {', '.join(names[:_NAMES])}{more}", len(names)))
    for remark in account.remarks:
        # Gear whose wearer is unclear is kept as not worn, so it is missing on a hero. Gear
        # of heroes who were never entered in the other program was read all right.
        unclear = remark.kind is Kind.CONFLICT and ("worn" in remark.text
                                                    or "wears" in remark.text)
        if (remark.kind in (Kind.LEFT_OUT, Kind.UNKNOWN) or unclear
                or "cannot be read" in remark.text):
            words = ", ".join(remark.words or remark.heroes)
            text = remark.text[0].upper() + remark.text[1:]
            lines.append((f"{text}: {words}" if words else text, remark.count))
    return tuple(lines)
