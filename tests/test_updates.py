"""The updates, with invented files, a server and a clock made here. Never the network."""

import hashlib
import json
import os
import re
import threading
import urllib.error
from datetime import datetime, timedelta, timezone

import pytest

from draftiqe7.data_pack import make_pack
from draftiqe7.db.database import open_database
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.ingest import fetch as web_access
from draftiqe7.ingest.adapters import NEWEST
from draftiqe7.ingest.fetch import Answer, Fetcher, Missing, NotApproved
from draftiqe7.models.hero import APPROVED_SOURCES, load_hero_database, parse_content
from draftiqe7.roster import Playstyle, Readiness
from draftiqe7.updates import journal, service
from draftiqe7.updates.changes import compare, digest, keep_history
from draftiqe7.updates.channel import Included
from draftiqe7.updates.files import JsonFile
from draftiqe7.updates.fingerprint import differences, fingerprint
from draftiqe7.updates.heroes import HeroChannel
from draftiqe7.updates.schedule import Past, due_at, is_due
from draftiqe7.updates.service import Updates
from test_hero_ui import png
from test_ingest import official, web  # noqa: F401 (a fixture)

HERE = timezone(timedelta(hours=2))
START = datetime(2026, 6, 1, 9, 0, tzinfo=HERE)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*_args, **_options):
        raise AssertionError("a test tried to use the network")
    monkeypatch.setattr(web_access.urllib.request, "build_opener", refuse)


class Clock:
    def __init__(self):
        self.time = START

    def __call__(self):
        return self.time

    def forward(self, **what):
        self.time += timedelta(**what)


class Server:
    """Answers like the sources do, from a dictionary by the end of the address."""

    def __init__(self, files, clock):
        self.files, self.clock = files, clock
        self.down: set[str] = set()  # parts of addresses that cannot be reached
        self.asked, self.sent = [], []
        self.ahead = timedelta(0)
        self.gate: threading.Event | None = None

    def __call__(self, url, tag=None, *, timeout=0, stop=lambda: None):
        self.asked.append(url)
        if self.gate is not None:
            while not self.gate.wait(0.01):
                stop()
        if any(part in url for part in self.down):
            raise urllib.error.URLError("down")
        for ending, content in self.files.items():
            if url.endswith(ending):
                content = content if isinstance(content, bytes) else json.dumps(content).encode()
                mark = f'"{hash(content)}"'
                sent = self.clock() + self.ahead
                if mark == tag:
                    return Answer(None, tag, sent)
                self.sent.append(url)
                return Answer(content, mark, sent)
        raise urllib.error.HTTPError(url, 404, "", {}, None)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def server(web, clock):  # noqa: F811
    for code, colour in (("c1901", "red"), ("c2901", "blue"), ("c3902", "green")):
        web[f"{code}_s.png"] = png(colour)
        web[f"portrait/{code}.png"] = png(colour)
    # The one source that the files of test_ingest.py leave out.
    for name in NEWEST:
        web[f"{name.replace(' ', '%20')}.json"] = {"character": {
            "gameCode": "c9990", "name": "Unknown", "zodiac": None, "releaseDate": "",
            "skills": {f"s{slot}": {"notes": ""} for slot in (1, 2, 3)}},
            "sources": [{"collectedAt": "2026-05-01"}]}
    return Server(web, clock)


class App:
    """The updates with a real database, as the window sets them up."""

    def __init__(self, directory, server, clock, **options):
        self.directory = directory
        self.connection = open_database(directory / "user.db")
        self.settings = AppSettings(self.connection)
        self.used, self.said, self.drafting = [], [], False
        self.heroes = HeroChannel(directory, load_hero_database(directory)[0], now=clock)
        self.updates = Updates(
            directory, [self.heroes, Included("rules", "Draft rules", None, "")], self.settings,
            busy=lambda: self.drafting, fingerprint=lambda: fingerprint(self.connection),
            use=lambda channel: self.used.append(channel.catalog), now=clock, ask=server,
            **({"packaged": True} | options))
        self.updates.said.connect(self.said.append)

    def settle(self):
        """Let everything that was begun come to its end."""
        for _ in range(20):
            if self.updates._job is None:
                return
            self.updates._thread.join(20)
            self.updates._empty()
        raise AssertionError("the updates never end")

    def check(self):
        self.updates.check()
        self.settle()

    def by_itself(self):
        self.updates._look()
        self.settle()

    def file(self, name="heroes.json"):
        return (self.directory / "hero_data" / name).read_bytes()

    def names(self):
        return {hero.name for hero in load_hero_database(self.directory)[0].heroes}

    @property
    def status(self):
        return self.updates.of(self.heroes)

    def last(self):
        return self.updates.journal.entries[-1]


