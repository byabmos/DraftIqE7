"""The roster screen with hero data: filters, portraits, credit and new heroes."""

import shutil
import socket
import time
from datetime import date

import pytest
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.diagnostics import Report
from draftiqe7.models.hero import load_hero_database, parse_catalog
from draftiqe7.portraits import PortraitStore
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.ui.hero_panel import enhancements, trimmed
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.roster_page import NAME, _age
from hero_datasets import SAMPLE_FILE, add_image, dataset, hero, install


def png(colour, kind="PNG"):
    image = QImage(8, 8, QImage.Format.Format_RGB32)
    image.fill(QColor(colour))
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, kind)
    return bytes(data)


@pytest.fixture
def start(tmp_path):
    """Open the app as it starts, except that invented heroes are allowed."""
    if not (tmp_path / "hero_data").exists():
        (tmp_path / "hero_data").mkdir()
        shutil.copy(SAMPLE_FILE, tmp_path / "hero_data" / "heroes.json")
    opened = []

    def _start():
        catalog, problem = load_hero_database(tmp_path, allow_sample=True)
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, catalog, tmp_path, data_problem=problem)
        opened.append((window, connection))
        return window

    yield _start
    for window, connection in opened:
        window.deleteLater()
        connection.close()


def visible(window):
    page = window.roster_page
    return [page.table.item(r, NAME).text() for r in range(page.table.rowCount())
            if not page.table.isRowHidden(r)]


def pick(box, value):
    box.setCurrentIndex(box.findData(value))


def test_element_and_class_filters_combine_with_search_and_owned(start):
    window = start()
    page = window.roster_page
    pick(page.element_filter, "Sample Element 1")
    assert visible(window) == ["Sample Hero A", "Sample Hero B"]
    pick(page.class_filter, "Sample Class 2")
    assert visible(window) == ["Sample Hero B"]
    page.owned_only.setChecked(True)
    assert visible(window) == []
    page.owned_only.setChecked(False)
    page.element_filter.setCurrentIndex(0)
    page.class_filter.setCurrentIndex(0)
    page.search.setText("hero f")
    assert visible(window) == ["Sample Hero F"]


def test_unknown_element_can_be_chosen(start):
    window = start()
    pick(window.roster_page.element_filter, None)
    assert visible(window) == ["Sample Hero E"]


def test_the_data_version_date_and_credit_are_shown(start):
    text = start().roster_page.credit.text()
    assert "sample-3" in text and "not Epic Seven data" in text


def test_each_portrait_is_matched_to_its_own_hero(tmp_path, start):
    red = add_image(tmp_path, "r.png", png("red"))
    blue = add_image(tmp_path, "b.png", png("blue"))
    install(tmp_path, dataset(hero(1, portrait=red), hero(2, portrait=blue), hero(3)))
    page = start().roster_page
    page.load_faces()

    def colour(row):
        return page.table.item(row, NAME).icon().pixmap(8, 8).toImage().pixelColor(4, 4).name()

    assert (colour(0), colour(1)) == ("#ff0000", "#0000ff")
    assert page.missing_portraits == ["sample:3"]
    assert page.table.item(2, NAME).toolTip().startswith("Sample Hero 3 (no portrait)")
    assert "Without portrait: 1" in page.summary.text()


def test_the_faces_of_the_list_are_read_only_once_it_is_opened(tmp_path, start):
    """For all heroes together they took two seconds of a start on the owner's PC."""
    install(tmp_path, dataset(*(
        hero(n, portrait=add_image(tmp_path, f"{n}.png", png(QColor(n, 0, 0))))
        for n in range(1, 31))))
    window = start()
    page, read = window.roster_page, window.pictures._icons
    assert len(read) < 30 and len(page._faceless) == 30
    window.resize(1000, 640)
    window.show()
    window.show_page(page)
    QTest.qWait(300)
    assert not page._faceless and len(read) == 30
    assert all(not page.table.item(row, NAME).icon().isNull() for row in range(30))


