"""The second look at finished advice: nothing contradicts itself, the field or the matches."""

import logging
from dataclasses import replace
from itertools import combinations

from coach_world import MINE, READY, THEIRS, ask, drafted, matches
from draftiqe7.coach.check import Checker, reasoned
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.evidence import Observations
from draftiqe7.coach.field import Field
from draftiqe7.coach.model import Basis, FightPlan, Outlook, Point, Reason, Spot, Suggestion
from draftiqe7.coach.passives import attacks_all
from draftiqe7.coach.turns import First, Turns
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.roster import RosterEntry
from stats_samples import sid
from test_coach_field import LIMIT, NO_COUNTER, SANCTUARY, STRIKES
from test_coach_fight import fight, world

FEEDS_ALL = "After being attacked, increases Combat Readiness of all allies by 10%."


def checker(stats=None):
    return Checker(Observations(stats, "top" if stats else None, {}), lambda hero: hero)


def thought_out(number, worth, headline="Sample words"):
    return replace(card(number, 2), outlook=Outlook(sid(number), worth), headline=headline)


def state(texts=None):
    heroes = world(texts).heroes
    return Field(heroes[:4], heroes[5:9])


def test_what_the_field_forbids_is_not_warned_of():
    check = checker()
    line = Point(sid(6), "Sample Hero 06 may counterattack when attacked.", True)
    kept = check.plan(FightPlan(leave=(line,)), state({6: STRIKES}), Turns(First.UNKNOWN))
    assert kept.leave == (line,) and not check.broken
    gone = check.plan(FightPlan(leave=(line,)), state({6: STRIKES, 1: NO_COUNTER}),
                      Turns(First.UNKNOWN))
    assert gone.leave == () and check.broken


def test_no_line_praises_who_wins_every_second_match(tmp_path):
    check = checker(matches(tmp_path, enemies={
        (6, 1): (900, 0.5, 0.04), (7, 1): (900, 0.56, 0.04)}))
    for hero, stays in ((6, False), (7, True)):
        line = Point(sid(hero), f"Sample Hero {hero:02} does well against your Sample Hero 01.")
        plan = check.plan(FightPlan(danger=line), state(), Turns(First.UNKNOWN))
        assert (plan.danger is line) is stays
    # "it" is the one named first.
    line = Point(sid(7), "Sample Hero 07 heals its team, and your Sample Hero 01 does well "
                         "against it.")
    assert checker(matches(tmp_path, enemies={(1, 7): (900, 0.48, 0.04)})).plan(
        FightPlan(first=line), state(), Turns(First.UNKNOWN)).first is None


def test_nobody_is_first_target_and_left_alone_at_once():
    check, line = checker(), Point(sid(6), "Sample Hero 06 falls quickly.")
    plan = check.plan(FightPlan(first=line, leave=(Point(sid(6), "Hits can set it off."),)),
                      state(), Turns(First.UNKNOWN))
    assert plan.first is None and len(plan.leave) == 1


def test_who_does_not_fight_is_in_no_line():
    plan = checker().plan(FightPlan(danger=Point(sid(20), "Somebody else.")), state(),
                          Turns(First.UNKNOWN))
    assert plan.danger is None


def test_a_place_against_the_heros_own_skill_is_never_called_good():
    texts = {2: "When the caster is in the back row, the effect is not activated."}
    places = ((Spot.BACK, Point(sid(2), "many put a fragile hero here")),)
    (spot, point), = checker().plan(FightPlan(places), state(texts), Turns(First.UNKNOWN)).places
    assert spot is Spot.BACK and point.text == "fails at the back (skill 2)" and point.sure


def test_an_opening_against_a_warning_of_the_same_plan_says_its_price():
    texts = {2: "Attacks all enemies, dispelling two buffs from all enemies.", 6: FEEDS_ALL}
    plan = fight(world(texts), speeds={1: 200, 2: 270, 3: 210, 4: 180}.items())
    assert [point.hero for point in plan.leave] == [sid(6)]
    assert plan.start.endswith("It also hits Sample Hero 06, see above.")


def test_what_was_changed_is_written_down_without_names(caplog):
    with caplog.at_level(logging.INFO, LOGGER_NAME):
        checker().plan(FightPlan(danger=Point(sid(20), "Somebody else.")), state(),
                       Turns(First.UNKNOWN))
    assert "a hero who does not fight" in caplog.text
    assert "sample" not in caplog.text and "Somebody" not in caplog.text


def card(number, points, basis=Basis.OBSERVED, **more):
    return Suggestion(sid(number), (Reason(basis, "Sample.", points, (sid(6),), **more),), (), ())


