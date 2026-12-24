"""Readiness from the gear, and the repair of an account imported with 0.9. All invented."""

import json
from contextlib import closing
from dataclasses import replace

import pytest

import account_files as files
import stats_samples
from draftiqe7.account.groups import in_use
from draftiqe7.account.model import Choices, GearPiece, Slot, Speeds
from draftiqe7.account.preview import make_preview
from draftiqe7.account.readiness import best, propose
from draftiqe7.account.reading import parse_account
from draftiqe7.backup.files import create_backup, read_backup
from draftiqe7.backup.problems import BackupFileError
from draftiqe7.backup.restoring import Mode, restore
from draftiqe7.db import gear_state
from draftiqe7.db.builds import ImportRepository
from draftiqe7.db.database import open_database
from draftiqe7.db.repair import Repair
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.models.hero import parse_catalog
from draftiqe7.roster import Readiness, RosterEntry
from draftiqe7.stats import StatsBook, StatsStore
from draftiqe7.ui import gear_repair
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.roster_page import RosterPage
from hero_datasets import dataset, hero

CATALOG = parse_catalog(dataset(*[hero(number) for number in range(1, 9)]))


def worn(*enhance):
    return tuple(GearPiece(number, slot, "speed", "epic", 85, level, None, None)
                 for number, (slot, level) in enumerate(zip(Slot, enhance), 1))


@pytest.mark.parametrize("enhance, readiness, reason", [
    ((), Readiness.PLANNED, "No gear"),
    ((15,) * 6, Readiness.READY, "6 pieces, all +15"),
    ((15, 15, 15, 15, 12, 12), Readiness.READY, "6 pieces, 4 at +15"),
    ((15, 15, 15, 15, 15, 9), Readiness.BUILT, "6 pieces, 5 at +15"),
    ((15, 15, 15, 12, 12, 12), Readiness.BUILT, "6 pieces, 3 at +15"),
    ((9,) * 6, Readiness.BUILT, "6 pieces, 0 at +15"),
    ((15, 15, 15, 15, 15, 6), Readiness.IN_PROGRESS, "A piece is only +6"),
    ((15,) * 5, Readiness.IN_PROGRESS, "Only 5 of 6 pieces"),
    ((0,), Readiness.IN_PROGRESS, "Only 1 of 6 pieces"),
])
def test_the_table_of_readiness(enhance, readiness, reason):
    found = propose(worn(*enhance))
    assert (found.readiness, found.reason) == (readiness, reason)


def test_the_furthest_copy_of_a_hero_counts():
    assert best([(), worn(*(15,) * 6)]).readiness is Readiness.READY
    assert best([]).readiness is Readiness.PLANNED


def account():
    """Eight invented heroes: 1-4 full gear, 5 half built, 6 four pieces, 7 and 8 none."""
    heroes, items = [], []
    for number in range(1, 9):
        entry = files.hero(f"h{number}", f"Sample Hero {number}", spd=0)
        if number <= 4:
            entry["spd"] = 200 + number
            items += files.dress(entry)
        elif number == 5:
            entry["spd"] = 150
            items += files.dress(entry, enhance=9)
        elif number == 6:
            pieces = files.dress(entry)[:4]
            entry["equipment"] = {piece["gear"]: piece for piece in pieces}
            items += pieces
        heroes.append(entry)
    return {"heroes": heroes, "items": items}


def ids(*numbers):
    return frozenset(f"sample:{number}" for number in numbers)


ALL = ids(*range(1, 9))


def import_as_0_9(db, profile_id, data=None):
    """What 0.9 left behind: all Ready, no speeds, and no note of who set what."""
    profiles = ProfileRepository(db)
    found = parse_account(files.content(data or account()))[1]
    preview = make_preview(found, CATALOG, profiles.roster(profile_id))
    ImportRepository(db).apply(profile_id, preview, Choices(
        Readiness.READY, ALL, speeds=Speeds.LEAVE))
    with db:
        db.execute("DELETE FROM app_settings WHERE key = ?", (f"gear:{profile_id}",))


@pytest.fixture
def old(tmp_path):
    with closing(open_database(tmp_path / "user.db")) as db:
        profiles = ProfileRepository(db)
        one = profiles.create("One").id
        import_as_0_9(db, one)
        yield db, profiles, one, Repair(db)


def levels(profiles, one):
    return {int(hero_id.split(":")[1]): (entry.readiness.value, entry.speed)
            for hero_id, entry in profiles.roster(one).items()}


