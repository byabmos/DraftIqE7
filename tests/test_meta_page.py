"""Meta: what others play, and who beats a hero, with invented heroes, matches and entries."""

import json
from datetime import date
from functools import partial

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.knowledge.book import KnowledgeBook, open_book
from draftiqe7.knowledge.entries import parse_entries
from draftiqe7.models.hero import NO_DATA, parse_catalog
from draftiqe7.models.rta_stats import HeroRates, Meeting
from draftiqe7.portraits import PortraitStore
from draftiqe7.roster import Readiness
from draftiqe7.stats import TOP, RankChoice, StatsBook, StatsStore
from draftiqe7.stats.rank import save_rank
from draftiqe7.ui import main_window
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.meta_facts import Layer, MetaFacts, Question, figures, remark
from draftiqe7.ui.meta_page import MetaPage
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import apply_theme
from hero_datasets import dataset, hero
from stats_samples import TODAY, counted, days_before, rates, sid
from test_knowledge import DAY, basis, entry, file, reviewed

TEXTS = {1: "Attacks all enemies with a storm.",
         5: "After suffering an attack that targets all allies, counterattacks.",
         6: "After an ally uses an attack that targets all enemies, heals."}
FOES = {sid(1): {sid(2): Meeting(900, 0.4, -0.1), sid(3): Meeting(900, 0.62, 0.1),
                 sid(4): Meeting(900, 0.56, -0.09), sid(7): Meeting(40, 0.2, -0.3)},
        sid(2): {sid(1): Meeting(900, 0.6, 0.1)}}
MATES = {sid(1): {sid(2): Meeting(900, 0.65, 0.12), sid(3): Meeting(900, 0.4, -0.1)}}


def words(number):
    return f"Sample text. {TEXTS.get(number, 'Attacks the enemy.')}"


def heroes(**changes):
    return parse_catalog(dataset(*(hero(n, changes=changes.get(f"h{n}"), skills=[
        {"slot": 1, "name": "Sample Skill", "description": words(n)}])
        for n in range(1, 31))), approved=frozenset())


def entries():
    return [reviewed("counter-a", (3,), (1,), claim="It takes away what hero 1 needs.",
                     rests_on=[basis(3, text=words(3))]),
            reviewed("counter-b", (7, 8), (1,), trust="uncertain"),
            reviewed("counter-c", (1,), (9,)), reviewed("synergy-a", (1, 10)),
            entry("counter-p", (12,), (1,))]


def matches(**changes):
    return counted(enemies=FOES, partners=MATES, **changes)


@pytest.fixture
def store(tmp_path):
    return StatsStore(tmp_path)


@pytest.fixture
def facts(store):
    def _facts(*snapshots, today=TODAY, raw=None):
        store.save(snapshots)
        catalog = heroes()
        book = KnowledgeBook(parse_entries(file(*(entries() if raw is None else raw))), catalog,
                             today=DAY)
        return MetaFacts(StatsBook(store, lambda: today), catalog, book)
    return _facts


def told(found, question, layer):
    return {answer.heroes: answer for answer in found.answers[question].get(layer, ())}


# What is said


def test_the_three_kinds_of_knowledge_stay_apart(facts):
    found = facts(matches()).of(sid(1), TOP)
    beats = Question.BEATS
    assert set(found.answers[beats]) == set(Layer)
    assert list(told(found, beats, Layer.COUNTED)) == [(sid(2),)]
    assert list(told(found, beats, Layer.CHECKED)) == [(sid(3),), (sid(7), sid(8))]
    assert list(told(found, beats, Layer.SKILLS)) == [(sid(5),)]
    assert list(told(found, Question.STRONG, Layer.COUNTED)) == [(sid(3),)]
    assert list(told(found, Question.STRONG, Layer.CHECKED)) == [(sid(9),)]
    assert list(told(found, Question.WITH, Layer.COUNTED)) == [(sid(2),)]
    assert list(told(found, Question.WITH, Layer.CHECKED)) == [(sid(10),)]
    assert list(told(found, Question.WITH, Layer.SKILLS)) == [(sid(6),)]


