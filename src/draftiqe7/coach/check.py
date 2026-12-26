"""A second look at finished advice, before anybody reads it.

It holds every line against the state of the fight, the order of the turns, the skill texts and the
counted matches, and the lines against each other. What does not stand is changed or left out; the
log gets the rule that was broken and nothing about the player, the heroes or the draft.
"""

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from draftiqe7.coach.chain import opening
from draftiqe7.coach.evidence import MIN_BATTLES, Observations
from draftiqe7.coach.field import Field, Guards, Rule
from draftiqe7.coach.model import Basis, FightPlan, Point, Spot, Suggestion
from draftiqe7.coach.passives import attacks_all, when_attacked
from draftiqe7.coach.places import _read as named_places
from draftiqe7.coach.places import takes_the_front_away
from draftiqe7.coach.roles import opening_move
from draftiqe7.coach.turns import First, Turns
from draftiqe7.logging_setup import LOGGER_NAME

HALF = 0.5
CLOSE = 2  # so near behind, a hero with a reason comes before a first one without
FEEDS = 8  # a reaction of the whole other team to a hit
_PRAISE = ("does well against", "holds well against", "strong against", "holds against")

log = logging.getLogger(LOGGER_NAME)


@dataclass(frozen=True)
class Broken:
    """A rule of the check that a line did not keep."""

    rule: str
    part: str  # of the advice