@pytest.mark.parametrize("damage", ["delete", "alter", "not an image"])
def test_a_bad_portrait_is_not_shown(tmp_path, damage):
    content = b"not an image" if damage == "not an image" else png("red")
    entry = add_image(tmp_path, "r.png", content)
    path = tmp_path / "hero_data" / "portraits" / "r.png"
    if damage == "delete":
        path.unlink()
    elif damage == "alter":
        path.write_bytes(png("blue"))
    loaded = parse_catalog(dataset(hero(portrait=entry))).heroes[0]
    assert PortraitStore(path.parent).load(loaded) is None


@pytest.mark.parametrize(("suffix", "kind"), [("png", "PNG"), ("jpg", "JPG"), ("webp", "WEBP")])
def test_every_allowed_image_format_opens(tmp_path, suffix, kind):
    entry = add_image(tmp_path, f"r.{suffix}", png("red", kind))
    loaded = parse_catalog(dataset(hero(portrait=entry))).heroes[0]
    assert PortraitStore(tmp_path / "hero_data" / "portraits").load(loaded) is not None


def test_another_format_behind_an_allowed_name_is_not_opened(tmp_path):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"/>'
    loaded = parse_catalog(dataset(hero(portrait=add_image(tmp_path, "r.png", svg)))).heroes[0]
    assert PortraitStore(tmp_path / "hero_data" / "portraits").load(loaded) is None


def test_new_heroes_arrive_unowned_and_choices_are_kept(tmp_path, start):
    install(tmp_path, dataset(hero(1), hero(2)))
    window = start()
    page = window.roster_page
    pick(page.readiness["sample:2"], Readiness.READY.value)
    page.speed["sample:2"].setValue(180)
    window._repo.set_playstyles(window.current_profile_id(), [Playstyle.CONTROL])
    window.close()

    # A release without hero 2 and with a new hero 3.
    install(tmp_path, dataset(hero(1), hero(3), data_version="test-2"))
    window = start()
    assert window.roster_page.readiness["sample:3"].currentData() is None
    assert "Owned: 0" in window.roster_page.summary.text()
    assert Playstyle.CONTROL in window._repo.playstyles(window.current_profile_id())
    window.close()

    # Hero 2 returns: the player's choices are still there.
    install(tmp_path, dataset(hero(1), hero(2), hero(3), data_version="test-3"))
    window = start()
    assert window.roster_page.readiness["sample:2"].currentData() == Readiness.READY.value
    assert window.roster_page.speed["sample:2"].value() == 180


def test_refused_data_is_explained_and_nothing_is_lost(tmp_path, start):
    window = start()
    pick(window.roster_page.readiness["sample:1"], Readiness.BUILT.value)
    window.close()
    connection = open_database(tmp_path / "user.db")
    before = ProfileRepository(connection).roster(1)
    connection.close()

    install(tmp_path, dataset(hero(1), hero(1)))
    window = start()
    assert "refused" in window.data_notice.text()
    assert window.roster_page.table.rowCount() == 0
    connection = open_database(tmp_path / "user.db")
    assert ProfileRepository(connection).roster(1) == before
    connection.close()


def test_problem_reports_name_the_hero_data_version(tmp_path):
    report = Report(tmp_path, parse_catalog(dataset()))
    assert "sample test-1, format 5, 1 heroes" in report.files("")["report.txt"]


def shown(page, hero_id):
    page.show_hero(hero_id)
    return page.panel.text()


def test_details_show_known_facts_and_admit_unknown_ones(start):
    page = start().roster_page
    text = shown(page, "sample:1")
    for wanted in ("Sample Skill 1", "Passive", "+1: Sample enhancement 1", "Sample Buff",
                   "Sample awakening effect 1", "Sample Stat 1", "Sample option 1",
                   "Cooldown 4 turns", "Cooldown unknown", "Sample soulburn effect",
                   "Sample Zodiac 1", "2026-01-01", "2026-02-01", "Sample imprint 1"):
        assert wanted in text, wanted
    assert "Version of Sample Hero A" in shown(page, "sample:2")
    text = shown(page, "sample:3")
    assert "Awakenings\nUnknown" in text and "Unknown rarity" in text