def test_a_matchup_is_turned_round_for_the_hero_who_won_it(facts):
    found = facts(matches()).of(sid(1), TOP)
    answer = told(found, Question.BEATS, Layer.COUNTED)[(sid(2),)]
    assert answer.says == "Won 60% of 900 matches"
    assert "Sample Hero 2 against Sample Hero 1: won 60.0% of 900" in answer.more
    assert "10.0 points more" in answer.more and "95% range 56.8% to 63.2%" in answer.more
    # The same matches, asked from the other side
    other = facts().of(sid(2), TOP)
    assert told(other, Question.STRONG, Layer.COUNTED)[(sid(1),)].says == "Lost 60% of 900 matches"


def test_neither_few_matches_nor_a_smaller_defeat_beat_anybody(facts):
    counted_ = told(facts(matches()).of(sid(1), TOP), Question.BEATS, Layer.COUNTED)
    assert (sid(7),) not in counted_  # 40 matches
    assert (sid(4),) not in counted_  # did better than expected, and lost 56% all the same


def test_the_words_of_the_skill_and_the_conditions_can_be_read(facts):
    found = facts(matches()).of(sid(1), TOP)
    assert TEXTS[5] in told(found, Question.BEATS, Layer.SKILLS)[(sid(5),)].more
    checked = told(found, Question.BEATS, Layer.CHECKED)
    assert "checked on" in checked[(sid(3),)].more
    assert checked[(sid(7), sid(8))].says.startswith("Probably: ")


def test_a_proposal_is_never_an_answer(facts):
    found = facts(matches(), raw=[entry("counter-p", (12,), (1,))]).of(sid(1), TOP)
    assert Layer.CHECKED not in found.answers[Question.BEATS]


def test_matchups_are_named_as_those_of_top_players_and_nothing_else_is_filled_in(facts):
    asked = facts(matches(), rates("gold"))
    found = asked.of(sid(1), "gold")
    assert found.origin.group == "gold" and found.counted.group == TOP
    assert [value for value, _ in figures(found)] == ["30.0%", "10.0%", "52.0%"]
    nobody = asked.of(sid(3), "gold")
    assert nobody.stats is None and figures(nobody) == []
    assert asked.of(sid(1), "legend").origin is None  # a league without figures stays without


def test_the_lists_of_a_league(facts):
    league = rates("gold", heroes={
        sid(1): HeroRates(0.3, 0.5, 0.1), sid(2): HeroRates(0.2, 0.5, 0.4),
        sid(3): HeroRates(0.01, 0.5, 0.9)})
    seen = facts(league).overview("gold")
    assert [entry.hero for entry in seen.picked] == [sid(1), sid(2), sid(3)]
    assert not seen.before_the_pick
    assert [entry.hero for entry in seen.banned] == [sid(2), sid(1)]  # hero 3: three matches?
    assert seen.banned[0].share == 0.4 and seen.rising == ()


def test_top_players_have_pre_bans_and_what_rises(facts):
    seen = facts(counted(days_before(9), battles=900, factor=0.8), matches()).overview(TOP)
    assert seen.before_the_pick and seen.banned[0].hero == sid(8)
    assert seen.rising and all(entry.exact.startswith("+") for entry in seen.rising)
    assert seen.rising[0].note.startswith("now ")


def test_old_figures_say_so(facts):
    asked = facts(matches(), today=days_before(-40))
    assert "Out of date: 40 days old" in asked.overview(TOP).warning
    assert "Out of date" in asked.of(sid(1), TOP).warning


def test_a_hero_changed_in_the_middle_of_the_matches_says_so(store):
    store.save([matches()])
    book = KnowledgeBook()
    asked = MetaFacts(StatsBook(store, lambda: TODAY),
                      heroes(h1=["2026-05-10"], h2=["2026-04-10"]), book)
    assert "changed this hero on 10 May 2026" in remark(asked.of(sid(1), TOP), "")
    assert remark(asked.of(sid(2), TOP), "") == ""  # all matches are later
    assert remark(asked.of(sid(8), TOP), "") == (
        "Only 36 matches, too few to say how often it wins.")


