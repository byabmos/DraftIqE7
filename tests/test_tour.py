"""The tour of the tester version, and what is new after an update. Invented heroes only."""

import re
from datetime import date
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

import account_files
import coach_world as world
from draftiqe7 import __version__, edition
from draftiqe7.db.database import open_database
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.models.hero import NO_DATA
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.ui import care, motion, tour, tour_steps
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.tour_steps import FACES, NEWS, PARTS, full

ALL = {step.key: step for late in (True, False) for step in full(late)}


@pytest.fixture
def open_window(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(edition, "_current", edition.Edition.NORMAL)
    monkeypatch.setenv(motion.REDUCED, "1")  # the practice opponent answers at once
    monkeypatch.setattr(tour, "LOOK", 10)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: ("", ""))
    for box in ("question", "warning", "information"):
        monkeypatch.setattr(QMessageBox, box, lambda *args, **more: pytest.fail(str(args)))

    def _open(tester=True, size=(1366, 768), catalog=world.CATALOG, heroes=0,
              figures=True):
        if tester:
            edition.turn_on(tmp_path)
        edition.start(tmp_path)
        if figures:  # the suggestions rest on them
            world.matches(tmp_path, until=date.today())
        connection = open_database(tmp_path / "user.db")
        window = MainWindow(connection, catalog, tmp_path)
        for hero in range(1, heroes + 1):
            window._repo.set_readiness(window.current_profile_id(), f"sample:{hero}",
                                       Readiness.READY)
        window._show_selected()
        window.resize(*size)
        window.show()
        QTest.qWait(20)
        opened.append((window, connection))
        return window

    yield _open
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


def until(right, what="it did not come"):
    for _ in range(400):
        if right():
            return
        QTest.qWait(10)
    raise AssertionError(what)


def settle(guide):
    """Until the light of this step is on, or it has gone on by itself."""
    step = guide.step
    if step is None:
        return
    until(lambda: guide.step is not step or not step.parts or guide.holes, step.key)
    QTest.qWait(30)


def go_to(window, key):
    """Through the tour as somebody does who lets it do everything."""
    guide = window.care.tour
    for _ in range(80):
        if guide.step is None or guide.step.key == key:
            return guide
        press(guide)
    raise AssertionError(f"{key} did not come")


def press(guide):
    words = guide.words
    step = guide.step
    settle(guide)
    until(lambda: guide.step is not step or not words.next_button.isHidden()
          or not words.do_button.isHidden(), step.key)
    if guide.step is step:
        (words.do_button if words.next_button.isHidden() else words.next_button).click()
        QTest.qWait(15)


def check_step(window):
    """What must hold in every step: words in the window, the named parts lit, few words."""
    guide = window.care.tour
    step, whole = guide.step, window.rect()
    missing = [name for name in step.parts if not any(
        widget.isVisibleTo(window) for widget in PARTS[name](guide.ground))]
    assert not missing, f"{step.key}: {missing} is not on its page any more"
    assert len(guide.holes) == len(step.parts), step.key
    assert all(whole.contains(hole) and hole.width() > 20 and hole.height() > 20
               for hole in guide.holes), step.key
    assert whole.contains(guide.words.geometry()), step.key
    assert guide.words.geometry().height() >= guide.words.layout().totalHeightForWidth(
        guide.words.width()), step.key
    said = guide.words.text.text()
    assert 0 < len(re.findall(r"(?<=\S)[.!?](?=\s|$)", said)) <= 2, f"{step.key}: {said}"
    assert step.title in guide.words.accessibleName()
    return guide


# Every version, and every part


def test_this_version_says_what_is_new():
    assert __version__ in NEWS, (
        f"Version {__version__} has no entry in NEWS, in src/draftiqe7/ui/tour_steps.py. Write one "
        "to four steps over the new places, or () for nothing to show: docs/tester.md")
    for version, steps in NEWS.items():
        assert tour_steps.number(version), version
        assert len(steps) <= tour_steps.MOST_NEWS, version


