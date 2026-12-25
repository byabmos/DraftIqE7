"""Heroes: the pictures in groups, the details, choosing several, the way to the import.
Invented heroes only."""

import os
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

import account_files as files
from draftiqe7 import nicknames
from draftiqe7.account.model import Account, AccountHero, Choices, GearPiece, Slot, Stat, Substat
from draftiqe7.account.preview import make_preview
from draftiqe7.db.builds import ImportRepository
from draftiqe7.db.database import open_database
from draftiqe7.models.hero import parse_catalog
from draftiqe7.portraits import PortraitStore
from draftiqe7.roster import Readiness
from draftiqe7.ui import heroes_page, heroes_state
from draftiqe7.ui.controls import Button
from draftiqe7.ui.heroes_page import NOT_OWNED, UNAVAILABLE
from draftiqe7.ui.main_window import MainWindow
from hero_datasets import dataset, hero

READY, BUILT, GEARING, PLANNED = Readiness
CATALOG = parse_catalog(dataset(*(hero(
    n, name=f"Sample Hero {n}", element=("Sample Red", "Sample Blue")[n % 2],
    hero_class=("Sample Guard", "Sample Caster")[n % 3 == 0])
    for n in range(1, 61))))


def sid(number):
    return f"sample:{number}"


@pytest.fixture
def start(tmp_path):
    opened = []

    def _start(size=(1366, 768), before=lambda window: None, show=True, catalog=CATALOG):
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, catalog, tmp_path)
        window.data_notice.hide()  # about sample data, which no player sees
        me = window.current_profile_id()
        for number, level in ((1, READY), (2, READY), (3, BUILT), (4, GEARING), (5, PLANNED),
                              (6, READY)):
            window._repo.set_readiness(me, sid(number), level)
        window._repo.set_unavailable(me, sid(6), True)
        for number, speed in ((1, 210), (2, 250), (3, 180)):
            window._repo.set_speed(me, sid(number), speed)
        before(window)
        window._show_selected()
        window.resize(*size)
        window.show()
        if show:
            window.show_page(window.heroes_page)
        QApplication.processEvents()
        opened.append((window, connection))
        return window

    yield _start
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


def groups(page):
    return {key: [int(item.hero.id.split(":")[1]) for item in group.cards.items]
            for key, group in page.wall.groups.items() if group.cards.items}


def roster(window):
    return window._repo.roster(window.current_profile_id())


def everything(window):
    return "\n".join(window._connection.iterdump())


def worn(*enhance, place=1, wearer=1):
    return tuple(GearPiece(place + number, slot, "speed", "epic", 85, level, Stat.ATTACK, 100,
                           (Substat(Stat.SPEED, 12),), None, wearer)
                 for number, (slot, level) in enumerate(zip(Slot, enhance)))


def take(window, account):
    """An import as the player would take it."""
    imports, me = ImportRepository(window._connection), window.current_profile_id()
    preview = make_preview(account, window.catalog, window._repo.roster(me), {})
    imports.apply(me, preview, Choices(add=frozenset(line.hero_id for line in preview.new)))
    return imports


TWICE = Account("fribbels", (
    AccountHero(1, "Sample Hero 7", 6, 222, "Sample Ring", 30, "12", None),
    AccountHero(2, "Sample Hero 7", 6, 222), AccountHero(3, "Sample Hero 8", 6, 140)),
    worn(15, 15, 15, 15, 12, 12) + worn(9, 9, place=20, wearer=2))


def settled(page):
    page._pool.waitForDone()
    QApplication.processEvents()


# The groups


def test_heroes_stand_in_groups_and_those_not_owned_only_when_asked_for(start):
    page = start().heroes_page
    assert groups(page) == {"ready": [1, 2], "built": [3], "in_progress": [4], "planned": [5],
                            UNAVAILABLE: [6]}
    assert page.wall.groups["ready"].head.fold.accessibleName() == "Ready: 2. Open"
    items = {item.hero.id: item for group in page.wall.groups.values()
             for item in group.cards.items}
    assert items[sid(1)].below == "Speed 210" and items[sid(5)].below == "No gear"
    assert items[sid(4)].below == ""  # nothing is known, so nothing is said
    assert items[sid(6)].said.startswith("Sample Hero 6. Ready. Unavailable")
    page.add_button.click()
    assert groups(page)[NOT_OWNED] == list(range(7, 61))
    page.add_button.click()
    assert NOT_OWNED not in groups(page)


