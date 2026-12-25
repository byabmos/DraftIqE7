"""Illegal steps on the draft screen: nothing is hidden, and every refusal says why."""

from dataclasses import replace
from datetime import date

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from draftiqe7.catalog import HeroIndex
from draftiqe7.db.database import open_database
from draftiqe7.draft.rules import Trust, current_rules, load_rules
from draftiqe7.draft.state import Draft, Kind, Side
from draftiqe7.models.hero import parse_catalog
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.theme import COLOURS
from hero_datasets import dataset, hero
from illegal_drafts import ALL, HEROES, steps, whole

MINE, THEIRS = Side.MINE, Side.THEIRS
ORIGINAL = load_rules()["2026-12-23"]  # the version the ten drafts were entered under
CATALOG = parse_catalog(dataset(*(
    hero(n, name=f"Sample Hero {n:02}") for n in range(1, HEROES + 1))), approved=frozenset())


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("DRAFTIQE7_REDUCED_MOTION", "1")
    connection = open_database(tmp_path / "user.db")
    window = MainWindow(connection, CATALOG, tmp_path)
    window.tabs.setCurrentWidget(window.draft_page)
    window.resize(1000, 640)
    window.show()
    yield window
    window.close()
    window.deleteLater()
    connection.close()


def checked_rules():
    """As if the owner had confirmed everything that has a value."""
    rules = current_rules()
    return replace(rules, rules={
        name: rule if rule.value is None
        else replace(rule, trust=Trust.VERIFIED, confirmed=date(2026, 12, 24))
        for name, rule in rules.rules.items()})


def begin(page, first=MINE, rules=ORIGINAL):
    page.draft = Draft(rules, first)
    page.refresh()


def lines(page):
    return page.message.text().split("\n") if page.message.isVisible() else []


def line(page, place, problem):
    return f"{page._name(page.draft.actions[place].hero)}: {problem.message}"


@pytest.mark.parametrize("number", ALL)
def test_every_illegal_step_is_shown_at_once_and_newest_first(window, number):
    page = window.draft_page
    first, actions = steps(number)
    begin(page, first)
    known = 0
    for action in actions:
        assert (page.target.kind, page.target.side) == (action.kind, action.side)
        assert page.enter(action.hero)
        problems = page.draft.problems()
        if len(problems) > known:  # the step just made is the first one named
            assert line(page, *problems[-1]) == lines(page)[min(len(problems) - 1, 1)]
        known = len(problems)
        assert lines(page)[known > 1:] == [line(page, *p) for p in reversed(problems)]
    assert page.draft.finished and known == len(whole(number, ORIGINAL).problems())
    if known > 1:
        assert lines(page)[0] == f"{known} violations, newest first:"


def test_a_long_warning_can_be_read_whole_and_leaves_room(window):
    page = window.draft_page
    first, actions = steps(8)  # the draft with the most, six
    begin(page, first)
    for action in actions[:-1]:
        page.enter(action.hero)
    QApplication.processEvents()
    area, notice = page.message, page.message.widget()
    assert notice.height() >= notice.heightForWidth(notice.width()) > area.height()
    bar = area.verticalScrollBar()
    assert bar.maximum() >= notice.height() - area.viewport().height() > 0
    assert bar.value() == 0  # the newest is in view
    assert area.focusPolicy() & Qt.FocusPolicy.TabFocus
    assert page.grid.isVisible() and page.grid.height() >= 100
    place = QRect(area.mapTo(page, QPoint(0, 0)), area.size())
    assert page.rect().contains(place) and window.height() == 640
    bar.setValue(bar.maximum())
    page.enter(actions[-1].hero)
    assert bar.value() == 0
    QApplication.processEvents()
    assert page.panel.is_open or page.lineup.isVisible()  # the plan takes the place at first
    assert window.height() == 640
    window.resize(1500, 1000)  # with room it takes all the height it asks for
    QApplication.processEvents()
    assert area.height() == area.sizeHint().height()
    window.resize(2600, 1000)  # wide enough for one line each: nothing needs scrolling
    QApplication.processEvents()
    assert bar.maximum() == 0 and area.height() >= notice.heightForWidth(notice.width())
    assert not area.focusPolicy() & Qt.FocusPolicy.TabFocus
    window.resize(1000, 640)
    page.undo()
    while page.draft.problems():
        page.undo()
    assert page.message.isHidden()
    page.message.say("Short", "error")
    QApplication.processEvents()
    assert not page.message.focusPolicy() & Qt.FocusPolicy.TabFocus


