"""The statistics screen: whose matches is always said, and nothing fills in for a gap."""

import pytest
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QFont, QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from draftiqe7.models.hero import parse_catalog
from draftiqe7.portraits import PortraitStore
from draftiqe7.stats import TOP, Measure, RankChoice, StatsBook, StatsStore
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.stats_page import Shape, StatsPage, shape_of
from draftiqe7.ui.theme import apply_theme
from hero_datasets import dataset, hero
from stats_samples import TODAY, counted, days_before, rates, sid

SHAPES = {(1000, 560): Shape.SMALL, (1260, 680): Shape.STANDARD, (1920, 1000): Shape.WIDE,
          (3440, 1360): Shape.VERY_WIDE, (5120, 1360): Shape.VERY_WIDE,
          (1080, 1840): Shape.PORTRAIT}


def catalog(many=10):
    return parse_catalog(dataset(*(hero(n) for n in range(1, many + 1))), approved=frozenset())


@pytest.fixture
def store(tmp_path):
    return StatsStore(tmp_path)


@pytest.fixture
def open_page(store):
    opened = []

    def _open(*snapshots, size=(1260, 680), rank=RankChoice(), filters=None, today=TODAY,
              remember=lambda filters: None, heroes=10):
        store.save(snapshots)
        apply_theme(QApplication.instance())
        portraits = PortraitStore(None)
        page = StatsPage(StatsBook(store, lambda: today), catalog(heroes),
                         HeroPictures(portraits), ArtLoader(portraits), remember)
        page.show_profile(rank, filters)
        page.resize(*size)
        page.show()
        QApplication.processEvents()
        opened.append(page)
        return page

    yield _open
    for page in opened:
        page.close()
        page.deleteLater()


def choose(box, value):
    box.setCurrentIndex(box.findData(value))
    QApplication.processEvents()


def listed(page):
    return [row.key for row in page.list.chart.rows]


def test_every_chart_says_whose_matches_until_when_and_how_many(open_page):
    page = open_page(counted())
    page.show_hero(sid(1))
    QApplication.processEvents()
    panels = [page.list, *page.lists.values(), *page._details]
    with_figures = [panel for panel in panels if panel.empty.isHidden() and not panel.isHidden()]
    assert len(with_figures) >= 7
    for panel in with_figures:
        for part in ("20 sample players", "20 May 2026", "1,000 matches", "e7meta"):
            assert part in panel.scope.text(), panel.title.text()


def test_a_league_without_figures_is_never_filled_with_others(open_page):
    page = open_page(counted(), rank=RankChoice(chosen="gold"))
    assert "Gold" in page.now.text() and page.body.isHidden() and page.figures.isHidden()
    assert page.empty_box.isVisible() and "No figures for Gold yet" in page.empty.title
    asked = []
    page.update_wanted.connect(lambda: asked.append(True))
    page.update_button.click()
    assert asked


def test_nothing_collected_yet(open_page):
    page = open_page()
    assert "No statistics on this PC yet" in page.empty.title


def test_the_bracket_decides_unless_a_league_is_chosen_on_the_page(open_page):
    page = open_page(counted(), rates("gold"), rates("legend"),
                     rank=RankChoice(chosen="gold", target="legend"))
    assert page.scope.group == "gold" and "Gold" in page.now.text()
    changed = []
    page.rank_changed.connect(changed.append)
    choose(page.compare, "legend")
    assert changed == [RankChoice(chosen="gold", target="legend", comparison="legend")]
    assert page.scope.group == "legend"
    choose(page.league, TOP)  # only looking; the rank stays as it is
    assert page.scope.group == TOP and len(changed) == 1


def test_rates_without_matches_say_so_everywhere(open_page):
    page = open_page(rates("gold"), rank=RankChoice(chosen="gold"))
    assert "number of matches not published" in page.now.text()
    assert "number of matches not published" in page.list.chart.detail(0)
    page.show_hero(sid(1))
    said = page.hero_figures.accessibleName()
    assert "matches not published" in said and "Pre-banned: Not collected" in said
    assert "Win rates here average 50.8%" in page.hero_note.text()
    assert page.preban_trend.isHidden()
    assert page.good_with.chart.rows[0].value is None
    page.good_with.chart.grab()
    assert page.enemies.isHidden() and page.partners.isHidden() and page.sets.isHidden()
    assert "without any figure" in page.good_with.chart.detail(0)
    page.show_hero(sid(9))
    assert "Hardly ever picked" in page.hero_note.text()


