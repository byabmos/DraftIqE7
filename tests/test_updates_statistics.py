"""The statistics as an update channel, with invented answers and never the network."""

import urllib.error

import pytest

from draftiqe7.ingest import rta
from draftiqe7.ingest.fetch import Stopped
from draftiqe7.stats import StatsBook, StatsStore
from draftiqe7.updates.channel import UNREACHABLE, Task, UpdateError
from draftiqe7.updates.statistics import StatsChannel
from stats_samples import TODAY
from test_stats_sources import HEROES, body, fetch, web  # noqa: F401 (fixtures)


class Quick(Task):
    def sleep(self, seconds):
        self.check()


@pytest.fixture
def channel(tmp_path, monkeypatch, fetch):  # noqa: F811
    monkeypatch.setattr(rta, "download", fetch.answer)
    return StatsChannel(tmp_path, lambda: HEROES, StatsBook(StatsStore(tmp_path)), lambda: TODAY)


def test_new_figures_are_used_only_once_activated(channel, tmp_path):
    assert channel.release() is None and not channel.needs_consent()
    found = channel.find(Quick(), None)
    assert found.ready and found.version == "2026-05-20" and not found.problems
    assert channel.release() is None
    channel.activate()
    assert channel.release().version == "2026-05-20"
    assert "Gold" in channel.release().content and "Smilegate" in channel.release().source
    assert not list((tmp_path / "statistics" / "cache").iterdir())
    again = channel.find(Quick(), None)
    assert not again.ready and not again.note and not again.problems


def test_one_league_without_figures_is_no_failure(channel, web):  # noqa: F811
    web[rta.league_url("s2", "legend")] = body([])
    first = channel.find(Quick(), None)
    assert first.ready and set(first.problems) == {"Legend"}
    second = channel.find(Quick(), None)  # nothing new, and Legend is still empty
    assert not second.ready and set(second.problems) == {"Legend"}


def test_only_when_everything_failed_is_it_a_failure(channel, web):  # noqa: F811
    channel.find(Quick(), None)
    channel.activate()
    for url in list(web):
        web[url] = urllib.error.HTTPError(url, 404, "gone", {}, None)
    with pytest.raises(UpdateError) as failure:
        channel.find(Quick(), None)
    assert failure.value.kind == UNREACHABLE and "https" not in str(failure.value)
    assert channel.release().version == "2026-05-20"


def test_cancelling_leaves_everything_as_it_was(channel, tmp_path):
    task = Quick()
    task.stop()
    with pytest.raises(Stopped):
        channel.find(task, None)
    assert not list(tmp_path.glob("statistics/*.json"))
