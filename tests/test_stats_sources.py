"""Reading the two sources of statistics, with invented answers and never the network."""

import copy
import json
import urllib.error

import pytest

from draftiqe7.ingest import rta
from draftiqe7.ingest.fetch import Fetcher, FetchError
from draftiqe7.models.hero import CatalogError
from draftiqe7.stats import LEAGUES, TOP, Scope, StatsBook, StatsStore
from stats_samples import TODAY, days_before

FILLERS = [f"c{n}" for n in range(1902, 1913)]  # they fill the ten picks of a match
HEROES = frozenset({"e7:c1901", "e7:c1005", *(f"e7:{code}" for code in FILLERS)})
STATE = {"code": "s2", "updated": "2026-05-20"}


def entry(code, **changes):
    return {"regDate": "2026-05-20 10:00:00.1", "seasonTierCode": "gold", "seasonCode": "s2",
            "with_heroes": ["c1902"], "hard_heroes": ["m0001", "c0001"], "equip": None,
            "hero_code": code, "pick_rate": 20.5, "win_rate": 51.0, "ban_rate": 10.0, **changes}


def body(content):
    return {"code": 0, "message": "SUCCESS", "value": {"result_body": content}}


@pytest.fixture
def web():
    def count(pick, played, win):
        """Eleven fillers share what is missing to 10 picks, 8 teams and 4 wins a match."""
        return {"pick": pick, "played": played, "win": win, "ban": pick - played, "preban": 20,
                "first": 10}

    return {
        rta.E7META_URL: STATE | {
            "season": "Sample Season", "players": 1100, "since": "2026-05-01",
            "until": "2026-05-19", "battles": 1000, "heroes": {
                "c1901": count(300, 250, 150), "c0001": count(100, 90, 40),
                "c0002": count(50, 50, 25), "m0001": count(5, 5, 0),
                **{code: count(868, 691, 344) for code in FILLERS}}},
        rta.E7META_TABLE: STATE | {"battles": 1000, "minGames": 30, "heroes": {
            "c1901": {"with": [["c0001", 40, 62.9, 6.5, 1], ["c0002", 90, 55, -1.4, 0],
                               ["m0001", 30, 1, 1, 0]], "versus": [["c1902", 60, 45, -15.2, 0]]}}},
        rta.E7META_BUILDS: STATE | {
            "setNames": {"set_a": "Sample Set"}, "artifactNames": {"ring": "Sample Ring"},
            "heroes": {"c1901": {
                "sets": {"n": 200, "combos": [{"sets": ["set_a"], "n": 90}]},
                "artifacts": {"n": 200, "top": [{"code": "ring", "n": 70}]}}}},
        rta.SEASONS_URL: body([
            {"startDate": "2026-05-01 00:00:00.0", "season_code": "s2", "name": "Sample Season",
             "is_now_season": 1},
            {"startDate": "2026-01-01 00:00:00.0", "season_code": "s1", "name": "Earlier",
             "is_now_season": 0}]),
        **{rta.league_url("s2", league): body([
            entry("c1901", seasonTierCode=league), entry("c1902", seasonTierCode=league),
            entry("c1005", seasonTierCode=league, pick_rate=0.0),
            *(entry(code, seasonTierCode=league, pick_rate=30) for code in FILLERS[1:])])
            for league in LEAGUES},
    }


@pytest.fixture
def fetch(web, tmp_path):
    asked = []

    def download(url):
        asked.append(url)
        answer = web[url]
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer).encode()

    result = Fetcher(tmp_path / "cache", download=download, sleep=lambda seconds: None)
    result.asked, result.answer = asked, download
    return result


@pytest.fixture
def store(tmp_path):
    return StatsStore(tmp_path)


def updater(store, **changes):
    return rta.StatsUpdate(store, HEROES, **{"pause": lambda seconds: None, **changes})


def refused(url, code=403):
    return urllib.error.HTTPError(url, code, "no", {}, None)


def test_counts_of_top_players(fetch):
    s = rta.e7meta_stats(fetch, HEROES)
    assert s.battles == 1000 and s.players.startswith(
        "1,100 players: leaderboard leaders and their frequent opponents")
    assert set(s.heroes) == HEROES  # a monster is not a hero
    assert s.heroes["e7:c1005"].picked == 150  # one hero under two codes
    assert s.partners["e7:c1901"]["e7:c1005"] == (90, 0.55, -0.014)
    assert s.enemies["e7:c1901"]["e7:c1902"].win == 0.45
    assert s.sets["e7:c1901"].choices == ((("set_a",), 90),)
    assert s.names["ring"] == "Sample Ring"


