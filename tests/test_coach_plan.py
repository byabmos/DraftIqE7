"""The whole team: what it needs, whom it stands on, and what the playstyle makes of it."""

import random

import pytest

from coach_world import (
    CATALOG,
    EVERYBODY,
    MINE,
    READY,
    THEIRS,
    ask,
    drafted,
    evident,
    library,
    matches,
    roster,
    suggested,
)
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import Basis, Situation
from draftiqe7.coach.plan import OPEN
from draftiqe7.coach.shape import missing
from draftiqe7.draft.choices import next_target
from draftiqe7.draft.rules import current_rules
from draftiqe7.draft.state import Action, Draft, Kind
from draftiqe7.roster import Playstyle, RosterEntry
from stats_samples import sid
from test_knowledge import reviewed

# In the invented game 2, 4, 7, 9 and 12 deal damage; 5, 10, 15 and 20 stand in front and
# help allies; 39 only stands in front, 35 and 40 only help; 1, 3, 6, 8 and 11 do none of it.
# 11, 16 and 21 stun.
GOOD, SOME = (2_000, 0.60, 0.10), (2_000, 0.55, 0.035)  # 6 points, and 2
NEED = "You still need help for your allies"


def both(pairs):
    return pairs | {(b, a): (n, round(1 - win, 4), -gap) for (a, b), (n, win, gap) in pairs.items()}


def best(advice):
    return advice.suggestions[0]


def entered(first, *picks, final=()):
    """A draft in which 35, 39 and 40 are still free: each of them meets one need alone."""
    return drafted(first, bans=(33, 34, 36, 38), picks=picks, final=final)


# Always five heroes

def test_without_evidence_general_choices_follow_and_the_better_results_come_first(tmp_path):
    """F40: the list was empty on the player's turn."""
    coach = Coach(CATALOG, None, matches(tmp_path, winners=(33,)))
    advice = ask(coach, drafted(THEIRS, picks=(2,)), group="top")
    assert len(advice.suggestions) == 5 and not evident(advice) and advice.nothing is None
    assert best(advice).hero == sid(33) and best(advice).headline == "Wins often in general"
    few = ask(coach, drafted(THEIRS, picks=(2,)), roster(2, 3, 33), group="top")
    assert suggested(few) == [sid(33), sid(3)]


def test_evidence_for_this_draft_comes_before_general_results(tmp_path):
    coach = Coach(CATALOG, None, matches(
        tmp_path, winners=(33,), enemies={(3, 2): SOME}))
    advice = ask(coach, drafted(MINE, picks=(5, 2, 9, 12)), group="top")
    assert suggested(advice)[:2] == [sid(3), sid(33)]
    assert [s.general for s in advice.suggestions] == [False, True, True, True, True]


# What the team needs

def last_pick(*mine):
    """Four of mine are there, and the opponent has all five."""
    a, b, c, d = mine
    return entered(THEIRS, 21, a, b, 22, 23, c, d, 27, 28)


def test_the_last_place_goes_to_what_the_team_lacks_unless_that_costs_much():
    draft = last_pick(2, 4, 7, 39)  # damage and a front line, nobody who helps
    small = Coach(CATALOG, library(reviewed("counter-a", (3,), (21,))))  # 4 points
    advice = ask(small, draft)
    assert best(advice).hero in {sid(n) for n in (5, 10, 15, 20)}
    assert best(advice).headline == NEED and advice.plan.needs == ("a healer or protector",)
    large = Coach(CATALOG, library(  # 6 points each: far more than the need is worth
        reviewed("counter-a", (3,), (21,), confidence="high"),
        reviewed("counter-b", (3,), (22,), confidence="high")))
    advice = ask(large, draft)
    assert best(advice).hero == sid(3)
    assert any(risk.points == -OPEN and "lack help for allies" in risk.text
               for risk in best(advice).risks)


def test_a_place_is_kept_before_the_last_pick():
    """Two places, and two needs that no hero meets at once."""
    coach = Coach(CATALOG, library(reviewed("counter-a", (3,), (21,))))
    heroes = roster(1, 2, 3, 4, 6, 8, 11, 35, 39, 40)
    draft = entered(MINE, 39, 21, 22, 6, 8, 23, 28)  # a front line, and two places
    advice = ask(coach, draft, heroes)
    assert best(advice).hero in {sid(n) for n in (2, 4, 35, 40)}


def test_a_need_that_no_ready_hero_meets_holds_nothing_against_anybody():
    coach = Coach(CATALOG, library(reviewed("counter-a", (3,), (21,))))
    advice = ask(coach, last_pick(2, 4, 7, 39), roster(2, 3, 4, 6, 7, 39))
    assert best(advice).hero == sid(3) and best(advice).points(Basis.FACT) == 0


