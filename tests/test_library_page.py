"""The library screen, with invented heroes and entries."""

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QRect, Qt, QUrl
from PySide6.QtGui import QFont, QFontMetricsF, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.draft.rules import Trust
from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.knowledge.entries import Status, parse_entries
from draftiqe7.knowledge.filters import Filters, Ready
from draftiqe7.knowledge.reviews import REVIEWS_FILE, Reviews, Verdict
from draftiqe7.models.hero import NO_DATA, parse_catalog
from draftiqe7.portraits import PortraitStore
from draftiqe7.roster import Readiness
from draftiqe7.ui import library_page, library_parts, library_review
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.library_page import Form, LibraryPage, Section, form_of
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import apply_theme
from hero_datasets import dataset, hero
from test_knowledge import DAY, basis, entry, file, gone, reviewed, source, text_of

LONG = ("With her first skill she takes away what he needs for his whole turn, before he can act, "
        "so that his team stands without any protection at all for the rest of that round.")


def heroes(count=30):
    return parse_catalog(dataset(*(hero(
        n, element=("Sample Red", "Sample Blue")[n % 2],
        hero_class=("Sample Guard", "Sample Caster")[n % 2],
        changes=["2027-01-01"] if n == 2 else None,
        skills=[{"slot": slot, "name": f"Sample Skill {slot}", "description": text_of(n, slot)}
                for slot in (1, 2)]) for n in range(1, count + 1))), approved=frozenset())


def entries():
    return [
        reviewed(claim=LONG, roles={"sample:1": ["opener", "debuffer"]}, trust="verified",
                 confidence="high"),
        reviewed("counter-b", (3, 4), limits=["Both must act before him."]),
        reviewed("counter-c", (5,), (2, 6), trust="uncertain", sources=[source()]),
        reviewed("counter-d", (7,), rests_on=[basis(7, text="An older text.")]),
        reviewed("counter-e", (2,), (8, 9)),
        reviewed("counter-u", (99,)),
        reviewed("synergy-a", (2, 3)),
        reviewed("composition-a", (2, 3, 10)),
        gone(reviewed("counter-g", (11,))),
        entry("counter-p", (12, 13)),
        entry("synergy-p", (14, 15)),
    ]


def settle():
    for _ in range(4):  # a new width gives new heights, which are placed in the next round
        QApplication.processEvents()


@pytest.fixture
def library(tmp_path, monkeypatch):
    """Opens the page in a window of the given size, as the app would."""
    apply_theme(QApplication.instance())
    monkeypatch.setenv("DRAFTIQE7_REDUCED_MOTION", "1")
    made = []

    def _open(size=(1260, 700), raw=None, catalog=None, problem=None):
        catalog = catalog or heroes()
        db = open_database(tmp_path / "user.db")
        profiles, settings = ProfileRepository(db), AppSettings(db)
        profile = (profiles.list() or [profiles.create("Sample")])[0].id
        for number, level in ((1, Readiness.READY), (3, Readiness.BUILT), (5, Readiness.PLANNED)):
            profiles.set_readiness(profile, f"sample:{number}", level)
        book = KnowledgeBook(parse_entries(file(*(entries() if raw is None else raw))), catalog,
                             Reviews(tmp_path), DAY)
        store = PortraitStore(None)
        art = ArtLoader(store)
        page = LibraryPage(profiles, catalog, HeroPictures(store), art, book, problem,
                           settings.get, settings.set)
        page.show_profile(profile)
        page.used = profiles, settings, profile
        art.setParent(page)
        window = QWidget()
        layout = QVBoxLayout(window)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(page)
        window.resize(*size)
        window.show()
        settle()
        made.append((window, art, db))
        return page
    yield _open
    for window, art, db in made:
        art.finish()
        window.close()
        window.deleteLater()
        db.close()


def shown(page, section=Section.COUNTERS):
    return [card.item.id for card in page.sections[section].cards]


def choose(box, text):
    box.setCurrentIndex(box.findText(text))


# Looking up a hero

