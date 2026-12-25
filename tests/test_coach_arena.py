"""A team of four against a fixed defence, by skill texts and elements. All heroes invented."""

from pathlib import Path

import pytest

from draftiqe7.coach import arena as arena_module
from draftiqe7.coach.arena import DIFFERENT, TEAM, Arena, Own
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import Spot
from draftiqe7.roster import Playstyle
from stats_samples import sid
from test_coach_fight import world

REVIVES = "Revives a dead ally."
NO_REVIVAL = "All Heroes cannot revive and cannot be granted immortality."
IMMORTAL = "Grants immortality to all allies for 1 turn."
STRIPS = "Attacks all enemies, dispelling all buffs."
COUNTERS = "When attacked, has a 30% chance to counterattack."
NO_COUNTERS = "All Heroes except for the caster cannot counterattack."
ONLY_IN_FRONT = "When the caster is in the front row, grants increased Attack to the caster."
DEFENCE = [sid(n) for n in (1, 2, 3, 4)]
MINE = [sid(n) for n in range(11, 21)]


def arena(texts=None, elements=None, stats=None):
    coach = Coach(world(texts, elements, stats))
    return Arena.of(coach)


def heroes(team):
    return {member.hero for member in team.members}


@pytest.mark.parametrize(("danger", "answer", "said"), [
    (REVIVES, NO_REVIVAL, "Stops the revival by Sample Hero 01"),
    (IMMORTAL, STRIPS, "Can take away the Immortality from Sample Hero 01"),
    (IMMORTAL, NO_REVIVAL, "Can take away the Immortality from Sample Hero 01"),
    (COUNTERS, NO_COUNTERS, "Stops the counterattacks of Sample Hero 01"),
])
def test_whoever_answers_a_danger_is_in_the_team_and_says_so(danger, answer, said):
    advice = arena({1: danger, 15: answer}).advise(DEFENCE, MINE)
    [(text, able)] = advice.dangers
    assert "Sample Hero 01" in text and able == (sid(15),)
    member = next(m for m in advice.teams[0].members if m.hero == sid(15))
    assert member.why[0] == said and len(member.why) == len(set(member.why))


def test_what_a_defence_forbids_itself_is_no_danger():
    """Found with real heroes: one of them stopped the counterattacks of its own team."""
    advice = arena({1: COUNTERS, 2: NO_COUNTERS}).advise(DEFENCE, MINE)
    assert not advice.dangers


def test_the_better_element_counts_for_and_the_weaker_one_against():
    elements = {**dict.fromkeys((1, 2, 3, 4), "Earth"), **dict.fromkeys(range(11, 15), "Fire"),
                **dict.fromkeys(range(15, 21), "Ice")}
    attackers = {n: {"Attack": 1400} for n in range(11, 21)}  # else nobody is there to hit
    best = arena(None, elements, attackers).advise(DEFENCE, MINE).teams[0]
    assert heroes(best) == {sid(n) for n in range(11, 15)}
    assert all("better element" in member.why[0] for member in best.members)


def test_only_heroes_of_the_pool_four_of_them_and_real_alternatives():
    advice = arena().advise(DEFENCE, MINE)
    assert len(advice.teams) > 1
    for team in advice.teams:
        assert len(heroes(team)) == TEAM and heroes(team) <= set(MINE)
        assert [spot for spot, _ in team.places] == [
            Spot.FRONT, Spot.TOP, Spot.BOTTOM, Spot.BACK]
    first, second = map(heroes, advice.teams[:2])
    assert len(first - second) >= DIFFERENT


def test_a_skill_that_names_a_place_is_followed():
    advice = arena({11: ONLY_IN_FRONT}).advise(DEFENCE, MINE[:4])
    assert dict(advice.teams[0].places)[Spot.FRONT].hero == sid(11)


def test_the_same_hero_may_stand_on_both_sides():
    advice = arena().advise(DEFENCE, DEFENCE)
    assert heroes(advice.teams[0]) == set(DEFENCE)


def test_it_says_why_there_is_no_team():
    assert "Enter the heroes" in arena().advise([], MINE).nothing
    few = arena({1: REVIVES}).advise(DEFENCE, MINE[:3])
    assert not few.teams and "four heroes" in few.nothing and few.dangers


def test_it_never_speaks_of_a_chance_to_win():
    advice = arena({1: REVIVES, 15: NO_REVIVAL}).advise(
        DEFENCE, MINE, [Playstyle.AGGRESSIVE_TEMPO])
    said = " ".join(why for team in advice.teams for m in team.members for why in m.why).casefold()
    assert "%" not in said and "win" not in said and "beats" not in said


# The player's own battles against the very same defence


