"""How heroes are usually built: reading, keeping and using it. All answers are invented."""

import copy
import json
from datetime import timedelta

import pytest

from coach_world import MINE, READY, THEIRS, ask, drafted, matches
from draftiqe7.coach.builds import Builds, Sign
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import EVIDENCE, Basis
from draftiqe7.ingest import builds as ingest
from draftiqe7.ingest import rta
from draftiqe7.ingest.builds import A_DAY, build_url, in_turn, read_build
from draftiqe7.ingest.fetch import Stopped
from draftiqe7.models.hero import CatalogError
from draftiqe7.roster import RosterEntry
from draftiqe7.stats.book import StatsBook
from draftiqe7.stats.builds import (
    STATS,
    BuildBook,
    BuildStore,
    HeroBuild,
    SetUse,
    Speeds,
    bare_heroes,
    check,
)
from draftiqe7.stats.store import StatsStore
from draftiqe7.ui.heroes_page import played_words
from draftiqe7.updates.builds import BuildsChannel
from draftiqe7.updates.channel import UNREACHABLE, Task, UpdateError
from stats_samples import TODAY, sid
from test_coach_fight import FINAL, PICKS, fight, world
from test_stats_sources import body, refused

BARE = 400  # invented heroes counted without gear
SLOW, FAST = (50, 300, 600, 50, 0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, 0, 0, 100, 200, 700)
MIDDLE = (0, 0, 0, 0, 0, 500, 500, 0, 0, 0)  # 190 to 222


def counts(speed=MIDDLE, bare=BARE, at=0):
    """Ten ranges of each stat; the bare heroes stand together in the lowest."""
    known = sum(speed)
    found = {stat: (bare, 0, 0, 0, 0, known, 0, 0, 0, 0) for stat in STATS}
    whole = list(speed)
    whole[at] += bare
    return found | {"speed": tuple(whole), "acc": (0, 9, 0, 0, 0, 0, 0, 0, 0, 0)}


def build(n, speed=MIDDLE, sets=(), day=TODAY, asked=TODAY, **changes):
    return HeroBuild(sid(n), asked, "s2", day, counts(speed, **changes), tuple(
        SetUse(tuple(f"set_{code}" for code in codes.split("+")), share, win)
        for codes, share, win in sets))


COUNTER = (("counter+immune", 0.5, 0.52), ("speed+immune", 0.3, 0.5), ("res", 0.01, None))


@pytest.fixture
def world_of(tmp_path):
    """Statistics with these builds in Gold."""
    def make(*builds, **changes):
        book = matches(tmp_path, **changes)
        BuildStore(StatsStore(tmp_path).folder).save("gold", {one.hero: one for one in builds})
        book.builds.reload()
        return book
    return make


# What the figures mean

def test_the_bare_heroes_are_taken_out():
    assert bare_heroes(counts()) == BARE
    assert build(1).speeds.counts == MIDDLE
    assert build(1, FAST, at=2).speeds.counts == FAST  # a bare hero with more Speed of its own
    assert build(1, SLOW).speeds.counts == (50, *SLOW[1:])  # who is just as slow stays


def test_bare_heroes_at_the_border_of_two_ranges_or_beside_strays_are_still_found():
    found = counts()
    found["att"] = (150, 250, 0, 0, 0, 1000, 0, 0, 0, 0)  # split in two
    found["max_hp"] = (900, 0, 0, 0, 0, 500, 0, 0, 0, 0)  # many geared ones are as low
    found["def"] = (3, BARE - 3, 0, 0, 0, 1000, 0, 0, 0, 0)  # a few strays
    assert bare_heroes(found) == BARE


def test_without_agreement_nothing_is_said_about_speed():
    found = counts()
    for n, stat in enumerate(("att", "def", "max_hp"), 1):
        found[stat] = (100 * n, 0, 0, 0, 0, 1400 - 100 * n, 0, 0, 0, 0)
    assert bare_heroes(found) is None
    assert HeroBuild(sid(1), TODAY, "s2", TODAY, found).speeds is None
    assert build(1, (0, 0, 0, 0, 0, 99, 0, 0, 0, 0)).speeds is None  # too few


