"""Reading a save file: what is taken, what is reported and what is refused."""

import json
import os

import pytest

import account_files as files
from draftiqe7.account import fribbels, model, reading
from draftiqe7.account.model import ImportRefused, Kind, Slot, Stat
from draftiqe7.account.reading import how_tested, parse_account, read_account


def read(data):
    return parse_account(files.content(data))[1]


def remarks(account, kind=None):
    return {remark.text: remark for remark in account.remarks if kind in (None, remark.kind)}


# What is taken


def test_a_whole_save_is_read(tmp_path):
    reader, account = read_account(files.write(tmp_path, files.account()))
    assert reader.id == account.format == "fribbels"
    one, two, stranger = account.heroes
    assert (one.name, one.stars, one.speed) == ("Sample Hero 1", 6, 231)
    assert (one.artifact, one.artifact_level, one.imprint, one.equipment_value) == (
        "Sample Ring", 30, "7.2", "10")
    assert (two.artifact, two.artifact_level, two.imprint, two.equipment_value) == (None,) * 4
    assert stranger.speed is None and account.worn(stranger.place) == ()
    assert [piece.slot for piece in account.worn(one.place)] == list(Slot)
    assert [build.planned_changes for build in one.saved_builds] == [False, True]
    assert one.saved_builds[0].gear == tuple(range(1, 7))
    assert len(account.gear) == 14 and not account.remarks


def test_every_detail_of_a_piece_is_read():
    changed = files.item("p", "Boots", set="RiposteSet", rank="Heroic", level=88, enhance=12,
                         locked=True, main={"type": "Speed", "value": 45},
                         substats=[files.stat("Attack", 100, 3, modified=True)])
    piece, = read({"heroes": [], "items": [changed]}).gear
    assert (piece.slot, piece.gear_set, piece.rarity, piece.level, piece.enhance) == (
        Slot.BOOTS, "riposte", "heroic", 88, 12)
    assert (piece.main_stat, piece.main_value, piece.locked, piece.worn_by) == (
        Stat.SPEED, 45, True, None)
    substat, = piece.substats
    assert (substat.stat, substat.value, substat.rolls, substat.modified) == (
        Stat.ATTACK, 100, 3, True)


@pytest.mark.parametrize("word", fribbels.SETS)
def test_every_set_the_program_knows_is_known(word):
    assert read({"heroes": [], "items": [files.item("p", set=word)]}).gear[0].gear_set


def test_what_is_missing_is_listed_and_not_filled_in():
    bare = {"gear": "Ring", "enhance": 3, "main": {"type": "Speed"}, "substats": [],
            "id": "p", "augmentedStats": {}, "level": 0}
    account = read({"heroes": [files.hero("h", "Sample Hero 1", stars=0)], "items": [bare]})
    piece, = account.gear
    assert (piece.gear_set, piece.rarity, piece.level, piece.main_value, piece.locked) == (
        None,) * 5
    assert account.heroes[0].stars is None and account.heroes[0].speed is None
    assert {"pieces of gear without a level", "pieces of gear without a main stat value",
            "pieces of gear without a note on whether they are locked"} <= set(
                remarks(account, Kind.MISSING))


# What is reported


def test_unusable_speeds_and_stars_are_left_out_and_said():
    data = files.account()
    data["heroes"][0] |= {"spd": 5000, "stars": "six"}
    data["heroes"][1] |= {"spd": -1, "stars": None}
    data["items"][0]["substats"][0]["rolls"] = 99
    account = read(data)
    assert [(hero.speed, hero.stars) for hero in account.heroes[:2]] == [(None, None)] * 2
    assert {text: remark.count for text, remark in remarks(account, Kind.LEFT_OUT).items()} == {
        "speeds that are not from 0 to 999": 2, "numbers of stars that are not from 0 to 6": 1,
        "numbers of rolls that are not from 0 to 20": 1}


def test_contents_of_a_newer_version_are_reported_by_name():
    data = files.account() | {"pets": []}
    data["items"][0] |= {"set": "SampleNewSet", "aura": 5}
    data["heroes"][0]["awakening"] = 6
    found = remarks(read(data), Kind.UNKNOWN)
    assert found["pieces of gear with an unknown set"].words == ("SampleNewSet",)
    assert found["pieces of gear with details this app does not know"].words == ("aura",)
    assert found["heroes with details this app does not know"].words == ("awakening",)
    assert found["parts of the file with details this app does not know"].words == ("pets",)
    assert read(data).gear[0].gear_set is None


