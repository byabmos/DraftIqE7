"""The list a player can work through: which piece goes to whom, in which order, and why.

Nothing here changes anything. The order is chosen so that a hero is only without a piece where
two or more heroes give each other theirs, and then only until the next exchanges.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from draftiqe7.account.model import GearPiece, Slot, Stat
from draftiqe7.gear.build import SLOTS
from draftiqe7.gear.heroes import Collection
from draftiqe7.gear.needs import Aim
from draftiqe7.gear.search import Shared
from draftiqe7.gear.sets import SETS, complete, unknown
from draftiqe7.gear.stats import LINES, PERCENT, VALUES, Value, whole

GOOD = "This is a good plan, not proven to be the best one."
LIMITS = ("It counts stats and sets only. Artifacts, teammates and opponents are not in it, so it "
          "says nothing about winning.")
NO_COST = "Changing gear costs no Gold in the game since the update of 2025-08-28."
NOTICED = 0.005  # a change of an aim below half a percent is not worth a word


@dataclass(frozen=True)
class Exchange:
    """One piece to put on. The game takes it off whoever wears it."""

    piece: GearPiece
    to: int  # key of the hero
    taken_from: int | None  # None: nobody wears it at this step
    replaces: int | None  # the piece it replaces, by place
    left_without: bool = False  # whoever gives it has an empty slot until a later step


@dataclass(frozen=True)
class HeroChange:
    key: int
    name: str
    before: Mapping[Value, int]
    after: Mapping[Value, int]
    sets_before: tuple[str, ...]
    sets_after: tuple[str, ...]
    aims: Mapping[Aim, float]  # 0.05: 5% better
    gain: float  # over all aims, by their shares
    way: str
    shares: Mapping[Aim, float]
    new_pieces: int
    empty: tuple[Slot, ...]  # slots without a piece in the end that had one
    unmet: tuple[str, ...]
    not_counted: tuple[str, ...]

    @property
    def stats_changed(self) -> tuple[tuple[Value, int, int], ...]:
        return tuple((value, self.before[value], self.after[value]) for value in VALUES
                     if self.before[value] != self.after[value])

    @property
    def why(self) -> str:
        """What it gains and what it gives for that."""
        ranked = sorted(self.aims.items(), key=lambda entry: -abs(entry[1]))
        more = [f"{aim} {change:+.0%}" for aim, change in ranked if change >= NOTICED]
        less = [f"{aim} {change:+.0%}" for aim, change in ranked if change <= -NOTICED]
        if not more and not less:
            return "Stays as good as it is"
        said = "Gains " + ", ".join(more) if more else "Gains nothing"
        return f"{said}, for {', '.join(less)}" if less else said


@dataclass(frozen=True)
class GearPlan:
    exchanges: tuple[Exchange, ...]
    heroes: tuple[HeroChange, ...]  # the most important first
    givers: tuple[tuple[str, tuple[Slot, ...]], ...]  # outside the plan, and what they lose
    names: Mapping[int, str]
    not_judged: tuple[str, ...] = ()
    steps: tuple[tuple[int, float], ...] = ()
    stopped: bool = False


def order(now: Mapping[int, tuple[int | None, ...]], then: Mapping[int, tuple[int | None, ...]],
          wearers: Mapping[int, int]) -> list[tuple[int, int, int, int | None, bool]]:
    """The exchanges in an order: hero, slot, piece, whose it is then, and whether that hero
    waits for another piece with an empty slot.

    `wearers` says who wears which piece now, also outside the plan. First come pieces that
    nobody waits to replace, so that a hero keeps something to wear; an empty slot is filled first.
    """
    worn = {(key, slot): place for key, build in now.items() for slot, place in enumerate(build)}
    owner = dict(wearers)
    waiting = [(key, slot, place) for key, build in then.items()
               for slot, place in enumerate(build) if place is not None and
               place != now[key][slot]]

    def waits(gives: int | None, slot: int) -> bool:
        return any(key == gives and at == slot for key, at, _ in waiting)

    def rank(entry: tuple[int, int, int]) -> tuple[bool, bool]:
        key, slot, place = entry
        return waits(owner.get(place), slot), worn.get((key, slot)) is not None

    found = []
    while waiting:
        entry = min(waiting, key=rank)  # the first of the best, so by importance
        waiting.remove(entry)
        key, slot, place = entry
        gives, old = owner.get(place), worn.get((key, slot))
        found.append((key, slot, place, gives, waits(gives, slot)))
        if gives is not None:
            worn[gives, slot] = None
        if old is not None:
            owner.pop(old, None)
        owner[place], worn[key, slot] = key, place
    return found


def make_plan(shared: Shared, collection: Collection) -> GearPlan:
    names = {hero.key: hero.name for hero in collection.heroes}
    wearers = {piece.place: piece.worn_by for piece in collection.pieces
               if piece.worn_by is not None}
    exchanges, worn = [], {(key, slot): place for key, build in shared.now.items()
                           for slot, place in enumerate(build)}
    for key, slot, place, gives, without in order(shared.now, shared.then, wearers):
        exchanges.append(Exchange(shared.pieces[place], key, gives, worn.get((key, slot)),
                                  without))
        if gives is not None:
            worn[gives, slot] = None
        worn[key, slot] = place
    return GearPlan(
        tuple(exchanges), tuple(_change(shared, key) for key in shared.now),
        tuple((names.get(key, "A hero the app does not know"),
               tuple(shared.pieces[place].slot for place in places))
              for key, places in shared.givers.items()),
        names, shared.not_judged, shared.steps, shared.stopped)


def _change(shared: Shared, key: int) -> HeroChange:
    scorer, total = shared.scorers[key], shared.total(key)
    before, after = (dict(zip(VALUES, map(whole, scorer.stats(row)), strict=True))
                     for row in (scorer.now, total))
    now, then = shared.now[key], shared.then[key]
    return HeroChange(
        key, scorer.hero.name, before, after, _sets(shared, now), _sets(shared, then),
        scorer.changes(total), scorer.gain(total), scorer.way.name, scorer.way.shares,
        sum(new is not None and new != old for old, new in zip(now, then, strict=True)),
        tuple(slot for slot, old, new in zip(SLOTS, now, then, strict=True)
              if old is not None and new is None),
        shared.unmet.get(key, ()), scorer.hero.base.not_counted)


def _sets(shared: Shared, build: Iterable[int | None]) -> tuple[str, ...]:
    worn = [shared.pieces[place].gear_set for place in build if place is not None]
    return (*(bonus.title for bonus, times in complete(worn) for _ in range(times)),
            *(f"{name} (not known)" for name in unknown(worn)))


# In words

def piece_words(piece: GearPiece) -> str:
    """One piece, so that it can be found in the game."""
    def line(stat: Stat | None, amount: int | None) -> str:
        if stat is None or amount is None:
            return "a line the import could not read"
        value, share = LINES[stat]
        return f"{value} {amount}{'%' if share or value in PERCENT else ''}"

    title = SETS[piece.gear_set].title if piece.gear_set in SETS else "unknown set"
    level = f", level {piece.level}" if piece.level else ""
    return (f"{piece.slot.title()} +{piece.enhance}, {title}{level}: "
            f"{line(piece.main_stat, piece.main_value)} | "
            + ", ".join(line(sub.stat, sub.value) for sub in piece.substats))


def words(plan: GearPlan) -> list[str]:
    """The whole plan as lines of text."""
    said = []
    if plan.stopped:
        said.append("Stopped before the end. What was found until then holds all rules.")
    if not plan.exchanges:
        said.append("Nothing better was found: everybody keeps what they wear.")
    else:
        said.append(f"Exchanges: {len(plan.exchanges)}. {GOOD} {NO_COST}")
    for number, step in enumerate(plan.exchanges, 1):
        source = ("nobody wears it" if step.taken_from is None else
                  f"take it from {plan.names.get(step.taken_from, 'another hero')}")
        said.append(f"{number}. {plan.names[step.to]} gets {piece_words(step.piece)} ({source})")
        if step.left_without:
            said.append(f"   {plan.names[step.taken_from]} is without a {step.piece.slot} until a "
                        "later step")
    for hero in plan.heroes:
        said.append(f"{hero.name}, {hero.way}: {hero.why}. New pieces: {hero.new_pieces}. "
                    f"On the whole {hero.gain:+.1%}")
        if hero.stats_changed:
            said.append("   " + ", ".join(
                f"{value} {old} to {new}" for value, old, new in hero.stats_changed))
        if hero.sets_before != hero.sets_after:
            said.append(f"   Sets: {', '.join(hero.sets_before) or 'none'} to "
                        f"{', '.join(hero.sets_after) or 'none'}")
        said += [f"   Without a {slot} in the end" for slot in hero.empty]
        said += [f"   Wish not met: {wish}" for wish in hero.unmet]
    said += [f"{name} is not in the plan and loses: {', '.join(slots)}"
             for name, slots in plan.givers]
    if plan.steps:
        said.append("What so many exchanges bring together: " + ", ".join(
            f"{count}: {gain:.3f}" for count, gain in plan.steps if count))
    said += [f"{name}: too little is known to judge a build. Choose a way for it."
             for name in plan.not_judged]
    said += [f"Not in the stats shown: {what}"
             for what in dict.fromkeys(what for hero in plan.heroes for what in hero.not_counted)]
    said.append(LIMITS)
    return said
