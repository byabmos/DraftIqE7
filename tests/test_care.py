"""The screens of M13: first steps, backup and restore, own pictures, signed files, About.

Invented heroes and entries only. No test opens a file dialog or a message box.
"""

import json
from datetime import date

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

import coach_world as world
from draftiqe7 import own_pictures, signed_knowledge
from draftiqe7.access.signed import OlderFileError, SignedFileError
from draftiqe7.backup import SUFFIX, create_backup
from draftiqe7.db.database import open_database
from draftiqe7.knowledge.entries import KnowledgeError
from draftiqe7.knowledge.reviews import Reviews, Verdict
from draftiqe7.models.hero import NO_DATA, parse_catalog
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.stats.rank import RankChoice, save_rank
from draftiqe7.ui import about_section, backup_section, welcome
from draftiqe7.ui.main_window import MainWindow
from hero_datasets import dataset, hero
from test_access_keys import Owner
from test_hero_ui import png
from test_knowledge import entry, file

WAIT = 30
NAMED = parse_catalog(dataset(*(hero(n) for n in range(1, 5))), approved=frozenset())


@pytest.fixture
def start(tmp_path):
    opened = []

    def _start(name="here", catalog=world.CATALOG, size=(1260, 760)):
        directory = tmp_path / name
        directory.mkdir(exist_ok=True)
        connection = open_database(directory / "user.db")
        window = MainWindow(connection, catalog, directory)
        window.resize(*size)
        window.show()
        QTest.qWait(WAIT)
        opened.append((window, connection))
        return window

    yield _start
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


def ready(window, *numbers):
    for number in numbers:
        window._repo.set_readiness(window.current_profile_id(), f"sample:{number}",
                                   Readiness.READY)
    window.roster_page.changed.emit()


def done(window):
    window.care.guide.refresh()
    return [step.done for step in window.care.guide.steps]


# ---------------------------------------------------------------- first steps


def test_a_fresh_installation_is_led_and_an_old_one_is_not(start):
    window = start()
    assert window.care.guide.isHidden()  # the constructor alone shows nothing
    window.care.offer_first_steps()
    assert window.care.guide.isVisible()
    assert done(window) == [True, False, False, False, False]
    ready(window, 1)
    window.care.leave_first_steps()
    window.settings.set(welcome.SETTING, "")  # as before the guide existed
    assert window.settings.get(welcome.SETTING) == ""

    old = start("old")
    ready(old, 1)
    old.care.offer_first_steps()
    assert old.care.guide.isHidden() and old.settings.get(welcome.SETTING) is None


def test_each_step_shows_when_it_is_done(start):
    window = start()
    window.care.offer_first_steps()
    ready(window, 1, 2, 3, 4)
    assert done(window)[1] is False
    ready(window, 5)
    assert done(window)[1] is True
    profile = window.current_profile_id()
    window._repo.set_playstyles(profile, [Playstyle.CONTROL])
    save_rank(window.settings, profile, RankChoice(chosen="champion"))
    window.tabs.setCurrentWidget(window.draft_page)
    QTest.keyClicks(window.draft_page.search, "07")
    QTest.keyClick(window.draft_page.search, Qt.Key.Key_Return)
    QTest.qWait(900)  # the strip looks for itself
    assert [step.done for step in window.care.guide.steps] == [True] * 5
    button = window.care.guide.buttons[welcome.DRAFT]
    assert button.text().startswith("✓") and "done" in button.accessibleName()
    assert "All steps are done" in window.care.guide.text.text()


def test_without_hero_data_the_first_step_says_what_to_do(start):
    window = start(catalog=NO_DATA)
    window.care.offer_first_steps()
    step = window.care.guide.steps[0]
    assert not step.done and "Collect hero data" in step.text
    window.care.guide.buttons[welcome.DATA].click()
    assert window.tabs.currentWidget() is window.settings_page


def test_the_steps_lead_to_their_screens(start):
    window = start()
    window.care.offer_first_steps()
    for key, page in ((welcome.HEROES, window.roster_page),
                      (welcome.PLAYSTYLE, window.playstyle_page),
                      (welcome.LEAGUE, window.stats_page),
                      (welcome.DRAFT, window.draft_page)):
        window.care.guide.buttons[key].setFocus()
        QTest.keyClick(window.care.guide.buttons[key], Qt.Key.Key_Space)
        assert window.tabs.currentWidget() is page


