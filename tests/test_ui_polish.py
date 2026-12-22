import pytest
from PySide6.QtWidgets import QApplication

from abmos_rta_coach.db.database import open_database
from abmos_rta_coach.models.hero import load_sample_catalog
from abmos_rta_coach.roster import Playstyle
from abmos_rta_coach.ui.main_window import MainWindow
from abmos_rta_coach.ui.playstyle_page import PLAYSTYLE_DESCRIPTIONS
from abmos_rta_coach.ui.theme import COLOURS, DARK, LIGHT, apply_theme


@pytest.fixture
def start(tmp_path):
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


def window_colour():
    return QApplication.instance().palette().window().color().name()


def test_light_is_the_default(start):
    assert start().theme.currentData() == LIGHT
    assert window_colour() == COLOURS[LIGHT]["window"]


def test_theme_switches_and_is_remembered(start):
    window = start()
    window.theme.setCurrentIndex(window.theme.findData(DARK))
    assert window_colour() == COLOURS[DARK]["window"]
    window.close()
    apply_theme(QApplication.instance(), LIGHT)

    assert start().theme.currentData() == DARK
    assert window_colour() == COLOURS[DARK]["window"]


def test_unknown_theme_falls_back_to_light():
    assert apply_theme(QApplication.instance(), "purple") == LIGHT


def test_every_playstyle_has_an_explanation(start):
    page = start().playstyle_page
    assert set(PLAYSTYLE_DESCRIPTIONS) == set(Playstyle)
    for style, box in page.boxes.items():
        assert PLAYSTYLE_DESCRIPTIONS[style] in box.parentWidget().toolTip()


def test_explanation_stays_visible_only_while_selected(start):
    window = start()
    page = window.playstyle_page
    assert all(label.isHidden() for label in page.descriptions.values())
    page.boxes[Playstyle.CONTROL].setChecked(True)
    assert not page.descriptions[Playstyle.CONTROL].isHidden()

    window.create_profile("Second")
    assert page.descriptions[Playstyle.CONTROL].isHidden()
    window.profiles.setCurrentIndex(window.profiles.findText("My profile"))
    assert not page.descriptions[Playstyle.CONTROL].isHidden()

    page.boxes[Playstyle.CONTROL].setChecked(False)
    assert page.descriptions[Playstyle.CONTROL].isHidden()