def test_typing_a_name_shows_its_counters_with_labels(library):
    page = library()
    QTest.keyClicks(page.search, "hero 2")
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert page.hero_id == "sample:2"
    # First what can be drafted, last what has to be checked again.
    assert shown(page) == ["counter-a", "counter-b", "counter-u", "counter-c", "counter-d"]
    first, *_, last = page.sections[Section.COUNTERS].cards
    assert [tag.text for tag in first.tags] == [
        "Verified in the game", "High confidence", "Checked 2027-01-05"]
    assert last.tags[0].text == "Check again: the game has changed"
    [chip] = first.chips
    assert (chip.state, chip.usable) == ("opener, debuffer · Ready", True)
    assert "Sample Hero 1" in chip.accessibleName()


def test_the_other_kinds_of_entries(library):
    page = library()
    page.open_hero("sample:2")
    for place, section in enumerate(Section):
        page.tabs.setCurrentIndex(place)
    assert shown(page, Section.SYNERGIES) == ["synergy-a"]
    assert shown(page, Section.TEAMS) == ["composition-a"]
    assert shown(page, Section.STRONG) == ["counter-e"]
    [card] = page.sections[Section.STRONG].cards
    assert [chip.name for chip in card.chips] == ["Sample Hero 8", "Sample Hero 9"]
    assert all(chip.state == "" for chip in card.chips)  # an opponent's hero has no readiness
    text = page.history.toPlainText()
    assert "It was wrong." in text and "2027-01-01" in text


def test_proposals_are_seen_in_the_review_only(library):
    page = library()
    for number in (2, 14):
        page.open_hero(f"sample:{number}")
        for place in range(len(Section)):
            page.tabs.setCurrentIndex(place)
        everything = [card.item.id for section in Section if section is not Section.HISTORY
                      for card in page.sections[section].cards]
        assert "counter-p" not in everything and "synergy-p" not in everything
        assert "of counter-p" not in page.history.toPlainText()
    assert "counter-p" not in page.changes.toPlainText()
    assert "1 entry not checked yet" in page.head.known.text()
    column = page.sections[Section.SYNERGIES]
    assert column.empty.title == "No partner checked yet"
    assert "1 entry waits for your word about Sample Hero 14" in column.empty.hint
    page.head.review.click()
    assert page.review.item.id == "synergy-p"  # this hero first


def test_an_empty_library_says_so(library):
    page = library(raw=[])
    page.open_hero("sample:2")
    column = page.sections[Section.COUNTERS]
    assert column.empty.isVisible() and column.empty.title == "Nobody checked yet who beats it"
    assert "is in the Overview" in column.empty.hint
    page.open_view("review")
    assert page.review.empty.title == "There are no entries yet"
    assert not page.review.actions.isVisible()
    assert "Nothing has been added" in page.changes.toPlainText()


def test_without_hero_data_the_page_still_opens(library):
    page = library(catalog=NO_DATA)
    assert page.no_hero.title == "No heroes yet"
    page.open_view("review")
    assert "Unknown hero (sample:12)" in page.review.panel.findChildren(
        library_page.HeroChip)[0].name
    page.open_entry("counter-a")  # no hero to go to
    assert page.hero_id is None


def test_a_problem_with_the_files_is_told(library):
    page = library(problem="The knowledge file was refused.")
    assert page.notice.isVisible() and "refused" in page.notice.text()


def test_heroes_named_in_an_entry_lead_on_and_back(library):
    page = library()
    page.open_hero("sample:2")
    chip = page.sections[Section.COUNTERS].cards[1].chips[0]
    chip.click()
    assert page.hero_id == "sample:3" and page.head.back.isVisible()
    QTest.keyClick(page, Qt.Key.Key_Escape)
    assert page.hero_id == "sample:2" and not page.head.back.isVisible()
    unknown = page.sections[Section.COUNTERS].cards[2].chips[0]
    assert unknown.name == "Unknown hero (sample:99)" and not unknown.isEnabled()


