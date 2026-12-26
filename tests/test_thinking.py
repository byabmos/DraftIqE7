"""The thought-out list on the screen: it takes the place of the first one, without a jump."""

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QWidget

from coach_world import CATALOG, EVERYBODY, THEIRS, drafted, matches
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import Situation
from draftiqe7.ui import thinking as module
from draftiqe7.ui.thinking import Thinking
from stats_samples import sid


@pytest.fixture
def world(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path))
    situation = Situation(drafted(THEIRS, picks=(2,)), EVERYBODY, group="top")
    return coach, situation, coach.advise(situation)


def arrived(thinking):
    thinking.wait()
    QApplication.processEvents()


def test_the_better_list_arrives_and_a_stale_one_does_not(world):
    owner, found = QWidget(), []
    thinking = Thinking(owner, lambda: False, lambda: False)
    thinking.ready.connect(found.append)
    thinking.about(*world)
    arrived(thinking)
    assert len(found) == 1 and found[0].thought and len(found[0].suggestions) == 5
    thinking.about(*world)
    thinking.stop()  # the draft went on
    arrived(thinking)
    assert len(found) == 1


def test_it_waits_while_the_player_reads_or_moves_over_the_cards(world, monkeypatch):
    owner, found, reads = QWidget(), [], [True]
    thinking = Thinking(owner, lambda: reads[0], lambda: True)
    thinking.ready.connect(found.append)
    thinking.about(*world)
    arrived(thinking)
    assert not found and thinking._again.isActive()
    reads[0] = False
    places = iter([QPoint(5, 5), QPoint(5, 5), QPoint(9, 9), QPoint(9, 9), QPoint(9, 9)])
    monkeypatch.setattr(module.QCursor, "pos", lambda: next(places))
    thinking._pointer = QPoint(1, 1)
    thinking._show()
    assert not found  # it moves
    thinking._pointer = QPoint(9, 9)
    monkeypatch.setattr(module.QCursor, "pos", lambda: QPoint(9, 9))
    thinking._show()
    assert len(found) == 1


def test_a_tap_right_after_the_change_belongs_to_the_old_list(world):
    owner = QWidget()
    thinking = Thinking(owner, lambda: False, lambda: False)
    thinking.about(*world)
    assert not thinking.too_soon(0, sid(1))  # nothing has changed yet
    arrived(thinking)
    before = [one.hero for one in world[2].suggestions]
    assert not thinking.too_soon(0, before[0])  # the same hero at the same place
    assert thinking.too_soon(0, before[1]) and thinking.too_soon(1, "sample:99")


def test_a_fault_costs_nothing_but_the_better_list(world, monkeypatch, caplog):
    owner, found = QWidget(), []
    thinking = Thinking(owner, lambda: False, lambda: False)
    thinking.ready.connect(found.append)
    coach, situation, advice = world
    monkeypatch.setattr(coach, "think", lambda *_: 1 / 0)
    thinking.about(coach, situation, advice)
    arrived(thinking)
    assert not found and "Thinking ahead failed" in caplog.text
    thinking.finish()
