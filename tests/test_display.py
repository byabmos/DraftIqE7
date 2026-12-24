"""Display settings, remembered filters and the layouts for every window shape (M13).

Invented heroes and temporary folders only.
"""

import time

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QBoxLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.backup import checking
from draftiqe7.db.database import open_database
from draftiqe7.db.drafts import WON, DraftRepository
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.draft.state import Kind, Side
from draftiqe7.models.hero import parse_catalog
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.stats.rank import RankChoice, load_rank, save_rank
from draftiqe7.ui import display_section, motion, profile_stats, theme
from draftiqe7.ui.cards import HeroTile
from draftiqe7.ui.controls import keep_on_screen
from draftiqe7.ui.display_section import (
    ANIMATIONS,
    DENSITY,
    Display,
    DisplaySection,
    load_display,
)
from draftiqe7.ui.library_parts import Form
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.motion import Blend
from draftiqe7.ui.roster_page import (
    ELEMENT,
    FILTERS,
    HERO_CLASS,
    NOT_OWNED_ONLY,
    READINESS,
    SPEED,
    UNAVAILABLE,
)
from hero_datasets import dataset, hero

MINE, THEIRS = Side.MINE, Side.THEIRS
LEAGUE_ELEMENTS = ["Sample Red", "Sample Blue"]


def catalogue(count=40):
    heroes = [hero(n, element=LEAGUE_ELEMENTS[n % 2], hero_class="Sample Guard",
                   rarity=(3, 4, 5)[n % 3] if n % 10 else None) for n in range(1, count + 1)]
    return parse_catalog(dataset(*heroes), approved=frozenset())


@pytest.fixture(autouse=True)
def usual_display(qt_app):
    """These choices are the app's for as long as it runs; no other test may inherit them."""
    yield
    theme.set_density(qt_app, theme.Density.COMFORTABLE)
    motion.set_mode(motion.Mode.SYSTEM)


@pytest.fixture
def start(tmp_path):
    """Open the app; calling it again is a restart over the same data."""
    opened = []

    def _start(size=(1260, 760), count=40, data=tmp_path):
        connection = open_database(data / "user.db")
        window = MainWindow(connection, catalogue(count), data)
        window.resize(*size)
        window.show()
        opened.append((window, connection))
        QApplication.processEvents()
        return window

    def close():
        for window, connection in opened:
            window.close()
            window.deleteLater()
            connection.close()
        opened.clear()

    _start.close = close
    yield _start
    close()


def display_of(window) -> DisplaySection:
    return window.settings_page.sections["Display"]


def pick(box, value):
    place = next(n for n in range(box.count()) if box.itemData(n) == value)
    box.setCurrentIndex(place)


def rows_shown(page):
    return [row + 1 for row in range(page.table.rowCount()) if not page.table.isRowHidden(row)]


def rows_in_view(page):
    height = page.table.viewport().height()
    return height // page.table.rowHeight(0)


def settle(window, limit=3.0):
    QApplication.processEvents()
    until = time.monotonic() + limit
    while time.monotonic() < until and any(
            blend.state() == Blend.State.Running for blend in window.findChildren(Blend)):
        QTest.qWait(20)
    QApplication.processEvents()


# The settings themselves


def test_a_new_installation_follows_windows_and_is_comfortable(start):
    window = start()
    assert load_display(window.settings) == Display(motion.Mode.SYSTEM, theme.Density.COMFORTABLE)
    section = display_of(window)
    assert section.animations[motion.Mode.SYSTEM].isChecked()
    assert section.densities[theme.Density.COMFORTABLE].isChecked()
    assert motion.mode() is motion.Mode.SYSTEM and theme.density() is theme.Density.COMFORTABLE


@pytest.mark.parametrize("damaged", ["", "sideways", "OFF ", "{}", b"\xff\xfe\x00", 7])
def test_an_unreadable_setting_falls_back_and_the_app_starts(start, tmp_path, damaged):
    connection = open_database(tmp_path / "user.db")
    settings = AppSettings(connection)
    for key in (ANIMATIONS, DENSITY, FILTERS.format(1)):
        settings.set(key, damaged)
    connection.close()
    window = start()
    assert load_display(window.settings) == Display()
    assert len(rows_shown(window.roster_page)) == 40  # nothing filtered either


@pytest.mark.parametrize("chosen, system, moves", [
    (motion.Mode.SYSTEM, True, True), (motion.Mode.SYSTEM, False, False),
    (motion.Mode.ON, False, True), (motion.Mode.ON, True, True),
    (motion.Mode.OFF, True, False), (motion.Mode.OFF, False, False),
])
def test_animations_follow_windows_or_the_choice(start, monkeypatch, chosen, system, moves):
    window = start()
    monkeypatch.setattr(motion, "_system_allows", lambda: system)
    monkeypatch.setattr(motion, "_checked", (-10.0, True))
    display_of(window).animations[chosen].click()
    assert motion.enabled() is moves  # at once, without a restart