def test_leaving_lasts_and_settings_brings_the_steps_back(start):
    window = start()
    window.care.offer_first_steps()
    window.care.guide.leave_button.click()
    assert window.care.guide.isHidden()
    window.care.offer_first_steps()
    assert window.care.guide.isHidden()
    window.care.first.button.click()
    assert window.care.guide.isVisible()
    assert window.settings.get(welcome.SETTING) == welcome.OPEN


@pytest.mark.parametrize("catalog", [world.CATALOG, NO_DATA])
def test_the_smallest_window_stays_as_small_with_the_steps(start, catalog):
    window = start(catalog=catalog, size=(1000, 640))
    window.care.offer_first_steps()
    window.tabs.setCurrentWidget(window.draft_page)
    QTest.qWait(WAIT)
    assert window.minimumSizeHint().width() <= 1000
    assert window.minimumSizeHint().height() <= 640
    assert window.height() == 640 and window.care.guide.isVisible()


# ---------------------------------------------------------------- backup and restore


def chosen(monkeypatch, path):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(path), ""))


def answer(monkeypatch, yes=True):
    button = QMessageBox.StandardButton
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *_: button.Yes if yes else button.No)


def test_saving_from_the_settings_writes_what_is_on_the_screen(start, monkeypatch, tmp_path):
    window = start()
    ready(window, 1, 2)
    page = window.draft_page
    window.tabs.setCurrentWidget(page)
    QTest.keyClicks(page.search, "07")
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    page.note.setText("typed, not yet left")
    window.show_updates()
    section = window.care.backup
    chosen(monkeypatch, tmp_path / "mine")  # without the ending
    section.save_button.click()
    target = tmp_path / f"mine{SUFFIX}"
    assert target.exists() and str(target) in section.saved.text()
    assert "2 heroes (2 ready)" in section.saved.text() and "1 note" in section.saved.text()


def test_nothing_is_saved_while_an_update_runs(start, monkeypatch, tmp_path):
    window = start()
    monkeypatch.setattr(type(window.updates), "running", property(lambda _: "check"))
    chosen(monkeypatch, tmp_path / "a")
    window.care.backup.save_backup()
    assert "update is running" in window.care.backup.saved.text()
    assert not list(tmp_path.glob("a*"))


def other_backup(start, tmp_path):
    other = start("other")
    ready(other, 3, 4, 5)
    other.rename_profile("From the other PC")
    other._repo.set_playstyles(other.current_profile_id(), [Playstyle.CONTROL])
    path = tmp_path / f"other{SUFFIX}"
    create_backup(other._connection, other._directory, path)
    other.hide()
    return path


def test_a_file_is_shown_before_anything_changes(start, tmp_path):
    path = other_backup(start, tmp_path)
    window = start()
    ready(window, 1)
    section = window.care.backup
    window.show_updates()
    section.look_at(path)
    assert not section.preview.isHidden()
    assert "From the other PC: 3 heroes" in section.file_holds.text()
    assert "My profile: 1 hero" in section.present.text()
    assert section.modes[backup_section.Mode.ADD].isChecked()  # the choice that loses nothing
    assert [p.name for p in window._repo.list()] == ["My profile"]
    section.cancel_button.click()
    assert section.preview.isHidden() and section._backup is None


def test_replacing_shows_the_restored_profiles_everywhere(start, monkeypatch, tmp_path):
    path = other_backup(start, tmp_path)
    window = start()
    ready(window, 1)
    page = window.draft_page
    window.tabs.setCurrentWidget(page)
    QTest.keyClicks(page.search, "07")
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    page.note.setText("a note of the old draft")
    window.show_updates()
    section = window.care.backup
    section.look_at(path)
    section.modes[backup_section.Mode.REPLACE].setChecked(True)
    answer(monkeypatch, yes=False)
    section.restore_button.click()
    assert [p.name for p in window._repo.list()] == ["My profile"]
    answer(monkeypatch)
    section.restore_button.click()
    QTest.qWait(WAIT)

    assert window.profiles.currentText() == "From the other PC"
    assert window.profiles.count() == 1
    profile = window.current_profile_id()
    assert sorted(window._repo.roster(profile)) == ["sample:3", "sample:4", "sample:5"]
    assert not page.draft.actions and page.note.text() == ""
    assert window.playstyle_page.boxes[Playstyle.CONTROL].isChecked()
    assert "safety_copies" in section.said.text() and section.preview.isHidden()
    for tab in range(window.tabs.count()):  # visiting every screen writes nothing old back
        window.tabs.setCurrentIndex(tab)
        QTest.qWait(WAIT)
    assert window._repo.roster(profile).keys() == {"sample:3", "sample:4", "sample:5"}
    assert window.draft_page._drafts.running(profile) is None


