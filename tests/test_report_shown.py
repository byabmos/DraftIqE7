"""What the app had suggested in the last drafts: kept beside the screen, and never in the way."""

import gzip
import json
import os
import threading
import time
from pathlib import Path

import pytest

from coach_world import CATALOG, EVERYBODY, MINE, drafted, matches
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import Situation
from draftiqe7.draft.choices import Target
from draftiqe7.draft.state import Kind, Side
from draftiqe7.report import shown as module
from draftiqe7.report.shown import MOST_DRAFTS, Shown, new_token, token_in
from draftiqe7.report.story import key


@pytest.fixture(scope="module")
def coach(tmp_path_factory):
    return Coach(CATALOG, None, matches(tmp_path_factory.mktemp("figures")))


@pytest.fixture
def store(tmp_path):
    made = Shown(tmp_path)
    yield made
    made.close()


def name(hero):
    return hero


def situation(*picks, **more):
    return Situation(drafted(MINE, picks=picks), EVERYBODY, group="top", **more)


def tell(store, token, coach, asked, think=False):
    advice = coach.advise(asked)
    store.first(token, asked, advice, name)
    if think:
        store.thought(coach.think(asked, advice))


def files(tmp_path):
    return sorted((tmp_path / "shown").glob("*"))


def test_both_lists_stay_with_the_draft_over_a_restart(store, coach, tmp_path):
    token = new_token()
    tell(store, token, coach, situation(), think=True)
    tell(store, token, coach, situation(1, 2, 3))
    here = store.of(token)()
    store.close()
    later = Shown(tmp_path).of(token)()
    assert later == here and len(later) == 2
    text = later[key(situation().draft)]
    assert "First list" in text and "Thought-out list" in text
    assert "No thought-out list stood there" in later[key(situation(1, 2, 3).draft)]
    assert [path.name for path in files(tmp_path)] == [f"{token}.json.gz"]


def test_the_newest_list_of_a_state_counts_and_a_chosen_place_does_not(store, coach):
    token, asked = new_token(), situation()
    tell(store, token, coach, asked, think=True)
    tell(store, token, coach, asked)  # the roster was changed, and the pick came quickly
    chosen = situation(target=Target(Kind.PICK, Side.THEIRS))
    tell(store, token, coach, chosen, think=True)
    found = store.of(token)()
    assert list(found) == [key(asked.draft)]
    assert "No thought-out list" in found[key(asked.draft)]


def test_drafts_do_not_mix(store, coach):
    one, two = new_token(), new_token()
    empty = Situation(drafted(MINE, bans=()), EVERYBODY, group="top")
    tell(store, one, coach, situation(1))
    tell(store, two, coach, empty)  # nothing entered yet, so nothing is written
    assert key(empty.draft) in store.of(two)()
    tell(store, one, coach, situation(1, 2))
    assert set(store.of(one)()) == {key(situation(1).draft), key(situation(1, 2).draft)}
    assert store.of(two)() == {} and store.of(None)() == {}


def test_only_the_last_drafts_are_kept(store, coach, tmp_path):
    tokens = [new_token() for _ in range(MOST_DRAFTS + 3)]
    for number, token in enumerate(tokens):
        tell(store, token, coach, situation(1))
        store.keep()
        store.wait()
        os.utime(tmp_path / "shown" / f"{token}.json.gz", (number, number))
    tell(store, new_token(), coach, situation(1))
    store.keep()
    store.wait()
    left = {path.name[:16] for path in files(tmp_path)}
    assert len(left) == MOST_DRAFTS and tokens[-1] in left
    assert not left & set(tokens[:4])


def test_the_files_of_deleted_drafts_go(store, coach, tmp_path):
    one, two, now = new_token(), new_token(), new_token()
    for token in (one, two, now):
        tell(store, token, coach, situation(1))
    (tmp_path / "shown").mkdir(exist_ok=True)
    (tmp_path / "shown" / "note.txt").write_text("not ours")
    store.sweep([two, now])
    store.wait()
    assert {path.name[:16] for path in files(tmp_path)} == {two, now, "note.txt"}


def test_the_screen_never_waits_for_the_disk(store, coach, tmp_path, monkeypatch):
    """Not even for one that hangs. Making the text is not done on the screen's thread either."""
    held, threads = threading.Event(), []

    def slow(path, content):
        threads.append(threading.current_thread())
        held.wait(5)

    monkeypatch.setattr(module, "write_safely", slow)
    advice = [(asked, coach.advise(asked)) for asked in (situation(*range(1, n + 1))
                                                         for n in range(11))]
    token, begun = new_token(), time.perf_counter()
    for asked, one in advice * 20:
        store.first(token, asked, one, name)
        store.thought(one)
        store.keep()
    took = time.perf_counter() - begun
    held.set()
    assert took < 0.5  # 220 steps; a tap may take a hundredth of a second
    store.wait()
    assert threads and threading.main_thread() not in threads


@pytest.mark.parametrize("content", [
    b"", b"not packed", gzip.compress(b"{"), gzip.compress(b"[]"),
    gzip.compress(b'{"format": 9, "states": []}'),
    gzip.compress(json.dumps({"format": 1, "states": [{"first": "nobody"}]}).encode()),
    gzip.compress(json.dumps({"format": 1, "states": 3}).encode()),
    gzip.compress(b"x" * 100)[:-9] + b"\xff" * 9,
])
def test_a_damaged_file_costs_only_what_was_in_it(store, coach, tmp_path, content):
    token = new_token()
    (tmp_path / "shown").mkdir()
    (tmp_path / "shown" / f"{token}.json.gz").write_bytes(content)
    assert store.of(token)() == {}
    tell(store, token, coach, situation(1))
    store.keep()
    store.wait()
    assert len(Shown(tmp_path).of(token)()) == 1


def test_a_disk_that_cannot_be_written_disturbs_nobody(store, coach, tmp_path, caplog):
    (tmp_path / "shown").write_text("a file where the folder should be")
    token = new_token()
    tell(store, token, coach, situation(1))
    store.keep()
    store.wait()
    assert "was not kept" in caplog.text and str(tmp_path) not in caplog.text
    tell(store, token, coach, situation(1, 2))
    assert len(store.of(token)()) == 2  # still known while the app is open


def test_without_a_folder_it_stays_in_memory(coach):
    store, token = Shown(None), new_token()
    tell(store, token, coach, situation(1))
    store.keep()
    store.sweep([])
    assert len(store.of(token)()) == 1
    store.close()


def test_the_name_of_the_file_is_found_in_a_stored_draft_and_nothing_else_is():
    token = new_token()
    assert token_in(json.dumps({"actions": [], "shown": token})) == token
    assert token_in(json.dumps({"shown": token})[:-1]) == token  # a damaged record
    for record in ("{}", '{"shown": "../../user"}', '{"shown": 3}', "", '{"shown": null}'):
        assert token_in(record) is None
    with pytest.raises(ValueError):
        Shown(Path("x"))._path("../user")