def test_every_name_is_known_and_every_key_is_its_own():
    for steps in (full(True), full(False), *NEWS.values()):
        keys = [step.key for step in steps]
        assert len(set(keys)) == len(keys)
        for step in steps:
            assert set(step.parts) <= set(PARTS), step.key
            assert not step.begin or step.begin in keys, step.key
    used = {name for steps in (full(True), *NEWS.values()) for step in steps
            for name in step.parts}
    assert used == set(PARTS)  # nothing is kept that no step shows


@pytest.mark.parametrize("way, size", [("faces", (1366, 768)), ("later", (640, 1040))])
def test_a_walk_through_every_step_finds_every_part(open_window, way, size):
    """This one fails when a page has changed and the tour was forgotten."""
    window = open_window(size=size)
    window.care.offer_first_steps()
    guide, seen = window.care.tour, []
    for _ in range(60):
        settle(guide)
        if guide.step is None:
            break
        step = guide.step
        if step.key not in seen:
            until(lambda: guide.step is not step or guide._asked(step.ready, True), step.key)
            QTest.qWait(30)
            if guide.step is not step:
                continue
            check_step(window)
            seen.append(step.key)
        if step.key == "way" and way == "faces":
            window.care.start.tap_button.click()
        elif step.key == "faces" and guide.ground.mine() < 5:
            flow = window.care.start
            for row in range(8):
                flow._tapped(flow.tiles.item(row))
            QTest.qWait(30)
        else:
            press(guide)
    assert not guide.left_out and not guide.running
    expected = [step.key for step in full(False) if step.key not in (
        {"file", "no heroes"} if way == "faces" else {"file", "faces", "own heroes"})]
    assert seen == expected
    drafts, profile = DraftRepository(window._connection), window.current_profile_id()
    assert not drafts.history(profile) and drafts.running(profile) is None
    assert len(window._repo.roster(profile)) == (8 if way == "faces" else 0)
    assert window._repo.playstyles(profile) == {Playstyle.STANDARD}
    assert window.shown_page() is window.home and not window.draft_page.practice.on
    assert window.settings.get(care.TOUR) == care.DONE


def test_the_file_way_shows_the_real_import_page(open_window, tmp_path):
    window = open_window()
    window.care.offer_first_steps()
    guide = go_to(window, "way")
    window.care.start.file_button.click()
    until(lambda: guide.step.key == "file")
    settle(guide)
    check_step(window)
    assert window.shown_page() is window.import_page and not window.care.guide.isVisible()
    assert guide.words.next_button.isHidden()  # nothing has been read yet
    assert guide.words.do_button.text() == "Tap them instead"
    data = account_files.account()
    data["heroes"][0]["name"] = "Sample Hero 01"  # as this hero data writes it
    window.import_page.open(account_files.write(tmp_path, data))
    until(lambda: window.import_page.checking and window.import_page.import_button.isVisible())
    until(lambda: guide.holes[0].contains(QRect(window.import_page.import_button.mapTo(
        window, QPoint(0, 0)), window.import_page.import_button.size())))
    window.import_page.import_button.click()
    until(lambda: guide.step.key == "own heroes")
    settle(guide)
    check_step(window)
    guide.back()
    assert guide.step.key == "file"
    guide.words.do_button.click()
    assert guide.step.key == "faces" and window.care.starting
    guide.words.back_button.click()
    assert guide.step.key == "way" and guide.ground.way == ""


@pytest.mark.parametrize("version", [version for version, steps in NEWS.items() if steps])
def test_the_news_of_every_version_still_find_their_places(open_window, version):
    window = open_window(heroes=8)
    window.care._begin_news(NEWS[version])
    guide = window.care.tour
    for step in NEWS[version]:
        assert guide.step is step
        settle(guide)
        check_step(window)
        press(guide)
    assert not guide.running and not guide.left_out


# Once, going on, and again