class Checker:
    def __init__(self, seen: Observations, name: Callable[[str], str]) -> None:
        self._seen, self._name = seen, name
        self.broken: list[Broken] = []

    def _note(self, rule: str, part: str) -> None:
        self.broken.append(Broken(rule, part))
        log.info("The check of the advice changed a line: %s (%s)", rule, part)

    # The plan for the fight

    def plan(self, plan: FightPlan, field: Field, turns: Turns) -> FightPlan:
        """The same plan without what does not hold. It never adds a line of its own."""
        danger = self._kept(plan.danger, "danger", field)
        first = self._kept(plan.first, "first target", field)
        leave = tuple(filter(None, (self._kept(one, "leave alone", field) for one in plan.leave)))
        careful = tuple(filter(None, (self._kept(one, "careful", field) for one in plan.careful)))
        if first and self._out_of_reach(first, field, turns):
            self._note("a first target on whom hits do little", "first target")
            first = None
        if first and any(one.hero == first.hero for one in leave):
            self._note("a first target who is to be left alone", "first target")
            first = None
        told: set[str] = set()
        careful = tuple(one for one in careful if not (one.text in told or told.add(one.text)))
        return replace(
            plan, places=self._places(plan.places, field, frozenset(
                point.hero for point in (first, *careful) if point and point.later)),
            danger=danger, first=first,
            leave=leave, careful=careful, start=self._start(plan.start, leave, field, turns))

    def _kept(self, point: Point | None, part: str, field: Field) -> Point | None:
        if point is None or not point.text:
            return None
        if point.hero and point.hero not in field.heroes:
            self._note("a hero who does not fight", part)
            return None
        if self._overrated(point.text, point.hero, field):
            self._note("praised at half of the matches or less", part)
            return None
        if self._silenced(point, field):
            self._note("a passive the state of the fight forbids", part)
            return None
        return point

    def _overrated(self, text: str, about: str, field: Field) -> bool:
        """A line that says one hero does well against another who wins every second match."""
        if not any(words in text for words in _PRAISE):
            return False
        named = [hero for hero in field.heroes if field.heroes[hero].name in text or hero == about]
        return any(
            pair is not None and pair.win.sample >= MIN_BATTLES and pair.win.value <= HALF
            for one in named for other in named if one != other
            and field.own[one] != field.own[other] and self._doer(text, one, other, field)
            for pair in (self._seen.matchup(one, other, clear=False),))

    @staticmethod
    def _doer(text: str, one: str, other: str, field: Field) -> bool:
        """Whether the text praises `one` against `other`, and not the other way round."""
        said = next(words for words in _PRAISE if words in text)
        before, _, after = text.partition(said)
        first, second = field.heroes[one].name, field.heroes[other].name
        if after.startswith(" it"):  # the one named first is meant
            return -1 < before.find(second) < before.rfind(first)
        return first in before and second in after

    @staticmethod
    def _silenced(point: Point, field: Field) -> bool:
        """A line that warns of a counterattack nobody can make here."""
        return ("counterattack" in point.text and "cannot" not in point.text
                and "can keep" not in point.text and field.own.get(point.hero) is False
                and "counterattack of" not in point.text
                and field.forbidden(point.hero, Rule.COUNTER) is not None)

    @staticmethod
    def _out_of_reach(point: Point, field: Field, turns: Turns) -> bool:
        if field.own.get(point.hero, True) or "front hero" in point.text:
            return False
        sooner = turns.rival == point.hero and turns.first is First.THEY
        return any(guard.kind is not Guards.LESS and guard.start or guard.kind is Guards.LESS
                   and guard.percent >= 50 and (guard.start or sooner)
                   for guard in field.guards(point.hero))

    def _places(self, places: tuple[tuple[Spot, Point], ...], field: Field,
                later: frozenset[str] = frozenset()) -> tuple[tuple[Spot, Point], ...]:
        """A place against the words of the hero's own skill is never shown as good, and nobody
        the plan counts on later stands where a skill takes the foremost away."""
        found = []
        takes = next(filter(takes_the_front_away, field.theirs), None)
        front = next((point for spot, point in places if spot is Spot.FRONT), None)
        other = next((point for _, point in places if point.hero not in later), None)
        if takes and front and other and front.hero in later:
            self._note("somebody the plan counts on where a skill takes the foremost", "places")
            swap = {front.hero: Point(other.hero, f"easiest to spare, {takes.name} hits the front",
                                      True), other.hero: Point(front.hero, "")}
            places = tuple((spot, swap.get(point.hero, point)) for spot, point in places)
        for spot, point in places:
            hero = field.heroes.get(point.hero)
            wrong = next((says for says in named_places(hero) if says.own and says.spot is spot
                          and says.worth < 0), None) if hero else None
            if wrong and point.text != wrong.text:
                self._note("a place against the hero's own skill", "places")
                point = Point(point.hero, wrong.text, True, wrong.why)
            if spot is Spot.FRONT and "sturdy" in point.text and any(
                    map(takes_the_front_away, field.theirs)):
                self._note("sturdy in front of a skill that takes the foremost", "places")
                point = Point(point.hero, "")
            found.append((spot, point))
        return tuple(found)

    def _start(self, start: str, leave: Iterable[Point], field: Field, turns: Turns) -> str:
        """An opening that hits everybody also hits whoever is to be left alone. The opening
        stays, and its price is said."""
        if len(turns.mine) != 1 or turns.limited or turns.mine[0] not in field.heroes:
            return start
        hero = field.heroes[turns.mine[0]]
        slots = [step.slot for step in opening(hero).steps] or [
            move[0] for move in (opening_move(hero),) if move]
        if not slots or attacks_all(hero) not in slots:
            return start
        fed = [one.hero for one in leave if not field.own.get(one.hero, True) and any(
            reaction.weight >= FEEDS for reaction in when_attacked(
                field.heroes[one.hero], lambda fact, one=one.hero: field.happens(one, fact)))]
        if not fed or "also hits" in start:
            return start
        self._note("an opening against a warning of the same plan", "start")
        return f"{start} It also hits {self._name(fed[0])}, see above."

    # The heroes suggested

    def suggestions(self, found: tuple[Suggestion, ...]) -> tuple[Suggestion, ...]:
        """The first one has a reason of this draft, if anybody near it has. All stay: the player
        always gets five to choose from (F40)."""
        if not found:
            return found
        if not reasoned(found[0]) and (better := next((
                one for one in found[1:] if reasoned(one)
                and _behind(found[0], one) <= CLOSE), None)):
            self._note("a first suggestion without a skill or a match", "suggestions")
            found = (better, *(one for one in found if one is not better))
        return found


def _behind(first: Suggestion, other: Suggestion) -> float:
    """How far another one is behind the first, by what their list goes by. A point of win rate
    after thinking ahead is worth more than one of the first look."""
    if first.outlook and other.outlook:
        return 2 * (first.outlook.worth - other.outlook.worth)
    return first.total - other.total


def reasoned(one: Suggestion) -> bool:
    """Whether something of this draft speaks for it: an entry, a match, a skill, or a job in the
    team that its skills do and nobody else does yet."""
    return any(reason.basis in (Basis.REVIEWED, Basis.OBSERVED, Basis.SKILLS, Basis.FACT)
               and not reason.overall and (reason.points > 0 or reason.leads)
               for reason in one.reasons)
