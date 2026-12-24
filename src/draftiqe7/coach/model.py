"""What advice consists of. Everything shown to the player is one of these."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from draftiqe7.coach.roles import Role
from draftiqe7.draft.choices import Target
from draftiqe7.draft.state import Draft
from draftiqe7.knowledge.entries import Confidence
from draftiqe7.roster import Playstyle, RosterEntry


class Basis(StrEnum):
    """What a reason rests on. They are counted and shown apart, never as one number."""

    REVIEWED = "reviewed knowledge"
    OBSERVED = "observed statistics"
    RULE = "draft rule"
    FACT = "hero data"
    STYLE = "your playstyle"


# Only these can support a suggestion. The others may change its place among others.
EVIDENCE = (Basis.REVIEWED, Basis.OBSERVED)


@dataclass(frozen=True)
class Reason:
    basis: Basis
    text: str
    points: int = 0  # how much it counts, by the table in docs/coach.md; below 0 is against
    heroes: tuple[str, ...] = ()  # the others it is about
    why: str = ""  # the mechanism, in the words of the reviewed entry
    watch: tuple[str, ...] = ()  # limits, and what to look out for
    confidence: Confidence | None = None  # of a reviewed entry
    sample: int | None = None  # matches behind an observation
    day: date | None = None  # when it was last checked, or the last day of the matches
    source: str = ""  # whose matches, or which entry
    check_again: bool = False  # the game changed since it was reviewed


@dataclass(frozen=True)
class Suggestion:
    """One hero, for a pick or a ban, with everything that was considered."""

    hero: str
    reasons: tuple[Reason, ...]  # for it, the strongest first
    risks: tuple[Reason, ...]  # against it, or its limits; never empty in advice
    unknown: tuple[str, ...]
    alternatives: tuple[str, ...] = ()
    not_reviewed: tuple[str, ...] = ()  # proposals nobody has checked; they count nothing

    def points(self, basis: Basis) -> int:
        return sum(r.points for r in (*self.reasons, *self.risks) if r.basis is basis)

    @property
    def contributions(self) -> tuple[tuple[Basis, int], ...]:
        """What each kind of reason added or took away."""
        return tuple((basis, points) for basis in Basis if (points := self.points(basis)))

    @property
    def supported(self) -> bool:
        """Whether evidence speaks for it, and more than speaks against it."""
        return (any(r.points > 0 and r.basis in EVIDENCE for r in self.reasons)
                and sum(self.points(basis) for basis in EVIDENCE) > 0 and self.order[0] > 0)

    @property
    def order(self) -> tuple[int, ...]:
        """For sorting: the higher, the better."""
        return (sum(points for _, points in self.contributions),
                self.points(Basis.REVIEWED), self.points(Basis.OBSERVED))

    @property
    def confidence(self) -> Confidence | None:
        """That of the surest reason. Observations alone never say more than low."""
        levels = [r.confidence for r in self.reasons if r.points > 0 and r.confidence]
        if levels:
            return min(levels, key=list(Confidence).index)
        return Confidence.LOW if self.points(Basis.OBSERVED) > 0 else None

    @property
    def observed_only(self) -> bool:
        return self.points(Basis.REVIEWED) <= 0 < self.points(Basis.OBSERVED)

    @property
    def sample(self) -> int | None:
        """The smallest number of matches behind any observation that counts."""
        return min((r.sample for r in (*self.reasons, *self.risks) if r.points and r.sample),
                   default=None)

    @property
    def day(self) -> date | None:
        """How old the oldest evidence is that counts."""
        return min((r.day for r in (*self.reasons, *self.risks) if r.points and r.day),
                   default=None)


@dataclass(frozen=True)
class Answer:
    """What the player can do about an enemy hero."""

    heroes: tuple[str, ...]  # who does it together
    picked: bool  # already in the player's team; otherwise ready and still free
    reason: Reason


@dataclass(frozen=True)
class Threat:
    """One hero of the opponent's team."""

    hero: str
    known: bool  # False: the hero data does not have it, so nothing can be said
    against_you: tuple[Reason, ...]
    answers: tuple[Answer, ...]
    out_of_reach: int  # reviewed answers with a hero who is not ready or no longer free
    watch: tuple[str, ...]  # facts from its skills
    points: int


@dataclass(frozen=True)
class Likely:
    """What the opponent may do next, as far as anything points to it."""

    hero: str
    reasons: tuple[Reason, ...]
    ready: bool = False  # the player has it ready, so it would be lost to them


@dataclass(frozen=True)
class Gap:
    """Something a team usually needs that nobody in it brings."""

    name: str
    roles: tuple[Role, ...]
    heroes: tuple[str, ...]  # ready and still free ones who would bring it: facts, not advice


class Go(StrEnum):
    """Where the player can do something about a note."""

    REVIEW = "review"
    ROSTER = "roster"
    STATISTICS = "statistics"


@dataclass(frozen=True)
class Note:
    text: str
    go: Go | None = None


@dataclass(frozen=True)
class Line:
    """One sentence of the review of a whole draft."""

    title: str
    text: str
    good: bool | None = None  # None: neither


@dataclass(frozen=True)
class Situation:
    """Everything advice depends on. The same situation always gives the same advice."""

    draft: Draft
    roster: Mapping[str, RosterEntry] = field(default_factory=dict)
    include_built: bool = False
    playstyles: frozenset[Playstyle] = frozenset()  # the chosen ones; nothing learned enters
    group: str | None = None  # whose statistics: a league, or the top players if asked for
    target: Target | None = None  # the place being filled, if not the one due by the rules


@dataclass(frozen=True)
class Advice:
    target: Target | None  # what it is about; None once the draft is finished
    title: str
    ahead: bool = False  # it is not the player's turn yet
    suggestions: tuple[Suggestion, ...] = ()
    nothing: Note | None = None  # why there is no suggestion
    likely: tuple[Likely, ...] = ()
    threats: tuple[Threat, ...] = ()
    gaps: tuple[Gap, ...] = ()
    roster: tuple[str, ...] = ()  # weaknesses of the player's own ready heroes
    review: tuple[Line, ...] = ()
    not_reviewed: tuple[str, ...] = ()  # proposals about this situation
    notes: tuple[Note, ...] = ()  # what the advice does not know or consider