def test_looking_at_everything_stores_nothing(start):
    window = start(before=lambda one: take(one, TWICE))
    page, before = window.heroes_page, everything(window)
    for number in (1, 3, 6, 7, 8):
        page.open_hero(sid(number))
        for title in page.details.pages:
            page.details.show_page(title)
        page.details.all_gear.setChecked(True)
        QApplication.processEvents()
    page.close_details()
    page.add_button.click()
    page.several_button.click()
    page.wall.tick_all(NOT_OWNED)
    page.several_button.click()
    page.search.setText("red")
    page.search.clear()
    window.show_page(window.roster_page)
    window.show_page(window.import_page)
    window.show_page(page)
    assert everything(window) == before


def test_a_group_is_folded_and_stays_so(start):
    window = start()
    page = window.heroes_page
    page.wall.groups["built"].head.fold.click()
    assert not page.wall.groups["built"].cards.isVisible()
    assert sid(3) not in page.wall.shown()
    page.show_profile(window.current_profile_id())
    assert page.wall.folded_keys() == ["built"]
    page.order_box.setCurrentIndex(1)  # other choices keep it
    window.roster_page.owned_only.setChecked(True)
    window.create_profile("Second")
    assert page.wall.folded_keys() == []
    window.profiles.setCurrentIndex(0)
    assert page.wall.folded_keys() == ["built"]


def test_also_suggest_built_heroes_stands_at_that_group(start):
    window = start()
    page = window.heroes_page
    assert page.include_built.text() == "Also suggest Built heroes"
    assert page.include_built.parentWidget() is page.wall.groups["built"].head
    page.include_built.click()
    assert window._repo.get(window.current_profile_id()).include_built
    assert window.draft_page._include_built
    window.show_page(window.roster_page)
    assert window.roster_page.include_built.isChecked()


# Search and filters


def test_one_search_understands_names_elements_classes_and_no_gear(start):
    page = start().heroes_page
    for typed, wanted in (("hero 3", [3]), ("blue", [1, 3, 5]), ("red guard", [2, 4]),
                          ("no gear", [5]), ("blue no gear", [5]), ("red no gear", [])):
        page.search.setText(typed)
        assert sorted(sum(groups(page).values(), [])) == wanted, typed
    assert page._views.currentWidget() is page.empty
    page.search.setText("hero 33")
    assert groups(page) == {} and page.more_button.isVisible()
    page.more_button.click()  # one tap to those not owned
    assert groups(page) == {NOT_OWNED: [33]}
    page.clear_button.click()
    assert page.search.text() == "" and len(groups(page)[NOT_OWNED]) == 54


def test_speed_sorts_and_leaves_out_and_is_the_same_in_the_list(start):
    window = start()
    page, table = window.heroes_page, window.roster_page
    page.order_box.setCurrentIndex(page.order_box.findData("fastest"))
    assert groups(page)["ready"] == [2, 1]
    page.speed_from.setValue(200)
    assert groups(page) == {"ready": [2, 1]}
    page.search.setText("hero 1")
    page.list_button.click()
    assert window.shown_page() is table and table.search.text() == "hero 1"
    assert (table.order_box.currentData(), table.speed_from.value()) == ("fastest", 200)
    table.rarity_filter.setCurrentIndex(1)  # only in the list: it hides nothing elsewhere
    table.speed_from.setValue(0)
    table.search.clear()
    table.pictures_button.click()
    assert window.shown_page() is page and page.speed_from.value() == 0
    assert groups(page)["ready"] == [2, 1] and groups(page)["planned"] == [5]


def test_unknown_element_stays_chosen(start):
    catalog = parse_catalog(dataset(*(hero(n) for n in range(1, 9))))
    window = start(catalog=catalog)
    page = window.heroes_page
    page.element_filter.setCurrentIndex(page.element_filter.count() - 1)
    window._show_selected()
    assert page.element_filter.currentText() == "Unknown element"
    assert window.roster_page.element_filter.currentText() == "Unknown element"


