"""Advice on the draft screen, used as a player would."""

import json
import socket
import time

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QFont, QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QVBoxLayout, QWidget

from coach_world import (
    CATALOG,
    COUNT,
    EVERYBODY,
    MINE,
    THEIRS,
    drafted,
    evident,
    library,
    matches,
)
from draftiqe7.coach.feedback import from_text
from draftiqe7.coach.model import Go
from draftiqe7.db.database import open_database
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.draft.state import Kind
from draftiqe7.models.hero import parse_catalog
from draftiqe7.portraits import PortraitStore
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.stats.rank import RankChoice, save_rank
from draftiqe7.ui.advice_panel import Form, View
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.draft_page import DraftPage, Shape, shape_of
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import apply_theme
from hero_datasets import dataset, hero
from stats_samples import sid
from test_knowledge import entry, reviewed

ENTRIES = (
    *(reviewed(f"counter-{n}", (n,), (2,), confidence=sure) for n, sure in (
        (1, "high"), (3, "low"), (4, "medium"), (10, "low"), (11, "low"), (12, "low"))),
    reviewed("counter-x", (8,), (1,)), reviewed("synergy-y", (1, 5)))


class Screen:
    """A draft page with a database of its own."""

    def __init__(self, path, catalog=CATALOG, entries=ENTRIES, stats=None, ready=EVERYBODY):
        self.connection = open_database(path / "user.db")
        self.profiles = ProfileRepository(self.connection)
        known = self.profiles.list()
        self.me = known[0].id if known else self.profiles.create("One").id
        if not known:
            for hero_id in ready:
                self.profiles.set_readiness(self.me, hero_id, Readiness.READY)
        self.settings, self.drafts = AppSettings(self.connection), DraftRepository(self.connection)
        portraits = PortraitStore(None)
        self.art = ArtLoader(portraits)
        self.page = DraftPage(
            self.profiles, self.drafts, catalog, HeroPictures(portraits), self.art,
            book=library(*entries), stats=stats, settings=self.settings)
        self.window = QWidget()  # the page is never a window of its own
        around = QVBoxLayout(self.window)
        around.setContentsMargins(0, 0, 0, 0)
        around.addWidget(self.page)
        self.page.show_profile(self.me)

    def show(self, width=1260, height=700):
        self.window.resize(width, height)
        self.window.show()
        QApplication.processEvents()
        return self.page

    def close(self):
        self.window.close()
        self.window.deleteLater()
        self.connection.close()


@pytest.fixture
def screen(tmp_path):
    apply_theme(QApplication.instance())
    made = []

    def make(**changes):
        made.append(Screen(tmp_path, **changes))
        return made[-1]
    yield make
    for one in made:
        try:
            one.close()
        except RuntimeError:
            pass


def begin(page, draft):
    page._change(draft)
    assert page.advice  # worked out now, not when Qt finds the time
    QApplication.processEvents()
    QApplication.processEvents()  # and laid out


def reader(page):
    return page.panel.reader.toPlainText()


def shown(page):
    return [card.suggestion.hero for card in page.panel.cards if card.isVisible()]


# Suggestions

def test_cards_appear_with_every_step_and_say_everything_to_a_screen_reader(screen):
    page = screen().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    assert shown(page)[0] == sid(1) and len(page.advice.suggestions) == 5
    said = page.panel.cards[0].accessibleName()
    for part in ("Sample Hero 01", "Reviewed +6", "Nobody of yours answers Sample Hero 02 yet", "Weakness",
                 "High confidence"):
        assert part in said
    page.enter(sid(1))
    QApplication.processEvents()
    assert sid(1) not in shown(page)
    page.undo()
    QApplication.processEvents()
    assert shown(page)[0] == sid(1)