@pytest.mark.parametrize("changes, reason", [
    ({"gear": "Cape"}, "for an unknown slot"),
    ({"gear": ["Ring"]}, "for an unknown slot"),
    ({"enhance": 16}, "with an enhancement that is not from 0 to 15"),
    ({"enhance": True}, "with an enhancement that is not from 0 to 15"),
    ({"main": None}, "without a main stat"),
    ({"main": {"type": "Speed", "value": -1}}, "main stat value"),
    ({"substats": None}, "whose substats cannot be read"),
    ({"substats": [files.stat("Speed", 1)] * 5}, "whose substats cannot be read"),
    ({"substats": [files.stat("Speed", 1)] * 2}, "that name one substat twice"),
    ({"substats": [files.stat("Speed", 1e99)]}, "with a substat value"),
    ({"id": "h1-2"}, "that are in the file twice"),
])
def test_a_piece_that_makes_no_sense_is_left_out_and_counted(changes, reason):
    data = files.account()
    data["items"][-1] |= changes
    account = read(data)
    assert len(account.gear) == 13
    text, = remarks(account, Kind.LEFT_OUT)
    assert reason in text


def test_disagreements_inside_the_file_never_put_gear_on_a_hero():
    data = files.account()
    pieces = {piece["id"]: piece for piece in data["items"]}
    pieces["h1-1"]["equippedById"] = "h2"  # the hero lists it, the piece names another
    pieces["h1-2"].pop("equippedById")
    pieces["loose-1"]["equippedById"] = "nobody"
    account = read(data)
    assert [piece.slot for piece in account.worn(1)] == list(Slot)[2:]
    assert len(account.worn(2)) == 6
    conflict, = remarks(account, Kind.CONFLICT).values()
    assert conflict.count == 3 and "kept as not worn" in conflict.text


def test_one_piece_claimed_by_two_heroes_is_worn_by_neither():
    data = files.account()
    data["heroes"][2]["equipment"] = {"Weapon": data["items"][0]}
    assert len(read(data).worn(1)) == 5


def test_a_hero_listed_twice_is_reported():
    data = files.account()
    data["heroes"].append(files.hero("h4", "Sample Hero 1"))
    found = remarks(read(data), Kind.CONFLICT)["heroes who are in the file more than once"]
    assert found.heroes == ("Sample Hero 1",)


def test_saved_builds_must_name_six_known_pieces_in_six_slots():
    data = files.account()
    good = data["heroes"][0]["builds"][0]
    data["heroes"][0]["builds"] = [
        good, {**good, "items": good["items"][:5]}, {**good, "items": ["gone"] * 6},
        {**good, "items": good["items"][:5] + ["loose-2x"]}, None, {**good, "items": None}]
    account = read(data)
    assert len(account.heroes[0].saved_builds) == 1
    assert remarks(account)["saved builds that do not name six known pieces"].count == 5


def test_text_from_the_file_cannot_pose_as_a_technical_term_or_a_name():
    data = files.account()
    data["items"][0]["set"] = "C:\\Users\\Someone <b>"
    data["items"][1]["me@example.invalid"] = 1
    data["heroes"][1]["name"] = "line\nbreak"
    account = read(data)
    shown = repr([(remark.text, remark.words) for remark in account.remarks])
    assert "Someone" not in shown and "example" not in shown
    assert "(not a plain word)" in shown and len(account.heroes) == 2


def test_a_remark_keeps_only_some_of_very_many_words():
    data = files.account()
    data["items"][0] |= {f"field{number}": 0 for number in range(500)}
    remark = remarks(read(data))["pieces of gear with details this app does not know"]
    assert len(remark.words) == model.MAX_LISTED


# What is refused


@pytest.mark.parametrize("raw, reason", [
    (b"", "empty"),
    (b"\0" * 5000, "empty"),  # what a crash can leave behind on Windows
    (b"PK\x03\x04\xff\xfe", "not readable text"),
    (b"hello", "not a save file"),
    (b"[1, 2]", "not in a format"),
    (b"{}", "not in a format"),
    (b'{"heroes": 1, "items": []}', "cannot be read"),
    (b'{"heroes": [], "items": []}', "This save is empty"),
    (b'{"heroes": [], "heroes": [], "items": []}', "same thing twice"),
    (b'{"heroes": [NaN], "items": []}', "number that is none"),
    (b'{"a":' * 100_000, "not a save file|ends too early"),
    (b'{"heroes": [' + b"9" * 10_000 + b'], "items": []}', "not a save file"),
    (b'{"heroes": ["x"], "items": []}', "1 of 1 heroes"),
    (b'{"schema_version": 4, "heroes": []}', "not in a format"),
])
def test_unusable_files_are_refused_with_a_reason(tmp_path, raw, reason):
    with pytest.raises(ImportRefused, match=reason):
        read_account(files.write(tmp_path, raw))


def test_a_file_cut_off_anywhere_is_refused(tmp_path):
    whole = files.content(files.account())
    for end in range(1, len(whole) - 1, 97):
        with pytest.raises(ImportRefused):
            parse_account(whole[:end])
    for cut in (whole[:-1], whole[:whole.index(b"Sample Piece") + 3]):
        with pytest.raises(ImportRefused, match="ends too early"):
            parse_account(cut)