def test_the_normal_edition_has_no_tour_and_no_news(open_window):
    window = open_window(tester=False)
    window.care.offer_first_steps()
    assert not window.care.touring and window.care.starting
    window.care.leave_first_steps()
    window.settings.set(care.NEWS_SEEN, "0.1")
    window.care.offer_first_steps()
    assert not window.care.touring
    window.care.first.button.click()
    assert window.care.starting and not window.care.touring
    assert window.care.first.news_button.isHidden()


def test_it_comes_by_itself_only_once_and_again_from_settings(open_window):
    window = open_window(heroes=8)  # also for who used the app before
    window.care.offer_first_steps()
    guide = window.care.tour
    assert guide.step.key == "welcome" and not window.care.starting
    assert guide.words.mark.text() == "TEST VERSION" and guide.words.mark.isVisible()
    guide.words.next_button.click()
    guide.words.skip_button.click()
    assert guide.running and guide.words.title.text() == "Leave the tour?"  # asks once
    guide.words.next_button.click()
    assert guide.running and guide.words.title.text() == ALL["way"].title
    guide.words.skip_button.click()
    guide.words.back_button.click()
    assert not guide.running and window.shown_page() is window.home
    window.care.offer_first_steps()
    assert not guide.running
    assert window.home.reminder.what != "guide"
    window.care.first.button.click()
    assert guide.step.key == "way"  # where it was left
    guide.end()
    window.settings.set(care.TOUR, care.DONE)
    window.care.first.button.click()
    assert guide.step.key == "welcome"


@pytest.mark.parametrize("left_at, goes_on", [
    ("styles", "styles"), ("meta", "meta"), ("third", "who first"), ("faces", "way"),
    ("no such step", "welcome")])
def test_an_interruption_goes_on_where_it_was(open_window, left_at, goes_on):
    window = open_window()
    window.care.start_tour()
    window.care._tour_moved(left_at)
    window.care.tour.end()
    window.close()
    again = open_window()
    again.care.offer_first_steps()
    assert again.care.tour.step.key == goes_on


def test_what_is_new_comes_once_after_an_update(open_window, monkeypatch):
    monkeypatch.setattr(care, "__version__", "9.2.0")
    steps = {version: tuple(tour.Step(f"{version} {n}", "New", "Here.", ("report",),
                                      lambda g: g.show(g.window.home)) for n in range(many))
             for version, many in (("9.0.0", 2), ("9.1.0", 3), ("9.2.0", 2), ("9.10.0", 1))}
    monkeypatch.setattr(tour_steps, "NEWS", steps)
    window = open_window(heroes=8)
    window.settings.set(care.TOUR, care.DONE)
    window.settings.set(care.NEWS_SEEN, "9.0.0")
    window.care.offer_first_steps()
    guide = window.care.tour
    assert [step.key for step in guide.steps] == ["9.2.0 0", "9.2.0 1", "9.1.0 0", "9.1.0 1"]
    guide.ask_to_leave()
    guide.words.back_button.click()
    assert window.settings.get(care.TOUR) == care.DONE
    window.care.offer_first_steps()
    assert not guide.running
    window.care.first.news_button.click()  # again, whenever wanted
    assert [step.key for step in guide.steps] == ["9.2.0 0", "9.2.0 1"]


def test_who_knows_the_tester_version_without_a_tour_is_told_of_it(open_window, monkeypatch):
    monkeypatch.setattr(care, "__version__", "0.12.3")
    window = open_window(heroes=8)
    window.settings.set("tester_guide_shown", "1")
    window.settings.set("first_steps", "left")
    window.care.offer_first_steps()
    guide = window.care.tour
    assert [step.key for step in guide.steps] == ["0.12.3 tour"]
    guide.next()
    window.care.offer_first_steps()
    assert not guide.running
    window.care.first.button.click()
    assert guide.step.key == "welcome"


def test_who_was_still_in_the_guide_of_that_version_gets_the_tour(open_window):
    window = open_window()
    window.settings.set("tester_guide_shown", "1")
    window.settings.set("first_steps", "open")
    window.settings.set("first_start_step", "heroes")
    window.care.offer_first_steps()
    assert window.care.tour.step.key == "welcome"