def test_the_only_hero_left_who_helps_is_not_put_off(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, winners=(3,)))
    draft = entered(THEIRS, 21, 2, 39, 22, 23, 4)  # one pick now, and one after two of theirs
    several = ask(coach, draft, roster(2, 3, 4, 6, 8, 35, 39, 40), group="top")
    assert suggested(several)[0] == sid(3)
    single = ask(coach, draft, roster(2, 3, 4, 6, 8, 39, 40), group="top")
    assert suggested(single)[0] == sid(40) and best(single).headline == NEED


@pytest.mark.parametrize("seed", range(12))
def test_after_five_first_suggestions_nothing_is_open_that_was_cheap_to_fill(
        seed, tmp_path_factory):
    chance = random.Random(seed)
    pairs = {(a, b): (2_000, 0.5 + gap, gap) for a in range(1, 41)
             for b in chance.sample(range(1, 41), 12) if a != b
             and (gap := chance.uniform(-0.12, 0.12))}
    coach = Coach(CATALOG, None, matches(tmp_path_factory.mktemp("stats"), pairs, both(pairs)))
    heroes = {sid(n): RosterEntry(sid(n), READY) for n in chance.sample(range(1, 41), 18)}
    draft, last = Draft(current_rules(), (MINE, THEIRS)[seed % 2]), None
    while (target := next_target(draft)).kind is not Kind.FINAL_BAN:
        hero = chance.choice(draft.legal(target.kind, target.side, [h.id for h in CATALOG.heroes]))
        if target == next_target(draft) and target.side is MINE and target.kind is Kind.PICK:
            last = draft, best(ask(coach, draft, heroes, group="top"))
            hero = last[1].hero
        draft = draft.add(Action(target.kind, target.side, hero))
    before, chosen = last
    for need in missing(draft.picks(MINE), coach.roles):
        for hero in before.legal(Kind.PICK, MINE, heroes):
            if coach.roles.set(hero) & set(need.roles):
                judged, _ = coach.about(Situation(before, heroes, group="top"), hero)
                assert judged.total <= chosen.total


# The protected third pick

@pytest.mark.parametrize("picks", [(1, 2, 6), (2, 1, 3, 6, 8)])
def test_of_two_picks_the_one_often_banned_goes_third(picks, tmp_path):
    """Second and third pick for the side that opens, third and fourth for the other."""
    first = MINE if len(picks) == 3 else THEIRS
    enemies = both({(11, 6): GOOD, (12, 2): GOOD})
    for banned, other in ((11, 12), (12, 11)):
        coach = Coach(CATALOG, None, matches(
            tmp_path / f"{len(picks)}-{banned}", enemies=enemies, banned=(banned,)))
        draft = drafted(first, picks=picks)
        advice = ask(coach, draft, group="top")
        assert advice.plan.third == sid(banned) and "Often banned" in advice.plan.third_why
        order = [banned, other] if first is THEIRS else [other, banned]
        assert suggested(advice)[:2] == [sid(n) for n in order]
        assert not advice.close  # a pair is no choice between the two
        draft = draft.add(Action(Kind.PICK, MINE, sid(order[0])))
        after = ask(coach, draft, group="top")
        assert suggested(after)[0] == sid(order[1])
        assert after.plan.third == (sid(banned) if first is MINE else None)


def test_a_hero_often_banned_is_worth_less_outside_the_third_place(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies={(11, 2): GOOD}, banned=(11,)))
    def habit(draft):
        judged, _ = coach.about(Situation(draft, EVERYBODY, group="top"), sid(11))
        assert judged.supported and any("Banned at the end" in r.text for r in (
            *judged.reasons, *judged.risks))
        return judged.points(Basis.MET)
    assert habit(drafted(THEIRS, picks=(2,))) == -2
    assert habit(drafted(THEIRS, picks=(2, 5, 9, 6, 8))) == 2


def test_their_third_pick_has_to_be_answered_and_is_named_until_it_is():
    coach = Coach(CATALOG, library(
        reviewed("counter-a", (3,), (2,)), reviewed("counter-b", (4,), (6,)),
        reviewed("counter-c", (7,), (8,))))
    draft = drafted(MINE, picks=(5, 2, 6, 9, 10, 8))  # 8 is their third
    advice = ask(coach, draft)
    assert advice.plan.fixed == (sid(8),) and advice.ahead
    assert best(advice).hero == sid(7) and "Ban Protection" in best(advice).reasons[0].text
    assert best(advice).headline == "Strong against Sample Hero 08"
    answered = draft.add(Action(Kind.PICK, THEIRS, sid(21))).add(Action(Kind.PICK, MINE, sid(7)))
    assert ask(coach, answered).plan.fixed == ()


# The playstyle

