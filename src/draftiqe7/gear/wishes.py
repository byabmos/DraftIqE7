"""What the player wants from a plan, and what nobody may take away without being asked."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from draftiqe7.gear.stats import Value

SPEED_LOSS = 0.0  # Speed decides who acts first, so by default nobody gets slower
# Of any other aim that counts, even if the hero gains on the whole. Critical Hit Chance, where it
# counts, may fall by so many points.
OTHER_LOSS = 0.05


@dataclass(frozen=True)
class Wish:
    """What the player wants for one hero. Empty means: no wish.

    A hero whose wishes are not met yet may give up more than the usual limits to meet them.
    """

    importance: float = 1.0  # how much a gain of this hero counts beside those of others
    way: str | None = None  # the name of a way of `Needs`; None: as it is built now
    lowest: Mapping[Value, float] = field(default_factory=dict)
    highest: Mapping[Value, float] = field(default_factory=dict)
    # None: keep the sets that do more than raise stats. (): any set. Else at least these.
    sets: tuple[str, ...] | None = None
    leave_alone: bool = False
    may_get_worse: bool = False


@dataclass(frozen=True)
class Rules:
    """What holds for the whole plan."""

    locked: frozenset[int] = frozenset()  # places of pieces that stay where they are
    keep_locks: bool = True  # also those locked in the other program
    give: frozenset[int] = frozenset()  # keys of heroes outside the plan who may lose gear
    most_exchanges: int | None = None
    # An exchange that brings the hero less than this is not worth the trouble (0.003: 0.3%).
    worth: float = 0.003
    speed_loss: float = SPEED_LOSS
    other_loss: float = OTHER_LOSS


def by_order(count: int) -> tuple[float, ...]:
    """Importance from an order: the second counts half as much as the first, the third a third.
    A choice of this app. Nobody gets worse because of it."""
    return tuple(1 / place for place in range(1, count + 1))
