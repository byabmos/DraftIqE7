"""How ready a hero is, proposed from the gear it wears. One table, one short reason each.

The table is in docs/account_import.md. It only proposes: what the player set by hand is
never changed because of it.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from draftiqe7.account.model import GearPiece
from draftiqe7.roster import Readiness

PIECES = 6
FULL, NEARLY, USABLE = 15, 12, 9  # enhancement levels
MOSTLY_FULL = 4  # of the six pieces at +15


@dataclass(frozen=True)
class Proposal:
    readiness: Readiness
    reason: str

    @property
    def geared(self) -> bool:
        return self.readiness is not Readiness.PLANNED  # which means: no gear at all


_ORDER = (Readiness.PLANNED, Readiness.IN_PROGRESS, Readiness.BUILT, Readiness.READY)


def propose(worn: Sequence[GearPiece]) -> Proposal:
    """What the pieces one hero wears say."""
    if not worn:
        return Proposal(Readiness.PLANNED, "No gear")
    if len(worn) < PIECES:
        return Proposal(Readiness.IN_PROGRESS, f"Only {len(worn)} of {PIECES} pieces")
    full = sum(piece.enhance >= FULL for piece in worn)
    lowest = min(piece.enhance for piece in worn)
    if full >= MOSTLY_FULL and lowest >= NEARLY:
        words = f"all +{FULL}" if full == PIECES else f"{full} at +{FULL}"
        return Proposal(Readiness.READY, f"{PIECES} pieces, {words}")
    if lowest >= USABLE:
        return Proposal(Readiness.BUILT, f"{PIECES} pieces, {full} at +{FULL}")
    return Proposal(Readiness.IN_PROGRESS, f"A piece is only +{lowest}")


def best(copies: Iterable[Sequence[GearPiece]]) -> Proposal:
    """For a hero who is in the file more than once: the copy that is furthest."""
    found = [propose(worn) for worn in copies] or [propose(())]
    return max(found, key=lambda proposal: _ORDER.index(proposal.readiness))
