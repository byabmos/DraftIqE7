"""Roles are read from skill texts, effects and base stats of invented heroes."""

from types import SimpleNamespace

import pytest

from draftiqe7.coach.roles import Role, RoleReader, _heals, reviewed_roles
from draftiqe7.knowledge.entries import parse_entries
from draftiqe7.models.hero import parse_catalog
from hero_datasets import dataset, effect, hero
from test_knowledge import entry, file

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
    (Role.DAMAGE, "blade attacks the enemy.", [], stats(9999, 1, 1, 1)),
    (Role.BRUISER, "fist attacks. Damage dealt increases proportional to the caster's max Health.",
     [], stats(1, 9999, 1, 1)),
    (Role.BRUISER, "stance has a chance to counterattack.", ["Counterattack"],
     stats(1, 9999, 1, 1)),
    (Role.TANK, "stone.", [], stats(1, 9999, 9999, 1)),
    (Role.SUPPORT, "light grants a barrier to all allies.", ["Barrier"], LOW),
    (Role.DEBUFFER, "rain decreases Defense of all enemies.", ["Decrease Defense"], LOW),
    (Role.DEBUFFER, "claw makes the enemy bleed and decreases Defense.",
     ["Bleed", "Decrease Defense"], LOW),
    (Role.CONTROL, "bell attacks the enemy, with a 100% chance to stun.", ["Stun"], LOW),
    (Role.CONTROL, "tide decreases Combat Readiness of all enemies.",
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


@pytest.mark.parametrize("text", [
    "stone increases Defense by 30%. At the end of an ally's turn, moves the caster forward.",
    "wall grants challenge to all allies, before increasing Defense of the caster.",
    "watch. After an enemy acts, when an ally is inflicted with bleed or poison, strikes.",
    "trap attacks. Afterwards dispelling all buffs from the caster and inflicting stun for 1 "
    "turn, and deals damage to all enemies.",
])
def test_an_effect_belongs_to_whoever_its_own_sentence_names(text):
    assert roles_of(text, numbers=stats(1, 1, 1, 999)) == {}


@pytest.mark.parametrize(("role", "text", "numbers"), [
    (Role.DEBUFFER, "frost attacks all enemies, inflicting unable to be buffed.", LOW),
    (Role.CONTROL, "clock attacks all enemies, increasing skill cooldowns by 1 turn.", LOW),
    (Role.SUPPORT, "song. When it rains, dispels two debuffs from an ally and the caster.", LOW),
    (Role.BRUISER, "echo. When counterattacking, calls the foremost ally.", stats(1, 9999, 1, 1)),
    (Role.DAMAGE, "lance attacks the enemy. Penetrates the target's Defense by 70%.",
     stats(1005, 1, 1, 1)),
])
def test_what_the_tagged_effects_missed(role, text, numbers):
    assert set(roles_of(text, numbers=numbers)) == {role}


def test_a_basic_skill_that_always_reaches_the_whole_team_helps():
    assert set(roles_of("knife attacks, and recovers Health of all allies.", slot=1,
                        numbers=LOW)) == {Role.SUPPORT}


def test_the_basic_skill_gives_no_other_role():
    assert roles_of("bell attacks the enemy, with a chance to stun.", "Stun", slot=1,
                    numbers=LOW) == {}


def test_too_few_heroes_to_compare_with_say_nothing_about_stats():
    assert roles_of("stone.", numbers=stats(1, 9999, 9999, 1), others=1) == {}


def test_a_hero_may_have_several_roles():
    found = roles_of("light attacks all enemies, stuns them and grants all allies a barrier.",
                     "Stun", "Barrier", numbers=stats(9999, 9999, 9999, 1))
    assert set(found) == {Role.DAMAGE, Role.TANK, Role.SUPPORT, Role.CONTROL}


def test_reviewed_entries_add_roles_and_a_hero_left_out_is_unknown():
    [item] = parse_entries(file(entry(roles={"sample:1": ["support", "tank"]})))
    assert set(reviewed_roles(item, "sample:1")) == {Role.TANK, Role.SUPPORT}
    assert reviewed_roles(item, "sample:2") == ()


@pytest.mark.parametrize(("text", "heals"), [
    ("Grants a barrier to the ally with the lowest Health for 2 turns.", False),
    ("Grants a barrier (proportional to the caster's max Health) to all allies.", False),
    ("Attacks all enemies, before recovering the caster's Health and increasing Defense of all "
     "allies for 2 turns.", False),
    ("Recovers Health of all allies.", True),
    ("Dispels one debuff from all allies before recovering Health proportional to the caster's "
     "max Health.", True),
    ("Grants all allies immunity and continuous healing for 2 turns.", True),
    ("All allies recover 20% Health when an enemy dies.", True),
])
def test_the_word_health_alone_makes_nobody_a_healer(text, heals):
    """Found with real heroes: "the ally with the lowest Health" was read as healing."""
    skill = SimpleNamespace(slot=2, description=f"Sample {text}")
    assert _heals(SimpleNamespace(skills=(skill,))) is heals
    assert ("healing" in roles_of(text).get(Role.SUPPORT, "")) <= heals


def test_roles_are_read_when_asked_for_and_the_rest_in_quiet_moments():
    """Reading all of them took half a second of every start on the owner's PC."""
    from coach_world import CATALOG
    reader, whole = RoleReader(CATALOG), RoleReader(CATALOG)
    assert not reader._found
    hero = CATALOG.heroes[3].id
    assert reader.of(hero) is reader.of(hero) and len(reader._found) == 1
    assert reader.of("sample:unknown") == ()
    turns = 1
    while whole.read_ahead(0):
        turns += 1
    assert turns >= len(CATALOG.heroes) and not whole.read_ahead(0)
    assert whole.of(hero) == reader.of(hero)
