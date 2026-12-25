"""One evening with the app: every part is used, and each reaches the others.

An invented game with invented entries. Nothing here touches the network.
"""

import json
from functools import partial

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import coach_world as world
from draftiqe7.db.database import open_database
from draftiqe7.draft.state import Kind, Side
from draftiqe7.knowledge.book import open_book
from draftiqe7.roster import Readiness
from draftiqe7.ui import main_window
from draftiqe7.ui.controls import Button
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.match import Mode
from test_knowledge import entry, file

COUNTER = entry("counter-a", heroes=(1,), against=(2,))
SYNERGY = entry("synergy-b", heroes=(1, 3))


@pytest.fixture
def start(tmp_path, monkeypatch):
    texts = tmp_path / "entries.json"
    texts.write_text(json.dumps(file(COUNTER, SYNERGY)), encoding="utf-8")
    monkeypatch.setattr(main_window, "open_book", partial(open_book, path=texts))
    opened = []

    def _start():
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, world.CATALOG, tmp_path)
        window.show()
        opened.append((window, connection))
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


def type_heroes(page, *numbers):
    for number in numbers:
        QTest.keyClicks(page.search, f"{number:02}")
        QTest.keyClick(page.search, Qt.Key.Key_Return)


def advice(page):
    QTest.qWait(30)  # it is worked out after the entered hero is on the screen
    return page.advice


def suggested(page):
    return [s.hero for s in advice(page).suggestions]


def mark_ready(window, *numbers):
    for number in numbers:
        window._repo.set_readiness(window.current_profile_id(), f"sample:{number}",
                                   Readiness.READY)
    window.roster_page.changed.emit()


def to_the_draft(window):
    """The player's way: Home, the gold button, and the first time the mode."""
    if window.match.isVisible():
        window.match.leave_button.click()
    window.tabs.setCurrentWidget(window.home)
    window.home.start_button.click()
    if window.home.asking:
        window.home.choices[Mode.WORLD_ARENA].click()
    assert window.shown_page() is window.draft_page


def approve_everything(window):
    if window.match.isVisible():
        window.match.leave_button.click()
    window.tabs.setCurrentWidget(window.settings_page)
    window.settings_page.advanced.click()
    window.settings_page.heads["Check entries"].click()
    window.settings_page.sections["Check entries"].findChild(Button).click()
    QApplication.processEvents()
    for _ in range(2):
        QTest.mouseClick(window.library_page.review.approve, Qt.MouseButton.LeftButton)


def test_roster_review_draft_advice_history_and_restart(start):
    window = start()
    draft = window.draft_page
    to_the_draft(window)
    assert not suggested(draft)  # no hero is marked, so nothing is suggested
    mark_ready(window, 1, 3, 5)
    type_heroes(draft, 37, 38, 39, 40)
    draft.set_first(Side.THEIRS)
    type_heroes(draft, 2)
    assert not suggested(draft)  # ready heroes, but nobody has reviewed the counter

    approve_everything(window)
    to_the_draft(window)
    assert suggested(draft)[0] == "sample:1"  # answers their hero 2, and is owned and ready
    type_heroes(draft, 1)
    assert "sample:1" not in suggested(draft)
    assert suggested(draft)[0] == "sample:3"  # goes well with hero 1

    window._repo.set_unavailable(window.current_profile_id(), "sample:3", True)
    window.roster_page.changed.emit()
    assert "sample:3" not in suggested(draft)

    type_heroes(draft, 5, *range(10, 17))
    assert draft.draft.turn().kind is Kind.FINAL_BAN
    type_heroes(draft, draft_number(draft.draft.picks(Side.THEIRS)[0]),
                draft_number(draft.draft.picks(Side.MINE)[0]))
    draft.results["won"].click()
    draft.end_draft()
    kept = draft._drafts.history(window.current_profile_id())
    assert len(kept) == 1 and kept[0].result == "won"

    start.close()
    window = start()  # everything is as it was
    draft = window.draft_page
    assert draft._drafts.history(window.current_profile_id()) == kept
    to_the_draft(window)
    draft.set_first(Side.THEIRS)
    type_heroes(draft, 37, 38, 39, 40, 2)
    assert suggested(draft)[0] == "sample:1"


def draft_number(hero_id):
    return int(hero_id.split(":")[1])


def test_playstyle_and_profile_keep_to_themselves(start):
    window = start()
    mark_ready(window, 1)
    approve_everything(window)
    first = window.current_profile_id()
    window.create_profile("Second")
    draft = window.draft_page
    to_the_draft(window)
    type_heroes(draft, 37, 38, 39, 40)
    assert not suggested(draft)  # the second profile owns nobody
    window.profiles.setCurrentIndex(window.profiles.findData(first))
    assert not draft.draft.actions


def test_remarks_lead_to_where_something_can_be_done(start):
    window = start()
    for where, page in ((main_window.Go.ROSTER, window.heroes_page),
                        (main_window.Go.STATISTICS, window.stats_page),
                        (main_window.Go.REVIEW, window.library_page)):
        window.draft_page.go.emit(where)
        assert window.shown_page() is page
    QApplication.processEvents()
    assert window.library_page.reviewing and window._busy()  # no update under a review


def test_new_hero_data_reaches_every_screen(start):
    window = start()
    mark_ready(window, 1)
    old = [page for _, page in window.every_page()]
    window.use_catalog(world.CATALOG)
    assert window.library_page not in old and window.draft_page not in old
    approve_everything(window)
    draft = window.draft_page
    to_the_draft(window)
    draft.set_first(Side.THEIRS)
    type_heroes(draft, 37, 38, 39, 40, 2)
    assert suggested(draft) == ["sample:1"]


def test_a_picture_for_a_report_hides_the_owners_notes(start):
    window = start()
    window.show_page(window.library_page)
    window.library_page.open_review()
    QApplication.processEvents()
    hidden = window.library_page.private()
    assert hidden and all(part.isVisibleTo(window) for part in hidden[:1])
    corner = hidden[0].mapTo(window, hidden[0].rect().center())
    assert window.screenshot().toImage().pixelColor(corner).name() == "#808080"