def test_evidence_opens_and_only_https_links_do(library, monkeypatch):
    opened = []
    monkeypatch.setattr(library_parts.QDesktopServices, "openUrl", opened.append)
    page = library()
    page.open_hero("sample:2")
    card = page.sections[Section.COUNTERS].cards[0]
    assert card.evidence is None
    card.button.click()
    text = card.evidence.text()
    for part in ("removes the buff", "Needs to act first", "Sample Hero 1, skill 1: Sample Skill 1",
                 "Sample guide 2", "Read on 2027-01-02", "First version."):
        assert part in text
    card.evidence.linkActivated.emit("https://example.invalid/1")
    for bad in ("file:///etc/passwd", "http://example.invalid", "javascript:1"):
        card.evidence.linkActivated.emit(bad)
        page.history.anchorClicked.emit(QUrl(bad))
    assert [url.toString() for url in opened] == ["https://example.invalid/1"]


def test_texts_are_never_treated_as_markup(library):
    page = library(raw=[reviewed(claim="<b>x</b>", why="<img src='file:///x'> strips a buff.")])
    page.open_hero("sample:2")
    [card] = page.sections[Section.COUNTERS].cards
    card.button.click()
    assert card.claim.textFormat() is Qt.TextFormat.PlainText
    assert "&lt;img" in card.evidence.text() and "<img" not in card.evidence.text()
    assert "<b>x</b>" in page.changes.toPlainText()


def test_history_leads_to_the_entry(library):
    page = library()
    page.open_view("changes")
    assert "Withdrawn" in page.changes.toPlainText()
    for entry_id, hero_id, section in (
            ("counter-c", "sample:2", Section.COUNTERS), ("synergy-a", "sample:2",
             Section.SYNERGIES), ("counter-g", "sample:2", Section.HISTORY)):
        page.changes.anchorClicked.emit(QUrl(f"entry:{entry_id}"))
        assert page.views.currentIndex() == 0 and page.hero_id == hero_id
        assert page.tabs.currentIndex() == list(Section).index(section)
    page.open_entry("counter-p")
    assert page.review.item.id == "counter-p"
    page.open_entry("counter-nonsense")


# Filters

def test_filters_hide_say_so_and_can_be_cleared(library):
    page = library()
    page.open_hero("sample:2")
    assert not page.clear_button.isVisible()
    page.owned.click()
    assert shown(page) == ["counter-a", "counter-c"]
    column = page.sections[Section.COUNTERS]
    assert column.hidden.isVisible() and "3 more entries hidden" in column.hidden.text()
    choose(page._boxes["ready"], "Can be drafted now")
    assert shown(page) == ["counter-a"]
    choose(page._boxes["trust"], "Verified only")
    choose(page._boxes["ready"], "Planned")
    assert shown(page) == [] and column.empty.title == "5 entries hidden by your filters"
    page.clear_button.click()
    assert len(shown(page)) == 5 and not page.filters.active


def test_a_change_in_the_roster_shows_at_once(library):
    page = library()
    page.open_hero("sample:2")
    choose(page._boxes["ready"], "Can be drafted now")
    assert shown(page) == ["counter-a"]
    profiles, _, profile = page.used
    profiles.set_readiness(profile, "sample:4", Readiness.READY)
    profiles.set_include_built(profile, True)  # hero 3 is only built
    page.roster_changed()
    assert shown(page) == ["counter-a", "counter-b"]
    profiles.set_unavailable(profile, "sample:4", True)
    page.roster_changed()
    assert shown(page) == ["counter-a"]


