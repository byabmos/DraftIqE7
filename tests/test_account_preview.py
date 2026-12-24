"""What an import would do, and the command that only looks at a file."""

import pytest

import account_files as files
from draftiqe7.account.__main__ import main
from draftiqe7.account.model import Choices, Speeds
from draftiqe7.account.preview import after, gear_words, key, make_preview
from draftiqe7.account.reading import parse_account
from draftiqe7.ingest import adapters
from draftiqe7.models.hero import parse_catalog
from draftiqe7.roster import Readiness, RosterEntry
from hero_datasets import artifact, dataset, hero, install, verified


def catalog(*heroes, **changes):
    return parse_catalog(dataset(*(heroes or (hero(1), hero(2), hero(3))), **changes))


def account(data=None):
    return parse_account(files.content(data or files.account()))[1]


def preview(roster=None, data=None, **changes):
    return make_preview(account(data), catalog(**changes), roster or {})


def test_heroes_are_sorted_into_new_owned_and_unknown():
    made = preview({"sample:1": RosterEntry("sample:1", Readiness.READY, speed=240)})
    assert [line.hero_id for line in made.owned] == ["sample:1"]
    # Written without case and accents alike, as the hero importer compares names.
    assert [line.hero_id for line in made.new] == ["sample:2"]
    assert made.unmatched == ("Sample Stranger",) and made.ambiguous == ()
    assert made.hero_ids() == {1: "sample:1", 2: "sample:2"}
    assert made.owned[0].speed_differs and not made.new[0].speed_differs


def test_names_are_compared_by_the_rule_of_the_hero_importer():
    for name in ("Sample Hero 1", "SÁMPLE  hero-1", "Sample's & \u2019Hero\u2019", "ＳＡＭＰＬＥ", "ß ﬁ",
                 "", "샘플 영웅", "Ⅷ", "a\u0301", "'"):
        assert key(name) == adapters.key(name)


def test_a_name_two_heroes_share_is_never_guessed():
    twins = catalog(hero(1), hero(2, name="Sample Hero-1"))
    made = make_preview(account(), twins, {})
    assert made.ambiguous == ("Sample Hero 1",) and "sample:1" not in made.hero_ids().values()


def test_artifacts_are_compared_only_if_the_hero_data_has_any():
    known = preview(artifacts=[artifact()])
    assert known.artifacts_checked and known.unknown_artifacts == ()
    strange = preview(artifacts=[artifact(name="Sample Cup")])
    assert strange.unknown_artifacts == ("Sample Ring",)
    assert not preview().artifacts_checked and preview().unknown_artifacts == ()


def test_two_copies_that_disagree_have_no_speed():
    data = files.account()
    data["heroes"].append(files.hero("h4", "Sample Hero 1", spd=199))
    line = preview(data=data).lines[0]
    assert len(line.copies) == 2 and line.speed is None


MINE = RosterEntry("h", Readiness.READY, True, 240)


@pytest.mark.parametrize("choices", [
    Choices(), Choices(add=frozenset({"h"})), Choices(speeds=Speeds.FILL_GAPS),
    Choices(Readiness.PLANNED, add=frozenset({"h"}), replace_readiness=frozenset({"other"})),
])
def test_an_owned_hero_keeps_everything_that_was_not_released(choices):
    assert after(MINE, "h", 200, choices) == MINE


def test_what_was_released_is_replaced_and_nothing_else():
    one = frozenset({"h"})
    assert after(MINE, "h", 200, Choices(Readiness.BUILT, replace_readiness=one)) == RosterEntry(
        "h", Readiness.BUILT, True, 240)
    assert after(MINE, "h", 200, Choices(speeds=Speeds.REPLACE)) == RosterEntry(
        "h", Readiness.READY, True, 200)
    assert after(MINE, "h", None, Choices(speeds=Speeds.REPLACE)) == MINE


def test_new_heroes_need_a_tick_and_are_as_their_gear_says_unless_chosen():
    assert after(None, "h", 200, Choices()) is None
    ticked = frozenset({"h"})
    assert after(None, "h", 200, Choices(add=ticked), Readiness.PLANNED) == RosterEntry(
        "h", Readiness.PLANNED, speed=200)  # speeds are taken unless the player says no
    assert after(None, "h", 200, Choices(add=ticked, speeds=Speeds.LEAVE), Readiness.BUILT
                 ) == RosterEntry("h", Readiness.BUILT)
    assert after(None, "h", 200, Choices(Readiness.READY, ticked), Readiness.PLANNED
                 ) == RosterEntry("h", Readiness.READY, speed=200)
    picked = Choices(Readiness.READY, ticked, chosen={"h": Readiness.BUILT})
    assert after(None, "h", None, picked).readiness is Readiness.BUILT


def test_worn_gear_in_words():
    assert gear_words(account().worn(1)) == "6 of 6: Speed 6"
    assert gear_words(()) == "None"


# python -m draftiqe7.account check FILE


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("DRAFTIQE7_DATA_DIR", str(tmp_path / "data"))
    return tmp_path


def test_check_prints_numbers_and_no_private_details(folder, capsys, monkeypatch):
    monkeypatch.setattr("draftiqe7.account.fribbels.TESTED_VERSIONS", ())
    data = files.account()
    data["heroes"].append(files.hero("h4", "Sample Hero 1"))
    data["heroes"][0]["builds"][0]["name"] = "Secret plan"
    data["items"][0]["aura"] = "Secret aura"
    assert main(["check", str(files.write(folder, data, "Secret file.json"))]) == 0
    out = capsys.readouterr().out
    assert "Heroes: 4" in out and "Pieces of gear: 14" in out and "Saved builds: 2" in out
    assert "worn: 12, not worn: 2" in out and "(aura)" in out
    assert "never been tried with a real, current file" in out
    for private in ("Sample", "Secret", str(folder), "h1", "123456789"):
        assert private not in out, private


def test_check_compares_with_installed_hero_data_and_writes_nothing(folder, capsys):
    data = verified()
    data["sources"][0]["id"] = data["heroes"][0]["source"] = "draftiqe7"
    data["heroes"][0]["name"] = "Sample Hero 1"
    install(folder / "data", data)
    before = sorted(folder.rglob("*"))
    path = files.write(folder, files.account())
    assert main(["check", str(path)]) == 0
    out = capsys.readouterr().out
    assert "heroes recognised: 1 of 3" in out and "names no hero has: 2" in out
    assert sorted(folder.rglob("*")) == sorted([*before, path])


def test_check_says_why_a_file_is_refused(folder, capsys):
    assert main(["check", str(files.write(folder, b"x"))]) == 1
    shown = capsys.readouterr()
    assert shown.err.startswith("Refused: This is not a save file") and not shown.out