def test_who_has_just_had_the_whole_tour_is_not_told_what_is_new(open_window):
    window = open_window()
    window.care.offer_first_steps()
    assert window.settings.get(care.NEWS_SEEN) == __version__
    window.care.tour.end()
    window.settings.set(care.TOUR, care.LEFT)
    window.care.offer_first_steps()
    assert not window.care.touring


# With no hero data yet, which is how every tester begins


def test_without_hero_data_it_begins_with_what_needs_none(open_window, monkeypatch):
    window = open_window(catalog=NO_DATA)
    running, asked = [None], []
    monkeypatch.setattr(type(window.updates), "running", property(lambda _: running[0]))
    monkeypatch.setattr(window.updates_section, "collect",
                        lambda: (asked.append(1), running.__setitem__(0, "check")))
    window.care.offer_first_steps()
    guide = window.care.tour
    guide.next()
    assert guide.step.key == "collect"
    settle(guide)
    check_step(window)
    guide.words.do_button.click()
    assert asked and guide.step.key == "styles"
    assert guide.words.count.text().endswith(f"of {len(full(True)) - 3}")  # the later ones, too
    window.updates.progress.emit("Getting heroes", 3, 9)
    guide.look()
    assert "3 of 9" in guide.words.more.text()
    guide.words.do_button.click()
    guide.look()
    guide.next()
    guide.next()
    assert guide.step.key == "wait" and guide.words.next_button.isHidden()
    assert guide.words.do_button.isHidden()  # it is being collected
    running[0] = None  # it has failed
    guide.look()
    assert guide.words.do_button.text() == "Collect hero data"
    window.close()
    window = open_window(catalog=NO_DATA)
    window.care.offer_first_steps()
    guide = window.care.tour
    assert guide.step.key == "wait"  # the heroes are still asked for later
    window.use_catalog(world.CATALOG)
    until(lambda: guide.step.key == "way")
    settle(guide)
    check_step(window)


# The light and the keys


def test_only_the_lit_part_can_be_used(open_window):
    window = open_window(heroes=8)
    window.care.start_tour()
    guide = go_to(window, "home")
    settle(guide)
    hole = guide.holes[0]
    assert window.childAt(hole.center()) is guide  # explained, not used: a tap means Next
    corner = QPoint(window.width() - 5, window.height() - 5)
    QTest.mouseClick(guide, Qt.MouseButton.LeftButton, pos=corner)
    assert guide.step.key == "home"  # the dark does nothing
    QTest.mouseClick(guide, Qt.MouseButton.LeftButton, pos=hole.center())
    assert guide.step.key == "who first"
    settle(guide)
    first = window.childAt(guide.holes[0].center())
    assert window.draft_page.live.start.isAncestorOf(first)  # the light lets the tap through
    assert window.childAt(corner) is guide


def test_the_keys_lead_through_it_and_never_into_the_dark(open_window):
    window = open_window(heroes=8)
    window.activateWindow()
    window.care.start_tour()
    guide = go_to(window, "home")
    settle(guide)
    assert QApplication.focusWidget() is guide.words.next_button
    QTest.keyClick(guide.words.next_button, Qt.Key.Key_Left)
    assert guide.step.key == "league"
    settle(guide)
    seen = set()
    for _ in range(30):
        QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
        used = QApplication.focusWidget()
        assert guide.isAncestorOf(used) or guide._in_light(used)
        seen.add(used)
    assert window.care.start.leagues["master"] in seen and guide.words.back_button in seen
    guide.words.next_button.setFocus()
    QTest.keyClick(guide.words.next_button, Qt.Key.Key_Right)
    assert guide.step.key == "home"
    QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Escape)
    assert guide.asking
    QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Return)
    assert not guide.asking and guide.step.key == "home"


