"""The sum of a hero's stats, by hand and with invented gear."""

import pytest
from test_gear_engine_samples import sample_hero, sample_piece

from draftiqe7.account.fribbels import SETS as IMPORTED_SETS
from draftiqe7.account.model import AccountHero, GearPiece, Slot, Stat, Substat
from draftiqe7.gear import sets
from draftiqe7.gear.stats import (
    VALUES,
    Value,
    artifact_bonuses,
    base_of,
    base_with_import,
    final_stats,
    piece_adds,
    reforged,
)
from draftiqe7.models.hero import ExclusiveEquipment, Hero

STATS = (("Attack", 1000), ("Health", 5000), ("Defense", 600), ("Speed", 110),
         ("Critical Hit Chance %", 15.0), ("Critical Hit Damage %", 150.0),
         ("Effectiveness %", 0), ("Effect Resistance %", 0))


def hero_with(imprints=None, stats=STATS):
    return Hero("sample:1", "Sample Hero 1", None, None, "sample", stats=stats, imprints=imprints)


def full(gear_set, **subs):
    return [sample_piece(at, slot, gear_set, 1, **(subs if slot is Slot.WEAPON else {}))
            for at, slot in enumerate(Slot, 1)]


def test_a_whole_hero_by_hand():
    pieces = [
        sample_piece(1, Slot.WEAPON, "speed", attack_percent=10, speed=7),
        sample_piece(2, Slot.HELMET, "speed", health_percent=20, defense=30),
        sample_piece(3, Slot.ARMOR, "speed", health=200),
        sample_piece(4, Slot.NECKLACE, "speed", main=(Stat.CRITICAL_CHANCE, 60)),
        sample_piece(5, Slot.RING, "health", main=(Stat.DEFENSE_PERCENT, 65)),
        sample_piece(6, Slot.BOOTS, "health", main=(Stat.SPEED, 45), critical_damage=9)]
    found = final_stats(sample_hero(1, health=5000, defense=600).base, pieces)
    assert [found[value] for value in VALUES] == [
        1000 + 525 + 100, 5000 + 2835 + 1000 + 200 + 1000, 600 + 310 + 30 + 390,
        int(110 + 7 + 45 + 27.5), 75, 159, 0, 0]
    assert [(bonus.name, times) for bonus, times in found.sets] == [("health", 1), ("speed", 1)]


def test_a_share_counts_on_the_base_value_only():
    base = sample_hero(1, attack=1000).base.values
    lone = piece_adds(sample_piece(1, Slot.RING, main=(Stat.ATTACK_PERCENT, 65)), base)
    both = piece_adds(sample_piece(1, Slot.WEAPON, attack_percent=65), base)
    assert lone[0] == 650 and both[0] == 650 + 525


def test_every_set_of_the_import_is_known_and_every_number_has_an_origin():
    assert set(sets.SETS) == set(IMPORTED_SETS.values())
    for name, bonus in sets.SETS.items():
        assert bonus.name == name and bonus.pieces in (2, 4) and bonus.origin
        counted = any((bonus.attack, bonus.health, bonus.defense, bonus.speed, bonus.damage,
                       bonus.critical_chance, bonus.critical_damage, bonus.effectiveness,
                       bonus.resistance))
        assert counted or bonus.besides, name  # it says what the set does, in one way or another


def test_sets_of_two_count_up_to_three_times_unless_they_do_not():
    found = final_stats(sample_hero(1, health=5000).base, full("health"))
    assert found[Value.HEALTH] == 5000 + 2835 + 3 * 1000
    assert sets.complete(["immunity"] * 6) == ((sets.SETS["immunity"], 1),)
    assert sets.complete(["speed"] * 3 + ["critical"]) == ()


def test_torrent_takes_health_and_gives_damage():
    found = final_stats(sample_hero(1, health=5000).base, full("torrent"))
    assert found[Value.HEALTH] == 5000 + 2835 - 3 * 500
    assert found.damage == pytest.approx(0.3)