def test_a_card_explains_and_the_hero_is_entered_by_its_button(screen):
    page = screen().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    assert not page.panel.is_open and page.grid.isVisible()
    QTest.mouseClick(page.panel.cards[0], Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert page.panel.is_open and not page.grid.isVisible() and not page.draft.picks(MINE)
    text = reader(page)
    for part in ("Reviewed knowledge", "counts +6", "high confidence", "reviewed 2027-01-05",
                 "The first skill removes the buff", "Watch for: Needs to act first.",
                 "Weaknesses and risks", "Not known", "Alternatives"):
        assert part in text
    page.panel.take_button.click()
    QApplication.processEvents()
    assert page.draft.picks(MINE) == (sid(1),)
    assert not page.panel.is_open and page.grid.isVisible()


def test_typing_brings_the_list_back_at_once(screen):
    page = screen().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    QTest.keyClick(page.search, Qt.Key.Key_2, Qt.KeyboardModifier.ControlModifier)
    assert page.panel.is_open and "Sample Hero 04" in reader(page)
    QTest.keyClicks(page.search, "20")
    assert not page.panel.is_open and page.grid.isVisible()
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert page.draft.picks(MINE) == (sid(20),)


def test_the_text_opens_and_closes_by_keyboard(screen):
    page = screen().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    for key, opened in ((Qt.Key.Key_1, True), (Qt.Key.Key_1, False), (Qt.Key.Key_5, True)):
        QTest.keyClick(page.search, key, Qt.KeyboardModifier.ControlModifier)
        assert page.panel.is_open == opened
    QTest.keyClick(page.search, Qt.Key.Key_Escape)
    assert not page.panel.is_open
    for button in (*page.panel.buttons.values(), page.panel.fold_button):
        assert button.focusPolicy() & Qt.FocusPolicy.TabFocus and button.accessibleName()


def test_a_suggestion_that_is_no_longer_made_cannot_be_entered(screen):
    page = screen().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    page.draft = page.draft.add(page.draft.actions[-1].__class__(Kind.PICK, MINE, sid(1)))
    page.refresh()  # the cards on the screen are from before
    page.enter_suggested(sid(1))
    page.enter_suggested(sid(30))
    assert page.draft.picks(MINE) == (sid(1),)


def test_looking_ahead_offers_no_way_to_enter(screen):
    page = screen().show()
    begin(page, drafted(MINE, picks=(20, 2)))
    page.panel.choose(0)
    assert page.advice.ahead and page.panel.take_button.isHidden()
    page.enter_suggested(sid(1))
    assert page.draft.picks(MINE) == (sid(20),)


def test_a_marked_hero_is_explained_too(screen):
    page = screen().show(2300, 1000)
    begin(page, drafted(THEIRS, picks=(2,)))
    page.search.setText("30")
    page._show_spotlight()
    assert "Nothing on record speaks for it here" in reader(page)
    page.search.clear()
    page._show_spotlight()
    assert "Answers Sample Hero 02" in reader(page)


def test_unreviewed_proposals_are_labelled_and_apart(screen):
    page = screen(entries=(*ENTRIES, entry("counter-new", (1,), (2,)))).show()
    begin(page, drafted(THEIRS, picks=(2,)))
    page.panel.choose(0)
    before, _, after = reader(page).partition("Not reviewed, and not counted")
    assert "Claim of counter-new." in after and "Claim of counter-new." not in before


def test_with_nothing_reviewed_it_points_to_the_review(screen):
    page = screen(entries=()).show()
    begin(page, drafted(THEIRS, picks=(2,)))
    went = []
    page.go.connect(went.append)
    assert not shown(page) and "no counter or synergy" in page.panel.message.text().lower()
    page.panel.message.linkActivated.emit("go:review")
    assert went == [Go.REVIEW]


# Whatever changes, the advice follows

def test_every_kind_of_change_reaches_the_advice(screen):
    one = screen()
    page = one.show()
    begin(page, drafted(THEIRS, picks=(2,)))
    assert shown(page)[0] == sid(1)
    one.profiles.set_unavailable(one.me, sid(1), True)
    page.roster_changed()
    assert sid(1) not in [s.hero for s in page.advice.suggestions]
    page.use_book(library(reviewed("counter-z", (20,), (2,))))
    assert evident(page.advice) == [sid(20)]
    page.use_book(library(*(reviewed(f"counter-{n}", (n,), (2,)) for n in (10, 11))))
    for style, first in ((Playstyle.CONTROL, 11), (Playstyle.TANK_TURN_TWO, 10)):
        one.profiles.set_playstyles(one.me, {style})
        page.advice_changed()
        assert page.advice.suggestions[0].hero == sid(first)
    page.choose_slot(Kind.PICK, THEIRS, 0)
    page.enter(sid(20))  # a correction: nothing is known about that hero
    assert not evident(page.advice)


def test_statistics_follow_the_league_if_the_player_says_so(screen, tmp_path):
    """Without a choice, a league that publishes no counted matches gives way to the top
    players, whose matches are counted (the owner's finding F10)."""
    stats = matches(tmp_path, enemies={(20, 2): (2_000, 0.55, 0.08)})
    one = screen(entries=(), stats=stats)
    page = one.show()
    begin(page, drafted(THEIRS, picks=(2,)))
    assert evident(page.advice) == [sid(20)]  # by themselves
    page._choose_group(None)  # the league's alone
    assert not page.advice.suggestions
    assert any("no league is chosen" in note.text for note in page.advice.notes)
    save_rank(one.settings, one.me, RankChoice(chosen="gold"))
    page.advice_changed()
    assert any("none for Gold" in note.text for note in page.advice.notes)
    page.panel._press(View.BASIS)
    assert page.panel.group.isVisible() and page.panel.group.count() == 2
    page.panel.group.setCurrentIndex(1)
    page.panel.group.activated.emit(1)
    assert evident(page.advice) == [sid(20)]
    assert "Top players" in page.advice.suggestions[0].reasons[0].source
    one.close()
    again = screen(entries=(), stats=stats).show()  # remembered for this profile
    assert evident(again.advice) == [sid(20)]


# Feedback

def test_feedback_is_kept_with_the_draft_and_goes_with_it(screen, monkeypatch):
    one = screen()
    page = one.show()
    begin(page, drafted(THEIRS, picks=(2,)))
    page.panel.choose(0)
    page.panel.helpful[True].click()
    QApplication.processEvents()
    assert page.panel.helpful[True].isChecked() and not page.panel.helpful[False].isChecked()
    (kept,) = from_text(one.drafts.running(one.me).feedback)
    assert (kept.step, kept.kind, kept.hero, kept.helpful) == (5, Kind.PICK, sid(1), True)
    page.panel.helpful[False].click()
    assert [f.helpful for f in from_text(one.drafts.running(one.me).feedback)] == [False]
    one.close()
    one = screen()  # a restart
    page = one.show()
    page.panel.choose(0)
    assert page.panel.helpful[False].isChecked()
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    page.end_draft()
    (stored,) = one.drafts.history(one.me)
    assert len(from_text(stored.feedback)) == 1 and page._feedback == ()
    one.drafts.delete(one.me, stored.id)
    assert one.connection.execute("SELECT feedback FROM drafts").fetchall() == []


def test_feedback_before_the_first_step_is_kept_with_it(screen):
    one = screen(ready=[sid(2)])
    page = one.show()
    page.panel.choose(0)
    page.panel.helpful[True].click()
    assert one.drafts.running(one.me) is None
    page.enter(sid(1))
    assert len(from_text(one.drafts.running(one.me).feedback)) == 1


# Filters

def test_filters_narrow_the_list_but_never_a_typed_name(screen):
    page = screen().show()
    assert page.model.rowCount() == COUNT and page.show_all_button.isHidden()
    page.element_filter.setCurrentIndex(1)
    page.element_filter.activated.emit(1)
    assert page.model.rowCount() == COUNT // 2 and page.show_all_button.isVisible()
    hidden = next(h for h in CATALOG.heroes if h.element != "Sample Red")
    QTest.keyClicks(page.search, hidden.name[-2:])
    assert hidden.id in [choice.hero.id for choice in page.model.items]
    page.search.clear()
    page.show_all_button.click()
    assert page.model.rowCount() == COUNT


def test_a_new_draft_and_another_profile_start_unfiltered(screen, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    one = screen()
    page = one.show()
    page.enter(sid(1))
    for start in (page.end_draft, lambda: page.show_profile(one.me)):
        page.class_filter.setCurrentIndex(1)
        page._filtered()
        start()
        assert page.class_filter.currentIndex() == 0 and page.show_all_button.isHidden()


# Shapes

SIZES = {(976, 550): Shape.SMALL, (1236, 670): Shape.STANDARD, (1896, 990): Shape.STANDARD,
         (2536, 990): Shape.WIDE, (3416, 1350): Shape.VERY_WIDE, (5096, 1350): Shape.VERY_WIDE,
         (3816, 2070): Shape.WIDE, (1056, 1830): Shape.PORTRAIT}


@pytest.fixture(params=[1.0, 1.7], ids=["ordinary", "large-text"])
def text_size(request):
    """Windows measures text about twice as wide in test runs without a screen."""
    app = QApplication.instance()
    before, font = QFont(app.font()), QFont(app.font())
    wanted = QFontMetricsF(font).horizontalAdvance("Whom to pick and why") * request.param
    for _ in range(4):
        font.setPointSizeF(font.pointSizeF() * wanted / QFontMetricsF(
            font).horizontalAdvance("Whom to pick and why"))
    app.setFont(font)
    yield request.param
    app.setFont(before)


def _parts(page):
    return [*page._panels.values(), page.centre, *(
        [] if page.panel.form is Form.STRIP else [page.panel])]


def _place(widget, page):
    return QRect(widget.mapTo(page, QPoint(0, 0)), widget.size())


@pytest.mark.parametrize("size", SIZES)
def test_every_shape_has_its_own_layout_without_overlap(screen, text_size, size):
    page = screen().show(*size)
    wide = drafted(THEIRS, picks=(2,))
    end = drafted(THEIRS, picks=(2, 1, 5, 8, 14, 16, 17, 18, 19, 21),
                  final=((MINE, 8), (THEIRS, 5)))
    for draft in (drafted(bans=()), wide, end):
        begin(page, draft)
        QApplication.processEvents()
        assert (page.width(), page.height()) == size and shape_of(page.size()) is SIZES[size]
        places = [_place(part, page) for part in _parts(page)]
        assert all(page.rect().contains(place) for place in places)
        assert not any(a.intersects(b) for n, a in enumerate(places) for b in places[n + 1:])
        cards = [card for card in page.panel.cards if card.isVisible()]
        for part in (*cards, *page.panel.buttons.values(), page.panel.fold_button):
            assert _place(page.panel, page).contains(_place(part, page))
        spots = [_place(card, page) for card in cards]
        assert not any(a.intersects(b) for n, a in enumerate(spots) for b in spots[n + 1:])
        assert all(place.width() >= 120 for place in spots)
        for label in page.findChildren(QLabel):
            if label.isVisible() and label.objectName() in ("mineTitle", "theirsTitle", "caption"):
                assert label.height() >= label.sizeHint().height()
    if SIZES[size] is Shape.PORTRAIT:
        assert places[0].top() == places[1].top() and places[2].top() > places[0].bottom()
        assert places[3].top() > places[2].bottom()
    elif SIZES[size] in (Shape.WIDE, Shape.VERY_WIDE):
        assert places[3].left() > places[2].right()
        begin(page, wide)
        assert len([card for card in page.panel.cards if card.isVisible()]) == 5
    if size[0] > 5000:  # the draft stays together in the middle
        assert places[0].left() > 600 and places[1].right() < size[0] - 600


@pytest.mark.parametrize("size", [(976, 550), (1236, 670)])
def test_the_open_text_fits_small_windows(screen, text_size, size):
    page = screen().show(*size)
    begin(page, drafted(THEIRS, picks=(2,)))
    for view in View:
        if page.panel.view is not view:
            page.panel._press(view)
        QApplication.processEvents()
        assert (page.width(), page.height()) == size
        assert page.panel.reader.height() >= 60
        assert page.rect().contains(_place(page.panel, page))


def test_going_through_all_shapes_leaves_the_smallest_size_alone(screen):
    page = screen().show(976, 600)
    begin(page, drafted(THEIRS, picks=(2,)))
    least = page.minimumSizeHint()
    for size in SIZES:
        page.window().resize(*size)
        QApplication.processEvents()
    page.window().resize(976, 600)
    QApplication.processEvents()
    now = page.minimumSizeHint()
    assert now.width() == least.width() and abs(now.height() - least.height()) <= 4
    assert (page.width(), page.height()) == (976, 600)


def test_folding_is_remembered_and_gives_the_list_the_room(screen):
    one = screen()
    page = one.show()
    begin(page, drafted(THEIRS, picks=(2,)))
    high = page.grid.height()
    page.panel.fold_button.click()
    QApplication.processEvents()
    QApplication.processEvents()
    assert page.grid.height() > high and not shown(page)
    one.close()
    page = screen().show()
    assert page.panel.is_folded
    page.panel.fold_button.click()
    QApplication.processEvents()
    assert shown(page)


def test_the_end_opens_the_review_where_there_is_room(screen):
    page = screen().show(2536, 990)
    begin(page, drafted(THEIRS, picks=(2, 1, 5, 8, 14, 16, 17, 18, 19, 21),
                        final=((MINE, 8), (THEIRS, 5))))
    # The plan for the fight comes first, and the review waits behind its button.
    assert page.panel.view is View.WHY and "Team Formation" in reader(page)
    page.window().resize(3416, 1350)
    QApplication.processEvents()
    assert page.panel.view is View.WHY and "Team Formation" in reader(page)
    page.panel._press(View.TEAM)
    assert "How the draft went" in reader(page)
    page.panel._press(View.WHY)
    page.undo()
    QApplication.processEvents()
    assert page.panel.view is View.WHY


# Speed

def test_advice_stays_within_its_budget_with_394_heroes(screen):
    """100 ms here, so that a slow PC stays well below half a second, drawing included."""
    many = parse_catalog(dataset(*(hero(n, skills=[{
        "slot": 1, "name": "Sample Skill", "description": f"Sample text 1 of hero {n}, which "
        "removes one invented buff from the target."}]) for n in range(1, 395))), approved=frozenset())
    entries = [reviewed(f"counter-{n}", (n,), (n % 9 + 1,)) for n in range(10, 390)]
    page = screen(catalog=many, entries=entries, ready=[sid(n) for n in range(1, 395)]).show()
    page.draft = drafted(THEIRS, picks=(2, 1, 5, 8, 14))
    page.refresh()
    took = []
    for _ in range(5):
        page._ask.start()
        started = time.perf_counter()
        assert page.advice.target is not None
        took.append(time.perf_counter() - started)
    assert min(took) < 0.1


def test_entering_does_not_wait_for_advice(screen):
    page = screen().show()
    before = page._advice
    page.enter(sid(1))
    assert page.slots[Kind.PRE_BAN, MINE, 0].name == "Sample Hero 01"
    assert page._advice is before and page._ask.isActive()
    QApplication.processEvents()
    assert page._advice is not before


def test_a_damaged_setting_or_feedback_changes_nothing_else(screen):
    one = screen()
    one.settings.set(f"advice_statistics:{one.me}", "nonsense")
    one.settings.set(f"rank:{one.me}", "{")
    one.drafts.keep(one.me, json.dumps(drafted(THEIRS, picks=(2,)).to_dict()), feedback="{")
    page = one.show()
    page.show_profile(one.me)
    assert page.advice.suggestions and page._feedback == () and page._group is None


@pytest.mark.parametrize("first", [MINE, THEIRS])
def test_a_whole_draft_with_its_advice_works_with_the_network_off(screen, monkeypatch, first):
    def refuse(*args, **kwargs):
        raise AssertionError("The draft tried to use the network")
    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    page = screen().show()
    page.set_first(first)
    others, followed = iter((20, 21, 22, 23, 2, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33)), 0
    while not page.draft.finished:
        target, advice = page.target, page.advice
        if target.side is MINE and advice.suggestions and not advice.ahead:
            page.enter_suggested(advice.suggestions[0].hero)
            followed += 1
        elif target.kind is Kind.FINAL_BAN:
            page.enter(page.draft.legal(target.kind, target.side,
                                        page.draft.picks(target.side.other))[0])
        else:
            page.enter(sid(next(others)))
    assert followed >= 2 and not page.draft.problems()
    assert page.advice.review and page.message.isHidden()


# What the independent review of 2026-12-24 found

def test_a_double_click_on_the_button_enters_one_hero(screen):
    page = screen().show(2536, 990)  # here the button stays, with the next hero on it
    begin(page, drafted(MINE, picks=(20, 2, 21)))  # two picks are due
    button = page.panel.take_button
    assert button.isVisible()
    for click in (QTest.mouseClick, QTest.mouseDClick):
        click(button, Qt.MouseButton.LeftButton)
        assert page.advice
        QApplication.processEvents()
    # Hero 1 is meant for the protected third place, so its partner comes first.
    assert page.draft.picks(MINE) == (sid(20), sid(5))
    QTest.qWait(QApplication.doubleClickInterval() + 30)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert len(page.draft.picks(MINE)) == 3


def test_with_the_text_open_enter_means_the_explained_hero(screen):
    page = screen().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    QTest.keyClick(page.search, Qt.Key.Key_Down)  # marks a hero of the list
    page.panel.choose(0)
    names = [s.hero for s in page.advice.suggestions]
    QTest.keyClick(page.search, Qt.Key.Key_Down)
    assert not page.grid.isVisible() and page.panel.explained() == names[1]
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert page.draft.picks(MINE) == (names[1],)


@pytest.mark.parametrize("view", [View.ENEMY, View.TEAM, View.BASIS])
def test_with_another_text_open_enter_enters_nobody(screen, view):
    page = screen().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    QTest.keyClick(page.search, Qt.Key.Key_Down)
    page.panel._press(view)
    for key in (Qt.Key.Key_Down, Qt.Key.Key_Return):
        QTest.keyClick(page.search, key)
    assert page.draft.picks(MINE) == ()


def test_ahead_enter_enters_nobody(screen):
    page = screen().show()
    begin(page, drafted(MINE, picks=(20, 2)))
    page.panel.choose(0)
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert page.draft.picks(MINE) == (sid(20),) and page.draft.picks(THEIRS) == (sid(2),)


def test_the_link_switches_the_top_players_statistics_on(screen, tmp_path):
    one = screen(entries=(), stats=matches(tmp_path, enemies={(20, 2): (2_000, 0.55, 0.08)}))
    page = one.show()
    page._choose_group(None)  # only after the player asked for the league's alone
    begin(page, drafted(THEIRS, picks=(2,)))
    assert page.panel.top_button.isVisible()
    assert "top players" in page.panel.top_button.text().lower()
    QTest.mouseClick(page.panel.top_button, Qt.MouseButton.LeftButton)
    assert evident(page.advice) == [sid(20)]
    assert page.panel.group.currentText() == "Top players"


def test_a_place_clicked_out_of_turn_says_so(screen):
    page = screen().show()
    begin(page, drafted(MINE, picks=(20, 2)))
    page.choose_slot(Kind.PICK, MINE, 1)
    assert page.advice.ahead and "not your turn" in page.panel.message.text()


def test_the_button_is_one_tab_from_the_search_field(screen):
    page = screen().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    page.window().activateWindow()
    page.panel.choose(0)
    QApplication.processEvents()
    page.search.setFocus()
    QTest.keyClick(page.search, Qt.Key.Key_Tab)
    assert QApplication.focusWidget() is page.panel.take_button


@pytest.mark.parametrize("size", [(1236, 620), (1512, 740)])
def test_cards_in_ordinary_windows_have_room_for_a_reason_and_a_weakness(screen, size):
    page = screen().show(*size)
    begin(page, drafted(THEIRS, picks=(2,)))
    card = page.panel.cards[0]
    line = QFontMetricsF(card.font()).height()
    assert card.height() >= 46 + 3 * line