def test_how_many_are_faster():
    middle = Speeds(MIDDLE)
    assert middle.above(206) == (0.5, 0.5) and middle.above(250) == (0, 0)
    assert middle.above(198) == (0.75, 0.75)
    assert Speeds(FAST).above(254) == (0, 0.7)  # above the last border nothing finer is known
    assert Speeds(FAST).above(300) == (0, 0.7)
    assert Speeds(SLOW).above(110) == (0.95, 1.0)


def test_the_usual_speed_in_words():
    assert Speeds(MIDDLE).text == "mostly 198 to 214"
    assert Speeds(FAST).text == "mostly 250 or more"
    assert Speeds((0,) * 9 + (100,)).text == "254 or more"
    assert Speeds((100,) + (0,) * 9).text == "mostly below 126"
    assert Speeds((50, 50) + (0,) * 8).text == "mostly below 134"


# Files

def test_builds_are_kept_and_a_damaged_file_gives_way_to_the_one_before(tmp_path):
    store = BuildStore(tmp_path)
    first = {sid(1): build(1, sets=COUNTER), sid(2): HeroBuild(sid(2), TODAY)}
    assert store.read("gold") == {}
    store.save("gold", first)
    assert store.read("gold") == first and store.asked_on(TODAY) == 2
    store.save("gold", {**first, sid(3): build(3)})
    (tmp_path / "builds-gold.json").write_text("{broken", encoding="utf-8")
    assert store.read("gold") == first
    assert (tmp_path / "builds-gold.damaged").exists()
    with pytest.raises(CatalogError):
        store.save("gold", {sid(1): build(1, sets=(("speed", 1.4, 0.5),))})
    assert store.read("gold") == first


def test_old_figures_and_those_of_another_league_do_not_count(tmp_path):
    store = BuildStore(tmp_path)
    store.save("gold", {sid(1): build(1)})
    assert BuildBook(store, lambda: TODAY).of(sid(1), "gold")
    assert BuildBook(store, lambda: TODAY).of(sid(1), "master") is None
    assert BuildBook(store, lambda: TODAY).of(sid(1), None) is None
    assert BuildBook(store, lambda: TODAY + timedelta(days=60)).of(sid(1), "gold") is None


# Reading an answer

def answer(code, **changes):
    found = counts(changes.pop("speed", MIDDLE), at=changes.pop("at", 0))
    return body({
        "regDate": "2026-05-20 10:00:00.1", "seasonTierCode": "gold", "heroCode": code,
        "seasonCode": "s2", "abillity": {s: ",".join(map(str, c)) for s, c in found.items()},
        "equip": [{"rank": 1, "equip_list": ["set_res"], "rate": 0.02, "win_rate": 0.0},
                  {"rank": 2, "equip_list": ["set_speed"], "rate": 60.0, "win_rate": 51.0}],
        **changes})


def read(raw, base=112.0, last=None):
    return read_build(raw, "e7:c1901", "s2", "gold", TODAY, base, last)


def test_an_answer_is_read():
    found = read(answer("c1901"))
    assert found.speeds.counts == MIDDLE and found.day == TODAY
    assert found.sets == (SetUse(("set_res",), 0.0002), SetUse(("set_speed",), 0.6, 0.51))
    assert not read(body(None)).counts  # nobody plays it there


@pytest.mark.parametrize("change", [
    {"heroCode": "c1902"}, {"seasonTierCode": "legend"}, {"regDate": "2027-01-01 00:00:00.0"},
    {"regDate": None}, {"abillity": {"att": "1,2"}}, {"abillity": []},
    {"equip": [{"equip_list": ["set_a"], "rate": 140, "win_rate": 5}]},
    {"equip": [{"equip_list": ["<b>"], "rate": 14, "win_rate": 5}]},
    {"at": 3},  # a bare hero far faster than its base Speed: the ranges were moved
])
def test_an_answer_that_cannot_be_right_is_refused(change):
    raw = answer("c1901", **change)
    if change == {"abillity": []}:
        raw["value"]["result_body"]["abillity"] = "text"
    with pytest.raises(CatalogError):
        read(raw)


def test_totals_that_differ_or_shrink_are_refused():
    raw = answer("c1901")
    raw["value"]["result_body"]["abillity"]["def"] = "1,0,0,0,0,0,0,0,0,0"
    with pytest.raises(CatalogError, match="add up"):
        read(raw)
    many = read(answer("c1901", speed=tuple(9 * n for n in MIDDLE)))
    with pytest.raises(CatalogError, match="fewer"):
        read(answer("c1901"), last=many)


