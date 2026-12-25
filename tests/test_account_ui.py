"""The import page: choose, check, choose what may happen, result and undo."""

import os
import sqlite3
import time

import pytest
from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QFont, QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

import account_files as files
from draftiqe7.account import fribbels
from draftiqe7.account.model import Speeds
from draftiqe7.db.builds import ImportRepository
from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.models.hero import NO_DATA, parse_catalog
from draftiqe7.roster import Readiness, RosterEntry
from draftiqe7.ui import import_page
from draftiqe7.ui.import_page import AFTER, HERO, ImportPage
from draftiqe7.ui.theme import apply_theme
from hero_datasets import artifact, dataset, hero

CATALOG = parse_catalog(dataset(*[hero(number) for number in range(1, 5)],
                                artifacts=[artifact()]))


class Setup:
    def __init__(self, catalog=CATALOG):
        apply_theme(QApplication.instance())
        self.db = open_database(":memory:")
        self.profiles = ProfileRepository(self.db)
        self.one, self.two = (self.profiles.create(name).id for name in ("One", "Two"))
        self.page = ImportPage(self.profiles, ImportRepository(self.db), catalog)
        self.page.show_profile(self.one)
        self.page.resize(1000, 560)
        self.page.show()
        self.changes = []
        self.page.changed.connect(lambda: self.changes.append(1))

    def roster(self):
        return self.profiles.roster(self.one)

    def open(self, path):
        self.page.open(path)
        self.page._pool.waitForDone()
        QApplication.processEvents()

    def row(self, name):
        table = self.page.table
        return next(row for row in range(table.rowCount()) if table.item(row, HERO).text() == name)

    def tick(self, name, on=True):
        self.page.table.item(self.row(name), HERO).setCheckState(
            Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def after(self, name):
        return self.page.table.item(self.row(name), AFTER).text()

    def notes(self):
        return dict(self.page.notes())


@pytest.fixture
def app():
    opened = []

    def start(**changes):
        opened.append(Setup(**changes))
        return opened[-1]

    yield start
    for setup in opened:
        setup.page.finish()
        setup.page.close()
        setup.page.deleteLater()
        setup.db.close()


@pytest.fixture
def save_file(tmp_path):
    return files.write(tmp_path, files.account())


def test_the_whole_way_from_a_file_to_undo(app, save_file, monkeypatch):
    run = app()
    page = run.page
    assert page.last_panel.isHidden() and page.views.currentWidget() is page._start
    run.open(save_file)
    assert page.views.currentWidget() is page._check
    assert run.roster() == {} and not run.changes  # looking stores nothing
    assert page.focusWidget() is page.import_button and page.details.isHidden()
    assert page.summary.text() == (
        "2 heroes, 2 new. From their gear: 2 Ready. 2 speeds filled in.")
    page.import_button.click()  # one answer: everything is ticked
    assert page.views.currentWidget() is page._result
    assert run.roster() == {
        "sample:1": RosterEntry("sample:1", Readiness.READY, speed=231),
        "sample:2": RosterEntry("sample:2", Readiness.READY, speed=180)}
    assert "2 new heroes added" in page.outcome.text() and "2 Ready" in page.outcome.text()
    page.done_button.click()
    assert "3 heroes, 14 pieces of gear" in page.last.text()
    assert "2 heroes recognised" in page.last.toolTip()
    monkeypatch.setattr(page, "_confirm_undo", lambda plan: True)
    page.undo_button.click()
    assert run.roster() == {} and page.last_panel.isHidden() and len(run.changes) == 2


def test_nothing_chosen_by_hand_changes_without_a_tick(app, save_file):
    run = app()
    run.profiles.set_readiness(run.one, "sample:1", Readiness.PLANNED)
    run.profiles.set_speed(run.one, "sample:1", 240)
    run.profiles.set_unavailable(run.one, "sample:1", True)
    mine = run.roster()["sample:1"]
    run.open(save_file)
    assert run.after("Sample Hero 1") == "No change"
    assert run.page.table.item(run.row("Sample Hero 1"), HERO).checkState() == (
        Qt.CheckState.Unchecked)
    tip = run.page.table.item(run.row("Sample Hero 1"), AFTER).toolTip()
    assert "You set Planned. The gear suggests Ready" in tip  # a proposal, not a change
    assert "1 you set yourself stays as they are" in run.page.summary.text()
    assert run.page.speeds.currentData() == Speeds.FILL_GAPS
    assert run.page.readiness.currentData() is None  # as their gear says
    assert any("Sample Hero 1" in line for line in run.notes()["Does not fit together"])
    run.page.store()
    assert run.roster()["sample:1"] == mine


def test_what_is_ticked_is_shown_first_and_then_done(app, save_file):
    run = app()
    run.profiles.set_readiness(run.one, "sample:1", Readiness.READY)
    run.profiles.set_speed(run.one, "sample:1", 240)
    run.open(save_file)
    run.tick("Sample Hero 2", on=False)
    run.tick("Sample Hero 1")
    run.page.readiness.setCurrentIndex(run.page.readiness.findData(Readiness.BUILT))
    run.page.speeds.setCurrentIndex(run.page.speeds.findData(Speeds.REPLACE))
    assert run.after("Sample Hero 1") == "Built, speed 231"
    assert run.after("Sample Hero 2") == "Not added"
    text = run.page.summary.text()
    assert "0 new, 1 already yours" in text and "Readiness: 1 Built" in text
    assert "1 speed updated" in text  # 240 was there before, so nothing is "filled in"
    run.page.store()
    assert run.roster() == {
        "sample:1": RosterEntry("sample:1", Readiness.BUILT, speed=231)}


def test_the_whole_list_works_by_keyboard(app, save_file):
    run = app()
    run.open(save_file)
    table = run.page.table
    run.page.details_button.click()
    table.setFocus()
    for column in (0, 3, 1):
        table.setCurrentCell(1, column)
        before = table.item(1, HERO).checkState()
        QTest.keyClick(table, Qt.Key.Key_Space)
        assert table.item(1, HERO).checkState() != before
    spoken = table.item(1, HERO).data(Qt.ItemDataRole.AccessibleTextRole)
    assert "Sample Hero 2, not ticked" in spoken and "6 pieces, all +15" in spoken
    QTest.keyClick(table, Qt.Key.Key_Tab)
    assert run.page.focusWidget() is run.page.one
    for control in (table, run.page.one, run.page.readiness, run.page.speeds, run.page.side):
        assert control.accessibleName()


def test_all_are_ticked_and_the_note_on_ownership_is_beside_the_button(app, save_file):
    run = app()
    run.open(save_file)
    page = run.page
    page.details_button.click()
    QApplication.processEvents()
    assert page.choices().add == {"sample:1", "sample:2"}
    reason = next(label for label in page._check.findChildren(QLabel)
                  if "does not prove that you own" in label.text())
    beside, button = (QRect(w.mapTo(page, QPoint(0, 0)), w.size())
                      for w in (reason, page.tick_button))
    assert reason.isVisible() and page.rect().contains(beside)
    assert 0 <= beside.left() - button.right() <= 20
    assert beside.top() <= button.center().y() <= beside.bottom()


def test_tick_all_ticks_new_heroes_only_and_then_unticks_all(app, save_file):
    run = app()
    run.profiles.set_readiness(run.one, "sample:1", Readiness.READY)
    run.open(save_file)
    button = run.page.tick_button
    assert button.text() == "Untick all"
    button.click()
    assert run.page.choices().add == set() and button.text() == "Tick all new heroes"
    button.click()
    assert run.page.choices().add == {"sample:2"}
    assert run.page.choices().replace_readiness == frozenset()
    run.tick("Sample Hero 1")
    assert button.text() == "Untick all"
    button.click()
    assert run.page.choices().add == run.page.choices().replace_readiness == frozenset()


def test_speeds_say_that_ticks_do_not_matter(app, save_file):
    run = app()
    run.profiles.set_readiness(run.one, "sample:1", Readiness.READY)
    run.open(save_file)
    run.page.details_button.click()
    QApplication.processEvents()
    speeds = run.page.speeds
    label = next(label for label in run.page._check.findChildren(QLabel)
                 if label.text() == "Speeds, for all heroes in the file")
    assert label.isVisible() and label.width() >= label.sizeHint().width()
    assert speeds.accessibleName() == label.text()
    speeds.setCurrentIndex(speeds.findData(Speeds.REPLACE))
    assert run.after("Sample Hero 1") == "Ready, speed 231"  # though it is not ticked
    assert "ticked or not" in speeds.accessibleDescription()


def test_a_tested_format_claims_no_more_than_was_tested(app, save_file, monkeypatch):
    def state(run):
        run.open(save_file)
        return " ".join(label.text() for label in run.page.side.findChildren(QLabel))

    monkeypatch.setattr(fribbels, "TESTED_VERSIONS", ())
    assert "Not tested yet with a real, current file." in state(app())
    monkeypatch.setattr(fribbels, "TESTED_VERSIONS", ("0.0.1",))
    words = state(app())
    assert "Tested with version 0.0.1; this file does not name its version." in words
    assert "Fully" not in words


def test_imported_gear_can_be_compared_piece_by_piece(app, tmp_path):
    data = files.account()
    data["items"][0] |= {"set": "SampleNewSet", "level": 0, "enhance": 12}
    data["heroes"].append(files.hero("h4", "Sample Hero 1", artifactName="Sample <b>Cup</b>"))
    run = app()
    run.open(files.write(tmp_path, data))
    run.page.store()
    run.page.done_button.click()
    before = run.db.total_changes
    run.page.gear_button.click()
    view = run.page.gear
    assert run.page.views.currentWidget() is view and view.isVisible()
    names = [view.heroes.itemText(index) for index in range(view.heroes.count())]
    assert names == ["Sample Hero 1", "Sample Hero 1 (copy 2)", "sample héro 2", "Sample Stranger"]
    assert "Artifact: Sample Ring, level 30. Imprint value: 7.2" in view.about.text()

    def cells(row):
        return [view.table.item(row, column).text() for column in range(4)]

    assert cells(0) == ["Weapon +12\nEpic, level unknown", "Unknown", "Attack 100",
                        "Attack 8%\nHealth 7%\nEffectiveness 6%\nCritical damage 5%"]
    assert cells(2)[2:] == ["Defense 100",
                            "Speed 8\nHealth 7%\nEffectiveness 6%\nCritical damage 5%"]
    view.heroes.setCurrentIndex(1)
    assert "Sample <b>Cup</b>, level unknown" in view.about.text()
    assert view.about.textFormat() == Qt.TextFormat.PlainText
    assert cells(0) == ["Weapon: none", "", "", ""]
    assert not view.table.item(0, 0).flags() & Qt.ItemFlag.ItemIsEditable
    assert run.db.total_changes == before
    view.back_button.click()
    assert run.page.views.currentWidget() is run.page._start


def test_a_refused_file_says_why_and_changes_nothing(app, tmp_path):
    run = app()
    run.open(files.write(tmp_path, b"{"))
    page = run.page
    assert page.views.currentWidget() is page._start and page.choose_button.isEnabled()
    assert page.problem.isVisible() and "ends too early" in page.problem.text()
    run.open(files.write(tmp_path, files.account()))
    assert page.views.currentWidget() is page._check


def test_everything_strange_about_the_file_is_listed(app, tmp_path):
    data = files.account()
    data["items"][0] |= {"set": "SampleNewSet"}
    data["items"][1]["enhance"] = 99
    data["heroes"][1]["artifactName"] = "Sample <b>Cup</b>"
    path = files.write(tmp_path, data)
    run = app()
    old = time.time() - 60 * 86400
    os.utime(path, (old, old))
    run.open(path)
    notes = run.notes()
    unknown = " ".join(notes["Not known to this app"])
    assert "Sample Stranger" in unknown and "SampleNewSet" in unknown
    assert "Sample <b>Cup</b>" in unknown
    assert "enhancement that is not from 0 to 15: 1" in notes["Left out"][0]
    assert "worn pieces" in notes["Does not fit together"][0].lower()
    assert "saved 60 days ago" in notes["Is this file still right?"][0]
    for label in run.page.findChildren(QLabel):  # nothing from a file is ever markup
        if "Cup" in label.text():
            assert label.textFormat() == Qt.TextFormat.PlainText


def test_a_file_without_any_known_hero_cannot_be_imported(app, tmp_path):
    data = files.account()
    for entry in data["heroes"]:
        entry["name"] = f"Sample Stranger {entry['id']}"
    run = app()
    run.open(files.write(tmp_path, data))
    assert not run.page.import_button.isEnabled()
    assert "nothing to import" in run.page.summary.text()


def test_without_hero_data_the_page_says_what_to_do(app, save_file):
    run = app(catalog=NO_DATA)
    run.open(save_file)
    assert "Install the hero data first" in run.page.problem.text()
    assert run.page.views.currentWidget() is run.page._start


def test_another_profile_never_gets_a_file_opened_for_the_first(app, save_file):
    run = app()
    run.open(save_file)
    run.page.show_profile(run.two)
    assert run.page.views.currentWidget() is run.page._start and run.page._preview is None
    run.page.open(save_file)  # still being read when the profile changes
    run.page.show_profile(run.one)
    run.page._pool.waitForDone()
    QApplication.processEvents()
    assert run.page.views.currentWidget() is run.page._start and run.page.choose_button.isEnabled()


def test_the_same_profile_again_keeps_what_is_being_checked(app, save_file):
    run = app()
    run.open(save_file)
    run.page.show_profile(run.one)
    assert run.page.views.currentWidget() is run.page._check


def test_edits_on_the_roster_page_reach_the_open_preview(app, save_file):
    run = app()
    run.open(save_file)
    run.page.hide()
    run.profiles.set_readiness(run.one, "sample:1", Readiness.READY)
    run.page.show()
    choices = run.page.choices()
    assert choices.add == {"sample:2"} and choices.replace_readiness == frozenset()
    assert run.after("Sample Hero 1") == "Ready, speed 231"  # only the empty speed


def test_cancel_forgets_the_file(app, save_file):
    run = app()
    run.open(save_file)
    run.page.cancel_button.click()
    assert run.page._found is None and run.page.table.rowCount() == 0
    assert run.roster() == {} and run.page.last_panel.isHidden()


@pytest.mark.parametrize("answer, left", [
    ("keep", {"sample:1"}), ("Undo everything", set()), ("Cancel", {"sample:1", "sample:2"}),
    ("Escape", {"sample:1", "sample:2"})])
def test_undo_asks_about_later_edits(app, save_file, answer, left):
    run = app()
    run.open(save_file)
    run.page.store()
    run.profiles.set_readiness(run.one, "sample:1", Readiness.BUILT)
    asked = []

    def press():
        box = QApplication.activeModalWidget()
        asked.append(box.text())
        assert box.defaultButton().text() == "Cancel"
        if answer == "Escape":
            QTest.keyClick(box, Qt.Key.Key_Escape)
        else:
            next(button for button in box.buttons() if answer in button.text()).click()

    QTimer.singleShot(0, press)
    run.page.ask_undo()
    assert "Sample Hero 1" in asked[0] and set(run.roster()) == left


def test_a_database_that_refuses_is_reported_and_the_preview_stays(app, save_file, monkeypatch):
    run = app()
    run.open(save_file)
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warned.append(args))

    def locked(*_args):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(run.page._imports, "apply", locked)
    run.page.store()
    assert warned and run.page.views.currentWidget() is run.page._check and not run.changes


