"""A team of four against a fixed defence, by skill texts and elements. All heroes invented."""

import pytest

from draftiqe7.coach.arena import DIFFERENT, TEAM, Arena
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
    return Arena(coach._reader, coach.roles)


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
