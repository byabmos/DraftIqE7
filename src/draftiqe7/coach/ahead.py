"""Thinking a draft through to its end, for the few heroes that come into question.

Each of them is entered in thought, and the draft is played on some dozens of times: the opponent
mostly takes what is good and often picked, I take what adds most, and each side bans. What is
left, four against four, is what the pick is worth, on average over what may happen and no promise.
The same chances are dealt to every candidate, always the same ones, so two of them differ by
what they are and not by luck, and the same draft always gets the same answer.

A team is judged by what was counted: what each hero wins, how pairs of one team and heroes of both
teams did beside that, all in points of win rate and each drawn towards nothing where few matches
stand behind it. Where hardly any do, it is drawn towards what the skills say of the two
instead (coach/interplay.py). So counted matches come before skills, and skills before habit.
docs/thinking.md says how that was checked.
"""

import math
import random
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cached_property

from draftiqe7.coach.evidence import MIN_BATTLES, STRONG, Observations, fitted, listed
from draftiqe7.coach.field import heals_or_cleanses
from draftiqe7.coach.model import Basis, Outlook, Reason, Suggestion
from draftiqe7.coach.places import missed, takes_the_front_away
from draftiqe7.coach.roles import Role, opening_move
from draftiqe7.coach.shape import NEEDS, Roles
from draftiqe7.coach.table import Table
from draftiqe7.coach.turns import order
from draftiqe7.draft.state import Side

MINE, THEIRS = Side.MINE, Side.THEIRS
# Matches that weigh as much as knowing nothing. Measured, not chosen: among often picked heroes
# the gaps against an enemy spread by 3.6 points of win rate, those beside a partner by 2.5, and one
# match by 50, so that many matches bring as much as the spread itself says (2026-12-22).
USUAL, USUAL_PAIR = 200, 400
UNKNOWN = -4.0  # a hero nobody counts, whom hardly anybody brings: as weak as a weak one
SILENT = 500  # with fewer matches the skills are asked
SKILL_POINT = 1.0  # win rate that one point of what two skills do to each other stands for
CANDIDATES = 12  # who is thought through
PLAYS = 32  # how often a draft is played on for each of them
LATER = 24  # of my own free heroes, among whom my later picks are taken
CHOICE = 40  # of the most picked heroes, who the opponent is taken to choose from
# How much better a pick has to be to be taken e times as often, in points of win rate. Measured on
# 890 picks and 192 bans of 96 real matches: people pick what they know far more than what is best
# just now, and ban what hurts only a little more than what is always banned.
WILFUL = 15.0
MINE_WILFUL = 1.5  # my own later picks follow the advice more closely
BANS = 12.0  # the same for whom they ban
RARE = 0.05  # added to how often a hero is banned, so that nobody is ever safe
OPEN = {"damage": 4.0}  # what a finished team loses without it; the other needs:
OPEN_ELSE = 1.0
_LACKING = tuple(sum(OPEN.get(need.name, OPEN_ELSE) for n, need in enumerate(NEEDS)
                     if not met >> n & 1) for met in range(1 << len(NEEDS)))
START = 2.0  # what a team whose plan rests on the first turn loses if it does not get it
FRONT = 1.0  # and what it loses if a skill takes the foremost, whom nobody can be spared
BUDGET = 1.2  # seconds; on a slow PC the last ones are then not thought through
TELLING = 2.0  # points of win rate an answer has to cost before it is named
ADDS = 1.0  # points of win rate beside the present picks, from which a hero is no general choice
COMES = 0.12  # and in what part of the plays it has to come


class Cancelled(Exception):
    """The draft went on, so nobody waits for this answer any more."""