def test_filters_of_the_hero_list_and_what_is_remembered(library):
    page = library()
    everyone = len(page.model.items)
    assert page.model.items[0][1] == "" and page.model.items[-1][1] == "No entry yet"
    choose(page._boxes["element"], "Sample Blue")
    choose(page._boxes["hero_class"], "Sample Caster")
    choose(page._boxes["trust"], "Community or better")
    page.owned.click()
    assert 0 < len(page.model.items) < everyone
    page.search.setText("nobody of that name")
    assert page.no_hero.isVisible() and "nobody" in page.no_hero.title

    profiles, settings, profile = page.used
    again = library()
    assert again.filters == Filters("Sample Blue", "Sample Caster", True, Ready.ANY,
                                    Trust.COMMUNITY)
    assert again._boxes["element"].currentText() == "Sample Blue" and again.owned.isChecked()
    assert again.search.text() == ""  # typed names are not remembered
    other = profiles.create("Other").id
    again.show_profile(other)
    assert not again.filters.active
    settings.set(library_page.FILTERS.format(other), "{damaged")
    again.show_profile(other)
    assert not again.filters.active


# The review

def test_the_owner_reviews_by_keyboard(library, tmp_path):
    page = library()
    told = []
    page.book_changed.connect(told.append)
    page.open_view("review")
    review = page.review
    assert page.view_buttons["review"].text() == "Check entries (3)"
    assert review.item.id == "counter-d"  # approved once, but the game has changed
    assert "not the one that was checked" in review.notice.text()
    assert "Not the text the entry was checked with." in review.texts.toPlainText()
    assert text_of(7) in review.texts.toPlainText()

    QTest.keyClick(review.evidence, Qt.Key.Key_A)
    assert review.item.id == "counter-p" and "2 to review · 1 done now" == review.progress.text()
    assert not page.book.get("counter-d").check_again

    QTest.keyClick(review.evidence, Qt.Key.Key_L)
    assert review.item.id == "synergy-p" and "1 of them put off" in review.progress.text()

    QTest.keyClick(review.evidence, Qt.Key.Key_N)
    assert review.note.hasFocus()
    QTest.keyClicks(review.note, "a real argument")  # letters are text here, not decisions
    assert review.item.id == "synergy-p"
    QTest.keyClick(review.note, Qt.Key.Key_Escape)
    assert not review.note.hasFocus() and page.views.currentIndex() == 2
    assert page.book.get("synergy-p").note == "a real argument"
    QTest.keyClick(review.evidence, Qt.Key.Key_R)
    assert page.book.get("synergy-p").status is Status.WITHDRAWN
    assert review.item.id == "counter-p"

    QTest.keyClick(review.evidence, Qt.Key.Key_G)
    QTest.keyClick(review.evidence, Qt.Key.Key_A)
    assert page.book.get("counter-p").trust is Trust.VERIFIED
    assert review.item is None and review.empty.title == "Nothing waits for your review"
    assert told[-1] is page.book and page.view_buttons["review"].text() == "Check entries"
    kept = json.loads((tmp_path / REVIEWS_FILE).read_text(encoding="utf-8"))
    assert [d["verdict"] for d in kept["decisions"]] == [
        "approved", "later", "rejected", "approved"]
    page.open_hero("sample:2")
    page.open_view("heroes")
    assert "counter-p" in shown(page)


def test_a_mistake_is_taken_back_but_not_older_decisions(library):
    page = library()
    page.open_view("review")
    review = page.review
    assert not review.undo_button.isEnabled()
    review.decide(Verdict.APPROVED)
    review.decide(Verdict.REJECTED)
    review.undo_button.click()
    assert review.item.id == "counter-p" and page.book.get("counter-p").status is Status.PROPOSED
    page.open_view("heroes")
    page.open_view("review")  # a new sitting
    assert not review.undo_button.isEnabled()
    before = len(page.book.reviews.decisions)
    review.undo()
    assert len(page.book.reviews.decisions) == before == 1


def test_the_note_comes_into_view_in_a_low_window(library):
    page = library(SIZES[Form.SMALL])
    page.open_view("review")
    settle()
    QTest.keyClick(page.review.evidence, Qt.Key.Key_N)
    settle()
    assert page.review.note.visibleRegion().boundingRect() == page.review.note.rect()