def test_adding_keeps_the_profile_on_the_screen_and_its_draft(start, tmp_path):
    path = other_backup(start, tmp_path)
    window = start()
    ready(window, 1)
    page = window.draft_page
    window.tabs.setCurrentWidget(page)
    QTest.keyClicks(page.search, "07")
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    before = window.current_profile_id()
    window.show_updates()
    window.care.backup.look_at(path)
    window.care.backup.restore_button.click()
    assert window.profiles.count() == 2 and window.current_profile_id() == before
    assert [a.hero for a in window.draft_page.draft.actions] == ["sample:7"]


def test_restored_reviews_are_in_use_at_once(start, tmp_path, monkeypatch):
    texts = tmp_path / "entries.json"
    texts.write_text(json.dumps(file(entry())), encoding="utf-8")
    monkeypatch.setattr(signed_knowledge, "in_use", lambda *_: (
        signed_knowledge.InUse(texts, 1, date(2027, 1, 2), 1), None))
    other = start("other")
    other.book = other.book.decide(other.book.items[0], Verdict.APPROVED,
                                   date(2027, 2, 1))
    path = tmp_path / f"other{SUFFIX}"
    create_backup(other._connection, other._directory, path)
    other.hide()
    window = start()
    assert not window.book.items[0].usable
    window.care.backup.look_at(path)
    assert window.care.backup.modes[backup_section.Mode.REPLACE].isChecked()  # nothing here yet
    answer(monkeypatch)
    window.care.backup.restore_button.click()
    assert window.book.items[0].usable and window.library_page.book is window.book
    assert window.draft_page._coach is not None
    assert Reviews(window._directory).decisions


def test_a_refused_file_says_why(start, tmp_path):
    window = start()
    (tmp_path / "bad").write_bytes(b"PK nothing")
    window.care.backup.look_at(tmp_path / "bad")
    assert "cannot be restored" in window.care.backup.said.text()
    assert window.care.backup.preview.isHidden()


def test_safety_copies_say_when_there_is_none(start):
    window = start()
    window.care.backup.ask_safety_copy()
    assert "no safety copy yet" in window.care.backup.said.text()


def test_the_start_ends_a_restore_that_was_cut_off(tmp_path, monkeypatch):
    from draftiqe7 import __main__

    monkeypatch.setenv("DRAFTIQE7_DATA_DIR", str(tmp_path))
    (tmp_path / "restore.journal.json").write_text('{"id": "x", "had_reviews": false}')
    assert __main__.main(run_event_loop=False) == 0
    assert not (tmp_path / "restore.journal.json").exists()


# ---------------------------------------------------------------- own pictures


@pytest.fixture
def pictures(tmp_path):
    folder = tmp_path / "pictures"
    (folder / "more").mkdir(parents=True)
    (folder / "Sample Hero 1.png").write_bytes(png("red"))
    (folder / "2_s.png").write_bytes(png("blue"))
    (folder / "more" / "Sample Hero 3_icon.jpg").write_bytes(png("green", "JPG"))
    (folder / "Nobody.png").write_bytes(png("red"))
    (folder / "4.png").write_bytes(b"not a picture")
    (folder / "notes.txt").write_text("not looked at")
    return folder


def test_own_pictures_are_matched_checked_and_copied(tmp_path, pictures):
    added = own_pictures.add_folder(tmp_path / "data", pictures, NAMED)
    assert (added.portraits, added.icons, added.heroes) == (1, 2, 3)
    assert added.unmatched == ("Nobody.png",) and added.unreadable == ("4.png",)
    assert own_pictures.count(tmp_path / "data") == (3, 3)
    store = own_pictures.OwnPictureStore(tmp_path / "data", tmp_path / "collected")
    heroes = {h.id: h for h in NAMED.heroes}
    assert store.load(heroes["sample:1"]).pixelColor(0, 0) == QColor("red")
    assert store.load_icon(heroes["sample:2"]).pixelColor(0, 0) == QColor("blue")
    assert store.load(heroes["sample:2"]) is None
    own_pictures.remove_all(tmp_path / "data")
    store.reload()
    assert store.load(heroes["sample:1"]) is None and pictures.exists()