def test_the_first_suggestion_has_a_reason_if_anybody_near_it_has():
    habit, proven, far = card(1, 3, Basis.MET), card(2, 2), card(3, 0)
    assert not reasoned(habit) and reasoned(proven)
    assert [s.hero for s in checker().suggestions((habit, proven, far))] == [
        sid(2), sid(1), sid(3)]
    ahead = card(1, 9, Basis.MET)
    assert checker().suggestions((ahead, proven))[0] is ahead  # not near it


def test_the_first_one_is_not_beaten_by_somebody_there_if_another_is_as_good():
    first, other, far = thought_out(1, 5.0), thought_out(2, 3.5), thought_out(3, 2.0)
    beaten = {sid(1)}.__contains__
    assert checker().suggestions((first, other, far), beaten, True)[0] is other
    assert checker().suggestions((first, other, far), beaten)[0] is first  # an early pick
    assert checker().suggestions((first, far), beaten, True)[0] is first  # not near it
    # Neither does the rule about reasons put a beaten one there.
    habit = replace(card(4, 3, Basis.MET), outlook=Outlook(sid(4), 3.0))
    close = thought_out(1, 2.5)
    assert checker().suggestions((habit, close), beaten, True)[0] is habit


def test_the_first_card_never_says_loses_too_often():
    loses = thought_out(1, 5.0, "Fits your playstyle, but loses too often")
    other, far = thought_out(2, 3.5), thought_out(3, 1.0)
    found = checker().suggestions((loses, other, far))
    assert found[0] is other and found[1] is loses
    alone = checker().suggestions((loses, far))
    assert alone[0].hero == sid(1)
    assert alone[0].headline == "Fits your playstyle, but wins under half"


def test_every_card_says_something(tmp_path):
    stats = matches(tmp_path, enemies={(9, 2): (400, 0.52, 0.02)})
    advice = ask(Coach(world(), None, stats), drafted(THEIRS, picks=(2,)), {
        sid(n): RosterEntry(sid(n), READY) for n in (3, 4, 8, 9, 10)}, group="top")
    assert len(advice.suggestions) == 5
    said = {s.hero: s.headline for s in advice.suggestions}
    assert said[sid(9)] == "Holds against Sample Hero 02"


def test_no_plan_of_these_heroes_advises_what_it_warns_of():
    """All pairs of eleven kinds of skill on both sides."""
    kinds = [STRIKES, FEEDS_ALL, NO_COUNTER, LIMIT, SANCTUARY, "Attacks all enemies.",
             "Attacks all enemies, dispelling two buffs from all enemies.",
             "Pierces the foremost enemy Hero with light, inflicting detain.",
             "Revives a dead ally with 50% Health.", "Grants immortality to all allies.",
             "At the start of the first battle, grants mana field."]
    speeds = {1: 200, 2: 270, 3: 210, 4: 180}.items()
    for one, other in combinations(kinds, 2):
        for texts in ({2: one, 6: other}, {2: other, 6: one}, {2: one, 3: other, 6: one, 7: other}):
            catalog = world(texts)
            plan = fight(catalog, speeds=speeds)
            left = {point.hero for point in plan.leave}
            assert not plan.first or plan.first.hero not in left
            mine = catalog.heroes[1]
            feeds = [n for n, text in texts.items() if n > 5 and text == FEEDS_ALL]
            if feeds and attacks_all(mine) and "Begin with" in plan.start:
                assert "see above" in plan.start
            if NO_COUNTER in (texts.get(2), texts.get(3)):
                assert not any("counterattack" in point.text and "cannot" not in point.text
                               for point in (*plan.leave, *plan.careful))


def test_the_check_leaves_a_sound_plan_as_it_is():
    plan = fight(world({6: STRIKES}))
    check = checker()
    assert check.plan(plan, state({6: STRIKES}), Turns(First.UNKNOWN)) == plan
    assert not check.broken and MINE is not THEIRS


def test_the_check_takes_whom_the_plan_counts_on_out_of_the_front():
    texts = {6: "Pierces the foremost enemy Hero with light, inflicting detain."}
    places = ((Spot.FRONT, Point(sid(1), "")), (Spot.TOP, Point(sid(2), "")))
    line = Point(sid(1), "First B, then skill 3 of A.", True, later=True)
    plan = checker().plan(FightPlan(places, careful=(line,)), state(texts), Turns(First.UNKNOWN))
    assert [(spot, point.hero) for spot, point in plan.places] == [
        (Spot.FRONT, sid(2)), (Spot.TOP, sid(1))]
    calm = checker().plan(FightPlan(places, careful=(line,)), state(), Turns(First.UNKNOWN))
    assert calm.places[0][1].hero == sid(1)  # nobody takes the front away