def test_without_any_figures_entries_and_skills_still_answer(facts):
    found = facts().of(sid(1), "gold")
    assert set(found.answers[Question.BEATS]) == {Layer.CHECKED, Layer.SKILLS}
    assert MetaFacts(None, NO_DATA, KnowledgeBook()).overview(TOP).origin is None


# The page


@pytest.fixture
def open_page(tmp_path, store, monkeypatch):
    apply_theme(QApplication.instance())
    monkeypatch.setenv("DRAFTIQE7_REDUCED_MOTION", "1")
    made = []

    def _open(*snapshots, size=(1260, 700), league="gold", ready=(3, 5, 6), catalog=None,
              show=True):
        store.save(snapshots)
        catalog = catalog or heroes()
        db = open_database(tmp_path / "user.db")
        profiles, settings = ProfileRepository(db), AppSettings(db)
        profile = (profiles.list() or [profiles.create("Sample")])[0].id
        for number in ready:
            profiles.set_readiness(profile, sid(number), Readiness.READY)
        profiles.set_readiness(profile, sid(2), Readiness.PLANNED)
        save_rank(settings, profile, RankChoice(chosen=league))
        art = ArtLoader(PortraitStore(None))
        page = MetaPage(profiles, settings, StatsBook(store, lambda: TODAY), catalog,
                        HeroPictures(PortraitStore(None)), art,
                        KnowledgeBook(parse_entries(file(*entries())), catalog, today=DAY))
        art.setParent(page)
        page.used = profiles, settings, profile
        page.show_profile(profile)
        page.resize(*size)
        made.append((page, art, db))
        if show:
            page.show()
            settle(page)
        return page

    yield _open
    for page, art, db in made:
        page.finish()
        art.finish()
        page.close()
        page.deleteLater()
        db.close()


def settle(page):
    for _ in range(6):  # an answer may lead to the next question
        page._reading._pool.waitForDone()
        for _ in range(3):
            QApplication.processEvents()
    assert not page.busy


def ask(page, words):
    page.activateWindow()
    page.search.setFocus()
    QTest.keyClicks(page.search, words)
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    settle(page)


def rows(page, question=Question.BEATS):
    return {block.layer: [row.lines[0].hero_id for row in block.rows]
            for block in page.sections[question].blocks}


def test_a_hidden_page_reads_nothing(open_page, monkeypatch):
    page = open_page(matches(), show=False)
    assert not page.busy and page.overview is None


def test_the_first_view_and_its_one_line_about_the_figures(open_page):
    page = open_page(matches(), rates("gold"))
    assert page.views.currentWidget() is page.first
    assert page.picked_title.text() == "Picked most in Gold"
    assert page.banned.title.text() == "Banned most, after the pick"
    assert page.cards[0].accessibleName() == "Sample Hero 1, picked 30.0%"
    assert page.cards[0]._entry.share == 0.3  # as it is, not as a part of the largest
    said = page.origin.text()
    assert "Gold" in said and "20 May 2026" in said and "Smilegate" in said
    assert page.rising.isHidden() and page.notice.isHidden()


def test_typing_a_name_answers_who_beats_it_with_the_players_own_first(open_page):
    page = open_page(matches(), rates("gold"))
    ask(page, "hero 1")
    assert page.hero_id == sid(1) and page.views.currentWidget() is page.page
    assert page.sections[Question.BEATS].title.text() == "Who beats Sample Hero 1?"
    found = rows(page)
    assert found[Layer.COUNTED] == [sid(2)] and found[Layer.SKILLS] == [sid(5)]
    block = page.sections[Question.BEATS].blocks[1]
    assert block.layer is Layer.CHECKED and "1 of yours" in block.caption.text()
    line = block.rows[0].lines[0]
    assert (line.state, line.usable, line.hero_id) == ("Ready", True, sid(3))
    other = page.sections[Question.BEATS].blocks[0].rows[0].lines[0]
    assert (other.state, other.usable) == ("No gear", False)
    said = page.hero_origin.text()
    assert "Picks, bans and wins: Gold" in said and "top players, 1,000 matches" in said