@pytest.fixture
def start(tmp_path, server, clock, monkeypatch):
    monkeypatch.setattr("draftiqe7.updates.channel.TRIES", 1)
    opened = []

    def _start(**options):
        for app in opened:
            app.updates.close()
        app = App(tmp_path, server, clock, **options)
        opened.append(app)
        return app

    yield _start
    for app in opened:
        app.updates.close()
        app.connection.close()


@pytest.fixture
def app(start):
    """With data and a player who has made choices."""
    app = start()
    app.check()
    repo = ProfileRepository(app.connection)
    profile = repo.create("Me")
    repo.set_readiness(profile.id, "e7:c1901", Readiness.READY)
    repo.set_speed(profile.id, "e7:c1901", 201)
    repo.set_playstyles(profile.id, [Playstyle.CONTROL])
    return app


def add_hero(server, name="Newcomer", code="c1950"):
    server.files["epic7_hero.json"] = {"en": [
        *server.files["epic7_hero.json"]["en"], official(code, name)]}
    server.files[f"{code}_s.png"] = server.files[f"portrait/{code}.png"] = png("yellow")


# Collecting and installing


def test_the_first_collection_waits_for_the_player(start, server):
    app = start()
    app.by_itself()
    assert server.asked == [] and app.heroes.needs_consent()
    app.check()
    assert len(app.names()) == 5 and app.used
    assert app.heroes.release().content == (
        "5 heroes, 3 portraits, 3 icons; skill texts follow balance notices to 2026-09-17")
    assert app.last().result == journal.INSTALLED and app.last().by == "hand"


def test_a_new_hero_arrives_with_its_portrait_and_only_that_is_downloaded(app, server, clock):
    server.sent.clear()
    add_hero(server)
    clock.forward(days=1)
    app.by_itself()
    assert "Newcomer" in app.names()
    assert sorted(server.sent) == sorted([
        "https://static-pubcomm.onstove.com/gameRecord/epic7/epic7_hero.json",
        "https://static-pubcomm.onstove.com/event/live/epic7/guide/images/hero/c1950_s.png",
        "https://static-pubcomm.onstove.com/event/live/epic7/guide/images/hero/portrait/c1950.png"])
    entry = app.last()
    assert entry.details == ("New: Newcomer",) and entry.version == "2026-06-02"
    assert entry.before == entry.after != ""
    assert "Game data updated: 1 new" in app.said


def test_the_same_facts_on_another_day_are_no_new_version(app, clock):
    before = app.file()
    clock.forward(days=1)
    app.by_itself()
    assert app.last().result == journal.UNCHANGED and app.file() == before
    assert app.status.succeeded.startswith("2026-06-02")
    assert not (app.directory / "hero_data" / "heroes.previous.json").exists()


def test_two_versions_of_one_day_have_different_names(app, server):
    add_hero(server)
    app.check()
    assert app.heroes.release().version == "2026-06-01.2"
    add_hero(server, "Another", "c1951")
    app.check()
    assert app.heroes.release().version == "2026-06-01.3"


def test_a_changed_picture_is_noticed_within_one_round(app, server, clock):
    old = {hero.name: hero.portrait for hero in app.heroes.catalog.heroes}
    server.files["portrait/c1901.png"] = png("white")
    asked = []
    for _ in range(13):
        server.asked.clear()
        clock.forward(days=1)
        app.by_itself()
        asked.append(sum("portrait/c1901" in url for url in server.asked))
    new = {hero.name: hero.portrait for hero in app.heroes.catalog.heroes}
    assert sum(asked) == 1  # and not daily
    assert new["Testa"] != old["Testa"] and new["Dark Testa"] == old["Dark Testa"]