# One hero


@pytest.mark.parametrize("size, place", [
    ((1920, 1080), "beside"), ((1366, 768), "beside"), ((1000, 640), "beside"),
    ((1080, 1880), "below"), ((640, 1040), "over")])
def test_a_tap_opens_the_details_where_there_is_room(start, size, place):
    window = start(size)
    page = window.heroes_page
    cards = page.wall.groups["ready"].cards
    middle = cards.visualRect(cards.model().index(1, 0)).center()
    QTest.mouseClick(cards.viewport(), Qt.MouseButton.LeftButton, pos=middle)
    QApplication.processEvents()
    details = page.details
    assert details.isVisible() and details.name.text() == "Sample Hero 2"
    assert page.main.isVisible() is (place != "over")
    if place != "over":
        assert (details.x() >= page.main.geometry().right()) is (place == "beside")
        assert (details.y() >= page.main.geometry().bottom()) is (place == "below")
    assert page.rect().contains(details.geometry())
    assert window.width() == size[0]
    QTest.keyClick(details, Qt.Key.Key_Escape)
    assert not details.isVisible() and page.main.isVisible()
    assert cards.hasFocus() and cards.currentIndex().row() == 1  # back where it was


def test_readiness_speed_and_setting_aside_are_one_tap_and_reach_every_page(start):
    window = start()
    page, details = window.heroes_page, window.heroes_page.details
    page.open_hero(sid(4))
    assert details.steps[GEARING].isChecked()
    details.steps[READY].click()
    assert roster(window)[sid(4)].readiness is READY and groups(page)["ready"] == [1, 2, 4]
    assert window.draft_page._roster[sid(4)].readiness is READY
    assert sid(4) in ImportRepository(window._connection).by_hand(
        window.current_profile_id(), roster(window))  # no import changes it by itself
    details.steps[READY].click()  # again: nothing happens, and it stays chosen
    assert details.steps[READY].isChecked()
    details.speed.setValue(199)
    details.aside.click()
    entry = roster(window)[sid(4)]
    assert entry.speed == 199 and entry.unavailable
    assert groups(page)[UNAVAILABLE] == [4, 6]
    window.show_page(window.roster_page)
    assert window.roster_page.speed[sid(4)].value() == 199
    window.roster_page.speed[sid(4)].setValue(205)  # and the other way round
    window.show_page(page)
    assert details.speed.value() == 205


def test_taking_a_hero_out_asks_first_and_a_tap_adds_one(start, monkeypatch):
    window = start()
    page, details = window.heroes_page, window.heroes_page.details
    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    asked = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a: asked.append(a[2]) or answers.pop(0))
    page.open_hero(sid(1))
    details.not_owned.click()
    assert sid(1) in roster(window)
    details.not_owned.click()
    assert sid(1) not in roster(window) and "its speed" in asked[0]
    assert not details.mine.isVisible() and "add it" in details.gear_words.text()
    details.steps[BUILT].click()
    assert roster(window)[sid(1)].readiness is BUILT


def test_what_the_import_says_is_shown_for_each_copy(start):
    window = start(before=lambda one: take(one, TWICE))
    page, details = window.heroes_page, window.heroes_page.details
    imports, me = ImportRepository(window._connection), window.current_profile_id()
    stored = imports.latest(me)
    copies = imports.hero_gear(me, sid(7))
    assert tuple(pieces for _, pieces in copies) == stored.worn_by(sid(7))
    assert [(one.name, one.artifact, one.speed) for one, _ in copies] == [
        ("Sample Hero 7", "Sample Ring", 222), ("Sample Hero 7", None, 222)]
    assert imports.hero_gear(me, sid(1)) == () == imports.hero_gear(me + 1, sid(7))
    page.open_hero(sid(7))
    assert details.gear_words.text() == "Gear: 6 pieces, 4 at +15."
    assert not details.use_gear.isVisible() and details.speed.value() == 222
    assert details.pieces[Slot.WEAPON].accessibleName().startswith("Weapon +15")
    assert "Artifact: Sample Ring, level 30" in details.file_words.text()
    details.all_gear.click()
    QApplication.processEvents()
    assert "Attack 100" in details.all_text() and "Speed 12" in details.all_text()
    assert details.copy_button.text() == "Copy 1 of 2"
    details.copy_button.click()
    assert details.pieces[Slot.BOOTS].accessibleName() == "Boots: none"
    details.steps[PLANNED].click()
    assert "It suggests Ready" in details.gear_words.text()
    details.speed.setValue(100)
    assert details.speed_words.text() == "The import says 222"
    details.use_gear.click()
    assert roster(window)[sid(7)].readiness is READY
    page.open_hero(sid(1))  # not in the file: no empty tiles
    assert not details.gear.isVisible()