def test_choices_survive_a_restart(start):
    window = start()
    section = display_of(window)
    section.animations[motion.Mode.OFF].click()
    section.densities[theme.Density.COMPACT].click()
    start.close()
    motion.set_mode(motion.Mode.SYSTEM)
    theme.set_density(QApplication.instance(), theme.Density.COMFORTABLE)
    window = start()
    assert motion.mode() is motion.Mode.OFF and theme.density() is theme.Density.COMPACT
    assert display_of(window).densities[theme.Density.COMPACT].isChecked()


def test_the_chosen_setting_is_marked_by_more_than_colour_and_named(start):
    window = start()
    section = display_of(window)
    for group in (section.animations, section.densities):
        ticked = [b.icon().pixmap(16, 16).toImage() for b in group.values()]
        assert ticked[0] != ticked[1]  # the chosen one carries a tick
        for button in group.values():
            assert button.accessibleName() and button.focusPolicy() & Qt.FocusPolicy.TabFocus
    window.tabs.setCurrentWidget(window.settings_page)
    button = section.densities[theme.Density.COMPACT]
    button.setFocus()
    QTest.keyClick(button, Qt.Key.Key_Space)  # by keyboard alone
    assert theme.density() is theme.Density.COMPACT


def test_a_setting_that_cannot_be_stored_is_not_shown_as_chosen(start, monkeypatch):
    window = start()
    said = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: said.append(args[2]))

    def refuse(*_):
        raise display_section.sqlite3.OperationalError("locked")

    monkeypatch.setattr(window.settings, "set", refuse)
    display_of(window).densities[theme.Density.COMPACT].click()
    assert said and theme.density() is theme.Density.COMFORTABLE
    assert display_of(window).densities[theme.Density.COMFORTABLE].isChecked()


# Density


def margins(widget):
    edges = widget.layout().contentsMargins()
    return edges.left(), edges.top(), edges.right(), edges.bottom(), widget.layout().spacing()


def test_compact_shows_more_at_once_and_comfortable_comes_back_exactly(start):
    window = start((1366, 768))
    app = QApplication.instance()
    window.tabs.setCurrentWidget(window.roster_page)
    settle(window)
    page, grid = window.roster_page, window.draft_page.grid
    before = (rows_in_view(page), page.table.rowHeight(0), margins(window.centralWidget()),
              grid.itemDelegate().cell(grid.font()), margins(window.library_page))
    text = window.font().pointSizeF(), page.table.font().pointSizeF()

    theme.set_density(app, theme.Density.COMPACT)
    settle(window)
    assert rows_in_view(page) > before[0] and page.table.rowHeight(0) < before[1]
    assert margins(window.centralWidget()) < before[2]
    cell = grid.itemDelegate().cell(grid.font())
    assert cell.width() < before[3].width() and cell.height() < before[3].height()
    assert margins(window.library_page) < before[4]  # a screen that knows nothing of density
    assert (window.font().pointSizeF(), page.table.font().pointSizeF()) == text

    theme.set_density(app, theme.Density.COMFORTABLE)
    settle(window)
    assert (rows_in_view(page), page.table.rowHeight(0), margins(window.centralWidget()),
            grid.itemDelegate().cell(grid.font()), margins(window.library_page)) == before


def test_screens_made_or_rearranged_later_are_compact_too(qt_app, start):
    start()  # the app's style is what notices new widgets
    theme.set_density(qt_app, theme.Density.COMPACT)
    later = QWidget()
    layout = QVBoxLayout(later)
    layout.setContentsMargins(20, 16, 20, 74)
    layout.setSpacing(10)
    inner = QHBoxLayout()
    inner.setSpacing(12)
    layout.addLayout(inner)
    layout.addWidget(QLabel("text"))
    later.show()
    theme.retidy(later)  # as a part made later does, once it is complete
    assert margins(later) == (12, 10, 12, 74, 6)  # wide room is for something drawn there
    assert inner.spacing() == 7
    layout.setSpacing(16)  # a screen arranging itself for another window shape
    theme.retidy(later)
    assert layout.spacing() == 10 and margins(later)[:4] == (12, 10, 12, 74)
    theme.set_density(qt_app, theme.Density.COMFORTABLE)
    assert margins(later) == (20, 16, 20, 74, 16) and inner.spacing() == 12
    later.close()


def test_controls_stay_easy_to_hit_when_compact(start):
    window = start((1000, 640))
    theme.set_density(QApplication.instance(), theme.Density.COMPACT)
    for page in (window.draft_page, window.roster_page, window.settings_page):
        window.tabs.setCurrentWidget(page)
        settle(window)
        for button in page.findChildren(QPushButton):
            if button.isVisible() and button.text():
                assert button.height() >= 24, button.text()
    window.tabs.setCurrentWidget(window.roster_page)
    combo = window.roster_page.readiness["sample:1"]
    assert combo.height() >= 24


