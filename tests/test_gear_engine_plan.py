"""The list of exchanges: done in its order it gives the plan, and the tools print it."""

import random
import sys
from contextlib import closing
from datetime import date
from pathlib import Path

import pytest
from test_gear_engine_samples import sample_hero, sample_inventory, sample_needs, sample_piece

from draftiqe7.account.model import Account, AccountHero, Choices, Slot
from draftiqe7.account.preview import make_preview
from draftiqe7.db.builds import ImportRepository
from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.gear.heroes import Collection
from draftiqe7.gear.plan import make_plan, order, words
from draftiqe7.gear.search import share_out
from draftiqe7.gear.stats import Value
from draftiqe7.gear.wishes import Rules, Wish
from draftiqe7.models.hero import VERIFIED, Hero, HeroCatalog, Skill

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import gear_check  # noqa: E402
import gear_plan  # noqa: E402


@pytest.mark.parametrize("seed", range(12))
def test_doing_the_exchanges_in_order_gives_the_plan(seed):
    collection, needs = sample_inventory(random.Random(seed), 4, seed % 4)
    shared = share_out(collection, [1, 2, 3], needs, None, Rules(give=frozenset({4})))
    plan = make_plan(shared, collection)
    assert len(plan.exchanges) == shared.exchanges
    worn = {hero.key: {piece.slot: piece.place for piece in hero.worn}
            for hero in collection.heroes}
    owner = {piece.place: piece.worn_by for piece in collection.pieces}
    waiting = set()
    for step in plan.exchanges:
        place, slot = step.piece.place, step.piece.slot
        assert owner[place] == step.taken_from
        assert worn[step.to].get(slot) == step.replaces
        if step.taken_from is not None:
            del worn[step.taken_from][slot]
            if step.left_without:
                waiting.add((step.taken_from, slot))
        if step.replaces is not None:
            owner[step.replaces] = None
        worn[step.to][slot], owner[place] = place, step.to
        waiting.discard((step.to, slot))
        for key in (1, 2, 3):  # an empty slot is always announced
            assert all((key, slot) in waiting for slot in Slot if slot not in worn[key])
    assert not waiting
    for key, build in shared.then.items():
        assert tuple(worn[key].get(slot) for slot in Slot) == build
    lost = dict(plan.givers).get("Sample Hero 4", ())
    assert set(lost) == {slot for slot in Slot if slot not in worn[4]}


def test_chains_need_no_empty_slot_and_circles_one():
    nothing = (None,) * 5
    chain = order({1: (1, *nothing), 2: (2, *nothing)}, {1: (2, *nothing), 2: (3, *nothing)},
                  {1: 1, 2: 2})
    assert chain == [(2, 0, 3, None, False), (1, 0, 2, None, False)]
    circle = order({1: (1, *nothing), 2: (2, *nothing)}, {1: (2, *nothing), 2: (1, *nothing)},
                   {1: 1, 2: 2})
    assert circle == [(1, 0, 2, 2, True), (2, 0, 1, None, False)]


def a_plan(wish=None):
    worn = [sample_piece(at, slot, "speed", 1) for at, slot in enumerate(Slot, 1)]
    ring = sample_piece(7, Slot.RING, "speed", speed=20, critical_damage=15)
    collection = Collection((sample_hero(1, worn),), (*worn, ring), ())
    shared = share_out(collection, [1], {1: sample_needs()}, {1: wish or Wish()})
    return make_plan(shared, collection)


def test_the_words_say_what_changes_why_and_what_they_do_not_promise():
    plan = a_plan(Wish(lowest={Value.SPEED: 999}))
    text = "\n".join(words(plan))
    assert "1. Sample Hero 1 gets Ring +15, Speed Set, level 90: Attack 65% | Speed 20" in text
    assert "Speed 182 to 202" in text and "Gains Speed" in text
    assert "Wish not met: Speed of at least 999" in text
    assert "not proven to be the best" in text and "nothing about winning" in text
    assert "costs no Gold" in text