def test_a_changed_copy_or_index_shows_nothing_of_it(tmp_path, pictures):
    data = tmp_path / "data"
    own_pictures.add_folder(data, pictures, NAMED)
    heroes = {h.id: h for h in NAMED.heroes}
    for path in (data / "own_pictures").glob("*.png"):
        path.write_bytes(png("black"))
    store = own_pictures.OwnPictureStore(data, tmp_path / "collected")
    assert store.load(heroes["sample:1"]) is None
    for text in ("{", '{"sample:1": {"portrait": "../../user.db"}}', "[1]"):
        (data / "own_pictures" / own_pictures.INDEX).write_text(text)
        store.reload()
        assert store.load(heroes["sample:1"]) is None


def test_too_large_a_picture_and_no_hero_data_are_refused(tmp_path, pictures, monkeypatch):
    with pytest.raises(own_pictures.PicturesError, match="hero data"):
        own_pictures.add_folder(tmp_path / "data", pictures, NO_DATA)
    monkeypatch.setattr(own_pictures, "MAX_BYTES", 10)
    added = own_pictures.add_folder(tmp_path / "data", pictures, NAMED)
    assert added.heroes == 0 and len(added.unreadable) == 4


def test_the_settings_show_own_pictures_at_once(start, pictures, monkeypatch):
    window = start(catalog=NAMED)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: str(pictures))
    window.show_updates()
    section = window.care.pictures
    section.choose_button.click()
    assert "for 2 heroes" not in section.said.text() and "for 3 heroes" in section.said.text()
    first = NAMED.heroes[0]
    assert window.portraits.load(first) is not None and first.id not in window.pictures.missing
    window.pictures.icon(first)
    assert first.id not in window.pictures.missing
    section.remove_button.click()
    window.pictures.icon(first)
    assert first.id in window.pictures.missing


def test_the_codes_of_one_hero_are_those_of_the_importer():
    from draftiqe7.ingest import adapters

    assert own_pictures.ALIASES == adapters.ALIASES


def test_backups_hold_no_pictures(start, pictures, tmp_path):
    window = start()
    assert own_pictures.add_folder(window._directory, pictures, NAMED).heroes == 3
    path = tmp_path / f"a{SUFFIX}"
    create_backup(window._connection, window._directory, path)
    assert b"PNG" not in path.read_bytes()


# ---------------------------------------------------------------- signed knowledge


@pytest.fixture
def owner():
    return Owner()


def builtin(tmp_path, day="2026-01-01"):
    old = entry("counter-old", checked_on=day,
                history=[{"day": day, "change": "added", "note": "First version."}])
    path = tmp_path / "builtin.json"
    path.write_text(json.dumps(file(old)), encoding="utf-8")
    return path


def signed(tmp_path, owner, number, *entries, channel="knowledge"):
    content = json.dumps(file(*(entries or (entry(),)))).encode()
    path = tmp_path / f"signed{number}-{channel}.json"
    path.write_bytes(owner.file(channel, number, content))
    return path


def test_a_signed_file_is_used_and_checked_again_each_time(tmp_path, owner):
    data = tmp_path / "data"
    assert signed_knowledge.in_use(data, keys=owner.keys) == (None, None)
    found = signed_knowledge.install(data, signed(tmp_path, owner, 5), keys=owner.keys)
    assert (found.number, found.entries) == (5, 1)
    again, problem = signed_knowledge.in_use(data, keys=owner.keys, builtin=builtin(tmp_path))
    assert again.path.read_bytes() and problem is None
    kept = data / "knowledge" / signed_knowledge.SIGNED
    kept.write_bytes(kept.read_bytes().replace(b'"number": 5', b'"number": 6'))
    found, problem = signed_knowledge.in_use(data, keys=owner.keys, builtin=builtin(tmp_path))
    assert found is None and "changed" in problem


