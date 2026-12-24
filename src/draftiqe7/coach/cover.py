"""What my present team already does about each hero of the opponent.

A pick is for the whole team: an answer nobody gives yet is worth more than a third one to
the same hero. Nothing here is new evidence; it only looks at the usual kinds together.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from draftiqe7.coach.evidence import STEPS, WEIGHT, Library, Observations, steps, tempered
from draftiqe7.coach.table import Table
from draftiqe7.draft.state import Side
from draftiqe7.knowledge.entries import Confidence, Kind

CLEARLY = STEPS[1][1]  # points from which one hero counts as beating another for sure
OPEN_THREAT = 2  # points for the first answer to a hero who beats several of mine


@dataclass(frozen=True)
class Held:
    """How well the team stands against one enemy."""

    enemy: str
    answers: tuple[tuple[int, str], ...]  # my heroes who answer it, the best first
    beats: tuple[str, ...]  # my heroes whom it clearly beats

    @property
    def best(self) -> int:
        return self.answers[0][0] if self.answers else 0

    @property
    def open_threat(self) -> bool:
        return not self.answers and len(self.beats) > 1


class Cover:
    def __init__(self, table: Table, library: Library, seen: Observations) -> None:
        self._library, self._seen = library, seen
        self._mine, self._theirs = table.picks[Side.MINE], table.picks[Side.THEIRS]
        self._safe = table.draft.protected(Side.MINE)
        self.held = {enemy: self._stand(enemy) for enemy in self._theirs}
        only = [held.answers[0][1] for held in self.held.values() if len(held.answers) == 1]
        # Heroes who are the one answer to several enemies: losing one of them opens it all.
        self.props = {hero for hero in only if only.count(hero) > 1 and hero not in self._safe}

    def _reviewed(self, hero: str, other: str, team: Iterable[str]) -> int:
        """The best entry by which this hero of a team counters the other one."""
        team = {hero, *team}
        return max((tempered(item, self._seen, other)[0]
                    for item in self._library.does.get(hero, ())
                    if item.entry.kind is Kind.COUNTER and other in item.entry.against
                    and team.issuperset(item.entry.heroes)), default=0)

    def _observed(self, hero: str, other: str) -> int:
        pair = self._seen.matchup(hero, other)
        return steps(self._seen.effect(pair)) if pair else 0

    def beaten_by(self, hero: str) -> list[str]:
        """The enemies who clearly beat this hero."""
        return [enemy for enemy in self._theirs if self._observed(hero, enemy) <= -CLEARLY
                or self._reviewed(enemy, hero, self._theirs) >= WEIGHT[Confidence.MEDIUM]]

    def answer(self, hero: str, enemy: str) -> int:
        """How well one hero answers one enemy: the better of what is reviewed and observed."""
        return max(self._reviewed(hero, enemy, self._mine), self._observed(hero, enemy), 0)

    def _stand(self, enemy: str) -> Held:
        answers = []
        for hero in self._mine:
            value = self.answer(hero, enemy)
            if value and any(other != enemy for other in self.beaten_by(hero)):
                value //= 2  # it has somebody else to fear
            if value > 1:  # an uncertain entry alone closes nothing
                answers.append((value, hero))
        return Held(enemy, tuple(sorted(answers, reverse=True)), tuple(
            hero for hero in self._mine if enemy in self.beaten_by(hero)))

    def share(self, hero: str, enemy: str) -> float:
        """The part of a new answer that the team does not have yet, from 0 to 1.

        Whatever is better than the present answer counts. Of the rest half, because the
        opponent bans one of my five at the end; three quarters if that hero is the only
        answer to several enemies; a quarter if the answer is protected or there are two.
        """
        held, value = self.held[enemy], self.answer(hero, enemy)
        if not held.answers or not value:
            return 1.0
        added = max(0, value - held.best)
        only = held.answers[0][1]
        spare = (1 / 4 if len(held.answers) > 1 or only in self._safe
                 else 3 / 4 if only in self.props else 1 / 2)
        return (added + spare * (value - added)) / value