def test_a_team_that_won_before_comes_first_with_its_number():
    asked = arena()
    usual = asked.advise(DEFENCE, MINE)
    team = tuple(sorted(set(MINE) - heroes(usual.teams[0])))[:TEAM]
    better, worse = Own(team, 3, 1), Own((*team[:3], MINE[0]), 1, 2)
    first, *others = asked.advise(DEFENCE, MINE, own=[worse, better]).teams
    assert heroes(first) == set(team) and first.own == better and len(first.places) == TEAM
    assert first.own.said == "Against this defense you won 3 of 4 with this team."
    assert all(other.own is None for other in others) and len(others) == 2


def test_a_team_that_only_lost_keeps_its_place_and_says_so():
    asked = arena()
    team = tuple(sorted(heroes(asked.advise(DEFENCE, MINE).teams[0])))
    first = asked.advise(DEFENCE, MINE, own=[Own(team, 0, 3)]).teams[0]
    assert heroes(first) == set(team)
    assert first.own.said == "Against this defense you lost all 3 battles with this team."


@pytest.mark.parametrize(("won", "lost"), [(1, 0), (0, 1), (1, 1), (2, 0)])
def test_fewer_than_three_battles_are_counted_but_no_share(won, lost):
    said = Own((), won, lost).said
    assert f"{won} won, {lost} lost" in said and " of " not in said and "%" not in said


def test_a_winning_team_with_a_hero_who_is_not_ready_is_not_suggested():
    asked = arena()
    team = (MINE[0], MINE[1], MINE[2], sid(30))
    advice = asked.advise(DEFENCE, MINE, own=[Own(team, 5, 0)])
    assert all(sid(30) not in heroes(team) for team in advice.teams)


def test_four_heroes_of_the_players_own_choice_are_judged_alike():
    asked = arena({1: REVIVES, 15: NO_REVIVAL})
    four = (sid(30), sid(15), sid(31), sid(32))  # not one of the pool
    team = asked.judge(four, DEFENCE, [Own(tuple(sorted(four)), 1, 0)])
    assert heroes(team) == set(four) and len(team.places) == TEAM and team.own.won == 1
    assert next(m for m in team.members if m.hero == sid(15)).why[0].startswith("Stops")


def test_a_defence_nobody_knows_still_gets_a_team_and_no_claims():
    advice = arena().advise(["unlisted:Brand New"], MINE)
    assert advice.teams and not advice.nothing and not advice.dangers and not advice.leave
    said = " ".join(why for team in advice.teams for m in team.members for why in m.why)
    assert "Brand New" not in said


def test_no_other_part_of_the_coach_knows_the_arena():
    """No Arena result may reach the advice for World Arena, nor its figures the Arena."""
    folder = Path(arena_module.__file__).parent
    for path in folder.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if path.name != "arena.py":
            assert "coach.arena" not in text and "db.arena" not in text, path.name
        else:
            assert "stats" not in text.replace("base stats", "") and "learning" not in text


def test_a_team_that_lost_more_than_it_won_does_not_come_first():
    asked = arena({1: REVIVES, 15: NO_REVIVAL})
    plain = asked.advise(DEFENCE, MINE)
    poor = tuple(sorted(one for one in MINE if one not in heroes(plain.teams[0])))[:TEAM]
    assert heroes(asked.advise(DEFENCE, MINE, own=[Own(poor, 1, 4)]).teams[0]) == heroes(
        plain.teams[0])
    assert heroes(asked.advise(DEFENCE, MINE, own=[Own(poor, 2, 2)]).teams[0]) == set(poor)


# A Defense Team of one's own

HIT = "After being attacked, increases Combat Readiness by 20%."


def test_a_defence_is_made_of_heroes_who_act_by_themselves():
    asked = arena({12: REVIVES, 14: HIT})
    first, *others = asked.defend(MINE)
    assert {sid(12), sid(14)} <= heroes(first) and len(heroes(first)) == TEAM
    why = {member.hero: " ".join(member.why) for member in first.members}
    assert "Can revive others" in why[sid(12)] and "Combat Readiness" in why[sid(14)]
    assert all(len(heroes(first) - heroes(other)) >= DIFFERENT for other in others)
    assert [spot for spot, _ in first.places] == [Spot.FRONT, Spot.TOP, Spot.BOTTOM, Spot.BACK]


def test_a_passive_counts_only_if_attackers_often_set_it_off():
    """Hardly anybody revives, so forbidding it is worth nothing in a defence."""
    asked = arena({12: NO_REVIVAL, 30: REVIVES})
    assert not next(iter(asked.guard([sid(12)]).members)).why


def test_a_defence_does_not_rest_on_one_element():
    elements = {**dict.fromkeys((11, 12, 13, 14), "Fire"),
                **dict(zip((15, 16, 17, 18, 19, 20), ("Ice", "Earth", "Light") * 2, strict=True))}
    teams = arena({n: HIT for n in range(11, 21)}, elements).defend(MINE)
    fire = {sid(n) for n in (11, 12, 13, 14)}
    assert teams and all(len(heroes(team) & fire) <= 2 for team in teams)


def test_no_defence_from_fewer_than_four():
    assert arena().defend(MINE[:3]) == ()
