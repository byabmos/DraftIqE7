"""Movement must never get in the way, and must stop when Windows asks for that."""

import sys
import time

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyle, QWidget

from draftiqe7.draft.state import Kind, Side
from draftiqe7.roster import Playstyle
from draftiqe7.ui import motion
from draftiqe7.ui.controls import Button, Notice
from draftiqe7.ui.motion import Blend, _Curtain, mix, reveal
from test_visuals import open_window  # noqa: F401  (a fixture)

MINE, THEIRS = Side.MINE, Side.THEIRS


# As the module defines it, before conftest.py replaces it for the tests.
ASK_THE_SYSTEM = motion._system_allows


@pytest.fixture(params=["switch", "Windows setting"])
def still(request, monkeypatch):
    if request.param == "switch":
        monkeypatch.setenv(motion.REDUCED, "1")
    else:
        monkeypatch.setattr(motion, "_system_allows", lambda: False)


def running(window):
    return [b for b in window.findChildren(Blend) if b.state() == Blend.State.Running]


def settle(window, limit=3):
    until = time.monotonic() + limit
    while running(window) and time.monotonic() < until:
        QTest.qWait(20)


def fill(page, last=16):
    for number in range(1, min(last, 14) + 1):
        page.enter(f"sample:{number}")
    if last > 14:
        page.enter(page.draft.picks(THEIRS)[0])
        page.enter(page.draft.picks(MINE)[0])


def test_every_screen_and_state_is_drawn_without_an_error(open_window, capfd):  # noqa: F811
    """Errors while drawing are only printed by Qt, so the output is checked."""
    window = open_window()
    page = window.draft_page
    for size in ((1000, 640), (1700, 950)):
        window.resize(*size)
        for step in (0, 5, 14, 16):
            while page.draft.actions:
                page.undo()
            fill(page, step)
            for wait in (0, 60, 500):  # at the start, in the middle and at the end
                QTest.qWait(wait)
                window.grab()
        page.choose_slot(Kind.PICK, MINE, 1)
        page.search.setText("Hero 1")
        page.grid.hover.move(1)
        window.grab()
        page.search.setText("nothing")
        window.grab()
        page.message.say("A long message", "error")
        window.toast.say("Kept")
        window.grab()
        window.tabs.setCurrentWidget(window.roster_page)
        window.roster_page.show_hero("sample:1")
        window.roster_page.show_hero("sample:2")
        window.grab()
        window.roster_page.search.setText("nothing")
        window.grab()
        window.roster_page.search.clear()
        window.care.start_first("style")
        window.care.start.styles.boxes[Playstyle.CONTROL].click()
        window.grab()
        window.care.leave_first_steps()
        window.tabs.setCurrentWidget(page)
    page.end_draft()
    for dialog in (page.history_dialog(), window.report_dialog()):
        dialog.show()
        dialog.grab()
        dialog.close()
    output = capfd.readouterr()
    assert "Error" not in output.err and "Traceback" not in output.err


