"""The look: artwork is never stretched, blurred or in the way of using the app."""

import time

import pytest
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from draftiqe7.db.database import open_database
from draftiqe7.draft.state import Kind, Side
from draftiqe7.models.hero import parse_catalog
from draftiqe7.portraits import FOLDER, PortraitStore
from draftiqe7.ui import icons
from draftiqe7.ui.art import KEPT, ArtLoader, Artwork, cutout, find_figure, greyed
from draftiqe7.ui.main_window import MainWindow
from hero_datasets import add_image, dataset, hero
from test_hero_ui import png

MINE, THEIRS = Side.MINE, Side.THEIRS


def figure(*boxes, size=(385, 580)):
    """A transparent picture with solid boxes, as simple stand-ins for a hero."""
    image = QImage(*size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    for box, colour in boxes:
        painter.fillRect(QRect(*box), QColor(colour))
    painter.end()
    return image


HEAD, BODY = ((170, 120, 40, 40), "red"), ((150, 160, 80, 300), "blue")


@pytest.fixture
def open_window(tmp_path):
    opened = []

    def _open(heroes=20):
        data = dataset(*(hero(n, portrait=add_image(tmp_path, f"{n}.png", png("red")))
                         for n in range(1, heroes + 1)))
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, parse_catalog(data, approved=frozenset()), tmp_path)
        window.tabs.setCurrentWidget(window.draft_page)
        window.show()
        opened.append((window, connection))
        return window

    yield _open
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


def test_the_head_is_found_beside_a_long_weapon():
    spear = ((20, 40, 6, 400), "white")
    box, head = find_figure(figure(HEAD, BODY, spear))
    assert abs(head - 190) < 12
    assert abs(box.top() - 120) < 12


def test_pictures_without_a_figure_do_not_break_anything():
    empty = figure()
    assert find_figure(empty)[0] == empty.rect()
    tiny = QImage(8, 8, QImage.Format.Format_RGB32)
    tiny.fill(QColor("red"))
    assert not cutout(Artwork(tiny), QSize(100, 60), 0.4, 1).isNull()


@pytest.mark.parametrize("frame", [(130, 76), (150, 230), (270, 845), (60, 400)])
@pytest.mark.parametrize("share", [0.36, 0.5, 0.72])
@pytest.mark.parametrize("ratio", [1, 1.5, 2])
def test_artwork_keeps_its_proportions_and_is_never_enlarged(frame, share, ratio):
    artwork = Artwork(figure(HEAD, BODY))
    part = artwork.part(QSize(*frame), share, ratio)
    assert part.width() / part.height() == pytest.approx(frame[0] / frame[1], rel=0.03)
    assert part.width() >= frame[0] * ratio - 1
    assert part.contains(QPoint(190, 140))  # the head is always inside
    picture = cutout(artwork, QSize(*frame), share, ratio)
    assert abs(picture.width() - frame[0] * ratio) < 1
    assert abs(picture.height() - frame[1] * ratio) < 1


def test_square_stays_square():
    picture = cutout(Artwork(figure(HEAD, BODY)), QSize(150, 230), 0.5, 1).toImage()
    red = [(x, y) for y in range(picture.height()) for x in range(picture.width())
           if picture.pixelColor(x, y).red() > 200 and picture.pixelColor(x, y).alpha() > 200]
    wide = max(x for x, _ in red) - min(x for x, _ in red)
    high = max(y for _, y in red) - min(y for _, y in red)
    assert abs(wide - high) <= 2


def test_banned_heroes_lose_their_colour_but_not_their_outline():
    picture = cutout(Artwork(figure(HEAD, BODY)), QSize(150, 230), 0.5, 1)
    grey = greyed(picture).toImage()
    colours = {grey.pixelColor(x, 115).getRgb() for x in range(150)}
    assert all(max(c[:3]) - min(c[:3]) <= 2 for c in colours)
    assert {c[3] for c in colours} >= {0, 255}


def test_loader_answers_later_keeps_a_limit_and_survives_missing_files(tmp_path):
    many = KEPT + 4
    data = dataset(*(hero(n, portrait=add_image(tmp_path, f"{n}.png", png("red")))
                     for n in range(1, many + 1)))
    heroes = parse_catalog(data, approved=frozenset()).heroes
    (tmp_path / FOLDER / "1.png").unlink()
    loader, told = ArtLoader(PortraitStore(tmp_path / FOLDER)), []
    loader.ready.connect(told.append)
    assert all(loader.get(entry) is None for entry in heroes)
    loader._pool.waitForDone()
    QApplication.processEvents()
    assert heroes[0].id not in told and len(told) == many - 1
    assert len(loader._kept) == KEPT
    assert isinstance(loader.get(heroes[-1]), Artwork)
    loader.finish()


def test_cards_work_by_keyboard_and_say_what_they_are(open_window):
    page = open_window().draft_page
    page.enter("sample:1")
    card = page.slots[Kind.PRE_BAN, MINE, 0]
    assert card.accessibleName() == "Your pre-ban 1, Sample Hero 1"
    assert page.slots[Kind.PICK, THEIRS, 2].accessibleName() == (
        "Opponent's pick 3, empty, Ban Protection")
    assert card.focusPolicy() & Qt.FocusPolicy.TabFocus
    card.setFocus()
    QTest.keyClick(card, Qt.Key.Key_Space)
    assert page.where.text() == "Change your pre-ban: Sample Hero 1"
    assert card.isChecked()