def test_nicknames_are_edited_in_the_details_and_found_everywhere(start):
    window = start()
    page, details = window.heroes_page, window.heroes_page.details
    page.open_hero(sid(2))
    details.nickname.setText("  the   Wall ")
    QTest.keyClick(details.nickname, Qt.Key.Key_Return)
    me = window.current_profile_id()
    assert nicknames.load(window.settings, me) == {"the Wall": sid(2)}
    assert window.draft_page._nicknames == {"the wall": sid(2)}
    assert details.nickname.text() == "" and "now finds" in details.name_said.text()
    page.search.setText("wall")  # the beginning is "the"
    assert groups(page) == {}
    page.search.setText("the w")
    assert groups(page) == {"ready": [2]}
    page.search.clear()
    page.open_hero(sid(3))
    details.nickname.setText("THE WALL")
    details.add_nickname.click()  # it is not taken away from another hero unseen
    assert "already finds Sample Hero 2" in details.name_said.text()
    page.open_hero(sid(2))
    details.name_chips[0].click()
    assert nicknames.load(window.settings, me) == {} and not details.name_chips


def test_the_picture_of_a_bug_report_leaves_nicknames_out(start):
    window = start((1080, 1880), before=lambda one: nicknames.save(
        one.settings, one.current_profile_id(), {"secret": sid(2)}))
    page = window.heroes_page
    page.open_hero(sid(2))
    QApplication.processEvents()
    names = page.details.names
    assert page.private() == [names]
    middle = names.mapTo(window, names.rect().center())
    assert window.screenshot().toImage().pixelColor(middle).name() == "#808080"
    page.close_details()
    assert page.private() == []


def test_how_it_is_played_says_only_what_the_statistics_have(tmp_path):
    from coach_world import matches

    from draftiqe7.stats.book import TOP, Scope

    book = matches(tmp_path)
    book = book[0] if isinstance(book, tuple) else book
    words, origin = heroes_page.played_words(book, None, sid(1))
    share = book.hero(sid(1), Scope(TOP)).pick.value
    assert words[0].startswith(f"Top players: picked in {heroes_page.percent(share)} of")
    assert origin.startswith("Top players: until ")
    assert heroes_page.played_words(book, "gold", sid(1))[0] == words  # and it says whose
    assert heroes_page.played_words(book, None, sid(999)) == ((), "")
    assert heroes_page.played_words(None, "gold", sid(1)) == ((), "")


def test_details_lead_to_the_library(start):
    window = start()
    window.heroes_page.open_hero(sid(2))
    window.heroes_page.details.meta_button.click()
    assert window.shown_page() is window.library_page
    assert window.library_page.hero_id == sid(2)


# Many at once


def work(page):
    while page._jobs:
        QApplication.processEvents()


