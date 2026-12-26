"""Thinking a draft through to its end, with invented heroes and invented matches."""

import time
from dataclasses import replace

import pytest

from coach_world import (
    CATALOG,
    EVERYBODY,
    MINE,
    READY,
    THEIRS,
    ask,
    drafted,
    library,
    matches,
    roster,
    suggested,
)
from draftiqe7.coach import plays
from draftiqe7.coach.ahead import Ahead, Cancelled
from draftiqe7.coach.chain import sequence
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.evidence import warned
from draftiqe7.coach.model import Basis, Situation
from draftiqe7.coach.pace import HELD, Pace
from draftiqe7.coach.strength import USUAL, Strength
from draftiqe7.draft.state import Action, Kind
from draftiqe7.roster import Playstyle, RosterEntry
from stats_samples import sid
from test_coach_chain import AGAIN, FILLED, NO_SPIRIT, PUSHES_BACK, hero
from test_coach_fight import both, world
from test_knowledge import reviewed

GOOD, BAD = (4_000, 0.58, 0.08), (4_000, 0.42, -0.08)


def thought(coach, draft, heroes=None, **changes):
    situation = Situation(draft, EVERYBODY if heroes is None else heroes, group="top", **changes)
    return coach.think(situation, coach.advise(situation))


def strength(coach):
    return Strength(coach._observations("top"), coach.roles)


# What a team is worth

def test_a_result_counts_by_how_many_matches_stand_behind_it(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, winners=(9,), enemies=both({
        (3, 2): (USUAL, 0.60, 0.10), (4, 2): (100 * USUAL, 0.60, 0.10)})))
    found = strength(coach)
    assert found.gap(sid(3), sid(2)) == pytest.approx(5.0)  # half of what was counted
    assert found.gap(sid(4), sid(2)) == pytest.approx(9.9, abs=0.02)
    assert found.gap(sid(2), sid(4)) == -found.gap(sid(4), sid(2))  # the same from the other side
    assert found.own(sid(9)) > 8 and abs(found.own(sid(5))) < 0.5
    assert found.value([sid(4)], [sid(2)]) == -found.value([sid(2)], [sid(4)])


def test_who_is_only_brought_where_it_fits_is_not_counted_twice(tmp_path):
    """Hero 9 wins 60%, but only beside heroes and against enemies that suit it: its pairs say so
    already. Hero 10 wins as much against everybody."""
    fits = {(9, n): (4_000, 0.62, 0.02) for n in range(1, 6)}
    coach = Coach(CATALOG, None, matches(tmp_path, winners=(9, 10), partners=fits))
    found = strength(coach)
    assert found.own(sid(9)) < found.own(sid(10)) - 3
    assert found.pair(sid(9), sid(1)) > 1.5


def test_what_the_skills_say_fills_in_where_nobody_counted(tmp_path):
    texts = {6: "All Heroes cannot revive.", 1: "Revives all dead allies.",
             2: "Revives all dead allies."}
    coach = Coach(world(texts), None, matches(tmp_path, enemies=both({
        (1, 6): (20_000, 0.55, 0.05)})))
    found = strength(coach)
    assert found.gap(sid(2), sid(6)) < -1  # nothing counted: the text decides
    assert found.gap(sid(1), sid(6)) > 4.5  # thousands of matches say otherwise
    assert found.gap(sid(3), sid(6)) == 0.0
    assert found.pair(sid(2), sid(6)) < -1  # and beside each other as well


# The order it gives

def test_an_answer_that_nearly_always_comes_is_reckoned_with(tmp_path):
    """The first pick is the most exposed of all: five answers are still to come. One of them a
    ban can take at the end, two of them not."""
    lost = {(3, n): (4_000, 0.35, -0.15) for n in range(1, 21) if n not in (3, 4)}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(lost), partners={
        (3, n): (4_000, 0.54, 0.04) for n in (24, 25, 26, 27)}))
    mine = roster(3, 4, *range(24, 33))
    advice = thought(coach, drafted(MINE), mine)
    assert suggested(advice)[0] != sid(3)
    # The same hero, once those who beat it are gone.
    late = thought(coach, drafted(MINE, picks=(24, 34, 35, 25, 26, 36, 33, 31)), mine)
    assert suggested(late)[0] == sid(3)


