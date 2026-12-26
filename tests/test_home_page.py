"""The four pages, the match as a mode, and Home. Invented heroes only."""

import json
from datetime import date

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

import coach_world as world
from draftiqe7.db.arena import ArenaRepository
from draftiqe7.db.database import open_database
from draftiqe7.db.drafts import LOST, WON
from draftiqe7.draft.practice import Figures
from draftiqe7.draft.rules import current_rules
from draftiqe7.draft.state import Action, Draft, Kind, Side
from draftiqe7.draft.choices import next_target
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.ui import home_page, welcome
from draftiqe7.ui.controls import Button
from draftiqe7.ui.draft_page import DraftPage
from draftiqe7.ui.home_page import LAST_MODE, day_words
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.match import Mode

MINE, THEIRS = Side


@pytest.fixture
def start(tmp_path, monkeypatch):
    monkeypatch.setattr(DraftPage, "live_first", True)  # as in the app
    opened = []

    def _start(size=(1366, 768), ready=6, mode=Mode.WORLD_ARENA, before=lambda window: None):
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, world.CATALOG, tmp_path)
        window.data_notice.hide()  # about sample data, which no player sees
        for number in range(1, ready + 1):
            window._repo.set_readiness(window.current_profile_id(), f"sample:{number}",
                                       Readiness.READY)
        if mode is not None:
            window.settings.set(LAST_MODE, mode.value)
        before(window)
        window._show_selected()
        window.resize(*size)
        window.show()
        QApplication.processEvents()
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


def whole(first=MINE, skip=0) -> Draft:
    """A finished draft of invented heroes."""
    draft, free = Draft(current_rules(), first), iter(range(1 + skip, 41))
    while (target := next_target(draft)) is not None:
        hero = (draft.legal(target.kind, target.side, draft.picks(target.side.other))[0]
                if target.kind is Kind.FINAL_BAN else f"sample:{next(free)}")
        draft = draft.add(Action(target.kind, target.side, hero))
    return draft


def keep(window, result, note="", draft=None):
    drafts, profile = window.home._drafts, window.current_profile_id()
    drafts.keep(profile, json.dumps((draft or whole()).to_dict()), result, note)
    drafts.end(profile)
    return drafts.history(profile)[0]


def gold(window):
    return [button for button in window.findChildren(Button, "primary")
            if button.isVisible()]


def answer(home, words):
    next(button for button in home.reminder.findChildren(Button) if button.isVisible()
         and words in (button.text(), button.accessibleName())).click()


# The frame


def test_four_pages_and_no_match_page_among_them(start):
    window = start()
    assert [window.tabs.tabText(n) for n in range(window.tabs.count())] == [
        "Home", "Heroes", "Meta", "Settings"]
    assert window.shown_page() is window.home
    assert window.heroes.pages.currentWidget() is window.heroes_page
    window.show_page(window.meta_page)
    assert [name for name, button in window.meta.buttons.items() if button.isVisible()] == [
        "Overview", "Statistics", "News"]
    window.show_page(window.library_page)  # opened from a hero or for the review
    assert window.meta.buttons["Library"].isVisible()


def test_every_older_page_is_still_reached(start):
    window = start()
    for name, page in window.every_page():
        window.show_page(page)
        assert window.shown_page() is page and page.isVisible(), name
        in_match = page in (window.draft_page, window.mock_page, window.arena_page)
        assert window.tabs.isVisible() is not in_match, name
        assert window.match.isVisible() is in_match, name


def test_the_switch_of_two_works_by_mouse_and_keys_and_shows_the_half_in_view(start):
    window = start()
    window.show_page(window.stats_page)
    button = window.meta.buttons["News"]
    button.click()
    assert window.shown_page() is window.news_page and button.isChecked()
    window.meta.buttons["Statistics"].setFocus()
    QTest.keyClick(window.meta.buttons["Statistics"], Qt.Key.Key_Space)
    assert window.shown_page() is window.stats_page
    window.show_page(window.news_page)
    assert button.isChecked() and not window.meta.buttons["Statistics"].isChecked()


@pytest.mark.parametrize("page", ["home", "heroes_page", "roster_page", "import_page", "meta_page",
                                  "stats_page", "library_page", "settings_page"])
