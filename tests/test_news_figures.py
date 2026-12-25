"""G12: the time of the figures, and asking during the day only while it helps."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from draftiqe7.ingest import rta
from draftiqe7.models.hero import CatalogError
from draftiqe7.models.rta_stats import check
from draftiqe7.stats import Scope, StatsBook, StatsStore
from draftiqe7.stats.store import from_bytes, to_bytes
from draftiqe7.ui.charts import looked_text, span_text
from draftiqe7.updates.channel import Found
from draftiqe7.updates.schedule import Past, due_at, is_due
from draftiqe7.updates.service import Updates
from draftiqe7.updates.statistics import SAME_LOOKS, StatsChannel
from stats_samples import TODAY, rates
from test_stats_sources import HEROES, body, fetch, web  # noqa: F401 (fixtures)
from test_updates_statistics import Quick

TOP_LEAGUE = rta.league_url("s2", "legend")  # asked first on a further look
NOON = datetime(2026, 5, 20, 12).astimezone()


class Clock:
    now = NOON

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def channel(tmp_path, monkeypatch, fetch, clock):  # noqa: F811
    asked = []
    monkeypatch.setattr(rta, "download", lambda url: (asked.append(url), fetch.answer(url))[1])
    made = StatsChannel(tmp_path, lambda: HEROES, StatsBook(StatsStore(tmp_path)),
                        lambda: TODAY, now=clock)
    made.asked = asked
    return made


def stamped(web, hour):  # noqa: F811
    """The same figures for Legend, made at another hour of the day."""
    entries = web[TOP_LEAGUE]["value"]["result_body"]
    web[TOP_LEAGUE] = body(
        [e | {"regDate": f"2026-05-20 {hour:02}:21:41.18"} for e in entries])


def look(channel, extra=False):
    task = Quick()
    task.extra = extra
    channel.asked.clear()
    found = channel.find(task, None)
    channel.activate()
    return found


def test_the_time_is_kept_as_written_and_old_files_stay_valid():
    plain = rates()
    assert from_bytes(to_bytes(plain)).stamp is None and b"stamped" not in to_bytes(plain)
    moment = datetime.combine(plain.until, datetime.min.time()).replace(hour=10, minute=21)
    timed = replace(plain, stamp=moment)
    assert from_bytes(to_bytes(timed)).stamp == moment
    with pytest.raises(CatalogError):
        check(replace(plain, stamp=moment - timedelta(days=1)))


def test_a_later_time_of_the_same_day_is_news_and_an_earlier_one_is_not(channel, web):  # noqa: F811
    look(channel)
    assert channel._book.origin(Scope("legend")).stamp == datetime(2026, 5, 20, 10, 0)
    stamped(web, 16)
    assert look(channel).ready
    assert channel._book.origin(Scope("legend")).stamp.hour == 16
    stamped(web, 9)
    assert not look(channel).ready
    assert channel._book.origin(Scope("legend")).stamp.hour == 16
    assert "published 2026-05-20 16:21" in channel.release().content


def test_a_further_look_costs_two_requests_unless_the_time_moved(channel, web):  # noqa: F811
    look(channel)
    assert not look(channel, extra=True).ready
    assert channel.asked == [rta.SEASONS_URL, TOP_LEAGUE]
    stamped(web, 16)
    assert look(channel, extra=True).ready
    assert TOP_LEAGUE == channel.asked[1] and len(channel.asked) > 2
    assert rta.E7META_URL not in channel.asked


def test_three_same_times_in_a_row_mean_once_a_day(channel, web, clock):  # noqa: F811
    assert not channel.again  # nothing is known yet
    look(channel)
    assert channel.again
    for _ in range(SAME_LOOKS - 1):
        look(channel, extra=True)
        assert channel.again
    look(channel, extra=True)
    assert not channel.again
    # A day later the time has moved by a day: that is a daily source.
    clock.now += timedelta(days=1)
    web[TOP_LEAGUE] = body(
        [e | {"regDate": "2026-05-21 10:00:00.1"} for e in web[TOP_LEAGUE]["value"]["result_body"]])
    channel._today = lambda: TODAY + timedelta(days=1)
    look(channel)
    assert not channel.again
    clock.now += timedelta(days=8)
    look(channel)
    assert channel.again  # after a week the day is watched once more


def test_looked_at_is_noted_apart_from_the_figures(channel, clock):
    assert channel._book.looked("legend") is None
    look(channel)
    assert channel._book.looked("legend") == NOON
    clock.now += timedelta(hours=7)
    look(channel, extra=True)  # nothing new, but it was looked
    assert channel._book.looked("legend") == NOON + timedelta(hours=7)
    assert looked_text(channel._book.looked("legend")) == "looked at 20 May, 19:00"


def test_a_damaged_note_of_looks_does_no_harm(tmp_path):
    (tmp_path / "statistics").mkdir()
    for text in ("[1]", "{", '{"groups": 3, "stamp": 4, "same": "x"}'):
        (tmp_path / "statistics" / "looked.json").write_text(text)
        channel = StatsChannel(tmp_path, lambda: HEROES, StatsBook(StatsStore(tmp_path)))
        assert channel.again is False
        assert channel._book.looked("legend") is None
        channel._note(rta.Outcome(unchanged=("legend",), stamp=datetime(2026, 5, 20, 10)))


def test_words_for_both_sources():
    since, until = TODAY - timedelta(days=12), TODAY
    assert span_text(since, until, None, True) == "matches from 8 May until 20 May 2026"
    assert span_text(since, until, datetime(2026, 5, 20, 10, 21), False).endswith(
        "20 May 2026, published 10:21")
    assert ":" not in span_text(since, until, None, False)


def test_four_times_a_day_at_most_and_never_sooner_than_six_hours():
    start = datetime(2026, 5, 20, 0, 0).astimezone()
    past, looks, now = Past(), 0, start
    while now < start + timedelta(days=1):
        if is_due(past, now, daily=True, launch=True, again=True):  # opened again and again
            past, looks = Past(now), looks + 1
        now += timedelta(minutes=10)
    assert looks == 4
    tried = Past(start.replace(hour=23))
    next_day = start + timedelta(days=1, hours=1)
    assert is_due(tried, next_day, daily=True, launch=True, again=True)  # as daily as before
    assert due_at(Past(start), daily=True) == start + timedelta(days=1)


class Moving:
    """A channel that records how it was asked."""

    id, name, automatic, daily, again = "statistics", "Sample", True, True, True

    def __init__(self):
        self.asked = []

    def needs_consent(self):
        return False

    def find(self, task, held):
        self.asked.append(task.extra)
        return Found(False)


def test_the_app_tells_a_further_look_from_the_day_s_check(tmp_path, qt_app):
    clock, channel = Clock(), Moving()
    updates = Updates(tmp_path, [channel], {}, now=clock, packaged=False)

    def look_when(hours):
        clock.now += timedelta(hours=hours)
        updates._look()
        while updates.running:
            qt_app.processEvents()

    look_when(0)  # the first of all
    look_when(3)  # too soon
    look_when(4)
    look_when(24)  # another day
    assert channel.asked == [False, True, False]
    updates.close()
