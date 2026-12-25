"""What a new import says about the one before it. Invented heroes and files only."""

import copy

import pytest
from PySide6.QtWidgets import QApplication

import account_files as files
from draftiqe7.account.changes import Changes
from draftiqe7.account.model import Choices, Speeds
from draftiqe7.account.preview import make_preview
from draftiqe7.account.reading import read_account
from draftiqe7.db.builds import ImportRepository
from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.models.hero import parse_catalog
from draftiqe7.roster import Readiness
from draftiqe7.ui.import_page import ImportPage
from draftiqe7.ui.theme import apply_theme
from hero_datasets import dataset, hero

CATALOG = parse_catalog(dataset(*[hero(number) for number in range(1, 5)]), approved=frozenset())


class Run:
    def __init__(self, folder):
        self.folder = folder
        self.db = open_database(":memory:")
        self.profiles = ProfileRepository(self.db)
        self.one, self.two = (self.profiles.create(name).id for name in ("One", "Two"))
        self.imports = ImportRepository(self.db)

    def take(self, data, profile=None, **choices):
        profile = profile or self.one
        _, account = read_account(files.write(self.folder, data))
        roster = self.profiles.roster(profile)
        preview = make_preview(account, CATALOG, roster, self.imports.speeds(profile))
        ticked = {"add": frozenset(line.hero_id for line in preview.new),
                  "replace_readiness": frozenset(line.hero_id for line in preview.owned
                                                 if line.hero_id not in self.imports.by_hand(
                                                     profile, roster))}
        self.imports.apply(profile, preview, Choices(**(ticked | choices)))
        return self.imports.changes(profile)


@pytest.fixture
def run(tmp_path):
    made = Run(tmp_path)
    yield made
    made.db.close()


def test_the_first_import_has_nothing_to_compare_with(run):
    found = run.take(files.account())
    assert found.previous is None
    assert found.new == ("sample:1", "sample:2")
    assert not (found.gear or found.speed or found.readiness or found.gone)
    assert ("Names that no hero has: Sample Stranger", 1) in found.unread


def test_the_same_pieces_in_another_order_are_no_change(run):
    data = files.account()
    run.take(data)
    later = copy.deepcopy(data)
    later["items"].reverse()
    later["heroes"].reverse()
    for piece in later["items"]:
        piece["substats"].reverse()
    found = run.take(later)
    assert found.previous and not (found.new or found.gear or found.speed
                                   or found.readiness or found.gone)


def test_a_changed_piece_a_new_speed_and_a_hero_gone_are_named(run):
    data = files.account()
    run.take(data)
    later = copy.deepcopy(data)
    first = later["heroes"][0]
    piece = next(item for item in later["items"] if item["id"] == "h1-1")
    piece["substats"][1]["value"] += 3
    first["spd"] = 250
    gone = later["heroes"].pop(1)
    later["items"] = [item for item in later["items"] if item.get("equippedById") != gone["id"]]
    later["heroes"].append(files.hero("h9", "Sample Hero 4", spd=120))
    found = run.take(later)
    assert found.gear == ("sample:1",)
    assert [(one.hero_id, one.before, one.now, one.kept) for one in found.speed] == [
        ("sample:1", 231, 250, None)]
    assert found.gone == ("sample:2",) and found.new == ("sample:4",)
    # The roster followed the file, and the hero who left it is still there.
    roster = run.profiles.roster(run.one)
    assert roster["sample:1"].speed == 250 and "sample:2" in roster


def test_a_speed_the_player_typed_stays_and_is_said_so(run):
    data = files.account()
    run.take(data)
    run.profiles.set_speed(run.one, "sample:1", 199)
    data["heroes"][0]["spd"] = 250
    found = run.take(data)
    assert [(one.hero_id, one.kept) for one in found.speed] == [("sample:1", 199)]
    assert run.profiles.roster(run.one)["sample:1"].speed == 199


def test_taking_no_speeds_keeps_the_roster_and_says_so(run):
    data = files.account()
    run.take(data)
    data["heroes"][0]["spd"] = 250
    found = run.take(data, speeds=Speeds.LEAVE)
    assert found.speed[0].kept == 231


def test_gear_taken_off_changes_readiness_the_app_gave(run):
    data = files.account()
    run.take(data)
    assert run.profiles.roster(run.one)["sample:1"].readiness is Readiness.READY
    data["heroes"][0]["equipment"] = {}
    data["items"] = [item for item in data["items"] if item.get("equippedById") != "h1"]
    found = run.take(data)
    assert found.gear == ("sample:1",)
    assert found.readiness == (("sample:1", "ready", "planned"),)


def test_each_profile_keeps_its_own_and_undo_brings_the_one_before_back(run):
    data = files.account()
    run.take(data)
    first = run.imports.changes(run.one)
    run.take(data, profile=run.two)
    assert run.imports.changes(run.two).previous is None
    data["heroes"][0]["spd"] = 250
    second = run.take(data)
    assert second.speed and run.imports.changes(run.one) == second
    run.imports.undo(run.one)
    assert run.imports.changes(run.one) == first
    assert run.profiles.roster(run.one)["sample:1"].speed == 231
    run.imports.undo(run.one)
    assert run.imports.changes(run.one) is None


def test_it_survives_its_own_storing(run):
    found = run.take(files.account())
    assert Changes.from_dict(found.to_dict()) == found


def test_the_page_shows_it_after_the_import_and_later(run, tmp_path):
    apply_theme(QApplication.instance())
    page = ImportPage(run.profiles, run.imports, CATALOG)
    page.show_profile(run.one)
    page.show()
    for speed in (231, 250):
        data = files.account()
        data["heroes"][0]["spd"] = speed
        page.open(files.write(tmp_path, data))
        page._pool.waitForDone()
        QApplication.processEvents()
        page.store()
    button, names = page.outcome_changes.rows["speed"]
    assert button.text() == "▸ Changed speed: 1" and names.isHidden()
    button.click()
    assert not names.isHidden() and names.text() == "Sample Hero 1: 231 to 250"
    page.done_button.click()
    assert not page.changes_button.isHidden() and page.last_changes.isHidden()
    page.changes_button.click()
    assert not page.last_changes.isHidden() and "speed" in page.last_changes.rows
    page.show_profile(run.two)
    assert page.last_panel.isHidden()
    page.finish()
    page.close()
    page.deleteLater()