def test_every_control_without_words_has_a_name_and_a_tip(open_window):
    window = open_window()
    window.resize(1000, 640)
    QApplication.processEvents()
    page = window.draft_page
    for button in (window.report_button, window.delete_button,
                   page.undo_button, page.redo_button, page.end_button, page.history_button):
        assert button.text() == ""
        assert button.accessibleName() and button.toolTip()
        assert not button.icon().isNull()


@pytest.mark.parametrize("size", [(1000, 640), (1260, 760), (1600, 900), (1920, 1080)])
def test_window_takes_every_size_after_being_large(open_window, size):
    window = open_window()
    window.resize(2200, 1300)
    QApplication.processEvents()
    window.resize(*size)
    QApplication.processEvents()
    assert (window.width(), window.height()) == size
    page = window.draft_page
    for (_, side, _), card in page.slots.items():
        area = card.parentWidget()
        assert card.geometry().right() <= area.width(), side
    assert page.spotlight.isVisible() == (size[0] >= 1600)


@pytest.fixture
def large_text():
    """About what Windows shows with its text size turned well up.

    Set by the width the words really take: test runs without a screen measure text very
    differently on Windows and Linux.
    """
    app = QApplication.instance()
    before, font = QFont(app.font()), QFont(app.font())
    words, wanted = "Also recommend Built heroes", 300  # normally about 170 pixels
    for _ in range(4):  # widths do not grow evenly with the size
        font.setPointSizeF(font.pointSizeF() * wanted / QFontMetricsF(font).horizontalAdvance(words))
    app.setFont(font)
    yield
    app.setFont(before)


def test_large_text_does_not_keep_the_window_wide(large_text, open_window):
    """Every page counts, also those not shown: they share one smallest width."""
    window = open_window()
    window.resize(2200, 1300)
    QApplication.processEvents()
    assert window.draft_page.spotlight.isVisible()
    window.resize(1000, 640)
    QApplication.processEvents()
    assert window.width() == 1000
    window.tabs.setCurrentWidget(window.roster_page)
    QApplication.processEvents()
    page = window.roster_page
    controls = (page.search, page.element_filter, page.class_filter, page.owned_only,
                page.include_built)
    places = [QRect(c.mapTo(page, QPoint(0, 0)), c.size()) for c in controls]
    for control, place in zip(controls, places, strict=True):
        assert control.isVisible() and page.rect().contains(place)
        assert control.width() >= control.minimumSizeHint().width()
    assert not any(a.intersects(b) for n, a in enumerate(places) for b in places[n + 1:])


def test_smallest_width_does_not_depend_on_how_wide_the_window_was(open_window):
    window = open_window()
    window.resize(1000, 640)
    QApplication.processEvents()
    narrow = window.minimumWidth()
    window.resize(2200, 1300)
    QApplication.processEvents()
    assert window.draft_page.spotlight.width() == window.draft_page.spotlight.WIDTH
    assert window.minimumWidth() == narrow == 640
    window.resize(640, 700)
    QApplication.processEvents()
    assert window.width() == 640


def test_roster_filters_wrap_only_when_they_must(open_window):
    window = open_window()
    window.tabs.setCurrentWidget(window.roster_page)
    page = window.roster_page
    row = page.search.parentWidget()
    controls = (page.search, page.element_filter, page.class_filter, page.readiness_filter,
                page.rarity_filter, page.owned_only, page.include_built)
    lines = []
    for width in (3000, row.minimumSizeHint().width() + 60, 3000):
        row.setFixedWidth(width)
        QApplication.processEvents()
        middles = [c.geometry().center().y() for c in controls]
        lines.append(1 if max(middles) - min(middles) <= 2 else 2)
        assert all(c.geometry().right() < width for c in controls)
    assert lines[0] == lines[2] == 1 and lines[1] > 1


def test_finished_draft_shows_the_line_ups(open_window):
    page = open_window().draft_page
    assert page.lineup.isHidden()
    for number in range(1, 15):
        page.enter(f"sample:{number}")
    page.enter(page.draft.picks(THEIRS)[0])
    page.enter(page.draft.picks(MINE)[0])
    assert page.lineup.isVisible() and page.grid.isHidden() and page.spotlight.isHidden()
    fighting = page.lineup.accessibleName()
    assert page._name(page.draft.picks(MINE)[1]) in fighting
    mine = fighting.split(". ")[0].removeprefix("Your heroes: ").split(", ")
    assert len(mine) == 4 and page._name(page.draft.picks(MINE)[0]) not in mine


def test_every_icon_can_be_drawn():
    for name in icons._LINES:
        drawn = icons.icon(name).pixmap(24, 24).toImage()
        assert any(drawn.pixelColor(x, y).alpha() for x in range(drawn.width())
                   for y in range(drawn.height())), name


def test_the_names_of_the_pages_are_whole_after_a_change_of_size(open_window):
    """Qt kept the narrow tabs when the window grew, which cut the names."""
    window = open_window()
    bar = window.tabs.tabBar()
    for width in (1000, 1600, 1000, 1300):
        window.resize(width, 700)
        QApplication.processEvents()
        for place in range(window.tabs.count()):
            needed = bar.fontMetrics().horizontalAdvance(window.tabs.tabText(place))
            assert bar.tabRect(place).width() >= needed + 12, (width, window.tabs.tabText(place))
