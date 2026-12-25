"""What the page "Meta" says, worked out before anything is drawn.

Three kinds of knowledge answer "who beats this hero?": counted matches, entries checked by the
owner, and the words of the skills. They stay three lists with a name each and are never added
up. Everything here is asked by one background thread (`Reading` in ui/meta_page.py), so that
neither the files nor the 400 skill texts hold up the window.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from enum import Enum, StrEnum
from functools import cached_property

from draftiqe7.coach.evidence import Observations, beyond_chance
from draftiqe7.coach.interplay import Interplay
from draftiqe7.coach.roles import RoleReader
from draftiqe7.draft.rules import Trust
from draftiqe7.knowledge.book import Item, KnowledgeBook
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.stats import TOP, Age, HeroStats, Measure, Origin, PairStats, Scope, StatsBook
from draftiqe7.ui.charts import day_text

OFTEN = 0.05  # picked at least this often, a league's published ban rate can be compared
RISE = 0.005  # half a point: a smaller change of a pick rate is not worth a line
SHOWN = 12  # of each list on the first view, at most; Statistics has all


class Layer(StrEnum):
    COUNTED = "From counted matches"
    CHECKED = "Checked by us"
    SKILLS = "What the skills say"


class Question(Enum):
    """What the page of a hero answers, with its heading."""

    BEATS = "Who beats {hero}?"
    STRONG = "{hero} does well against"
    WITH = "Good with {hero}"


@dataclass(frozen=True)
class Answer:
    """One hero, or some who do it together, and what one of the three kinds says of them."""

    heroes: tuple[str, ...]
    says: str
    more: str  # the exact figures, the conditions, or the words of the skill


@dataclass(frozen=True)
class Listed:
    """A hero in one of the lists of the first view."""

    hero: str
    share: float  # of all matches or picks, so that a bar can show it as it is
    exact: str
    note: str = ""


@dataclass(frozen=True)
class Overview:
    group: str
    origin: Origin | None  # None: there are no figures of this group on this PC
    warning: str = ""  # the figures are old, or of a season that has ended
    looked: object = None
    picked: tuple[Listed, ...] = ()
    banned: tuple[Listed, ...] = ()
    before_the_pick: bool = False  # whether `banned` counts pre-bans
    rising: tuple[Listed, ...] = ()


@dataclass(frozen=True)
class HeroFacts:
    hero: str
    group: str
    origin: Origin | None  # of picks, bans and wins
    stats: HeroStats | None
    average: float | None  # what the average hero of this group wins
    counted: Origin | None  # of the matchups, which only this group has
    warning: str
    answers: dict[Question, dict[Layer, tuple[Answer, ...]]]
    changed: date | None = None  # by the game, in the middle of the matches counted here


def share(value: float) -> str:
    """One decimal; what is tiny but not zero never reads as zero."""
    return "below 0.1%" if 0 < value < 0.0005 else f"{value:.1%}"


class MetaFacts:
    def __init__(self, stats: StatsBook | None, catalog: HeroCatalog, book: KnowledgeBook
                 ) -> None:
        self._stats, self._book = stats, book
        self._names = {hero.id: hero.name for hero in catalog.heroes}
        self._changes = {hero.id: hero.changes or () for hero in catalog.heroes}
        self._catalog = catalog

    @cached_property
    def _skills(self) -> Interplay:
        """Made when the first hero is asked for, behind the scenes: it reads all skill texts.
        The roles come from the texts alone here: what an entry says is another kind."""
        reader = RoleReader(self._catalog)
        return Interplay(reader.heroes, lambda hero: frozenset(
            finding.role for finding in reader.of(hero)))

    def use_book(self, book: KnowledgeBook) -> None:
        self._book = book

    def name(self, hero: str) -> str:
        return self._names.get(hero) or f"Unknown hero ({hero})"

    # The first view

    def overview(self, group: str) -> Overview:
        scope = Scope(group)
        origin = self._stats.origin(scope) if self._stats else None
        if origin is None:
            return Overview(group, None)
        picked = [Listed(entry.hero, entry.figure.value, share(entry.figure.value))
                  for entry in self._stats.ranking(Measure.PICK, scope) or ()]
        before = self._stats.ranking(Measure.PREBAN, scope)
        if before is not None:
            banned = [Listed(entry.hero, entry.figure.value, share(entry.figure.value))
                      for entry in before]
        else:
            banned = self._banned_after(scope, [entry.hero for entry in picked])
        return Overview(group, origin, self._warning(scope), self._stats.looked(group),
                        tuple(picked[:SHOWN]), tuple(banned[:SHOWN]), before is not None,
                        self._rising(scope))

    def _banned_after(self, scope: Scope, heroes: Iterable[str]) -> list[Listed]:
        """Nobody publishes the pre-bans of a league. What it has is the share of a hero's picks
        that was banned; of heroes who are hardly ever picked it may rest on three matches."""
        found = [stats for hero in heroes if (stats := self._stats.hero(hero, scope))
                 and stats.ban and stats.pick.value >= OFTEN]
        found.sort(key=lambda stats: (-stats.ban.value, stats.hero))
        return [Listed(stats.hero, stats.ban.value, share(stats.ban.value)) for stats in found
                if stats.ban.value]

    def _rising(self, scope: Scope) -> tuple[Listed, ...]:
        """Nothing without an earlier state of the same figures, and nothing chance explains."""
        changes = self._stats.changes(Measure.PICK, scope) or ()
        return tuple(
            Listed(change.hero, change.now.value, f"+{change.points * 100:.1f} points",
                   f"now {share(change.now.value)}")
            for change in changes if change.points >= RISE and change.clear is not False)[:SHOWN]

    def _warning(self, scope: Scope) -> str:
        fresh = self._stats.freshness(scope)
        return fresh.text + "." if fresh.past_season or fresh.age is not Age.CURRENT else ""

    # One hero

    def of(self, hero: str, group: str) -> HeroFacts:
        scope, stats = Scope(group), self._stats
        origin = stats.origin(scope) if stats else None
        found = stats.hero(hero, scope) if origin else None
        average = stats.average(scope) if origin else None
        # Only counted matches have pairings. Today that is the group of the top players; the
        # page names it, since these are not the matches of the player's league.
        pairs = next((one for one in dict.fromkeys((group, TOP)) if stats and (
            of := stats.origin(Scope(one))) and of.battles is not None), None)
        counted = stats.origin(Scope(pairs)) if pairs else None
        warnings = [f"{'Picks and bans' if one == group else 'Matches of top players'}: {said}"
                    for one in dict.fromkeys(filter(None, (origin and group, pairs)))
                    if (said := self._warning(Scope(one)))]
        often = self._popular(hero, group, pairs)
        answers = {
            question: {layer: found for layer, found in (
                (Layer.COUNTED, self._counted(question, hero, pairs)),
                (Layer.CHECKED, self._checked(question, hero)),
                (Layer.SKILLS, self._said(question, hero, often))) if found}
            for question in Question}
        changed = max((day for day in self._changes.get(hero, ()) for one in (origin, counted)
                       if one and one.since < day <= one.until), default=None)
        return HeroFacts(hero, group, origin, found, average.value if average else None,
                         counted, " ".join(warnings), answers, changed)

    def _popular(self, hero: str, *groups: str | None) -> list[str]:
        """All others, those one meets most often first."""
        order = [entry.hero for group in filter(None, groups) if self._stats
                 for entry in self._stats.ranking(Measure.PICK, Scope(group)) or ()]
        return [one for one in dict.fromkeys((*order, *self._names))
                if one != hero and one in self._names]

    def _counted(self, question: Question, hero: str, group: str | None) -> tuple[Answer, ...]:
        """Only what chance does not explain, twice: the result lies clearly beyond what both
        heroes' own results let expect, by the measure of the advice, and even the cautious end
        of its range is a win. A smaller defeat than usual beats nobody."""
        if group is None:
            return ()
        scope = Scope(group)
        average = self._stats.average(scope)
        middle = average.value if average else 0.5
        pairs = (self._stats.partners if question is Question.WITH else self._stats.matchups)(
            hero, scope)
        beaten = question is Question.BEATS
        found = [pair for pair in pairs if Observations.clear(pair) and (
            pair.gap < 0 and pair.win.interval[1] < middle if beaten
            else pair.gap > 0 and pair.win.interval[0] > middle)]
        found.sort(key=lambda pair: -abs(beyond_chance(pair)))
        return tuple(self._pair(pair, question) for pair in found)

    def _pair(self, pair: PairStats, question: Question) -> Answer:
        value, (low, high), sample = pair.win.value, pair.win.interval, pair.win.sample
        if question is Question.BEATS:  # the figures are of the hero of the page; turned round
            value, low, high = 1 - value, 1 - high, 1 - low
        who = {Question.BEATS: f"{self.name(pair.other)} against {self.name(pair.hero)}",
               Question.STRONG: f"{self.name(pair.hero)} against {self.name(pair.other)}",
               Question.WITH: f"Teams with {self.name(pair.hero)} and {self.name(pair.other)}",
               }[question]
        says = {Question.BEATS: "Won {}", Question.STRONG: "Lost {}",
                Question.WITH: "Won {} together"}[question]
        rest = f"{value:.0%} of {sample:,} matches"
        return Answer((pair.other,), says.format(rest), (
            f"{who}: won {value:.1%} of {sample:,} matches (95% range {low:.1%} to "
            f"{high:.1%}). That is {abs(pair.gap) * 100:.1f} points more than both heroes' own "
            "results let expect."))

    def _checked(self, question: Question, hero: str) -> tuple[Answer, ...]:
        """Never a proposal: `usable` entries only, as everywhere outside the review."""
        found = {Question.BEATS: lambda: self._book.counters_to(hero),
                 Question.STRONG: lambda: self._book.strong_against(hero),
                 Question.WITH: lambda: [*self._book.good_with(hero),
                                         *self._book.compositions([hero])]}[question]()
        return tuple(self._entry(item, question, hero) for item in found)

    def _entry(self, item: Item, question: Question, hero: str) -> Answer:
        entry = item.entry
        others = entry.against if question is Question.STRONG else item.partners(hero)
        sure = {Trust.VERIFIED: "Seen in the game", Trust.OFFICIAL: "By an official source",
                Trust.COMMUNITY: "By what players write", Trust.UNCERTAIN: "Uncertain"}
        again = "The game has changed since: check it again. " if item.check_again else ""
        also = [self.name(one) for one in entry.against
                if one != hero] if question is Question.BEATS else []
        with_ = [self.name(one) for one in item.partners(hero)
                 ] if question is Question.STRONG else []
        more = " ".join(filter(None, (
            again, f"Together with {', '.join(with_)}." if with_ else "",
            f"Also against {', '.join(also)}." if also else "", *entry.limits,
            f"{sure[item.trust]}, checked on {item.reviewed_on}.")))
        return Answer(tuple(others), ("Probably: " if again or item.trust is Trust.UNCERTAIN
                                        else "") + entry.claim, more.strip())

    def _said(self, question: Question, hero: str, others: Iterable[str]) -> tuple[Answer, ...]:
        skills = self._skills
        ask: Callable[[str], Iterable] = {
            Question.BEATS: lambda other: (skills.reacts(other, hero),),
            Question.STRONG: lambda other: (skills.reacts(hero, other),),
            Question.WITH: lambda other: (link for link in skills.beside(hero, other)
                                          if link.points > 0)}[question]
        found = [(link.points, Answer((other,), link.text, link.why))
                 for other in others for link in ask(other) if link is not None]
        found.sort(key=lambda entry: -entry[0])  # stays in the order of popularity
        once = {}  # two texts of one pair are one line
        for _, answer in found:
            before = once.get(answer.heroes)
            once[answer.heroes] = answer if before is None else Answer(
                answer.heroes, f"{before.says} {answer.says}", f"{before.more}\n{answer.more}")
        return tuple(once.values())


def figures(facts: HeroFacts) -> list[tuple[str, str]]:
    """The few numbers beside a hero: the value and what it is. Nothing that is unknown."""
    stats = facts.stats
    if stats is None:
        return []
    counted = stats.origin.battles is not None
    found = [(share(stats.pick.value), "of matches: picked" if counted else "picked")]
    if stats.preban:
        found.append((share(stats.preban.value), "of matches: pre-banned"))
    if stats.ban:
        found.append((share(stats.ban.value), "of its picks: banned"))
    if stats.win:
        found.append((share(stats.win.value), "won" + (
            f", average {facts.average:.1%}" if facts.average is not None else "")))
    return found


def remark(facts: HeroFacts, whose: str) -> str:
    """What has to be known to read the numbers rightly; mostly nothing."""
    stats, said = facts.stats, ""
    if facts.origin is not None:
        if stats is None:
            said = f"Hardly ever picked {whose}."
        elif stats.rare:
            said = "Hardly ever picked, so its wins and bans may be luck."
        elif stats.win is None and stats.played is not None:
            said = f"Only {stats.played:,} matches, too few to say how often it wins."
    if facts.changed:
        said += (f" The game changed this hero on {day_text(facts.changed)}: the figures mix "
                 "matches from before and after.")
    return said.strip()