def test_a_plan_without_exchanges_says_so():
    worn = [sample_piece(at, slot, "speed", 1) for at, slot in enumerate(Slot, 1)]
    collection = Collection((sample_hero(1, worn),), tuple(worn), ())
    said = words(make_plan(share_out(collection, [1], {1: sample_needs()}), collection))
    assert said[0].startswith("Nothing better was found") and "Stays as good as it is" in said[1]


# The tools, with a data folder of invented content

@pytest.fixture
def folder(tmp_path, monkeypatch):
    skill = Skill(1, "Sample Cut", "Attacks the enemy with a sword.", passive=False)
    stats = (("Attack", 1000), ("Health", 5000), ("Defense", 600), ("Speed", 110))
    heroes = tuple(Hero(f"sample:{n}", f"Sample Hero {n}", None, None, "sample", skills=(skill,),
                        stats=stats) for n in (1, 2))
    catalog = HeroCatalog(VERIFIED, "1", date(2026, 12, 25), (), (), (), heroes)
    monkeypatch.setattr(gear_check, "load_hero_database", lambda place: (catalog, None))
    gear = [sample_piece(6 * n + at, slot, "speed", n + 1) for n in (0, 1)
            for at, slot in enumerate(Slot, 1)]
    gear.append(sample_piece(13, Slot.BOOTS, "speed", speed=12, critical_damage=10))
    speed = int(110 + 45 + 27.5)
    account = Account("fribbels", (AccountHero(1, "Sample Hero 1", 6, speed),
                                   AccountHero(2, "Sample Hero 2", 6, speed + 3)), tuple(gear))
    with closing(open_database(tmp_path / "user.db")) as connection:
        profile = ProfileRepository(connection).create("Sample").id
        ImportRepository(connection).apply(
            profile, make_preview(account, catalog, {}),
            Choices(add=frozenset({"sample:1", "sample:2"})))
    return tmp_path


def test_the_check_counts_and_names_nobody_unless_asked(folder, capsys):
    before = (folder / "user.db").read_bytes()
    assert gear_check.main([str(folder)]) == 1  # one of two differs: far from the goal
    said = capsys.readouterr().out
    assert "2 heroes with six pieces compared" in said and "Speed: 1 equal (50.0%)" in said
    assert "182 here, 185 there (-3)" in said and "Sample Hero" not in said
    gear_check.main([str(folder), "--heroes"])
    assert "Sample Hero 2: 182 here" in capsys.readouterr().out
    assert (folder / "user.db").read_bytes() == before
    assert [path.name for path in folder.iterdir()] == ["user.db"]


def test_the_plan_tool(folder, capsys):
    gear_plan.main([str(folder), "--heroes", "Sample Hero 2, sample hero 1"])
    said = capsys.readouterr().out
    assert "Exchanges: 1." in said and "1. Sample Hero 2 gets Boots" in said
    gear_plan.main([str(folder), "--heroes", "Sample Hero 1,Sample Hero 2",
                    "--wish", "Sample Hero 1: leave alone", "--at-most", "1"])
    assert "1. Sample Hero 2 gets Boots" in capsys.readouterr().out
    gear_plan.main([str(folder), "--heroes", "Sample Hero 1", "--ways"])
    said = capsys.readouterr().out
    assert "Gains from Attack: It attacks" in said and "Way \"as it is built now\"" in said


@pytest.mark.parametrize("wrong, says", [
    (["--heroes", "Nobody"], "No hero"),
    (["--heroes", "Sample Hero 1", "--wish", "Sample Hero 1: Luck>=3"], "is no stat"),
    (["--heroes", "Sample Hero 1", "--wish", "Sample Hero 1: sets=luck"], "No set"),
    (["--heroes", "Sample Hero 1", "--wish", "Sample Hero 1: way=luck"], "No way"),
    (["--heroes", "Sample Hero 1", "--wish", "Sample Hero 1: be lucky"], "not understood"),
    (["--heroes", "Sample Hero 1", "--wish", "Sample Hero 2: leave alone"], "not among")])
def test_the_plan_tool_says_what_it_does_not_understand(folder, wrong, says):
    with pytest.raises(SystemExit, match=says):
        gear_plan.main([str(folder), *wrong])


def test_a_folder_without_an_import(tmp_path):
    with pytest.raises(SystemExit, match="No user.db"):
        with gear_check.stored_import(tmp_path):
            pass
