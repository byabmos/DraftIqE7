"""Thinking a draft through to its end, for the few heroes that come into question.

Each of them is entered in thought, and the draft is played on many times (plays.py): the opponent
mostly takes what is often picked and good, I take what adds most, and each side bans. What is
left, four against four, is what the pick is worth, on average over what may happen and no promise.
All meet the same chances. The best few are played on until the first is clearly ahead or it has
to be called close. Of two picks in one turn a hero counts with the best partner still to be had.

A team is judged by what was counted (strength.py), with my own Speeds in it (pace.py).
docs/thinking.md says how that was checked.
"""

import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from itertools import combinations
from statistics import stdev

from draftiqe7.coach.evidence import MIN_BATTLES, STRONG, Observations, fitted, listed, warned
from draftiqe7.coach.field import heals_or_cleanses
from draftiqe7.coach.model import Basis, Outlook, Reason, Suggestion
from draftiqe7.coach.pace import Pace
from draftiqe7.coach.picks import late_pick
from draftiqe7.coach.places import Needs, missed, takes_the_front_away
from draftiqe7.coach.plays import Plays, Tally
from draftiqe7.coach.roles import Role, opening_move
from draftiqe7.coach.shape import Roles
from draftiqe7.coach.strength import Strength
from draftiqe7.coach.table import Table
from draftiqe7.draft.state import Side

MINE, THEIRS = Side.MINE, Side.THEIRS
CANDIDATES = 12  # who is thought through
CHOICE = 40  # of the most picked heroes, who the opponent is taken to choose from
TOGETHER = 14  # of whom all pairs are tried, for two picks in one turn
# How often a draft is played on: at first a little for many, then more for the better ones, and in
# the end as often as it takes for the best few.
GLANCE, PLAYS, MOST_PLAYS = 8, 32, 256
BETTER, FINAL = 18, 4  # how many of them those are
CLEARLY = 2.5  # how many times its own uncertainty a lead has to be, so that it is no luck
CLOSE = 2.0  # points of win rate: nearer than this two heroes are equal as far as anybody knows
FRONT = 1.0  # what the four lose if a skill takes the foremost, whom nobody can be spared
BUDGET = 1.0  # seconds; on a slow PC the last ones are then not thought through
KEPT_BACK = 0.4  # of these, for looking at the better ones more closely
TELLING = 2.0  # points of win rate an answer has to cost before it is named
ADDS = 1.0  # points of win rate beside the present picks, from which a hero is no general choice
COMES = 0.2  # and in what part of the plays it has to come
NEARLY_ALWAYS = 0.6  # who is picked so often where nobody bans him has to be reckoned with
# Who is the very first pick in fewer of its picks than this practically never opens a draft, and
# what that costs then: the answer to it is free, and its figures come from later picks.
NEVER_OPENS, OPENED_ANYWAY = 0.003, 5.0


class Cancelled(Exception):
    """The draft went on, so nobody waits for this answer any more."""


@dataclass
class _Entry:
    """One way to use this turn: a hero, and whom I take right after it."""

    heroes: tuple[str, ...]  # in the order to enter them
    extra: float  # what the library and the player add, and what it costs to open with it
    tally: Tally
    state: object = None  # the draft with them in it
    front: float = 0.0

    @property
    def worth(self) -> float:
        return self.tally.mean + self.extra - self.front


@dataclass(frozen=True)
class Thought:
    """What came of it."""

    outlooks: Mapping[str, Outlook]
    order: tuple[str, ...]  # the heroes, the best first; two of one turn as they are entered
    close: bool = False  # the first is no better than another one, as far as anybody can tell
    pair: bool = False  # the first two are meant for this turn


