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
    MET = "habits of other players"  # how often met, how rarely opened; never a support
    RULE = "draft rule"
    FACT = "hero data"
    STYLE = "your playstyle"
    SKILLS = "skills and passives"  # what the texts of two heroes do to each other
    WARFARE = "Warfare Rule"  # derived from its words and the skill texts, never counted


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
    effect: float = 0.0  # of an observation: points beyond chance, below 0 against the hero
    brief: str = ""  # the text in a few words, for a card; empty if it is short already
    leads: bool = False  # what the hero does for the whole team; shown first
    cites: str = ""  # the sources of an entry, to see whether it rests on the same matches
    subject: str = ""  # what a limit of this entry is about, for example "Against Zio"
    plain: str = ""  # how it is said in a match, without figures; empty: not worth a headline
    overall: bool = False  # its results in all matches, which say nothing about this draft


@dataclass(frozen=True)
class Outlook:
    """What a pick is worth once the draft is thought through to its end (coach/ahead.py)."""

    hero: str
    worth: float  # points of win rate my four are then better than theirs; only to compare
    answer: str = ""  # who can probably still answer it, or nobody
    cost: float = 0.0  # what that answer costs, in points of win rate
    lost: str = ""  # whom the opponent then probably bans
    four: tuple[str, ...] = ()  # who is left of my team
    beside: tuple[str, ...] = ()  # whom I would take in the same turn
    turn: tuple[str, ...] = ()  # the heroes of this turn in the order to enter them


@dataclass(frozen=True)
class Suggestion:
    """One hero, for a pick or a ban, with everything that was considered."""

    hero: str
    reasons: tuple[Reason, ...]  # for it, the strongest first
    risks: tuple[Reason, ...]  # against it, or its limits; never empty in advice
    unknown: tuple[str, ...]
    alternatives: tuple[str, ...] = ()
    not_reviewed: tuple[str, ...] = ()  # proposals nobody has checked; they count nothing
    headline: str = ""  # the one reason to show in a match, at most about 60 characters
    general: bool = False  # nothing on record for this very draft; ranked by overall results
    built: str = ""  # how others usually build the hero, and whose figures; empty: unknown
    outlook: Outlook | None = None  # None: not thought through yet

    def points(self, basis: Basis) -> int:
        return sum(r.points for r in (*self.reasons, *self.risks) if r.basis is basis)

    @property
    def contributions(self) -> tuple[tuple[Basis, int, int], ...]:
        """What each kind of reason added, and what it took away (0 or less).

        Both are kept: results for and against a hero that cancel out are no silence.
        """
        found = []
        for basis in Basis:
            points = [r.points for r in (*self.reasons, *self.risks) if r.basis is basis]
            plus, minus = sum(p for p in points if p > 0), sum(p for p in points if p < 0)
            if plus or minus:
                found.append((basis, plus, minus))
        return tuple(found)

    @property
    def total(self) -> int:
        return sum(r.points for r in (*self.reasons, *self.risks))

    @property
    def supported(self) -> bool:
        """Whether evidence speaks for it in this draft, and more than speaks against it."""
        return (any(r.points > 0 and r.basis in EVIDENCE and not r.overall for r in self.reasons)
                and sum(self.points(basis) for basis in EVIDENCE) > 0 and self.total > 0)

    @property
    def order(self) -> tuple[float, ...]:
        """For sorting: the higher, the better. Equal points are settled by the size of what
        was observed, also beyond what counts."""
        return (self.total, self.points(Basis.REVIEWED),
                round(sum(r.effect for r in (*self.reasons, *self.risks)), 6))

    @property
    def confidence(self) -> Confidence:
        """How sure the suggestion is, not one entry: what speaks against it counts too.

        High needs an entry of high confidence and nearly nothing against the hero, medium an
        entry of medium confidence at least and half as much against it at most.
        """
        evidence = [r for r in (*self.reasons, *self.risks) if r.basis in EVIDENCE]
        plus = sum(r.points for r in evidence if r.points > 0)
        minus = -sum(r.points for r in evidence if r.points < 0)
        surest = {r.confidence for r in evidence if r.points > 1}  # 1: weak or incomplete
        if Confidence.HIGH in surest and 4 * minus <= plus:
            return Confidence.HIGH
        if surest & {Confidence.HIGH, Confidence.MEDIUM} and 2 * minus <= plus:
            return Confidence.MEDIUM
        return Confidence.LOW

    @property
    def observed_only(self) -> bool:
        return self.points(Basis.OBSERVED) > 0 and not any(
            r.points > 0 for r in self.reasons if r.basis is Basis.REVIEWED)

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
    TOP_PLAYERS = "top"  # use the top players' statistics for the advice
    DATA = "data"  # to where hero data is collected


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
class Plan:
    """What the player's whole team is heading for, from the first pick on."""

    needs: tuple[str, ...] = ()  # what is still missing, in plain words
    third: str | None = None  # the hero to enter as the protected third pick
    third_why: str = ""
    fixed: tuple[str, ...] = ()  # opponents who cannot be banned any more, to be answered
    styles: tuple[str, ...] = ()  # the playstyles that shape it, as they are shown


