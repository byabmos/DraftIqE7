"""The first start: heroes, how you like to win, league. Invented heroes only."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QInputDialog

import coach_world as world
from draftiqe7 import edition
from draftiqe7.db.database import open_database
from draftiqe7.models.hero import NO_DATA
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.stats.rank import load_rank
from draftiqe7.ui import welcome
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.playstyle_page import PLAYSTYLE_DESCRIPTIONS, PLAYSTYLE_SHORT


@pytest.fixture
def start(tmp_path):
    opened = []

    def _start(name="here", catalog=world.CATALOG, size=(1366, 768)):
        directory = tmp_path / name
        directory.mkdir(exist_ok=True)
        connection = open_database(directory / "user.db")
        window = MainWindow(connection, catalog, directory)
        window.resize(*size)
        window.show()
        QTest.qWait(30)
        opened.append((window, connection))
        return window

    yield _start
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


def shown(window):
    return window.care.starting


def tile(flow, hero_id):
    return next(flow.tiles.item(row) for row in range(flow.tiles.count())
                if flow.tiles.item(row).data(Qt.ItemDataRole.UserRole) == hero_id)


def test_the_first_launch_is_led_and_the_playstyle_page_is_gone(start):
    window = start()
    assert not shown(window)  # the constructor alone shows nothing
    assert "Playstyle" not in [window.tabs.tabText(i) for i in range(window.tabs.count())]
    window.care.offer_first_steps()
    flow = window.care.start
    assert shown(window) and flow.title.text() == "Which heroes do you have?"
    assert flow.bar.accessibleName() == "Step 1 of 5: Your heroes"
    assert flow.back_button.isHidden()


def test_heroes_then_check_then_style_and_league_then_practice_then_done(start):
    window = start()
    window.care.offer_first_steps()
    flow, profile = window.care.start, window.current_profile_id()
    flow.tap_button.click()
    for number in range(1, 6):
        flow._tapped(tile(flow, f"sample:{number}"))
    assert len(window._repo.roster(profile)) == 5
    assert flow.count.text() == "5 can be suggested."
    assert tile(flow, "sample:1").text().startswith("✓")
    flow.next_button.click()
    assert flow.title.text() == "Who is ready?"
    assert flow.groups[Readiness.READY].text() == "✓ Ready: 5"
    flow.moves[Readiness.BUILT].click()  # the first one is chosen
    assert window._repo.roster(profile)["sample:1"].readiness is Readiness.BUILT
    assert "1 more Ready hero needed" in flow.check_said.text()
    flow._show_group(Readiness.BUILT)
    flow.moves[Readiness.READY].click()
    flow.next_button.click()
    assert flow.title.text() == "How do you like to win?"
    for style, card in flow.styles.cards.items():
        assert card.words.text() == PLAYSTYLE_SHORT[style]
        assert PLAYSTYLE_DESCRIPTIONS[style] in card.toolTip()
    flow.styles.boxes[Playstyle.CONTROL].setChecked(True)
    QTest.mouseClick(flow.styles.cards[Playstyle.STANDARD], Qt.MouseButton.LeftButton)
    assert window._repo.playstyles(profile) == {Playstyle.CONTROL, Playstyle.STANDARD}
    flow.leagues["champion"].click()
    assert load_rank(window.settings, profile).current == "champion"
    assert flow.leagues["champion"].text() == "✓ Champion"
    flow.next_button.click()
    assert flow.step == welcome.PRACTICE and flow.next_button.text() == "Skip the practice"
    flow.practice_button.click()
    page = window.draft_page
    assert not shown(window) and window.shown_page() is page and page.practice.on
    page.live.banner.stop_button.click()
    assert shown(window) and flow.step == welcome.DONE and not page.practice.on
    assert flow.next_button.text() == "Done: start a draft"
    assert not any(card.isVisible() for card in flow.tester_parts)
    assert not flow.edition_mark.isVisible()
    flow.next_button.click()
    assert not shown(window) and window.shown_page() is window.draft_page
    assert window.draft_page.playstyles == {Playstyle.CONTROL, Playstyle.STANDARD}
    assert window.roster_page.readiness["sample:1"].currentData() == Readiness.READY.value
    assert window.settings.get(welcome.SETTING) == welcome.LEFT
    window.care.offer_first_steps()
    assert not shown(window)


def test_tapping_never_takes_away_a_hero_who_was_there_before(start):
    window = start()
    profile = window.current_profile_id()
    window._repo.set_readiness(profile, "sample:1", Readiness.BUILT)
    window.care.start_first()
    flow = window.care.start
    flow.tap_button.click()
    flow._tapped(tile(flow, "sample:1"))
    assert window._repo.roster(profile)["sample:1"].readiness is Readiness.BUILT
    assert "was yours already" in flow.count.text()
    flow._tapped(tile(flow, "sample:2"))
    flow._tapped(tile(flow, "sample:2"))  # a slip of the finger is taken back
    assert list(window._repo.roster(profile)) == ["sample:1"]


def test_the_keys_tap_and_the_search_narrows_the_faces(start):
    window = start()
    window.care.start_first()
    flow = window.care.start
    flow.tap_button.click()
    first = flow.tiles.item(0).data(Qt.ItemDataRole.UserRole)
    flow.tiles.setFocus()
    QTest.keyClick(flow.tiles, Qt.Key.Key_Space)
    assert first in window._repo.roster(window.current_profile_id())
    flow.search.setText("07")
    visible = [flow.tiles.item(r) for r in range(flow.tiles.count())
               if not flow.tiles.item(r).isHidden()]
    assert len(visible) == 1


def test_the_file_way_goes_to_the_import_page_and_back(start, monkeypatch):
    asked = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        lambda *_: asked.append(1) or ("", ""))
    window = start()
    window.care.offer_first_steps()
    window.care.start.file_button.click()
    assert asked and not shown(window)
    assert window.shown_page() is window.import_page
    assert window.care.guide.isVisible()
    window.care.guide.next_button.click()
    assert shown(window) and window.care.start.step == welcome.CHECK


def test_leaving_lasts_and_settings_starts_it_again(start):
    window = start()
    window.care.offer_first_steps()
    window.care.start.skip_button.click()
    assert not shown(window)
    window.care.offer_first_steps()
    assert not shown(window)
    window.care.first.button.click()
    assert shown(window) and window.care.start.step == welcome.HEROES


def test_it_goes_on_where_it_was_left(start):
    window = start()
    window.care.offer_first_steps()
    window.care.start.next_button.click()
    window.close()
    again = start()
    again.care.offer_first_steps()
    assert shown(again) and again.care.start.step == welcome.CHECK


def test_an_installation_in_use_is_not_covered(start):
    window = start()
    window._repo.set_readiness(window.current_profile_id(), "sample:1", Readiness.READY)
    window.care.offer_first_steps()
    assert not shown(window)
    window.settings.set(welcome.SETTING, welcome.OPEN)  # what 0.10 left behind for its strip
    window.care.offer_first_steps()
    assert not shown(window)


def test_a_new_profile_is_offered_it(start, monkeypatch):
    window = start()
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("Second", True))
    window._ask_new()
    assert window.profiles.currentText() == "Second" and shown(window)
    window.care.start.skip_button.click()
    monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("", False))
    window._ask_new()
    assert not shown(window)


def test_without_hero_data_it_says_what_to_do(start):
    window = start(catalog=NO_DATA)
    window.care.offer_first_steps()
    flow = window.care.start
    assert not flow.data_panel.isHidden() and "First the app needs" in flow.data_words.text()
    assert not flow.file_button.isEnabled() and not flow.tap_button.isEnabled()


def test_settings_goes_on_where_it_was_skipped(start):
    window = start()
    window.care.offer_first_steps()
    window.care.start.next_button.click()
    window.care.start.next_button.click()
    window.care.start.skip_button.click()
    window.care.first.button.click()
    assert shown(window) and window.care.start.step == welcome.STYLE


def test_what_the_old_third_step_left_behind_is_understood(start):
    window = start()
    window.settings.set(welcome.SETTING, welcome.OPEN)
    window.settings.set(welcome.STEP, "league")
    window.care.offer_first_steps()
    window.care.notes.go_button.click()  # an update came between: first its patch notes
    assert window.care.start.step == welcome.STYLE


def test_who_used_the_app_before_gets_one_quiet_line_once(start):
    window = start()
    window._repo.set_readiness(window.current_profile_id(), "sample:1", Readiness.READY)
    window.care.offer_first_steps()
    window.care.notes.go_button.click()  # the patch notes come first
    strip = window.care.guide
    assert not shown(window) and strip.isVisible() and "Settings" in strip.text.text()
    strip.leave_button.click()
    assert not strip.isVisible()
    window.care.offer_first_steps()
    assert not strip.isVisible()


def test_the_tester_version_says_what_it_is_and_promises_no_sending(start, monkeypatch):
    monkeypatch.setattr(edition, "_current", edition.Edition.TESTER)
    window = start()
    window.care.start_first()  # for a new profile; the tour comes at the first start
    flow = window.care.start
    assert shown(window) and flow.edition_mark.isVisible()
    flow.show_step(welcome.DONE)
    QTest.qWait(30)
    assert all(card.isVisible() for card in flow.tester_parts)
    words = " ".join(line for _, lines in welcome.TESTER_PARTS for line in lines)
    assert "save it as one file. The app sends nothing" in words


def test_hero_data_that_is_still_coming_shows_how_far_it_is(start):
    window = start(catalog=NO_DATA)
    window.care.offer_first_steps()
    flow = window.care.start
    window.updates.progress.emit("Heroes", 3, 9)
    assert "3 of 9" in flow.data_words.text()
    flow.show_step(welcome.PRACTICE)
    assert not flow.practice_button.isEnabled()
    flow.show_step(welcome.CHECK)
    assert "No hero data yet" in flow.check_said.text()


@pytest.mark.parametrize("size", [(640, 700), (1000, 640), (1366, 768), (1080, 1880),
                                  (3440, 1440), (640, 1040)])
def test_every_step_fits_the_window(start, size):
    window = start(size=size)
    window.care.offer_first_steps()
    flow = window.care.start
    for go in (lambda: None, flow.show_tiles,
               *(lambda s=step: flow.show_step(s) for step in list(welcome.STEPS)[1:])):
        go()
        QTest.qWait(30)
        assert window.width() == size[0] and window.minimumSizeHint().width() <= size[0]
        assert window.height() == size[1] and window.minimumSizeHint().height() <= size[1]
        for button in (flow.skip_button, flow.next_button):
            corner = button.mapTo(window, button.rect().bottomRight())
            assert corner.x() < size[0] and corner.y() < size[1]