def test_several_are_changed_together_and_only_those_ticked(start, monkeypatch):
    window = start()
    page = window.heroes_page
    said, told = [], []
    page.kept.connect(said.append)
    page.changed.connect(lambda: told.append(1))
    page.add_button.click()
    page.several_button.click()
    assert page.bar.isVisible() and not page.bar.levels[READY].isEnabled()
    page.wall.press(sid(3))
    page.wall.groups[NOT_OWNED].head.all.click()
    assert page.bar.title.text() == "55 chosen. How ready are they?"
    page.wall.press(sid(60))  # a tap takes the tick away again
    page.bar.levels[READY].click()
    work(page)
    now = roster(window)
    assert sid(60) not in now and len(now) == 59 and len(told) == 1
    assert all(now[sid(n)].readiness is READY for n in (3, *range(7, 60)))
    assert now[sid(4)].readiness is GEARING and now[sid(3)].speed == 180
    assert said == ["54 heroes set to Ready"] and not page.wall.ticked

    page.wall.press(sid(3))
    page.wall.press(sid(4))
    texts = [action.text() for action in page.more_menu().actions()]
    assert texts == ["I can't use them right now", "I can use them again", "I don't own them"]
    page.set_aside_chosen(True)
    work(page)
    assert roster(window)[sid(3)].unavailable and roster(window)[sid(3)].readiness is READY
    page.wall.press(sid(3))
    answers = [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answers.pop(0))
    page.remove_chosen()
    work(page)
    assert sid(3) in roster(window)
    page.remove_chosen()
    work(page)
    assert sid(3) not in roster(window) and sid(4) in roster(window)
    page.bar.done.click()
    assert not page.wall.picking and not page.bar.isVisible()


def test_a_tick_out_of_view_is_not_changed_unseen(start):
    window = start()
    page = window.heroes_page
    page.several_button.click()
    page.wall.press(sid(1))
    page.wall.press(sid(3))
    page.search.setText("hero 1")
    assert page.wall.ticked == {sid(1)} and page.bar.title.text().startswith("1 chosen")


def test_a_failure_while_changing_many_is_said_and_the_page_is_true(start, monkeypatch):
    window = start()
    page, me = window.heroes_page, window.current_profile_id()
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: warned.append(a[2]))
    real, done = window._repo.set_readiness, []

    def fails_third(profile, hero_id, level):
        if len(done) == 2:
            import sqlite3
            raise sqlite3.OperationalError("disk is full")
        done.append(hero_id)
        real(profile, hero_id, level)

    monkeypatch.setattr(window._repo, "set_readiness", fails_third)
    page.several_button.click()
    for number in range(1, 6):
        page.wall.press(sid(number))
    page.bar.levels[PLANNED].click()
    work(page)
    assert len(warned) == 1 and "not saved" in warned[0]
    stored = window._repo.roster(me)
    assert sorted(groups(page)["planned"]) == sorted(
        int(key.split(":")[1]) for key, entry in stored.items() if entry.readiness is PLANNED)
    assert page.wall.isEnabled()


# The import


def test_gold_only_while_there_is_something_to_update(start, tmp_path):
    folder = tmp_path / "saves"
    folder.mkdir()
    save_file = files.write(folder, files.account())
    os.utime(save_file, (1_700_000_000, 1_700_000_000))
    window = start()
    page, imports = window.heroes_page, window.import_page

    def gold():
        return [button.text() for button in window.findChildren(Button, "primary")
                if button.isVisible()]

    assert gold() == ["Start draft"] and not page.gold
    page.update_button.click()
    assert window.shown_page() is imports and not imports.checking  # the player chooses
    imports.open(save_file)
    imports._pool.waitForDone()
    QApplication.processEvents()
    assert imports.checking
    imports.import_button.click()
    imports.done_button.click()
    assert window.shown_page() is page
    settled(page)
    assert not page.gold
    os.utime(save_file, (1_800_000_000, 1_800_000_000))  # saved again
    window.show_page(window.home)
    window.show_page(page)
    settled(page)
    assert page.gold and gold() == ["Update from Fribbels"]
    before = everything(window)
    page.update_button.click()
    imports._pool.waitForDone()
    QApplication.processEvents()
    assert imports.checking and everything(window) == before  # it asks before it stores
    imports.cancel()
    imports.back_button.click()
    assert window.shown_page() is page
    window.create_profile("Second")  # its file is another one
    settled(page)
    assert page._newer is None and page.gold  # gold since nobody is there yet
    window.profiles.setCurrentIndex(0)
    save_file.unlink()
    window._show_selected()
    settled(page)
    assert not page.gold


@pytest.mark.parametrize("stored", [None, "x", ["x"], ["x", "y"], [5, 5], ["", 1.0], {}])
def test_a_damaged_note_about_the_file_is_no_file(stored):
    assert heroes_state.newer(heroes_state.file_of({"file": stored})) is None


