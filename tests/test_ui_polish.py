import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QMessageBox, QStyleFactory

from draftiqe7.__main__ import main
from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import AppSettings
from draftiqe7.models.hero import load_sample_catalog
from draftiqe7.roster import Playstyle
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.playstyle_page import PLAYSTYLE_DESCRIPTIONS
from draftiqe7.ui.theme import COLOURS, apply_theme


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


def lightness(name):
    return QColor(COLOURS[name]).lightness()


@pytest.fixture
def light_app():
    """Start from a light application, as a light Windows setting would give."""
    app = QApplication.instance()
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setStyleSheet("")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("white"))
    app.setPalette(palette)
    return app


def test_the_window_is_dark_with_gold_and_purple(light_app, start):
    start()
    palette = light_app.palette()
    assert palette.window().color().name() == COLOURS["window"]
    assert palette.highlight().color().name() == COLOURS["accent"]
    assert COLOURS["secondary"] in light_app.styleSheet()


def test_every_background_is_dark_and_text_is_readable():
    for name in ("window", "surface", "alternate", "hover", "notice"):
        assert lightness(name) < 60, name
    for name in ("text", "muted", "notice_text", "accent"):
        assert lightness(name) - lightness("surface") > 80, name


def test_there_is_no_theme_choice(start):
    window = start()
    assert not hasattr(window, "theme")
    assert [box for box in window.findChildren(QComboBox) if box.accessibleName() == "Theme"] == []
    texts = {label.text() for label in window.findChildren(QLabel)}
    assert "Theme" not in texts


def test_a_light_choice_saved_earlier_is_ignored_and_left_in_place(light_app, tmp_path, start):
    connection = open_database(tmp_path / "user.db")
    AppSettings(connection).set("theme", "light")
    connection.close()
    window = start()
    assert light_app.palette().window().color().name() == COLOURS["window"]
    window.close()
    connection = open_database(tmp_path / "user.db")
    assert AppSettings(connection).get("theme") == "light"  # saved data is not rewritten
    connection.close()


def test_boxes_shown_before_the_window_are_dark_too(light_app, tmp_path, monkeypatch):
    monkeypatch.setenv("DRAFTIQE7_DATA_DIR", str(tmp_path))
    (tmp_path / "user.db").write_bytes(b"not a database" * 100)
    seen = []
    monkeypatch.setattr(
        QMessageBox, "critical",
        lambda *args: seen.append(light_app.palette().window().color().name()),
    )
    assert main(run_event_loop=False) == 1
    assert seen == [COLOURS["window"]]


def test_applying_the_theme_again_changes_nothing(light_app):
    apply_theme(light_app)
    first = light_app.styleSheet()
    apply_theme(light_app)
    assert light_app.styleSheet() == first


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