def test_an_account_of_0_9_is_set_from_its_gear_in_one_step_and_back(old):
    db, profiles, one, repair = old
    before = profiles.roster(one)
    assert set(levels(profiles, one).values()) == {("ready", None)}
    offer = repair.offer(one)
    assert set(offer.readiness) == ids(5, 6, 7, 8) and not offer.by_hand
    assert offer.speeds == {f"sample:{n}": v for n, v in
                            {1: 201, 2: 202, 3: 203, 4: 204, 5: 150}.items()}
    repair.apply(one)
    assert levels(profiles, one) == {
        1: ("ready", 201), 2: ("ready", 202), 3: ("ready", 203), 4: ("ready", 204),
        5: ("built", 150), 6: ("in_progress", None), 7: ("planned", None),
        8: ("planned", None)}
    assert repair.offer(one) is None and repair.undoable(one) == 8  # offered once
    assert repair.undo(one) == 8 and profiles.roster(one) == before
    assert repair.offer(one) is None and repair.undoable(one) == 0


def test_what_the_player_set_by_hand_is_left_unless_asked_for(old):
    db, profiles, one, repair = old
    profiles.set_readiness(one, "sample:7", Readiness.IN_PROGRESS)
    profiles.set_readiness(one, "sample:1", Readiness.PLANNED)
    profiles.set_readiness(one, "sample:8", Readiness.BUILT)
    profiles.set_readiness(one, "sample:8", Readiness.READY)  # the same as imported
    profiles.set_speed(one, "sample:2", 260)
    profiles.set_unavailable(one, "sample:3", True)
    offer = repair.offer(one)
    assert set(offer.by_hand) == ids(1, 7, 8) and "sample:2" not in offer.speeds
    repair.apply(one, also=ids(8))
    now = profiles.roster(one)
    assert now["sample:1"] == RosterEntry("sample:1", Readiness.PLANNED, speed=201)
    assert now["sample:7"].readiness is Readiness.IN_PROGRESS
    assert now["sample:8"].readiness is Readiness.PLANNED
    assert now["sample:2"].speed == 260 and now["sample:3"].unavailable
    profiles.set_speed(one, "sample:5", 190)  # after the repair: stays through its undo
    repair.undo(one)
    now = profiles.roster(one)
    assert now["sample:5"] == RosterEntry("sample:5", Readiness.READY, speed=190)
    assert now["sample:8"].readiness is Readiness.READY and now["sample:2"].speed == 260


def test_the_import_can_still_be_undone_after_a_repair(old):
    db, profiles, one, repair = old
    repair.apply(one)
    imports = ImportRepository(db)
    assert imports.undo_plan(one).changed_since == ()
    imports.undo(one)
    assert profiles.roster(one) == {}


def test_repair_keeps_working_when_later_imports_changed_nothing(tmp_path):
    with closing(open_database(tmp_path / "user.db")) as db:
        profiles = ProfileRepository(db)
        one = profiles.create("One").id
        import_as_0_9(db, one)
        import_as_0_9(db, one)  # 0.9 again: the first record is the only one with changes
        assert set(Repair(db).offer(one).readiness) == ids(5, 6, 7, 8)


def test_a_repair_that_fails_changes_nothing(old):
    db, profiles, one, repair = old
    before = list(db.iterdump())
    db.execute("CREATE TRIGGER fail BEFORE UPDATE ON import_changes "
               "BEGIN SELECT RAISE(ABORT, 'planned'); END")
    with pytest.raises(Exception, match="planned"):
        repair.apply(one)
    db.execute("DROP TRIGGER fail")
    assert list(db.iterdump()) == before


def test_no_means_no_and_nothing_to_do_means_no_offer(old):
    db, profiles, one, repair = old
    before = profiles.roster(one)
    repair.decline(one)
    assert repair.offer(one) is None and profiles.roster(one) == before
    assert repair.offer(profiles.create("Two").id) is None


def test_an_import_of_today_needs_no_repair_and_follows_new_gear(tmp_path):
    with closing(open_database(":memory:")) as db:
        profiles = ProfileRepository(db)
        one = profiles.create("One").id
        imports = ImportRepository(db)
        preview = make_preview(parse_account(files.content(account()))[1], CATALOG, {})
        imports.apply(one, preview, Choices(add=ALL, chosen={"sample:4": Readiness.BUILT}))
        assert Repair(db).offer(one) is None
        assert levels(profiles, one)[7] == ("planned", None)
        assert levels(profiles, one)[1] == ("ready", 201)
        assert gear_state.by_hand(db, one, {
            k: v.readiness.value for k, v in profiles.roster(one).items()}) == ids(4)