def test_one_gold_button_and_only_one_on_every_page(start, page):
    window = start(before=lambda one: keep(one, WON))
    window.show_page(getattr(window, page))
    QApplication.processEvents()
    assert len(gold(window)) == 1, [button.text() for button in gold(window)]


# A match is a mode


def test_the_first_time_the_gold_button_asks_and_then_it_remembers(start):
    window = start(mode=None)
    home = window.home
    assert home.start_button.text() == "Start" and not home._others.isVisible()
    QTest.keyClick(home.start_button, Qt.Key.Key_Return)
    assert home.asking and not home.start_button.isVisible()
    assert [button.text() for button in home.choices.values()] == [
        "World Arena (RTA)", "Arena", "Mock Battle", "Practice"]
    assert len(gold(window)) == 1
    home.choices[Mode.ARENA].click()
    assert window.shown_page() is window.arena_page and not window.tabs.isVisible()
    window.match.leave_button.click()
    assert window.shown_page() is home and home.start_button.text() == "Start attack"
    start.close()
    home = start(mode=None).home  # after a restart
    assert home.mode is Mode.ARENA and home.start_button.text() == "Start attack"
    assert [mode for mode, button in home.others.items() if button.isVisible()] == [
        Mode.WORLD_ARENA, Mode.MOCK_BATTLE, Mode.PRACTICE]


def test_two_taps_at_most_from_the_start_to_the_first_pre_ban(start):
    window = start()
    window.home.start_button.click()  # the first
    page = window.draft_page
    assert window.shown_page() is page and page.live_on
    if page.rule_open:  # the second, only where the match has a Warfare Rule
        page.live.rules[0].click()
    assert page.target.kind is Kind.PRE_BAN and page.search.isVisible()
    QTest.keyClicks(page.search, "37")
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert len(page.draft.actions) == 1


def test_leave_keeps_the_draft_and_home_leads_back_to_it(start):
    window = start()
    window.home.start_button.click()
    page = window.draft_page
    page.enter("sample:37")
    before = page.draft
    window.match.leave_button.click()
    assert window.shown_page() is window.home and page.draft == before
    assert window.home.start_button.text() == "Back to your draft"
    window.show_page(window.settings_page)
    assert window.start_button.text() == "Back to your draft"
    window.start_button.click()
    assert window.shown_page() is page and page.draft == before
    start.close()
    window = start()  # and after a restart
    assert window.home.start_button.text() == "Back to your draft"


def test_the_keys_leave_a_match_too(start):
    window = start()
    window.home.start_button.click()
    window.activateWindow()
    QTest.keyClick(window.draft_page.search, Qt.Key.Key_Left, Qt.KeyboardModifier.AltModifier)
    assert window.shown_page() is window.home


def test_a_draft_with_its_result_has_ended_when_the_player_leaves(start):
    window = start(before=lambda one: one.home._drafts.keep(
        one.current_profile_id(), json.dumps(whole().to_dict())))
    window.home.start_button.click()
    window.draft_page.live.results[WON].click()
    window.match.leave_button.click()
    assert not window.draft_page.draft.actions
    assert [one.result for one in window.home._seen.history] == [WON]
    assert window.home.start_button.text() == "Start draft"


def test_an_attack_and_a_practice_are_kept_too(start):
    window = start()
    window.play(Mode.ARENA)
    window.arena_page._chosen("sample:9")
    window.match.leave_button.click()
    assert window.home.others[Mode.ARENA].text() == "Back to your attack"
    assert window.home.start_button.text() == "Back to your attack"  # what is open comes first
    window.play(Mode.PRACTICE)
    page = window.draft_page
    assert page.practice.on and window.match.title.text() == "Practice"
    page.practice.begin(MINE)
    window.match.leave_button.click()
    assert page.practice.on and window.home.others[Mode.PRACTICE].text() == "Back to your practice"
    window.play(Mode.WORLD_ARENA)  # the real draft takes the page back
    assert not page.practice.on and window.shown_page() is page


def test_stop_in_practice_leads_home(start):
    window = start(mode=Mode.PRACTICE)
    window.home.start_button.click()
    window.draft_page.live.banner.stop_button.click()
    assert window.shown_page() is window.home and not window.draft_page.practice.on


