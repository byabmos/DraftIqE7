"""The arithmetic of a battle, against numbers worked out by hand here."""

import pytest

from draftiqe7.calc import formulas as f
from draftiqe7.calc.formulas import Hit, SkillNumbers, Stats

CASTER = Stats(attack=3000, defense=1000, health=10_000, speed=200, critical_chance=0.8,
               critical_damage=2.5)
PLAIN = SkillNumbers(rate=1.0)


def test_damage_by_hand():
    # 3000 x 1.871 = 5613; Defense 1000 lets 3/13 through: 1295.3
    assert f.damage(CASTER, PLAIN, 1000) == pytest.approx(1295.3, abs=0.1)
    assert f.damage(CASTER, PLAIN, 1000, hit=Hit.CRITICAL) == pytest.approx(3238.3, abs=0.1)
    assert f.damage(CASTER, PLAIN, 0) == pytest.approx(5613)


def test_health_and_defense_of_the_caster_count_where_a_skill_says_so():
    skill = SkillNumbers(rate=0.5, health=0.1, defense=0.2)
    # 1500 + 1000 + 200 = 2700, x 1.871
    assert f.damage(CASTER, skill, 0) == pytest.approx(5051.7)


@pytest.mark.parametrize(("change", "times"), [
    ({"hit": Hit.CRUSHING}, 1.3), ({"hit": Hit.MISS}, 0.75), ({"stronger_element": True}, 1.1),
    ({"more": 0.2}, 1.2), ({"less": 0.25}, 0.75)])
def test_what_multiplies_the_damage(change, times):
    assert f.damage(CASTER, PLAIN, 800, **change) == pytest.approx(
        times * f.damage(CASTER, PLAIN, 800))


def test_critical_damage_has_a_limit():
    wild = Stats(3000, 0, 1, 100, critical_damage=9.0)
    assert f.damage(wild, PLAIN, 0, hit=Hit.CRITICAL) == pytest.approx(5613 * 3.5)


def test_penetrations_do_not_add_up():
    half = f.left_after_defense(1200, (0.5, 0.5))
    assert half == pytest.approx(f.left_after_defense(300)) and half < 1
    assert f.left_after_defense(1200, (1.0,)) == 1


def test_the_average_lies_between_the_two_hits():
    assert f.expected_damage(CASTER, PLAIN, 1000) == pytest.approx(
        0.8 * 3238.3 + 0.2 * 1295.3, abs=0.2)


def test_effective_health():
    assert f.effective_health(10_000, 300) == pytest.approx(20_000)
    assert f.effective_health(10_000, 0) == 10_000


@pytest.mark.parametrize(("skill", "effectiveness", "resistance", "chance"), [
    (1.0, 0.0, 0.0, 0.85), (0.5, 1.2, 0.4, 0.425), (1.0, 0.2, 0.7, 0.5), (1.0, 0.0, 1.5, 0.0)])
def test_debuffs_never_pass_with_more_than_85_percent(skill, effectiveness, resistance, chance):
    assert f.debuff_chance(skill, effectiveness, resistance) == pytest.approx(chance)


def test_who_can_and_who_must_act_first():
    assert f.acts_first(250, {"a": 237}) == (True, True)
    assert f.acts_first(240, {"a": 237}) == (True, False)
    assert f.acts_first(200, {"a": 237}) == (False, False)
    assert f.speed_to_be_sure(237) == pytest.approx(249.5, abs=0.1)
    assert f.acts_first(0, {"a": 100}) == (False, False)


def test_it_agrees_with_the_rule_the_advice_uses():
    from draftiqe7.coach.battle import CERTAINLY_FASTER
    assert f.speed_to_be_sure(100) == pytest.approx(100 * CERTAINLY_FASTER)
