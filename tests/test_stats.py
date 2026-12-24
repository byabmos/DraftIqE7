"""Statistics: kept safely, looked up with their scope, and silent where nothing is known."""

import json
import time
from dataclasses import replace
from datetime import date

import pytest

from draftiqe7.models.hero import CatalogError
from draftiqe7.models.rta_stats import LEAGUES, HeroRates, HeroRecord, Meeting, StatsSnapshot, check
from draftiqe7.stats import (
    TOP,
    Age,
    Measure,
    RankChoice,
    Scope,
    StatsBook,
    StatsStore,
    load_rank,
    save_rank,
)
from draftiqe7.stats.book import interval
from draftiqe7.stats.store import FOLDER, SCHEMA_VERSION, from_bytes, to_bytes
from stats_samples import TODAY, counted, days_before, rates, sid


@pytest.fixture
def store(tmp_path):
    return StatsStore(tmp_path)


def book_of(store, *snapshots, today=TODAY):
    store.save(snapshots)
    return StatsBook(store, lambda: today)


# What a snapshot may hold


@pytest.mark.parametrize("record", [
    HeroRecord(10, 10, 11, 0, 0, 0), HeroRecord(10, 5, 1, 1, 0, 0),
    HeroRecord(10, 10, 1, 0, 0, 11), HeroRecord(10, 10, -1, 0, 0, 0),
    HeroRecord(1001, 1001, 1, 0, 0, 0), HeroRecord(0, 0, 0, 0, 1001, 0),
    HeroRecord(1.0, 1, 1, 0, 0, 0), HeroRecord(10**400, 10**400, 1, 0, 0, 0),
    HeroRates(0.1, 0.5, 0.1),
])
def test_impossible_counts_are_refused(record):
    with pytest.raises(CatalogError):
        check(replace(counted(), heroes={sid(1): record}))


@pytest.mark.parametrize("record", [
    HeroRates(1.2, 0.5, 0), HeroRates(0.1, float("nan"), 0), HeroRates(0.1, "0.5", 0),
    HeroRecord(1, 1, 1, 0, 0, 0),
])
def test_impossible_rates_are_refused(record):
    with pytest.raises(CatalogError):
        check(replace(rates(), heroes={sid(1): record}))


@pytest.mark.parametrize("change", [
    {"players": ""}, {"source": ""}, {"season": "a\nb"}, {"since": date(2026, 6, 1)},
    {"battles": 0}, {"heroes": {}}, {"heroes": {"../x": HeroRecord(1, 1, 1, 0, 0, 0)}},
    {"battles": 10**9 + 1}, {"battles": 10**400},
    {"group": "everyone"}, {"season_code": "../../x"}, {"partners": {sid(1): {sid(1): None}}},
    {"partners": {sid(1): {sid(2): Meeting(5000, 0.5, 0)}}},
    {"enemies": {sid(1): {sid(2): Meeting(50, 1.5, 0)}}},
])
def test_a_snapshot_without_scope_or_with_nonsense_is_refused(change):
    with pytest.raises(CatalogError):
        check(replace(counted(), **change))


def test_rates_without_matches_cannot_carry_counts():
    with pytest.raises(CatalogError):
        check(replace(rates(), partners=counted().partners))


# Files


@pytest.mark.parametrize("snapshot", [counted(), rates()])
def test_a_snapshot_comes_back_as_it_was_stored(store, snapshot):
    store.save([snapshot])
    assert StatsStore(store._folder.parent).newest(snapshot.group, "s2") == snapshot


def test_a_damaged_file_is_passed_over_and_named(store):
    store.save([counted(days_before(1), battles=900), counted()])
    path = store._folder / f"top-s2-{TODAY}.json"
    path.write_bytes(path.read_bytes()[:-40])
    book = StatsBook(store, lambda: TODAY)
    assert book.origin(Scope()).until == days_before(1)
    assert "damaged" in book.problems[path.name]


@pytest.mark.parametrize("content", [
    b"", b"[]", b"null", b'{"schema_version": 1}', b"\xff\xfe", b"[" * 100_000,
    b'{"schema_version": true}', b" " * (10 * 1024 * 1024 + 1),
])
def test_nonsense_is_refused_and_never_crashes(content):
    with pytest.raises(CatalogError):
        from_bytes(content)