def test_back_takes_the_practice_draft_back_too(open_window):
    window = open_window(heroes=8)
    window.care.start_tour()
    guide = go_to(window, "teams")
    page = window.draft_page
    assert len(page.draft.picks(world.MINE)) == 1
    guide.back()
    assert guide.step.key == "pick" and not page.draft.picks(world.MINE)
    until(lambda: not guide.words.do_button.isHidden())
    guide.words.do_button.click()
    until(lambda: guide.step.key == "teams")


def test_a_draft_that_is_open_comes_back_after_the_practice(open_window):
    window = open_window(heroes=8)
    page = window.draft_page
    page.set_first(world.MINE)
    assert page.enter("sample:1")
    before = page.draft
    window.care.start_tour()
    go_to(window, "reasons")
    window.care.tour.ask_to_leave()
    window.care.tour.words.back_button.click()
    assert page.draft == before and not page.practice.on


def test_a_part_that_is_gone_leaves_its_step_out(open_window, monkeypatch):
    window = open_window(heroes=8)
    broken = dict(PARTS, defense=lambda ground: ground.no_such_page,
                  **{"most picked": lambda ground: ()}, **{"meta search": lambda ground: ()})
    monkeypatch.setattr(tour_steps, "PARTS", broken)
    window.care.start_tour()
    guide = window.care.tour
    guide.go_to("arena")
    until(lambda: guide.step.key == "news")
    assert guide.left_out == ["arena", "meta"]


def test_without_statistics_it_does_not_speak_of_a_picture(open_window):
    window = open_window(heroes=8, figures=False)
    window.care.start_tour()
    guide = go_to(window, "reasons")
    settle(guide)
    until(lambda: guide._asked(guide.step.ready, True))
    QTest.qWait(30)
    check_step(window)
    assert "what is missing" in guide.words.text.text()


def test_who_has_no_heroes_is_lent_some_and_owns_none(open_window):
    window = open_window()
    window.care.start_tour()
    guide = go_to(window, "reasons")
    settle(guide)
    practice = window.draft_page.practice
    assert len(practice.lent) == tour_steps.LENT and window.draft_page.live.board.options
    assert "lent" in practice._page.live.banner._said[0]
    guide.ask_to_leave()
    guide.words.back_button.click()
    assert not practice.lent and not window._repo.roster(window.current_profile_id())


@pytest.mark.parametrize("size", [(640, 640), (1080, 1880), (3440, 1440)])
def test_the_words_stand_in_every_window_and_beside_the_light(open_window, size):
    window = open_window(size=size, heroes=8)
    window.care.start_tour()
    guide, keys = window.care.tour, []
    while guide.running and len(keys) < 60:
        settle(guide)
        if guide.running and guide.step.key not in keys:
            step = guide.step
            until(lambda: guide.step is not step or guide._asked(step.ready, True), step.key)
            QTest.qWait(40)
            if guide.step is step:
                check_step(window)
                keys.append(step.key)
                assert (window.width(), window.height()) == size, step.key
                words = QRect(guide.words.geometry())
                if min(size) > 900:  # there is room enough
                    assert not any(hole.intersects(words) for hole in guide.holes), step.key
        if guide.running:
            press(guide)
    assert not guide.left_out and "result" in keys and "done" in keys


def test_another_window_size_moves_the_light_at_once(open_window):
    window = open_window(heroes=8)
    window.care.start_tour()
    guide = go_to(window, "own heroes")
    settle(guide)
    before = list(guide.holes)
    window.resize(1000, 700)
    QTest.qWait(60)
    assert guide.size() == window.size() and guide.holes and guide.holes != before
    check_step(window)


def test_the_guide_for_a_new_profile_has_its_own_words_again(open_window):
    window = open_window(heroes=8)
    window.care.start_tour()
    go_to(window, "home")
    window.care.tour.end()
    window.care.start_first()
    start = window.care.start
    assert window.care.starting and start.title.isVisible() and start.next_button.isVisible()


def test_the_words_of_the_page_for_testers_agree():
    text = (Path(__file__).parent.parent / "docs" / "tester.md").read_text(encoding="utf-8")
    for words in ("tour_steps.py", "NEWS", "What is new", "test_tour.py", "Show me around"):
        assert words in text, words