def test_a_players_own_picture_is_left_alone(app, server, clock):
    catalog = app.heroes.catalog
    entry = next(hero for hero in catalog.heroes if hero.name == "Testa").portrait
    data = json.loads(app.file())
    own = app.directory / "hero_data" / "portraits" / "own.png"
    own.write_bytes(png("black"))
    for hero in data["heroes"]:
        if hero["name"] == "Testa":
            hero["portrait"] = {
                "file": "own.png", "sha256": hashlib.sha256(png("black")).hexdigest()}
    (app.directory / "hero_data" / "heroes.json").write_text(json.dumps(data), encoding="utf-8")
    for _ in range(13):
        clock.forward(days=1)
        app.by_itself()
    testa = next(h for h in load_hero_database(app.directory)[0].heroes if h.name == "Testa")
    assert testa.portrait.file == "own.png" and entry.file != "own.png"


def test_the_download_cache_does_not_keep_the_pictures_twice(app):
    pictures = {path.stat().st_size for path in (app.directory / "hero_data" / "portraits").iterdir()}
    cached = [path for path in (app.directory / "import_cache").iterdir()
              if path.suffix != ".mark" and path.read_bytes().startswith(b"\x89PNG")]
    assert pictures and cached == []


# The player's data


def rows(app):
    return "\n".join(app.connection.iterdump()), (app.directory / "user.db").read_bytes()


def test_the_players_data_is_byte_for_byte_the_same_after_everything(app, server, clock):
    before = rows(app)
    add_hero(server)
    clock.forward(days=1)
    app.by_itself()  # success
    assert app.last().result == journal.INSTALLED and rows(app) == before
    server.down = {"epic7_hero.json"}
    clock.forward(days=1)
    app.by_itself()  # failure
    assert app.last().result == journal.FAILED and rows(app) == before
    app.updates.go_back()
    app.settle()
    assert app.last().result == journal.WENT_BACK and rows(app) == before
    app.updates.try_broken()
    app.settle()
    assert app.last().result == journal.TESTED and rows(app) == before


def test_the_fingerprint_names_what_differs(app):
    before = fingerprint(app.connection)
    ProfileRepository(app.connection).set_speed(1, "e7:c1901", 202)
    after = fingerprint(app.connection)
    assert differences(before, after) == ["readiness"]
    assert {"profiles", "readiness", "playstyles", "settings", "drafts"} <= before.keys()


def test_a_changed_profile_is_said_loudly(app, server, clock):
    add_hero(server)
    app.updates.begin_trial()
    app.updates._use = lambda channel: ProfileRepository(app.connection).set_speed(
        1, "e7:c1901", 1)
    clock.forward(days=1)
    app.by_itself()
    assert "WARNING" in app.last().text and app.last().before != app.last().after
    assert "readiness" in app.updates.trial.returns[-1][1]


# Failures


@pytest.mark.parametrize("damage", ["offline", "half", "not json", "no heroes", "picture server"])
def test_a_failure_keeps_the_data_and_says_why(app, server, clock, damage):
    before = app.file()
    listed = server.files["epic7_hero.json"]
    if damage == "offline":
        server.down = {"https://"}
    elif damage == "half":
        server.files["epic7_hero.json"] = {"en": listed["en"][:2]}
    elif damage == "not json":
        server.files["epic7_hero.json"] = b"<html>Sorry"
    elif damage == "no heroes":
        server.files["epic7_hero.json"] = {"en": []}
    else:
        add_hero(server)
        server.down = {"/images/hero/"}
    clock.forward(days=1)
    app.by_itself()
    assert app.file() == before and app.last().result == journal.FAILED
    assert app.status.problem and app.status.failures == 1
    assert "http" not in app.status.problem and "Error" not in app.status.problem
    # It recovers by itself.
    server.down, server.files["epic7_hero.json"] = set(), listed
    clock.forward(minutes=15)
    app.by_itself()
    assert app.status.problem == "" and app.status.failures == 0