def test_a_league_has_no_list_by_win_rate_and_says_why(open_page):
    page = open_page(rates("gold"), rank=RankChoice(chosen="gold"))
    assert page.limits.isVisible() and "average 50.8%" in page.limits.text.text()
    assert page.limits.x() < 20 and page.limits.isVisibleTo(page)  # no empty column before it
    assert page.lists[Measure.WIN].isHidden() and page.lists[Measure.BAN].isHidden()
    assert "Average win rate: 50.8%" in page.figures.accessibleName()
    choose(page.measure, "win")
    assert not page.list.chart.rows and "no number of matches" in page.list.empty.text()


def test_win_rates_are_drawn_around_the_average_and_say_so(open_page):
    page = open_page(counted())
    average = page._book.average(page.scope).value
    for panel in (page.lists[Measure.WIN], page.enemies, page.partners):
        page.show_hero(sid(1))
        assert panel.chart._middle == average != 0.5
        assert (panel.chart._low + panel.chart._high) / 2 == pytest.approx(average)
        assert f"marks {average:.1%}, the average here" in panel.hint.text()


def test_too_few_matches_show_no_percentage(open_page):
    page = open_page(counted())
    page.show_hero(sid(8))
    assert "Win rate: Too few, only 36 of 100 matches" in page.hero_figures.accessibleName()


def test_pairs_show_sample_interval_and_make_no_claim(open_page):
    page = open_page(counted())
    page.show_hero(sid(1))
    enemy = page.enemies.chart.rows[0]
    assert "of 150" in enemy.detail and "95% range" in enemy.detail
    assert "10.0 points below" in enemy.detail
    assert "chance can explain" in page.partners.chart.rows[1].detail
    assert "proves no counter" in page.enemies.hint.text()
    page.enemies.chart.chosen.emit(enemy.key)
    assert page.banner.accessibleName().startswith("Sample Hero 2")


def test_first_and_second_pick(open_page):
    page = open_page(counted(), rates("gold"))
    choose(page.side, "first")
    assert listed(page) == [sid(1), sid(2), sid(3)] and not page.measure.isEnabled()
    choose(page.side, "second")
    assert "not collected" in page.empty.title and page.body.isHidden()
    choose(page.side, "first")
    choose(page.league, "gold")
    assert "First picks of Gold: not collected" in page.empty.title


def test_orders_and_search(open_page):
    page = open_page(counted())
    assert listed(page)[0] == sid(1) and "not how strong" in page.list.hint.text()
    choose(page.measure, Measure.PREBAN.value)
    assert listed(page)[0] == sid(8)
    page.search.setText("hero 3")
    assert listed(page) == [sid(3)]
    page.search.setText("nobody")
    assert page.list.empty.isVisible() and page.clear.isVisible()


def test_filters_are_remembered_and_cleared_in_one_step(open_page):
    kept = []
    page = open_page(counted(), rates("gold"), remember=kept.append)
    assert page.filter_state() == {} and page.clear.isHidden()
    choose(page.league, "gold")
    choose(page.measure, "win")
    page.search.setText("sample")
    assert kept[-1] == {"group": "gold", "measure": "win"}  # typed names are not kept
    again = open_page(filters=kept[-1])
    assert again.filter_state() == kept[-1] and again.clear.isVisible()
    again.clear.click()
    assert again.filter_state() == {} and again.scope.group == TOP


@pytest.mark.parametrize("stored", [
    None, [], {"group": "wood", "season": "s9", "side": 5, "measure": []}, {"other": "x"}])
def test_damaged_filters_fall_back(open_page, stored):
    assert open_page(counted(), filters=stored).filter_state() == {}


def test_overdue_old_and_damaged_figures_are_labelled(open_page, store):
    page = open_page(counted(), today=days_before(-6))
    assert "Update overdue" in page.notice.text() and "Update overdue" in page.now.text()
    page = open_page(today=days_before(-40))
    assert "Out of date: 40 days old" in page.notice.text()
    next(store._folder.glob("*.json")).write_text("x")
    page = open_page(rates("gold"), filters={"group": "gold"})
    assert "damaged" in page.notice.text()


def test_an_update_appears_at_once_and_keeps_the_choice(open_page, store):
    page = open_page(counted(days_before(9), battles=900))
    page.show_hero(sid(2))
    assert page.win_trend.empty.isVisible()
    store.save([counted()])
    page.refresh()
    QApplication.processEvents()
    assert "1,000 matches" in page.now.text() and page.banner.accessibleName().startswith(
        "Sample Hero 2")
    line = page.win_trend.chart
    assert line.isVisible() and len(line.points) == 2 and line.points[0].gap_after
    for panel in (page.preban_trend, page.ban_trend):
        assert panel.chart.isVisible() and len(panel.chart.points) == 2
    page.show_hero(None)
    assert "of 900 until 11 May 2026" in page.changed.chart.rows[0].detail
    assert "chance alone" in page.changed.chart.rows[0].detail.lower()