def places(window):
    """Where the things stand that a player clicks during a draft."""
    page = window.draft_page
    parts = [page.search, page.grid, page.undo_button, page.end_button, *page.slots.values()]
    return [QRect(part.mapTo(window, QPoint(0, 0)), part.size()) for part in parts
            if part.isVisible()] + [page.grid.gridSize()]


def test_a_new_density_waits_while_a_draft_is_on_the_screen(start, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    window = start((1366, 768))
    page = window.draft_page
    window.tabs.setCurrentWidget(page)
    page.enter("sample:1")
    settle(window)
    before = places(window)
    section = display_of(window)
    window.tabs.setCurrentWidget(window.settings_page)
    section.densities[theme.Density.COMPACT].click()
    assert section.waiting.isVisible() and theme.density() is theme.Density.COMFORTABLE
    assert load_display(window.settings).density is theme.Density.COMPACT  # already stored
    window.tabs.setCurrentWidget(page)
    settle(window)
    assert places(window) == before  # nothing moved under the player's hand
    page.end_draft()
    section.apply_waiting()  # as its timer does
    assert theme.density() is theme.Density.COMPACT and section.waiting.isHidden()


# Restoring defaults


def test_restoring_defaults_touches_only_display_and_filters(start, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    window = start()
    profiles, settings = ProfileRepository(window._connection), window.settings
    drafts = DraftRepository(window._connection)
    first = window.current_profile_id()
    second = profiles.create("Sample Second").id
    profiles.set_readiness(first, "sample:1", Readiness.READY)
    profiles.set_playstyles(first, [Playstyle.CONTROL])
    profiles.set_include_built(first, True)
    drafts.set_may_learn(first, True)
    save_rank(settings, first, RankChoice(chosen="master"))
    page = window.draft_page
    page.show_profile(first)
    page.enter("sample:2")
    page.note.setText("Sample note")
    page._set_result(WON)
    page.end_draft()
    for profile in (first, second):
        settings.set(FILTERS.format(profile), '{"rarity": 5}')
        settings.set(f"library_filters_{profile}", '{"owned": true}')
        settings.set(profile_stats._key(profile), '{"measure": "win_rate"}')
    window._show_selected()

    def kept():
        return (profiles.roster(first), profiles.playstyles(first), profiles.get(first),
                [(d.record, d.result, d.note) for d in drafts.history(first)],
                drafts.may_learn(first), load_rank(settings, first))

    before = kept()
    section = display_of(window)
    section.animations[motion.Mode.OFF].click()
    section.densities[theme.Density.COMPACT].click()
    assert window.roster_page.rarity_filter.currentData() == 5

    section.restore_button.click()
    assert kept() == before
    assert load_display(settings) == Display()
    assert motion.mode() is motion.Mode.SYSTEM and theme.density() is theme.Density.COMFORTABLE
    for profile in (first, second):
        for place in display_section.REMEMBERED:
            assert settings.get(place.format(profile)) == "{}", place
    assert window.roster_page.rarity_filter.currentIndex() == 0  # on screen at once
    assert len(rows_shown(window.roster_page)) == 40
    assert not window.library_page.filters.active


def test_the_statistics_filters_are_stored_where_restoring_looks():
    assert display_section.STATS_FILTERS.format(3) == profile_stats._key(3)


# Every sign stays without movement


def draft_states(page):
    """Steps of a draft, each with something that must show: turn, choice, ban, message."""
    yield "turn", lambda: page.enter("sample:1")
    yield "chosen place", lambda: page.choose_slot(Kind.PICK, MINE, 2)
    yield "typed", lambda: (page.follow_rules(), page.search.setText("Hero 7"))
    yield "message", lambda: page.message.say("Sample error message", "error")
    yield "bans", lambda: [page.enter(f"sample:{n}") for n in range(2, 11)]
    yield "hover", lambda: page.grid.hover.move(1)


def test_every_state_looks_the_same_without_animations(start, tmp_path):
    pictures = {}
    for mode in (motion.Mode.ON, motion.Mode.OFF):
        data = tmp_path / mode.value
        data.mkdir()
        window = start((1366, 768), data=data)
        motion.set_mode(mode)
        page = window.draft_page
        window.tabs.setCurrentWidget(page)
        page.search.clearFocus()  # no blinking cursor in the pictures
        settle(window)
        previous = window.grab().toImage()
        for name, step in draft_states(page):
            step()
            # The pause before the hero beside the list changes, and Qt's own fade of the
            # search field's clear button, which takes its time on a busy machine.
            QTest.qWait(500)
            settle(window)
            page.search.clearFocus()
            window.toast.hide()
            picture = window.grab().toImage()
            assert picture != previous, name  # the step is visible
            pictures.setdefault(name, []).append(picture)
            previous = picture
        if mode is motion.Mode.OFF:
            assert not [b for b in window.findChildren(Blend) if b.state() == b.State.Running]
        start.close()
    for name, (moving, still) in pictures.items():
        assert moving == still, name


def test_without_animations_a_confirmation_still_appears(start):
    window = start()
    motion.set_mode(motion.Mode.OFF)
    window.toast.say("Sample kept")
    assert window.toast.isVisible() and window.toast.accessibleName() == "Sample kept"


# Roster filters


def test_readiness_and_rarity_narrow_the_list(start):
    window = start()
    page, profile = window.roster_page, window.current_profile_id()
    for number, level in ((1, Readiness.READY), (2, Readiness.BUILT), (3, Readiness.PLANNED),
                          (4, Readiness.READY)):
        window._repo.set_readiness(profile, f"sample:{number}", level)
    window._repo.set_unavailable(profile, "sample:4", True)
    page.show_profile(profile)
    for value, wanted in (("ready", [1, 4]), ("built", [2]), ("planned", [3]),
                          ("unavailable", [4]), ("recommendable", [1])):
        pick(page.readiness_filter, value)
        assert rows_shown(page) == wanted, value
    pick(page.readiness_filter, NOT_OWNED_ONLY)
    assert rows_shown(page) == list(range(5, 41))
    page.readiness_filter.setCurrentIndex(0)
    pick(page.rarity_filter, 5)
    assert rows_shown(page) == [n for n in range(1, 41) if n % 10 and n % 3 == 2]
    pick(page.rarity_filter, "unknown")
    assert rows_shown(page) == [10, 20, 30, 40]


def test_useful_filters_are_remembered_per_profile_but_never_the_typed_name(start):
    window = start()
    page, first = window.roster_page, window.current_profile_id()
    pick(page.element_filter, "Sample Blue")
    pick(page.rarity_filter, 4)
    page.owned_only.setChecked(True)
    page.search.setText("Hero 1")
    window.create_profile("Sample Second")
    assert page.rarity_filter.currentIndex() == 0 and not page.owned_only.isChecked()
    pick(page.class_filter, "Sample Guard")
    second = window.current_profile_id()
    start.close()

    window = start()
    page = window.roster_page
    assert window.current_profile_id() == second
    assert page.class_filter.currentData() == "Sample Guard" and page.search.text() == ""
    window.profiles.setCurrentIndex(window.profiles.findData(first))
    assert page.element_filter.currentData() == "Sample Blue"
    assert page.rarity_filter.currentData() == 4 and page.owned_only.isChecked()
    assert page.search.text() == ""
    assert "Hero 1" not in window.settings.get(FILTERS.format(first))


def test_active_filters_show_and_one_step_clears_them(start):
    window = start()
    page = window.roster_page
    window.tabs.setCurrentWidget(page)
    settle(window)
    assert page.clear_button.isHidden() and "Filtered" not in page.summary.text()
    pick(page.rarity_filter, 3)
    page.search.setText("Sample")
    assert page.clear_button.isVisible()
    assert f"Filtered: showing {len(rows_shown(page))} of 40" in page.summary.text()
    page.clear_button.click()
    assert len(rows_shown(page)) == 40 and page.search.text() == ""
    assert page.rarity_filter.currentIndex() == 0 and page.clear_button.isHidden()
    assert window.settings.get(FILTERS.format(window.current_profile_id())) == "{}"


def test_a_row_never_vanishes_while_the_player_is_working_on_it(start):
    window = start()
    page = window.roster_page
    window.tabs.setCurrentWidget(page)
    pick(page.readiness_filter, NOT_OWNED_ONLY)
    pick(page.readiness["sample:1"], Readiness.READY.value)
    assert 1 in rows_shown(page)  # still there, so the next one can be done
    pick(page.readiness["sample:2"], Readiness.READY.value)
    assert {1, 2} <= set(rows_shown(page))
    pick(page.rarity_filter, 3)  # a new question: now only what fits
    page.rarity_filter.setCurrentIndex(0)
    assert not {1, 2} & set(rows_shown(page))


def test_filters_that_no_longer_fit_filter_nothing(start):
    window = start()
    profile = window.current_profile_id()
    window.settings.set(FILTERS.format(profile), '{"element": "Gone", "rarity": "5", '
                        '"readiness": ["ready"], "class": 3, "owned": "yes"}')
    window._show_selected()
    assert len(rows_shown(window.roster_page)) == 40
    for text in ("[1]", "not json", "[" * 5000):
        window.settings.set(FILTERS.format(profile), text)
        window._show_selected()
        assert len(rows_shown(window.roster_page)) == 40


def test_the_draft_never_starts_filtered(start):
    window = start()
    pick(window.roster_page.rarity_filter, 5)
    start.close()
    page = start().draft_page
    assert page.element_filter.currentIndex() == 0 == page.class_filter.currentIndex()
    assert page.model.rowCount() == 40


# Every window shape


def shaped(start, size, page_name):
    window = start(size)
    page = getattr(window, page_name)
    window.tabs.setCurrentWidget(page)
    settle(window)
    assert window.size().toTuple() == size  # nothing keeps the window from this size
    return window, page


@pytest.mark.parametrize("size, form", [
    ((1000, 640), Form.SMALL), ((1366, 768), Form.STANDARD), ((1920, 1080), Form.WIDE),
    ((3440, 1440), Form.VERY_WIDE), ((1080, 1920), Form.PORTRAIT)])
def test_the_roster_and_details_are_arranged_for_each_shape(start, size, form):
    window, page = shaped(start, size, "roster_page")
    page.show_hero("sample:1")
    settle(window)
    panel, listed = page.panel, page.list
    assert page.form is form and panel.isVisible()
    if form is Form.SMALL:
        assert listed.isHidden() and panel.width() > page.width() * 0.9
        QTest.keyClick(panel.close_button, Qt.Key.Key_Escape)  # the way back
        assert listed.isVisible() and panel.isHidden()
        return
    assert listed.isVisible()
    if form is Form.PORTRAIT:
        assert panel.y() > listed.y() + listed.height() - 1
        assert panel.width() == listed.width()
    else:
        assert panel.x() > listed.x() + listed.width() - 1
    assert (panel.second.isVisible()) is (form is Form.VERY_WIDE)
    if form is Form.VERY_WIDE:  # kept together in the middle, not stretched
        assert page.content.width() < page.width() - 200
        assert [panel.tabs.tabText(i) for i in range(panel.tabs.count())] == [
            "Skills", "Portrait", "About"]
        assert panel.pages["Build"].isVisible()


def test_the_details_go_back_into_the_tabs_in_a_narrower_window(start):
    window, page = shaped(start, (3440, 1440), "roster_page")
    page.show_hero("sample:1")
    window.resize(1366, 768)
    settle(window)
    assert [page.panel.tabs.tabText(i) for i in range(4)] == [
        "Skills", "Build", "Portrait", "About"]
    assert page.panel.second.isHidden()


@pytest.mark.parametrize("size, columns", [
    ((1000, 640), 1), ((1366, 768), 2), ((1920, 1080), 3), ((3440, 1440), 3),
    ((1080, 1920), 1)])
def test_playstyle_cards_are_arranged_for_each_shape(start, size, columns):
    window, page = shaped(start, size, "playstyle_page")
    cards = [box.parentWidget() for box in page.boxes.values()]
    assert page.columns == columns and len({card.x() for card in cards}) == columns
    assert page._scroll.horizontalScrollBar().maximum() == 0
    if size[0] >= 3000:
        assert page.content.width() < page.width() - 200


def ended_drafts(window, count=3):
    page = window.draft_page
    page.show_profile(window.current_profile_id())
    for draft in range(count):
        for number in range(1, 15):
            page.enter(f"sample:{number + draft}")
        page.enter(page.draft.picks(THEIRS)[0])
        page.enter(page.draft.picks(MINE)[0])
        page.note.setText(f"Sample note {draft}")
        page.end_draft()


@pytest.mark.parametrize("size, form", [
    ((1000, 640), Form.SMALL), ((1366, 768), Form.STANDARD), ((1920, 1080), Form.WIDE),
    ((3440, 1440), Form.VERY_WIDE), ((1080, 1920), Form.PORTRAIT)])
def test_my_drafts_is_arranged_for_each_shape(start, size, form):
    window = start(size)
    ended_drafts(window)
    window.tabs.setCurrentWidget(window.draft_page)
    dialog = window.draft_page.history_dialog()
    dialog.show()
    settle(window)
    assert dialog.form is form and dialog.width() <= size[0] and dialog.height() <= size[1]
    table = dialog.table
    assert table.horizontalScrollBar().maximum() == 0
    assert table.item(0, 3).text()  # the team is in the table in every shape
    if form.in_steps:  # cards, teams one above the other
        card = table.cellWidget(0, 7)
        assert table.isColumnHidden(3) and not table.isColumnHidden(7)
        result, note = dialog.controls[dialog.entries[0].id]
        assert card.isAncestorOf(note) and note.isVisible()
        for label in card.findChildren(QLabel):  # no line of the card is cut
            if label.isVisible() and label.wordWrap():
                assert label.height() >= label.heightForWidth(label.width()), label.text()
        QTest.mouseClick(card.facts, Qt.MouseButton.LeftButton)  # a click anywhere chooses
        assert table.selectionModel().selectedRows()[0].row() == 0
        assert card.mark.isVisible() and dialog.delete_button.isEnabled()
    else:
        assert not table.isColumnHidden(3) and table.isColumnHidden(7)
    beside = form in (Form.WIDE, Form.VERY_WIDE)
    assert dialog.chosen.isVisible() is beside
    if beside:
        assert dialog.chosen.x() > table.x() + table.width() - 1
        assert "Sample note 2" in dialog.chosen.text and "banned" in dialog.chosen.text
        table.selectRow(1)
        assert "Sample note 1" in dialog.chosen.text
    dialog.close()


def test_a_note_being_typed_survives_a_change_of_shape_and_the_keys_choose(start):
    window = start((1920, 1080))
    ended_drafts(window, 2)
    dialog = window.draft_page.history_dialog()
    dialog.show()
    settle(window)
    entry = dialog.entries[0]
    dialog.controls[entry.id][1].setText("Sample typed")
    dialog.resize(900, 600)
    settle(window)
    assert dialog.as_cards and dialog.controls[entry.id][1].text() == "Sample typed"
    assert dialog.entries[0].note == "Sample typed"
    dialog.table.setFocus()
    QTest.keyClick(dialog.table, Qt.Key.Key_Down)
    assert dialog._selected() == dialog.entries[1]
    dialog.controls[entry.id][0].setFocus()  # working on a card chooses it
    assert dialog._selected() == dialog.entries[0]
    dialog.close()


# Large text and large screens


@pytest.fixture
def large_text():
    """Half as large again, as with Windows' text size turned up."""
    app = QApplication.instance()
    before = app.font()
    font = app.font()
    font.setPointSizeF(before.pointSizeF() * 1.5)
    app.setFont(font)
    yield
    app.setFont(before)


@pytest.mark.parametrize("density", list(theme.Density))
def test_nothing_is_cut_in_a_small_window_with_large_text(large_text, start, density):
    window = start((1000, 640))
    page = window.roster_page
    theme.set_density(QApplication.instance(), density)
    for name in ("roster_page", "playstyle_page", "settings_page", "draft_page",
                 "library_page", "stats_page", "import_page"):
        window.tabs.setCurrentWidget(getattr(window, name))
        settle(window)
        assert window.width() == 1000 >= window.minimumSizeHint().width(), name
    # The window's least height is the draft screen's; the screens of this step stay below it.
    for screen in (window.roster_page, window.playstyle_page, window.settings_page):
        assert screen.minimumSizeHint().height() <= window.draft_page.minimumSizeHint().height()
    window.tabs.setCurrentWidget(page)
    settle(window)
    assert page.table.horizontalScrollBar().maximum() == 0
    for column in (READINESS, UNAVAILABLE, SPEED):  # no control is put out of reach
        assert not page.table.isColumnHidden(column)
    assert page.table.rowHeight(0) >= page.readiness["sample:1"].sizeHint().height()
    for box in (page.element_filter, page.readiness_filter, page.rarity_filter,
                page.include_built):
        right = box.mapTo(window, QPoint(box.width(), 0)).x()
        assert right <= window.width()


def test_columns_that_are_only_read_give_way_in_a_narrow_list(large_text, start):
    window, page = shaped(start, (1000, 640), "roster_page")
    assert page.table.isColumnHidden(ELEMENT) and page.table.isColumnHidden(HERO_CLASS)
    window.resize(1920, 1080)
    settle(window)
    assert not page.table.isColumnHidden(ELEMENT)


@pytest.mark.parametrize("page_name", ["roster_page", "playstyle_page"])
def test_a_very_large_screen_gets_larger_text_and_cards(start, page_name):
    window, page = shaped(start, (1920, 1080), page_name)
    label = page.findChild(QLabel)
    usual = label.font().pointSizeF()
    window.resize(3840, 2160)
    settle(window)
    assert label.font().pointSizeF() > usual
    window.resize(1920, 1080)
    settle(window)
    assert label.font().pointSizeF() == usual


def test_tiles_widen_with_the_text_so_that_names_are_not_cut(start, large_text):
    grid = start().draft_page.grid
    delegate = grid.itemDelegate()
    assert isinstance(delegate, HeroTile) and delegate.cell(grid.font()).width() > 112


def test_tab_names_are_whole_again_after_the_window_grows(start):
    window = start((1000, 640))
    window.tabs.setCurrentWidget(window.draft_page)
    narrow = window.tabs.tabBar().sizeHint().width()
    window.resize(1366, 768)
    settle(window)
    bar = window.tabs.tabBar()
    assert bar.sizeHint().width() > narrow and bar.width() >= bar.sizeHint().width()


def test_the_body_direction_follows_the_shape(start):
    window, page = shaped(start, (1080, 1920), "roster_page")
    assert page._body.direction() == QBoxLayout.Direction.TopToBottom


def test_a_roster_is_entered_by_typing_names_and_one_letter(start):
    window = start()
    page, profile = window.roster_page, window.current_profile_id()
    window.tabs.setCurrentWidget(page)
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    page.search.setFocus()
    for typed, letter in (("Hero 17", "r"), ("Hero 23", "b")):
        QTest.keyClicks(page.search, typed)
        QTest.keyClick(page.search, Qt.Key.Key_Return)
        box = QApplication.focusWidget()
        assert box is page.readiness[f"sample:{typed.split()[1]}"]
        QTest.keyClick(box, letter)
        assert QApplication.focusWidget() is page.search
        assert page.search.selectedText() == typed  # the next name replaces it
    roster = window._repo.roster(profile)
    assert roster["sample:17"].readiness is Readiness.READY
    assert roster["sample:23"].readiness is Readiness.BUILT


def test_arrows_step_through_readiness_and_enter_goes_back(start):
    window = start()
    page = window.roster_page
    window.tabs.setCurrentWidget(page)
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    page.search.setFocus()
    page.search.setText("Hero 7")
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    box = page.readiness["sample:7"]
    QTest.keyClick(box, Qt.Key.Key_Down)
    QTest.keyClick(box, Qt.Key.Key_Down)
    assert QApplication.focusWidget() is box  # still stepping
    QTest.keyClick(box, Qt.Key.Key_Return)
    assert QApplication.focusWidget() is page.search and page.panel.isHidden()
    entry = window._repo.roster(window.current_profile_id())["sample:7"]
    assert entry.readiness is Readiness.BUILT

    QTest.keyClick(page.search, Qt.Key.Key_Return)  # and by the opened list
    box.showPopup()
    QTest.keyClick(box.view(), Qt.Key.Key_Up)
    QTest.keyClick(box.view(), Qt.Key.Key_Return)
    assert QApplication.focusWidget() is page.search
    entry = window._repo.roster(window.current_profile_id())["sample:7"]
    assert entry.readiness is Readiness.READY

    page.search.setText("nothing at all")
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert QApplication.focusWidget() is page.search


def test_a_backup_keeps_roster_filters_with_their_profile():
    assert FILTERS.format(12) == "roster_filters_12"
    assert "roster_filters_" in checking.PROFILE_SETTINGS


# Smooth while resizing: what is not changed is not drawn or measured again


def test_tiles_at_rest_are_drawn_once_and_the_memory_for_them_is_limited(start):
    window = start((1920, 1040), count=60)
    page = window.draft_page
    window.tabs.setCurrentWidget(page)
    settle(window)
    kept = page.grid.itemDelegate().kept
    page.grid.viewport().repaint()
    drawn = kept.drawn
    assert drawn > 0
    page.grid.viewport().repaint()
    assert kept.drawn == drawn  # the same tiles again: nothing drawn anew
    for width in range(1900, 1700, -20):
        window.resize(width, 1040)
        QApplication.processEvents()
        page.grid.viewport().repaint()
    # each step draws at most a new ground and, as text room changes, hardly any hero
    assert kept.drawn - drawn < 2 * 10 + 2 * 60
    assert kept.held <= kept.most <= 15_000_000


def test_the_roster_is_not_measured_again_while_the_window_is_resized(start, monkeypatch):
    window = start((1366, 768))
    page = window.roster_page
    window.tabs.setCurrentWidget(page)
    settle(window)
    asked = []
    monkeypatch.setattr(page.table, "sizeHintForColumn",
                        lambda column: asked.append(column) or 0)
    for width in range(1360, 1200, -16):
        window.resize(width, 768)
        QApplication.processEvents()
    assert asked == []


def test_the_heroes_at_the_top_stay_there_when_the_columns_change(start):
    window = start((1920, 1040), count=200)
    page = window.draft_page
    window.tabs.setCurrentWidget(page)
    settle(window)
    grid = page.grid
    grid.verticalScrollBar().setValue(8 * grid.gridSize().height())

    def top():
        index = grid.indexAt(QPoint(grid.gridSize().width() // 2, 20))
        return index.row()

    first = top()
    assert first > 0
    for width in (1760, 1600, 1440, 1280, 1920):
        window.resize(width, 1040)
        settle(window)
        columns = grid.viewport().width() // grid.gridSize().width()
        assert first - columns < top() <= first, width  # in the top row


def test_the_keys_stay_with_the_player_when_the_list_is_covered(start):
    window = start((1366, 768))
    page = window.roster_page
    window.tabs.setCurrentWidget(page)
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    page.show_hero("sample:1")
    page.table.setFocus()
    window.resize(1000, 640)
    settle(window)
    assert QApplication.focusWidget() is page.panel.close_button


@pytest.mark.parametrize("width", [861, 864, 900, 1000])
def test_every_page_stays_in_view_on_an_upright_monitor_at_125_percent(start, width):
    window = start((width, 1200))
    window.resize(width, 1200)
    settle(window)
    bar = window.tabs.tabBar()
    assert window.width() == width and bar.sizeHint().width() <= bar.width()
    assert window.tabs.tabBar().tabRect(bar.count() - 1).right() <= bar.width()


def test_a_half_window_keeps_rows_in_view_above_the_details(start):
    window, page = shaped(start, (960, 1040), "roster_page")
    window.data_notice.hide()  # the notice about sample data would take height away
    page.show_hero("sample:1")
    tall = QImage(385, 580, QImage.Format.Format_ARGB32)
    tall.fill(Qt.GlobalColor.red)
    page.panel.portrait.set_image(tall)  # as a real hero's picture
    page.panel.tabs.setCurrentWidget(page.panel.portrait)
    settle(window)
    page.panel.tabs.setCurrentIndex(0)
    window.resize(960, 1039)
    settle(window)
    assert page.form is Form.PORTRAIT and page.list.isVisible() and page.panel.isVisible()
    assert page.table.viewport().height() >= 5 * page.table.rowHeight(0)
    assert page.panel.height() >= 300


# Narrow windows: half a 1920 screen at 150% scaling is 640 wide


def overlaps(parts, page):
    boxes = [QRect(part.mapTo(page, QPoint(0, 0)), part.size()) for part in parts]
    return [(a, b) for n, a in enumerate(boxes) for b in boxes[n + 1:] if a.intersects(b)]


@pytest.mark.parametrize("size", [(640, 672), (640, 1040), (720, 1240)])
def test_every_page_fits_a_narrow_window(start, size):
    window = start(size)
    window.data_notice.hide()  # about sample data, which no player sees
    window.draft_page.enter("sample:1")
    for index in range(window.tabs.count()):
        window.tabs.setCurrentIndex(index)
        settle(window)
        name, page = window.tabs.tabText(index), window.tabs.widget(index)
        assert window.width() == size[0], name
        assert page.minimumSizeHint().width() <= page.width(), name
        for area in page.findChildren(QAbstractScrollArea):
            if area.isVisible():
                assert area.horizontalScrollBar().maximum() == 0, (name, area)
    bar = window.tabs.tabBar()
    assert bar.sizeHint().width() <= bar.width()  # no page is scrolled out of the tabs
    for control in (window.profiles, window.delete_button, window.report_button):
        assert control.isVisible()
        assert control.mapTo(window, QPoint(control.width(), 0)).x() <= size[0]


@pytest.mark.parametrize("size", [(640, 672), (640, 1040), (720, 1240)])
def test_both_teams_the_search_and_the_advice_stay_in_view_when_narrow(start, size):
    window = start(size)
    window.data_notice.hide()
    page = window.draft_page
    window.tabs.setCurrentWidget(page)
    page.enter("sample:1")
    settle(window)
    teams = list(page._panels.values())
    for part in (*teams, page.search, page.grid, page.panel, page.undo_button, page.track):
        assert part.isVisible()
        right = part.mapTo(window, QPoint(part.width(), 0)).x()
        assert right <= size[0], part
    assert not overlaps([*teams, page.centre], page)
    assert not overlaps([page.search, page.element_filter, page.class_filter, page.grid], page)
    assert not overlaps([*page.first.values(), page.league, page.undo_button, page.step], page)
    if size[1] > 900:  # high enough: no team needs scrolling
        for panel in teams:
            area = panel.findChild(QScrollArea)
            assert area.verticalScrollBar().maximum() == 0


def test_a_narrow_high_window_gives_every_suggestion_a_line(start):
    window = start((640, 1040))
    window.tabs.setCurrentWidget(window.draft_page)
    settle(window)
    panel = window.draft_page.panel
    assert panel._stacked and all(card.low for card in panel.cards)
    assert panel._cards.direction() == QBoxLayout.Direction.TopToBottom
    window.resize(640, 672)
    settle(window)
    assert not panel._stacked
    window.resize(1366, 768)
    settle(window)
    assert not panel._stacked and not any(card.low for card in panel.cards)


def test_the_usual_arrangement_returns_in_a_wider_window(start):
    window = start((640, 1040))
    page = window.draft_page
    window.tabs.setCurrentWidget(page)
    page.enter("sample:1")
    settle(window)
    assert page._narrow and window._tools_above
    window.resize(1366, 768)
    settle(window)
    assert not page._narrow and not window._tools_above
    assert window.tabs.cornerWidget(Qt.Corner.TopRightCorner) is not None
    assert page._bar.indexOf(page._turn) == 4
    assert page.element_filter.parentWidget().y() < page.grid.mapTo(page.centre, QPoint()).y()


def test_the_window_is_brought_back_onto_the_screen(start):
    window = start((1260, 760))
    room = window.screen().availableGeometry()
    window.resize(2000, 1500)
    window.move(room.right() - 100, room.bottom() - 100)  # as after a monitor is unplugged
    keep_on_screen(window)
    settle(window)
    frame = window.frameGeometry()
    assert frame.width() <= max(room.width(), window.minimumWidth()) + 1
    assert frame.left() >= room.left() and frame.top() >= room.top()
    assert frame.right() <= room.right() + 1 or window.width() == window.minimumWidth()
