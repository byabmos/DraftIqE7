"""Small things on the draft screen that matter under a running clock."""

from dataclasses import replace

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from draftiqe7 import nicknames
from draftiqe7.backup import checking
from draftiqe7.db.database import open_database
from draftiqe7.draft.state import Side
from draftiqe7.models.hero import parse_catalog
from draftiqe7.ui.main_window import MainWindow
from hero_datasets import dataset, hero

MINE, THEIRS = Side.MINE, Side.THEIRS
CATALOG = parse_catalog(
    dataset(*(hero(n, name=f"Sample Hero {n:02}") for n in range(1, 31))), approved=frozenset())


@pytest.fixture
def start(tmp_path):
    opened = []

    def _start(catalog=CATALOG, size=(1260, 760)):
        connection = open_database(tmp_path / f"user{len(opened)}.db")
        window = MainWindow(connection, catalog, tmp_path)
        window.resize(*size)
        window.tabs.setCurrentWidget(window.draft_page)
        window.show()
        QApplication.processEvents()
        opened.append((window, connection))
        return window

    yield _start
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


@pytest.fixture
def page(start):
    return start().draft_page


def name(number):
    return f"sample:{number}"


def type_heroes(page, *numbers):
    for number in numbers:
        QTest.keyClicks(page.search, f"{number:02}")
        QTest.keyClick(page.search, Qt.Key.Key_Return)


def mouse(page, place, *kinds):
    """The events a real mouse makes on one tile of the list."""
    view = page.grid.viewport()
    at = page.grid.visualRect(page.model.index(place)).center()
    left = Qt.MouseButton.LeftButton
    for kind in kinds:
        held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else left
        QApplication.sendEvent(view, QMouseEvent(
            kind, at, view.mapToGlobal(at), left, held, Qt.KeyboardModifier.NoModifier))
        QApplication.processEvents()


def click(page, place):
    mouse(page, place, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease)


def double_click(page, place):
    click(page, place)
    mouse(page, place, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick,
          QEvent.Type.MouseButtonRelease)


def entered(page):
    return [action.hero for action in page.draft.actions]


# A double click is one choice


def test_a_double_click_enters_one_hero(page):
    double_click(page, 2)
    assert entered(page) == [name(3)]


def test_a_double_click_at_the_final_ban_does_not_ban_for_the_opponent(page):
    type_heroes(page, *range(1, 15))
    assert page.where.text() == "Your final ban"
    double_click(page, 1)
    assert len(entered(page)) == 15 and page.draft.actions[-1].side is MINE


def test_two_quick_clicks_on_two_heroes_enter_both(page):
    click(page, 2)
    click(page, 6)
    assert len(entered(page)) == 2


def test_a_click_on_the_same_place_counts_again_after_a_moment(page):
    click(page, 2)
    QTest.qWait(QApplication.doubleClickInterval() + 50)
    click(page, 2)
    assert len(entered(page)) == 2


# Nicknames, initials and "ml"

# Names and elements the initials and "ml" can be tried on. Real data only has such shapes.
_SHAPES = [("Sample Violet", "Sample Red"), ("Arbiter Sample", "Dark"),
           ("Blood Blade Karin", "Sample Blue"), ("Karin", "Sample Blue"),
           ("Sample of the Night", "Light"), ("Night Sample", "Sample Blue"),
           ("Gravel", "Sample Red")]
_PLAIN = parse_catalog(dataset(*(hero(n) for n in range(1, 8))), approved=frozenset())
NAMED = replace(_PLAIN, heroes=tuple(
    replace(one, name=shape[0], element=shape[1])
    for one, shape in zip(_PLAIN.heroes, _SHAPES, strict=True)))


def marked(page, text):
    page.search.clear()
    page.search.setText(text)
    index = page.grid.currentIndex()
    return page.model.items[index.row()].hero.name if index.isValid() else None


def test_initials_find_a_hero_with_and_without_the_small_words(start):
    page = start(NAMED).draft_page
    assert marked(page, "bbk") == "Blood Blade Karin"
    assert marked(page, "sotn") == marked(page, "sn") == "Sample of the Night"
    assert marked(page, "karin") == "Karin"  # a whole name stays first


def test_ml_asks_for_the_light_and_dark_versions(start):
    page = start(NAMED).draft_page
    assert marked(page, "ml sample") == "Sample of the Night"  # not Sample Violet
    assert [choice.hero.name for choice in page.model.items] == [
        "Sample of the Night", "Arbiter Sample"]
    assert marked(page, "ml night") == "Sample of the Night"


def test_one_or_two_letters_never_mark_a_hero_inside_a_word(start):
    page = start(NAMED).draft_page
    assert marked(page, "av") is None  # inside "Gravel" only
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert entered(page) == []
    assert marked(page, "rav") == "Gravel"  # three letters may


def test_an_own_nickname_is_kept_for_the_profile_and_found(start):
    window = start(NAMED)
    page = window.draft_page
    page.search.setText("arby")
    assert page.nickname_button.isVisible() and "arby" in page.nickname_button.text()
    dialog = page.nickname_dialog("arby")
    dialog.hero.setText("arbiter")
    dialog.add()
    page._read_preferences()
    assert marked(page, "arby") == "Arbiter Sample"
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert entered(page) == ["sample:2"]

    first = window.current_profile_id()
    window.create_profile("Second")
    page.search.setText("arby")
    assert page.model.items == []  # another profile, other nicknames
    window.profiles.setCurrentIndex(window.profiles.findData(first))
    assert nicknames.load(window.settings, first) == {"arby": "sample:2"}
    assert checking.profile_of_setting(f"nicknames:{first}") == ("nicknames:", first)


def test_a_nickname_needs_one_hero_and_can_be_removed(start):
    page = start(NAMED).draft_page
    dialog = page.nickname_dialog()
    dialog.nickname.setText("sam")
    dialog.hero.setText("sample")  # several fit
    dialog.add()
    assert dialog.list.count() == 0 and dialog.said.text()
    dialog.hero.setText("Gravel")
    dialog.add()
    dialog.list.setCurrentRow(0)
    dialog.remove()
    assert dialog.list.count() == 0 and nicknames.load(page._settings, page._profile_id) == {}


def test_damaged_nicknames_are_left_out(page):
    for stored in ("not json", "[1]", '{"a": 3, "  ": "x"}'):
        page._settings.set(f"nicknames:{page._profile_id}", stored)
        assert nicknames.load(page._settings, page._profile_id) == {}