def test_the_owners_words_can_be_hidden_in_a_report(library):
    page = library()
    page.open_hero("sample:2")
    page.sections[Section.COUNTERS].cards[0].button.click()
    assert page.private() == [page.review.note]
    page.book.reviews.set_note("counter-a", "A private thought")
    page.book.reviews.set_note("counter-d", "Another")
    page.set_data(heroes(), page.book.renewed())
    page.open_view("review")
    page.review.decide(Verdict.APPROVED)
    page.review.set_book(page.book, stay="counter-d")
    page.open_view("heroes")
    card = next(c for c in page.sections[Section.COUNTERS].cards if c.item.id == "counter-a")
    card.button.click()
    hidden = page.private()
    assert "A private thought" in card.evidence.text()
    for widget in (page.review.evidence, page.changes, page.history, card.evidence):
        assert widget in hidden


def test_a_changed_proposal_is_not_shown_as_approved(library):
    page = library(raw=[entry()])
    page.open_view("review")
    page.review.decide(Verdict.APPROVED)
    assert "Claim of counter-a" in page.changes.toPlainText()
    for raw, told in ((entry(claim="A new claim."), False), (reviewed(claim="A new claim."), True)):
        page.set_data(heroes(), KnowledgeBook(parse_entries(file(raw)), heroes(),
                                              page.book.reviews, DAY))
        page.open_hero("sample:2")
        page.tabs.setCurrentIndex(list(Section).index(Section.HISTORY))
        for view in (page.changes, page.history):
            text = view.toPlainText()
            assert ("Approved by you: an earlier version of an entry" in text) is told
            assert "Approved by you: A new claim" not in text
            assert ("A new claim" in text) is told


def test_an_earlier_decision_can_be_changed(library):
    page = library()
    page.open_hero("sample:2")
    page.sections[Section.COUNTERS].cards[0].again.click()
    review = page.review
    assert review.item.id == "counter-a"
    assert "Approved 2027-01-05" in [tag.text for tag in review.findChildren(library_parts.Tag)]
    review.later.click()  # only looked at: nothing is recorded, and the queue goes on
    assert page.book.reviews.decisions == [] and review.item.id == "counter-d"
    page.review_again("counter-a")
    review.reject.click()
    page.open_view("heroes")
    assert "counter-a" not in shown(page)
    page.changes.anchorClicked.emit(QUrl("review:counter-a"))
    assert review.item.id == "counter-a" and review.item.status is Status.WITHDRAWN
    review.approve.click()
    assert page.book.get("counter-a").usable
    page.changes.anchorClicked.emit(QUrl("review:counter-g"))  # withdrawn in the file itself
    review.approve.click()
    assert page.book.get("counter-g").usable


def test_a_held_key_decides_only_once(library):
    page = library()
    page.open_view("review")
    shortcuts = [s for s in page.review.findChildren(QShortcut)
                 if s.parent() is page.review]
    assert shortcuts and not any(s.autoRepeat() for s in shortcuts)


def test_a_decision_that_cannot_be_saved_changes_nothing(library, monkeypatch):
    page = library()
    page.open_view("review")
    first = page.review.item.id

    def broken(*_):
        raise OSError("disk full")
    monkeypatch.setattr("draftiqe7.knowledge.reviews.write_json", broken)
    page.review.approve.click()
    assert page.review.item.id == first
    assert "disk full" in page.review.notice.text() and "Nothing was changed" in (
        page.review.notice.text())
    assert page.book.reviews.decisions == []


def test_an_entry_that_changed_after_the_decision_asks_again(library):
    page = library(raw=[entry()])
    page.open_view("review")
    page.review.decide(Verdict.APPROVED)
    book = KnowledgeBook(parse_entries(file(entry(claim="Another claim."))), heroes(),
                         page.book.reviews, DAY)
    page.set_data(heroes(), book)
    page.open_view("review")
    assert page.review.item.id == "counter-a"
    assert "decided about an earlier version" in page.review.notice.text()