def test_no_cooldown_is_not_an_unknown_cooldown(tmp_path, start):
    skill = {"slot": 1, "name": "Sample Skill", "passive": False}
    install(tmp_path, dataset(hero(1, skills=[{**skill, "cooldown": 0}]), hero(2, skills=[skill])))
    page = start().roster_page
    assert "No cooldown" in shown(page, "sample:1")
    assert "Cooldown unknown" in shown(page, "sample:2")


def test_equal_enhancements_are_joined():
    assert enhancements(("a", "a", "b", None)) == "+1 to +2: a<br>+3: b<br>+4: Unknown"


def test_where_a_newer_skill_text_came_from_is_shown(tmp_path, start):
    skill = {"slot": 2, "name": "Sample Skill", "source": "other"}
    sources = [{"id": "sample", "name": "Test data", "attribution": "Made for tests."},
               {"id": "other", "name": "Newer texts", "attribution": "Made too."}]
    install(tmp_path, dataset(hero(1, skills=[skill], notes=["Sample note"]), sources=sources))
    text = shown(start().roster_page, "sample:1")
    assert "Newer texts: text of skill 2" in text and "Sample note" in text


def test_text_from_a_data_file_is_never_treated_as_markup(tmp_path, start):
    install(tmp_path, dataset(hero(name="Sample <img src=x> <b>bold</b>")))
    page = start().roster_page
    page.show_hero("sample:1")
    text = page.panel.name.text()
    assert page.panel.name.textFormat() == Qt.TextFormat.PlainText
    assert "Sample <img src=x> <b>bold</b>" in text


def test_the_age_of_the_data_is_stated():
    updated = date(2026, 1, 1)
    assert _age(updated, date(2026, 1, 1)) == "today"
    assert _age(updated, date(2026, 1, 2)) == "1 day ago"
    assert _age(updated, date(2026, 3, 2)) == "60 days ago"
    assert _age(updated, date(2025, 1, 1)) == "dated in the future"


def test_a_full_roster_opens_quickly_with_controls_only_where_needed(tmp_path, start):
    install(tmp_path, dataset(*(hero(n) for n in range(1, 401))))
    connection = open_database(tmp_path / "user.db")
    repo = ProfileRepository(connection)
    repo.set_readiness(repo.create("Me").id, "sample:390", Readiness.READY)
    connection.close()

    begin = time.perf_counter()
    window = start()
    window.show()
    QApplication.processEvents()
    assert time.perf_counter() - begin < 3  # about 0.2 s when measured; generous for slow PCs
    page = window.roster_page
    assert len(page.readiness) < 60

    page.owned_only.setChecked(True)  # finds a hero whose controls did not exist yet
    assert visible(window) == ["Sample Hero 390"]
    assert dict.__contains__(page.readiness, "sample:390")
    assert page.readiness["sample:390"].currentData() == Readiness.READY.value

    page.owned_only.setChecked(False)
    page.table.scrollToBottom()
    QApplication.processEvents()
    assert dict.__contains__(page.readiness, "sample:400")


def test_starting_and_using_the_app_needs_no_network(tmp_path, start, monkeypatch):
    def refused(*args, **kwargs):
        raise AssertionError("The app tried to use the network")

    monkeypatch.setattr(socket.socket, "connect", refused)
    monkeypatch.setattr(socket, "getaddrinfo", refused)
    install(tmp_path, dataset(hero(1), hero(2)))
    window = start()
    pick(window.roster_page.readiness["sample:2"], Readiness.READY.value)
    assert visible(window) == ["Sample Hero 1", "Sample Hero 2"]


def test_sample_data_is_labelled_wherever_it_appears(tmp_path, start):
    data = dataset(sources=[{"id": "sample", "name": "x", "attribution": "Official data."}])
    install(tmp_path, data)
    page = start().roster_page
    assert page.credit.text().startswith("Invented sample data")
    assert "not Epic Seven data" in shown(page, "sample:1")