def test_app_state_never_waits_for_a_movement(open_window):  # noqa: F811
    page = open_window().draft_page
    for number in range(1, 8):  # as fast as the computer allows
        QTest.keyClicks(page.search, f"Hero {number}")
        QTest.keyClick(page.search, Qt.Key.Key_Return)
        assert len(page.draft.actions) == number
    assert running(page)
    for left in range(6, -1, -1):
        QTest.keyClick(page.search, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        assert len(page.draft.actions) == left


def test_every_movement_ends(open_window):  # noqa: F811
    window = open_window()
    fill(window.draft_page)
    settle(window)
    assert not running(window)
    card = window.draft_page.slots[Kind.PICK, THEIRS, 0]
    assert (card._enter.value, card._ban.value) == (1, 1)


def test_nothing_moves_when_reduced_motion_is_set(open_window, still):  # noqa: F811
    window = open_window()
    page = window.draft_page
    fill(page)
    window.tabs.setCurrentWidget(window.roster_page)
    window.roster_page.show_hero("sample:3")
    assert not running(window) and not window.findChildren(_Curtain)
    card = page.slots[Kind.PICK, THEIRS, 0]
    assert card._ban.value == 1 and page.lineup._come.value == 1
    assert not QApplication.isEffectEnabled(Qt.UIEffect.UI_AnimateCombo)


def test_drafting_by_keyboard_is_the_same_without_movement(open_window, still):  # noqa: F811
    window = open_window()
    page = window.draft_page
    for number in range(1, 15):
        QTest.keyClicks(page.search, f"Hero {number}")
        QTest.keyClick(page.search, Qt.Key.Key_Return)
        assert len(page.draft.actions) == number and not running(window)
    card = page.slots[Kind.PICK, MINE, 0]
    assert card._enter.value == 1 and card.name in card.accessibleName()
    assert page.slots[Kind.FINAL_BAN, MINE, 0]._chosen.value == 1  # where to go next
    QTest.keyClick(page.search, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert len(page.draft.actions) == 13


@pytest.mark.skipif(sys.platform != "win32", reason="asks Windows itself")
def test_windows_really_answers():
    """Whatever this PC is set to, the call works and the app reads the same."""
    import ctypes

    allowed = ctypes.c_int(7)
    assert ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(allowed), 0)
    assert allowed.value in (0, 1)
    assert ASK_THE_SYSTEM() == bool(allowed.value)


def test_windows_setting_is_respected(monkeypatch):
    monkeypatch.setattr(motion, "_checked", (-10.0, True))
    monkeypatch.setattr(motion, "_system_allows", lambda: False)
    assert not motion.enabled()
    monkeypatch.setattr(motion, "_checked", (-10.0, True))

    def broken():
        raise OSError

    monkeypatch.setattr(motion, "_system_allows", broken)
    assert motion.enabled()


def test_curtain_takes_no_clicks_or_keys_and_goes_away(open_window):  # noqa: F811
    window = open_window()
    page = window.draft_page
    curtain = reveal(page)
    assert curtain.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    assert curtain.focusPolicy() == Qt.FocusPolicy.NoFocus
    QTest.keyClicks(page.search, "Hero 1")
    assert page.search.text() == "Hero 1"
    place = page.undo_button.mapTo(window, page.undo_button.rect().center())
    assert window.childAt(place) is page.undo_button
    until = time.monotonic() + 3
    while time.monotonic() < until and window.findChildren(_Curtain):
        QTest.qWait(20)
    assert not window.findChildren(_Curtain)


def test_blend_starts_again_from_where_it_is():
    owner = QWidget()
    owner.show()
    blend = Blend(owner, ms=2000)  # long, so that a slow PC still sees the middle of it
    blend.to(1)
    QTest.qWait(60)
    middle = blend.value
    assert 0 < middle < 1
    blend.to(0)
    assert blend.value <= middle + 0.01  # no jump
    owner.hide()
    blend.to(1)
    assert blend.value == 1  # nobody sees it, so it does not move
    owner.deleteLater()


def test_buttons_show_their_state_and_work_by_keyboard():
    button, pressed = Button("Won", checkable=True), []
    button.clicked.connect(lambda: pressed.append(1))
    button.show()
    before = button.grab().toImage()
    button.setFocus()
    QTest.keyClick(button, Qt.Key.Key_Space)
    QTest.qWait(300)
    assert pressed and button.isChecked()
    assert button.grab().toImage() != before
    button.blockSignals(True)  # as when a page is filled
    button.setChecked(False)
    button.blockSignals(False)
    button.grab()
    assert button._on.value == 0
    button.deleteLater()


def test_messages_change_their_kind(open_window):  # noqa: F811
    notice = Notice()
    notice.say("One", "warning")
    assert notice.text() == "One" and notice.isVisible()
    notice.close()
    icons = {QApplication.style().standardIcon(kind).pixmap(32, 32).toImage().pixelColor(4, 16).name()
             for kind in (QStyle.StandardPixmap.SP_MessageBoxQuestion,
                          QStyle.StandardPixmap.SP_MessageBoxCritical)}
    assert len(icons) == 2


def test_colours_mix_in_order():
    black, white = QColor("black"), QColor("white")
    assert mix(black, white, 0) == black and mix(black, white, 1) == white
    assert 120 < mix(black, white, 0.5).red() < 135


def test_hovering_lights_only_what_is_under_the_mouse(open_window):  # noqa: F811
    window = open_window()
    grid = window.draft_page.grid
    grid.hover.move(2)
    settle(window)
    assert [grid.hover.light(row) for row in range(4)] == [0, 0, 1, 0]
    window.draft_page.search.setText("Hero 1")  # a new list forgets the old rows
    assert grid.hover.row == -1
