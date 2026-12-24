"""The two-week trial: every row of the table in docs/release_plan.md, and the clock."""

import json
from datetime import timedelta

import pytest

from draftiqe7.updates import revision, trial
from draftiqe7.updates.trial import DAYS, PASSED, RUNNING, Trial
from test_updates import (  # noqa: F401 (fixtures)
    START,
    add_hero,
    app,
    clock,
    no_network,
    server,
    start,
    web,
)

EXACT = timedelta(0)


def on(day, **more):
    return START + timedelta(days=day, **more)


def begun():
    return Trial().begin(START, "code")


def after(days, current=None):
    current = current or begun()
    for day in days:
        current = current.checked(on(day), whole=True, ahead=EXACT)
    return current


def complete(current):
    return current.arrived(START, "New hero X").refused_broken(START).went_back(START)


# The rules alone


def test_fourteen_days_with_everything_in_them_pass():
    current = complete(after(range(DAYS - 1)))
    assert current.status == RUNNING
    assert after([DAYS - 1], current).status == PASSED


@pytest.mark.parametrize("missing", ["change", "broken", "back"])
def test_it_goes_on_until_nothing_is_missing(missing):
    current = begun()
    for name, step in (("change", lambda t: t.arrived(START, "New hero X")),
                       ("broken", lambda t: t.refused_broken(START)),
                       ("back", lambda t: t.went_back(START))):
        current = current if name == missing else step(current)
    current = after(range(40), current)
    assert len(current.days) == 40 and current.status == RUNNING
    assert complete(current).status == PASSED


def test_a_day_counts_once_however_often_the_app_checks():
    current = begun()
    for hours in (0, 6, 12):
        current = current.checked(on(0, hours=hours), whole=True, ahead=EXACT)
    assert current.days == ("2026-06-01",)


def test_days_without_the_app_neither_count_nor_reset():
    assert after([0, 1, 9]).days == ("2026-06-01", "2026-06-02", "2026-06-10")


def test_a_day_with_a_source_down_counts_once_the_app_has_recovered():
    current = after([0]).unreachable(on(1))
    assert len(current.days) == 1 and "recovered" in current.note
    current = current.checked(on(2), whole=False, ahead=EXACT)
    assert len(current.days) == 1 and len(current.waiting) == 2
    current = after([3], current)
    assert current.days == tuple(f"2026-06-0{n}" for n in (1, 2, 3, 4)) and not current.waiting


def test_a_return_to_day_0_begins_with_the_next_day_and_keeps_the_reason():
    current = complete(after(range(5))).again(on(5), "An update was started by hand")
    assert (current.days, current.change, current.broken, current.back) == ((), "", "", "")
    assert current.returns[-1] == (on(5).isoformat(), "An update was started by hand")
    assert after([5], current).days == ()  # not the day of the return itself
    assert after([5, 6], current).days == ("2026-06-07",)


def test_new_updating_code_begins_again_even_after_passing():
    done = after(range(DAYS), complete(begun()))
    assert done.status == PASSED and done.with_code(on(20), "code") == done
    current = done.with_code(on(20), "other")
    assert current.status == RUNNING and current.days == () and current.code == "other"
    assert Trial().with_code(on(20), "other") == Trial()


def test_nothing_counts_before_it_is_started():
    idle = after(range(3), Trial())
    assert idle == Trial() == idle.unreachable(START).again(START, "x").refused_broken(START)


# The clock


def test_a_clock_that_was_set_back_adds_no_days():
    current = after([0, 1, 2])
    back = current.checked(on(-30), whole=True, ahead=EXACT)
    assert back.days == current.days and "set back" in back.note
    assert after([1, 2], current).days == current.days  # nor a second time
    assert len(after([3], back).days) == 4


def test_a_wrong_clock_is_noticed_by_the_servers_time():
    current = begun()
    for day in range(1, 20):  # the PC says so, the servers do not
        current = current.checked(on(day), whole=True, ahead=timedelta(days=-day))
    assert current.days == () and "clock" in current.note
    assert current.seen == ""  # so the wrong time does not stand in the way later
    assert after([0], current).days == ("2026-06-01",)
    assert after([0]).checked(on(1), whole=True, ahead=timedelta(hours=1)).days[-1] == "2026-06-02"
    assert not begun().checked(START, whole=True, ahead=None).days


def test_days_waiting_from_a_wrong_clock_are_dropped():
    current = begun().unreachable(on(30))
    assert after([1], current).days == ("2026-06-02",)


# Its file


def test_it_survives_being_written_and_read():
    current = after([0, 1]).unreachable(on(2)).again(on(3), "x")
    assert Trial.from_dict(json.loads(json.dumps(current.to_dict()))) == current


