"""Sharing gear out: what has to hold for every inventory, and how near it is to the best."""

import random
from dataclasses import replace

import pytest
from test_gear_engine_samples import (
    WAYS,
    best_of_all,
    sample_hero,
    sample_inventory,
    sample_needs,
    sample_piece,
)

from draftiqe7.account.model import Slot, Stat
from draftiqe7.gear.heroes import Collection
from draftiqe7.gear.needs import Aim, Needs
from draftiqe7.gear.search import share_out
from draftiqe7.gear.stats import Value, final_stats
from draftiqe7.gear.wishes import Rules, Wish, by_order

SLOTS = tuple(Slot)


def shared_out(collection, needs, wishes=None, rules=None, heroes=None, **more):
    return share_out(collection, heroes or [hero.key for hero in collection.heroes], needs,
                     wishes, rules, **more)


def gained(shared):
    return sum(judge.wish.importance * (judge.value(shared.total(key)) - judge.now_value)
               for key, judge in shared.scorers.items())


def check(collection, shared, rules=None):
    """What holds for every plan, whatever was wished."""
    rules = rules or Rules()
    places = [place for build in shared.then.values() for place in build if place is not None]
    assert len(places) == len(set(places)), "a piece is worn twice"
    for key, build in shared.then.items():
        for slot, place in zip(SLOTS, build, strict=True):
            if place is None:
                continue
            piece = shared.pieces[place]
            assert piece.slot is slot
            allowed = {None, *shared.then, *rules.give}
            assert piece.worn_by in allowed, "somebody outside the plan lost a piece"
        for old, new in zip(shared.now[key], build, strict=True):
            piece = shared.pieces.get(old)
            if piece and (piece.locked or piece.place in rules.locked):
                assert new == old, "a locked piece was moved"
        judge = shared.scorers[key]
        if judge.wish.may_get_worse or key in shared.unmet:
            continue
        total = shared.total(key)
        assert judge.value(total) >= judge.now_value - 1e-6, "somebody is worse off"
        if judge.floors:
            assert judge.missed(total) == 0
            for aim, change in judge.changes(total).items():
                assert change >= (0 if aim is Aim.SPEED else -rules.other_loss) - 1e-6, aim
    assert not any(piece.locked and piece.worn_by is None
                   for piece in map(shared.pieces.get, places))


@pytest.mark.parametrize("seed", range(20))
def test_the_rules_hold_for_many_inventories(seed):
    chance = random.Random(seed)
    collection, needs = sample_inventory(chance, chance.choice((2, 3, 4)), chance.choice((1, 4, 8)))
    pieces = tuple(replace(piece, locked=chance.random() < 0.1) for piece in collection.pieces)
    collection = Collection(tuple(
        replace(hero, worn=tuple(piece for piece in pieces if piece.worn_by == hero.key))
        for hero in collection.heroes), pieces, ())
    rules = Rules(locked=frozenset(chance.sample(range(1, len(pieces) + 1), 3)),
                  most_exchanges=chance.choice((None, None, 0, 3, 7)))
    shared = shared_out(collection, needs, None, rules)
    check(collection, shared, rules)
    if rules.most_exchanges is not None:
        assert shared.exchanges <= rules.most_exchanges
    # The stats of the plan are those of the plain sum.
    for hero in shared.heroes:
        worn = [shared.pieces[place] for place in shared.then[hero.key] if place]
        plain = final_stats(hero.base, worn)
        quick = shared.scorers[hero.key].stats(shared.total(hero.key))
        assert quick == pytest.approx(tuple(plain.values.values()))


@pytest.mark.parametrize("heroes, spare, most, count", [
    (1, 3, None, 6), (2, 2, None, 4), (2, 2, 4, 4), (3, 1, None, 2)])
def test_small_inventories_against_trying_everything(heroes, spare, most, count):
    rules = Rules(worth=0, most_exchanges=most)
    found = possible = 0.0
    for seed in range(100, 100 + count):
        collection, needs = sample_inventory(random.Random(seed), heroes, spare)
        best = best_of_all(collection, needs, None, rules)
        gain = gained(shared_out(collection, needs, None, rules))
        assert gain <= best + 1e-6, "better than possible: something was counted wrongly"
        found, possible = found + gain, possible + best
    assert found >= 0.95 * possible


def two_heroes(spare=(), **more):
    """Two heroes in plain gear. Whatever is added is the only thing to gain."""
    pieces = [sample_piece(6 * (key - 1) + at, slot, "speed", key)
              for key in (1, 2) for at, slot in enumerate(SLOTS, 1)]
    pieces += [replace(piece, place=13 + at) for at, piece in enumerate(spare)]
    heroes = tuple(sample_hero(key, [piece for piece in pieces if piece.worn_by == key], **more)
                   for key in (1, 2))
    return Collection(heroes, tuple(pieces), ()), {1: sample_needs(), 2: sample_needs()}


GOOD_BOOTS = sample_piece(13, Slot.BOOTS, "speed", main=(Stat.SPEED, 45), attack_percent=30)


def test_the_more_important_hero_gets_the_piece_both_want():
    collection, needs = two_heroes([GOOD_BOOTS])
    for first, other in ((1, 2), (2, 1)):
        wishes = {first: Wish(1.0), other: Wish(0.5)}
        shared = shared_out(collection, needs, wishes)
        assert shared.then[first][5] == 13 and shared.then[other][5] != 13
        assert [hero.key for hero in shared.heroes] == [first, other]


