"""Who takes the first turn, with invented heroes and invented figures of their Speed."""

import pytest

from coach_world import MINE, READY, ask, drafted
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.field import Field
from draftiqe7.coach.turns import First, effect_of, opens, order, told
from draftiqe7.roster import RosterEntry
from stats_samples import sid
from test_coach_field import LIMIT
from test_coach_fight import FINAL, PICKS, world
from test_usual_builds import FAST, MIDDLE, build, usual, world_of  # noqa: F401

AHEAD = "At the start of the first battle, increases Combat Readiness by 30%."


def between(texts=None, theirs=(6,), mine=(1, 2)):
    all_of = world(texts).heroes
    return Field(tuple(all_of[n - 1] for n in mine), tuple(all_of[n - 1] for n in theirs))


def speeds(*pairs):
    return {sid(n): speed for n, speed in pairs}


def test_three_answers_by_how_others_build_the_same_hero(world_of):  # noqa: F811
    builds = usual(world_of(build(6, MIDDLE)))
    state = between()
    found = {speed: order(state, speeds((1, speed), (2, 100)), builds).first
             for speed in (170, 206, 253)}
    assert found == {170: First.THEY, 206: First.OPEN, 253: First.YOU}
    # Among the very fast the publisher does not count finer, so nobody can tell.
    fast = usual(world_of(build(6, FAST)))
    assert order(state, speeds((1, 280), (2, 100)), fast).first is First.OPEN


def test_a_head_start_beats_more_speed(world_of):  # noqa: F811
    """250 Speed and 30% at the start come before 312."""
    builds = usual(world_of(build(6, (0, 0, 0, 0, 0, 0, 0, 100, 900, 0))))  # about 245
    without = order(between(), speeds((1, 312), (2, 100)), builds)
    ahead = order(between({6: AHEAD}), speeds((1, 312), (2, 100)), builds)
    assert without.first is First.YOU and ahead.first is First.THEY and ahead.rival == sid(6)
    mine = order(between({1: AHEAD}), speeds((1, 200), (2, 100)), builds)
    assert mine.first is First.YOU and mine.mine == (sid(1),)


def test_one_hero_who_keeps_everybody_slower_moves_first_whatever_the_speed(world_of):  # noqa: F811
    builds = usual(world_of(build(6, MIDDLE)))
    known = speeds((1, 312), (2, 100))
    theirs = order(between({6: LIMIT}), known, builds)
    assert (theirs.first, theirs.rival, theirs.mine) == (First.THEY, sid(6), ())
    own = order(between({2: LIMIT}), known, builds)
    assert (own.first, own.mine) == (First.YOU, (sid(2),))
    # Only a head start that is large enough comes before it.
    sooner = order(between({2: LIMIT, 6: AHEAD}), known, builds)
    assert sooner.first is First.THEY and sooner.rival == sid(6)
    assert "starts so far ahead" in told(sooner, between({2: LIMIT, 6: AHEAD}))


def test_nothing_is_said_where_a_speed_is_missing(world_of):  # noqa: F811
    builds = usual(world_of(build(6, MIDDLE)))
    assert order(between(), speeds((1, 250)), builds).first is First.UNKNOWN
    one = order(between(theirs=(6, 7)), speeds((1, 300), (2, 100)), builds)
    assert one.first is First.OPEN  # hero 7 could be faster, so "you first" is not promised
    alone = order(between(), speeds((1, 300), (2, 100)), None)
    assert alone.first is First.UNKNOWN and alone.mine == (sid(1),)


@pytest.mark.parametrize(("text", "said"), [
    ("Attacks the enemy, dispelling two buffs before inflicting silence for 1 turn.",
     "strips and silences one of yours"),
    ("Attacks all enemies, dispelling two buffs from all enemies.", "strips your whole team"),
    ("Pierces the foremost enemy Hero with light, inflicting detain.",
     "takes out your front hero"),
    ("Grants all allies a barrier.", ""),
])
def test_an_opening_in_a_few_words(text, said):
    hero = world({1: text}).heroes[0]
    assert effect_of(hero, 2) == said and opens(hero).does == said


def test_the_plan_names_their_opening_and_what_is_left_of_mine(world_of):  # noqa: F811
    texts = {6: "Attacks all enemies, inflicting stun for 1 turn.",
             2: "Increases Combat Readiness of all allies by 30%."}
    draft = drafted(MINE, "gold", picks=PICKS, final=FINAL)
    own = {1: 200, 2: 200, 3: 190, 4: 180}

    def plan(speed):
        roster = {sid(n): RosterEntry(sid(n), READY, speed=(own | {2: speed}).get(n))
                  for n in range(1, 41)}
        books = [build(n, (0, 0, 0, 500, 500, 0, 0, 0, 0, 0)) for n in (7, 8, 9)]
        return ask(Coach(world(texts), None, world_of(build(6, MIDDLE), *books)), draft,
                   roster).fight

    behind = plan(212)
    assert behind.start.startswith("Open who moves first: your Sample Hero 02 or Sample Hero 06.")
    assert behind.careful[0].text == "Sample Hero 06 can open: skill 2 stuns your whole team."
    ahead = plan(300)
    assert ahead.start.startswith("You probably move first: Sample Hero 02.")
    assert not any("open" in point.text for point in ahead.careful)