class Strength:
    """What the counted matches say about heroes and pairs, in points of win rate."""

    def __init__(self, seen: Observations, roles: Roles) -> None:
        self._seen, self._roles = seen, roles
        self._own: dict[str, float] = {}
        self._gap: dict[tuple[str, str], float] = {}
        self._pair: dict[tuple[str, str], float] = {}
        self._flags: dict[str, int] = {}
        self._chances: dict[tuple[int, str], float] = {}

    @staticmethod
    def _drawn(value: float, sample: int, towards: float = 0.0, usual: int = USUAL) -> float:
        return (value * sample + towards * usual) / (sample + usual)

    def _wins(self, hero: str) -> float | None:
        found, average = self._seen.hero(hero), self._seen.average
        counted = found and found.win and found.win.sample and average is not None
        return 100 * (found.win.value - average) if counted else None

    def own(self, hero: str) -> float:
        """What it brings to any team, beyond the average hero.

        A hero who is only brought where it fits wins by the fitting as well, and that is added
        for each pair. Counted here too, it would count twice, so it is taken off. For heroes
        brought into every kind of draft it is about nothing."""
        if hero not in self._own:
            wins = self._wins(hero)
            self._own[hero] = UNKNOWN if wins is None else self._drawn(
                wins, self._seen.hero(hero).win.sample, UNKNOWN) - self._fitting(hero)
        return self._own[hero]

    def _fitting(self, hero: str) -> float:
        """How much better than anywhere it did in the drafts it was brought into: what it gained
        against five enemies and beside four partners, less what those are worth themselves."""
        found = 0.0
        for pairs, sign in ((self._seen.matchups(hero), -1), (self._seen.with_others(hero), 1)):
            # In every match there are five enemies and four partners. Where a pair is not
            # published nothing is known, and nothing is taken off for it.
            found += sum((100 * pair.gap + sign * wins) * pair.win.sample for pair in pairs
                         if (wins := self._wins(pair.other)) is not None)
        found /= self._seen.hero(hero).win.sample + USUAL
        return max(0.0, found)  # nobody is brought where it does not fit: less is an accident

    def gap(self, hero: str, enemy: str) -> float:
        """What `hero` wins against this enemy beyond what both usually win."""
        key = hero, enemy
        if key not in self._gap:
            found, sign = self._seen.any_matchup(hero, enemy), 100
            if found is None:  # some are published from one side only
                found, sign = self._seen.any_matchup(enemy, hero), -100
            sample = found.win.sample if found else 0
            says = self._skills(hero, enemy) if sample < SILENT else 0.0
            self._gap[key] = self._drawn(sign * found.gap if found else 0.0, sample, says)
            self._gap[enemy, hero] = -self._gap[key]
        return self._gap[key]

    def pair(self, one: str, other: str) -> float:
        """The same for two of one team."""
        key = (one, other) if one < other else (other, one)
        if key not in self._pair:
            found = self._seen.any_pair(one, other) or self._seen.any_pair(other, one)
            sample = found.win.sample if found else 0
            says = self._beside(one, other) if sample < SILENT else 0.0
            self._pair[key] = self._drawn(100 * found.gap if found else 0.0, sample, says,
                                          USUAL_PAIR)
        return self._pair[key]

    def chance(self, number: int, hero: str) -> float:
        """How willingly somebody takes this hero in one of the plays, beyond how good it is: the
        same number for the same play and hero, today and tomorrow."""
        key = number, hero
        if key not in self._chances:
            dealt = random.Random(f"{number}:{hero}").random()
            self._chances[key] = -math.log(-math.log(min(max(dealt, 1e-9), 1 - 1e-9)))
        return self._chances[key]

    def _skills(self, hero: str, enemy: str) -> float:
        both, state = self._roles.interplay, self._roles.field((hero,), (enemy,))
        points = sum(link.points * sign for link, sign in (
            (both.reacts(hero, enemy, state), 1), (both.reacts(enemy, hero, state), -1)) if link)
        points += sum(link.points * (1 if loser == enemy else -1)
                      for link, loser, _ in both.lost(state, hero))
        return SKILL_POINT * max(-3, min(3, points))

    def _beside(self, one: str, other: str) -> float:
        both, state = self._roles.interplay, self._roles.field((one, other))
        points = sum(link.points for link in both.beside(one, other))
        points -= sum(link.points for link, _, _ in both.lost(state, one))
        return SKILL_POINT * max(-3, min(3, points))

    def meets(self, hero: str) -> int:
        """Which of the needs of a team it meets, one bit for each."""
        if hero not in self._flags:
            roles = self._roles.set(hero)
            self._flags[hero] = sum(bool(roles & set(need.roles)) << n
                                    for n, need in enumerate(NEEDS))
        return self._flags[hero]

    def lacks(self, team: Iterable[str]) -> float:
        """What a finished team loses for the jobs nobody in it does."""
        met = 0
        for hero in team:
            met |= self.meets(hero)
        return _LACKING[met]

    def value(self, mine: Sequence[str], theirs: Sequence[str]) -> float:
        """How much better my team is than theirs, by the counted matches and its jobs."""
        found = sum(map(self.own, mine)) - sum(map(self.own, theirs))
        found += sum(self.gap(hero, enemy) for hero in mine for enemy in theirs)
        for team, sign in ((mine, 1), (theirs, -1)):
            found += sign * sum(self.pair(one, other) for n, one in enumerate(team)
                                for other in team[n + 1:])
            found -= sign * self.lacks(team)
        return found