def test_only_fribbels_is_offered_and_its_state_is_honest(app, monkeypatch):
    monkeypatch.setattr(fribbels, "TESTED_VERSIONS", ())
    page = app().page
    words = " ".join(label.text() for label in page.findChildren(QLabel))
    assert "Fribbels" in words and "Aria" not in words
    assert "Not tested yet" in page.tested.text()
    monkeypatch.setattr(fribbels, "TESTED_VERSIONS", ("0.0.1",))
    assert "0.0.1" in app().page.tested.text()


# Shapes


@pytest.fixture(params=[False, True], ids=["normal text", "large text"])
def text_size(request):
    qt = QApplication.instance()
    before, font = QFont(qt.font()), QFont(qt.font())
    words, wanted = "Also recommend Built heroes", 300  # as in test_visuals.py
    if request.param:
        for _ in range(4):
            font.setPointSizeF(
                font.pointSizeF() * wanted / QFontMetricsF(font).horizontalAdvance(words))
        qt.setFont(font)
    yield request.param
    qt.setFont(before)


@pytest.mark.parametrize("size", [(988, 500), (1240, 660), (1900, 980), (3420, 1340), (1060, 1800)])
def test_every_control_is_in_view_in_every_shape(app, save_file, text_size, size):
    run = app()
    page = run.page
    run.open(save_file)
    page.details_button.click()
    page.resize(2400, 1300)
    QApplication.processEvents()
    page.resize(*size)
    QApplication.processEvents()
    assert (page.width(), page.height()) == size
    controls = [page.readiness, page.speeds, page.side, page.table, page.tick_button,
                page.summary, page.cancel_button, page.import_button, page.one]
    places = [QRect(control.mapTo(page, QPoint(0, 0)), control.size()) for control in controls]
    for control, place in zip(controls, places, strict=True):
        assert page.rect().contains(place), control
        assert place.width() >= control.minimumSizeHint().width()
    assert not any(a.intersects(b) for n, a in enumerate(places) for b in places[n + 1:])
    side, table = places[2], places[3]
    if size[1] > size[0]:
        assert table.bottom() < side.top()
    else:
        assert table.right() < side.left()
    assert side.right() - table.left() <= import_page.TEXT