def test_a_partner_with_ban_protection_is_worth_more(tmp_path):
    """The same pair counts by how probably both of them fight."""
    stats = matches(tmp_path, partners={(11, 1): GOOD}, banned=(1,))
    coach = Coach(CATALOG, None, stats)
    worth = {}
    for name, picks in (("open", (1, 21, 22, 2, 3, 23, 24, 4)),
                        ("safe", (2, 21, 22, 3, 1, 23, 24, 4))):
        draft = drafted(MINE, picks=picks)
        table = coach._table(Situation(draft, EVERYBODY, group="top"))
        told = Ahead(table, coach._observations("top"), coach.roles).think([sid(11), sid(12)])
        worth[name] = told.outlooks[sid(11)].worth - told.outlooks[sid(12)].worth
    assert worth["safe"] > worth["open"] + 1


def test_the_last_pick_is_judged_as_part_of_a_whole_team(tmp_path):
    """Small results against each of them together outweigh one large one."""
    small = {(11, enemy): (4_000, 0.53, 0.03) for enemy in (21, 22, 23, 24, 25)}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(
        small | {(12, 21): (4_000, 0.58, 0.08)})))
    draft = drafted(THEIRS, picks=(21, 1, 2, 22, 23, 3, 4, 24, 25))
    advice = thought(coach, draft)
    assert suggested(advice)[0] == sid(11) and not advice.suggestions[0].general
    first = advice.suggestions[0].outlook
    assert len(first.four) == 4 and first.lost and first.lost != sid(3)
    told = [r.text for r in advice.suggestions[0].reasons if "are left" in r.text]
    assert told and told[0].startswith("If they ban ")


def test_a_card_names_the_enemy_it_is_weak_to(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, winners=(11,), enemies=both({
        (11, 21): (4_000, 0.40, -0.10), (11, 22): (4_000, 0.60, 0.10)})))
    advice = thought(coach, drafted(MINE, picks=(1, 21, 22)))
    card = next(s for s in advice.suggestions if s.hero == sid(11))
    assert card.headline == "Strong against Sample Hero 22, but weak to Sample Hero 21"


def test_what_the_library_and_the_player_say_stays(tmp_path):
    book = library(reviewed("counter-a", (14,), (2,), confidence="high"))
    coach = Coach(CATALOG, book, matches(tmp_path))
    advice = thought(coach, drafted(THEIRS, picks=(2,)))
    assert suggested(advice)[0] == sid(14)
    coach = Coach(CATALOG, None, matches(tmp_path))
    control = thought(coach, drafted(THEIRS, picks=(2,)), playstyles=frozenset({
        Playstyle.CONTROL}))
    assert control.suggestions[0].points(Basis.STYLE) == 3


def test_the_final_ban_is_what_leaves_my_team_best_off(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both({
        (22, n): (1_000, 0.54, 0.04) for n in (1, 2, 3, 4, 5)} | {(24, 1): (1_000, 0.57, 0.07)})))
    draft = drafted(MINE, picks=(1, 21, 22, 2, 3, 23, 24, 4, 5, 25))
    advice = thought(coach, draft)
    assert advice.thought and suggested(advice)[0] == sid(22)
    assert sid(23) not in suggested(advice)  # their third pick has Ban Protection


# What it must never do

def test_only_eligible_heroes_and_always_the_same_answer(tmp_path):
    stats = matches(tmp_path, enemies=both({(3, 2): GOOD, (30, 2): GOOD}))
    mine = roster(*range(1, 16))
    draft = drafted(THEIRS, picks=(2,))
    first = thought(Coach(CATALOG, None, stats), draft, mine)
    assert first == thought(Coach(CATALOG, None, stats), draft, mine)
    assert len(first.suggestions) == 5 and set(suggested(first)) <= set(mine) - {sid(2)}
    for hero in suggested(first):
        assert draft.add(Action(Kind.PICK, MINE, hero))


def test_without_counted_matches_the_first_list_stays():
    coach = Coach(CATALOG, library(reviewed("counter-a", (1,), (2,))))
    situation = Situation(drafted(THEIRS, picks=(2,)), EVERYBODY)
    advice = coach.advise(situation)
    assert coach.think(situation, advice) is advice and not advice.thought