def ink(card, name):
    """How many pixels of the card have this tint. Thin lines are drawn darker than the colour."""
    picture, wanted = card.grab().toImage(), QColor(COLOURS[name]).hue()

    def tinted(pixel):
        apart = abs(pixel.hue() - wanted)
        return min(apart, 360 - apart) < 15 and pixel.saturation() > 100 and pixel.value() > 90
    return sum(tinted(picture.pixelColor(x, y))
               for x in range(picture.width()) for y in range(picture.height()))


@pytest.mark.parametrize("size", [(1000, 640), (1260, 760), (1920, 1080)])
@pytest.mark.parametrize("long", [False, True])
def test_a_banned_protected_pick_shows_both_marks(window, size, long):
    window.resize(*size)
    page = window.draft_page
    begin(page)
    for action in steps(8)[1]:  # both protected picks are banned in this one
        page.enter(action.hero)
    for side in Side:
        third, other = page.slots[Kind.PICK, side, 2], page.slots[Kind.PICK, side, 0]
        assert third.accessibleName().endswith(", Ban Protection, Banned")
        assert "Ban Protection, yet a ban" in third.toolTip()
        assert third.protected and third.banned and not other.protected and not other.banned
        for card in (third, other):
            if long:
                card.name = "Sample Hero With A Very Long Name Indeed"
            card.clearFocus()
            card.setChecked(False)
        QApplication.processEvents()
        assert ink(third, "accent") > 5 and ink(third, "danger") > 5
        assert not ink(other, "accent")


def test_the_mark_returns_to_protected_when_the_ban_is_taken_back(window):
    page = window.draft_page
    begin(page)
    for action in steps(8)[1]:
        page.enter(action.hero)
    card = page.slots[Kind.PICK, MINE, 2]
    page.undo()
    assert card.remark == "Ban Protection" and "cannot be banned" in card.toolTip()


def type_name(page, hero_id):
    page.search.setText(page._name(hero_id))
    QApplication.processEvents()


@pytest.mark.parametrize("number", ALL)
def test_a_refused_hero_says_why_once_rules_are_checked(window, number):
    """Each of the ten drafts, entered under checked rules as far as they allow."""
    page = window.draft_page
    first, actions = steps(number)
    loose, refusals = Draft(ORIGINAL, first), 0
    for action in actions:
        warned = loose.check(action)
        if warned:
            page.draft = replace(loose, rules=checked_rules())
            page.refresh()
            type_name(page, action.hero)
            assert page.empty.isVisible() and page.grid.isHidden()
            done = "banned" if action.kind is Kind.FINAL_BAN else "picked"
            assert page.empty.title == f"{page._name(action.hero)} cannot be {done}"
            reason = {"same_hero_both_sides": "The other side has picked that hero.",
                      "pre_banned_unavailable": "That hero was pre-banned.",
                      "protected_picks": "That pick is protected and cannot be banned.",
                      }[warned[0].rule]
            assert reason in page.empty.hint
            QTest.keyClick(page.search, Qt.Key.Key_Return)
            assert len(page.draft.actions) == len(loose.actions)
            refusals += 1
        loose = loose.add(action)
    assert refusals == len(loose.problems())