@pytest.mark.parametrize("damage", ["down", "format"])
def test_a_source_that_fails_costs_nothing_that_is_known(app, server, clock, damage):
    add_hero(server)
    if damage == "down":
        server.down = {"e7meta"}
    else:
        server.files["public/data/skills.json"] = {"other": "shape"}
    clock.forward(days=1)
    app.by_itself()
    assert "Newcomer" in app.names()  # the others go on
    testa = next(hero for hero in app.heroes.catalog.heroes if hero.name == "Testa")
    assert testa.skills[1].name == "Wait"
    assert "e7meta" in app.status.problem and app.status.failures == 1
    assert any("e7meta" in line for line in app.last().details)
    clock.forward(minutes=15)  # and the source is asked again soon
    server.asked.clear()
    app.by_itself()
    assert server.asked


def test_a_source_that_fails_without_earlier_files_is_refused_not_swallowed(app, server, clock):
    for path in (app.directory / "import_cache").iterdir():
        path.unlink()
    server.down = {"e7meta"}
    before = app.file()
    clock.forward(days=1)
    app.by_itself()
    assert app.file() == before and "e7meta" in app.status.problem


def test_a_damaged_picture_of_a_new_hero_is_left_out_and_asked_for_again(app, server, clock):
    add_hero(server)
    server.files["portrait/c1950.png"] = b"garbage"
    clock.forward(days=1)
    app.by_itself()
    newcomer = next(hero for hero in app.heroes.catalog.heroes if hero.name == "Newcomer")
    assert newcomer.portrait is None and newcomer.icon is not None
    server.files["portrait/c1950.png"] = png("yellow")
    clock.forward(days=1)
    app.by_itself()
    newcomer = next(hero for hero in app.heroes.catalog.heroes if hero.name == "Newcomer")
    assert newcomer.portrait is not None


def test_a_lost_picture_file_comes_back(app, clock):
    entry = next(hero for hero in app.heroes.catalog.heroes if hero.name == "Testa").portrait
    path = app.directory / "hero_data" / "portraits" / entry.file
    content = path.read_bytes()
    path.unlink()
    clock.forward(days=1)
    app.by_itself()
    assert path.read_bytes() == content


def test_an_unexpected_fault_is_caught_and_reported(app, clock, monkeypatch):
    monkeypatch.setattr(app.heroes, "_collect", lambda *a, **k: 1 / 0)
    clock.forward(days=1)
    app.by_itself()
    assert "unexpected" in app.status.problem and app.updates.running is None


def test_a_file_that_another_program_holds_is_tried_again(app, server, clock, monkeypatch):
    before = app.file()
    add_hero(server)
    real = os.replace

    def held(source, target):
        if str(target).endswith("heroes.json"):
            raise PermissionError(13, "in use")
        real(source, target)

    monkeypatch.setattr(os, "replace", held)
    clock.forward(days=1)
    app.by_itself()
    assert app.file() == before and "in use" in app.status.problem
    assert not app.updates.waits(app.heroes)
    monkeypatch.setattr(os, "replace", real)
    clock.forward(minutes=15)
    app.by_itself()
    assert "Newcomer" in app.names() and app.status.problem == ""


def test_too_little_space_is_said_before_anything_is_downloaded(start, server, monkeypatch):
    app = start()
    monkeypatch.setattr("draftiqe7.updates.heroes.SPACE", 2**62)
    app.check()
    assert "free on the disk" in app.status.problem and server.asked == []


# Going back


def test_going_back_and_forth(app, server, clock):
    add_hero(server)
    clock.forward(days=1)
    app.by_itself()
    app.updates.go_back()
    app.settle()
    assert "Newcomer" not in app.names() and app.status.gone_back
    # The app offers the same data again on the next day, but does not use it by itself.
    clock.forward(days=1)
    app.by_itself()
    assert "Newcomer" not in app.names() and "went back" in app.last().text
    app.check()
    assert "Newcomer" not in app.names()
    # Something else that is new may come.
    add_hero(server, "Third", "c1951")
    clock.forward(days=1)
    app.by_itself()
    assert {"Newcomer", "Third"} <= app.names()


def test_the_newest_can_be_used_again(app, server, clock):
    add_hero(server)
    clock.forward(days=1)
    app.by_itself()
    newest = app.file()
    for _ in range(2):
        app.updates.go_back()
        app.settle()
    assert app.file() == newest and not app.status.gone_back and app.status.held == ""