def test_a_hero_left_alone_or_outside_keeps_its_gear():
    collection, needs = two_heroes()
    better = replace(GOOD_BOOTS, place=12, worn_by=2)
    pieces = (*collection.pieces[:11], better)
    collection = Collection((collection.heroes[0], replace(
        collection.heroes[1], worn=pieces[6:])), pieces, ())
    alone = shared_out(collection, needs, {2: Wish(leave_alone=True)})
    outside = shared_out(collection, needs, heroes=[1])
    assert alone.exchanges == outside.exchanges == 0 and set(alone.then) == {1}
    give = shared_out(collection, needs, None, Rules(give=frozenset({2})), heroes=[1])
    assert give.then[1][5] == 12 and give.givers == {2: (12,)}


def test_nobody_gives_a_piece_that_they_need_unless_allowed():
    collection, needs = two_heroes()
    better = replace(GOOD_BOOTS, place=12, worn_by=2)
    pieces = (*collection.pieces[:11], better)
    collection = Collection((collection.heroes[0], replace(
        collection.heroes[1], worn=pieces[6:])), pieces, ())
    assert shared_out(collection, needs, {1: Wish(9.0)}).exchanges == 0
    allowed = shared_out(collection, needs, {1: Wish(9.0), 2: Wish(may_get_worse=True)})
    assert allowed.then[1][5] == 12 and allowed.gain(2) < 0 < allowed.gain(1)


def test_wishes_are_met_where_it_is_possible():
    collection, needs = sample_inventory(random.Random(5), 2, 12)
    wishes = {1: Wish(lowest={Value.SPEED: 230}), 2: Wish(sets=("health", "critical"),
                                                         highest={Value.SPEED: 150})}
    shared = shared_out(collection, needs, wishes)
    check(collection, shared)
    assert not shared.unmet
    assert shared.scorers[1].stats(shared.total(1))[3] >= 230
    assert shared.scorers[2].stats(shared.total(2))[3] < 151
    worn = [shared.pieces[place].gear_set for place in shared.then[2]]
    assert worn.count("health") >= 2 and worn.count("critical") >= 2


def test_a_wish_that_cannot_be_met_is_said_with_the_most_there_is():
    collection, needs = two_heroes([GOOD_BOOTS])
    shared = shared_out(collection, needs, {
        1: Wish(lowest={Value.SPEED: 400}), 2: Wish(sets=("speed", "sample"))})
    assert shared.unmet[1] == (
        "Speed of at least 400: no gear in this import gives more than 182",)
    assert any("does not know" in wish for wish in shared.unmet[2])


def test_sets_that_do_more_than_stats_are_kept_unless_wished_otherwise():
    pieces = [sample_piece(at, slot, "counter" if at < 5 else "speed", 1)
              for at, slot in enumerate(SLOTS, 1)]
    pieces += [sample_piece(6 + at, slot, "speed", attack_percent=30, speed=20)
               for at, slot in enumerate(SLOTS, 1)]
    collection = Collection((sample_hero(1, pieces[:6]),), tuple(pieces), ())
    kept = shared_out(collection, {1: sample_needs()})
    assert [kept.pieces[place].gear_set for place in kept.then[1]].count("counter") == 4
    changed = shared_out(collection, {1: sample_needs()}, {1: Wish(sets=())})
    assert [changed.pieces[place].gear_set for place in changed.then[1]].count("speed") == 6


def test_the_same_input_gives_the_same_plan():
    collection, needs = sample_inventory(random.Random(3), 3, 4)
    wishes = {key: Wish(share) for key, share in zip((1, 2, 3), by_order(3), strict=True)}
    plans = [shared_out(collection, needs, wishes, heroes=order).then
             for order in ([1, 2, 3], [3, 1, 2], [1, 2, 3])]
    assert plans[0] == plans[1] == plans[2]


@pytest.mark.parametrize("asked", [0, 1, 5, 40])
def test_stopping_leaves_a_plan_that_holds(asked):
    collection, needs = sample_inventory(random.Random(4), 4, 5)
    questions = iter(range(10_000))
    shared = shared_out(collection, needs, cancelled=lambda: next(questions) >= asked)
    assert shared.stopped
    check(collection, shared)


def test_progress_goes_up_to_the_end():
    collection, needs = sample_inventory(random.Random(6), 3, 3)
    told = []
    shared_out(collection, needs, progress=lambda share, what: told.append((share, what)))
    shares = [share for share, _ in told]
    assert shares == sorted(shares) and shares[-1] == 1.0 and all(what for _, what in told)


def test_more_exchanges_never_bring_less():
    collection, needs = sample_inventory(random.Random(7), 3, 5)
    gains = [gained(shared_out(collection, needs, None, Rules(most_exchanges=most)))
             for most in (0, 1, 3, 6, 12)]
    assert gains[0] == 0 and gains == sorted(gains) and gains[-1] > 0
    steps = shared_out(collection, needs, None, Rules(most_exchanges=6)).steps
    assert [count for count, _ in steps] == sorted({count for count, _ in steps})


def test_a_hero_without_gear_can_be_given_some_and_one_without_a_way_is_named():
    collection, _ = sample_inventory(random.Random(8), 1, 4)
    bare, unknown = sample_hero(8), sample_hero(9)
    collection = replace(collection, heroes=(*collection.heroes, bare, unknown))
    shared = shared_out(collection, {1: sample_needs(), 8: sample_needs(WAYS[1]),
                                     9: Needs((), (), (), ())})
    assert None not in shared.then[8] and shared.gain(8) > 0
    assert shared.not_judged == (unknown.name,)
    check(collection, shared)
