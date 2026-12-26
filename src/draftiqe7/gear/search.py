"""Sharing the gear out between several heroes, each piece once.

It starts with what everybody wears now, and only ever takes steps after which nobody is worse
off than now (unless the player allowed it). So it can be stopped at any moment and still has a
plan that holds. The order: the most important hero looks for a good build first, whoever loses a
piece by it is given a new build at once, then heroes share again two at a time. The answer is
good, not proven the best. The same input always gives the same answer.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from math import exp
from random import Random

from draftiqe7.account.model import GearPiece
from draftiqe7.gear.build import EMPTY, SLOTS, Build, Builder
from draftiqe7.gear.heroes import Collection, GearHero
from draftiqe7.gear.needs import Needs
from draftiqe7.gear.score import SAME, Row, Scorer, scorers
from draftiqe7.gear.sets import SETS
from draftiqe7.gear.stats import VALUES, whole
from draftiqe7.gear.wishes import Rules, Wish

Progress = Callable[[float, str], None]
ROUNDS = 4  # how often everybody may share again two at a time
UNLIMITED = 10_000
STEPS, FEWEST, MOST_STEPS = 10_000, 60_000, 200_000  # of shaking, for each hero and in all
SHAKEN, SMALL = 3, 200  # rounds with shaking: with many pieces, prices find what it would
BACK = 0.3  # how often shaking tries to put back what is worn now
HOT, COLD = 0.1, 0.0005
TRIED = 6  # builds of one hero that are tried when others have to give a piece for it


@dataclass(frozen=True)
class Shared:
    """Who wears what in the end, as places in the import. Nothing is changed by it."""

    heroes: tuple[GearHero, ...]  # those of the plan, the most important first
    now: Mapping[int, tuple[int | None, ...]]  # by key, a piece for each slot
    then: Mapping[int, tuple[int | None, ...]]
    scorers: Mapping[int, Scorer]
    pieces: Mapping[int, GearPiece]
    givers: Mapping[int, tuple[int, ...]]  # heroes outside the plan and the pieces they lose
    unmet: Mapping[int, tuple[str, ...]]  # wishes that are not met, in words
    not_judged: tuple[str, ...]  # heroes about whom too little is known
    steps: tuple[tuple[int, float], ...] = ()  # exchanges, and the gain that so many bring
    stopped: bool = False

    @property
    def exchanges(self) -> int:
        """How many pieces get a new wearer."""
        return sum(new is not None and new != old for key in self.then
                   for old, new in zip(self.now[key], self.then[key], strict=True))

    def gain(self, key: int) -> float:
        """How much better the hero is by the count of its way, as a share."""
        return self.scorers[key].gain(self.total(key))

    def total(self, key: int) -> tuple[float, ...]:
        scorer = self.scorers[key]
        return scorer.add(scorer.row(self.pieces[place]) for place in self.then[key]
                          if place is not None)


class _Stopped(Exception):
    """The player has pressed Stop."""


class _Table:
    """The state of the search: who wears which piece."""

    def __init__(self, collection: Collection, judges: Mapping[int, Scorer],
                 wishes: Mapping[int, Wish], rules: Rules, tell: Progress,
                 stop: Callable[[], bool]) -> None:
        self._tell, self._told, self._stop, self.rules = tell, 0.0, stop, rules
        self.pieces = (None, *collection.pieces)
        self.sets = tuple(piece and piece.gear_set for piece in self.pieces)
        self.slot = tuple(piece and SLOTS.index(piece.slot) for piece in self.pieces)
        self.keys = sorted(judges, key=lambda key: (
            -wishes.get(key, Wish()).importance, key))
        self.weight = {key: wishes.get(key, Wish()).importance for key in self.keys}
        self.judges = judges
        nothing = (*(0.0,) * 8, 0)
        self.builders = {key: Builder(judge, (nothing, *map(judge.row, collection.pieces)),
                                      self.sets) for key, judge in judges.items()}
        self._owners(rules)
        self.worn: dict[int, Build] = dict(self.first)
        self.values = {key: self.builders[key].value(build) for key, build in self.worn.items()}

    def _owners(self, rules: Rules) -> None:
        """What each hero wears now, which slots are fixed, and which pieces are free."""
        first = {key: [EMPTY] * 6 for key in self.keys}
        self.fixed: set[tuple[int, int]] = set()
        self.free: set[int] = set()
        for place, piece in enumerate(self.pieces):
            if piece is None:
                continue
            locked = piece.place in rules.locked or (rules.keep_locks and piece.locked is True)
            if piece.worn_by in first:
                first[piece.worn_by][self.slot[place]] = place
                if locked:
                    self.fixed.add((piece.worn_by, self.slot[place]))
            elif not locked and (piece.worn_by is None or piece.worn_by in rules.give):
                self.free.add(place)
        self.first = {key: tuple(build) for key, build in first.items()}

    def check(self) -> None:
        if self._stop():
            raise _Stopped

    def tell(self, share: float, what: str) -> None:
        """Progress never goes back, although some steps are done again."""
        self._told = max(self._told, share)
        self._tell(self._told, what)

    def pool(self, key: int, places: set[int]) -> list[list[int]]:
        """What the hero may use out of these pieces and its own."""
        found: list[list[int]] = [[] for _ in SLOTS]
        for place in sorted(places | set(self.worn[key]) - {EMPTY}):
            found[self.slot[place]].append(place)
        for slot in range(6):
            if (key, slot) in self.fixed:
                found[slot] = [self.worn[key][slot]]
        return found

    def loose(self, key: int) -> set[int]:
        """The pieces of a hero that may go to somebody else."""
        return {place for slot, place in enumerate(self.worn[key])
                if place != EMPTY and (key, slot) not in self.fixed}

    # Changing

    def commit(self, builds: Mapping[int, Build]) -> bool:
        """Take these builds over if everybody is allowed theirs and the whole gets better."""
        values = {key: self.builders[key].value(build) for key, build in builds.items()}
        if not all(self.judges[key].allowed(value) for key, value in values.items()):
            return False
        if sum(self.weight[key] * (value - self.values[key])
               for key, value in values.items()) <= SAME:
            return False
        self.put(builds, values)
        return True

    def put(self, builds: Mapping[int, Build], values: Mapping[int, float]) -> None:
        for key in builds:
            self.free.update(self.worn[key])
        for key, build in builds.items():
            self.free.difference_update(build)
            self.worn[key] = build
        self.free.discard(EMPTY)
        self.values.update(values)

    def give_way(self, builds: dict[int, Build], thorough: bool = False
                 ) -> dict[int, Build] | None:
        """Give whoever loses a piece to these builds another build out of what is left."""
        taken = {place for build in builds.values() for place in build}
        losers = [key for key in self.keys
                  if key not in builds and not taken.isdisjoint(self.worn[key])]
        left = (self.free | {place for key in (*builds, *losers)
                             for place in self.loose(key)}) - taken - {EMPTY}
        for key in losers:
            if any(place in taken for slot, place in enumerate(self.worn[key])
                   if place != EMPTY and (key, slot) in self.fixed):
                return None
            own = set(self.worn[key]) - taken
            pool = [[place for place in places if place not in taken]
                    for places in self.pool(key, left)]
            found = self.builders[key].search(pool, [self.worn[key]], thorough, 1)[0]
            if not self.judges[key].allowed(found[0]):
                return None
            builds[key] = found[1]
            taken |= set(found[1])
            left = (left | own) - taken - {EMPTY}
        return builds

    # The steps of the search

    def by_importance(self) -> None:
        """Everybody in turn looks at all pieces that may move, the most important first."""
        for turn, key in enumerate(self.keys):
            self.check()
            self.tell(turn / len(self.keys) / 2, "Looking for good builds")
            others = {place for other in self.keys if other != key for place in self.loose(other)}
            builder = self.builders[key]
            found = builder.search(self.pool(key, self.free), [self.worn[key]])
            self.commit({key: found[0][1]})
            for value, build in builder.search(self.pool(key, self.free | others),
                                               [self.worn[key]], most=TRIED):
                if value <= self.values[key] + SAME:
                    break
                if (builds := self.give_way({key: build})) and self.commit(builds):
                    break

    def shake(self, most: int = UNLIMITED, seed: int = 0) -> bool:
        """Many small random exchanges, at first also bad ones, later only good ones (simulated
        annealing). It finds share-outs that no single good step leads to. The random numbers
        are always the same ones, so the answer is too."""
        chance = Random(seed).random
        back = BACK if most < UNLIMITED else 0.0
        used = {place for build in self.worn.values() for place in build}
        places = [[at for at in range(1, len(self.pieces))
                   if self.slot[at] == slot and (at in self.free or at in used)]
                  for slot in range(6)]
        movable = [(key, slot) for key in self.keys for slot in range(6)
                   if (key, slot) not in self.fixed]
        if not movable:
            return False
        judges, weight, first = self.judges, self.weight, self.first
        rows = {key: self.builders[key].rows for key in self.keys}
        worn = {key: list(build) for key, build in self.worn.items()}
        wearer = {place: key for key, build in worn.items() for place in build if place != EMPTY}
        totals = {key: self.builders[key].total(build) for key, build in worn.items()}
        loose = {key: judges[key].loosely(total) for key, total in totals.items()}
        now = reached = sum(weight[key] * loose[key] for key in self.keys)
        best, builds, moved = self._whole(self.values), None, self.exchanges()
        steps = max(FEWEST, min(MOST_STEPS, STEPS * len(self.keys)))
        for step in range(steps):
            if step % 2_000 == 0:
                self.check()
                self.tell(0.3 + 0.4 * step / steps, "Trying exchanges")
            key, slot = movable[int(chance() * len(movable))]
            old = worn[key][slot]
            new = (first[key][slot] if chance() < back
                   else places[slot][int(chance() * len(places[slot]))])
            other = wearer.get(new)
            if new in (old, EMPTY) or (other is not None and (other, slot) in self.fixed):
                continue
            more = (new != first[key][slot]) - (old not in (first[key][slot], EMPTY))
            if other is not None:
                more += (old not in (first[other][slot], EMPTY)) - (new != first[other][slot])
            if moved + more > most:
                continue
            changed = [(key, _exchanged(totals[key], rows[key], old, new))]
            if other is not None:
                changed.append((other, _exchanged(totals[other], rows[other], new, old)))
            values = [judges[one].loosely(total) for one, total in changed]
            change = sum(weight[one] * (value - loose[one])
                         for (one, _), value in zip(changed, values, strict=True))
            heat = HOT * (COLD / HOT) ** (step / steps)
            if change < 0 and chance() >= exp(change / heat):
                continue
            now, moved = now + change, moved + more
            for (one, total), value in zip(changed, values, strict=True):
                totals[one], loose[one] = total, value
            wearer.pop(old, None)
            worn[key][slot], wearer[new] = new, key
            if other is not None:
                worn[other][slot] = old
                if old != EMPTY:
                    wearer[old] = other
            if now > reached + SAME and (found := self._allowed_values(totals)):
                if (whole_value := self._whole(found)) > best + SAME:
                    best, reached = whole_value, now
                    builds = {one: tuple(build) for one, build in worn.items()}
        return builds is not None and self.commit(builds)

    def _whole(self, values: Mapping[int, float]) -> float:
        return sum(self.weight[key] * value for key, value in values.items())

    def _allowed_values(self, totals: Mapping[int, Row]) -> dict[int, float] | None:
        """The value for each hero, or None if somebody is not allowed the build."""
        found = {}
        for key, total in totals.items():
            found[key] = self.judges[key].value(total)
            if not self.judges[key].allowed(found[key]):
                return None
        return found

    def two_at_a_time(self) -> bool:
        """Two heroes put their pieces together and share again. True if anything got better."""
        better = False
        pairs = [(one, other) for one in self.keys for other in self.keys if one != other]
        for turn, (one, other) in enumerate(pairs):
            self.check()
            self.tell(0.5 + turn / len(pairs) / 2, "Sharing again")
            seen = (self.worn[one], self.worn[other])
            if self._tried.get((one, other)) == seen:
                continue  # nothing has changed for these two since
            self._tried[one, other] = seen
            builder = self.builders[one]
            theirs = self.loose(other)
            for value, build in builder.search(self.pool(one, self.free | theirs),
                                               [self.worn[one]], most=TRIED // 2):
                if value <= self.values[one] + SAME:
                    break
                if theirs.isdisjoint(build):
                    builds = {one: build}
                else:
                    builds = self.give_way({one: build}, thorough=True)
                if builds and self.commit(builds):
                    better = True
                    break
            better |= self._swap(one, other)
        return better

    def _swap(self, one: int, other: int) -> bool:
        """Two heroes exchange what they wear in one slot."""
        better = False
        for slot in range(6):
            if (one, slot) in self.fixed or (other, slot) in self.fixed:
                continue
            first, second = self.worn[one], self.worn[other]
            better |= self.commit({
                one: (*first[:slot], second[slot], *first[slot + 1:]),
                other: (*second[:slot], first[slot], *second[slot + 1:])})
        return better

    def share(self) -> None:
        self._tried: dict[tuple[int, int], tuple[Build, Build]] = {}
        self.by_importance()
        for turn in range(ROUNDS):
            better = self.two_at_a_time()
            if turn < (SHAKEN if len(self.pieces) < SMALL else 1):
                better |= self.shake(seed=turn)
            for _ in range(len(self.keys)):  # then single pieces go round
                self.check()
                if not self._one_step({}, UNLIMITED):
                    break
                better = True
            if not better:
                break
        self.undo_small_ones()

    def undo_small_ones(self) -> None:
        """Take exchanges back that bring next to nothing: each is work for the player."""
        changed = True
        while changed:
            changed = False
            for key in reversed(self.keys):
                for slot in range(6):
                    old, new = self.first[key][slot], self.worn[key][slot]
                    if old in (new, EMPTY):
                        continue
                    builds = {key: _with(self.worn[key], slot, old)}
                    if old not in self.free:
                        wearer = next((other for other in self.keys
                                       if self.worn[other][slot] == old), None)
                        if wearer is None or self.first[wearer][slot] != new:
                            continue
                        builds[wearer] = _with(self.worn[wearer], slot, new)
                    values = {one: self.builders[one].value(build)
                              for one, build in builds.items()}
                    lost = sum(self.weight[one] * (self.values[one] - value)
                               for one, value in values.items())
                    if lost < self.rules.worth * sum(map(self.weight.get, builds)) and all(
                            self.judges[one].allowed(value) for one, value in values.items()):
                        self.put(builds, values)
                        changed = True

    # Few exchanges

    def exchanges(self) -> int:
        """How many pieces have a new wearer."""
        return sum(self._moved(key, build) for key, build in self.worn.items())

    def _moved(self, key: int, build: Build) -> int:
        return sum(new != old and new != EMPTY
                   for old, new in zip(self.first[key], build, strict=True))

    def gained(self) -> float:
        return sum(self.weight[key] * (self.values[key] - self.judges[key].now_value)
                   for key in self.keys)

    def few(self, most: int) -> tuple[tuple[int, float], ...]:
        """The best gain for each exchange, one step after the other, up to `most` of them."""
        targets = {}
        for turn, key in enumerate(self.keys):
            self.check()
            self.tell(turn / len(self.keys) / 2, "Looking for good builds")
            targets[key] = [build for _, build in self.builders[key].search(
                self.pool(key, self.free), [self.worn[key]], most=TRIED)]
        steps = [(0, 0.0)]
        while self._one_step(targets, most):
            self.check()
            steps.append((self.exchanges(), self.gained()))
            self.tell(0.5 + 0.3 * steps[-1][0] / most, "Choosing exchanges")
        self.shake(most)
        while self._one_step(targets, most):
            pass
        self.undo_small_ones()
        if steps[-1] != (last := (self.exchanges(), self.gained())):
            steps = [step for step in steps if step[0] < last[0]] + [last]
        return tuple(steps)

    def _one_step(self, targets: Mapping[int, Sequence[Build]], most: int) -> bool:
        """The change with the most gain for each exchange that still fits, if there is one."""
        moved = {key: self._moved(key, build) for key, build in self.worn.items()}
        already = sum(moved.values())
        best: tuple[float, dict[int, Build], dict[int, float]] | None = None

        def consider(builds: dict[int, Build]) -> None:
            nonlocal best
            more = sum(self._moved(key, build) - moved[key] for key, build in builds.items())
            if already + more > most:
                return
            values = {key: self.builders[key].value(build) for key, build in builds.items()}
            gain = sum(self.weight[key] * (value - self.values[key])
                       for key, value in values.items())
            if gain <= max(SAME, self.rules.worth * more * min(
                    self.weight[key] for key in builds)):
                return
            rate = gain / max(more, 0.5)  # what costs no exchange comes first
            if (best is None or rate > best[0] + SAME) and all(
                    self.judges[key].allowed(value) for key, value in values.items()):
                best = rate, builds, values

        for key in self.keys:
            worn, builder = self.worn[key], self.builders[key]
            usable = self.free | set(worn)
            parts = {worn}
            for build in targets.get(key, ()):
                differs = [slot for slot in range(6)
                           if build[slot] != worn[slot] and build[slot] in usable]
                for chosen in range(1, 1 << len(differs)):
                    part = list(worn)
                    for at, slot in enumerate(differs):
                        if chosen >> at & 1:
                            part[slot] = build[slot]
                    if (whole_part := tuple(part)) not in parts:
                        parts.add(whole_part)
                        consider({key: whole_part})
            pool = self.pool(key, self.free)
            for slot in range(6):
                if (key, slot) in self.fixed:
                    continue
                _, place = builder.better_piece(worn, slot, pool[slot], self.values[key])
                if place >= 0:
                    consider({key: _with(worn, slot, place)})
                for other in self.keys:
                    theirs = self.worn[other][slot]
                    if other == key or theirs == EMPTY or (other, slot) in self.fixed:
                        continue
                    _, place = self.builders[other].better_piece(
                        self.worn[other], slot,
                        [place for place in (*pool[slot], EMPTY)
                         if place != EMPTY or worn[slot] == EMPTY])
                    consider({key: _with(worn, slot, theirs),
                              other: _with(self.worn[other], slot, max(place, EMPTY))})
        if best is None:
            return False
        self.put(best[1], best[2])
        return True


def _exchanged(total: Row, rows: Sequence[Row], old: int, new: int) -> Row:
    return tuple([a - b + c for a, b, c in zip(total, rows[old], rows[new], strict=True)])


def _with(build: Build, slot: int, place: int) -> Build:
    return (*build[:slot], place, *build[slot + 1:])


def share_out(collection: Collection, chosen: Sequence[int], needs: Mapping[int, Needs],
              wishes: Mapping[int, Wish] | None = None, rules: Rules | None = None, *,
              progress: Progress = lambda share, what: None,
              cancelled: Callable[[], bool] = lambda: False) -> Shared:
    """The gear of the chosen heroes and what nobody wears, shared out better.

    `chosen` are keys of the collection. Heroes who are not chosen keep their gear unless `rules`
    says they may give. When `cancelled` answers yes, the plan so far is returned, which holds
    every rule.
    """
    wishes, rules = wishes or {}, rules or Rules()
    heroes = [hero for hero in collection.heroes if hero.key in set(chosen)
              and not wishes.get(hero.key, Wish()).leave_alone]
    judges = scorers(heroes, needs, wishes, rules)
    # Sorted, so that the order of the choice changes nothing.
    rules = replace(rules, give=rules.give - set(chosen))
    table = _Table(collection, judges, wishes, rules, progress, cancelled)
    steps, stopped = (), False
    try:
        if rules.most_exchanges is None:
            table.share()
        else:
            steps = table.few(rules.most_exchanges) if rules.most_exchanges > 0 else ()
    except _Stopped:
        stopped = True
    progress(1.0, "Done")
    return _result(collection, table, heroes, wishes, steps, stopped)


def _result(collection: Collection, table: _Table, heroes: Sequence[GearHero],
            wishes: Mapping[int, Wish], steps: tuple[tuple[int, float], ...], stopped: bool
            ) -> Shared:
    def places(build: Build) -> tuple[int | None, ...]:
        return tuple(table.pieces[at].place if at != EMPTY else None for at in build)

    used = {place for build in table.worn.values() for place in build} - {EMPTY}
    givers: dict[int, tuple[int, ...]] = {}
    for at in sorted(used):
        piece = table.pieces[at]
        if piece.worn_by is not None and piece.worn_by not in table.worn:
            givers[piece.worn_by] = (*givers.get(piece.worn_by, ()), piece.place)
    by_key = {hero.key: hero for hero in heroes}
    return Shared(
        tuple(by_key[key] for key in table.keys),
        {key: places(table.first[key]) for key in table.keys},
        {key: places(table.worn[key]) for key in table.keys}, table.judges,
        {piece.place: piece for piece in collection.pieces}, givers,
        {key: found for key in table.keys
         if (found := _unmet(table, key, wishes.get(key, Wish())))},
        tuple(hero.name for hero in heroes if hero.key not in table.judges), steps, stopped)


def _unmet(table: _Table, key: int, wish: Wish) -> tuple[str, ...]:
    """Which wishes are not met, and whether they ever can be with these pieces."""
    judge, builder = table.judges[key], table.builders[key]
    total = builder.total(table.worn[key])
    stats, found = judge.stats(total), []
    everything = [[at for at, piece in enumerate(table.pieces)
                   if piece is not None and table.slot[at] == slot] for slot in range(6)]
    for value, number in wish.lowest.items():
        place = VALUES.index(value)
        if whole(stats[place]) < number:
            most = whole(builder.most_possible(place, everything))
            found.append(f"{value} of at least {number:g}: " + (
                f"no gear in this import gives more than {most}" if most < number else
                f"{whole(stats[place])} is the most that was found"))
    for value, number in wish.highest.items():
        if (reached := whole(stats[VALUES.index(value)])) > number:
            found.append(f"{value} of at most {number:g}: {reached} was the least that was found")
    for name in wish.sets or ():
        if name not in SETS:
            found.append(f"the set \"{name}\": the app does not know it")
    if judge.bonus(total[8])[8 + 1]:
        found.append("the sets " + ", ".join(SETS[name].title for name in judge.required)
                     + ": not enough pieces for all of them were found")
    return tuple(found)
