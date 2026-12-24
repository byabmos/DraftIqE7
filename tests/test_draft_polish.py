"""Small things on the draft screen that matter under a running clock."""

import json
from dataclasses import replace

import pytest
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QContextMenuEvent, QFontMetricsF, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from draftiqe7 import nicknames
from draftiqe7.backup import checking
from draftiqe7.coach.model import Go
from draftiqe7.db.database import open_database
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.draft.state import Kind, Side
from draftiqe7.models.hero import parse_catalog
from draftiqe7.stats.rank import RankChoice, load_rank, save_rank
from draftiqe7.ui.advice_panel import LOW_CARD, Why, strength_text, why_of
from draftiqe7.ui.draft_page import MET_FIRST
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.theme import apply_theme
from hero_datasets import dataset, hero
from coach_world import matches
from test_advice_panel import Screen, begin, drafted, shown

MINE, THEIRS = Side.MINE, Side.THEIRS
CATALOG = parse_catalog(
    dataset(*(hero(n, name=f"Sample Hero {n:02}") for n in range(1, 31))), approved=frozenset())


@pytest.fixture
def start(tmp_path):
    opened = []

    def _start(catalog=CATALOG, size=(1260, 760)):
        connection = open_database(tmp_path / f"user{len(opened)}.db")
        window = MainWindow(connection, catalog, tmp_path)
        window.resize(*size)
        window.tabs.setCurrentWidget(window.draft_page)
        window.show()
        QApplication.processEvents()
        opened.append((window, connection))
        return window

    yield _start
    for window, connection in opened:
        window.close()
        window.deleteLater()
        connection.close()


@pytest.fixture
def page(start):
    return start().draft_page


def name(number):
    return f"sample:{number}"


def type_heroes(page, *numbers):
    for number in numbers:
        QTest.keyClicks(page.search, f"{number:02}")
        QTest.keyClick(page.search, Qt.Key.Key_Return)


def mouse(page, place, *kinds):
    """The events a real mouse makes on one tile of the list."""
    view = page.grid.viewport()
    at = page.grid.visualRect(page.model.index(place)).center()
    left = Qt.MouseButton.LeftButton
    for kind in kinds:
        held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else left
        QApplication.sendEvent(view, QMouseEvent(
            kind, at, view.mapToGlobal(at), left, held, Qt.KeyboardModifier.NoModifier))
        QApplication.processEvents()


def click(page, place):
    mouse(page, place, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease)


def double_click(page, place):
    click(page, place)
    mouse(page, place, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick,
          QEvent.Type.MouseButtonRelease)


def entered(page):
    return [action.hero for action in page.draft.actions]


# A double click is one choice


def test_a_double_click_enters_one_hero(page):
    double_click(page, 2)
    assert entered(page) == [name(3)]


def test_a_double_click_at_the_final_ban_does_not_ban_for_the_opponent(page):
    type_heroes(page, *range(1, 15))
    assert page.where.text() == "Your final ban"
    double_click(page, 1)
    assert len(entered(page)) == 15 and page.draft.actions[-1].side is MINE


def test_two_quick_clicks_on_two_heroes_enter_both(page):
    click(page, 2)
    click(page, 6)
    assert len(entered(page)) == 2


def test_a_click_on_the_same_place_counts_again_after_a_moment(page):
    click(page, 2)
    QTest.qWait(QApplication.doubleClickInterval() + 50)
    click(page, 2)
    assert len(entered(page)) == 2


# Nicknames, initials and "ml"

# Names and elements the initials and "ml" can be tried on. Real data only has such shapes.
_SHAPES = [("Sample Violet", "Sample Red"), ("Arbiter Sample", "Dark"),
           ("Blood Blade Karin", "Sample Blue"), ("Karin", "Sample Blue"),
           ("Sample of the Night", "Light"), ("Night Sample", "Sample Blue"),
           ("Gravel", "Sample Red")]
