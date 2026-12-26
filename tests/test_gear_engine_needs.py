"""What a hero gains from gear, read from invented skill texts."""

import random
from datetime import date

import pytest
from test_gear_engine_samples import sample_hero, sample_inventory, sample_piece

from draftiqe7.account.model import Slot, Stat
from draftiqe7.coach.builds import Build, Usual
from draftiqe7.coach.roles import RoleReader
from draftiqe7.gear.heroes import GearHero
from draftiqe7.gear.needs import NOW, Aim, Critical, needs_of
from draftiqe7.gear.stats import Value
from draftiqe7.models.hero import VERIFIED, Hero, HeroCatalog, Skill

ATTACKS = "Attacks the enemy with a sword."


def catalog(*heroes):
    return HeroCatalog(VERIFIED, "1", date(2026, 12, 25), (), (), (), heroes)


def needs(*texts, worn=(), usual=None, passive=()):
    """The needs of a hero with these skills. Texts are written as the hero data has them."""
    skills = tuple(Skill(slot, f"Sample Skill {slot}", text, passive=slot in passive)
                   for slot, text in enumerate(texts, 1))
    hero = Hero("sample:1", "Sample Hero 1", None, None, "sample", skills=skills or None)
    base = sample_hero(1, worn)
    return needs_of(GearHero(1, hero.name, hero, base.base, base.worn),
                    RoleReader(catalog(hero)), usual)


def geared(**subs):
    mains = {Slot.NECKLACE: (Stat.CRITICAL_DAMAGE, 70), Slot.RING: (Stat.ATTACK_PERCENT, 65),
             Slot.BOOTS: (Stat.SPEED, 45)}
    return [sample_piece(at, slot, "speed", 1, mains.get(slot), **subs)
            for at, slot in enumerate(Slot, 1)]


def test_an_attack_grows_with_attack_and_carries_its_sentence():
    found = needs(ATTACKS)
    assert found.damage == {Value.ATTACK: 1.0} and found.critical is Critical.COUNTS
    first = found.needs[0]
    assert (first.aim, first.values, first.slot, first.quote) == (
        Aim.DAMAGE, (Value.ATTACK,), 1, ATTACKS)


@pytest.mark.parametrize("words, value", [
    ("max Health", Value.HEALTH), ("Defense", Value.DEFENSE)])
def test_damage_that_grows_with_the_body(words, value):
    more = f"Damage dealt increases proportional to the caster's {words}."
    found = needs(f"{ATTACKS} {more}")
    assert found.damage == {Value.ATTACK: 0.5, value: 0.5}
    assert any(need.quote == more and need.values == (value,) for need in found.needs)
    assert "in what proportion its damage grows with each stat" in found.unknown


def test_speed_that_raises_damage_is_said_but_not_calculated():
    more = "Damage dealt increases proportional to the caster's Speed."
    found = needs(f"{ATTACKS} {more}")
    assert found.damage == {Value.ATTACK: 1.0}
    assert any(need.aim is Aim.SPEED and need.quote == more for need in found.needs)


def test_critical_hits_that_always_or_never_happen():
    always = needs(f"{ATTACKS} A successful attack always results in a critical hit.")
    assert always.critical is Critical.ALWAYS
    assert [need.values for need in always.no_use if need.aim is Aim.DAMAGE] == [
        (Value.CRITICAL_CHANCE,)]
    never = needs(f"{ATTACKS} When attacking, cannot trigger a critical hit.")
    assert never.critical is Critical.NEVER
    assert (Value.CRITICAL_CHANCE, Value.CRITICAL_DAMAGE) in [
        need.values for need in never.no_use]
    one_only = needs(f"{ATTACKS} A successful attack always results in a critical hit.", ATTACKS)
    assert one_only.critical is Critical.COUNTS


def test_effectiveness_only_where_an_enemy_can_resist_something():
    debuff = "Attacks the enemy with a sword, with a 50% chance to stun for 1 turn."
    assert any(need.aim is Aim.EFFECTIVENESS and need.quote == debuff
               for need in needs(debuff).needs)
    plain = needs(ATTACKS)
    assert any(need.aim is Aim.EFFECTIVENESS for need in plain.no_use)
    # A text that is not understood rules nothing out.
    strange = needs(ATTACKS, "Sings of forgotten samples until the moon turns blue.")
    assert not any(need.aim is Aim.EFFECTIVENESS for need in strange.no_use)
    assert any("not understood" in what for what in strange.unknown)


def test_the_first_way_is_the_build_of_now():
    found = needs(ATTACKS, worn=geared(speed=20))
    way = found.way()
    assert way.now and way.name == NOW and sum(way.shares.values()) == pytest.approx(1)
    assert way.shares[Aim.SPEED] > way.shares[Aim.DAMAGE] > way.shares[Aim.SURVIVAL]
    other = needs(ATTACKS, worn=geared(critical_damage=30)).way()
    assert other.shares[Aim.DAMAGE] > other.shares[Aim.SPEED]


def test_a_build_without_critical_hits_stays_one():
    burns = "Attacks the enemy with a blaze, with a 100% chance to inflict burn for 1 turn."
    worn = [piece for piece in geared(attack_percent=20) if piece.slot is not Slot.NECKLACE]
    worn.append(sample_piece(4, Slot.NECKLACE, "speed", 1, (Stat.ATTACK_PERCENT, 65)))
    found = needs(burns, worn=worn)
    assert not found.way().critical and found.critical is Critical.COUNTS
    assert "how much its Burn does, and with what it grows" in found.unknown
    assert needs(burns, worn=geared()).way().critical


def test_without_full_gear_and_without_roles_no_way_is_invented():
    assert needs(ATTACKS, worn=geared()[:5]).ways == ()
    nothing = needs()
    assert nothing.ways == () and "its skills: the hero data has none" in nothing.unknown


def test_several_usual_builds_stay_several_ways():
    usual = Usual("sample:1", (Build(("Destruction Set", "Immunity Set"), 0.5),
                               Build(("Health Set", "Speed Set"), 0.3),
                               Build(("Unknown set",), 0.2)), "Sample League")
    found = needs(ATTACKS, worn=geared(speed=10), usual=usual)
    ways = [way for way in found.ways if way.sets]
    assert [way.sets for way in ways] == [("destruction", "immunity"), ("health", "speed")]
    assert ways[0].shares[Aim.DAMAGE] > found.way().shares[Aim.DAMAGE]
    assert found.way().now  # what others wear never takes the place of the player's own build
    assert found.usual.startswith("Destruction Set + Immunity Set 50%")


def test_what_is_worn_against_the_texts_is_an_open_question():
    usual = Usual("sample:1", (Build(("Hit Set", "Speed Set"), 0.6),), "Sample League")
    found = needs(ATTACKS, worn=geared(effectiveness=20), usual=usual)
    assert any(what.startswith("why 60% wear the Hit Set") for what in found.unknown)
    assert Aim.EFFECTIVENESS in found.way().shares


def test_chance_that_a_passive_always_gives():
    found = needs(ATTACKS, "Increases Critical Hit Chance of the caster by 30%.", passive=(2,))
    assert found.chance_of_its_own == 30


def test_samples_are_judged_without_any_text():
    collection, found = sample_inventory(random.Random(1), 2, 1)
    assert set(found) == {hero.key for hero in collection.heroes}