def test_the_players_own_come_before_better_ones(open_page):
    foes = {sid(1): {sid(2): Meeting(900, 0.3, -0.2), sid(5): Meeting(900, 0.4, -0.1)}}
    page = open_page(counted(enemies=foes, partners={}), league=None)
    ask(page, "hero 1")
    assert rows(page)[Layer.COUNTED] == [sid(5), sid(2)]


def test_the_words_open_and_close(open_page):
    page = open_page(matches())
    ask(page, "hero 1")
    block = next(b for b in page.sections[Question.BEATS].blocks if b.layer is Layer.SKILLS)
    assert block.rows[0].more is None
    block.open_button.click()
    assert block.rows[0].more.isVisible() and TEXTS[5] in block.rows[0].more.text()
    block.open_button.click()
    assert not block.rows[0].more.isVisible()


def test_more_answers_come_when_they_are_asked_for(open_page):
    foes = {sid(1): {sid(n): Meeting(900, 0.4, -0.1) for n in range(2, 12)}}
    page = open_page(counted(enemies=foes, partners={}, heroes=12))
    ask(page, "hero 1")
    block = page.sections[Question.BEATS].blocks[0]
    assert len(block.rows) == 4 and block.more_button.text() == "6 more"
    block.more_button.click()
    settle(page)
    assert len(block.rows) == 10 and block.more_button.isHidden()
    assert all(row.isVisible() and row.height() > 40 for row in block.rows)


def test_from_hero_to_hero_and_back(open_page):
    page = open_page(matches())
    ask(page, "hero 1")
    page.sections[Question.BEATS].blocks[0].rows[0].lines[0].click()
    settle(page)
    assert page.hero_id == sid(2) and page.search.hasFocus()
    page.search.setText("hero")
    assert page.views.currentWidget() is page.found
    QTest.keyClick(page.search, Qt.Key.Key_Escape)
    assert page.search.text() == "" and page.hero_id == sid(2)
    QTest.keyClick(page.search, Qt.Key.Key_Escape)
    settle(page)
    assert page.hero_id == sid(1) and rows(page)[Layer.COUNTED] == [sid(2)]
    page.back.click()
    assert page.views.currentWidget() is page.first and page.back.isHidden()


def test_the_arrow_keys_choose_and_nicknames_and_letters_anywhere_find(open_page):
    page = open_page(matches())
    page.search.setText("hero 1")
    first, second = page.hits[0], page.hits[1]
    step = page._hits.itemAtPosition(1, 0) and page.hits.index(
        page._hits.itemAtPosition(1, 0).widget())
    QTest.keyClick(page.search, Qt.Key.Key_Down)
    assert page._chosen == step and first.marked is False
    second.click()
    settle(page)
    assert page.hero_id == second.hero_id
    page.back.setFocus()
    QTest.keyClick(page.back, Qt.Key.Key_X)
    assert page.search.text() == "x" and page.search.hasFocus()
    assert page.nobody.isVisible() and "No hero is called" in page.nobody.text()
    _, settings, profile = page.used
    settings.set(f"nicknames:{profile}", json.dumps({"Stormy": sid(1)}))
    page.search.clear()
    page.reread()
    ask(page, "stormy")
    assert page.hero_id == sid(1)


def test_a_change_of_the_roster_or_the_league_shows_when_the_page_is_seen_again(open_page):
    page = open_page(matches(), rates("gold"), rates("legend"))
    ask(page, "hero 1")
    profiles, settings, profile = page.used
    page.hide()
    profiles.set_readiness(profile, sid(2), Readiness.READY)
    save_rank(settings, profile, RankChoice(chosen="legend"))
    page.show()
    settle(page)
    assert page.sections[Question.BEATS].blocks[0].rows[0].lines[0].usable
    assert page.league_button.text() == "Legend" and "Legend" in page.hero_origin.text()
    page.back.click()
    assert page.picked_title.text() == "Picked most in Legend"