_PLAIN = parse_catalog(dataset(*(hero(n) for n in range(1, 8))), approved=frozenset())
NAMED = replace(_PLAIN, heroes=tuple(
    replace(one, name=shape[0], element=shape[1])
    for one, shape in zip(_PLAIN.heroes, _SHAPES, strict=True)))


def marked(page, text):
    page.search.clear()
    page.search.setText(text)
    index = page.grid.currentIndex()
    return page.model.items[index.row()].hero.name if index.isValid() else None


def test_initials_find_a_hero_with_and_without_the_small_words(start):
    page = start(NAMED).draft_page
    assert marked(page, "bbk") == "Blood Blade Karin"
    assert marked(page, "sotn") == marked(page, "sn") == "Sample of the Night"
    assert marked(page, "karin") == "Karin"  # a whole name stays first


def test_ml_asks_for_the_light_and_dark_versions(start):
    page = start(NAMED).draft_page
    assert marked(page, "ml sample") == "Sample of the Night"  # not Sample Violet
    assert [choice.hero.name for choice in page.model.items] == [
        "Sample of the Night", "Arbiter Sample"]
    assert marked(page, "ml night") == "Sample of the Night"


def test_one_or_two_letters_never_mark_a_hero_inside_a_word(start):
    page = start(NAMED).draft_page
    assert marked(page, "av") is None  # inside "Gravel" only
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert entered(page) == []
    assert marked(page, "rav") == "Gravel"  # three letters may


def test_an_own_nickname_is_kept_for_the_profile_and_found(start):
    window = start(NAMED)
    page = window.draft_page
    page.search.setText("arby")
    assert page.nickname_button.isVisible() and "arby" in page.nickname_button.text()
    dialog = page.nickname_dialog("arby")
    dialog.hero.setText("arbiter")
    dialog.add()
    page._read_preferences()
    assert marked(page, "arby") == "Arbiter Sample"
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert entered(page) == ["sample:2"]

    first = window.current_profile_id()
    window.create_profile("Second")
    page.search.setText("arby")
    assert page.model.items == []  # another profile, other nicknames
    window.profiles.setCurrentIndex(window.profiles.findData(first))
    assert nicknames.load(window.settings, first) == {"arby": "sample:2"}
    assert checking.profile_of_setting(f"nicknames:{first}") == ("nicknames:", first)


def test_a_nickname_needs_one_hero_and_can_be_removed(start):
    page = start(NAMED).draft_page
    dialog = page.nickname_dialog()
    dialog.nickname.setText("sam")
    dialog.hero.setText("sample")  # several fit
    dialog.add()
    assert dialog.list.count() == 0 and dialog.said.text()
    dialog.hero.setText("Gravel")
    dialog.add()
    dialog.list.setCurrentRow(0)
    dialog.remove()
    assert dialog.list.count() == 0 and nicknames.load(page._settings, page._profile_id) == {}


def test_damaged_nicknames_are_left_out(page):
    for stored in ("not json", "[1]", '{"a": 3, "  ": "x"}'):
        page._settings.set(f"nicknames:{page._profile_id}", stored)
        assert nicknames.load(page._settings, page._profile_id) == {}


# Alt+1 to Alt+5 enters a suggestion (the invented game of the coach's tests)


@pytest.fixture
def advised(tmp_path):
    apply_theme(QApplication.instance())
    made = []

    def make(**changes):
        made.append(Screen(tmp_path, **changes))
        return made[-1]
    yield make
    for one in made:
        one.close()


def alt(page, number):
    QTest.keyClick(page.search, Qt.Key(Qt.Key.Key_0 + number), Qt.KeyboardModifier.AltModifier)
    QApplication.processEvents()


def test_alt_and_a_number_enters_that_suggestion(advised):
    page = advised().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    second = page.advice.suggestions[1].hero
    alt(page, 2)
    assert page.draft.picks(MINE) == (second,)


