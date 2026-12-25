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
    assert advice.teams and not advice.nothing and not advice.dangers
    assert not advice.stronger and not advice.tough and not advice.places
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


# Fought on Auto: who hits whom, bait, and what needs a moment

STURDY = {"Attack": 900, "Health": 9000, "Defense": 900}
FRAGILE = {"Attack": 1500, "Health": 4000, "Defense": 400}


def test_the_better_element_leads_the_hits_then_whoever_takes_the_least():
    elements = {1: "Fire", 11: "Earth", 12: "Ice", 13: "Light", 14: "Light"}
    stats = {1: FRAGILE, 13: FRAGILE}
    asked = arena(None, elements, stats)
    first = asked.judge(MINE[:4], [sid(1)]).first
    assert first.hero == sid(11) and not first.sure  # Earth is weak to Fire
    assert first.text == ("They probably hit Sample Hero 11 first: Sample Hero 01 has the better "
                          "element.")
    first = asked.judge([sid(n) for n in (12, 13, 14, 15)], [sid(1)]).first
    assert first.hero == sid(13) and "takes the least" in first.text


def _auto_worth(asked, team):
    theirs = asked._known(DEFENCE)
    return arena_module._Auto(asked, theirs, team, {one: (0, (), {}) for one in team}).worth(
        tuple(team))


def test_whom_my_team_hits_first_by_the_same_rule():
    asked = arena({3: HIT}, {3: "Earth", 11: "Fire"}, {11: FRAGILE})
    team = asked.judge(MINE[:4], DEFENCE)
    target = team.target
    assert target.hero == sid(3) and "Sample Hero 11 has the better element" in target.text
    calm = arena(None, {3: "Earth", 11: "Fire"}, {11: FRAGILE})
    worth = [_auto_worth(one, MINE[:4]) for one in (asked, calm)]
    assert worth[0] == worth[1] - arena_module.FED  # the hits feed hero 3


def test_a_sturdy_hero_who_draws_their_hits_is_bait():
    elements = {1: "Fire", 11: "Earth", 12: "Ice"}
    asked = arena(None, elements, {1: FRAGILE, 11: STURDY, 12: FRAGILE})
    team = asked.judge(MINE[:4], [sid(1)])
    assert team.first.hero == sid(11) and team.bait and not team.alone
    assert team.members[[m.hero for m in team.members].index(sid(11))].why[0] == (
        "Draws their first hits, and is sturdy")
    assert sid(11) in heroes(asked.advise([sid(1)], MINE).teams[0])
    # Not if an own damage dealer is weak to them as well: it would be hit soon after.
    weak = arena(None, elements | {12: "Earth"}, {1: FRAGILE, 11: STURDY, 12: {
        "Attack": 1500, "Health": 9500, "Defense": 950}})
    assert not weak.judge(MINE[:4], [sid(1)]).bait


def test_the_only_damage_dealer_should_not_fall_first():
    elements = {1: "Fire", 11: "Earth"}
    asked = arena(None, elements, {1: FRAGILE, 11: FRAGILE})
    team = asked.judge(MINE[:4], [sid(1)])
    assert team.first.hero == sid(11) and team.alone and "Nobody else here brings" in (
        team.first.text)


@pytest.mark.parametrize(("text", "share"), [
    ("Revives a dead ally.", 0.5),  # on a turn of its own, whether it is the moment or not
    ("When an ally dies, revives a dead ally.", 1.0)])
def test_what_waits_for_its_moment_counts_half(text, share):
    asked = arena({11: text})
    hero = asked._reader.heroes[sid(11)]
    assert asked._share(arena_module.revives, hero) == share
    assert asked._share(arena_module.revives, asked._reader.heroes[sid(12)]) == 0


def test_soulburn_counts_for_nothing():
    text = "When using Soulburn, revives a dead ally. Attacks the enemy."
    asked = arena({1: text, 12: text})
    assert not asked.advise(DEFENCE, MINE).dangers
    assert "revives" not in asked._reader.heroes[sid(12)].skills[1].description
    assert not any("revive" in why for team in asked.defend(MINE) for member in team.members
                   for why in member.why)


def test_a_place_counts_only_where_a_skill_names_it():
    aims = "Attacks the foremost enemy."
    asked = arena({1: ONLY_IN_FRONT, 2: aims, 12: aims}, {3: "Earth", 12: "Fire"},
                  {12: {"Attack": 1500}})
    right, wrong = [sid(n) for n in (1, 2, 3, 4)], [sid(n) for n in (3, 2, 4, 1)]
    said = {point.hero: (spot, point.text) for spot, point in asked.advise(right, MINE).places}
    assert said[sid(1)] == (Spot.FRONT, "works only in front (skill 2)")
    assert said[sid(2)] == (Spot.TOP, "skill 2 hits whoever stands in your Front")
    said = {point.hero: (spot, point.text) for spot, point in asked.advise(wrong, MINE).places}
    assert said[sid(1)] == (Spot.BACK, "works only in front (skill 2), so not here")
    # Hero 12 always hits the one in front, and has the better element against hero 3.
    why = {m.hero: " ".join(m.why) for m in asked.judge(MINE[:4], wrong).members}
    assert "Always hits their Front, Sample Hero 03" in why[sid(12)]
    why = {m.hero: " ".join(m.why) for m in asked.judge(MINE[:4], right).members}
    assert "Always hits" not in why[sid(12)]


def test_a_defence_may_be_known_only_in_part():
    advice = arena({3: REVIVES}).advise([None, None, sid(3), None], MINE)
    assert advice.teams and advice.dangers and advice.teams[0].target.hero == sid(3)
    assert "Enter" in arena().advise([None] * 4, MINE).nothing


def test_what_gets_stronger_by_being_hit_and_what_is_only_tough():
    advice = arena({1: HIT, 2: "When attacked, damage suffered in one attack does not exceed 51% "
                    "of max Health."}).advise(DEFENCE, MINE)
    assert [point.hero for point in advice.stronger] == [sid(1)]
    assert [point.hero for point in advice.tough] == [sid(2)]


def test_one_who_answers_a_danger_is_tried_also_out_of_many():
    """The best of forty by themselves may be others."""
    asked = arena({1: "When an ally dies, revives a dead ally.", 40: NO_REVIVAL},
                  {**dict.fromkeys((1, 2), "Earth"), **dict.fromkeys(range(5, 40), "Fire")},
                  {n: {"Attack": 1400} for n in range(5, 40)})
    advice = asked.advise(DEFENCE, [sid(n) for n in range(5, 41)])
    assert any(sid(40) in heroes(team) for team in advice.teams)


def test_a_defence_says_who_is_probably_hit_first():
    team = arena(None, None, {13: FRAGILE}).guard(MINE[:4])
    assert team.first.hero == sid(13) and "against nobody here" in team.first.text
    assert team.target is None


def test_whoever_can_be_spared_stands_in_front_of_a_skill_that_hits_the_foremost():
    """The owner's case in World Arena (2026-12-25) holds for the Arena as well."""
    asked = arena({1: "Attacks the foremost enemy."}, None, {
        11: {"Attack": 1500, "Health": 9000, "Defense": 900},  # sturdy, but all the damage
        **dict.fromkeys((12, 13, 14), {"Attack": 900, "Health": 4000, "Defense": 400})})
    calm = dict(asked.judge(MINE[:4], [sid(2)]).places)
    assert calm[Spot.FRONT].hero == sid(11)
    front = dict(asked.judge(MINE[:4], [sid(1)]).places)[Spot.FRONT]
    assert front.hero != sid(11) and front.sure and "easiest to spare" in front.text