@pytest.mark.parametrize("change", [
    {"days": ["2026-06-02", "2026-06-01"]}, {"days": ["2026-06-01"] * 2}, {"days": ["soon"]},
    {"status": "won"}, {"days": 14}, {"since": ""}, {"since": "2026-06-01T10:00:00"},
    {"returns": [["only one"]]}, {"more": 1}, {"seen": "yesterday"},
])
def test_a_damaged_record_is_refused(change):
    with pytest.raises(ValueError):
        Trial.from_dict(json.loads(json.dumps(after([0]).to_dict() | change)))


# In the app


@pytest.fixture
def trying(app, clock):  # noqa: F811
    app.updates.begin_trial()
    clock.forward(days=1)
    return app


def days(app):  # noqa: F811
    return len(app.updates.trial.days)


def test_a_whole_trial_in_the_app(trying, start, server, clock):  # noqa: F811
    app = trying  # noqa: F811
    for number in range(DAYS):
        if number == 3:
            server.down = {"https://"}
            app.by_itself()
            assert days(app) == 3 and app.status.problem
            server.down = set()
            clock.forward(minutes=15)
        if number == 5:
            add_hero(server)
        app.by_itself()
        assert days(app) == number + 1
        if number == 6:
            app.updates.try_broken()
            app.settle()
            for _ in range(2):
                app.updates.go_back()
                app.settle()
        if number == 8:  # another start, as after an update of the app
            app = start()  # noqa: F811
            app.updates.start()
            app.settle()
        assert app.updates.trial.status == (PASSED if number == DAYS - 1 else RUNNING)
        clock.forward(days=1)
    assert app.updates.trial.change == "New hero Newcomer arrived by itself on 2026-06-07"
    assert app.updates.trial.returns == ()


def test_the_trial_only_begins_where_it_means_something(start, app):  # noqa: F811
    from_source = start(packaged=False)
    from_source.updates.begin_trial()
    assert from_source.updates.trial.status == "off"
    assert "source folder" in from_source.updates.why_no_trial()
    app = start()  # noqa: F811
    app.updates.set_automatic(False)
    assert "switched off" in app.updates.why_no_trial()


@pytest.mark.parametrize("act, why", [
    (lambda app: app.check(), "by hand"),
    (lambda app: app.updates.import_pack(app.directory / "x.zip"), "data pack"),
    (lambda app: app.updates.report_wrong_value(), "wrong value"),
])
def test_what_is_done_by_hand_goes_back_to_day_0(trying, act, why):
    trying.by_itself()
    assert days(trying) == 1
    act(trying)
    trying.settle()
    assert days(trying) == 0 and why in trying.updates.trial.returns[-1][1]


def test_a_lost_value_goes_back_to_day_0(trying, server, clock):  # noqa: F811
    trying.by_itself()
    # One artifact of many: too little for the check that refuses a release.
    server.files["epic7_artifact.json"]["en"] += [
        {"code": f"ef{n}", "name": f"Ring {n}"} for n in range(100, 200)]
    clock.forward(days=1)
    trying.by_itself()
    assert days(trying) == 2
    server.files["epic7_artifact.json"]["en"].pop()
    clock.forward(days=1)
    trying.by_itself()
    assert days(trying) == 0 and "Ring 199" in trying.updates.trial.returns[-1][1]


def test_data_changed_from_outside_goes_back_to_day_0(trying, start):  # noqa: F811
    trying.by_itself()
    path = trying.directory / "hero_data" / "heroes.json"
    path.write_bytes(path.read_bytes() + b"\n")
    again = start()
    again.updates.start()
    assert days(again) == 0 and "outside" in again.updates.trial.returns[-1][1]


def test_an_update_of_the_app_alone_changes_nothing(trying, start, monkeypatch):  # noqa: F811
    trying.by_itself()
    monkeypatch.setattr("draftiqe7.__version__", "9.9")
    again = start()
    again.updates.start()
    assert days(again) == 1
    monkeypatch.setattr("draftiqe7.updates.service.REVISION", "another")
    again = start()
    again.updates.start()
    assert days(again) == 0 and "code" in again.updates.trial.returns[-1][1]


def test_a_refused_release_does_not_count_and_does_not_reset(trying, server):  # noqa: F811
    server.files["epic7_hero.json"] = {"en": server.files["epic7_hero.json"]["en"][:1]}
    trying.by_itself()
    assert days(trying) == 0 and trying.updates.trial.returns == ()
    assert trying.updates.trial.waiting == ()


def test_the_revision_of_the_updating_code_is_written_down():
    """If this fails: run `python -m draftiqe7.updates.revision` with src on the path, and
    know that a running trial begins again with the next build."""
    assert revision.REVISION == revision.computed()
    names = {path.name for path in revision.files()}
    assert {"service.py", "trial.py", "adapters.py", "hero.py", "data_pack.py"} <= names
    assert "rta.py" not in names and trial.DAYS == 14
