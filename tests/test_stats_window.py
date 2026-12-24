"""The statistics inside the window: kept per profile, renewed without a restart."""

import json

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from draftiqe7.db.database import open_database
from draftiqe7.models.hero import parse_catalog
from draftiqe7.ui.main_window import MainWindow
from hero_datasets import dataset, hero

CATALOG = parse_catalog(dataset(*(hero(n) for n in range(1, 6))), approved=frozenset())


@pytest.fixture
def window(tmp_path):
    connection = open_database(tmp_path / "user.db")
    window = MainWindow(connection, CATALOG, tmp_path)
    window.show()
    yield window
    window.close()
    window.deleteLater()
    connection.close()


def choose(box, value):
    box.setCurrentIndex(box.findData(value))


def test_league_and_filters_belong_to_the_profile(window):
    page = window.stats_page
    first = window.current_profile_id()
    choose(page.mine, "gold")
    choose(page.league, "legend")
    window.create_profile("Second")
    assert page.mine.currentData() is None and page.league.currentData() is None
    window.profiles.setCurrentIndex(window.profiles.findData(first))
    assert page.mine.currentData() == "gold" and page.league.currentData() == "legend"


def test_damaged_choices_start_unfiltered(window):
    profile = window.current_profile_id()
    window.settings.set(f"stats_filters:{profile}", "{")
    window.settings.set(f"stats_filters:{profile + 1}", json.dumps(["no"]))
    window._show_selected()
    assert window.stats_page.league.currentData() is None
    window.stats_page.show_profile(profile + 1, window.stats_page.load(profile + 1))


def test_new_hero_data_keeps_what_is_open(window):
    page = window.stats_page
    page.search.setText("sample")
    page.show_hero("sample:2")
    window.use_catalog(CATALOG)
    assert window.stats_page is not page
    assert window.stats_page.search.text() == "sample"
    assert window.stats_page._hero_id == "sample:2"


def test_new_figures_are_read_when_they_arrive(window, monkeypatch):
    read = []
    monkeypatch.setattr(window.stats_page, "refresh", lambda: read.append(True))
    window._use(window.stats_channel)
    assert read == [True]


def test_asking_for_updates_leads_to_them(window):
    window.tabs.setCurrentWidget(window.stats_page)
    QTest.mouseClick(window.stats_page.update_button, Qt.MouseButton.LeftButton)
    assert window.tabs.currentWidget() is window.settings_page


def test_the_window_stays_small_enough(window):
    for _ in range(2):  # dragging a border gives many sizes, and the pages fold on the way
        window.resize(1000, 640)
        QApplication.processEvents()
    for page in range(window.tabs.count()):
        window.tabs.setCurrentIndex(page)
        QApplication.processEvents()
        assert (window.width(), window.height()) == (1000, 640), window.tabs.tabText(page)
