"""The practice draft in Live. Invented heroes only."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

import coach_world as world
from draftiqe7.db.database import open_database
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.draft.state import Kind, Side
from draftiqe7.roster import Readiness
from draftiqe7.ui import motion
from draftiqe7.ui.live_view import Stage
from draftiqe7.ui.main_window import MainWindow


@pytest.fixture(autouse=True)
def still():
    before = motion.mode()
    motion.set_mode(motion.Mode.OFF)
    yield
    motion.set_mode(before)


@pytest.fixture
def window(tmp_path, still):
    connection = open_database(tmp_path / "user.db")
    made = MainWindow(connection, world.CATALOG, tmp_path)
    motion.set_mode(motion.Mode.OFF)  # the window has just read the player's choice
    for number in range(1, 9):
        made._repo.set_readiness(made.current_profile_id(), f"sample:{number}", Readiness.READY)
    made._show_selected()
    made.settings.set("first_steps", "left")
    made.resize(1366, 768)
    made.tabs.setCurrentWidget(made.draft_page)
    made.show()
    QTest.qWait(30)
    yield made
    made.close()
    made.deleteLater()
    connection.close()


def settle(page):
    for _ in range(40):
        QTest.qWait(5)
        if not page.practice.waiting and not page.waiting:
            return
    raise AssertionError("the opponent did not stop")


def my_step(page):
    """Take the first hero this side may take."""
    target = page.target
    pool = page.draft.picks(Side.THEIRS) if target.kind is Kind.FINAL_BAN else sorted(page._heroes)
    assert page.enter(page.draft.legal(target.kind, Side.MINE, pool)[0])
    settle(page)


def through(page):
    while not page.draft.finished:
        my_step(page)


def stored(window):
    drafts = DraftRepository(window._connection)
    profile = window.current_profile_id()
    return drafts.running(profile), len(drafts.history(profile))


def test_practice_asks_only_who_picks_first_and_saves_nothing(window):
    page = window.draft_page
    page.live.practice_button.click()
    assert page.live.stage is Stage.PRACTICE and page.live.banner.isVisible()
    assert page.live.step.title == "WHO PICKS FIRST?"
    page.live.start.buttons[Side.THEIRS].click()
    settle(page)
    assert page.draft.first is Side.THEIRS and not page.rule_open and not page.first_pick_open
    through(page)
    assert page.live.stage is Stage.END and page.live.banner.isVisible()
    assert page.live.again_button.isVisible() and page.live.done_button.isVisible()
    assert not any(button.isVisible() for button in page.live.results.values())
    assert stored(window) == (None, 0)
    page.live.again_button.click()
    assert page.live.stage is Stage.PRACTICE and not page.draft.actions
    page.live.banner.stop_button.click()
    assert not page.practice.on and not page.live.banner.isVisible()
    assert stored(window) == (None, 0)


def test_the_other_side_moves_one_step_at_a_time_and_cannot_be_played_for(window):
    page = window.draft_page
    page.practice.start()
    page.practice.begin(Side.THEIRS)
    my_step(page)
    my_step(page)  # both of my pre-bans; their two and their first pick follow
    assert [a.side for a in page.draft.actions[2:5]] == [Side.THEIRS] * 3
    motion.set_mode(motion.Mode.ON)
    page.enter(page.draft.legal(Kind.PICK, Side.MINE, sorted(page._heroes))[0])
    page.enter(page.draft.legal(Kind.PICK, Side.MINE, sorted(page._heroes))[0])
    count = len(page.draft.actions)
    assert page.practice.waiting and not page.search.isVisible()
    assert not page.enter("sample:9") and len(page.draft.actions) == count
    assert page.live.step.hint == "The practice opponent is choosing."
    QTest.qWait(1000)
    assert len(page.draft.actions) == count + 1


def test_undo_takes_the_answer_back_with_the_players_step(window):
    page = window.draft_page
    page.practice.start()
    page.practice.begin(Side.MINE)
    assert not page.live.undo_button.isEnabled()
    my_step(page)
    my_step(page)
    my_step(page)  # my first pick, and their two
    assert len(page.draft.actions) == 7
    page.live.undo_button.click()
    settle(page)
    assert len(page.draft.actions) == 4 and page.target.side is Side.MINE


def test_a_running_draft_is_put_aside_and_comes_back(window):
    page = window.draft_page
    page.enter("sample:9")
    before, row = page.draft, stored(window)
    page.live.practice_button.click()
    page.practice.begin(Side.MINE)
    through(page)
    assert stored(window) == row
    page.live.done_button.click()
    assert page.draft == before and stored(window) == row


def test_closing_in_the_middle_loses_nothing(window):
    page = window.draft_page
    page.enter("sample:9")
    row = stored(window)
    page.practice.start()
    page.practice.begin(Side.MINE)
    my_step(page)
    page.hide()
    assert stored(window) == row
    page.show_profile(window.current_profile_id())  # what a new start does
    assert not page.practice.on and [a.hero for a in page.draft.actions] == ["sample:9"]


def test_too_few_ready_heroes_are_said_and_all_owned_ones_can_be_used(window):
    page, profile = window.draft_page, window.current_profile_id()
    for number in range(3, 9):
        window._repo.set_readiness(profile, f"sample:{number}", Readiness.IN_PROGRESS)
    page.roster_changed()
    page.practice.start()
    assert "3 more Ready heroes are needed" in page.live.start.short.text()
    page.practice.begin(Side.MINE)
    assert page.practice.all_heroes and "also those not Ready" in page.live.banner.accessibleName()
    assert len(page.practice.roster()) == 8


def test_the_keys_answer_who_picks_first(window):
    page = window.draft_page
    page.practice.start()
    page.live.setFocus()
    QTest.keyClick(page.live, Qt.Key.Key_M)
    assert page.practice.started and page.draft.first is Side.MINE
    for button in (page.live.banner.stop_button, *page.live.start.buttons.values()):
        assert button.accessibleName()


@pytest.mark.parametrize("size", [(640, 1040), (1000, 640), (1366, 768), (1080, 1880)])
def test_practice_fits_the_window(window, size):
    window.resize(*size)
    page = window.draft_page
    page.practice.start()
    for go in (lambda: None, lambda: page.practice.begin(Side.MINE), lambda: through(page)):
        go()
        QTest.qWait(40)
        assert window.minimumSizeHint().width() <= size[0]
        assert window.minimumSizeHint().height() <= size[1]
        assert (window.width(), window.height()) == size


def test_opening_mock_battle_ends_practice_so_that_it_finds_the_real_draft(window):
    page = window.draft_page
    page.enter("sample:9")
    page.practice.start()
    page.practice.begin(Side.MINE)
    window.tabs.setCurrentWidget(window.mock_page)
    assert not page.practice.on and [a.hero for a in page.draft.actions] == ["sample:9"]
    assert "Another draft is open" in window.mock_page.why_not.text()