@dataclass
class _Play:
    """A draft as it may go on. The gains are what each free hero would add right now."""

    mine: list[str]
    theirs: list[str]
    gains: dict[str, float]  # of my free heroes, for me
    against: dict[str, float]  # of those the opponent may take, for them

    def copy(self) -> "_Play":
        return _Play(self.mine[:], self.theirs[:], dict(self.gains), dict(self.against))


@dataclass(frozen=True)
class _End:
    """One finished draft after the bans."""

    worth: float
    lost: str  # whom they most probably ban
    four: tuple[str, ...]
    theirs: tuple[str, ...]


class Ahead:
    def __init__(self, table: Table, seen: Observations, roles: Roles,
                 strength: Strength | None = None,
                 cancelled: Callable[[], bool] = lambda: False, budget: float = BUDGET) -> None:
        self._table, self._seen, self._roles = table, seen, roles
        self._strength = strength or Strength(seen, roles)
        self._cancelled, self._until = cancelled, time.perf_counter() + budget
        self._sides = table.open_places()
        protected = table.draft.rules["protected_picks"].value or []
        self._safe = [place - 1 for place in protected]

    # The start of a play

    @cached_property
    def _root(self) -> _Play:
        table, strength = self._table, self._strength
        mine, theirs = list(table.picks[MINE]), list(table.picks[THEIRS])
        play = _Play([], [], {hero: strength.own(hero) for hero in table.candidates()},
                     {hero: strength.own(hero) for hero in self._popular})
        for hero in mine:
            self._take(play, MINE, hero)
        for hero in theirs:
            self._take(play, THEIRS, hero)
        return play

    @cached_property
    def _popular(self) -> dict[str, float]:
        """Whom the opponent may still take, with how readily: the share of matches in which a
        hero is picked where nobody has pre-banned it."""
        found = {}
        for hero in self._seen.popular(2 * CHOICE):
            if len(found) == CHOICE:
                break
            if not self._table.free(THEIRS, hero):
                continue
            stats = self._seen.hero(hero)
            open_in = max(0.05, 1.0 - (stats.preban.value if stats.preban else 0.0))
            found[hero] = WILFUL * math.log(max(1e-3, min(1.0, stats.pick.value / open_in)))
        return found

    def _take(self, play: _Play, side: Side, hero: str) -> None:
        """Enter a hero, and what that changes for everybody still free."""
        strength = self._strength
        play.gains.pop(hero, None)
        play.against.pop(hero, None)
        if side is MINE:
            play.mine.append(hero)
            for one in play.gains:
                play.gains[one] += strength.pair(one, hero)
            for one in play.against:
                play.against[one] += strength.gap(one, hero)
        else:
            play.theirs.append(hero)
            for one in play.gains:
                play.gains[one] += strength.gap(one, hero)
            for one in play.against:
                play.against[one] += strength.pair(one, hero)

    # How it may go on

    def _best(self, play: _Play, last: bool) -> str:
        """My next one: whoever adds most, at the last place beside what the team still lacks."""
        gains, meets = play.gains, self._strength.meets
        if not last:
            return max(gains, key=lambda hero: (gains[hero], hero))
        met = 0
        for hero in play.mine:
            met |= meets(hero)
        return max(gains, key=lambda hero: (gains[hero] - _LACKING[met | meets(hero)], hero))

    def _rest(self, play: _Play, sides: Sequence[Side], number: int) -> _Play:
        """Both sides fill their teams. `number`: which of the plays it is, for its chances."""
        left, chance = sum(side is MINE for side in sides), self._strength.chance
        for side in sides:
            if side is MINE:
                left -= 1
                if play.gains:
                    self._take(play, MINE, self._best(play, not left) if not left else max(
                        play.gains, key=lambda one: (
                            play.gains[one] + MINE_WILFUL * chance(number, one), one)))
            elif play.against:
                self._take(play, THEIRS, max(play.against, key=lambda one: (
                    play.against[one] + self._popular[one] + WILFUL * chance(number, one), one)))
        return play

    def _ends(self, play: _Play) -> _End:
        """The two bans: mine is the best one, theirs what hurts and what is often banned."""
        strength, mine, theirs = self._strength, play.mine, play.theirs
        whole = strength.value(mine, theirs)
        loss = {hero: strength.own(hero) + sum(strength.gap(hero, enemy) for enemy in theirs)
                + sum(strength.pair(hero, one) for one in mine if one != hero) for hero in mine}
        gain = {enemy: strength.own(enemy) + sum(strength.gap(enemy, hero) for hero in mine)
                + sum(strength.pair(enemy, one) for one in theirs if one != enemy)
                for enemy in theirs}
        may_lose = [hero for place, hero in enumerate(mine) if place not in self._safe] or mine
        may_ban = [enemy for place, enemy in enumerate(theirs) if place not in self._safe] or theirs
        weights = {hero: (self._banned(hero) + RARE) * math.exp(loss[hero] / BANS)
                   for hero in may_lose}
        every = sum(weights.values())

        def after(enemy: str) -> float:
            """What my ban is worth, whatever they ban."""
            return sum(weights[hero] / every * (
                whole - loss[hero] + gain[enemy] + strength.gap(hero, enemy))
                for hero in may_lose) if may_lose else whole + gain[enemy]

        ban = max(may_ban, key=lambda enemy: (after(enemy), enemy), default="")
        worth = after(ban) if ban else whole
        lost = max(may_lose, key=lambda hero: (weights[hero], hero), default="")
        four = tuple(hero for hero in mine if hero != lost)
        # Who is left may lack a job: weighed by how probably that ban is made.
        worth -= sum(weights[hero] / every * (strength.lacks([
            one for one in mine if one != hero]) - strength.lacks(mine)) for hero in may_lose)
        return _End(worth, lost, four, tuple(one for one in theirs if one != ban))

    def _banned(self, hero: str) -> float:
        stats = self._seen.hero(hero)
        return stats.ban.value if stats and stats.ban and stats.ban.sample else 0.2

    def _start(self, end: _End) -> float:
        """What the four lose because their plan needs a first turn they will not get, or because
        a skill takes whoever stands in front and nobody can be spared."""
        state = self._roles.field(end.four, end.theirs)
        openers = [hero for hero in end.four if Role.OPENER in self._roles.set(hero)]
        cost = 0.0
        if openers:
            roster = self._table.situation.roster
            turns = order(state, {hero: roster[hero].speed if hero in roster else None
                                  for hero in end.four}, self._table.builds)
            if turns.limited and not state.own[turns.limited]:
                cost += START * min(1.0, len(openers) / 2)
            elif turns.odds is not None:
                cost += START * (1 - turns.odds) * min(1.0, len(openers) / 2)
        if len(state.mine) == 4 and any(map(takes_the_front_away, state.theirs)):
            cost += FRONT * min(missed(state.mine, self._roles.reader, self._roles.interplay,
                                       field=state).values())
        return cost

    # What is asked

    def outlook(self, hero: str, then: str = "") -> Outlook:
        """What this pick is worth once everything has happened. `then`: whom I take right after
        it, if that is settled."""
        if self._cancelled():
            raise Cancelled
        play = self._root.copy()
        self._take(play, MINE, hero)
        if len(play.gains) > LATER:  # those far behind would not be taken later either
            play.gains = {one: play.gains[one] for one in sorted(
                play.gains, key=play.gains.get, reverse=True)[:LATER] + [then] * (
                    then in play.gains)}
        sides = list(self._sides)
        if MINE in sides:
            sides.remove(MINE)
        while sides and sides[0] is MINE:  # the second pick of the same turn
            if not play.gains:
                break
            self._take(play, MINE, then if then in play.gains else self._best(
                play, MINE not in sides[1:]))
            sides.pop(0)
        beside, fixed = play.mine[len(self._table.picks[MINE]) + 1:], len(play.theirs)
        ends, met = [], Counter()
        for number in range(PLAYS if sides else 1):
            if self._cancelled():
                raise Cancelled
            after = self._rest(play.copy(), sides, number)
            met.update(after.theirs[fixed:])
            ends.append(self._ends(after))
        worth = sum(end.worth for end in ends) / len(ends)
        lost = four = None
        if MINE not in sides:  # my five are known, so one can say what is left of them
            lost = Counter(end.lost for end in ends).most_common(1)[0][0]
            end = next(end for end in ends if end.lost == lost)
            four, worth = end.four, worth - self._start(end)
        answer, cost = "", 0.0
        for enemy, often in sorted(met.items()):
            loses = -self._strength.gap(hero, enemy)
            if loses >= TELLING and often >= COMES * len(ends) and often * loses > cost:
                answer, cost = enemy, often * loses
        return Outlook(hero, round(worth, 2), answer, round(cost / len(ends), 1), lost or "",
                       four or (), tuple(beside), THEIRS not in sides)

    def think(self, found: Iterable[Suggestion]) -> dict[str, Outlook]:
        """Each of them thought through, the first ones first, as long as there is time."""
        done = {}
        for one in found:
            if done and time.perf_counter() > self._until:
                break
            done[one.hero] = self.outlook(one.hero)
        return done

    def quick(self) -> Mapping[str, float]:
        """What everybody free would add at this moment, to find who is worth thinking about."""
        return self._root.gains

    def bans(self) -> dict[str, float]:
        """For the final ban: what my team is worth against theirs without each of them."""
        strength, table = self._strength, self._table
        mine, theirs = table.draft.lineup(MINE), table.draft.lineup(THEIRS)
        if not mine or not theirs:
            return {}
        safe = table.draft.protected(MINE)
        gone = len(mine) < len(table.picks[MINE])  # their ban is already known
        lost = [hero for hero in mine if hero not in safe]
        weights = {hero: (self._banned(hero) + RARE) * math.exp((
            strength.value(mine, theirs) - strength.value([one for one in mine if one != hero],
                                                          theirs)) / BANS) for hero in lost}
        every = sum(weights.values())
        found = {}
        for enemy in theirs:
            rest = [one for one in theirs if one != enemy]
            found[enemy] = strength.value(mine, rest) if gone or not every else sum(
                weights[hero] / every * strength.value([one for one in mine if one != hero], rest)
                for hero in lost)
        return found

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
        adds = self._root.gains.get(one.hero, 0.0) - self._strength.own(one.hero)
        return replace(one, reasons=(*one.reasons, *good), headline=self.headline(one, one.outlook),
                       risks=(*(r for r in bad if r.brief not in known), *one.risks),
                       general=one.general and adds < ADDS)

    def _best_fact(self, hero: str) -> str:
        """What counts most for it beside the present picks, if it is won more often than not."""
        strength, seen, table = self._strength, self._seen, self._table
        found = [(strength.gap(hero, enemy), seen.any_matchup(hero, enemy), enemy, True)
                 for enemy in table.picks[THEIRS]]
        found += [(strength.pair(hero, one), seen.any_pair(hero, one), one, False)
                  for one in table.picks[MINE]]
        found = [entry for entry in found if entry[0] >= ADDS and entry[1] is not None
                 and entry[1].win.sample >= MIN_BATTLES and entry[1].win.value >= 0.5]
        if not found:
            return ""
        _, pair, other, against = max(found, key=lambda entry: entry[0])
        other = seen.name(other)
        return fitted(f"Works well with {other}" if not against else f"Strong against {other}"
                      if pair.win.value >= STRONG else f"Holds against {other}")

    def headline(self, one: Suggestion, outlook: Outlook) -> str:
        """The one reason on the card. What was good about it stays; an answer that is still open
        and probable is named beside it."""
        name, base = self._seen.name, one.headline
        if ", but " not in base and not any(
                reason.plain == base and reason.points > 0 and not reason.overall
                for reason in one.reasons):
            base = self._best_fact(one.hero) or base
        if not outlook.answer or ", but " in base:
            return base
        won = self._seen.matchup(outlook.answer, outlook.hero, clear=False)
        if won is None or won.win.value < STRONG:
            return base
        answer = name(outlook.answer)
        return fitted(f"{base}, but {answer} can still answer", f"{base}, but {answer} is open",
                      base)


def thought(found: Sequence[Suggestion], outlooks: Mapping[str, Outlook],
            keeps: frozenset[Basis]) -> tuple[Suggestion, ...]:
    """The suggestions in the order that thinking them through gives. What only the player or the
    library can know (`keeps`) counts on top of it, a point as a point of win rate. Those there
    was no time for follow as they were."""
    told = [replace(one, outlook=outlooks[one.hero]) for one in found if one.hero in outlooks]
    told.sort(key=lambda one: (-round(worth_of(one, keeps), 1), -one.total, one.hero))
    return (*told, *(one for one in found if one.hero not in outlooks))


def worth_of(one: Suggestion, keeps: frozenset[Basis]) -> float:
    """What the order of a list that was thought through goes by."""
    return (one.outlook.worth if one.outlook else 0.0) + sum(
        one.points(basis) for basis in keeps)