def test_new_hero_data_and_unknown_heroes(open_page):
    page = open_page(counted(), heroes=3)
    assert "Unknown hero (sample:5)" in page.list.chart.rows[4].label
    page.show_hero(sid(5))
    page.grab()
    page.use_catalog(catalog())
    assert page.list.chart.rows[4].label == "Sample Hero 5"


def test_a_hidden_page_reads_nothing(store):
    class Untouched(StatsBook):
        def ranking(self, *_):
            raise AssertionError

    page = StatsPage(Untouched(store), catalog(), HeroPictures(PortraitStore(None)))
    page.show_profile(RankChoice(chosen="gold"))
    page.deleteLater()


def test_the_keyboard_reaches_everything(open_page):
    page = open_page(counted())
    page.activateWindow()
    page.list.chart.setFocus(Qt.FocusReason.TabFocusReason)
    QTest.keyClick(page.list.chart, Qt.Key.Key_Down)
    QTest.keyClick(page.list.chart, Qt.Key.Key_Return)
    assert page.banner.isVisible() and page.banner.accessibleName().startswith("Sample Hero 2")
    QTest.keyClick(page.list.chart, Qt.Key.Key_Escape)
    assert page.hero_area.isHidden() and page.overview_area.isVisible()
    page.fold.setChecked(True)
    seen = set()
    for _ in range(40):
        seen.add(QApplication.focusWidget())
        QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
    for control in (page.league, page.season, page.side, page.measure, page.mine, page.target,
                    page.compare, page.search, page.fold, page.list.chart,
                    page.lists[Measure.WIN].chart):
        assert control in seen, control.accessibleName()


def test_every_control_has_a_name(open_page):
    page = open_page(counted())
    for box in (page.league, page.season, page.side, page.measure, page.mine, page.target,
                page.compare, page.search):
        assert box.accessibleName()


@pytest.mark.parametrize("size", SHAPES)
@pytest.mark.parametrize("shown_hero", [None, sid(1)])
def test_each_shape_has_its_layout_and_clips_nothing(open_page, size, shown_hero):
    page = open_page(counted(), size=size)
    page.show_hero(shown_hero)
    QApplication.processEvents()
    assert page._shape is SHAPES[size] and page.size() == QSize(*size)
    places = [QRect(part.mapTo(page, QPoint(0, 0)), part.size())
              for part in (page.list_box, page.overview_area, page.hero_area) if part.isVisible()]
    wide = SHAPES[size] in (Shape.WIDE, Shape.VERY_WIDE)
    assert len(places) == (3 if wide else 2)
    for n, place in enumerate(places):
        assert page.rect().contains(place) and place.height() >= 150
        assert not any(place.intersects(other) for other in places[n + 1:])
    if SHAPES[size] is Shape.PORTRAIT:
        assert places[0].bottom() < places[1].top() and page.fold.isVisible()
    else:
        assert places[0].right() < places[1].left()
    for area in (page.overview_area, page.hero_area):
        if area.isVisible():
            assert area.widget().width() <= area.viewport().width()


@pytest.fixture
def wide_text():
    """Windows test runs measure text about twice as wide."""
    app = QApplication.instance()
    before, font = QFont(app.font()), QFont(app.font())
    font.setPointSizeF(font.pointSizeF() * 1.7)
    assert QFontMetricsF(font).horizontalAdvance("Statistics") > 1.6 * QFontMetricsF(
        before).horizontalAdvance("Statistics")
    app.setFont(font)
    yield
    app.setFont(before)


def test_the_page_never_keeps_the_window_wide_or_high(open_page, wide_text):
    page = open_page(counted(), size=(2600, 1500))
    page.show_hero(sid(1))
    for size in ((2600, 1500), (1260, 1000), (1000, 560)):
        page.resize(*size)
        QApplication.processEvents()
        assert page.minimumSizeHint().width() <= 900
    for _ in range(4):  # as while the edge of a window is dragged: each step gives up more
        page.resize(1000, 560)
        QApplication.processEvents()
    assert page.size() == QSize(1000, 560)


def test_no_part_ever_opens_a_window_of_its_own(open_page):
    before = {w for w in QApplication.topLevelWidgets() if w.isVisible()}
    page = open_page(counted(), rates("gold"))
    choose(page.league, "gold")
    page.show_hero(sid(1))
    now = {w for w in QApplication.topLevelWidgets() if w.isVisible()}
    assert now - before == {page}


def test_the_shape_follows_the_window():
    assert shape_of(QSize(1000, 1000)) is Shape.SMALL
    assert shape_of(QSize(1000, 1200)) is Shape.PORTRAIT