def test_files_of_different_days_are_not_mixed(fetch, web):
    web[rta.E7META_TABLE]["updated"] = "2026-05-19"
    with pytest.raises(CatalogError, match="different days"):
        rta.e7meta_stats(fetch, HEROES)


def test_many_unknown_heroes_mean_a_changed_format(fetch):
    with pytest.raises(CatalogError, match="unknown"):
        rta.e7meta_stats(fetch, frozenset({"e7:c1005"}))


def scaled(entries, factor, *keys):
    for hero in entries:
        for key in keys:
            hero[key] *= factor


@pytest.mark.parametrize("change", [
    lambda web: web[rta.E7META_URL].update(battles=2000),  # picks per team, not per match
    lambda web: scaled(web[rta.E7META_URL]["heroes"].values(), 2, "pick", "played", "win", "ban"),
    lambda web: web[rta.E7META_TABLE]["heroes"]["c1901"]["with"][1].__setitem__(2, 0.55),
    lambda web: web[rta.E7META_TABLE]["heroes"]["c1901"]["versus"][0].__setitem__(3, -0.152),
])
def test_e7meta_counting_differently_is_noticed(fetch, web, store, change):
    change(web)
    web[rta.E7META_TABLE]["battles"] = web[rta.E7META_URL]["battles"]
    outcome = updater(store, groups=[TOP]).check(fetch, TODAY)
    assert "count differently" in outcome.problems[TOP]


@pytest.mark.parametrize("factor, keys", [
    (0.01, ["pick_rate"]), (0.01, ["win_rate"]), (0.01, ["ban_rate"]), (0.2, ["pick_rate"]),
    (0.01, ["pick_rate", "win_rate", "ban_rate"]),
])
def test_smilegate_counting_differently_is_noticed(fetch, web, store, factor, keys):
    scaled(web[rta.league_url("s2", "gold")]["value"]["result_body"], factor, *keys)
    outcome = updater(store, groups=["gold", "legend"]).check(fetch, TODAY)
    assert "count differently" in outcome.problems["gold"]
    assert [s.group for s in outcome.snapshots] == ["legend"]


@pytest.mark.parametrize("break_it", [
    lambda web: web[rta.E7META_URL].pop("heroes"),
    lambda web: web[rta.E7META_URL].update(heroes=[]),
    lambda web: web[rta.E7META_URL].update(since="yesterday"),
    lambda web: web[rta.E7META_URL]["heroes"]["c1901"].update(win=9999),
    lambda web: web[rta.E7META_TABLE]["heroes"]["c1901"].update({"with": [["c0001"]]}),
    lambda web: web[rta.E7META_BUILDS]["heroes"]["c1901"].update(sets=None),
])
def test_a_changed_format_is_refused_whole(fetch, web, store, break_it):
    break_it(web)
    outcome = updater(store, groups=[TOP]).check(fetch, TODAY)
    assert outcome.snapshots == () and TOP in outcome.problems


def test_rates_of_a_league(fetch):
    season = rta.official_season(fetch)
    s = rta.league_stats(fetch, season, "gold", HEROES)
    assert (s.group, s.season, s.players, s.battles) == (
        "gold", "Sample Season", "Players in Gold league", None)
    assert s.heroes["e7:c1901"] == s.heroes["e7:c1902"] == (0.205, 0.51, 0.1)
    assert "e7:c1005" not in s.heroes  # its share rounds to nothing
    assert s.named["e7:c1901"].weak_against == ("e7:c1005",)


@pytest.mark.parametrize("change", [
    {"seasonTierCode": "legend"}, {"seasonCode": "s1"}, {"win_rate": 151}, {"pick_rate": None},
    {"with_heroes": None}, {"regDate": "today"}, {"hero_code": "../x"},
])
def test_a_wrong_answer_for_a_league_is_refused(fetch, web, change):
    web[rta.league_url("s2", "gold")] = body([entry("c1901", **change)])
    with pytest.raises(CatalogError):
        rta.league_stats(fetch, rta.official_season(fetch), "gold", HEROES)


def test_a_season_code_cannot_change_the_address(fetch, web):
    web[rta.SEASONS_URL]["value"]["result_body"][0]["season_code"] = "s2&grade_code=x"
    with pytest.raises(CatalogError):
        rta.official_season(fetch)


def test_an_update_brings_every_group_and_only_asks_for_public_lists(fetch, store):
    paused = []
    update = updater(store, pause=paused.append)
    outcome = update.check(fetch, TODAY)
    assert outcome.ok and outcome.version == "2026-05-20"
    assert not store.days()  # checking writes nothing
    update.install(outcome)
    assert StatsBook(store).groups() == (TOP, *LEAGUES)
    assert len(fetch.asked) == 13 and paused == [rta.PAUSE] * 9
    assert all("getPopularHero" in url or "getSeasonList" in url or "e7meta" in url
               for url in fetch.asked)
    again = update.check(fetch, TODAY)
    assert again.ok and not again.snapshots and len(again.unchanged) == 10
    assert "No newer figures" in again.text