def test_decisions_are_exported(library, tmp_path):
    page = library()
    said = []
    page.kept.connect(said.append)
    page.open_view("review")
    assert not page.review.export_button.isEnabled()
    page.review.decide(Verdict.REJECTED)
    page.review.export(tmp_path / "decisions.json")
    assert said == ["1 decision exported"]
    assert json.loads((tmp_path / "decisions.json").read_text(encoding="utf-8"))["decisions"]
    page.review.export(tmp_path / "no" / "\0" / "x.json")
    assert "could not be exported" in page.review.notice.text()


def test_new_data_while_the_page_is_open(library):
    page = library()
    page.open_hero("sample:20")
    page.set_data(heroes(10), page.book)
    assert page.hero_id is None and len(page.model.items) == 10
    page.open_hero("sample:2")
    page.set_data(heroes(12), page.book)
    assert page.hero_id == "sample:2" and page.head.name.text() == "Sample Hero 2"


# Every shape

SIZES = {Form.SMALL: (988, 560), Form.STANDARD: (1248, 690), Form.WIDE: (1908, 1000),
         Form.VERY_WIDE: (3428, 1360), Form.PORTRAIT: (1068, 1840)}


def test_the_form_follows_the_window():
    for form, size in SIZES.items():
        assert form_of(*size) is form
    assert form_of(3828, 2080) is Form.VERY_WIDE and form_of(5108, 1360) is Form.VERY_WIDE
    assert form_of(2148, 3760) is Form.PORTRAIT


def where(widget, page):
    return QRect(widget.mapTo(page, QPoint(0, 0)), widget.size())


@pytest.fixture
def wide_text():
    """Text twice as wide, as test runs on Windows measure it."""
    app = QApplication.instance()
    before, font = QFont(app.font()), QFont(app.font())
    words = "Also recommend Built heroes"
    wanted = 2 * QFontMetricsF(font).horizontalAdvance(words)
    for _ in range(4):
        wide = QFontMetricsF(font).horizontalAdvance(words)
        font.setPointSizeF(font.pointSizeF() * wanted / wide)
    app.setFont(font)
    yield
    app.setFont(before)


@pytest.mark.parametrize("text", ["usual", "wide"])
@pytest.mark.parametrize("form", list(Form))
def test_nothing_overlaps_or_is_cut_off_in_any_shape(library, request, form, text):
    if text == "wide":
        request.getfixturevalue("wide_text")
    page = library(SIZES[form])
    assert (page.width(), page.form) == (SIZES[form][0], form)
    page.open_hero("sample:2")
    page.sections[Section.COUNTERS].cards[0].button.setChecked(True)
    settle()
    parts = [part for part in (page.finder, page.head, page.entries) if part.isVisible()]
    assert len(parts) == (2 if form.in_steps else 3)
    places = [where(part, page) for part in parts]
    assert all(page.rect().contains(place) for place in places)
    assert not any(a.intersects(b) for n, a in enumerate(places) for b in places[n + 1:])
    for section, widget in page.sections.items():
        if section is Section.HISTORY or not widget.isVisible():
            continue
        # No card is wider than its column: there is no scrolling sideways.
        assert widget.area.widget().width() <= widget.area.viewport().width()
        for card in widget.cards:
            for child in (*card.chips, card.button, card.again, *card.tags):
                assert card.rect().contains(where(child, card)), child
    if form is Form.VERY_WIDE:
        assert all(widget.isVisible() for widget in page.sections.values())
        assert not page.tabs.isVisible()
    for name in ("changes", "review"):
        page.open_view(name)
        settle()
        for control in page.findChildren(QAbstractButton):
            if control.isVisible() and not control.visibleRegion().isEmpty():
                assert page.rect().contains(where(control, page)), control.accessibleName()
    for control in (page.review.approve, page.review.reject, page.review.later, page.review.seen,
                    page.review.undo_button):  # always in view, whatever the height
        assert control.visibleRegion().boundingRect() == control.rect()


def test_the_window_can_become_small_again(library):
    page = library(SIZES[Form.VERY_WIDE])
    page.open_hero("sample:2")
    page.window().resize(*SIZES[Form.SMALL])
    settle()
    assert (page.width(), page.height(), page.form) == (*SIZES[Form.SMALL], Form.SMALL)
    assert page.minimumSizeHint().width() <= 600 and page.minimumSizeHint().height() <= 470