def test_numbers_beyond_calculation_are_set_aside_once_and_for_all(store):
    store.save([counted(days_before(1), battles=900), counted()])
    path = store._folder / f"top-s2-{TODAY}.json"
    raw = json.loads(path.read_bytes())
    raw["battles"] = raw["heroes"][sid(1)][0] = raw["heroes"][sid(1)][1] = 10**400
    raw["heroes"][sid(1)][3] = 0
    path.write_text(json.dumps(raw))
    book = StatsBook(store, lambda: TODAY)
    assert book.hero(sid(1), Scope()).origin.battles == 900
    assert path.name in book.problems and not path.exists()
    again = StatsBook(StatsStore(store._folder.parent), lambda: TODAY)  # the next start
    assert again.hero(sid(1), Scope()) and not again.problems
    store.save([counted()])  # the next update
    book.reload()
    assert book.origin(Scope()).battles == 1000 and not book.problems
    assert not list(store._folder.glob("*.damaged"))


def test_a_file_from_a_newer_app_is_left_alone(store):
    store.save([counted()])
    path = store._folder / f"top-s2-{TODAY}.json"
    raw = json.loads(path.read_bytes())
    path.write_text(json.dumps(raw | {"schema_version": SCHEMA_VERSION + 1}))
    assert store.newest(TOP, "s2") is None
    assert "newer version" in store.problems[path.name]
    assert path.exists()


def test_a_file_under_a_wrong_name_is_refused(store):
    store.save([rates("gold")])
    path = store._folder / f"gold-s2-{TODAY}.json"
    path.rename(path.with_name(f"legend-s2-{TODAY}.json"))
    assert store.newest("legend", "s2") is None


def test_a_failed_write_keeps_what_was_there(store, monkeypatch):
    store.save([counted(days_before(1))])

    def full(*_):
        raise OSError(28, "No space left")

    monkeypatch.setattr("draftiqe7.stats.store.os.replace", full)
    with pytest.raises(CatalogError, match="No space left"):
        store.save([counted()])
    assert store.newest(TOP, "s2") == counted(days_before(1))
    assert not list(store._folder.glob("*.tmp"))


def test_impossible_statistics_are_never_written(store):
    with pytest.raises(CatalogError):
        store.save([replace(counted(), battles=1)])
    assert not store._folder.exists()


def test_the_history_stays_small(store):
    for day in range(40, -1, -1):
        store.save([counted(days_before(day), battles=2000 - day, since=days_before(50))])
    stored = store.history(TOP, "s2")
    # The first of each month stays whole, for a later test on the matches after it.
    whole = [snapshot.until for snapshot in stored if snapshot.partners]
    months = {(s.until.year, s.until.month): s.until for s in reversed(stored)}
    assert set(whole) == {*months.values(), stored[-1].until, stored[-2].until}
    assert 15 < len(stored) < 22  # two weeks daily, before that one a week
    assert stored[-1].until == TODAY and (TODAY - stored[0].until).days > 30


def test_other_files_in_the_folder_do_no_harm(store):
    store.save([counted()])
    for name in ("notes.txt", "top-s2-2026-99-99.json", "x-s2-2026-05-01.json"):
        (store._folder / name).write_text("x")
    assert store.days() == {(TOP, "s2"): [TODAY]}


# Looking up


def test_every_figure_carries_its_scope(store):
    book = book_of(store, counted())
    stats = book.hero(sid(1), Scope())
    assert stats.pick.value == 0.73 and stats.pick.sample == 1000
    assert stats.win.sample == stats.played == 657
    for figure in (stats.pick, stats.win, stats.ban, stats.preban, stats.first,
                   stats.sets[0].figure, stats.artifacts[0].figure):
        low, high = figure.interval
        assert low <= figure.value <= high
        assert (figure.date, figure.source, figure.players) == (
            TODAY, "e7meta", "20 sample players")
    assert stats.sets[0].names == ("Sample Set", "Other Set")
    assert stats.artifacts[0].names == ("Sample Ring",)


def test_too_few_matches_give_no_percentage(store):
    stats = book_of(store, counted()).hero(sid(8), Scope())
    assert stats.win is None and stats.ban is None
    assert stats.played == 36


def test_an_unknown_sample_claims_no_confidence(store):
    book = book_of(store, rates())
    stats = book.hero(sid(1), Scope("gold"))
    assert stats.win.value == 0.52
    assert stats.win.sample is None and stats.win.interval is None and stats.played is None
    assert stats.preban is None and stats.first is None
    assert stats.good_with == (sid(2),) and stats.weak_against == (sid(9),)


def test_top_players_never_stand_in_for_a_league(store):
    book = book_of(store, counted(), rates("gold"))
    for league in LEAGUES:
        found = book.hero(sid(1), Scope(league))
        assert (found is None) == (league != "gold")
        assert book.pair(sid(1), sid(2), Scope(league)) is None
        assert book.top_prebans(Scope(league)) is None
    assert book.hero(sid(1), Scope("gold")).origin.players == "Players in Gold league"
    assert book.groups() == (TOP, "gold")


