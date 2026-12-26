"""The state of the fight, with invented heroes: what holds for everybody before anything else."""

from dataclasses import replace

import pytest

from coach_world import READY, ask, drafted
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.field import (
    Field,
    Guards,
    Lasts,
    Rule,
    carried_by,
    guards_of,
    known_meanings,
    past_sharing,
    rules_of,
)
from draftiqe7.coach.model import Spot
from draftiqe7.coach.passives import set_off, strikes_back
from draftiqe7.coach.places import missed
from draftiqe7.coach.roles import RoleReader
from draftiqe7.models.hero import Effect
from draftiqe7.roster import RosterEntry
from draftiqe7.skills.model import Who
from stats_samples import sid
from test_coach_fight import TAKES_AWAY, fight, texts_of, world

LIMIT = ("At the start of battle, Speed of all Heroes except for the caster is limited to a "
         "maximum of 90% of the caster's Speed.")
NO_COUNTER = "All Heroes except for the caster cannot counterattack."
STRIKES = "When attacked, has a 30% chance to counterattack."
HELPS_BACK = ("After an ally except for the caster is attacked, counterattacks.")
SANCTUARY = ("Grants a stance to the caster for 3 turns. While the stance is maintained, changes "
             "the battlefield into the Sanctuary of Battle. Begins the first battle with a full "
             "skill cooldown count.")
FEAR = "Attacks all enemies, inflicting fear for 2 turns."
OFFERS = "At the start of battle, grants offering to the foremost ally."
PAST = "Attacks all enemies and when the target is a Hero, ignores damage sharing."
EFFECTS = (Effect("sample:offering", "Offering (Unique Effect)", "buff",
                  "Grants 70% damage sharing of damage received by all allies.", "sample"),
           Effect("sample:deify", "Deify", "buff",
                  "When attacked, grants 50% damage reduction.", "sample"))


def heroes(*texts, **more):
    return world(dict(enumerate(texts, 1)), **more).heroes[:len(texts)]


def field(mine, theirs=(), effects=()):
    """Texts of mine and of theirs, in that order."""
    found = heroes(*mine, *theirs)
    return Field(found[:len(mine)], found[len(mine):], known_meanings(effects)), found


# One test for each rule that reaches everybody; the list of heroes is in docs/thinking.md.

@pytest.mark.parametrize(("text", "rule", "reach", "lasts"), [
    (LIMIT, Rule.SPEED, Who.OTHERS, Lasts.STANDS),
    ("On the caster's turn, Combat Readiness increase effects of all Heroes is not applied.",
     Rule.READINESS, Who.EVERYBODY, Lasts.ITS_TURN),
    (NO_COUNTER, Rule.COUNTER, Who.OTHERS, Lasts.STANDS),
    ("Allies and enemies cannot revive.", Rule.REVIVAL, Who.EVERYBODY, Lasts.STANDS),
    ("All Heroes cannot be granted immortality.", Rule.IMMORTALITY, Who.EVERYBODY, Lasts.STANDS),
    ("Decreases Combat Readiness increase effects of all Heroes by 100%.", Rule.READINESS,
     Who.EVERYBODY, Lasts.STANDS),
    ("Enemies cannot revive.", Rule.REVIVAL, Who.ENEMIES, Lasts.STANDS),
    (SANCTUARY, Rule.BUFFS, Who.EVERYBODY, Lasts.LATER),
])
def test_rules_that_hold_for_others(text, rule, reach, lasts):
    (hero,) = heroes(text)
    found = {one.rule: one for one in rules_of(hero)}
    assert (found[rule].reach, found[rule].lasts) == (reach, lasts)
    assert found[rule].by == hero.id and found[rule].why.startswith("Skill 2: ")