def test_older_foreign_and_damaged_files_change_nothing(tmp_path, owner):
    data = tmp_path / "data"
    signed_knowledge.install(data, signed(tmp_path, owner, 5), keys=owner.keys)
    kept = (data / "knowledge" / signed_knowledge.SIGNED).read_bytes()
    for number in (4, 5):
        with pytest.raises(OlderFileError):
            signed_knowledge.install(data, signed(tmp_path, owner, number), keys=owner.keys)
    with pytest.raises(SignedFileError, match="something else"):
        signed_knowledge.install(data, signed(tmp_path, owner, 9, channel="rules"),
                                 keys=owner.keys)
    with pytest.raises(SignedFileError):
        signed_knowledge.install(data, signed(tmp_path, Owner(), 9), keys=owner.keys)
    with pytest.raises(KnowledgeError):
        signed_knowledge.install(data, signed(tmp_path, owner, 9, {"id": "broken"}),
                                 keys=owner.keys)
    assert (data / "knowledge" / signed_knowledge.SIGNED).read_bytes() == kept
    assert not list((data / "knowledge").glob("*.checking"))


def test_a_lost_file_cannot_be_replaced_by_an_older_one(tmp_path, owner):
    data = tmp_path / "data"
    newest = signed(tmp_path, owner, 5)
    signed_knowledge.install(data, newest, keys=owner.keys)
    (data / "knowledge" / signed_knowledge.SIGNED).unlink()
    with pytest.raises(OlderFileError):
        signed_knowledge.install(data, signed(tmp_path, owner, 4), keys=owner.keys)
    assert signed_knowledge.install(data, newest, keys=owner.keys).number == 5


def test_newer_entries_of_the_app_take_precedence(tmp_path, owner):
    data = tmp_path / "data"
    signed_knowledge.install(data, signed(tmp_path, owner, 5), keys=owner.keys)
    found, problem = signed_knowledge.in_use(
        data, keys=owner.keys, builtin=builtin(tmp_path, "2099-01-01"))
    assert found is None and "newer" in problem


def test_without_a_public_key_the_app_says_that_signing_is_not_set_up(start, tmp_path, owner):
    with pytest.raises(SignedFileError, match="not set up"):
        signed_knowledge.install(tmp_path, signed(tmp_path, owner, 1))
    window = start()
    section = window.care.signed
    assert "not set up" in section.state.text() and not section.open_button.isEnabled()


def test_an_opened_file_reaches_the_library(start, tmp_path, owner, monkeypatch):
    monkeypatch.setattr(signed_knowledge, "load_public_keys", lambda: owner.keys)
    monkeypatch.setattr(signed_knowledge, "ENTRIES_FILE", builtin(tmp_path))
    real = signed_knowledge.in_use
    monkeypatch.setattr(signed_knowledge, "in_use", lambda directory: real(
        directory, builtin=builtin(tmp_path)))
    window = start()
    path = signed(tmp_path, owner, 3, entry("counter-new"))
    chosen(monkeypatch, path)
    window.care.signed.refresh()
    window.care.signed.open_button.click()
    assert [item.id for item in window.book.items] == ["counter-new"]
    assert window.library_page.book is window.book
    assert "signed file" in window.care.signed.state.text()


# ---------------------------------------------------------------- about


def test_about_says_version_sources_privacy_and_gaps(start):
    window = start()
    window.show_updates()
    window.settings_page.show_section("About")
    QApplication.processEvents()
    text = {title: block.text.text() for title, block in window.care.about.blocks.items()}
    assert "0.10.0" in text["Version"] and "developed by Abmos" in text["Version"]
    assert "Version 0.9.0" in text["What changed"]
    assert "Test data: Made for tests." in text["Sources and credits"]
    assert "Smilegate" in text["Sources and credits"]
    assert all(host in text["Sources and credits"] for host in
               {entry.sources[0].url.split("/")[2].removeprefix("www.")
                for entry in window.book.entries})
    assert "never touches Epic Seven" in text["The game"]
    assert "no tracking" in text["Privacy"]
    assert "not yet by how good" in text["Known gaps"]
    assert about_section.NO_KEYS in text["Known gaps"]


def test_the_settings_stay_inside_the_smallest_window(start, tmp_path):
    window = start(size=(1000, 640))
    window.show_updates()
    window.care.backup.look_at(tmp_path / "missing")
    QTest.qWait(WAIT)
    area = window.settings_page.scroll
    assert area.widget().minimumSizeHint().width() <= area.viewport().width()
    assert window.minimumSizeHint().width() <= 1000