def test_a_draft_of_another_mode_is_not_ended_without_asking(start, monkeypatch):
    window = start()
    page, asked = window.draft_page, []
    window.play(Mode.WORLD_ARENA)
    page.enter("sample:37")
    window.match.leave()

    def reply(button):
        monkeypatch.setattr(QMessageBox, "question",
                            lambda *a, **k: asked.append(a) or button)

    reply(QMessageBox.StandardButton.No)
    window.home.others[Mode.MOCK_BATTLE].click()
    assert asked and window.shown_page() is window.home and page.draft.actions
    reply(QMessageBox.StandardButton.Yes)
    window.home.others[Mode.MOCK_BATTLE].click()
    assert window.shown_page() is window.mock_page and not page.draft.actions
    assert len(window.home._drafts.history(window.current_profile_id())) == 1  # it is kept


def test_a_round_is_a_match_of_its_own_with_a_way_to_the_score(start):
    window = start(mode=Mode.MOCK_BATTLE)
    window.home.start_button.click()
    window.mock_page.next_button.click()
    assert window.shown_page() is window.draft_page
    assert window.match.title.text() == "Mock Battle"
    window.match.score_button.click()
    assert window.shown_page() is window.mock_page and not window.match.score_button.isVisible()
    window.match.leave()
    assert window.home.start_button.text().startswith("Back to")
    window.home.start_button.click()
    assert window.shown_page() is window.draft_page
    window.match.leave()
    window.home.others[Mode.WORLD_ARENA].click()  # without a step the round makes room
    assert window.draft_page.draft.mock is None


# What Home says


def test_the_line_below_the_button_is_true_and_can_be_changed_there(start):
    window = start(before=lambda one: one._repo.set_playstyles(
        one.current_profile_id(), {Playstyle.CONTROL}))
    home = window.home
    assert home.ready_button.text() == "6 heroes ready"
    assert home.style_button.text() == "Control"
    assert home.league_button.text() == "Which league?"
    menu = home.league_menu()
    next(action for action in menu.actions() if action.text() == "Gold").trigger()
    home.refresh()
    assert home.league_button.text() == "Gold" and window.draft_page.draft.league == "gold"
    menu = window.draft_page.live.style_menu()
    next(action for action in menu.actions() if action.text() == "Standard").trigger()
    home.refresh()
    assert home.style_button.text() == "Standard, Control"
    home.ready_button.click()
    assert window.shown_page() is window.heroes_page


def test_the_last_drafts_with_both_teams_and_how_they_ended(start, monkeypatch):
    window = start(before=lambda one: [keep(one, result, note) for result, note in (
        (WON, ""), (LOST, "Too slow"), (None, ""), (WON, ""))])
    home = window.home
    assert home.all_button.text() == "All 4" and len(home.rows) == 3
    said = [row.accessibleName() for row in home.rows]
    assert said[0].startswith("Won, Today") and said[1].startswith("No result")
    assert "Your team: Sample Hero 05" in said[0] and "(banned)" in said[0]
    assert "Too slow" in said[2]
    opened = []
    monkeypatch.setattr(window.draft_page, "open_history",
                        lambda chosen=None: opened.append(chosen) or False)
    home.rows[0].click()
    home.all_button.click()
    assert opened == [home._seen.history[0].id, None]


def test_the_missing_result_is_asked_once_and_can_be_put_away(start):
    window = start(before=lambda one: keep(one, None, "a note"))
    home = window.home
    assert home.reminder.what == "result" and home.reminder.isVisible()
    answer(home, "Lost")
    (stored,) = home._drafts.history(window.current_profile_id())
    assert (stored.result, stored.note) == (LOST, "a note") and not home.reminder.isVisible()
    keep(window, None)
    home.refresh()
    answer(home, "Do not ask again")
    assert not home.reminder.isVisible()
    home.refresh()
    assert not home.reminder.isVisible()


def test_the_result_of_the_draft_still_open_ends_it(start):
    window = start(before=lambda one: one.home._drafts.keep(
        one.current_profile_id(), json.dumps(whole().to_dict())))
    assert window.home.start_button.text() == "Back to your draft"  # its plan is there
    answer(window.home, "Won")
    assert not window.draft_page.draft.actions
    assert window.home._seen.history[0].result == WON
    assert window.home.start_button.text() == "Start draft"