def test_a_rule_reaches_whom_its_words_name_and_ends_with_its_hero():
    state, (mine, other, theirs) = field([NO_COUNTER, STRIKES], [STRIKES])
    assert state.forbidden(other.id, Rule.COUNTER) and state.forbidden(theirs.id, Rule.COUNTER)
    assert not state.forbidden(mine.id, Rule.COUNTER)  # "except for the caster"
    assert not state.able(theirs.id, strikes_back)
    after = state.without(mine.id)
    assert after.able(theirs.id, strikes_back) and mine.id not in after.heroes


def test_a_battlefield_waits_for_its_skill_and_reaches_both_sides():
    state, (_, ally, enemy) = field([SANCTUARY, FEAR], [FEAR])
    for hero in (ally, enemy):
        assert not state.forbidden(hero.id, Rule.DEBUFFS)  # not from the start on
        rule = state.over(hero.id, Rule.DEBUFFS, Lasts.LATER)
        assert rule and not rule.ready and "immune to buffs and debuffs" in rule.quote
    (loss,) = state.losses(ally.id)
    assert loss.text == ("Skill 2 of Sample Hero 02 works only before skill 2 of Sample Hero 01")


def test_who_carries_the_damage_of_a_team_and_who_gets_past_it():
    meanings = known_meanings(EFFECTS)
    offers, shares, past, plain = heroes(
        OFFERS, "Grants 40% damage sharing from the damage received by the ally.", PAST,
        "Sample blade attacks the enemy.")
    assert (carried_by(offers, meanings).front, carried_by(offers, meanings).percent) == (True, 70)
    assert (carried_by(shares).front, carried_by(shares).percent) == (False, 40)
    assert carried_by(plain) is None and past_sharing(past) == 2 and not past_sharing(plain)


def test_hits_that_do_not_arrive():
    meanings = known_meanings(EFFECTS)
    nothing, less, hidden = heroes(
        "At the start of the first battle, grants mana field.",
        "Attacks the enemy. Grants deify to the caster for 3 turns.",
        "At the start of battle, grants stealth to the caster for 1 turn.")
    (guard,) = guards_of(nothing, meanings)
    assert guard.kind is Guards.NOTHING and guard.start
    (guard,) = guards_of(less, meanings)
    assert guard.kind is Guards.LESS and guard.percent == 50 and not guard.start
    hides = known_meanings((Effect("sample:s", "Stealth", "buff", "Cannot be targeted if there are "
                                   "other allies.", "sample"),))
    assert guards_of(hidden, hides)[0].kind is Guards.HIDDEN


# What the other modules make of it

def test_a_counterattack_nobody_can_make_is_no_warning():
    """The owner's match of 2026-12-25: the warning stood there though his own hero forbade it."""
    texts = {6: HELPS_BACK.replace("an ally except for the caster", "an ally"),
             7: "After suffering an attack that targets all allies, has a 100% chance to "
                "counterattack.", 1: "Attacks all enemies."}
    warned = fight(world(texts)).careful
    assert [point.hero for point in warned] == [sid(7)]
    # Instead the plan says what keeps it so.
    assert texts_of(fight(world(texts | {2: NO_COUNTER})).careful) == [
        "Keep Sample Hero 02 alive: with it Sample Hero 06 cannot counterattack."]
    enemy, mine = heroes(texts[7], NO_COUNTER)
    state = Field((mine,), (enemy,))
    assert set_off(enemy) and not set_off(enemy, lambda fact: state.happens(enemy.id, fact))


def test_no_worth_for_being_fast_where_one_hero_keeps_everybody_slower():
    push = "Increases Combat Readiness of all allies by 30%."
    speeds = {1: 200, 2: 270, 3: 210, 4: 180}.items()
    plan = fight(world({2: push, 9: LIMIT}, stats={2: {"Speed": 130}}), speeds=speeds)
    assert plan.danger.hero == sid(9)
    assert plan.danger.text == "Sample Hero 02 cannot move first while Sample Hero 09 is there."
    # So being the opener is no job here, whom a skill that takes the foremost may not cost.
    catalog = world({2: push, 9: LIMIT, 8: TAKES_AWAY}, stats={2: {"Speed": 130}})
    mine, reader = catalog.heroes[:4], RoleReader(catalog)
    state = Field(mine, catalog.heroes[7:9])
    assert missed(mine, reader, field=state.without(sid(9)))[sid(2)] == 1.0
    assert missed(mine, reader, field=state)[sid(2)] < 1.0
    assert fight(world({2: push}), speeds=speeds).start.startswith("Of your four, Sample Hero 02")


