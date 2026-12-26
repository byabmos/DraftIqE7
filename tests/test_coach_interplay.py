"""Skills and passives count before the pick and the ban, and decide who gets Ban Protection.
All heroes are invented; only the wording follows the game."""

import pytest

from coach_world import EVERYBODY, MINE, THEIRS, ask, drafted, matches
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.interplay import MOST
from draftiqe7.coach.model import Basis, Situation
from draftiqe7.coach.ranking import Ranking
from stats_samples import sid
from test_coach_fight import world

ALL = "Attacks all enemies."
FED = "After an ally uses an attack that targets all enemies, activates Sample Wave."
STUNG = "After suffering an attack that targets all allies, activates Sample Wave."
IMMORTAL = "Grants immortality to all allies for 1 turn."
WATCHES = ("At the end of someone's turn, when an enemy has immortality, increases Combat "
           "Readiness of the caster by 50%.")
REVIVES = "Revives a dead ally."
NO_REVIVAL = "All Heroes cannot revive."


def skills(reasons):
    return [r for r in reasons if r.basis is Basis.SKILLS]


def about(coach, hero, picks, first=THEIRS, group=None):
    draft = drafted(first, picks=picks)
    return coach.about(Situation(draft, EVERYBODY, group=group), sid(hero))[0]


def test_a_pick_that_sets_off_an_enemy_is_warned_of():
    coach = Coach(world({1: STUNG, 2: ALL}))
    judged = about(coach, 2, (1,))
    [risk] = skills(judged.risks)
    assert risk.points == -1 and risk.heroes == (sid(1),) and STUNG in risk.why
    assert "Sample Hero 02" in risk.text and "sets off Sample Hero 01" in risk.text
    assert not skills(about(coach, 3, (1,)).risks)  # it does not attack all


def test_a_pick_that_forbids_what_an_enemy_lives_from_counts_for_it():
    coach = Coach(world({1: REVIVES, 2: NO_REVIVAL}))
    [reason] = skills(about(coach, 2, (1,)).reasons)
    assert reason.points == 2 and "cannot revive anybody" in reason.text
    assert reason.plain == "With it, Sample Hero 01 cannot revive anybody"


def test_two_of_one_team_whose_skills_work_together_whoever_comes_first():
    coach = Coach(world({3: FED, 2: ALL}))
    for one, other in ((2, 3), (3, 2)):
        judged = about(coach, one, (other,), first=MINE)
        [reason] = skills(judged.reasons)
        assert reason.points == 1 and reason.heroes == (sid(other),)
        assert reason.text == "An attack on all enemies by Sample Hero 02 sets off Sample Hero 03."


def test_a_rule_for_all_heroes_also_hits_the_own_side():
    coach = Coach(world({1: REVIVES, 2: NO_REVIVAL}))
    [risk] = skills(about(coach, 2, (1,), first=MINE).risks)
    assert risk.points == -2 and "cannot revive anybody beside" in risk.text


@pytest.mark.parametrize("won, counts", [(0.40, False), (0.60, None)])
def test_what_was_counted_is_not_counted_again(won, counts, tmp_path):
    """Clear matches the same way: only told. Clear matches the other way: not even that."""
    pairs = {(2, 1): (4_000, won, won - 0.5), (1, 2): (4_000, 1 - won, 0.5 - won)}
    coach = Coach(world({1: STUNG, 2: ALL}), None, matches(tmp_path, enemies=pairs))
    risks = skills(about(coach, 2, (1,), group="top").risks)
    if counts is None:
        assert not risks
    else:
        assert risks[0].points == 0 and "hold that already" in risks[0].text


def test_all_skills_together_have_a_limit():
    texts = {n: STUNG for n in (1, 2, 3, 4)}
    coach = Coach(world({**texts, 5: ALL}))
    risks = skills(about(coach, 5, (1, 11, 12, 2, 3, 13, 14, 4), first=THEIRS).risks)
    assert len(risks) >= 2 and sum(r.points for r in risks) >= -MOST


def test_an_enemy_my_own_skill_feeds_is_worth_a_ban(tmp_path):
    """From a lost game of the owner: an own hero granted immortality, and an enemy left
    unbanned got Combat Readiness from it."""
    coach = Coach(world({2: IMMORTAL, 1: WATCHES}), None, matches(tmp_path))
    draft = drafted(THEIRS, picks=(1, 2, 11, 12, 13, 14, 15, 16, 17, 18))
    advice = ask(coach, draft, group="top")
    judged = {s.hero: s for s in advice.suggestions}
    [reason] = skills(judged[sid(1)].reasons)
    assert reason.points == 1 and "Immortality from Sample Hero 02" in reason.text
    assert advice.suggestions[0].hero == sid(1)


GOOD = (4_000, 0.60, 0.08)


@pytest.mark.parametrize("texts, third", [({2: REVIVES}, 2), ({}, 3)])
def test_ban_protection_goes_to_whom_the_team_rests_on(texts, third, tmp_path):
    """Both answer an enemy equally well. The only one who can revive is protected, though the
    other is banned more often; without that, how often one is banned decides."""
    enemies = {(2, 12): GOOD, (12, 2): (4_000, 0.40, -0.08),
               (3, 13): GOOD, (13, 3): (4_000, 0.40, -0.08)}
    coach = Coach(world(texts), None, matches(tmp_path, enemies=enemies, banned=(3,)))
    advice = ask(coach, drafted(MINE, picks=(11, 12, 13)), group="top")
    assert {s.hero for s in advice.suggestions[:2]} == {sid(2), sid(3)}
    assert advice.plan.third == sid(third)
    said = advice.plan.third_why
    assert ("Only it can revive your team" in said) == (third == 2)
    assert ("Often banned at the end" in said) == (third == 3)
    assert said.endswith("The third pick gets Ban Protection.")


def test_what_an_ally_waits_for_is_a_reason_for_ban_protection():
    coach = Coach(world({11: FED, 2: ALL}))
    situation = Situation(drafted(MINE, picks=(11, 12, 13)), EVERYBODY)
    ranking = Ranking(coach._table(situation), coach.library, coach._observations(None),
                      coach.roles, coach._names)
    assert "The skills of Sample Hero 11 work with it" in ranking.why_third(sid(2), (sid(3),))
    assert "work with it" not in ranking.why_third(sid(3), (sid(2),))