def test_whom_to_ask_first():
    everybody = [f"e7:c{n}" for n in range(1000, 1200)]
    popular = list(reversed(everybody))[:150]
    asked = in_turn(popular, everybody, {}, TODAY)
    assert asked[:100] == popular[:100] and len(asked) == 200
    known = {hero: HeroBuild(hero, TODAY - timedelta(days=days)) for hero, days in (
        (popular[0], 8), (popular[1], 6), (everybody[0], 8), (everybody[1], 30))}
    asked = in_turn(popular, everybody, known, TODAY)
    assert asked[0] == popular[2] and asked[98] == popular[0]
    assert asked[-1] == everybody[1]
    assert popular[1] not in asked and everybody[0] not in asked
    assert in_turn([], ["sample:1"], {}, TODAY) == []  # no code, so no address


# The channel

class Quick(Task):
    def __init__(self, stop_at=None):
        super().__init__()
        self.slept, self.stop_at = [], stop_at

    def sleep(self, seconds):
        self.slept.append(seconds)
        if len(self.slept) == self.stop_at:
            self.stop()
        self.check()


HEROES = {f"e7:c{n}": 112.0 for n in range(1901, 1941)}


@pytest.fixture
def web(monkeypatch):
    found = {rta.SEASONS_URL: body([{"startDate": "2026-05-01 00:00:00.0", "season_code": "s2",
                                     "name": "Sample Season", "is_now_season": 1}])}
    found |= {build_url(hero[3:], "s2", "gold"): answer(hero[3:]) for hero in HEROES}

    def download(url):
        if isinstance(found[url], Exception):
            raise found[url]
        return json.dumps(found[url]).encode()

    monkeypatch.setattr(rta, "download", download)
    return found


def channel(tmp_path, today=TODAY, league="gold", heroes=HEROES):
    return BuildsChannel(tmp_path, lambda: heroes, StatsBook(StatsStore(tmp_path), lambda: today),
                         lambda: league, lambda: today)


def test_thirty_heroes_a_day_three_seconds_apart(web, tmp_path):
    one, task = channel(tmp_path), Quick()
    assert one.release() is None and not one.needs_consent()
    found = one.find(task, None)
    assert found.ready and task.slept == [rta.PAUSE] * A_DAY == [3] * 30
    assert one.release() is None
    one.activate()
    assert one.release().content == "Gold: 30 heroes"
    again = Quick()
    found = one.find(again, None)
    assert not found.ready and not again.slept
    later = Quick()
    assert channel(tmp_path, TODAY + timedelta(days=1)).find(later, None).ready
    assert len(later.slept) == 10  # the rest; the first thirty are not due yet


def test_without_league_or_heroes_nobody_is_asked(web, tmp_path):
    for nothing in (channel(tmp_path, league=None), channel(tmp_path, heroes={})):
        task = Quick()
        assert nothing.needs_consent() and not nothing.find(task, None).ready and not task.slept


def test_a_broken_answer_never_replaces_a_good_one(web, tmp_path):
    channel(tmp_path).find(Quick(), None)
    url, later = build_url("c1901", "s2", "gold"), TODAY + timedelta(days=29)
    web[url] = body({"abillity": {"speed": "?"}})
    found = channel(tmp_path, later).find(Quick(), None)
    assert found.ready
    channel(tmp_path, later + timedelta(days=1)).find(Quick(), None)
    kept = BuildStore(tmp_path / "statistics").read("gold")["e7:c1901"]
    assert kept.speeds.counts == MIDDLE and kept.day == TODAY and kept.asked > TODAY