def test_there_is_no_way_back_to_a_damaged_version(app, server, clock):
    assert app.heroes.earlier() is None
    add_hero(server)
    app.check()
    assert app.heroes.earlier() == "2026-06-01"
    (app.directory / "hero_data" / "heroes.previous.json").write_text("{")
    before = app.file()
    app.updates.go_back()
    app.settle()
    assert app.heroes.earlier() is None and app.file() == before and app.status.problem


# Schedule


def at(**what):
    return START + timedelta(**what)


def test_the_schedule():
    never = Past()
    assert due_at(never, daily=True) is None
    good = Past(START)
    assert due_at(good, daily=False) == at(hours=6)
    assert due_at(good, daily=True) == START.replace(hour=0) + timedelta(days=1)
    late = Past(START.replace(hour=23))
    assert due_at(late, daily=True) == late.tried + timedelta(hours=6)
    assert is_due(good, at(minutes=1), daily=False, launch=True)  # at every start
    assert not is_due(good, at(hours=3), daily=True, launch=True)  # but sources once a day
    for failures, wait in ((1, {"minutes": 15}), (2, {"hours": 1}), (3, {"hours": 6}),
                           (9, {"hours": 6})):
        past = Past(START, failures)
        assert due_at(past, daily=True) == at(**wait)
        assert not is_due(past, at(**wait) - timedelta(seconds=1), daily=True)
        assert is_due(past, at(**wait), daily=True)
    assert is_due(Past(START, 5), at(minutes=15), daily=True, launch=True)
    assert is_due(Past(at(days=400)), START, daily=True)  # the clock was set back


def test_the_app_follows_the_schedule(app, server, clock):
    server.asked.clear()
    for hours in (1, 5, 6):  # until 21:00 of the same day
        clock.forward(hours=hours)
        app.by_itself()
    assert server.asked == []
    clock.forward(hours=3)
    app.by_itself()
    assert server.asked
    count = len(app.updates.journal.entries)
    server.down = {"https://"}
    clock.forward(days=1)
    app.by_itself()
    clock.forward(minutes=14)
    app.by_itself()
    assert len(app.updates.journal.entries) == count + 1
    clock.forward(minutes=1)
    app.by_itself()
    clock.forward(minutes=59)
    app.by_itself()
    assert len(app.updates.journal.entries) == count + 2
    clock.forward(minutes=1)
    app.by_itself()
    assert len(app.updates.journal.entries) == count + 3


def test_switched_off_means_nothing_happens_unless_asked(app, server, clock):
    app.updates.set_automatic(False)
    server.asked.clear()
    clock.forward(days=30)
    app.by_itself()
    assert server.asked == []
    app.check()
    assert server.asked


def test_the_setting_is_on_at_first_and_kept(start):
    app = start()
    assert app.updates.automatic
    app.updates.set_automatic(False)
    assert not start().updates.automatic


def test_the_schedule_survives_a_restart(app, start, server, clock):
    clock.forward(hours=1)
    server.asked.clear()
    again = start()
    again.by_itself()
    assert server.asked == []


# Waiting, cancelling, closing


def test_installing_waits_for_the_draft(app, server, clock):
    add_hero(server)
    app.drafting = True
    clock.forward(days=1)
    app.by_itself()
    assert "Newcomer" not in app.names() and app.updates.waits(app.heroes)
    app.updates._install()
    assert "Newcomer" not in app.names()
    app.drafting = False
    app.updates._install()
    app.settle()
    assert "Newcomer" in app.names() and not app.updates.waits(app.heroes)


def test_what_waits_survives_a_restart(app, start, server, clock):
    add_hero(server)
    app.drafting = True
    clock.forward(days=1)
    app.by_itself()
    again = start()
    server.asked.clear()
    again.updates.start()
    again.settle()
    assert "Newcomer" in again.names() and server.asked == []
    assert again.last().by == "app" and again.last().details == ("New: Newcomer",)


