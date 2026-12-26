"""The "Why?" of a draft, the questions after it, and those from My drafts, on the screen."""

import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

import coach_world as world
from draftiqe7 import edition
from draftiqe7.asking.told import Reply, told_in, with_told
from draftiqe7.db.database import open_database
from draftiqe7.draft.state import Kind, Side
from draftiqe7.report.file import load
from draftiqe7.roster import Readiness
from draftiqe7.ui.asking import AskDialog
from draftiqe7.ui.draft_page import DraftPage
from draftiqe7.ui.live_view import Stage
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.match import Mode
from draftiqe7.ui.report_dialog import ReportDialog


@pytest.fixture
def open_window(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(edition, "_current", edition.Edition.TESTER)
    monkeypatch.setattr(DraftPage, "live_first", True)
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *args, **more: QMessageBox.StandardButton.Yes)

    def _open(size=(1366, 768), heroes=40):
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, world.CATALOG, tmp_path)
        profile = window.current_profile_id()
        for number in range(1, heroes + 1):
            window._repo.set_readiness(profile, f"sample:{number}", Readiness.READY)
        window._show_selected()
        window.draft_page.use_statistics(world.matches(tmp_path))  # so that somebody is suggested
        window.resize(*size)
        window.show()
        window.play(Mode.WORLD_ARENA)
        QTest.qWait(30)
        opened.append((window, connection))
        return window

    yield _open
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


def go(window, own=(), until=None):
    """Play the draft; `own`: at which own picks (from 1) somebody not suggested is taken."""
    page = window.draft_page
    page.answer_first(Side.MINE)
    mine = 0
    while (target := page.target) is not None:
        assert page.advice is not None
        page.thinking.wait()
        QApplication.processEvents()
        listed = page.live.shown_heroes if target.side is Side.MINE else []
        used = {action.hero for action in page.draft.actions}
        free = [f"sample:{n}" for n in range(40, 0, -1)
                if f"sample:{n}" not in used and f"sample:{n}" not in listed]
        if target.kind is Kind.PICK and target.side is Side.MINE:
            mine += 1
            hero = free[0] if mine in own else listed[0]
            page.enter(hero)
            if mine == until:
                return page
        elif target.kind is Kind.FINAL_BAN:
            page.enter(listed[0] if listed else page.draft.picks(target.side.other)[-1])
        else:
            page.enter(listed[0] if listed else free[-1])
    assert page.advice is not None
    QApplication.processEvents()
    return page


def stored(page):
    return page._drafts.running(page._profile_id)


def test_the_chip_comes_after_an_own_way_only_and_moves_nothing(open_window):
    window = open_window()
    page = go(window, own=(), until=1)
    live = page.live
    assert not live.why_button.isVisible()
    page.undo()
    before = [part.geometry() for part in (live.band, live.rules_button, live.details_button)]
    page = go(window, own=(1,), until=1)
    assert live.why_button.isVisible() and not live.why_panel.isVisible()  # never by itself
    QTest.qWait(20)
    assert [part.geometry() for part in (
        live.band, live.rules_button, live.details_button)] == before
    assert QApplication.focusWidget() is page.search  # typing goes on
    page.enter("sample:30")  # ignored: the draft goes on
    assert live.why_button.isVisible()  # it is still my newest pick
    assert not page.told.replies


def test_a_reason_during_the_draft_is_one_tap_and_goes_when_the_draft_goes_on(open_window):
    window = open_window()
    page = go(window, own=(1,), until=1)
    live = page.live
    live.why_button.click()
    panel = live.why_panel
    assert panel.isVisible() and "Why?" in panel.ask.text
    area = QRect(panel.pos(), panel.size())
    QTest.qWait(20)
    for button in panel.buttons.values():
        assert button.isVisible() and area.height() > 70
    for needed in (page.search, page.finding, live.undo_button):
        assert not area.intersects(QRect(needed.mapTo(live, QPoint(0, 0)), needed.size()))
    assert QApplication.focusWidget() is page.search
    page.enter("sample:30")
    assert not panel.isVisible() and live.why_button.isVisible()
    live.why_button.click()
    panel.buttons["know"].click()
    assert not panel.isVisible() and not live.why_button.isVisible()
    assert page.told.replies["why/4"].choice == "know"
    assert told_in(stored(page).record).replies["why/4"].choice == "know"
    page.undo()
    page.undo()  # the pick itself is gone, and its reason with it
    assert not told_in(stored(page).record).replies


def test_answers_their_hero_asks_whom(open_window):
    page = go(open_window(), own=(2,), until=2)
    live = page.live
    live.why_button.click()
    live.why_panel.buttons["answers"].click()
    theirs = page.draft.picks(Side.THEIRS)
    assert live.why_panel.isVisible() and set(live.why_panel.buttons) == set(theirs)
    live.why_panel.buttons[theirs[1]].click()
    reply = page.told.replies["why/7"]
    assert (reply.choice, reply.hero) == ("answers", theirs[1])