def test_only_the_one_file_is_looked_at(tmp_path, monkeypatch):
    looked = []
    monkeypatch.setattr(Path, "stat", lambda self, **_: looked.append(self) or os.stat(tmp_path))
    heroes_state.newer((tmp_path / "autosave.json", 0.0))
    assert set(looked) == {tmp_path / "autosave.json"}


# Keyboard, speed, new data


def test_arrows_go_through_all_groups_and_letters_to_the_search(start):
    window = start()
    page, wall = window.heroes_page, window.heroes_page.wall
    ready, built = wall.groups["ready"].cards, wall.groups["built"].cards
    QTest.keyClick(page.search, Qt.Key.Key_Return)  # the first one found
    assert page.details.known.hero.id == sid(1)
    page.close_details()
    assert ready.hasFocus() and ready.currentIndex().row() == 0
    QTest.keyClick(ready, Qt.Key.Key_Right)
    QTest.keyClick(ready, Qt.Key.Key_Right)
    assert built.hasFocus() and built.currentIndex().row() == 0
    QTest.keyClick(built, Qt.Key.Key_Up)
    assert ready.hasFocus() and ready.currentIndex().row() == 0
    QTest.keyClick(ready, Qt.Key.Key_Down)
    QTest.keyClick(built, Qt.Key.Key_Return)
    assert page.details.known.hero.id == sid(3)
    page.close_details()
    QTest.keyClick(built, "b")
    assert page.search.hasFocus() and page.search.text() == "b"


def test_only_pictures_in_view_are_read(start, monkeypatch):
    read = []

    def load(_store, one):
        read.append(one.id)
        image = QImage(300, 500, QImage.Format.Format_ARGB32)
        image.fill(QColor("#805050"))
        return image

    monkeypatch.setattr(PortraitStore, "load", load)
    window = start((1000, 640))
    page = window.heroes_page
    page.add_button.click()
    page.wall.verticalScrollBar().setValue(0)
    read.clear()
    page.wall.grab()
    for _ in range(100):  # until they are read, and the others would have been too
        QTest.qWait(20)
        # What was read reaches the wall a moment after the reading is over.
        if (read and not page.wall.figures._working
                and page.wall.figures.get(CATALOG.heroes[0]) is not None):
            break
    assert 0 < len(set(read)) < 30 and sid(60) not in read
    assert page.wall.figures.get(CATALOG.heroes[0]) is not None


def test_new_hero_data_keeps_what_is_open(start):
    window = start()
    old = window.heroes_page
    old.search.setText("hero")
    old.open_hero(sid(2))
    old.details.show_page("Build")
    window.use_catalog(CATALOG)
    page = window.heroes_page
    assert page is not old and window.shown_page() is page
    assert page.search.text() == "hero" and page.details.known.hero.id == sid(2)
    assert page.details.page == "Build" and page.details.isVisible()


def test_without_hero_data_the_page_says_so(start):
    from draftiqe7.models.hero import NO_DATA

    page = start(catalog=NO_DATA).heroes_page
    assert page._views.currentWidget() is page.empty and "not installed" in page.empty.hint
    assert not page.gold


@pytest.mark.parametrize("size", [(1080, 1880), (640, 1040), (1000, 640)])
def test_nothing_is_wider_than_the_window(start, size):
    window = start(size, before=lambda one: take(one, TWICE))
    page = window.heroes_page
    for _ in range(2):
        page.open_hero(sid(7))
        page.details.show_page("Skills")
        page.details.all_gear.setChecked(True)
        QApplication.processEvents()
        details = page.details
        assert details._inside.width() <= details.area.viewport().width()
        for part in (*details.steps.values(), *details.pieces.values(), details.speed,
                     details.add_nickname):
            right = part.mapTo(details, part.rect().topRight()).x()
            assert right <= details.width(), part
        page.close_details()
    for button in page._actions.findChildren(Button) + page._filters.findChildren(Button):
        if button.isVisible():
            assert button.mapTo(page, button.rect().topRight()).x() <= page.width()
    assert window.width() == size[0]