def test_the_first_battles_of_a_season_do_not_replace_the_last_ones(web, tmp_path):
    channel(tmp_path).find(Quick(), None)
    few, season = tuple(n // 20 for n in MIDDLE), "s3"
    web[rta.SEASONS_URL]["value"]["result_body"][0]["season_code"] = season
    for hero in HEROES:
        web[build_url(hero[3:], season, "gold")] = answer(
            hero[3:], speed=few, seasonCode=season)
    channel(tmp_path, TODAY + timedelta(days=28)).find(Quick(), None)
    kept = BuildStore(tmp_path / "statistics").read("gold")
    assert kept["e7:c1901"].season == "s2" and kept["e7:c1901"].speeds
    assert kept["e7:c1935"].season == "s3"  # nothing was known, so little is better


def test_a_changed_format_or_a_refusal_ends_the_asking(web, tmp_path):
    for hero in list(HEROES)[4:]:
        web[build_url(hero[3:], "s2", "gold")] = body({"abillity": "new"})
    task = Quick()
    found = channel(tmp_path).find(task, None)
    assert found.ready and found.problems and len(task.slept) == 4 + ingest.MOST_BROKEN
    for hero in HEROES:
        web[build_url(hero[3:], "s2", "gold")] = refused("https://sample")
    with pytest.raises(UpdateError) as failure:
        channel(tmp_path, TODAY + timedelta(days=1)).find(Quick(), None)
    assert failure.value.kind == UNREACHABLE and "https" not in str(failure.value)
    assert len(BuildStore(tmp_path / "statistics").read("gold")) == 7


def test_cancelling_keeps_what_was_read(web, tmp_path):
    with pytest.raises(Stopped):
        channel(tmp_path).find(Quick(stop_at=6), None)
    assert len(BuildStore(tmp_path / "statistics").read("gold")) == 5


# What it says

def names(hero):
    return f"Hero {hero.partition(':')[2]}"


def usual(book, league="gold", **changes):
    return Builds(book, league, names, **changes)


def test_several_builds_stay_several_and_say_whose_they_are(world_of):
    builds = usual(world_of(build(1, SLOW, COUNTER)))
    assert builds.usual(sid(1)).text == (
        "Counter Set + Immunity Set 50% (strikes back), Speed Set + Immunity Set 30% (fast). "
        "Speed mostly 137 to 153.")
    assert "Gold, counted 1,000 times until 2026-05-20" in builds.usual(sid(1)).origin
    assert builds.likely(sid(1)).text.startswith("Both are common: Counter Set")
    assert usual(world_of(build(1)), "master").usual(sid(1)).text == ""
    assert builds.usual(sid(9)).text == "" == builds.likely(sid(9)).text
    assert usual(None).usual(sid(1)).text == ""


def test_a_list_of_single_heroes_is_no_usual_build(world_of):
    alone = (("res", 0.01, None), ("counter", 0.01, None))
    assert "Set" not in usual(world_of(build(1, sets=alone))).usual(sid(1)).text


def test_a_sign_of_a_guide_only_says_maybe(world_of):
    signs = {sid(1): (Sign("Speed Set", frozenset({sid(2)}), "fast behind it", "", TODAY),)}
    builds = usual(world_of(build(1, SLOW, COUNTER)), signs=signs)
    assert "Beside Hero 2 maybe the Speed Set: fast behind it, says a guide." in builds.likely(
        sid(1), [sid(2)]).text
    assert "maybe" not in builds.likely(sid(1), [sid(3)]).text


def test_who_is_usually_faster_or_can_be(world_of):
    builds = usual(world_of(build(1, FAST), build(2, MIDDLE), build(3, SLOW)))
    three = [sid(1), sid(2), sid(3)]
    assert builds.start(sid(8), 206, three)[0] == (
        "Hero 1 (10 of 10) and Hero 2 (5 of 10) are usually faster than your Hero 8.")
    assert builds.start(sid(8), 280, three)[0] == (
        "Hero 1 can be faster than your 280 Speed: 7 of 10 have 254 or more.")
    assert builds.start(sid(8), 230, [sid(2), sid(3)])[0] == (
        "Theirs are usually slower than your Hero 8.")
    text, why = builds.start(sid(8), 210, [sid(2)])
    assert text == "Hero 2 can be faster than your Hero 8 (4 of 10)."
    assert "until 2026-05-20" in why and "is not known" in why
    assert builds.start(sid(8), 280, [sid(2), sid(9)]) == ("", "")  # one is unknown


def test_the_same_hero_on_both_sides_and_beside_that_of_others(world_of):
    builds = usual(world_of(build(1, FAST), build(2, MIDDLE)))
    assert builds.start(sid(2), 198, [sid(2)])[0] == (
        "Their Hero 2 (8 of 10) is usually faster than yours.")
    assert builds.beside_others(sid(2), 198) == (
        "Yours has 198 Speed; that of others is faster in 8 of 10 cases.")
    assert builds.beside_others(sid(1), 300) == (
        "Yours has 300 Speed; 7 of 10 of others have 254 or more.")
    assert builds.beside_others(sid(2), None) == "" == builds.beside_others(sid(9), 200)


# In the draft

PUSHES = "Increases Combat Readiness of all allies by 30%."
QUICK = {"Speed": 130}
BIG = {"Health": 9000, "Defense": 900}


def test_the_start_names_who_is_usually_faster(world_of):
    book = world_of(build(6, FAST))
    speeds = {1: 200, 2: 240, 3: 190, 4: 180}
    draft = drafted(MINE, "gold", picks=PICKS, final=FINAL)
    roster = {sid(n): RosterEntry(sid(n), READY, speed=speeds.get(n)) for n in range(1, 41)}
    plan = ask(Coach(world(), None, book), draft, roster).fight
    assert plan.start == ("Of your four, Sample Hero 02 moves first. Sample Hero 06 (9 of 10) is "
                          "usually faster than your Sample Hero 02.")
    assert "Gold, counted 1,000 times" in plan.start_why
    assert fight(world(), stats=book, speeds=speeds).start == (  # without a league: as before
        "Of your four, Sample Hero 02 moves first.")


def judged(book, catalog, hero, speeds):
    """Their hero 6 is picked, and it is my turn."""
    draft = drafted(THEIRS, "gold", picks=(6,))
    roster = {sid(n): RosterEntry(sid(n), READY, speed=speeds.get(n)) for n in range(1, 41)}
    coach = Coach(catalog, None, book)
    from draftiqe7.coach.model import Situation
    return coach.about(Situation(draft, roster), sid(hero))[0]


def test_a_lost_race_is_a_named_reason_but_no_evidence(world_of):
    catalog = world({1: PUSHES, 6: PUSHES}, stats={1: QUICK, 6: QUICK, 2: BIG})
    book, slow = world_of(build(6, FAST), build(1, MIDDLE)), {1: 220}
    opener = judged(book, catalog, 1, slow)
    (against,) = [r for r in opener.risks if "usually faster" in r.text]
    assert against.points == -2 and against.basis not in EVIDENCE
    assert against.text == ("Sample Hero 06 is usually faster than your Sample Hero 01 (10 of "
                            "10), so skill 2, which gives all allies Combat Readiness, comes "
                            "second.")
    sturdy = judged(book, catalog, 2, slow)
    (good,) = [r for r in sturdy.reasons if "Need not go first" in r.text]
    assert good.points == 1 and good.basis is Basis.MET and not sturdy.supported
    for speeds in ({1: 300}, {}):  # nobody can tell, or nobody has said how fast it is
        assert not any("usually faster" in r.text for hero in (1, 2) for r in (
            lambda s: (*s.reasons, *s.risks))(judged(book, catalog, hero, speeds)))
    assert "Yours has 220 Speed" in opener.built and "Gold" in opener.built


def test_without_builds_the_advice_is_as_it_was(tmp_path):
    first = judged(matches(tmp_path), world({1: PUSHES, 6: PUSHES}, stats={1: QUICK, 6: QUICK}),
                   1, {1: 220})
    assert not first.built and not any("usually" in r.text.casefold() for r in first.risks)


def test_an_enemy_shows_how_it_is_usually_built(world_of):
    book = world_of(build(6, SLOW, COUNTER))
    advice = ask(Coach(world(), None, book), drafted(THEIRS, "gold", picks=(6,)))
    (threat,) = advice.threats
    assert any(line.startswith("Usual builds: Both are common: Counter Set") for line in
               threat.watch)


def test_the_details_of_a_hero_have_the_line(world_of):
    book = world_of(build(1, SLOW, COUNTER))
    words, origin = played_words(book, "gold", sid(1), 150)
    assert words[-1].startswith("Usually built: Counter Set + Immunity Set 50%")
    assert "Yours has 150 Speed; that of others is faster in" in words[-1]
    assert "Speed: Gold" in origin


def test_checks_refuse_what_cannot_be():
    good = build(1, sets=COUNTER)
    assert check(good) is good
    wrong = copy.copy(good.counts) | {"att": (1,) * 9}
    with pytest.raises(CatalogError):
        check(HeroBuild(sid(1), TODAY, "s2", TODAY, wrong))
    with pytest.raises(CatalogError):
        check(HeroBuild(sid(1), TODAY, "", TODAY, good.counts))