def test_after_a_loss_the_questions_come_one_at_a_time(open_window):
    page = go(open_window(), own=(1, 4))
    live = page.live
    assert live.stage is Stage.END and not live.card.isVisible()  # first the plan, and Won, Lost
    live.results["lost"].click()
    card = live.card
    assert card.isVisible() and not live.after.isVisible() and live.next_button.isVisible()
    assert len(card.asks) == 7 and card.count.text() == "7 SHORT QUESTIONS"
    assert live.title.text() == "WHAT DO YOU SAY?"
    asked = []
    while card.ask is not None:
        asked.append(card.ask.id)
        if card.ask.id == "missing":
            card.search.setText("Sample Hero 33")
            QTest.keyClick(card.search, Qt.Key.Key_Return)
        elif card.ask.id == "decided":
            card.words.setText("their speed")
            card.buttons["speed"].click()
        elif len(asked) == 2:
            card.skip_button.click()
        else:
            next(iter(card.buttons.values())).click()
            if card.buttons and card.ask is not None and card.ask.id == asked[-1]:
                next(iter(card.buttons.values())).click()  # whom?
    assert len(asked) == len(set(asked)) == 7 and sum(key.startswith("why/") for key in asked) == 2
    assert not card.isVisible() and live.after.isVisible()  # then what was there before
    told = told_in(stored(page).record)
    assert told.replies["decided"].words == "their speed"
    assert set(told.replies) == set(asked) and told.replies[asked[1]].skipped


def test_words_can_be_added_to_the_last_answer(open_window):
    page = go(open_window(), own=(1,))
    page._set_result("lost")
    card = page.live.card
    first = card.ask.id
    card.buttons["feeling"].click()
    assert card.again_button.isVisible() and card.ask.id != first
    card.again_button.click()
    assert card.ask.id == first and card.buttons["feeling"].isChecked()
    card.words.setText("she never fails me")
    card.next_button.click()
    assert card.ask.id != first
    assert page.told.replies[first].choice == "feeling"
    assert page.told.replies[first].words == "she never fails me"


def test_places_are_put_right_by_tapping_two(open_window):
    page = go(open_window(), own=())
    page._set_result("won")
    card = page.live.card
    ask = next(one for one in every_ask(page) if one.id == "places")
    card.show_asks([ask])
    before = [hero for _, hero in ask.places]
    card._spots[0].click()
    card._spots[3].click()
    card.buttons["like this"].click()
    places = page.told.replies["places"].places
    assert [hero for _, hero in places] == [before[3], before[1], before[2], before[0]]
    assert [spot for spot, _ in places] == ["front", "top", "bottom", "back"]


def every_ask(page):
    from draftiqe7.asking.after import every
    return every(page.draft, page.told, page._result(), page._name).values()


def test_enough_ends_them_for_today_and_my_drafts_has_them_later(open_window, monkeypatch):
    window = open_window()
    page = go(window, own=(1,))
    page._set_result("lost")
    page.live.card.enough_button.click()
    assert not page.live.card.isVisible() and page.live.after.isVisible()
    page.end_draft()
    page = go(window, own=(1,), until=1)
    assert not page.live.why_button.isVisible()  # nor the chip
    dialogs = []

    def answer(dialog):
        dialogs.append(dialog.card.ask.id)
        dialog.card.buttons["know"].click()

    monkeypatch.setattr(AskDialog, "exec", answer)
    history = page.history_dialog()
    history.table.selectRow(0)
    assert history.ask_button.isVisibleTo(history)
    history.ask_button.click()
    record = page._drafts.history(page._profile_id)[0].record
    assert dialogs == ["why/4"] and told_in(record).replies["why/4"].choice == "know"
    history.ask_button.click()
    assert dialogs[1] != "why/4"  # not the same again


def test_a_restart_keeps_the_open_questions(open_window):
    window = open_window()
    page = go(window, own=(1,))
    page._set_result("lost")
    page.live.card.buttons["know"].click()
    left = [ask.id for ask in page.live.card.asks]
    window.close()
    page = open_window().draft_page
    assert [ask.id for ask in page.live.card.asks] == left


def test_the_honest_word_is_said_once_and_before_the_first_step(open_window):
    window = open_window()
    live = window.draft_page.live
    assert not window.draft_page.draft.actions and live.own_way.isVisible()
    assert "not good enough yet" in live.own_way_text.text()
    live.own_way_button.click()
    assert not live.own_way.isVisible()
    window.draft_page.live.refresh()
    assert not live.own_way.isVisible()


def test_the_normal_edition_asks_only_when_switched_on(open_window, monkeypatch):
    monkeypatch.setattr(edition, "_current", edition.Edition.NORMAL)
    window = open_window()
    page = go(window, own=(1,), until=1)
    assert not page.live.why_button.isVisible() and page.history_dialog().ask_button.isHidden()
    line = window.settings_page.lines["Ask me after a draft"]
    assert line.buttons[False].isChecked()
    line.buttons[True].click()
    assert page.live.why_button.isVisibleTo(page.live)
    assert not page.history_dialog().ask_button.isHidden()
    line.buttons[False].click()
    assert not page.live.why_button.isVisibleTo(page.live)