def test_a_league_without_figures_says_what_to_do_and_heroes_are_still_answered(open_page):
    page = open_page(matches(), league="warlord")
    assert page.nothing.isVisible() and "Warlord" in page.nothing.text()
    assert page.picked.isHidden() and page.lists.isHidden()
    asked = []
    page.update_wanted.connect(lambda: asked.append(True))
    page.update_button.click()
    assert asked
    ask(page, "hero 1")
    assert rows(page)[Layer.COUNTED] == [sid(2)]
    assert "top players" in page.hero_origin.text()


def test_without_a_league_it_shows_top_players_and_asks(open_page):
    page = open_page(matches(), league=None)
    assert page.league_button.text() == "Which league?"
    assert page.picked_title.text() == "Picked most by top players"
    assert page.banned.title.text() == "Pre-banned most"


def test_new_figures_and_entries_are_shown_at_once(open_page, store):
    page = open_page(matches(battles=900))
    ask(page, "hero 1")
    assert "900 matches" in page.hero_origin.text()
    store.save([matches(until=TODAY, battles=1000)])
    page._stats.reload()
    page.refresh()
    settle(page)
    assert "1,000 matches" in page.hero_origin.text()
    page.use_book(KnowledgeBook((), None))
    settle(page)
    assert Layer.CHECKED not in rows(page) and page.waiting.isHidden()


def test_figures_that_arrive_while_others_are_read_win(open_page, store):
    page = open_page(matches(battles=900), league=None)
    page.overview = None
    page._ask()  # still reading the old ones
    store.save([matches(battles=1000)])
    page._stats.reload()
    page.refresh()
    settle(page)
    assert page.overview.origin.battles == 1000


def test_a_failure_in_the_background_leaves_the_page_usable(open_page, monkeypatch):
    page = open_page(matches(), league=None, show=False)
    monkeypatch.setattr(page._facts, "overview", lambda group: 1 / 0)
    page.show()
    settle(page)
    assert page.nothing.isVisible()
    ask(page, "hero 1")
    assert rows(page)[Layer.COUNTED] == [sid(2)]


def test_a_hero_nobody_knows_anything_about(open_page):
    page = open_page(matches())
    ask(page, "hero 30")
    section = page.sections[Question.BEATS]
    assert not section.blocks and section.nothing.text() == "We know nothing against it."


def test_without_hero_data_the_page_opens(open_page):
    page = open_page(catalog=NO_DATA, ready=())
    page.search.setText("anybody")
    assert "No heroes yet" in page.nobody.text()


def test_no_part_ever_opens_a_window_of_its_own(open_page):
    before = {w for w in QApplication.topLevelWidgets() if w.isVisible()}
    page = open_page(matches(), rates("gold"))
    for size in ((640, 1040), (1920, 1080)):
        page.resize(*size)
        ask(page, "hero 1")
        page.go_back()
    now = {w for w in QApplication.topLevelWidgets() if w.isVisible()}
    assert now - before == {page}


@pytest.fixture
def large_text():
    app = QApplication.instance()
    before, font = QFont(app.font()), QFont(app.font())
    font.setPointSizeF(max(font.pointSizeF() * 1.5, 16.5))
    app.setFont(font)
    yield
    app.setFont(before)


@pytest.mark.parametrize("size", [(640, 540), (1000, 560), (1366, 660), (1920, 980), (3440, 1360),
                                  (1080, 1780)])
@pytest.mark.parametrize("text", ["usual", "large"])
def test_nothing_overlaps_or_reaches_out_of_the_page(open_page, request, size, text):
    if text == "large":
        request.getfixturevalue("large_text")
    page = open_page(matches(), rates("gold"), size=size)
    assert page.size().width() == size[0] and page.minimumSizeHint().width() <= 640
    for words in ("", "hero", None):
        if words is None:
            page.search.clear()
            ask(page, "hero 1")
        else:
            page.search.setText(words)
        settle(page)
        area = page.views.currentWidget()
        assert area.widget().width() <= area.viewport().width() + 1, words
    lines = [row.lines[0] for block in page.sections[Question.BEATS].blocks
             for row in block.rows]
    assert lines and all(line.height() >= line.heightForWidth(line.width()) for line in lines)
    box = page.stage.figure_box()
    if not page.stage.tall:
        for part in (page.name, page.more_button, page.entries_button, page.waiting):
            right = part.mapTo(page.stage, QPoint(part.width(), 0)).x()
            assert part.isHidden() or right <= box.left() + box.width() * 0.3


