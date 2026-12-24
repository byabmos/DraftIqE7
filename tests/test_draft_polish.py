"""Small things on the draft screen that matter under a running clock."""

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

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