class Ahead:
    def __init__(self, table: Table, seen: Observations, roles: Roles,
                 strength: Strength | None = None,
                 cancelled: Callable[[], bool] = lambda: False, budget: float = BUDGET) -> None:
        self._table, self._seen, self._roles = table, seen, roles
        self._strength = strength or Strength(seen, roles)
        self._cancelled, self._until = cancelled, time.perf_counter() + budget
        self._sides = list(table.open_places())
        protected = table.draft.rules["protected_picks"].value or []
        self._safe = [place - 1 for place in protected]
        roster = table.situation.roster
        self.pace = Pace(self._strength, roles, table.builds, {
            hero: entry.speed for hero, entry in roster.items()})

    @cached_property
    def _popular(self) -> list[str]:
        """Whom the opponent may still take."""
        return [hero for hero in self._seen.popular(2 * CHOICE)
                if self._table.free(THEIRS, hero)][:CHOICE]

    @cached_property
    def _plays(self) -> Plays:
        return Plays(self._strength, self.pace, self._seen, self._table.candidates(),
                     self._popular, self._safe)

    @cached_property
    def _root(self):
        return self._plays.start(self._table.picks[MINE], self._table.picks[THEIRS])

    def quick(self) -> Mapping[str, float]:
        """What everybody free would add at this moment, to find who is worth thinking about."""
        return dict(zip(self._plays.own, self._root.gains, strict=True))

    # What is tried

    @cached_property
    def _together(self) -> bool:
        """Whether this turn has two picks of mine."""
        return self._sides[:2] == [MINE, MINE]

    @cached_property
    def _protects(self) -> bool:
        """Whether one of these two, but not both, gets Ban Protection."""
        place = len(self._table.picks[MINE])
        return self._together and (place in self._safe) != (place + 1 in self._safe)

    def _entries(self, candidates: Sequence[str], extra: Mapping[str, float]
                 ) -> Iterator[tuple[str, ...]]:
        """The ways to use this turn, the best guess first."""
        if not self._together:
            yield from ((hero,) for hero in candidates)
            return
        # All pairs of the best: the nearest partner is seldom the best one, since the opponent
        # answers both. In which order they are entered matters only for Ban Protection. First the
        # one the opponent would rather ban in the safe place; for the best few both are tried.
        quick = self.quick()
        adds = {hero: quick[hero] + extra.get(hero, 0.0) for hero in quick}
        more = sorted(adds, key=lambda hero: (-adds[hero], hero))
        heroes = list(dict.fromkeys([*candidates, *more]))[:TOGETHER]
        pairs = sorted(combinations(heroes, 2), key=lambda pair: (
            -adds[pair[0]] - adds[pair[1]] - self.pace.pair(*pair), pair))
        yield from (self._ordered(pair, adds) for pair in pairs)

    def _ordered(self, pair: tuple[str, str], adds: Mapping[str, float]) -> tuple[str, str]:
        first, second = sorted(pair, key=lambda hero: (-adds[hero], hero))
        if self._protects and len(self._table.picks[MINE]) not in self._safe:
            return second, first
        return first, second

    def _entry(self, heroes: tuple[str, ...], extra: Mapping[str, float]) -> _Entry:
        state = self._root.copy()
        for hero in heroes:
            self._plays.take(state, MINE, hero)
        return _Entry(heroes, sum(extra.get(hero, 0.0) for hero in heroes) - self._opens(
            heroes[0]), Tally(), state)

    def _opens(self, hero: str) -> float:
        if self._table.picks[MINE] or self._table.picks[THEIRS]:
            return 0.0
        stats = self._seen.hero(hero)
        if stats is None or stats.first is None or not stats.pick.value or not stats.pick.sample:
            return 0.0
        return OPENED_ANYWAY * (stats.first.value / stats.pick.value < NEVER_OPENS)

    def _play(self, entry: _Entry, first: int, last: int) -> None:
        """Play this one on, from one number of play to another."""
        plays, tally = self._plays, entry.tally
        sides = self._sides[len(entry.heroes):] if self._sides[:1] == [MINE] else (
            self._without_mine(len(entry.heroes)))
        already = len(self._table.picks[THEIRS])
        for number in range(first, last if sides else min(last, 1)):
            state = plays.on(entry.state.copy(), sides, number)
            worth, lost, _ = plays.end(state)
            tally.worth.append(worth)
            for enemy in state.theirs[already:]:
                tally.met[enemy] = tally.met.get(enemy, 0) + 1
            tally.lost[lost] = tally.lost.get(lost, 0) + 1

    def _without_mine(self, picks: int) -> list[Side]:
        """While the opponent still picks: his picks come, and mine is the one thought about."""
        sides = list(self._sides)
        for _ in range(picks):
            if MINE in sides:
                sides.remove(MINE)
        return sides

    # Thinking

    def think(self, candidates: Sequence[str], extra: Mapping[str, float] | None = None
              ) -> Thought:
        """The candidates, the best guess first, each played on. `extra`: what counts for a hero
        beside the matches, a point as a point of win rate. Stops when the time is up."""
        extra = extra or {}
        entries: list[_Entry] = []
        tried = list(self._entries(candidates, extra))
        glance = GLANCE if len(tried) > BETTER else PLAYS
        for heroes in tried:
            if entries and time.perf_counter() > self._until - KEPT_BACK:
                break
            self._pause()
            entry = self._entry(heroes, extra)
            self._play(entry, 0, glance)
            entries.append(entry)
        best = sorted(entries, key=self._rank)[:BETTER]
        for entry in best:
            if glance < PLAYS and self._sides[len(entry.heroes):] and (
                    time.perf_counter() < self._until):
                self._pause()
                self._play(entry, len(entry.tally.worth), PLAYS)
            entry.front = self._front(entry)
        best = sorted(best, key=self._rank)[:FINAL]
        if self._protects:  # and the other way round
            for entry in list(best):
                if time.perf_counter() > self._until:
                    break
                turned = self._entry(entry.heroes[::-1], extra)
                self._pause()
                self._play(turned, 0, max(len(one.tally.worth) for one in best))
                turned.front = entry.front
                best.append(turned)
            entries += best[FINAL:]
            best = sorted(best, key=self._rank)[:FINAL]
        done = PLAYS
        while (len(best) > 1 and self._sides[len(best[0].heroes):] and done < MOST_PLAYS
               and time.perf_counter() < self._until and not self._settled(best)):
            for entry in best:
                self._pause()
                self._play(entry, len(entry.tally.worth), done + PLAYS)
            done += PLAYS
        return self._thought(entries, best)

    def _pause(self) -> None:
        if self._cancelled():
            raise Cancelled

    @staticmethod
    def _settled(best: list[_Entry]) -> bool:
        """Whether the first is ahead of each other one by more than luck can explain."""
        first = max(best, key=lambda entry: entry.worth)
        for other in best:
            if other is first:
                continue
            apart = [a - b for a, b in zip(
                first.tally.worth, other.tally.worth, strict=False)]
            # Two mirrored plays are one: what is left of the luck is in their average.
            halves = [(a + b) / 2 for a, b in zip(apart[::2], apart[1::2], strict=False)]
            if len(halves) < 2:
                continue
            if first.worth - other.worth < CLEARLY * stdev(halves) / len(halves) ** 0.5:
                return False
        return True

    def _rank(self, entry: _Entry) -> tuple:
        return -entry.worth, entry.heroes

    def risky(self, hero: str) -> str:
        """The enemy who clearly beats this hero and is there, or will nearly surely come."""
        seen, table = self._seen, self._table
        found = [enemy for enemy in table.picks[THEIRS] if seen.beaten(hero, enemy)]
        if table.places[THEIRS]:
            found += [enemy for enemy in self._popular[:CHOICE // 2]
                      if seen.opened(enemy) >= NEARLY_ALWAYS and seen.beaten(hero, enemy)]
        return found[0] if found else ""

    def beaten(self, hero: str) -> bool:
        """Whether somebody who is already there clearly beats it."""
        return any(self._seen.beaten(hero, enemy) for enemy in self._table.picks[THEIRS])

    def _thought(self, entries: list[_Entry], best: list[_Entry]) -> Thought:
        """Of those as good as the first, whoever nobody clearly beats comes first. At my last
        two picks somebody who is already there weighs more than who may come."""
        lead = max(entry.worth for entry in best)
        near = [entry for entry in best if entry.worth > lead - CLOSE]
        late = late_pick(self._table)
        first = min(near, key=lambda entry: (
            late and sum(map(self.beaten, entry.heroes)),
            sum(bool(self.risky(hero)) for hero in entry.heroes), *self._rank(entry)))
        of: dict[str, _Entry] = {}
        for entry in [first, *sorted(entries, key=self._rank)]:
            for hero in entry.heroes:
                of.setdefault(hero, entry)
        rest = [hero for entry in sorted(entries, key=self._rank) for hero in entry.heroes]
        order = tuple(dict.fromkeys((*first.heroes, *rest)))
        others = [entry for entry in best if set(entry.heroes) != set(first.heroes)]
        return Thought({hero: self._outlook(hero, of[hero]) for hero in order}, order, any(
            first.worth - entry.worth < CLOSE for entry in others), len(first.heroes) > 1)

    def _outlook(self, hero: str, entry: _Entry) -> Outlook:
        tally, every = entry.tally, len(entry.tally.worth)
        answer, cost = "", 0.0
        for enemy, often in sorted(tally.met.items()):
            loses = -self._strength.gap(hero, enemy)
            if loses >= TELLING and often >= COMES * every and often * loses > cost:
                answer, cost = enemy, often * loses
        mine = (*self._table.picks[MINE], *entry.heroes)
        whole = len(mine) == self._table.draft.rules.team_size
        lost = max(sorted(tally.lost), key=tally.lost.get) if whole else ""
        return Outlook(hero, round(entry.worth, 2), answer, round(cost / every, 1), lost,
                       tuple(one for one in mine if one != lost) if whole else (),
                       tuple(one for one in entry.heroes if one != hero), entry.heroes)

    def _front(self, entry: _Entry) -> float:
        """What the four lose because a skill takes whoever stands in front and nobody can be
        spared. Only where one of theirs who is there does so."""
        mine = (*self._table.picks[MINE], *entry.heroes)
        state = self._roles.field(mine, self._table.picks[THEIRS])
        if len(state.mine) < 4 or not any(map(takes_the_front_away, state.theirs)):
            return 0.0
        theirs = [hero.id for hero in state.theirs]
        whole = self._strength.value(mine, theirs)
        losses = {hero: whole - self._strength.value([one for one in mine if one != hero], theirs)
                  for hero in mine}
        return FRONT * min(missed(state.mine, self._roles.reader, self._roles.interplay,
                                  Needs(losses), state).values())

    def bans(self) -> dict[str, float]:
        """For the final ban: what my team is worth against theirs without each of them."""
        table, plays = self._table, self._plays
        mine, theirs = table.draft.lineup(MINE), table.draft.lineup(THEIRS)
        if not mine or not theirs:
            return {}
        safe = table.draft.protected(MINE)
        gone = len(mine) < len(table.picks[MINE])  # their ban is already known
        weights = {} if gone else plays.their_ban(mine, theirs, safe)
        return {enemy: plays.after_bans(mine, [one for one in theirs if one != enemy], weights)
                for enemy in theirs}

    # In words

    def reasons(self, outlook: Outlook) -> tuple[list[Reason], list[Reason]]:
        """What thinking it through adds for the details, for it and against it."""
        name, good, bad = self._seen.name, [], []
        if len(outlook.four) == 4:
            jobs = self._jobs(outlook.four)
            good.append(Reason(
                Basis.FACT, (f"If they ban {name(outlook.lost)}, " if outlook.lost else "Then ")
                + f"{listed(map(name, outlook.four))} are left" + (f": {jobs}." if jobs else "."),
                0, outlook.four, brief="Thought through to the end"))
        if outlook.answer:
            pair = self._seen.matchup(outlook.hero, outlook.answer, clear=False)
            text = f"{name(outlook.answer)} can still answer"
            bad.append(Reason(
                Basis.OBSERVED, f"{text}. " + (self._seen.reason(
                    pair, f"Against that hero {name(outlook.hero)}").text if pair else
                    "Its skills work against this one."), 0, (outlook.answer,), brief=text,
                sample=pair.win.sample if pair else None, day=pair.win.date if pair else None,
                source=self._seen.players if pair else ""))
        return good, bad

    def _jobs(self, four: Sequence[str]) -> str:
        """Who of a team starts, who deals the damage and who keeps it alive."""
        name, roles = self._seen.name, self._roles
        speeds = {hero: entry.speed or 0 for hero in four
                  if (entry := self._table.situation.roster.get(hero))}
        said, state = [], roles.field(four)
        starts = [hero for hero in four if (one := roles.hero(hero)) and opening_move(one)]
        if starts and not state.limit:
            said.append(f"{name(max(starts, key=lambda one: (speeds.get(one, 0), one)))} starts")
        hits = [hero for hero in four if Role.DAMAGE in roles.set(hero)] or [
            hero for hero in four if Role.BRUISER in roles.set(hero)]
        said.append(f"{listed(map(name, hits[:2]))} deal{'s' * (len(hits[:2]) == 1)} the damage"
                    if hits else "nobody is there to deal the damage")
        keeps = [hero for hero in four if (one := roles.hero(hero)) and heals_or_cleanses(one)]
        if keeps:
            said.append(f"{name(keeps[0])} keeps them alive")
        return listed(said)

    def tell(self, one: Suggestion) -> Suggestion:
        """The same with what thinking it through adds in words."""
        if one.outlook is None:
            return one
        good, bad = self.reasons(one.outlook)
        known = {reason.brief for reason in one.risks}
        # What many small results add up to is something on record for this draft as well.
        adds = self.quick().get(one.hero, 0.0) - self.pace.own(one.hero)
        return replace(one, reasons=(*one.reasons, *good), headline=self.headline(one, one.outlook),
                       risks=(*(r for r in bad if r.brief not in known), *one.risks),
                       general=one.general and adds < ADDS)

    def _best_fact(self, hero: str, beside: Sequence[str] = ()) -> str:
        """What counts most for it beside the present picks, and whom I take with it, if it is
        won more often than not."""
        strength, seen, table = self._strength, self._seen, self._table
        found = [(strength.gap(hero, enemy), seen.any_matchup(hero, enemy), enemy, True)
                 for enemy in table.picks[THEIRS]]
        found += [(strength.pair(hero, one), seen.any_pair(hero, one), one, False)
                  for one in (*table.picks[MINE], *beside)]
        found = [entry for entry in found if entry[0] >= ADDS and entry[1] is not None
                 and entry[1].win.sample >= MIN_BATTLES and entry[1].win.value >= 0.5]
        if not found:
            return ""
        _, pair, other, against = max(found, key=lambda entry: entry[0])
        other = seen.name(other)
        return fitted(f"Works well with {other}" if not against else f"Strong against {other}"
                      if pair.win.value >= STRONG else f"Holds against {other}")

    def _stands_up_to(self, hero: str) -> str:
        """An enemy who will nearly surely still come, and whom this hero clearly beats."""
        seen, table = self._seen, self._table
        open_ = [one for one in self._popular[:CHOICE // 2] if (
            table.places[THEIRS] and seen.opened(one) >= NEARLY_ALWAYS)]
        return next((one for one in open_ if (pair := seen.matchup(hero, one)) and pair.gap > 0
                     and pair.win.value >= STRONG), "")

    def _with_partner(self, hero: str, partner: str) -> str:
        """What the two of this turn do for each other by their skills."""
        links = self._roles.interplay.beside(
            hero, partner, (*self._table.picks[MINE], hero, partner), self._table.picks[THEIRS])
        found = max((link for link in links if link.points > 0 and link.plain),
                    key=lambda link: link.points, default=None)
        return found.plain.replace("your ", "") if found else ""

    def headline(self, one: Suggestion, outlook: Outlook) -> str:
        """The one reason on the card: the best that is known of this very draft. A warning stays
        whatever it costs, and an answer that is still open and probable is one."""
        name, (base, but, warning) = self._seen.name, one.headline.partition(", but ")
        if not any(reason.plain == base and reason.points > 0 and not reason.overall and (
                reason.basis in (Basis.SKILLS, Basis.REVIEWED) or reason.basis is Basis.OBSERVED
                and base.startswith(("Strong", "Works"))) for reason in one.reasons):
            against = self._stands_up_to(one.hero)
            base = (outlook.beside and self._with_partner(one.hero, outlook.beside[0])) or (
                f"Stands up to {name(against)}" if against else "") or (
                self._best_fact(one.hero, outlook.beside)) or base
        short = self._roles.short(one.hero, name)
        if warning.startswith("weak to"):  # who is there already comes before who may come
            return warned(base, warning, **short)
        if outlook.answer and self._seen.strong(outlook.answer, one.hero):
            answer = name(outlook.answer)
            return warned(base, f"{answer} can still answer", f"{answer} is open", **short)
        return warned(base, warning, **short) if but else base