def test_cancelling_changes_nothing_and_answers_at_once(app, server, clock):
    before = app.file()
    add_hero(server)
    server.gate = threading.Event()
    app.updates.check()
    thread = app.updates._thread
    app.updates.cancel()
    assert app.updates.running is None and app.last().result == journal.STOPPED
    thread.join(5)
    assert not thread.is_alive() and app.file() == before
    server.gate = None
    app.check()
    assert "Newcomer" in app.names()


def test_a_first_collection_goes_on_where_it_was_stopped(start, server):
    app = start()
    done = []
    original = Fetcher.get

    def get(self, url, **options):
        if url.endswith(".png") and len(done) >= 3:
            app.updates._task.stop()
        content = original(self, url, **options)
        done.append(url)
        return content

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Fetcher, "get", get)
        app.check()
    assert app.heroes.needs_consent()
    pictures = [url for url in server.sent if url.endswith(".png")]
    app.check()
    again = [url for url in server.sent if url.endswith(".png")]
    assert len(app.names()) == 5 and len(set(again)) == len(again) == 6
    assert len(pictures) < 6


def test_closing_during_an_update_is_quick_and_safe(app, start, server, clock):
    before = app.file()
    add_hero(server)
    server.gate = threading.Event()
    clock.forward(days=1)
    app.updates._look()
    begun = datetime.now()
    app.updates.close()
    assert datetime.now() - begun < timedelta(seconds=2)
    assert app.file() == before
    server.gate = None
    again = start()
    again.by_itself()  # begun again, because it never came to an end
    assert "Newcomer" in again.names()


def test_a_server_that_does_not_answer_cannot_hold_up_closing(app, server, clock, monkeypatch):
    never = threading.Event()
    monkeypatch.setattr(app.updates, "_asking", lambda *a, **k: never.wait(8) and None)
    clock.forward(days=1)
    app.updates._look()
    begun = datetime.now()
    app.updates.close()
    assert datetime.now() - begun < timedelta(seconds=2)
    never.set()


# Data packs


def test_a_pack_is_used_without_a_restart(app, server, tmp_path, start):
    add_hero(server)
    app.check()
    pack = tmp_path / "pack.zip"
    make_pack(app.directory, pack)
    app.updates.go_back()
    app.settle()
    app.updates.import_pack(pack)
    app.settle()
    assert "Newcomer" in app.names() and app.last().by == "hand"
    pack.write_bytes(b"nothing")
    before = app.file()
    app.updates.import_pack(pack)
    app.settle()
    assert app.status.problem and app.file() == before


# The broken update


def test_the_broken_updates_are_refused_and_change_nothing(app):
    before = app.file()
    app.updates.try_broken()
    app.settle()
    assert app.updates.test.good and len(app.updates.test.attempts) == 4
    assert app.file() == before and "4 of 4" in app.last().text
    assert app.last().before == app.last().after


def test_a_broken_update_that_passes_is_an_alarm(app, monkeypatch):
    app.updates.begin_trial()
    monkeypatch.setattr(app.heroes, "check", lambda content, current: current)
    app.updates.try_broken()
    app.settle()
    assert not app.updates.test.good and "0 of 4" in app.last().text
    assert "not refused" in app.updates.trial.returns[-1][1]


# Files of its own


def test_damaged_files_are_set_aside_and_said(app, start):
    folder = app.directory / "updates"
    for name in ("state", "trial", "log"):
        (folder / f"{name}.json").write_text('{"channels": {"heroes": {"tried": 3}}, "entries": 1}')
    again = start()
    assert len(again.updates.problems) == 3
    assert {path.name for path in folder.glob("*.damaged.json")} == {
        "state.damaged.json", "trial.damaged.json", "log.damaged.json"}
    again.check()
    assert again.status.succeeded


def test_the_log_stays_small(app):
    for number in range(journal.KEPT + 20):
        app.updates.journal.add(journal.Entry(
            START.isoformat(), "heroes", "installed", "app", str(number), "x" * 50,
            journal.shortened(tuple(f"New: Hero {n}" for n in range(500)))))
    kept = journal.Journal(app.directory)
    assert len(kept.entries) == journal.KEPT and kept.problem is None
    assert kept.entries[-1].details[-1] == "and 440 more"