def test_nothing_stored_means_nothing_known(store):
    book = StatsBook(store, lambda: TODAY)
    scope = Scope()
    assert book.hero(sid(1), scope) is None and book.origin(scope) is None
    assert book.heroes_covering(0.9, scope) is None and book.ranking(Measure.PICK, scope) is None
    assert book.partners(sid(1), scope) == () and book.changes(Measure.PICK, scope) is None
    assert book.trend(sid(1), Measure.PICK, scope).points == ()
    assert book.freshness(scope).age is Age.MISSING


def test_pairs_and_matchups_with_sample_and_interval(store):
    book = book_of(store, counted())
    pair = book.pair(sid(1), sid(2), Scope())
    assert (pair.win.value, pair.win.sample, pair.gap) == (0.6, 200, 0.12)
    assert pair.clear
    assert not book.pair(sid(1), sid(3), Scope()).clear
    assert book.matchup(sid(1), sid(2), Scope()).win.value == 0.4
    assert book.matchup(sid(2), sid(1), Scope()).win.value == 0.6
    assert book.matchup(sid(3), sid(1), Scope()) is None
    assert [p.other for p in book.partners(sid(1), Scope())] == [sid(2), sid(3)]


def test_rankings(store):
    book = book_of(store, counted(), rates())
    assert [s.hero for s in book.ranking(Measure.PICK, Scope())][:2] == [sid(1), sid(2)]
    assert book.top_prebans(Scope(), 1)[0].figure.value == 0.16
    assert sid(8) not in [s.hero for s in book.ranking(Measure.WIN, Scope())]
    assert book.hero(sid(9), Scope("gold")).rare


def test_unknown_samples_never_make_a_ranking_or_evidence(store):
    book = book_of(store, counted(), rates())
    assert book.ranking(Measure.PICK, Scope("gold"))
    for measure in (Measure.WIN, Measure.BAN):
        assert book.ranking(measure, Scope("gold")) is None
        assert book.changes(measure, Scope("gold")) is None
    assert book.hero(sid(1), Scope("gold")).win and not book.hero(sid(1), Scope("gold")).evidence
    assert book.hero(sid(1), Scope()).evidence
    assert not book.hero(sid(8), Scope()).evidence  # known, but too few


def test_the_average_of_a_group(store):
    book = book_of(store, counted(), rates())
    average = book.average(Scope("gold"))
    played = (0.3 * 0.9, 0.2 * 0.6, 0.0002)
    assert average.value == pytest.approx(
        (played[0] * 0.52 + played[1] * 0.48 + played[2]) / sum(played))
    assert average.sample is None and average.interval is None
    records = counted().heroes.values()
    assert book.average(Scope()).sample == sum(r.played for r in records)
    assert book.average(Scope()).value == sum(r.won for r in records) / sum(
        r.played for r in records)
    assert book.average(Scope("legend")) is None


def test_whether_chance_explains_a_change(store):
    book = book_of(store, counted(days_before(9), battles=850), counted(factor=1.17),
                   rates(until=days_before(9)), rates())
    by_hero = {c.hero: c for c in book.changes(Measure.PICK, Scope())}
    assert by_hero[sid(7)].before.sample == 850 and by_hero[sid(7)].clear is False
    assert {c.clear for c in book.changes(Measure.PICK, Scope("gold"))} == {None}
    big = book_of(store, counted(days_before(9), battles=20000, season_code="s3"),
                  counted(battles=21000, season_code="s3", factor=1.2))
    assert big.changes(Measure.PICK, Scope(TOP, "s3"))[0].clear


def test_the_heroes_behind_most_picks(store):
    book = book_of(store, counted())
    assert book.heroes_covering(0.2, Scope()) == (sid(1), sid(2))
    assert len(book.heroes_covering(1, Scope())) == 8
    with pytest.raises(ValueError):
        book.heroes_covering(0, Scope())


@pytest.mark.parametrize("today, age, usable", [
    (days_before(-2), Age.CURRENT, True), (days_before(-5), Age.OVERDUE, True),
    (days_before(-20), Age.OLD, False), (days_before(9), Age.FUTURE, False),
])
def test_old_and_overdue_figures_say_so(store, today, age, usable):
    fresh = book_of(store, counted(), today=today).freshness(Scope())
    assert fresh.age is age and fresh.usable == usable
    assert fresh.text


