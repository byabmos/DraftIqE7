"""Invented heroes and gear for the tests of the gear optimizer, and trying everything."""

import random
from collections.abc import Mapping, Sequence
from itertools import product

from draftiqe7.account.model import GearPiece, Slot, Stat, Substat
from draftiqe7.gear.heroes import Collection, GearHero
from draftiqe7.gear.needs import Aim, Critical, Needs, Way
from draftiqe7.gear.score import scorers
from draftiqe7.gear.stats import Base, Value
from draftiqe7.gear.wishes import Rules, Wish
from draftiqe7.models.hero import Hero

MAINS = {
    Slot.WEAPON: ((Stat.ATTACK, 525),), Slot.HELMET: ((Stat.HEALTH, 2835),),
    Slot.ARMOR: ((Stat.DEFENSE, 310),),
    Slot.NECKLACE: ((Stat.CRITICAL_CHANCE, 60), (Stat.CRITICAL_DAMAGE, 70),
                    (Stat.ATTACK_PERCENT, 65), (Stat.HEALTH_PERCENT, 65)),
    Slot.RING: ((Stat.ATTACK_PERCENT, 65), (Stat.HEALTH_PERCENT, 65), (Stat.EFFECTIVENESS, 65),
                (Stat.EFFECT_RESISTANCE, 65)),
    Slot.BOOTS: ((Stat.SPEED, 45), (Stat.ATTACK_PERCENT, 65), (Stat.DEFENSE_PERCENT, 65))}
SUBS = {Stat.ATTACK_PERCENT: (4, 30), Stat.HEALTH_PERCENT: (4, 30), Stat.DEFENSE_PERCENT: (4, 30),
        Stat.SPEED: (2, 20), Stat.CRITICAL_CHANCE: (3, 20), Stat.CRITICAL_DAMAGE: (4, 30),
        Stat.EFFECTIVENESS: (4, 30), Stat.EFFECT_RESISTANCE: (4, 30)}
SETS = ("speed", "destruction", "attack", "health", "critical", "hit", "torrent", "immunity",
        "counter", "warfare")
WAYS = ({Aim.DAMAGE: 0.6, Aim.SPEED: 0.3, Aim.SURVIVAL: 0.1},
        {Aim.SURVIVAL: 0.5, Aim.SPEED: 0.3, Aim.RESISTANCE: 0.2},
        {Aim.EFFECTIVENESS: 0.4, Aim.SPEED: 0.4, Aim.SURVIVAL: 0.2})


def sample_piece(place: int, slot: Slot, gear_set: str | None = "speed", worn_by: int | None = None,
                 main: tuple[Stat, int] | None = None, locked: bool = False,
                 **subs: int) -> GearPiece:
    stat, amount = main or MAINS[slot][0]
    return GearPiece(place, slot, gear_set, "epic", 90, 15, stat, amount,
                     tuple(Substat(Stat(name), value, 1) for name, value in subs.items()),
                     locked, worn_by)


def sample_needs(shares: Mapping[Aim, float] = WAYS[0], critical: Critical = Critical.COUNTS
                 ) -> Needs:
    return Needs((), (), (), (Way("sample way", shares, "invented", now=True),),
                 {Value.ATTACK: 1.0}, {}, critical)


def sample_hero(key: int, worn: Sequence[GearPiece] = (), **values: float) -> GearHero:
    base = {Value.ATTACK: 1000.0, Value.HEALTH: 5500.0, Value.DEFENSE: 550.0, Value.SPEED: 110.0,
            Value.CRITICAL_CHANCE: 15.0, Value.CRITICAL_DAMAGE: 150.0, Value.EFFECTIVENESS: 0.0,
            Value.RESISTANCE: 0.0}
    base |= {Value[name.upper()]: value for name, value in values.items()}
    hero = Hero(f"sample:{key}", f"Sample Hero {key}", None, None, "sample")
    return GearHero(key, hero.name, hero, Base(base), tuple(worn))


def sample_inventory(chance: random.Random, heroes: int, spare: int, sets: Sequence[str] = SETS
                     ) -> tuple[Collection, dict[int, Needs]]:
    """Heroes in full gear, and `spare` pieces for each slot that nobody wears."""
    pieces: list[GearPiece] = []
    for wearer in [*range(1, heroes + 1), *[None] * spare]:
        for slot in Slot:
            stat, amount = chance.choice(MAINS[slot])
            lines = [kind for kind in SUBS if kind is not stat]
            subs = {kind.value: chance.randint(*SUBS[kind]) for kind in chance.sample(lines, 4)}
            pieces.append(sample_piece(len(pieces) + 1, slot, chance.choice(sets), wearer,
                                       (stat, amount), **subs))
    chance.shuffle(pieces)
    found = tuple(
        sample_hero(key, [piece for piece in pieces if piece.worn_by == key],
                    speed=chance.randint(90, 130), attack=chance.randint(600, 1400))
        for key in range(1, heroes + 1))
    needs = {hero.key: sample_needs(chance.choice(WAYS)) for hero in found}
    return Collection(found, tuple(sorted(pieces, key=lambda piece: piece.place)), ()), needs


def best_of_all(collection: Collection, needs: Mapping[int, Needs],
                wishes: Mapping[int, Wish] | None = None, rules: Rules | None = None) -> float:
    """The most that any share-out can gain, found by trying every one of them.

    The gain is counted as the search counts it, and the same limits hold.
    """
    wishes, rules = wishes or {}, rules or Rules()
    judges = scorers(collection.heroes, needs, wishes, rules)
    by_slot = [[piece for piece in collection.pieces if piece.slot is slot] for slot in Slot]
    options = {}
    for key, judge in judges.items():
        rows = {piece.place: judge.row(piece) for piece in collection.pieces}
        first = {piece.slot: piece.place for piece in collection.pieces if piece.worn_by == key}
        found = []
        for build in product(*by_slot):
            places = tuple(piece.place for piece in build)
            value = judge.value(judge.add(rows[place] for place in places))
            if judge.allowed(value):
                moved = sum(first.get(piece.slot) != piece.place for piece in build)
                weight = wishes.get(key, Wish()).importance
                found.append((weight * (value - judge.now_value), moved, frozenset(places)))
        found.sort(key=lambda entry: -entry[0])
        options[key] = found
    most = rules.most_exchanges if rules.most_exchanges is not None else 10_000
    keys = list(options)
    best = 0.0

    def go(at: int, gain: float, moved: int, used: frozenset[int]) -> None:
        nonlocal best
        if at == len(keys):
            best = max(best, gain)
            return
        rest = sum(options[key][0][0] for key in keys[at + 1:])
        for more, count, places in options[keys[at]]:
            if gain + more + rest <= best:
                return
            if moved + count <= most and used.isdisjoint(places):
                go(at + 1, gain + more, moved + count, used | places)

    go(0, 0.0, 0, frozenset())
    return best