def test_a_refused_hero_says_why_today(window):
    page = window.draft_page
    begin(page)
    for number in range(1, 6):
        page.enter(f"sample:{number}")
    page.enter("sample:6")
    page.enter("sample:7")
    type_name(page, "sample:5")  # my own pick
    assert page.empty.title == "Sample Hero 05 cannot be picked"
    assert page.empty.hint == "This side has picked that hero already."
    page.search.setText("zzz")
    assert page.empty.title == "No hero fits “zzz”"
    for number in range(8, 15):
        page.enter(f"sample:{number}")
    assert page.target.kind is Kind.FINAL_BAN
    type_name(page, "sample:1")  # pre-banned
    assert page.empty.title == "Sample Hero 01 cannot be banned"
    assert page.empty.hint == (
        "That hero was pre-banned. Only a hero the other side picked can be banned.")
    type_name(page, "sample:20")  # in nobody's team
    assert page.empty.hint == "Only a hero the other side picked can be banned."


def test_a_refused_hero_is_named_also_when_others_fit(window):
    page = window.draft_page
    begin(page)
    for number in range(1, 8):
        page.enter(f"sample:{number}")
    page.search.setText("Hero 0")
    assert page.grid.isVisible() and page.refused.isVisible()
    assert page.refused.text() == "Sample Hero 05: This side has picked that hero already."
    page.enter("sample:8")
    page.enter("sample:9")
    page.enter("sample:10")
    page.enter("sample:11")
    page.search.setText("Hero")
    assert "Type more of the name" in page.refused.text()
    page.search.clear()
    assert page.refused.isHidden()


def test_a_hero_pre_banned_by_both_is_shown_twice_and_kept(window):
    page = window.draft_page
    for number in (1, 2, 1, 3):
        type_name(page, f"sample:{number}")
        QTest.keyClick(page.search, Qt.Key.Key_Return)

    def shown():
        return [page.slots[Kind.PRE_BAN, side, place].name for side in Side for place in (0, 1)]
    assert shown() == [f"Sample Hero {n:02}" for n in (1, 2, 1, 3)] and not lines(page)
    page.show_profile(page._profile_id)  # reads the saved draft again
    assert shown() == [f"Sample Hero {n:02}" for n in (1, 2, 1, 3)]
    page.draft = replace(page.draft, rules=checked_rules())
    page.refresh()
    for side in Side:
        assert page.target.side is side
        type_name(page, "sample:1")
        assert page.empty.title == "Sample Hero 01 cannot be picked"
        assert page.empty.hint == "That hero was pre-banned."
        page.enter("sample:9")


def test_a_place_out_of_turn_says_so(window):
    page = window.draft_page
    begin(page, rules=checked_rules())
    for number in range(1, 5):
        page.enter(f"sample:{number}")
    page.slots[Kind.PICK, THEIRS, 0].click()
    assert page.empty.title == "No hero can be entered here now"
    assert page.empty.hint == "It is the other side's turn."
    page.slots[Kind.FINAL_BAN, MINE, 0].click()
    assert page.empty.hint == "The final ban comes after all picks."
    page.follow_rules()
    assert page.grid.isVisible() and page.enter("sample:5")


def test_a_refused_hero_is_not_replaced_by_one_with_a_similar_name(window):
    """As with Angelica and Angel of Light Angelica."""
    page = window.draft_page
    begin(page, rules=checked_rules())
    heroes = [replace(entry, name={"sample:1": "Sample Rose", "sample:2": "Night Sample Rose",
                                   "sample:3": "Sample Rosebud"}.get(entry.id, entry.name))
              for entry in CATALOG.heroes]
    page._index = HeroIndex(replace(CATALOG, heroes=tuple(heroes)))
    for number in (1, 4, 5, 6):  # Sample Rose is pre-banned
        page.enter(f"sample:{number}")
    page.search.setText("Sample Rose")
    assert [c.hero.id for c in page.model.items] == ["sample:3", "sample:2"]
    assert "Sample Rose: That hero was pre-banned." in page.refused.text()
    assert not page.grid.currentIndex().isValid()
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert not page.draft.picks(MINE)
    QTest.keyClick(page.search, Qt.Key.Key_Down)  # the others can still be chosen
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert page.draft.picks(MINE) == ("sample:3",)
    page.undo()
    page.search.setText("Night")  # a name that means someone who can be picked
    assert page.grid.currentIndex().isValid()