def test_the_page_does_not_widen_the_window(app, save_file, text_size):
    page = app().page
    page.resize(2400, 1300)
    QApplication.processEvents()
    page.resize(988, 500)
    QApplication.processEvents()
    assert page.minimumSizeHint().width() <= 980 and page.minimumSizeHint().height() <= 420


@pytest.mark.parametrize("size", [(988, 500), (3420, 1340), (1060, 1800)])
def test_the_gear_view_fits_every_shape(app, save_file, text_size, size):
    run = app()
    run.open(save_file)
    run.page.store()
    run.page.show_gear()
    run.page.resize(*size)
    QApplication.processEvents()
    view, table = run.page.gear, run.page.gear.table
    assert (run.page.width(), run.page.height()) == size
    for control in (view.heroes, view.back_button, view.about, table):
        assert run.page.rect().contains(
            QRect(control.mapTo(run.page, QPoint(0, 0)), control.size()))
    assert table.horizontalScrollBar().maximum() == 0  # all columns are in view
    assert table.rowHeight(0) >= 4 * table.fontMetrics().height()  # and all four substats


def test_one_hero_can_be_given_another_readiness_before_the_answer(app, tmp_path):
    run = app()
    data = files.account()
    data["heroes"][1]["equipment"] = {}
    data["items"] = [piece for piece in data["items"] if piece.get("equippedById") != "h2"]
    run.open(files.write(tmp_path, data))
    page = run.page
    assert "1 Ready, 1 Planned (no gear)" in page.summary.text()
    page.details_button.click()
    page.table.setCurrentCell(run.row("Sample Hero 2"), HERO)
    assert page.one_name.text() == "Sample Hero 2: No gear"
    page.one.setCurrentIndex(page.one.findData(Readiness.BUILT))
    assert run.after("Sample Hero 2").startswith("Built")
    page.store()
    assert run.roster()["sample:2"].readiness is Readiness.BUILT


def test_without_statistics_there_is_one_group_and_it_says_why(app, save_file):
    run = app()
    run.open(save_file)
    words = " ".join(label.text() for label in run.page.groups_panel.findChildren(QLabel))
    assert "All heroes in the file: 2" in words and "No statistics on this PC" in words
