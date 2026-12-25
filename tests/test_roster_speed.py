"""Sorting and filtering the roster by speed. Invented heroes only."""

import pytest
from PySide6.QtTest import QTest

import account_files as files
from draftiqe7.account.model import Choices
from draftiqe7.account.preview import make_preview
from draftiqe7.account.reading import read_account
from draftiqe7.db.builds import ImportRepository
from draftiqe7.db.database import open_database
from draftiqe7.models.hero import parse_catalog
from draftiqe7.roster import Readiness
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.roster_page import SPEED
from hero_datasets import dataset, hero

CATALOG = parse_catalog(dataset(*[hero(number) for number in range(1, 5)]), approved=frozenset())


@pytest.fixture
def start(tmp_path):
    opened = []

    def _start():
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, CATALOG)
        window.resize(1366, 768)
        opened.append((window, connection))
        return window

    yield _start
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


def shown(page):
    """The hero numbers in view, from the top."""
    return [page._catalog.heroes[row].id for row in page._in_order()
            if not page.table.isRowHidden(row)]


def roster(window, speeds):
    page = window.roster_page
    for hero_id, speed in speeds.items():
        window._repo.set_readiness(window.current_profile_id(), hero_id, Readiness.READY)
        window._repo.set_speed(window.current_profile_id(), hero_id, speed)
    page.show_profile(window.current_profile_id())


IDS = [hero.id for hero in CATALOG.heroes]


def test_the_heading_orders_by_speed_and_back(start):
    window = start()
    a, b, c = IDS[0], IDS[1], IDS[2]
    roster(window, {a: 150, b: 250, c: 200})
    page = window.roster_page
    header = page.table.horizontalHeader()
    header.sectionClicked.emit(SPEED)
    assert shown(page)[:3] == [b, c, a] and header.isSortIndicatorShown()
    header.sectionClicked.emit(SPEED)
    assert shown(page)[:3] == [a, c, b]
    header.sectionClicked.emit(SPEED)
    assert shown(page) == IDS and not header.isSortIndicatorShown()


def test_the_order_is_remembered_and_typing_a_speed_moves_no_row(start):
    window = start()
    a, b = IDS[0], IDS[1]
    roster(window, {a: 150, b: 250})
    page = window.roster_page
    page.order_box.setCurrentIndex(1)
    assert shown(page)[:2] == [b, a]
    page.speed[a].setValue(300)
    assert shown(page)[:2] == [b, a]
    window.close()
    assert shown(start().roster_page)[:2] == [a, b]


def test_a_range_of_speeds_leaves_out_the_heroes_without_one(start):
    window = start()
    a, b, c = IDS[0], IDS[1], IDS[2]
    roster(window, {a: 150, b: 250, c: None})
    page = window.roster_page
    page.speed_from.setValue(160)
    assert shown(page) == [b]
    page.speed_from.setValue(0)
    page.speed_to.setValue(160)
    assert shown(page) == [a]
    assert not page.clear_button.isHidden()
    page.clear_filters()
    assert shown(page) == IDS


def test_heroes_without_gear_are_kept_apart(start, tmp_path):
    window = start()
    data = files.account()
    bare_hero = files.hero("h4", "Sample Hero 3")
    data["heroes"].append(bare_hero)
    path = files.write(tmp_path, data)
    _, account = read_account(path)
    preview = make_preview(account, CATALOG, {})
    imports = ImportRepository(window._connection)
    imports.apply(window.current_profile_id(), preview,
                  Choices(add=frozenset(line.hero_id for line in preview.lines)))
    page = window.roster_page
    page.show_profile(window.current_profile_id())
    bare = [line.hero_id for line in preview.lines if not line.proposal.geared]
    assert bare, "the sample file must hold a hero without gear"
    window._repo.set_speed(window.current_profile_id(), bare[0], None)
    page.show_profile(window.current_profile_id())
    page.no_gear.setChecked(True)
    assert set(shown(page)) == set(bare)
    page.no_gear.setChecked(False)
    page.order_box.setCurrentIndex(2)  # slowest first: still after those with a speed
    order = shown(page)
    owned = window._repo.roster(window.current_profile_id())
    with_speed = [h for h in order if h in owned and owned[h].speed is not None]
    assert order[:len(with_speed)] == with_speed
    assert order[len(with_speed)] == bare[0]
    QTest.qWait(1)
