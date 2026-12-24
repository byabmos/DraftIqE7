"""Do the coach's first suggestions do better than simple choices? A check, not a proof.

    python tools/check_advice.py DATA_FOLDER [--drafts 300] [--group top]

DATA_FOLDER is a user data folder with collected statistics and hero data. In simulated
drafts the first suggestion, made from statistics alone, is held against the most picked and
a random eligible hero, in exactly the same situations.

Judging a choice by the figures it was made from would only show that the coach can read. So
the evidence is split: choose by matchups and judge by teammates, and the other way round.
Both parts were counted in the same matches, so they are separate figures but not separate
games, and no simulated draft was ever played. Only new matches could prove more wins.
"""

import argparse
import random
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from statistics import fmean, stdev

from draftiqe7.coach.engine import Coach
from draftiqe7.coach.evidence import MIN_BATTLES, STEPS, Observations, beyond_chance
from draftiqe7.coach.model import Situation
from draftiqe7.draft.choices import next_target
from draftiqe7.draft.rules import current_rules
from draftiqe7.draft.state import Action, Draft, Kind, Side
from draftiqe7.models.hero import HeroCatalog, load_hero_database
from draftiqe7.models.rta_stats import StatsSnapshot
from draftiqe7.roster import Readiness, RosterEntry
from draftiqe7.stats.book import Measure, PairStats, Scope, StatsBook
from draftiqe7.stats.store import StatsStore

OURS, PICKED, RANDOM = CHOICES = ("our first suggestion", "the most picked", "a random one")
MATCHUPS, TEAMMATES = "enemies", "partners"  # the names of the two tables
SPLITS = (("Choose by matchups, judge by teammates", (MATCHUPS,), (TEAMMATES,)),
          ("Choose by teammates, judge by matchups", (TEAMMATES,), (MATCHUPS,)),
          ("Circular, for comparison only: choose and judge by both",
           (MATCHUPS, TEAMMATES), (MATCHUPS, TEAMMATES)))


CLEAR = STEPS[-1][0]  # from this effect on a matchup counts


class OneSnapshot:
    """What StatsBook asks of a store, for a single snapshot kept in memory."""

    def __init__(self, snapshot: StatsSnapshot) -> None:
        self._snapshot, self.problems = snapshot, {}

    def days(self):
        return {(self._snapshot.group, self._snapshot.season_code): [self._snapshot.until]}

    def newest(self, group: str, season: str) -> StatsSnapshot:
        return self._snapshot

    def history(self, group: str, season: str) -> list[StatsSnapshot]:
        return [self._snapshot]


@dataclass
class Duel:
    """Our suggestion against one other choice, wherever the figures know both.

    One value per draft, so that steps of one draft are not taken for independent.
    """

    effects: list[tuple[float, float]] = field(default_factory=list)  # ours, the other's
    wins: list[tuple[float, float]] = field(default_factory=list)
    picks: list[int] = field(default_factory=lambda: [0, 0, 0])  # better, equal, worse

    @staticmethod
    def _apart(values: list[tuple[float, float]]) -> tuple[float, float]:
        apart = [ours - other for ours, other in values]
        return fmean(apart), 1.96 * stdev(apart) / len(apart) ** 0.5 if apart[1:] else 0.0

    def text(self, choice: str) -> str:
        if not self.effects:
            return f"  against {choice}: no picks to compare"
        (gap, error), (won, spread) = self._apart(self.effects), self._apart(self.wins)
        ours, other = (fmean(side) for side in zip(*self.effects, strict=True))
        better, same, worse = self.picks
        return (f"  against {choice}, {sum(self.picks)} picks in {len(self.effects)} drafts:\n"
                f"    points beyond chance {ours:+.2f} and {other:+.2f}, apart {gap:+.2f} ± "
                f"{error:.2f}; win rate apart {won:+.1%} ± {spread:.1%}\n"
                f"    better in {better}, equal in {same}, worse in {worse}")