def test_a_file_that_cannot_be_written_is_said(tmp_path):
    (tmp_path / "file").write_text("x")
    file = JsonFile(tmp_path / "file" / "state.json", "The state")
    assert not file.save({}) and "could not be saved" in file.problem


# Fetching


def test_only_approved_addresses_are_read():
    for url in ("https://example.com/x", "https://raw.githubusercontent.com/someone/else/x",
                "https://raw.githubusercontent.com/Joordy18/e7meta/../../x/y"):
        with pytest.raises(NotApproved):
            web_access.ask(url)
    with pytest.raises(NotApproved):
        web_access._Redirects().redirect_request(None, None, 302, "", {}, "https://example.com")


def test_unusable_answers_never_replace_the_last_good_copy(tmp_path):
    replies = [b"good", b"bad", b"bad"]
    fetch = Fetcher(tmp_path, download=lambda url: replies.pop(0), hold=True)
    fetch.get("https://x/a")
    fetch.accept()
    assert fetch.get("https://x/a") == b"bad" == fetch.get("https://x/a")
    assert fetch.earlier().get("https://x/a") == b"good"
    fetch.discard()
    assert len(replies) == 1 and fetch.earlier().get("https://x/a") == b"good"
    with pytest.raises(Missing):
        fetch.earlier().get("https://x/b")


def test_a_damaged_copy_in_the_cache_is_sent_again(tmp_path):
    asked = []

    def ask(url, tag):
        asked.append(tag)
        return Answer(None, tag) if tag == "t" else Answer(b"content", "t")

    fetch = Fetcher(tmp_path, ask=ask)
    assert [fetch.get("https://x/a") for _ in range(2)] == [b"content"] * 2
    copy = next(path for path in tmp_path.iterdir() if re.fullmatch("[0-9a-f]{64}", path.name))
    copy.write_bytes(b"cont")
    assert fetch.get("https://x/a") == b"content" and asked == [None, "t", None]


# Comparing


def test_balance_patches_that_a_source_forgets_stay_known():
    note = "Changed on 2026-05-01, after these texts were collected. Big is now: More."
    old = {"heroes": [{"id": "a", "changes": ["2026-05-01"], "skills": [1], "notes": [note, "x"],
                       "provenance": {"changes": "e7meta"}}]}
    new = {"heroes": [{"id": "a", "skills": [1], "notes": [], "provenance": {}}, {"id": "b"}],
           "sources": [{"id": "e7meta"}]}
    keep_history(new, old)
    assert new["heroes"][0] == {"id": "a", "skills": [1], "notes": [note],
                                "changes": ["2026-05-01"], "provenance": {"changes": "e7meta"}}
    renewed = {"heroes": [{"id": "a", "skills": [2]}], "sources": []}
    keep_history(renewed, old)
    assert "notes" not in renewed["heroes"][0]  # the texts are newer now


def test_what_is_lost_and_what_is_a_change_of_the_game(app, server, clock):
    old = app.heroes.catalog
    server.files["feed.json"]["balance"] = {"date": "2026-05-31", "changes": [{"code": "c2901"}]}
    del server.files["stove_imprints.json"]["heroes"]["c1901"]
    data = json.loads(app.file())
    for hero in data["heroes"]:
        if hero["name"] == "Dark Testa":
            hero["changes"] = ["2026-05-31"]
            hero["skills"][0]["name"] = "Other"
        if hero["name"] == "Testa":
            hero.pop("imprints")
            hero["changes"] = ["2020-01-01", *hero["changes"]]
    changes = compare(old, parse_content(json.dumps(data).encode(), APPROVED_SOURCES))
    assert changes.game == ("Balance change of Dark Testa on 2026-05-31",)
    assert changes.lost == ("Testa (imprints)",)
    assert len(changes.changed) == 2 and changes.new == ()


def test_the_digest_ignores_only_the_dates():
    data = {"data_version": "1", "updated": "x", "sources": [], "heroes": [{"id": "a"}]}
    assert digest(data) == digest(data | {"data_version": "2", "updated": "y"})
    assert digest(data) != digest(data | {"heroes": []})


def test_retries_are_not_late():
    assert service.LOOK <= 60_000  # a retry after 15 minutes is not half an hour late
