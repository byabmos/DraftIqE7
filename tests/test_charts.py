"""Charts: exact values by mouse and keyboard, gaps as gaps, and always what they rest on."""

from datetime import timedelta

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from draftiqe7.ui.charts import (
    ChartPanel,
    KeyFigures,
    Point,
    Ranking,
    Row,
    TimeLine,
    percent,
    period_text,
    ticks,
)
from draftiqe7.ui.theme import COLOURS
from stats_samples import TODAY, days_before

SCOPE = "20 sample players · 5 May 2026 · 1,000 matches"


def rows(many=5):
    return [Row(f"k{n}", f"Sample Hero {n}", 1 / n, percent(1 / n), f"of {n}00",
                f"Sample Hero {n}: exactly {percent(1 / n)}", (0.5 / n, 1 / n))
            for n in range(1, many + 1)]


def points(*values, gap=None):
    return [Point(days_before(len(values) - n), value, "", f"day {n}: "
                  + (percent(value) if value is not None else "no figure"),
                  None if value is None else (value - 0.01, value + 0.01), n == gap)
            for n, value in enumerate(values)]


@pytest.fixture
def shown():
    kept = []

    def show(chart, fill, **kwargs):
        panel = ChartPanel(chart, **kwargs)
        fill(chart)
        panel.say(SCOPE)
        panel.resize(420, 420)
        panel.show()
        QApplication.processEvents()
        kept.append(panel)
        return panel

    yield show
    for panel in kept:
        panel.close()
        panel.deleteLater()


def move(widget, where):
    """The mouse over the widget, whatever other window the tests before have left there."""
    none = Qt.MouseButton.NoButton
    QApplication.sendEvent(widget, QMouseEvent(
        QEvent.Type.MouseMove, QPointF(where), QPointF(widget.mapToGlobal(where)), none, none,
        Qt.KeyboardModifier.NoModifier))


def test_exact_values_by_keyboard(shown):
    panel = shown(Ranking("Sample"), lambda c: c.set_rows(rows()))
    chart, chosen = panel.chart, []
    chart.chosen.connect(chosen.append)
    panel.activateWindow()
    chart.setFocus(Qt.FocusReason.TabFocusReason)
    assert panel.exact.text() == rows()[0].detail == chart.accessibleName().split(". ", 1)[1]
    QTest.keyClick(chart, Qt.Key.Key_Down)
    assert "Sample Hero 2" in panel.exact.text()
    QTest.keyClick(chart, Qt.Key.Key_End)
    QTest.keyClick(chart, Qt.Key.Key_Down)  # stays on the last one
    QTest.keyClick(chart, Qt.Key.Key_Return)
    assert "Sample Hero 5" in panel.exact.text() and chosen == ["k5"]
    chart.clearFocus()
    assert panel.exact.text() == ChartPanel.HINT


def test_exact_values_by_mouse(shown):
    panel = shown(Ranking("Sample"), lambda c: c.set_rows(rows()))
    chart, chosen = panel.chart, []
    chart.chosen.connect(chosen.append)
    third = QPoint(60, round(chart.row_height() * 2.5))
    move(chart, third)
    assert "Sample Hero 3" in panel.exact.text()
    QTest.mouseClick(chart, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, third)
    assert chosen == ["k3"]
    assert chart.at(QPointF(10, 5000)) == -1


def test_a_long_ranking_scrolls_with_the_keyboard(shown):
    panel = shown(Ranking("Sample"), lambda c: c.set_rows(rows(300)), scrolls=True)
    panel.chart.point_at(299)
    QApplication.processEvents()
    bar = panel.scroll.verticalScrollBar()
    assert bar.value() > 0.95 * bar.maximum()
    assert panel.scope.isVisible() and panel.scope.text() == SCOPE  # stays in view


def test_a_line_reads_every_day_and_names_missing_ones(shown):
    panel = shown(TimeLine("Sample"), lambda c: c.set_points(points(0.5, None, 0.52, 0.53)))
    chart = panel.chart
    panel.activateWindow()
    chart.setFocus(Qt.FocusReason.TabFocusReason)
    assert "day 3: 53.0%" in panel.exact.text()  # begins with the newest
    QTest.keyClick(chart, Qt.Key.Key_Left)
    QTest.keyClick(chart, Qt.Key.Key_Left)
    assert "day 1: no figure" in panel.exact.text()
    move(chart, QPoint(chart.width() - 20, 40))
    assert "day 3" in panel.exact.text()


def test_gaps_break_the_line(shown):
    chart = shown(TimeLine("Sample"), lambda c: c.set_points(
        points(0.5, None, 0.5, 0.5, 0.5, gap=3))).chart
    assert chart._runs() == [[0], [2, 3], [4]]
    picture, area = chart.grab().toImage(), chart._area()
    purple = QColor(COLOURS["secondary"])

    def drawn_between(a, b):
        x = round((chart._x(a, area) + chart._x(b, area)) / 2)
        y = round(chart._y(0.5, area))
        return any(abs(picture.pixelColor(x, y + d).green() - purple.green()) < 25
                   and picture.pixelColor(x, y + d).blue() > 185 for d in (-1, 0, 1))

    assert drawn_between(2, 3)
    assert not drawn_between(0, 2) and not drawn_between(3, 4)


@pytest.mark.parametrize("values", [(), (0.5,), (None,), (None, None), (0.0, 1.0), (0.3, 0.3)])
def test_few_or_equal_values_do_no_harm(shown, values):
    shown(TimeLine("Sample"), lambda c: c.set_points(points(*values))).grab()


def test_what_a_chart_rests_on_or_why_it_is_empty(shown):
    panel = shown(Ranking("Sample"), lambda c: c.set_rows(rows()))
    assert panel.scope.isVisible() and "1,000 matches" in panel.scope.text()
    panel.say("", empty="Not published.")
    assert panel.empty.isVisible() and panel.chart.isHidden() and panel.exact.isHidden()


def test_key_figures_fit_any_width_and_are_named():
    tiles = KeyFigures("Sample")
    tiles.set_items([("Win rate", "50.0%", "of 100"), ("Picked", "9.0%", "of 100"),
                     ("Banned", "Too few", "only 9")])
    heights = []
    for width in (900, 260, 120):
        tiles.resize(width, 60)
        tiles.show()
        QApplication.processEvents()
        heights.append(tiles.height())
        tiles.grab()
    assert heights == sorted(heights) and heights[0] < heights[-1]
    tiles.keep_to_one_row(True)
    assert tiles.height() < heights[-1] / 2
    tiles.grab()
    assert "Win rate: 50.0%, of 100" in tiles.accessibleName()
    tiles.close()


def test_round_axis_values_enclose_the_data():
    for low, high in ((0.49, 0.53), (0, 0.004), (0.97, 1.0), (0, 1), (0.5, 0.5), (0.123, 0.9)):
        found = ticks(low, high)
        assert found[0] <= low + 1e-9 and found[-1] >= high - 1e-9, (low, high, found)
        assert 3 <= len(found) <= 7 and found[0] >= 0 and found[-1] <= 1


def test_small_shares_never_read_as_zero():
    assert percent(0) == "0.0%" and percent(0.0002) == "below 0.1%" and percent(0.123) == "12.3%"
    assert period_text(TODAY - timedelta(days=200), TODAY) == "1 Nov 2025 to 20 May 2026"
