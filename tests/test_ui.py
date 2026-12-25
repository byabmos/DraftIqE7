import pytest

from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import ProfileRepository
from hero_datasets import load_sample_catalog
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.roster_page import ELIGIBLE

HERO = "sample:1"


@pytest.fixture
def start(tmp_path):
    """Open the app on the same database each call, like restarting it."""
    opened = []

    def _start():
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, load_sample_catalog())
        opened.append((window, connection))
        return window

    yield _start
    for window, connection in opened:
        window.deleteLater()
        connection.close()


def choose(window, readiness):
    combo = window.roster_page.readiness[HERO]
    combo.setCurrentIndex(combo.findData(readiness.value) if readiness else 0)


def status(window):
    return window.roster_page.table.item(0, ELIGIBLE).text()


def test_first_start_has_one_profile_and_a_sample_data_warning(start):
    window = start()
    assert window.profiles.count() == 1
    assert not window.delete_button.isEnabled()
    assert not window.data_notice.isHidden()
    assert "sample" in window.data_notice.text()


def test_choices_survive_a_restart(start):
    window = start()
    choose(window, Readiness.READY)
    window.roster_page.speed[HERO].setValue(210)
    window.roster_page.show_hero(HERO)  # setting a hero aside is in its details
    window.roster_page.set_aside.setChecked(True)
    window.roster_page.include_built.setChecked(True)
    window._repo.set_playstyles(window.current_profile_id(), [Playstyle.CONTROL])
    window.close()

    window = start()
    page = window.roster_page
    assert page.readiness[HERO].currentData() == Readiness.READY.value
    assert page.speed[HERO].value() == 210
    page.show_hero(HERO)
    assert page.set_aside.isChecked()
    assert page.include_built.isChecked()
    assert Playstyle.CONTROL in window._repo.playstyles(window.current_profile_id())
    assert status(window) == "No: unavailable"


def test_switching_profiles_never_mixes_choices(start):
    window = start()
    first = window.current_profile_id()
    choose(window, Readiness.READY)
    window._repo.set_playstyles(window.current_profile_id(), [Playstyle.CONTROL])

    window.create_profile("Second")
    assert window.roster_page.readiness[HERO].currentData() is None
    assert not window._repo.playstyles(window.current_profile_id())
    choose(window, Readiness.PLANNED)

    window.profiles.setCurrentIndex(window.profiles.findData(first))
    assert window.roster_page.readiness[HERO].currentData() == Readiness.READY.value
    assert Playstyle.CONTROL in window._repo.playstyles(window.current_profile_id())


def test_last_used_profile_is_reopened(start):
    window = start()
    window.create_profile("Zed")
    window.close()
    assert start().profiles.currentText() == "Zed"


def test_eligibility_column_follows_the_rules(start):
    window = start()
    assert status(window) == "No: not owned"
    window.roster_page.show_hero(HERO)
    assert not window.roster_page.set_aside.isEnabled()
    choose(window, Readiness.BUILT)
    assert status(window).startswith("No: built")
    window.roster_page.include_built.setChecked(True)
    assert status(window) == "Yes"
    choose(window, None)
    assert status(window) == "No: not owned"


def test_search_and_owned_filter(start):
    window = start()
    table = window.roster_page.table
    window.roster_page.search.setText("hero b")
    assert [r for r in range(table.rowCount()) if not table.isRowHidden(r)] == [1]
    window.roster_page.search.clear()
    choose(window, Readiness.READY)
    window.roster_page.owned_only.setChecked(True)
    assert [r for r in range(table.rowCount()) if not table.isRowHidden(r)] == [0]


def test_rename_and_delete(start, tmp_path):
    window = start()
    window.create_profile("Second")
    window.rename_profile("Renamed")
    assert window.profiles.currentText() == "Renamed"
    window.delete_profile()
    assert window.profiles.count() == 1
    window.delete_profile()  # the last profile is kept
    assert window.profiles.count() == 1
    connection = open_database(tmp_path / "user.db")
    assert len(ProfileRepository(connection).list()) == 1
    connection.close()