def test_details_open_in_the_window_by_mouse_or_keyboard(start):
    window = start()
    window.show()
    page = window.roster_page
    window.show_page(page)
    table, panel = page.table, page.panel
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    assert not panel.isVisible()
    windows = len(visible_windows())
    point = table.visualItemRect(table.item(1, NAME)).center()
    QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=point)
    assert panel.isVisible() and panel.name.text() == "Sample Hero B"
    QTest.keyClick(table, Qt.Key.Key_Down)
    assert panel.name.text() == "Sample Hero C"
    assert len(visible_windows()) == windows  # nothing popped up
    QTest.keyClick(table, Qt.Key.Key_Escape)
    assert not panel.isVisible()
    QTest.keyClick(table, Qt.Key.Key_Down)
    assert not panel.isVisible()  # closed stays closed while moving through the list
    QTest.keyClick(table, Qt.Key.Key_Up)
    QTest.keyClick(table, Qt.Key.Key_Return)
    assert panel.isVisible() and panel.name.text() == "Sample Hero C"
    panel.close_button.click()
    assert not panel.isVisible()
    QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualItemRect(
        table.item(2, NAME)).center())  # the same hero again
    assert panel.isVisible()


def visible_windows():
    return [widget for widget in QApplication.topLevelWidgets() if widget.isVisible()]


def test_the_panel_has_one_shape_for_every_hero_and_keeps_the_tab(tmp_path, start):
    picture = add_image(tmp_path, "p.png", png("red"))
    long = "Sample " + "Very Long Name " * 4
    heroes = [hero(1), hero(2, name=long, portrait=picture, rarity=5, zodiac="Sample Sign",
                            version_of="sample:1", notes=["Sample note"] * 9,
                            skills=[{"slot": n, "name": "Sample Skill",
                                     "description": "Sample " * 300} for n in (1, 2, 3)])]
    install(tmp_path, dataset(*heroes))
    window = start()
    window.show()
    panel = window.roster_page.panel
    panel.tabs.setCurrentIndex(1)
    shapes = set()
    for entry in heroes * 2:
        window.roster_page.show_hero(entry["id"])
        QApplication.processEvents()
        shapes.add((panel.geometry().getRect(), panel.tabs.geometry().getRect(),
                    window.size().toTuple()))
        assert panel.tabs.currentIndex() == 1
    assert len(shapes) == 1


def test_opening_details_changes_no_saved_choice(start):
    window = start()
    pick(window.roster_page.readiness["sample:1"], Readiness.READY.value)
    before = window.roster_page.load(window.current_profile_id())
    for hero_id in ("sample:1", "sample:2"):
        window.roster_page.show_hero(hero_id)
    window.roster_page.close_details()
    assert window.roster_page.load(window.current_profile_id()) == before


def test_empty_edges_of_a_portrait_are_trimmed():
    image = QImage(400, 400, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    assert trimmed(image).size() == image.size()
    for x in range(100, 200):
        for y in range(150, 300):
            image.setPixelColor(x, y, QColor("red"))
    small = trimmed(image)
    assert 100 <= small.width() <= 110 and 150 <= small.height() <= 160
    assert small.pixelColor(50, 75) == QColor("red")


def test_tab_moves_down_the_rows_even_when_built_out_of_order(tmp_path, start):
    install(tmp_path, dataset(*(hero(n) for n in range(1, 201))))
    window = start()
    window.show()
    page = window.roster_page
    page.speed["sample:101"]  # created long before its neighbours
    page.readiness["sample:103"]
    page.table.verticalScrollBar().setValue(100)
    QApplication.processEvents()
    wanted = [page_part[f"sample:{n}"] for n in (100, 101, 102, 103, 104)
              for page_part in (page.readiness, page.speed)]
    known, order, widget = set(wanted), [], wanted[0]
    for _ in range(5000):
        if widget in known:
            order.append(widget)
        widget = widget.nextInFocusChain()
        if widget is wanted[0]:
            break
    assert order == wanted