class Spot(StrEnum):
    """Where a hero stands in the fight."""

    FRONT = "front"
    TOP = "top"
    BOTTOM = "bottom"
    BACK = "back"


@dataclass(frozen=True)
class Point:
    """One short line of the plan for the fight, about one hero."""

    hero: str
    text: str  # plain words, at most about 80 characters
    sure: bool = False  # a skill's own words say so; otherwise it is a habit or a guess
    why: str = ""  # for whoever asks: the skill, or the figures with sample and date
    later: bool = False  # the plan counts on this own hero later in the fight


@dataclass(frozen=True)
class FightPlan:
    """What to do once the bans are made. An empty part is left out on the screen."""

    places: tuple[tuple[Spot, Point], ...] = ()  # the player's four heroes
    danger: Point | None = None  # who can win the fight for them
    first: Point | None = None  # whom to deal with first
    leave: tuple[Point, ...] = ()  # whom to leave alone at first
    start: str = ""  # who probably moves first, and what to do then
    careful: tuple[Point, ...] = ()  # what the own heroes could set off
    start_why: str = ""  # the figures behind `start`, if others' Speed enters it


@dataclass(frozen=True)
class StyleGuess:
    """How the opponent's team seems to want to win."""

    styles: tuple[Playstyle, ...]  # the likeliest first
    text: str  # "Looks like Aggressive / tempo"
    confidence: Confidence
    why: tuple[Point, ...] = ()

    @property
    def said(self) -> str:
        """The same within a sentence: "looks like ..."."""
        return self.text[0].lower() + self.text[1:]


@dataclass(frozen=True)
class Situation:
    """Everything advice depends on. The same situation always gives the same advice. The Warfare
    Rule of the match belongs to the draft (`Draft.warfare_rule`)."""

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
    caution: Note | None = None  # why the suggestions deserve little trust, or cannot be used
    rests: Note | None = None  # the line-up depends on one hero who may be banned
    likely: tuple[Likely, ...] = ()
    threats: tuple[Threat, ...] = ()
    gaps: tuple[Gap, ...] = ()
    roster: tuple[str, ...] = ()  # weaknesses of the player's own ready heroes
    review: tuple[Line, ...] = ()
    not_reviewed: tuple[str, ...] = ()  # proposals about this situation
    notes: tuple[Note, ...] = ()  # what the advice does not know or consider
    plan: Plan | None = None
    close: bool = False  # the first suggestion is hardly better than the second
    entered: Mapping[str, str] = field(default_factory=dict)  # each hero in the draft: why, briefly
    their_style: StyleGuess | None = None
    fight: FightPlan | None = None  # once both final bans are made
    thought: bool = False  # the suggestions are thought through to the end of the draft
