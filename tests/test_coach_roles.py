"""Roles are read from skill texts, effects and base stats of invented heroes."""

from types import SimpleNamespace

import pytest

from draftiqe7.coach.roles import Role, RoleReader, reviewed_roles
from draftiqe7.models.hero import parse_catalog
from hero_datasets import dataset, effect, hero

EFFECTS = ("Increase Combat Readiness", "Decrease Combat Readiness", "Dispel", "Stun", "Barrier",
           "Decrease Defense", "Bleed", "Counterattack", "Healing")


def key(name):
    return "sample:" + name.lower().replace(" ", "-")


def stats(attack=1000, health=5000, defense=500, speed=100):
    return {"Sample Attack": attack, "Sample Health": health, "Sample Defense": defense,
            "Sample Speed": speed}


def roles_of(text, *effects, slot=3, passive=False, numbers=None, others=6):
    """Of a hero with one skill, among others with ordinary stats."""
    crowd = [hero(n, stats=stats(1000 + n, 5000 + n, 500 + n, 100 + n))
             for n in range(2, 2 + others)]
    one = hero(1, stats=numbers, skills=[{
        "slot": slot, "name": "Sample Skill", "passive": passive, "description": f"Sample {text}",
        "effects": [key(name) for name in effects]}])
    catalog = parse_catalog(dataset(one, *crowd, effects=[
        effect(id=key(name), name=f"Sample {name}") for name in EFFECTS]), approved=frozenset())
    return {finding.role: finding.why for finding in RoleReader(catalog).of("sample:1")}


LOW = stats(1, 1, 1, 1)


@pytest.mark.parametrize(("role", "text", "effects", "numbers"), [
    (Role.OPENER, "wind increases Combat Readiness of all allies by 30%.",
     ["Increase Combat Readiness"], stats(1, 1, 1, 999)),
    (Role.OPENER, "wave dispels all buffs from all enemies.", ["Dispel"], stats(1, 1, 1, 999)),
    (Role.DAMAGE_DEALER, "blade attacks the enemy.", [], stats(9999, 1, 1, 1)),
    (Role.BRUISER, "fist attacks. Damage dealt increases proportional to the caster's max Health.",
     [], stats(1, 9999, 1, 1)),
    (Role.BRUISER, "stance has a chance to counterattack.", ["Counterattack"],
     stats(1, 9999, 1, 1)),
    (Role.TANK, "stone.", [], stats(1, 9999, 9999, 1)),
    (Role.SUPPORT, "light grants a barrier to all allies.", ["Barrier"], LOW),
    (Role.DEBUFFER, "rain decreases Defense of all enemies.", ["Decrease Defense"], LOW),
    (Role.DEBUFFER, "claw makes the enemy bleed and decreases Defense.",
     ["Bleed", "Decrease Defense"], LOW),
    (Role.CROWD_CONTROL, "bell attacks the enemy, with a 100% chance to stun.", ["Stun"], LOW),
    (Role.CROWD_CONTROL, "tide decreases Combat Readiness of all enemies.",
     ["Decrease Combat Readiness"], LOW),
])
def test_each_role_has_a_reason_from_the_data(role, text, effects, numbers):
    found = roles_of(text, *effects, numbers=numbers)
    assert role in found and found[role].endswith(".")
    assert set(found) == {role}


@pytest.mark.parametrize(("text", "effects", "numbers"), [
    ("shell grants immunity to stun and heals the caster.", ["Stun", "Healing"], LOW),
    ("fang attacks. When the target is stunned, the enemy takes more damage.", ["Stun"], LOW),
    ("claw makes the enemy bleed.", ["Bleed"], LOW),  # one weak effect on one enemy
    ("ward grants the caster a barrier.", ["Barrier"], LOW),
    ("wind increases Combat Readiness of all allies.", ["Increase Combat Readiness"], LOW),
    ("blade attacks the enemy.", [], None),  # base stats unknown
])
def test_a_role_is_missed_rather_than_invented(text, effects, numbers):
    assert roles_of(text, *effects, numbers=numbers) == {}


def test_the_basic_skill_gives_no_role():
    assert roles_of("bell attacks the enemy, with a chance to stun.", "Stun", slot=1,
                    numbers=LOW) == {}


def test_too_few_heroes_to_compare_with_say_nothing_about_stats():
    assert roles_of("stone.", numbers=stats(1, 9999, 9999, 1), others=1) == {}


def test_a_hero_may_have_several_roles():
    found = roles_of("light attacks all enemies, stuns them and grants all allies a barrier.",
                     "Stun", "Barrier", numbers=stats(9999, 9999, 9999, 1))
    assert set(found) == {Role.DAMAGE_DEALER, Role.TANK, Role.SUPPORT, Role.CROWD_CONTROL}


def test_reviewed_entries_give_roles_in_the_exact_words_only():
    entry = SimpleNamespace(roles=(("sample:1", ("tank", "support")), ("sample:2", "front row")))
    assert reviewed_roles(entry, "sample:1") == (Role.TANK, Role.SUPPORT)
    assert reviewed_roles(entry, "sample:2") == ()
    assert reviewed_roles(entry, "sample:3") == ()  # left out means unknown