def test_only_the_wanted_groups_are_asked_for(fetch, store):
    updater(store, groups=["gold"]).check(fetch, TODAY)
    assert fetch.asked == [rta.SEASONS_URL, rta.league_url("s2", "gold")]


def test_a_server_that_refuses_is_not_asked_again(fetch, store, web):
    web[rta.league_url("s2", "silver")] = refused("x")
    outcome = updater(store).check(fetch, TODAY)
    assert [s.group for s in outcome.snapshots] == [TOP, "bronze"]
    assert len(outcome.problems) == 8 and fetch.asked[-1] == rta.league_url("s2", "silver")
    assert "https" not in outcome.text and "refused" in outcome.text


def test_a_league_without_figures_does_not_stop_the_others(fetch, store, web):
    web[rta.league_url("s2", "legend")] = body([])
    web[rta.league_url("s2", "gold")] = body(None)
    outcome = updater(store).check(fetch, TODAY)
    assert set(outcome.problems) == {"legend", "gold"}
    assert "no figures for Legend yet" in outcome.problems["legend"]


def test_without_a_connection_the_last_figures_stay(fetch, store, web, tmp_path):
    update = updater(store)
    update.install(update.check(fetch, TODAY))

    def offline(url):
        raise urllib.error.URLError("no network")

    outcome = update.check(Fetcher(tmp_path / "other", download=offline, sleep=lambda s: None),
                           TODAY)
    assert not outcome.snapshots and len(outcome.problems) == 10
    assert "could not be reached" in outcome.text
    assert StatsBook(store).hero("e7:c1901", Scope("gold")).win.value == 0.51


@pytest.mark.parametrize("change, reason", [
    ({"heroes": {}}, "add up to 0.0"), ({"until": "2027-05-19"}, "future"),
    ({"battles": 990, "until": "2026-05-20"}, "fewer matches"),
])
def test_a_suspicious_update_keeps_the_earlier_figures(fetch, store, web, change, reason):
    update = updater(store, groups=[TOP])
    update.install(update.check(fetch, TODAY))
    web[rta.E7META_URL] |= change
    web[rta.E7META_TABLE]["battles"] = web[rta.E7META_URL]["battles"]
    outcome = update.check(fetch, TODAY)
    assert reason in outcome.problems[TOP]
    assert StatsBook(store).origin(Scope()).until.isoformat() == "2026-05-19"


def test_a_list_that_lost_most_heroes_is_refused(fetch, store, web):
    url = rta.league_url("s2", "gold")
    full = copy.deepcopy(web[url])
    update = updater(store, groups=["gold"])
    update.install(update.check(fetch, days_before(0)))
    few = [hero | {"regDate": "2026-05-21 10:00:00.0", "pick_rate": 60}
           for hero in full["value"]["result_body"][-4:]]
    web[url] = body(few)
    assert "only 4 heroes instead of 12" in update.check(fetch, TODAY).problems["gold"]


def test_hero_data_comes_first(fetch, store):
    outcome = rta.StatsUpdate(store, frozenset()).check(fetch, TODAY)
    assert not fetch.asked and "hero data is needed first" in outcome.text


def test_the_official_server_cannot_send_us_elsewhere():
    assert rta._NoRedirects().redirect_request(None, None, 302, "", {}, "https://x") is None


def test_a_pause_can_cancel(fetch, store):
    class Cancelled(Exception):
        pass

    def cancel(_seconds):
        raise Cancelled

    with pytest.raises(Cancelled):
        updater(store, pause=cancel).check(fetch, TODAY)
    assert not store.days()


def test_the_official_server_is_asked_by_post_without_any_disguise(monkeypatch):
    seen = []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def read(self, most):
            return b"x" * most if len(seen) > 1 else b"{}"

    class Opener:
        def open(self, request, timeout):
            seen.append(request)
            return Answer()

    monkeypatch.setattr(rta.urllib.request, "build_opener", lambda handler: Opener())
    assert rta.download(rta.SEASONS_URL) == b"{}"
    assert seen[0].get_method() == "POST"
    assert seen[0].get_header("User-agent") == "hero-data-importer/1"
    monkeypatch.setattr(rta._fetch, "MAX_BYTES", 10)
    with pytest.raises(FetchError, match="Too large"):
        rta.download(rta.SEASONS_URL)
    monkeypatch.setattr(rta._fetch, "_download", lambda url: b"get")
    assert rta.download(rta.E7META_URL) == b"get"