def test_a_style_decides_between_near_heroes_and_not_against_a_clear_answer(tmp_path):
    draft = drafted(MINE, picks=(5, 2, 9, 12))
    control = frozenset({Playstyle.CONTROL})
    near = Coach(CATALOG, None, matches(tmp_path / "1", enemies={(3, 2): (2_000, 0.56, 0.06),
                                                                 (11, 2): SOME}))
    assert suggested(ask(near, draft, group="top"))[:2] == [sid(3), sid(11)]
    styled = ask(near, draft, group="top", playstyles=control)
    assert suggested(styled)[:2] == [sid(11), sid(3)] and styled.plan.styles == ("Control",)
    far = Coach(CATALOG, None, matches(tmp_path / "2", enemies={(3, 2): GOOD, (11, 2): SOME}))
    assert suggested(ask(far, draft, group="top", playstyles=control))[0] == sid(3)


def test_a_style_never_lifts_a_hero_who_clearly_loses(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both({(2, 11): SOME})))
    situation = Situation(drafted(THEIRS, picks=(2,)), EVERYBODY, group="top",
                          playstyles=frozenset({Playstyle.CONTROL}))
    assert coach.about(situation, sid(11))[0].points(Basis.STYLE) == 0
    assert coach.about(situation, sid(16))[0].points(Basis.STYLE) == 3


def test_a_hero_who_fits_the_style_but_is_risky_says_so(tmp_path):
    coach = Coach(CATALOG, None, matches(
        tmp_path, enemies=both({(2, 11): GOOD, (11, 6): GOOD})))
    advice = ask(coach, drafted(THEIRS, picks=(2, 5, 9, 6, 8)), group="top",
                 playstyles=frozenset({Playstyle.CONTROL}))
    judged = next(s for s in advice.suggestions if s.hero == sid(11))
    assert judged.headline == "Strong against Sample Hero 06, but weak to Sample Hero 02"


def test_standard_means_balanced(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, winners=(3,)))
    draft = drafted(THEIRS, picks=(2, 4, 7))  # two who deal damage, three places left
    assert suggested(ask(coach, draft, group="top"))[0] == sid(3)
    balanced = ask(coach, draft, group="top", playstyles=frozenset({Playstyle.STANDARD}))
    # Somebody who wins ten points more than the average is not near the others; of them, yes.
    near = [hero for hero in suggested(balanced) if hero != sid(3)]
    assert near[0] in {sid(n) for n in (5, 10, 15, 20)}


def test_pre_bans_go_for_who_breaks_the_style(tmp_path):
    mine = roster(*range(1, 21), 21, 22)
    stuns, others = (1, 6, 11, 16, 21), (3, 8, 13, 18, 22)
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=(
        {(30, n): GOOD if n in stuns else (2_000, 0.5, 0.0) for n in range(1, 23)}
        | {(31, n): GOOD if n in others else (2_000, 0.5, 0.0) for n in range(1, 23)})))
    draft = Draft(current_rules(), MINE)
    plain = ask(coach, draft, mine, group="top")
    styled = ask(coach, draft, mine, group="top", playstyles=frozenset({Playstyle.CONTROL}))
    assert set(suggested(plain)) == set(suggested(styled)) == {sid(30), sid(31)}
    assert plain.close and best(styled).hero == sid(30)
    assert "5 of your 5 ready heroes" in next(
        r.text for r in best(styled).reasons if r.basis is Basis.STYLE)


# The final ban and the review

def test_the_final_ban_always_names_one(tmp_path):
    draft = drafted(THEIRS, picks=(8, 1, 11, 12, 13, 14, 15, 16, 17, 18))
    advice = ask(Coach(CATALOG, None, matches(tmp_path)), draft, group="top")
    assert advice.close and len(advice.suggestions) == 4 and best(advice).headline


def review_of(coach, draft, heroes=None):
    return {line.title: line for line in ask(coach, draft, heroes).review}


def test_the_review_blames_nobody_for_a_gap_the_advice_left():
    coach = Coach(CATALOG, library(reviewed("counter-a", (3,), (21,))))
    ending = ((MINE, 21), (THEIRS, 2))
    gap = "Nobody brings help for allies"
    # Nobody ready could have helped; then everybody could, and the player took another hero.
    draft = entered(THEIRS, 21, 2, 4, 22, 23, 7, 39, 27, 28, 3, final=ending)
    assert review_of(coach, draft, roster(2, 3, 4, 7, 39))[gap].good is None
    skipped = review_of(coach, draft)[gap]
    assert skipped.good is False and "first suggestion for your last pick" in skipped.text


def test_the_review_says_what_the_ban_took_and_nothing_that_nobody_can_know():
    coach = Coach(CATALOG, library(reviewed("counter-a", (3,), (21,))))
    draft = entered(THEIRS, 21, 2, 5, 22, 23, 7, 39, 27, 28, 3,
                    final=((MINE, 21), (THEIRS, 5)))
    lines = review_of(coach, draft)
    assert lines["What the ban took"].good is None
    assert "Sample Hero 05" in lines["What the ban took"].text
    assert not {"Nothing on record", "Turn order"} & set(lines)
    assert not any("unknown" in line.text for line in lines.values())