def test_who_set_what_goes_with_a_backup(old, tmp_path):
    db, profiles, one, repair = old
    repair.apply(one)
    profiles.set_readiness(one, "sample:2", Readiness.BUILT)
    create_backup(db, tmp_path / "data", tmp_path / "copy.draftiqe7-backup")
    with closing(open_database(tmp_path / "other.db")) as other:
        theirs = ProfileRepository(other)
        theirs.create("Someone")
        restore(other, tmp_path / "data2", read_backup(tmp_path / "copy.draftiqe7-backup"),
                Mode.ADD)
        new = next(p.id for p in theirs.list() if p.name == "One")
        note = gear_state.read(other, new)
        assert note["hand"] == ["sample:2"] and note["app"]["sample:7"] == "planned"
        assert Repair(other).undo(new) == 8  # the one edited by hand only gets its speed back
        assert theirs.roster(new)["sample:2"] == RosterEntry("sample:2", Readiness.BUILT)


# The offer on screen


@pytest.fixture
def window(tmp_path):
    with closing(open_database(tmp_path / "user.db")) as db:
        profiles = ProfileRepository(db)
        import_as_0_9(db, profiles.create("One").id)
        shown = MainWindow(db, CATALOG, tmp_path)
        shown.show()
        yield shown, profiles, profiles.list()[0].id, tmp_path
        shown.close()
        shown.deleteLater()


def test_the_window_offers_the_repair_once_and_copies_first(window):
    shown, profiles, one, folder = window
    strip = shown.repair_strip
    before = profiles.roster(one)
    assert strip.isVisible() and profiles.roster(one) == before  # asked, nothing done
    assert strip.words.text() == (
        "1 becomes Built. 1 becomes In progress. 2 become Planned (no gear). "
        "5 heroes get their speed.")
    strip.show_button.click()
    assert "Sample Hero 7: Planned (no gear)" in strip.names.text()
    strip.yes.click()
    copies = list((folder / "safety_copies").glob("before-gear-*"))
    assert len(copies) == 1
    assert read_backup(copies[0]).rows["profile_heroes"][0]["speed"] is None  # as it was
    assert profiles.roster(one)["sample:7"].readiness is Readiness.PLANNED
    assert strip.isVisible() and strip.title.text() == "Done"
    assert shown.roster_page.readiness["sample:7"].currentData() == Readiness.PLANNED
    strip.undo_button.click()
    assert profiles.roster(one) == before and strip.isHidden()


def test_without_a_safety_copy_nothing_is_changed(window, monkeypatch):
    shown, profiles, one, folder = window
    before = profiles.roster(one)

    def no_room(*_args, **_kwargs):
        raise BackupFileError("No safety copy could be made, so nothing was changed.")

    monkeypatch.setattr(gear_repair, "copy_before_repair", no_room)
    shown.repair_strip.yes.click()
    assert profiles.roster(one) == before
    assert shown.repair_strip.problem.isVisible()


def test_no_puts_the_offer_away_for_good(window):
    shown, profiles, one, _ = window
    shown.repair_strip.no.click()
    shown.repair_strip.show_profile(one)
    assert shown.repair_strip.isHidden() and profiles.roster(one)["sample:7"].speed is None


# What the roster says about gear


def test_the_roster_shows_base_speed_without_gear_and_proposes_readiness(window):
    shown, profiles, one, _ = window
    page = shown.roster_page
    page.show_hero("sample:7")  # no gear, and still Ready as 0.9 left it
    assert page.gear_words.text() == "No gear. It suggests Planned."
    assert page.speed["sample:7"].specialValueText() == "-"  # its base speed is unknown here
    page.use_gear.click()
    assert profiles.roster(one)["sample:7"].readiness is Readiness.PLANNED
    assert page.use_gear.isHidden() and profiles.roster(one)["sample:7"].speed is None


def test_without_gear_the_base_speed_is_shown_and_not_stored(tmp_path):
    catalog = replace(CATALOG, heroes=tuple(
        replace(one, stats=(("Speed", 107.0),)) if one.id == "sample:7" else one
        for one in CATALOG.heroes))
    with closing(open_database(tmp_path / "user.db")) as db:
        profiles = ProfileRepository(db)
        import_as_0_9(db, profiles.create("One").id)
        page = RosterPage(profiles, catalog, imports=ImportRepository(db))
        page.show_profile(profiles.list()[0].id)
        spin = page.speed["sample:7"]
        assert (spin.value(), spin.text()) == (0, "107 no gear")
        assert profiles.roster(profiles.list()[0].id)["sample:7"].speed is None
        page.deleteLater()


def test_heroes_used_in_rta_are_told_apart_and_popular_is_not_called_good(tmp_path):
    StatsStore(tmp_path).save([stats_samples.counted()])
    book = StatsBook(StatsStore(tmp_path), today=lambda: stats_samples.TODAY)
    used = in_use(book, None)
    assert used.heroes and "top players" in used.source and "good" not in used.source
    lacking = in_use(book, "gold")
    assert lacking.heroes == used.heroes and lacking.source.startswith("No figures for Gold.")
    assert in_use(None, "gold") is None