@dataclass
class Tally:
    against: dict[str, Duel] = field(default_factory=lambda: {c: Duel() for c in CHOICES[1:]})
    picks: int = 0
    silent: int = 0  # picks without a suggestion

    def text(self) -> str:
        return "\n".join((
            f"  A suggestion for {self.picks - self.silent} of {self.picks} picks.",
            *(duel.text(choice) for choice, duel in self.against.items())))


def _book(snapshot: StatsSnapshot, keep: Sequence[str]) -> StatsBook:
    empty = {name: {} for name in (MATCHUPS, TEAMMATES) if name not in keep}
    return StatsBook(OneSnapshot(replace(snapshot, **empty)), lambda: snapshot.until)


def _roster(chance: random.Random, often: list[str]) -> dict[str, RosterEntry]:
    """Most of a real roster is what many people use: two thirds from the 75 most picked."""
    size = chance.randint(40, 80)
    ready = chance.sample(often[:75], min(75, len(often), size * 2 // 3))
    ready += chance.sample(often[75:], min(len(often[75:]), size - len(ready)))
    return {hero: RosterEntry(hero, Readiness.READY) for hero in ready}


class Judge:
    """What the figures say about a hero in a situation: the mean over the heroes there."""

    def __init__(self, book: StatsBook, scope: Scope, by: Sequence[str]) -> None:
        self._book, self._scope, self._by = book, scope, by

    def pairs(self, hero: str, draft: Draft) -> list[PairStats]:
        found = []
        if MATCHUPS in self._by:
            found += [self._book.matchup(hero, enemy, self._scope)
                      for enemy in draft.picks(Side.THEIRS)]
        if TEAMMATES in self._by:
            found += [self._book.pair(hero, ally, self._scope) for ally in draft.picks(Side.MINE)]
        return [pair for pair in found if pair and pair.win.sample >= MIN_BATTLES]


def simulate(catalog: HeroCatalog, snapshot: StatsSnapshot, choose: Sequence[str],
             judge_by: Sequence[str], drafts: int, seed: int = 1) -> Tally:
    scope, chance, tally = Scope(snapshot.group), random.Random(seed), Tally()
    coach = Coach(catalog, None, _book(snapshot, choose))
    judge = Judge(_book(snapshot, judge_by), scope, judge_by)
    rates = {share.hero: share.figure.value for share in _book(snapshot, ()).ranking(
        Measure.PICK, scope) if share.hero in catalog.ids()}
    often = sorted(rates, key=rates.__getitem__, reverse=True)
    for number in range(drafts):
        roster = _roster(chance, often)
        draft = Draft(current_rules(), list(Side)[number % 2])
        # A third of the drafts goes on with each choice, so none makes all the situations.
        leads = CHOICES[number // 2 % 3]
        found: dict[str, list[tuple[float, float, float, float]]] = {c: [] for c in CHOICES[1:]}
        while (target := next_target(draft)) and target.kind is not Kind.FINAL_BAN:
            mine = target.kind is Kind.PICK and target.side is Side.MINE
            legal = draft.legal(target.kind, target.side, sorted(roster if mine else rates))
            taken = chance.choices(legal, [rates[hero] for hero in legal])[0]
            if mine:
                advice = coach.advise(Situation(draft, roster, group=snapshot.group))
                chosen = {PICKED: max(legal, key=rates.__getitem__), RANDOM: chance.choice(legal)}
                tally.picks += 1
                if advice.suggestions:
                    chosen[OURS] = advice.suggestions[0].hero
                    _compare(tally, judge, draft, chosen, found)
                else:
                    tally.silent += 1
                taken = chosen.get(leads, chosen[PICKED])
            draft = draft.add(Action(target.kind, target.side, taken))
        for choice, values in found.items():
            if values:
                ours, other, won, others_won = (fmean(column) for column in zip(
                    *values, strict=True))
                tally.against[choice].effects.append((ours, other))
                tally.against[choice].wins.append((won, others_won))
    return tally


def _compare(tally: Tally, judge: Judge, draft: Draft, chosen: dict[str, str],
             found: dict[str, list[tuple[float, float, float, float]]]) -> None:
    ours = judge.pairs(chosen[OURS], draft)
    for choice, duel in tally.against.items():
        other = judge.pairs(chosen[choice], draft)
        if ours and other:
            a, b = (fmean(map(beyond_chance, pairs)) for pairs in (ours, other))
            duel.picks[0 if a > b else 1 if a == b else 2] += 1
            found[choice].append((a, b, *(fmean(pair.win.value for pair in pairs)
                                          for pairs in (ours, other))))


def whole_teams(catalog: HeroCatalog, snapshot: StatsSnapshot, drafts: int, seed: int = 1
                ) -> dict[str, list[float]]:
    """Five picks by one kind of choice alone, against the same opponents' habits.

    Per draft: their heroes with a clear answer in my team, their heroes who clearly beat most
    of mine, those who clearly lose to most of mine, and all clearly won and lost matchups.
    Chosen and judged by the same figures, so this shows how a team is put together, not that
    it wins.
    """
    book, scope = _book(snapshot, (MATCHUPS, TEAMMATES)), Scope(snapshot.group)
    coach, seen = Coach(catalog, None, book), Observations(book, snapshot.group, {})
    rates = {share.hero: share.figure.value for share in book.ranking(Measure.PICK, scope)
             if share.hero in catalog.ids()}
    result = {}
    for choice in CHOICES:
        rows = []
        for number in range(drafts):
            chance = random.Random(f"{seed}-{number}")  # the same rosters for every choice
            roster = _roster(chance, sorted(rates, key=rates.__getitem__, reverse=True))
            draft = Draft(current_rules(), list(Side)[number % 2])
            while (target := next_target(draft)) and target.kind is not Kind.FINAL_BAN:
                mine = target.kind is Kind.PICK and target.side is Side.MINE
                legal = draft.legal(target.kind, target.side, sorted(roster if mine else rates))
                taken = chance.choices(legal, [rates[hero] for hero in legal])[0]
                if mine and choice != RANDOM:
                    taken = max(legal, key=rates.__getitem__)
                    if choice == OURS and (found := coach.advise(Situation(
                            draft, roster, group=snapshot.group)).suggestions):
                        taken = found[0].hero
                elif mine:
                    taken = chance.choice(legal)
                draft = draft.add(Action(target.kind, target.side, taken))
            clear = {enemy: [seen.effect(pair) if (pair := seen.matchup(hero, enemy)) else 0.0
                             for hero in draft.picks(Side.MINE)]
                     for enemy in draft.picks(Side.THEIRS)}
            won = [sum(effect >= CLEAR for effect in row) for row in clear.values()]
            lost = [sum(effect <= -CLEAR for effect in row) for row in clear.values()]
            rows.append((sum(n > 0 for n in won), sum(n > 2 for n in lost),
                         sum(n > 2 for n in won), sum(won), sum(lost)))
        result[choice] = [fmean(column) for column in zip(*rows, strict=True)]
    return result


def teams_text(found: dict[str, list[float]]) -> str:
    return "\n".join(
        f"  {choice:21} answers {row[0]:.2f} of their five; {row[1]:.2f} beat most of mine, "
        f"{row[2]:.2f} lose to most of mine; {row[3]:.1f} matchups clearly won, {row[4]:.1f} lost"
        for choice, row in found.items())


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--drafts", type=int, default=300)
    parser.add_argument("--group", default="top")
    given = parser.parse_args(arguments)
    catalog, _ = load_hero_database(given.folder)
    store = StatsStore(given.folder)
    snapshots = [snapshot for group, season in store.days() if group == given.group
                 and (snapshot := store.newest(group, season)) and snapshot.enemies]
    if not catalog.heroes or not snapshots:
        print("This needs hero data and counted pairings of the group in that folder.")
        return 1
    snapshot = max(snapshots, key=lambda s: s.until)
    print(f"{snapshot.players}, until {snapshot.until}, {snapshot.battles:,} battles")
    for title, choose, judge_by in SPLITS:
        print(f"\n{title}\n{simulate(catalog, snapshot, choose, judge_by, given.drafts).text()}")
    print("\nWhole teams of five, chosen and judged by the same figures\n"
          f"{teams_text(whole_teams(catalog, snapshot, given.drafts // 3))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
