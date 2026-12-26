"""Two questions about the coach's thinking, asked many times. A check, not a proof.

    python tools/check_thinking.py front DATA_FOLDER [--fights 260] [--seed 7]
    python tools/check_thinking.py deals DATA_FOLDER [--drafts 10] [--deals 5] [--seed 7]

DATA_FOLDER is a user data folder with collected statistics and hero data. Nothing in it is changed.

front: in made-up fights against a skill that takes the foremost, how often does the hero stand
there whom the other three would miss most by the counted matches, or whom the plan itself names
for later? The teams are drawn by how often top players pick the heroes.
deals: with other chances of the same kind, does the first suggestion stay the same, or was it
called close both times?
"""

import argparse
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from draftiqe7.coach import plays  # noqa: E402
from draftiqe7.coach.engine import Coach  # noqa: E402
from draftiqe7.coach.model import Situation, Spot  # noqa: E402
from draftiqe7.coach.places import takes_the_front_away  # noqa: E402
from draftiqe7.draft.rules import current_rules  # noqa: E402
from draftiqe7.draft.state import Action, Draft, Kind, Side  # noqa: E402
from draftiqe7.models.hero import load_hero_database  # noqa: E402
from draftiqe7.models.rta_stats import TOP  # noqa: E402
from draftiqe7.roster import Readiness, RosterEntry  # noqa: E402
from draftiqe7.stats.book import StatsBook  # noqa: E402
from draftiqe7.stats.store import StatsStore  # noqa: E402

OFTEN = 60  # the most picked heroes, from whom the teams are drawn


class Bench:
    def __init__(self, folder: Path) -> None:
        catalog, problem = load_hero_database(folder)
        if catalog is None:
            sys.exit(f"No hero data: {problem}")
        self.coach = Coach(catalog, None, StatsBook(StatsStore(folder)))
        self.name = {hero.id: hero.name for hero in catalog.heroes}
        self.hero = {hero.id: hero for hero in catalog.heroes}
        self.seen = self.coach._observations(TOP)
        if not self.seen.pairings:
            sys.exit("This needs the counted matches of the top players in that folder.")
        self.pool = {hero: self.seen.hero(hero).pick.value for hero in self.seen.popular(OFTEN)}
        self.roster = {hero: RosterEntry(hero, Readiness.READY) for hero in self.pool}

    def drawn(self, rng: random.Random, many: int, gone: set[str]) -> list[str]:
        found: list[str] = []
        while len(found) < many:
            left = [hero for hero in self.pool if hero not in gone and hero not in found]
            found += rng.choices(left, [self.pool[hero] for hero in left])
        return found

    def begun(self, rng: random.Random, first: Side, spared: set[str] = frozenset()) -> Draft:
        """After the pre-bans: each side bans two of those that are banned most."""
        draft = Draft(current_rules(), first)
        often = [hero for hero, _ in self.seen.pre_bans() if hero not in spared][:8]
        for side, hero in zip((Side.MINE, Side.MINE, Side.THEIRS, Side.THEIRS),
                              rng.sample(often, 4), strict=True):
            draft = draft.add(Action(Kind.PRE_BAN, side, hero))
        return draft

    def picked(self, rng: random.Random, draft: Draft, hero: str = "") -> Draft:
        """With one more pick, drawn if it is not given."""
        gone = {action.hero for action in draft.actions}
        return draft.add(Action(Kind.PICK, draft.turn().side,
                                hero or self.drawn(rng, 1, gone)[0]))

    def ask(self, draft: Draft):
        situation = Situation(draft, self.roster, group=TOP)
        return situation, self.coach.advise(situation)


def front(bench: Bench, fights: int, seed: int) -> None:
    takers = [hero for hero, one in bench.hero.items() if takes_the_front_away(one)]
    if not takers:
        sys.exit("No hero in this data takes the foremost away.")
    rng, strength = random.Random(seed), bench.coach._strength(TOP)
    there, stood, missed, later = Counter(), Counter(), 0, 0
    for _ in range(fights):
        taker = rng.choice(takers)
        draft = bench.picked(rng, bench.begun(rng, Side.THEIRS, {taker}), taker)
        while draft.turn().kind is Kind.PICK:
            draft = bench.picked(rng, draft)
        mine, theirs = draft.picks(Side.MINE), draft.picks(Side.THEIRS)
        for side, hero in ((Side.MINE, theirs[4]), (Side.THEIRS, mine[4])):
            draft = draft.add(Action(Kind.FINAL_BAN, side, hero))
        plan, four, others = bench.ask(draft)[1].fight, list(mine[:4]), list(theirs[:4])
        first = dict(plan.places)[Spot.FRONT].hero
        whole = strength.value(four, others)
        loss = {hero: whole - strength.value([one for one in four if one != hero], others)
                for hero in four}
        there.update(four)
        stood[first] += 1
        missed += first == max(four, key=loss.get)
        later += any(point.later and point.hero == first for point in (
            plan.first, *plan.careful) if point)
    print(f"{fights} fights. In front stood the one the others would miss most by the counted "
          f"matches {missed} times ({missed / fights:.1%}), and somebody the plan names for later "
          f"{later} times.")
    for hero, many in there.most_common(25):
        print(f"  {bench.name[hero]:32}{stood[hero]:4} of {many:4}  {stood[hero] / many:.0%}")


def deals(bench: Bench, drafts: int, times: int, seed: int) -> None:
    dealt, steps = plays.dealt.__wrapped__, []
    for number in range(drafts):
        rng = random.Random(seed + number)
        draft = bench.begun(rng, rng.choice(tuple(Side)))
        for _ in range(rng.randrange(9)):
            draft = bench.picked(rng, draft)
        while draft.turn().side is not Side.MINE:
            draft = bench.picked(rng, draft)
        steps.append(draft)

    def first(draft: Draft) -> tuple[str, bool]:
        advice = bench.coach.think(*bench.ask(draft))
        return advice.suggestions[0].hero, advice.close

    was, same, close = [first(draft) for draft in steps], 0, 0
    for deal in range(1, times + 1):
        plays.dealt = lambda number, hero, deal=deal: dealt(number + 100_000 * deal, hero)
        for (hero, near), draft in zip(was, steps, strict=True):
            now, also = first(draft)
            same += now == hero
            close += now != hero and near and also
    every = times * len(steps)
    print(f"{every} other deals: the same first hero in {same / every:.0%}, another one but both "
          f"times called close in {close / every:.0%}. Close in {sum(n for _, n in was)} of "
          f"{len(was)} steps.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("question", choices=("front", "deals"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fights", type=int, default=260)
    parser.add_argument("--drafts", type=int, default=10)
    parser.add_argument("--deals", type=int, default=5)
    parser.add_argument("--seed", type=int, default=7)
    asked = parser.parse_args()
    bench = Bench(asked.folder)
    if asked.question == "front":
        front(bench, asked.fights, asked.seed)
    else:
        deals(bench, asked.drafts, asked.deals, asked.seed)


if __name__ == "__main__":
    main()