def test_skills_of_mine_that_end_each_other_are_named_in_the_order_to_use_them():
    plan = fight(world({1: SANCTUARY, 2: FEAR}))
    (line,) = plan.careful
    assert line.text == "First Sample Hero 02, then skill 2 of Sample Hero 01." and line.sure
    assert "immune to buffs and debuffs" in line.why
    assert fight(world({2: FEAR})).careful == ()


def picked(texts, hero, mine=(2,), theirs=(6,)):
    draft = drafted(picks=(mine[0], *theirs))
    roster = {sid(n): RosterEntry(sid(n), READY) for n in range(1, 41)}
    from draftiqe7.coach.model import Situation
    return Coach(world(texts)).about(Situation(draft, roster), sid(hero))[0]


def test_a_pick_is_told_what_the_state_of_the_fight_takes_from_it():
    beside = picked({2: SANCTUARY, 1: FEAR}, 1)
    (risk,) = [r for r in beside.risks if "works only before" in r.text]
    assert risk.points == -1 and risk.heroes == (sid(2),)
    assert not [r for r in picked({1: FEAR}, 1).risks if "works only before" in r.text]


def test_a_reaction_the_field_forbids_counts_nothing_in_a_pick():
    texts = {6: "After suffering an attack that targets all allies, has a 100% chance to "
                "counterattack.", 1: "Attacks all enemies."}
    assert any("sets off" in r.text for r in picked(texts, 1).risks)
    assert not any("sets off" in r.text for r in picked(texts | {2: NO_COUNTER}, 1).risks)


# The first target

def with_effects(texts, **more):
    return replace(world(texts, **more), effects=EFFECTS)


def test_the_way_past_a_hero_who_carries_the_damage_comes_first():
    frail = {7: {"Health": 4000, "Defense": 400}}
    texts = {6: OFFERS}
    plain = fight(with_effects(texts, stats=frail)).first
    assert plain.hero == sid(6) and "front hero, who takes 70%" in plain.text and plain.sure
    past = fight(with_effects(texts | {1: PAST}, stats=frail)).first
    assert past.hero == sid(1) and "gets past" in past.text
    takes = fight(with_effects(texts | {2: TAKES_AWAY}, stats=frail)).first
    assert takes.hero == sid(2) and "front hero" in takes.text
    assert fight(with_effects({}, stats=frail)).first.hero == sid(7)


def test_whoever_nothing_reaches_at_first_is_left_alone():
    frail = {7: {"Health": 4000, "Defense": 400}}
    plan = fight(world({7: "At the start of the first battle, grants mana field."}, stats=frail))
    assert plan.first is None
    assert texts_of(plan.leave) == ["The first hits on Sample Hero 07 do no damage."]


def test_the_same_question_twice_gives_the_same_plan():
    catalog = with_effects({6: OFFERS, 1: PAST, 2: SANCTUARY, 9: LIMIT})
    assert fight(catalog) == fight(catalog)
    roster = {sid(n): RosterEntry(sid(n), READY) for n in range(1, 41)}
    assert ask(Coach(catalog), drafted(picks=(1, 6, 7)), roster) == ask(
        Coach(catalog), drafted(picks=(1, 6, 7)), roster)


def test_the_order_of_the_own_skills_comes_before_who_has_to_live():
    texts = {1: SANCTUARY, 2: FEAR, 3: "All Heroes cannot revive.", 7: "Revives all dead allies."}
    lines = texts_of(fight(world(texts)).careful)
    order = next(n for n, line in enumerate(lines) if line.startswith("First "))
    keep = next(n for n, line in enumerate(lines) if line.startswith("Keep "))
    assert order < keep