def test_the_importers_own_file_is_recognised_and_explained():
    raw = files.item("p")
    del raw["augmentedStats"]
    with pytest.raises(ImportRefused, match="gear.txt.*autosave.json"):
        read({"heroes": [{"name": "Sample Hero 1"}], "items": [raw]})


def test_a_file_that_is_mostly_not_understood_is_refused_whole():
    data = files.account()
    for piece in data["items"][:6]:
        piece["gear"] = "NewKind"
    with pytest.raises(ImportRefused, match="6 of 14 pieces.*Nothing was imported"):
        read(data)


def test_sizes_and_counts_are_limited(tmp_path, monkeypatch):
    path = files.write(tmp_path, files.account())
    monkeypatch.setattr(fribbels, "MAX_GEAR", 13)
    with pytest.raises(ImportRefused, match="more heroes, gear or builds"):
        read_account(path)
    monkeypatch.setattr(reading, "MAX_BYTES", path.stat().st_size - 1)
    with pytest.raises(ImportRefused, match="larger than"):
        read_account(path)


@pytest.mark.parametrize("raw", [
    b'{"heroes": [], "items": [' + b"{}," * 400_001 + b"0]}",
    b'{"heroes": [], "items": [' + b"1," * 2_000_001 + b"0]}",
], ids=["tiny objects", "tiny values"])
def test_tiny_entries_are_counted_before_anything_is_built(monkeypatch, raw):
    """They would take many times the size of the file in memory."""
    monkeypatch.setattr(reading.json, "loads", lambda *_, **__: pytest.fail("parsed"))
    with pytest.raises(ImportRefused, match="far more entries"):
        parse_account(raw)


def test_depth_is_limited_before_parsing_and_brackets_in_words_do_not_count(monkeypatch):
    data = files.account()
    data["items"][0]["name"] = '[{' * 500 + '\\"' + "[" * 500
    assert len(read(data).gear) == 14
    levels = reading.MAX_DEPTH - 1
    assert read({**data, "more": json.loads("[" * levels + "]" * levels)}).gear
    monkeypatch.setattr(reading.json, "loads", lambda *_, **__: pytest.fail("parsed"))
    for deep in (b'{"a":' * 100_000, b"[" * 33 + b"]" * 33):
        with pytest.raises(ImportRefused, match="nested too deeply"):
            parse_account(deep)


def test_folders_and_missing_files_are_refused(tmp_path):
    for path in (tmp_path, tmp_path / "none.json", tmp_path / "a\0b"):
        with pytest.raises(ImportRefused):
            read_account(path)


def test_a_reader_that_breaks_never_stops_the_app(tmp_path, monkeypatch, caplog):
    def broken(_self, _data):
        raise RuntimeError("Sample Hero 1")

    monkeypatch.setattr(fribbels.FribbelsReader, "read", broken)
    with pytest.raises(ImportRefused, match="does not understand"):
        read_account(files.write(tmp_path, files.account()))
    assert "Sample Hero" not in caplog.text


def test_reading_changes_nothing_and_uses_no_path_from_the_file(tmp_path):
    data = files.account()
    data["items"][0]["name"] = str(tmp_path / "planted.txt")
    path = files.write(tmp_path, data)
    before = path.read_bytes()
    read_account(path)
    assert os.listdir(tmp_path) == ["autosave.json"] and path.read_bytes() == before


def test_nothing_random_in_the_values_gets_through(tmp_path):
    """Every field of a hero and a piece, replaced by values of every other type."""
    odd = [None, True, -1, 1.5, 10 ** 30, "", "x" * 5000, [], [None], {}, {"id": []}]
    for place, kind in ((0, "items"), (0, "heroes")):
        for field in list(files.account()[kind][place]):
            for value in odd:
                data = json.loads(files.content(files.account()))
                data[kind][place][field] = value
                try:
                    account = read_account(files.write(tmp_path, data))[1]
                except ImportRefused as refusal:
                    pytest.fail(f"{kind} {field} {value!r}: {refusal}")
                assert len(account.gear) >= 13 and len(account.heroes) >= 2


# What is claimed


def test_no_version_is_claimed_before_a_real_file_has_passed():
    reader, = reading.READERS
    if fribbels.TESTED_VERSIONS:
        assert fribbels.TESTED_VERSIONS[0] in how_tested(reader)
    else:
        assert "never been tried with a real, current file" in how_tested(reader)


def test_a_tested_version_is_named_exactly(monkeypatch):
    monkeypatch.setattr(fribbels, "TESTED_VERSIONS", ("0.0.1", "0.0.2"))
    assert how_tested(fribbels.FRIBBELS).endswith("Epic 7 Optimizer 0.0.1, 0.0.2.")