def test_figures_of_a_past_season_are_named_as_such(store):
    new = rates(until=TODAY, season_code="s3", season="Next Season", since=days_before(1))
    book = book_of(store, counted(days_before(2)), new)
    fresh = book.freshness(Scope())
    assert fresh.past_season and not fresh.usable and "Past season" in fresh.text
    assert not book.freshness(Scope("gold")).past_season


def test_seasons_newest_first_and_choosable(store):
    old = rates(until=days_before(60), since=days_before(150), season_code="s1", season="First")
    book = book_of(store, old, rates())
    assert [o.season_code for o in book.seasons("gold")] == ["s2", "s1"]
    assert book.origin(Scope("gold")).season_code == "s2"
    assert book.origin(Scope("gold", "s1")).season == "First"
    assert book.origin(Scope("gold", "s0")) is None


def test_trends_only_between_comparable_snapshots(store):
    book = book_of(
        store, counted(days_before(12), battles=800), counted(days_before(9), battles=850),
        counted(days_before(5), battles=5000),  # more matches than later: another count
        counted(days_before(3), since=days_before(20), battles=900),  # another first day
        counted(battles=1000, factor=1.1))
    trend = book.trend(sid(1), Measure.PICK, Scope())
    assert [p.day for p in trend.points] == [days_before(12), days_before(9), TODAY]
    assert not trend.gap_after(0) and trend.gap_after(1)
    change = book.changes(Measure.PICK, Scope())[0]
    assert change.before.date == days_before(9)
    assert change.points == pytest.approx(change.now.value - change.before.value)
    assert book.changes(Measure.PICK, Scope(), days=30) is None


def test_a_hero_missing_from_a_snapshot_is_a_gap(store):
    book = book_of(store, counted(days_before(3), battles=900, heroes=4), counted())
    trend = book.trend(sid(6), Measure.PICK, Scope())
    assert trend.points[0].figure is None and trend.gap_after(0)


def test_reload_shows_what_an_update_stored(store):
    book = book_of(store, counted(days_before(1), battles=900))
    assert book.origin(Scope()).battles == 900
    store.save([counted()])
    assert book.origin(Scope()).battles == 900
    book.reload()
    assert book.origin(Scope()).battles == 1000


def test_a_whole_draft_is_looked_up_in_milliseconds(store):
    many = 400
    heroes = {sid(n): HeroRecord(1000, 900, 450, 100, 50, 10) for n in range(1, many + 1)}
    meetings = {a: {b: Meeting(50, 0.5, 0.0) for b in heroes if a != b} for a in heroes}
    book = book_of(store, replace(counted(battles=9000), heroes=heroes, partners=meetings,
                                  enemies=meetings, sets={}, artifacts={}))
    book.origin(Scope())
    start = time.perf_counter()
    for hero in heroes:
        book.hero(hero, Scope())
        for other in range(1, 11):
            book.pair(hero, sid(other), Scope())
            book.matchup(hero, sid(other), Scope())
    assert time.perf_counter() - start < 0.5  # about 0.02 on a developer's PC


def test_the_interval():
    low, high = interval(50, 100)
    assert (round(low, 3), round(high, 3)) == (0.404, 0.596)
    assert interval(0, 5)[0] == 0 and interval(5, 5)[1] == 1


# Rank


def test_the_four_ranks_stay_apart():
    rank = RankChoice(found="gold")
    assert rank.current == rank.bracket == "gold" and rank.target is None
    rank = replace(rank, chosen="master", target="legend")
    assert (rank.found, rank.current, rank.bracket) == ("gold", "master", "master")
    assert replace(rank, comparison="legend").bracket == "legend"
    assert RankChoice().bracket is None
    with pytest.raises(ValueError):
        RankChoice(chosen="top")


class Settings(dict):
    def set(self, key, value):
        self[key] = value


def test_the_rank_is_kept_per_profile_and_damage_does_no_harm():
    settings = Settings()
    rank = RankChoice(chosen="gold", target="master")
    save_rank(settings, 1, rank)
    assert load_rank(settings, 1) == rank and load_rank(settings, 2) == RankChoice()
    for damaged in ("{", "[]", '{"chosen": "top"}', '{"chosen": 5}', '{"chosen": []}'):
        settings.set("rank:1", damaged)
        assert load_rank(settings, 1) == RankChoice()


def test_the_folder_is_in_the_user_data(store, tmp_path):
    store.save([rates()])
    assert [p.parent for p in tmp_path.rglob("*.json")] == [tmp_path / FOLDER]
    assert from_bytes(to_bytes(rates())) == rates()
    assert isinstance(rates(), StatsSnapshot)