# In the window


@pytest.fixture
def window(tmp_path, monkeypatch):
    texts = tmp_path / "entries.json"
    texts.write_text(json.dumps(file(*entries())), encoding="utf-8")
    monkeypatch.setattr(main_window, "open_book", partial(open_book, path=texts))
    StatsStore(tmp_path).save([matches(until=date.today()), rates("gold", until=date.today())])
    connection = open_database(tmp_path / "user.db")
    window = MainWindow(connection, heroes(), tmp_path)
    window.home.league_menu().actions()  # the menu the page borrows
    window.show()
    yield window
    window.close()
    window.deleteLater()
    connection.close()


def test_who_beats_this_hero_from_home_with_one_tap_and_a_name(window):
    window.show_page(window.home)
    window.tabs.setCurrentWidget(window.meta)
    page = window.meta_page
    assert window.shown_page() is page
    ask(page, "hero 1")
    assert rows(page)[Layer.COUNTED] == [sid(2)]


def test_everything_older_is_reached_from_a_hero_and_back(window):
    window.show_page(window.meta_page)
    page = window.meta_page
    page.changed_button.click()
    assert window.shown_page() is window.library_page
    assert window.library_page.view_buttons["changes"].isChecked()
    window.show_page(page)
    ask(page, "hero 1")
    page.more_button.click()
    assert window.shown_page() is window.stats_page and window.stats_page._hero_id == sid(1)
    window.stats_page.who_beats.click()
    assert window.shown_page() is page and page.hero_id == sid(1)
    page.entries_button.click()
    assert window.shown_page() is window.library_page and window.library_page.hero_id == sid(1)
    assert window.meta.buttons["Library"].isVisible()
    window.show_page(page)
    assert not window.meta.buttons["Library"].isVisible()
    assert page.waiting.text() == "Check 1 entry"
    page.waiting.click()
    assert window.library_page.reviewing


def test_the_league_is_one_choice_for_the_whole_app(window, monkeypatch):
    window.show_page(window.meta_page)

    def choose(menu):
        next(action for action in menu.actions() if action.text() == "Gold").trigger()
    monkeypatch.setattr(window.meta_page, "_open_menu", choose)
    window.meta_page.league_button.click()
    settle(window.meta_page)
    assert window.meta_page.group == "gold" and window.stats_page.mine.currentData() == "gold"
    assert window.home._league() == "gold"
    assert window.meta_page.picked_title.text() == "Picked most in Gold"


def test_new_hero_data_keeps_the_hero_and_the_way_back(window):
    window.show_page(window.meta_page)
    ask(window.meta_page, "hero 1")
    window.meta_page.open_hero(sid(2))
    old = window.meta_page
    window.use_catalog(heroes())
    page = window.meta_page
    assert page is not old and window.shown_page() is page and page.hero_id == sid(2)
    settle(page)
    assert page.facts is not None
    page.go_back()
    assert page.hero_id == sid(1)


def test_two_heroes_stand_beside_each_other(window):
    window._open_statistics(sid(1))
    page = window.stats_page
    page.league.setCurrentIndex(page.league.findData(TOP))
    box = page.compare_heroes.box
    before = page.compare_heroes.height()
    box.setCurrentIndex(box.findData(sid(2)))
    QApplication.processEvents()
    lines = {line[0]: line[1:] for line in page.compare_heroes.lines}
    assert lines[""] == ("Sample Hero 1", "Sample Hero 2") and lines["Picked"][0] == "73.0%"
    assert "won 40.0% of 900 matches" in page.compare_heroes.together.text()
    assert "Together they won 65.0%" in page.compare_heroes.together.text()
    assert page.compare_heroes.height() > before + 60
    page.show_hero(sid(3))
    assert box.currentData() == sid(2)  # the choice stays from hero to hero