def test_it_can_be_stopped_and_keeps_its_time(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path))
    situation = Situation(drafted(THEIRS, picks=(2,)), EVERYBODY, group="top")
    advice = coach.advise(situation)
    with pytest.raises(Cancelled):
        coach.think(situation, advice, lambda: True)
    asked = iter([False] * 40)
    with pytest.raises(Cancelled):
        coach.think(situation, advice, lambda: next(asked, True))
    table = coach._table(situation)
    short = Ahead(table, coach._observations("top"), coach.roles, budget=0.0)
    heroes = suggested(advice)
    assert len(short.think(heroes).outlooks) == 2  # the first pair, and no time for more
    took = []
    for _ in range(3):
        started = time.perf_counter()
        coach.think(situation, advice)
        took.append(time.perf_counter() - started)
    assert min(took) < 0.4


def test_two_picks_of_one_turn_are_ordered_by_who_needs_the_protection(tmp_path):
    """Hero 11 carries the team and is often banned, so it is entered second."""
    coach = Coach(CATALOG, None, matches(tmp_path, winners=(11,), banned=(11,), partners={
        (11, 12): GOOD, (11, 3): GOOD}))
    draft = drafted(MINE, picks=(3, 21, 22))
    advice = thought(coach, draft)
    assert advice.suggestions[0].outlook.beside == (sid(11),)
    assert advice.plan.third == sid(11) and suggested(advice)[1] == sid(11)


# What the second exam of 2026-12-26 asked for

def test_the_first_hero_does_not_depend_on_the_deal(tmp_path, monkeypatch):
    """Other chances of the same kind: the first stays, or it was called close both times."""
    results = {(m, n): (3_000, 0.5 + gap, gap) for m in range(1, 15) for n in range(20, 34)
               for gap in ((m * n % 9 - 4) / 100,)}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(results)))
    mine = roster(*range(1, 15))
    drafts = [drafted(MINE), drafted(MINE, picks=(1, 21, 22)), drafted(THEIRS, picks=(
        20, 1, 2, 21, 22)), drafted(THEIRS, picks=(20, 1, 2, 21, 22, 3, 4, 23, 24))]
    first, dealt = [thought(coach, draft, mine) for draft in drafts], plays.dealt.__wrapped__
    for deal in range(1, 4):
        monkeypatch.setattr(plays, "dealt", lambda number, hero, deal=deal: dealt(
            number + 10_000 * deal, hero))
        for was, draft in zip(first, drafts, strict=True):
            now = thought(coach, draft, mine)
            assert suggested(now)[0] == suggested(was)[0] or now.close and was.close


def test_two_picks_of_one_turn_are_the_best_pair_not_the_nearest(tmp_path):
    """Heroes 11 and 12 add little by themselves, and more together than any two others."""
    coach = Coach(CATALOG, None, matches(tmp_path, partners={(11, 12): (600, 0.65, 0.15)},
                                         enemies=both({(5, 2): (1_000, 0.54, 0.04)})))
    draft = drafted(MINE, picks=(1, 21, 22, 2, 3, 23, 24))  # the last two
    advice = thought(coach, draft, roster(*range(1, 14)))
    assert set(suggested(advice)[:2]) == {sid(11), sid(12)}
    assert advice.suggestions[0].outlook.beside == (suggested(advice)[1],)


def test_own_speed_and_who_holds_everybody_back_count_within_a_limit(tmp_path):
    limit = ("At the start of battle, Speed of all Heroes except for the caster is limited to a "
             "maximum of 90% of the caster's Speed.")
    push = "Increases Combat Readiness of all allies by 30%."
    catalog = world({6: limit, 1: push}, stats={1: {"Speed": 130}})
    coach = Coach(catalog, None, matches(tmp_path))
    found = strength(coach)
    pace = Pace(found, coach.roles, None, {sid(1): 250})
    assert pace.hurries(sid(1)) and not pace.hurries(sid(2)) and pace.holds(sid(6))
    assert pace.gap(sid(1), sid(6)) == pytest.approx(found.gap(sid(1), sid(6)) - HELD)
    assert pace.gap(sid(2), sid(6)) == found.gap(sid(2), sid(6))
    assert pace.own(sid(1)) == found.own(sid(1))  # nobody knows how others build it