def test_what_is_not_known_is_said_and_not_guessed():
    strange = [sample_piece(1, Slot.WEAPON, "sample"), sample_piece(2, Slot.HELMET, None),
               GearPiece(3, Slot.ARMOR, "speed", None, None, 15, None, None, (Substat(None, 9),))]
    found = final_stats(sample_hero(1).base, strange)
    assert "the sample set: its bonus is not known" in found.not_counted
    assert "the unnamed set: its bonus is not known" in found.not_counted
    assert any("could not read" in note for note in found.not_counted)
    assert found[Value.SPEED] == 110


def test_base_stats_come_from_the_hero_data_or_are_unknown():
    assert base_of(hero_with())[Value.HEALTH] == 5000
    assert base_of(hero_with(stats=None)) is None
    assert base_of(hero_with(stats=STATS[:3])) is None


@pytest.mark.parametrize("text, amount, value, more", [
    ("Concentration: Health B 9%, A 12%, SSS 21%", "21", Value.HEALTH, 1050),
    ("Concentration: Attack D 42, S 126, SSS 168", "168", Value.ATTACK, 168),
    ("Concentration: Critical Hit Chance B 6%, SSS 18%", "18", Value.CRITICAL_CHANCE, 18),
])
def test_the_kind_of_an_imprint_comes_from_the_hero(text, amount, value, more):
    base = base_with_import(hero_with(("Release (top): Defense B 4%", text)),
                            AccountHero(1, "Sample Hero 1", imprint=amount))
    at = VALUES.index(value)
    assert base.start()[at] - base.values[value] == pytest.approx(more)
    assert not base.not_counted


def test_an_imprint_that_fits_no_grade_is_not_counted():
    for imprints in (None, ("Concentration: Health B 9%, SSS 21%",),
                     ("Concentration: Dual Attack Chance B 5%",)):
        base = base_with_import(hero_with(imprints), AccountHero(1, "Sample", imprint="5"))
        assert base.start() == tuple(base.values.values())
        assert base.not_counted == ("its imprint: which stat it raises is not known",)


@pytest.mark.parametrize("option, amount, more", [
    ("Speed: 5 to 10", "9", (Value.SPEED, 9)), ("Speed: up to 10", "10", (Value.SPEED, 10)),
    ("Speed: from 5", "10", (Value.SPEED, 10)), ("Health %: 7% to 14%", "10", (Value.HEALTH, 500)),
    ("Crit Rate: 6% to 12%", "12", (Value.CRITICAL_CHANCE, 12)),
    ("Speed: 5 to 10", "11", None), ("Sample: 5 to 10", "7", None)])
def test_exclusive_equipment(option, amount, more):
    item = ExclusiveEquipment("sample:q1", "Sample Charm", "sample:1", (option,), "sample")
    base = base_with_import(hero_with(), AccountHero(1, "Sample", equipment_value=amount), item)
    if more is None:
        assert base.not_counted and not base.bonuses
    else:
        value, amount = more
        assert base.start()[VALUES.index(value)] - base.values[value] == pytest.approx(amount)


def test_an_artifact_counts_only_if_its_values_are_known():
    entry = AccountHero(1, "Sample", artifact="Sample Ring", artifact_level=30)
    assert "artifact" in base_with_import(hero_with(), entry).not_counted[0]
    base = base_with_import(hero_with(), entry, artifacts={"Sample Ring": (21, 32)})
    assert base.start()[:2] == (1000 + 273, 5000 + 416) and not base.not_counted
    assert artifact_bonuses(21, 32, 12)[0].amount == pytest.approx(121.8)


def test_reforging():
    piece = GearPiece(1, Slot.BOOTS, "speed", "epic", 85, 15, Stat.SPEED, 40, (
        Substat(Stat.HEALTH_PERCENT, 12, 2), Substat(Stat.CRITICAL_DAMAGE, 20, 5),
        Substat(Stat.HEALTH, 180, 1), Substat(Stat.ATTACK, 40, 1)))
    done = reforged(piece)
    assert (done.level, done.main_value) == (90, 45)
    assert [sub.value for sub in done.substats] == [15, 26, 236, 51]
    unknown = GearPiece(1, Slot.BOOTS, "speed", "epic", 85, 15, Stat.SPEED, 40,
                        (Substat(Stat.HEALTH_PERCENT, 12, None),))
    for same in (sample_piece(1, Slot.BOOTS), unknown, reforged(piece)):
        assert reforged(same) is same