def test_never_more_than_one_reminder_and_none_beside_a_strip_of_the_window(start):
    window = start(before=lambda one: keep(one, None))
    assert window.home.reminder.isVisible()
    window.crash_notice.show()
    window.home.refresh()
    assert window.speaking and not window.home.reminder.isVisible()


def test_the_unfinished_guide_is_mentioned_and_goes_on_where_it_was(start):
    def left(window):
        window.settings.set(welcome.SETTING, welcome.LEFT)
        window.settings.set(welcome.STEP, welcome.STYLE)

    window = start(before=left)
    assert window.home.reminder.what == "guide"
    answer(window.home, "Go on")
    assert window.care.starting and window.care.start.step == welcome.STYLE


def test_results_of_arena_and_mock_battle_stand_there_only_if_there_are_any(start):
    window = start()
    assert not window.home.elsewhere.isVisible()
    arena = ArenaRepository(window._connection)
    for won in (True, True, False):
        arena.add(window.current_profile_id(), ["a", "b", "c", "d"], ["e", "f", "g", "h"], won)
    window.home.refresh()
    assert window.home.elsewhere.text() == "Arena, this week: 2 won, 1 lost"


def test_one_line_of_news_has_its_place_and_opens_something(start):
    window, opened = start(), []
    assert not window.home.news.isVisible()
    window.home.set_news("A new hero is coming", lambda: opened.append(True))
    assert window.home.news.isVisible()
    window.home.news.click()
    assert opened == [True]
    window.use_catalog(world.CATALOG)  # new hero data makes the page anew
    assert window.home.news.text() == "A new hero is coming"
    window.home.set_news("", lambda: None)
    assert not window.home.news.isVisible()


def test_five_figures_stand_there_if_there_are_pictures_and_nothing_if_not(start, monkeypatch):
    monkeypatch.setattr(home_page, "figures_of", lambda *_: Figures(
        {f"sample:{n}": 1 / n for n in range(1, 12)}))
    window = start()
    QTest.qWait(200)
    assert not window.home.figures.standing and not window.home.figures.isVisible()
    asked = []

    def load(hero):
        asked.append(hero.id)
        picture = QImage(120, 240, QImage.Format.Format_ARGB32)
        picture.fill(Qt.GlobalColor.red)
        return picture

    monkeypatch.setattr(window.portraits, "load", load)
    window.art._pool.waitForDone()
    QApplication.processEvents()
    window.art._kept.clear()
    window.home.figures._heroes = []
    window.home.refresh()
    for _ in range(4):
        QTest.qWait(150)
        window.art._pool.waitForDone()
    assert window.home.figures.isVisible()
    assert {f"sample:{n}" for n in range(1, 6)} <= set(asked) <= {f"sample:{n}" for n in range(1, 9)}
    assert isinstance(window.home.figures._picture, QPixmap)


def test_days_in_words():
    today = date(2026, 12, 25)
    assert day_words("2026-12-25 08:00", today) == "Today"
    assert day_words("2026-12-24 23:59", today) == "Yesterday"
    assert day_words("2026-12-22 10:00", today) == "22 Dec"
    assert day_words("2025-12-22 10:00", today) == "22 Dec 2025"
    assert day_words("damaged", today) == ""


def test_another_profile_has_its_own_home(start):
    window = start(before=lambda one: keep(one, WON))
    assert not window.profiles.isVisible()  # one profile needs no choice
    first = window.current_profile_id()
    window.create_profile("Second")
    assert window.profiles.isVisible()
    assert window.home.ready_button.text() == "0 heroes ready" and not window.home.rows
    window.profiles.setCurrentIndex(window.profiles.findData(first))
    assert len(window.home.rows) == 1


@pytest.mark.parametrize("size", [(640, 672), (640, 1040), (1000, 640), (1080, 1880),
                                  (1920, 1080), (3840, 2160)])
def test_home_fits_every_window(start, size):
    window = start(size, before=lambda one: [keep(one, None) for _ in range(7)])
    home = window.home
    assert (window.width(), window.height()) == size
    assert home.area.horizontalScrollBar().maximum() == 0
    for part in (home.start_button, home.reminder, home.last, *home.rows):
        right = part.mapTo(home, part.rect().topRight()).x()
        assert part.isVisible() and right <= home.width()
    top = home.start_button.mapTo(home, home.start_button.rect().bottomLeft()).y()
    assert top < home.height()  # the gold button never has to be scrolled to