def test_who_never_opens_a_draft_is_not_the_first_pick(tmp_path):
    good = {(3, n): (3_000, 0.56, 0.06) for n in range(20, 34)}
    late = Coach(CATALOG, None, matches(tmp_path, enemies=both(good), late=(3,)))
    assert suggested(thought(late, drafted(MINE)))[0] != sid(3)


def test_a_warning_is_never_dropped_and_the_praise_still_names_a_hero_or_a_job():
    """The critic, 2026-12-26: "Good, but ..." says nothing; against whom?"""
    long, other = "Shepherd of the Sample", "Rose and Thorn"
    for praise, named in ((f"Makes {long} {long}", None), (f"Strong against {other} and {long}",
                          other), ("Brings damage, a front line and help for allies", None)):
        said = warned(praise, f"{long} can still answer", f"{long} is open",
                      names=("Rose", other, long), job="tank")
        good, _, bad = said.partition(", but ")
        assert long in bad and len(said) <= 60
        assert good == ("Your tank" if named is None else f"Answers {named}")
    assert warned("Brings damage, a front line and help for allies", f"{long} is open") == (
        f"{long} is open")  # nothing to name: the warning alone
    assert warned("Stands up to Sample Rose Tree", f"{long} is open", names=(
        "Sample Rose Tree",)) == (f"Answers Sample Rose Tree, but {long} is open")


def test_no_card_praises_a_team_that_is_not_there(tmp_path):
    results = {(n, m): (3_000, 0.44, -0.06) for n in range(1, 8) for m in range(20, 26)}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(results)))
    for draft in (drafted(MINE), drafted(THEIRS, picks=(20,))):
        advice = thought(coach, draft, roster(*range(1, 8)))
        for one in advice.suggestions:
            assert "in your team" not in one.headline
            assert not one.headline.startswith(("Good, ", "Good against one", "Needed", "Balanced"))


def test_weak_to_has_the_limit_that_decides_who_is_first(tmp_path):
    """Clear and at most 47 of 100, on the card and for the order of the last picks."""
    beaten = {(1, 21): (2_000, 0.465, -0.035)}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(beaten), winners=(1,)))
    judged = coach.about(Situation(drafted(THEIRS, picks=(21,)), EVERYBODY, group="top"),
                         sid(1))[0]
    assert judged.headline.endswith("weak to Sample Hero 21")
    draft = drafted(MINE, picks=(5, 21, 22, 6, 7, 23, 24))  # my fourth and fifth pick
    advice = thought(coach, draft, roster(1, *range(5, 14)))
    assert suggested(advice)[0] != sid(1)
    seen = coach._observations("top")
    assert seen.beaten(sid(1), sid(21)) and not seen.beaten(sid(21), sid(1))


def test_the_best_reason_names_the_plan_it_breaks(tmp_path):
    """The critic's draft B: one hero takes what their start lives on, and nobody said so."""
    known = {n: hero(n, *skills) for n, skills in {
        6: ((PUSHES_BACK, 6),), 7: ((FILLED, None), (AGAIN, 5)), 1: ((NO_SPIRIT, None),)}.items()}
    catalog = world()
    catalog = replace(catalog, heroes=tuple(
        known.get(n, one) for n, one in enumerate(catalog.heroes, 1)))
    assert sequence((known[6], known[7])) and not sequence((known[6], known[7]), (known[1],))
    coach = Coach(catalog, None, matches(tmp_path))
    situation = Situation(drafted(MINE, picks=(2, 6, 7)), EVERYBODY, group="top")
    judged = coach.about(situation, sid(1))[0]
    assert any(r.text == "With it, Sample Hero 07 no longer acts right after Sample Hero 06."
               and r.points == 3 for r in judged.reasons)
    # And in the plan for the fight: whoever does it has to live.
    speeds = {sid(n): RosterEntry(sid(n), READY) for n in range(1, 41)}
    done = drafted(MINE, picks=(1, 6, 7, 2, 3, 8, 9, 4, 5, 10), final=((MINE, 10), (THEIRS, 5)))
    lines = [point.text for point in ask(coach, done, speeds).fight.careful]
    assert any(line.startswith("Keep Sample Hero 01 alive: ") for line in lines)