@pytest.mark.parametrize("form", [Form.SMALL, Form.PORTRAIT])
def test_one_step_at_a_time_with_a_way_back(library, form):
    page = library(SIZES[form])
    assert page.finder.isVisible() and not page.entries.isVisible()
    QTest.keyClicks(page.search, "hero 2")
    assert page.finder.isVisible()  # typing alone does not leave the list
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert not page.finder.isVisible() and page.entries.isVisible() and page.tabs.hasFocus()
    assert page.head.back.isVisible()
    beside = page.head.y() == page.entries.y()
    assert beside is (form is Form.SMALL)
    page.head.back.click()
    assert page.finder.isVisible() and page.grid.hasFocus()
    assert page.grid.currentIndex().row() == [h.id for h, _ in page.model.items].index("sample:2")


def test_every_control_has_a_name_and_can_be_reached_by_keyboard(library):
    page = library()
    page.open_hero("sample:2")
    for view in ("heroes", "changes", "review"):
        page.open_view(view)
        for control in (*page.findChildren(QAbstractButton), *page.findChildren(QComboBox)):
            if isinstance(control, QToolButton):
                continue  # Qt's own, inside the search field and the tabs, which have keys
            if control in page.view_buttons.values():
                continue  # one stop for the Tab key; see below
            if control.isVisible() and control.isEnabled():
                assert control.accessibleName() or getattr(control, "text", str)(), control
                assert control.focusPolicy() & Qt.FocusPolicy.TabFocus, control


def test_the_views_are_changed_with_the_arrow_keys(library):
    page = library()
    page.view_buttons["heroes"].setFocus()
    QTest.keyClick(page.view_buttons["heroes"], Qt.Key.Key_Right)
    assert page.view_buttons["changes"].isChecked() and page.views.currentIndex() == 1


def test_arrow_keys_move_in_the_list_from_the_search_field(library):
    page = library()
    QTest.keyClicks(page.search, "sample")
    first = page.grid.currentIndex().row()
    QTest.keyClick(page.search, Qt.Key.Key_Down)
    assert page.grid.currentIndex().row() > first and page.search.hasFocus()
    page._pause.timeout.emit()
    assert page.hero_id == page.model.items[page.grid.currentIndex().row()][0].id


def test_no_colours_of_its_own():
    for module in (library_page, library_parts, library_review):
        assert '"#' not in Path(module.__file__).read_text(encoding="utf-8")


def test_the_review_begins_with_what_helps_this_player(library):
    """Ready are 1, built 3 and planned 5. Strong entries come before weak ones."""
    page = library(raw=[
        entry("counter-nobody", (20,), (21,)),
        entry("counter-against-mine", (22,), (1,)),
        entry("counter-owned", (3,), (21,)),
        entry("counter-weak", (1,), (23,), confidence="low"),
        entry("counter-strong", (1,), (24,), confidence="high"),
    ])
    page.open_view("review")
    review, seen = page.review, []
    assert "5 to review, 3 of them for heroes you own" in review.progress.text()
    for _ in range(5):
        seen.append(review.item.id)
        QTest.keyClick(review.evidence, Qt.Key.Key_A)
    assert seen == ["counter-strong", "counter-weak", "counter-owned", "counter-against-mine",
                    "counter-nobody"]


def test_a_changed_roster_never_swaps_the_entry_in_view(library):
    page = library(raw=[entry("counter-a", (1,), (21,)), entry("counter-b", (9,), (22,))])
    page.open_view("review")
    before = page.review.item.id
    profiles, _, profile = page.used
    profiles.remove_hero(profile, "sample:1")
    profiles.set_readiness(profile, "sample:9", Readiness.READY)
    page.roster_changed()
    assert page.review.item.id == before
    page.open_view("heroes")
    page.roster_changed()
    page.open_view("review")
    assert page.review.item.id == "counter-b"