# Settings


def test_the_lines_first_and_the_rest_under_advanced(start):
    window = start()
    page = window.settings_page
    window.show_page(page)
    assert list(page.lines) == ["Profile", "Game data", "Backup and restore", "Startup guide",
                                "What is new", "Movement", "Something wrong, or an idea?",
                                "Ask me after a draft"]
    assert list(page.sections) == [
        "Updates", "Display", "Nicknames", "Check entries", "Your own pictures", "Signed files",
        "Edition", "About"]
    assert not page.folded.isVisible()
    for title, section in page.sections.items():
        page.show_section(title)
        QApplication.processEvents()
        assert section.isVisible(), title
        head = page.heads[title]
        page.advanced.setFocus()
        assert head.accessibleName().startswith(title)


def test_a_line_opens_its_details_and_closes_them(start):
    window = start()
    window.show_page(window.settings_page)
    line = window.care.backup_line
    assert not window.care.backup.isVisible()
    line.more_button.click()
    assert window.care.backup.isVisible()
    line.more_button.click()
    assert not window.care.backup.isVisible()


def test_the_review_is_reached_from_settings_and_does_not_stand_in_the_library(start):
    window = start()
    window.show_page(window.library_page)
    review = window.library_page.view_buttons["review"]
    assert not review.isVisible()
    window.settings_page.sections["Check entries"].findChild(Button).click()
    assert window.shown_page() is window.library_page and window.library_page.reviewing
    assert review.isVisible()
    assert [button.text() for button in gold(window)] == ["Approve (A)"]


def test_home_has_one_line_of_news_that_opens_the_page(tmp_path):
    from draftiqe7.models.hero import NO_DATA
    connection = open_database(tmp_path / "user.db")
    window = MainWindow(connection, NO_DATA, tmp_path)
    try:
        window.show()
        assert window.home.news.isHidden()  # nothing was read yet
        window.settings.set("news_newest", '{"posted": 9, "line": "1 hero of yours changed"}')
        window._say_news()
        assert not window.home.news.isHidden()
        assert window.home.news.text() == "1 hero of yours changed"
        window.home.news.click()
        assert window.shown_page() is window.news_page
        window.settings.set("news_seen", "9")  # as the page does once it has notices to show
        window.tabs.setCurrentIndex(0)
        assert window.home.news.isHidden()
    finally:
        window.close()
        window.deleteLater()
        connection.close()


def test_a_figure_ends_softly_where_its_picture_ends(start):
    """Seen with real artwork: wings and swords were cut off in straight lines."""
    from draftiqe7.ui.art import soft_edges
    start()
    whole = QPixmap(200, 300)
    whole.fill(Qt.GlobalColor.transparent)  # as every cut-out figure begins
    whole.fill(QColor(200, 0, 0, 254))
    image = soft_edges(whole).toImage()
    assert image.pixelColor(0, 150).alpha() < 12 and image.pixelColor(199, 150).alpha() < 12
    assert image.pixelColor(100, 0).alpha() < 12
    assert image.pixelColor(100, 150).alpha() > 250 and image.pixelColor(100, 299).alpha() > 250


@pytest.mark.parametrize("larger", [1, 1.33])
def test_the_live_draft_fits_the_smallest_real_window(start, larger):
    """With the style of the app and with larger text, in the least size the window takes."""
    app = QApplication.instance()
    before, font = app.font(), app.font()
    font.setPointSizeF(before.pointSizeF() * larger)
    app.setFont(font)
    try:
        window = start()
        window.play(Mode.WORLD_ARENA)
        page = window.draft_page
        page.answer_first(MINE)
        for _ in range(2):  # the least size may grow once the page is laid out
            window.resize(100, 100)
            QTest.qWait(50)
        live = page.live
        for part in (live.teams[MINE], live.teams[THEIRS], live.band, page.search):
            box = part.rect().translated(part.mapTo(page, part.rect().topLeft()))
            assert page.rect().contains(box), (part, box, page.size())
    finally:
        app.setFont(before)