def test_practice_asks_nothing(open_window):
    window = open_window()
    page = window.draft_page
    page.practice.start()
    page.practice.begin(Side.MINE)
    page.enter("sample:40")
    assert not page.told and page.last_way is None and page.questions() == []


@pytest.mark.parametrize("size", [(1366, 768), (640, 1040), (1080, 1880)])
def test_the_card_fits(open_window, size):
    page = go(open_window(size), own=(1, 4))
    page._set_result("lost")
    QTest.qWait(40)
    card, live = page.live.card, page.live
    for _ in range(7):
        area = QRect(card.mapTo(live, QPoint(0, 0)), card.size())
        assert live.rect().contains(area) and card.height() > 150
        for button in (card.skip_button, card.enough_button):
            assert card.rect().contains(QRect(button.mapTo(card, QPoint(0, 0)), button.size()))
        card.skip_button.click()
        QTest.qWait(10)


def finish(window, result, own=(1,)):
    page = go(window, own=own)
    page._set_result(result)
    while page.live.card.ask is not None:
        page.live.card.words.setText("because")
        page.live.card.next_button.click()
    page.end_draft()
    return page


def made(dialog):
    for _ in range(300):
        QTest.qWait(20)
        if dialog.file is not None:
            return dialog.file
    raise AssertionError("The file was not written down")


def test_one_file_with_all_drafts_and_answers(open_window, tmp_path, monkeypatch):
    window = open_window()
    home = window.home
    window.show_page(home)
    home.refresh()
    assert not home.send_button.isVisibleTo(home)
    page = finish(window, "lost")
    finish(window, "won", own=())
    window.library_page.questions.card.buttons["Longer"].click()
    home.refresh()
    assert home.send_button.text() == "Send my drafts and answers (2)"
    files = []

    def exec_(dialog):
        assert dialog.pages.currentIndex() == 2  # it is being written down
        files.append(made(dialog))
        assert dialog.pages.currentIndex() == 1 and not dialog.back_button.isVisibleTo(dialog)
        for part in files[-1].parts:
            assert dialog.previews[part.name].toPlainText() == part.text
        if len(files) == 2:
            dialog.take_out("heroes.txt")
            dialog.save_to(tmp_path / "all.zip")

    monkeypatch.setattr(ReportDialog, "exec", exec_)
    home.send_button.click()
    assert home.send_button.isVisibleTo(home)  # closed without saving: still to be handed on
    home.send_button.click()
    assert not home.send_button.isVisibleTo(home)
    found = load(tmp_path / "all.zip")
    assert found.names == ("report.txt", "about.txt", "draft.txt", "log.txt", "answers.json") or (
        found.names == ("report.txt", "about.txt", "draft.txt", "answers.json"))
    text = {part.name: part.text for part in found.parts}
    assert "2 drafts" in text["report.txt"] and "because" in text["report.txt"]
    assert text["draft.txt"].count("=== The draft of") == 2
    assert "As it stood on the screen." in text["draft.txt"]
    assert "Worked out again" not in text["draft.txt"]
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import collect_reports
    who, drafts, _ = collect_reports.read(tmp_path / "all.zip")
    assert who["years"] == "Longer" and [draft.result for draft in drafts] == ["won", "lost"]
    # Something said later brings the draft back, and only that one.
    stored = page._drafts.history(page._profile_id)[0]
    assert told_in(stored.record).filed
    page._drafts.rewrite(page._profile_id, stored.id, with_told(
        stored.record, told_in(stored.record).with_reply("ban", Reply("same"))))
    home.refresh()
    assert home.send_button.text().endswith("(1)")


def test_home_reminds_once_after_three_drafts_with_answers(open_window):
    window = open_window()
    for strip in window._said:  # Home never reminds while the window itself says something
        strip.hide()
    for _ in range(2):
        finish(window, "lost")
    window.show_page(window.home)
    window.home.refresh()
    assert window.home.reminder.what != "file"
    window.play(Mode.WORLD_ARENA)
    finish(window, "won")
    window.show_page(window.home)
    window.home.refresh()
    assert window.home.reminder.what == "file"
    window.home._put("home_left_file", "1")
    assert window.home.reminder.what != "file"


def test_the_report_sign_leads_to_the_file_with_everything(open_window, monkeypatch):
    window = open_window()
    assert not window.report_dialog().more_button.isVisibleTo(window)
    finish(window, "lost")
    dialog = window.report_dialog()
    assert not dialog.more_button.isHidden()
    asked = []
    monkeypatch.setattr(window, "save_everything", lambda: asked.append(True))
    monkeypatch.setattr(ReportDialog, "exec", lambda one: one.more_button.click())
    window.open_report()
    assert asked == [True]