def test_a_suggestion_with_no_card_on_screen_is_shown_before_it_is_entered(advised):
    page = advised().show(1000, 620)
    begin(page, drafted(THEIRS, picks=(2,)))
    assert len(shown(page)) < 5 == len(page.advice.suggestions)
    fifth = page.advice.suggestions[4].hero
    alt(page, 5)
    assert not page.draft.picks(MINE) and page.panel.is_open
    alt(page, 5)
    assert page.draft.picks(MINE) == (fifth,)


def test_alt_enters_nothing_when_it_is_not_the_players_turn(advised):
    page = advised().show()
    begin(page, drafted(MINE, picks=(20, 2)))
    assert page.advice.ahead
    alt(page, 1)
    assert page.draft.picks(MINE) == ("sample:20",)


# The opponent's list begins with the heroes met often


def listed(page, most=4):
    return [(choice.hero.id, choice.note) for choice in page.model.items[:most]]


def test_the_opponents_list_begins_with_heroes_often_picked(advised, tmp_path):
    one = advised(stats=matches(tmp_path))  # hero 1 is picked most, then 2, 3 and so on
    save_rank(one.settings, one.me, RankChoice(chosen="gold", comparison=None))
    page = one.show()
    page._choose_group(None)  # the league's alone
    begin(page, drafted(THEIRS, picks=()))
    assert listed(page, 1)[0][1] == ""  # no figures for Gold here: the order stays
    page._choose_group("top")
    begin(page, drafted(THEIRS, picks=()))
    assert page.where.text() == "Opponent's pick 1"
    assert listed(page) == [(f"sample:{n}", "Often picked") for n in (1, 2, 3, 4)]
    assert page.model.items[MET_FIRST].note == ""
    tip = page.model.index(0).data(Qt.ItemDataRole.ToolTipRole)
    assert "Often picked: Top players" in tip and "strong" not in tip.lower()


def test_the_players_own_picks_and_a_typed_name_keep_their_order(advised, tmp_path):
    one = advised(stats=matches(tmp_path), ready=("sample:30",))
    page = one.show()
    page._choose_group("top")
    begin(page, drafted(MINE, picks=()))
    assert page.model.items[0].hero.id == "sample:30" and not page.model.items[0].note
    begin(page, drafted(THEIRS, picks=()))
    page.search.setText("2")
    assert all(not choice.note for choice in page.model.items)


def test_often_pre_banned_heroes_lead_the_opponents_pre_bans(advised, tmp_path):
    one = advised(stats=matches(tmp_path))
    page = one.show()
    page._choose_group("top")
    begin(page, drafted(MINE, bans=(37, 38), picks=()))
    assert page.where.text() == "Opponent's pre-ban"
    assert listed(page, 1) == [("sample:40", "Often pre-banned")]  # pre-banned most


# With nothing reviewed, one button


def test_one_button_uses_the_top_players_counted_matches(advised, tmp_path):
    stats = matches(tmp_path, enemies={(20, 2): (2_000, 0.55, 0.08)})
    one = advised(entries=(), stats=stats)
    page = one.show(1000, 620)
    page._choose_group(None)  # by themselves the top players' would be used already
    begin(page, drafted(THEIRS, picks=(2,)))
    button = page.panel.top_button
    assert button.isVisible() and button.accessibleName() == "Use top players' counted matches"
    assert not page.advice.suggestions  # the player chose the league
    button.click()
    assert [s.hero for s in page.advice.suggestions] == ["sample:20"]
    QApplication.processEvents()
    assert not button.isVisible()


# A card says why, also where there is room for one line only


def whys(page):
    wide = QFontMetricsF(page.font())
    return [card.why.fitted(wide, 10_000) for card in page.panel.cards if card.isVisible()]


def test_a_card_says_vs_an_enemy_or_with_one_of_the_team(advised):
    page = advised().show(1000, 570)
    begin(page, drafted(THEIRS, picks=(2,)))
    assert page.panel.cards[0].height() < LOW_CARD
    assert whys(page)[0] == "vs Sample Hero 02"
    begin(page, drafted(THEIRS, picks=(20, 5)))  # hero 1 works with hero 5
    assert "with Sample Hero 05" in [
        why_of(s, page.advice, page._name).fitted(QFontMetricsF(page.font()), 10_000)
        for s in page.advice.suggestions]


def test_a_ban_card_says_whom_it_counters(advised):
    page = advised(ready=("sample:2",)).show(1000, 570)
    begin(page, drafted(MINE, bans=(), picks=()))
    assert page.where.text() == "Your pre-ban"
    assert whys(page)[0] == "counters Sample Hero 02"


def test_a_long_name_is_shortened_to_initials_and_the_last_word():
    why = Why("vs", "Sample Monarch of the Sword", 1)
    metrics = QFontMetricsF(QApplication.instance().font())
    assert why.fitted(metrics, 10_000) == "vs Sample Monarch of the Sword +1"
    assert why.fitted(metrics, 40) == "vs S. M. Sword +1"


def test_a_card_states_how_strong_its_evidence_is(advised):
    page = advised().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    assert strength_text(page.advice.suggestions[0]).startswith("High confidence · Reviewed +6")


# "Why not this hero?"


def test_any_marked_hero_can_be_asked_about_and_is_answered(advised):
    page = advised().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    assert not page.why_button.isVisible()  # nothing is marked
    page.search.setText("30")
    assert page.why_button.isVisible()
    page.why_button.click()
    QApplication.processEvents()
    text = page.panel.reader.toPlainText()
    assert page.panel.is_open and "Why it is not suggested: Nothing on record" in text
    assert not page.draft.picks(MINE)


def test_the_answer_for_a_suggested_hero_offers_to_enter_it(advised):
    page = advised().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    page.search.setText("03")
    QTest.keyClick(page.search, Qt.Key.Key_0, Qt.KeyboardModifier.ControlModifier)
    QTest.qWait(250)  # the list's own look at the marked hero must not take the button away
    assert page.panel.take_button.isVisible()


def test_a_right_click_asks_and_enters_nothing(advised):
    page = advised().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    view = page.grid.viewport()
    at = page.grid.visualRect(page.model.index(2)).center()
    QTest.mouseClick(view, Qt.MouseButton.RightButton, pos=at)
    QApplication.sendEvent(view, QContextMenuEvent(
        QContextMenuEvent.Reason.Mouse, at, view.mapToGlobal(at)))
    QApplication.processEvents()
    assert page.panel.is_open and page.draft.picks(MINE) == ()


def test_bans_are_answered_too(advised):
    page = advised(ready=("sample:2",)).show()
    begin(page, drafted(MINE, bans=(), picks=()))
    page.search.setText("30")
    page.why_button.click()
    assert "Nothing on record speaks for it here" in page.panel.reader.toPlainText()


def test_the_list_does_not_move_when_the_button_appears(advised):
    page = advised().show()
    begin(page, drafted(THEIRS, picks=(2,)))
    before = page.grid.mapTo(page, QPoint(0, 0))
    page.search.setText("Sample Hero 30")  # the whole name: no other button comes with it
    QApplication.processEvents()
    assert page.why_button.isVisible() and page.grid.mapTo(page, QPoint(0, 0)) == before


# The stages of a draft have names


def stage(page):
    word = page.stages.words[page.stages.now]
    return word.text(), word.font().bold() and word.font().underline()


def test_the_stage_is_named_and_follows_the_draft(page):
    assert stage(page) == ("Pre-bans", True)
    type_heroes(page, 1, 2, 3, 4)
    assert stage(page) == ("Picks", True)
    type_heroes(page, *range(5, 15))
    assert stage(page) == ("Final bans", True)
    type_heroes(page, 6, 5)
    assert stage(page) == ("Result", True)
    assert page.stages.accessibleName() == "Stage of the draft: Result"


def test_the_stage_is_always_in_view(start):
    for size in ((1000, 640), (1920, 1080)):
        page = start(size=size).draft_page
        word = page.stages.words[page.stages.now]
        assert word.isVisible() and page.rect().contains(word.mapTo(page, word.rect().center()))
    assert all(word.isVisible() for word in page.stages.words)


# One league: the profile's


def test_the_league_chosen_under_statistics_is_the_drafts(start):
    window = start()
    page, stats = window.draft_page, window.stats_page
    stats.mine.setCurrentIndex(stats.mine.findData("master"))
    assert page.league.currentData() == page.draft.league == "master"
    type_heroes(page, 1, 2, 3, 4, 5)
    stats.mine.setCurrentIndex(stats.mine.findData("gold"))  # also in the running draft
    assert page.draft.league == "gold" and len(entered(page)) == 5


def test_the_league_chosen_on_the_draft_is_the_profiles(start):
    window = start()
    page = window.draft_page
    page.league.setCurrentIndex(page.league.findData("champion"))
    assert window.stats_page.mine.currentData() == "champion"
    first = window.current_profile_id()
    assert load_rank(window.settings, first).current == "champion"
    window.create_profile("Second")
    assert page.draft.league is None and page.league.currentData() is None
    window.profiles.setCurrentIndex(window.profiles.findData(first))
    assert page.draft.league == "champion"


# Without hero data the draft page leads to collecting it


def test_without_hero_data_the_draft_page_says_how_to_get_it(start):
    window = start(parse_catalog(dataset(hero(1)), approved=frozenset()))
    window.use_catalog(replace(window.catalog, heroes=()))
    page = window.draft_page
    assert "No hero data yet" in page.empty.accessibleName()
    assert "Collect hero data" in page.empty.accessibleName()
    assert page.advice.nothing.go is Go.DATA and "Roster" not in page.advice.nothing.text
    assert "Get hero data" in page.panel.message.text()
    page.panel.message.linkActivated.emit("go:data")
    assert window.tabs.currentWidget() is window.settings_page


def test_importing_a_data_pack_has_one_name(start):
    window = start()
    assert window.pack_button.text() == window.updates_section.pack_button.text()


# A hero an update removed keeps the name; changing the first pick is announced


def without(catalog, number):
    return replace(catalog, heroes=tuple(h for h in catalog.heroes if h.id != name(number)))


def test_a_removed_hero_keeps_the_name_in_running_and_old_drafts(start, monkeypatch):
    window = start()
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *args, **kwargs: QMessageBox.StandardButton.Yes)
    type_heroes(window.draft_page, 1, 2, 3, 4, 5, 6)
    window.draft_page.end_draft()
    type_heroes(window.draft_page, 7, 8, 9, 10, 11)
    window.use_catalog(without(without(CATALOG, 5), 11))
    page = window.draft_page
    assert page.slots[Kind.PICK, MINE, 0].name == "Sample Hero 11"  # the running draft
    assert page._name(name(5)) == "Sample Hero 05"  # an ended one
    dialog = page.history_dialog()
    mine = dialog.table.item(0, 3).text()
    dialog.deleteLater()
    assert "Sample Hero 05" in mine and "Unknown" not in mine


def test_a_draft_stored_without_names_still_shows_its_removed_hero(start):
    window = start()
    type_heroes(window.draft_page, 5)
    record = window.draft_page.draft.to_dict()  # as drafts were stored before
    DraftRepository(window._connection).keep(window.current_profile_id(), json.dumps(record))
    window.draft_page.show_profile(window.current_profile_id())
    window.use_catalog(without(CATALOG, 5))
    assert window.draft_page.slots[Kind.PRE_BAN, MINE, 0].name == f"Unknown hero ({name(5)})"


def test_changing_the_first_pick_says_that_the_teams_change_places(page):
    said = []
    page.kept.connect(said.append)
    page.set_first(THEIRS)
    page.set_first(MINE)
    type_heroes(page, 1, 2, 3, 4)  # pre-bans stay where they are
    page.set_first(THEIRS)
    assert said == []
    type_heroes(page, 5)
    page.set_first(MINE)
    assert len(said) == 1 and "change" in said[0]
    assert page.draft.picks(MINE) == (name(5),)
