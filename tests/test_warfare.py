"""The Warfare Rules, with invented seasons, rules, notices and heroes. Never the network."""

import json
import os
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from hero_datasets import dataset, hero
from test_updates import (  # noqa: F401 (fixtures)
    App,
    clock,
    no_network,
    server,
    start,
    web,
)

from draftiqe7.coach.roles import RoleReader
from draftiqe7.coach.warfare import MOST, WarfareEffects
from draftiqe7.draft.report import describe
from draftiqe7.draft.rules import load_rules
from draftiqe7.draft.state import Action, Draft, Kind, Side
from draftiqe7.draft.warfare import (
    NONE_SHOWN,
    OTHER,
    Match,
    Report,
    Shown,
    WarfareRule,
    current,
    may_apply,
    meaning,
    rule_id,
)
from draftiqe7.draft.warfare import Kind as Means
from draftiqe7.ingest import warfare as notices
from draftiqe7.ingest.fetch import Fetcher
from draftiqe7.ingest.sources import STEAMNEWS
from draftiqe7.models.hero import parse_catalog
from draftiqe7.roster import Playstyle
from draftiqe7.updates.channel import REFUSED, UNREACHABLE, Task, UpdateError
from draftiqe7.updates.service import BY_APP, CHECK, _Job
from draftiqe7.updates.warfare import FILE, WarfareChannel

RULES = load_rules()
NEWEST = list(RULES.values())[-1]
POSTED = date(2031, 3, 5)  # of a patch on 3/6
TITLE = "3/6 (Thu) Version 1 Update Content"
SOUL = "At the start of battle, acquires 12 Soul."
WALL = "At the start of battle, grants a barrier (proportional to dreams) for 3 turns."
DODGE = "Decreases Evasion by 40%."
FIRM = "Increases Effect Resistance by 60%"
STRANGE = "Sample heroes sing twice."


def para(*lines):
    return "".join(f'[p align="justify"]{line}\u00a0[/p]' for line in lines)


def table(*rows):
    return "[table]" + "".join("[tr]" + "".join(f"[td]{para(cell)}[/td]" for cell in row) + "[/tr]"
                               for row in rows) + "[/table]"


def season_notice(*rules, season="Autumn 2031", heading=None):
    return (table(("Category", "Schedule"), ("Pre-Season Ending", "3/8 (Sat) 02:59 UTC"),
                  (f"{season} Season Beginning", "3/8 (Sat) 05:00 UTC"),
                  (f"{season} Season Ending", "TBD"))
            + para("[b]■ Sample Lobby[/b]", "- The lobby will change.",
                   f"[b]■ {heading or season} Season Warfare Rules[/b]",
                   *(f"- {words} \\[{name}]" for name, words in rules),
                   "[b]■ Sample Rewards[/b]", "- A reward. \\[Location]"))


def change_notice(*rules, about="The World Arena Warfare Rules will be changed."):
    return para("[b]■ World Arena[/b]\n" + about) + table(("Warfare Rules", "Effect"), *rules)


ENDING = para("[b]■ Warfare Rules[/b]", "- The new Warfare Rules are scheduled to be updated on "
              "4/17 (Thu), the first week of the Pre-Season.")
FOUR = (("Song", SOUL), ("Wall", WALL), ("Mist", DODGE), ("Stone", FIRM))


def read(content, title=TITLE, posted=POSTED, address=""):
    return notices.read(content, title, posted, address)


# Reading the notices


def test_a_season_notice_gives_its_rules_in_the_publishers_words():
    report = read(season_notice(*FOUR), address="https://steamcommunity.com/sample")
    assert report.rules == FOUR and not report.trouble and not report.part
    assert (report.season, report.day, report.begins) == (
        "Autumn 2031", date(2031, 3, 6), date(2031, 3, 8))
    assert report.address == "https://steamcommunity.com/sample"
    # An address of anywhere else would become a link on the screen.
    assert read(season_notice(*FOUR), address="https://example.invalid/x").address == notices.STORE


def test_the_schedule_names_the_season_if_the_heading_is_wrong():
    assert read(season_notice(*FOUR, heading="Winter 2030")).season == "Autumn 2031"


def test_a_table_gives_all_rules_or_only_the_one_named():
    whole = read(change_notice(*FOUR))
    assert whole.rules == FOUR and not whole.part and not whole.season
    one = read(change_notice(("Wall", STRANGE),
                             about="- The World Arena \\[Wall] Warfare Rules will be updated."))
    assert one.part and one.rules == (("Wall", STRANGE),)


def test_the_end_of_a_season_gives_the_day_of_the_next_list():
    report = read(ENDING)
    assert report.expected == date(2031, 4, 17) and not report.rules and not report.trouble


@pytest.mark.parametrize("content", [
    season_notice(),  # a heading without rules
    season_notice(*FOUR[:1]),  # one rule is no list
    season_notice(FOUR[0], FOUR[0]),
    season_notice(*FOUR) + change_notice(*FOUR[:3]),  # two lists that differ
    season_notice(*FOUR).replace(" \\[Mist]", ""),  # a line in another form
    season_notice(*FOUR).replace("- Decreases", "- [b]Mist:[/b] Decreases").replace(
        " \\[Mist]", ""),
    change_notice(*FOUR[:1]),  # one rule, and no line that says it is the only change
    para("■ World Arena\nThe World Arena Warfare Rules will be changed.") + table(
        ("Warfare Rules", "Effect", "League"), ("Song", SOUL, "All")),
    para("- The World Arena Warfare Rules have been updated. See the Developer Notes."),
])
def test_a_list_in_another_form_is_named_and_not_used(content):
    report = read(content)
    assert report.trouble and not report.rules
    known = Report("a", date(2031, 1, 1), date(2031, 1, 2), rules=FOUR)
    after = current([known, report], date(2031, 3, 9))
    assert not after.known and after.unknown == report.trouble


@pytest.mark.parametrize("content", [
    para("- The Warfare and Pursuit Equipment Sets will be added."),
    para("- An issue with the Warfare Rules in the lobby will be fixed."),
    table(("Guild 2031-1 Season Beginning", "3/8 (Sat) 05:00 UTC")),
    table(("Autumn 2031 Season Beginning", "TBD")),
])
def test_other_news_says_nothing_about_the_rules(content):
    assert read(content) is None


def test_a_post_of_its_own_counts_from_its_day():
    assert read(change_notice(*FOUR), title="World Arena news").day == POSTED


def test_what_was_read_can_be_kept():
    for content in (season_notice(*FOUR), change_notice(*FOUR), ENDING, season_notice()):
        report = read(content)
        assert notices.from_dict(json.loads(json.dumps(notices.to_dict(report)))) == report


# Which list holds


def listed(day, *rules, posted=None, **fields):
    return Report("a", posted or day - timedelta(days=1), day, rules=rules, **fields)


D = date(2031, 1, 2)


def test_a_new_list_holds_from_the_first_day_of_its_season():
    old, new = listed(D, *FOUR), read(season_notice(("Song", SOUL), ("Wall", STRANGE)))
    before = current([old, new], date(2031, 3, 7))
    assert {rule.name for rule in before.rules} == {"Song", "Wall", "Mist", "Stone"}
    after = current([old, new], date(2031, 3, 8), date(2031, 3, 8))
    assert [(rule.name, rule.since) for rule in after.rules] == [
        ("Song", D), ("Wall", date(2031, 3, 8))]  # the song has not changed since
    assert after.season == "Autumn 2031" and not after.doubt


def test_a_new_season_without_a_list_is_unknown_and_never_the_old_list():
    old = listed(D, *FOUR, season="Winter 2031")
    no_word = Report("b", date(2031, 3, 5), date(2031, 3, 6), "Autumn 2031", date(2031, 3, 8))
    assert current([old, no_word], date(2031, 3, 7)).known
    after = current([old, no_word], date(2031, 3, 8))
    assert not after.known and "Autumn 2031" in after.unknown


def test_an_announced_list_ends_the_old_one_unless_it_was_read():
    old, ending = listed(D, *FOUR), read(ENDING)
    assert current([old, ending], date(2031, 4, 16)).known
    after = current([old, ending], date(2031, 4, 17))
    assert not after.known and "2031-04-17" in after.unknown
    new = listed(date(2031, 4, 17), *FOUR[:2])
    assert len(current([old, ending, new], date(2031, 4, 17)).rules) == 2


def test_a_change_of_one_rule_leaves_the_others():
    changed = listed(date(2031, 2, 1), ("Wall", STRANGE), part=True)
    now = current([listed(D, *FOUR), changed], date(2031, 2, 1))
    assert {rule.name: rule.wording for rule in now.rules} == dict(FOUR) | {"Wall": STRANGE}
    # Of a list it does not know, or a rule that is not in it, the app cannot say the rest.
    assert not current([changed], date(2031, 2, 1)).known
    other = listed(date(2031, 2, 1), ("Drum", STRANGE), part=True)
    assert not current([listed(D, *FOUR), other], date(2031, 2, 1)).known


def test_a_list_that_may_be_out_of_date_says_so():
    reports = [listed(D, *FOUR)]
    assert not current(reports, D, D).doubt
    assert "last read on 2031-01-02" in current(reports, D + timedelta(days=20), D).doubt
    late = D + timedelta(days=140)
    assert "probably a new one" in current(reports, late, late).doubt
    assert current([], D).unknown and not current([], D).doubt


# What a rule means


def test_a_rule_is_known_by_its_words_and_not_by_its_name():
    assert meaning(SOUL).kind is Means.SOUL and meaning(SOUL).amount == 12
    assert meaning(WALL).kind is Means.BARRIER and meaning(WALL).turns == 3
    assert meaning(DODGE).amount == 40 and meaning(FIRM).amount == 60
    for other in (STRANGE, "Decreases Evasion by 40% for Knights.", "Increases Evasion by 40%",
                  "Increases Effect Resistance by 60% of all allies", ""):
        assert meaning(other) is None
    assert rule_id("Wall", WALL) != rule_id("Wall", FIRM)
    assert rule_id("Stone", FIRM) == rule_id("Stone", FIRM.upper() + ".")


def test_only_champion_and_above_are_asked():
    asked = {league for league in NEWEST.leagues if may_apply(league, NEWEST.leagues)}
    assert asked == set(NEWEST.leagues[:NEWEST.leagues.index("champion") + 1])
    assert not may_apply(None, NEWEST.leagues)
    assert Draft(NEWEST, Side.MINE, "champion").may_have_warfare
    assert not Draft(NEWEST, Side.MINE, NEWEST.leagues[-1]).may_have_warfare


def test_in_a_mock_battle_the_room_decides_whatever_the_league():
    for league in (None, *NEWEST.leagues):
        assert may_apply(league, NEWEST.leagues, Match.MOCK, switched_on=True)
        assert not may_apply(league, NEWEST.leagues, Match.MOCK, switched_on=False)
    # The setting of a room means nothing in ranked.
    assert may_apply("champion", NEWEST.leagues, Match.RANKED, switched_on=False)
    assert not may_apply(NEWEST.leagues[-1], NEWEST.leagues, switched_on=True)
    room = Draft(NEWEST, Side.MINE, NEWEST.leagues[-1], match=Match.MOCK)
    assert room.may_have_warfare
    assert not replace(room, warfare=NONE_SHOWN).may_have_warfare
    wall = WarfareRule("Wall", WALL).shown
    assert replace(room, warfare=wall).warfare_rule == wall


# The rule in a stored draft


def test_the_kind_of_match_is_stored_and_ranked_unless_it_says_otherwise():
    ranked = Draft(NEWEST, Side.MINE, "champion")
    assert ranked.match is Match.RANKED and "match" not in ranked.to_dict()
    mock = replace(ranked, match=Match.MOCK).add(Action(Kind.PRE_BAN, Side.MINE, "h1"))
    again = Draft.read(json.dumps(mock.to_dict()), RULES)
    assert again == mock and again.match is Match.MOCK and "Mock Battle" in describe(again, str)
    for damaged in (None, 3, [], "sample"):
        stored = mock.to_dict() | {"match": damaged}
        assert Draft.read(json.dumps(stored), RULES).match is Match.RANKED


def test_a_draft_keeps_its_rule_with_the_words_it_had():
    draft = Draft(NEWEST, Side.MINE, "champion", warfare=WarfareRule("Wall", WALL).shown)
    draft = draft.add(Action(Kind.PRE_BAN, Side.MINE, "h1")).undo().redo().swap_first()
    again = Draft.read(json.dumps(draft.to_dict()), RULES)
    assert again.warfare == draft.warfare and again.warfare.wording == WALL
    assert again.warfare_rule == again.warfare and WALL in describe(again, str)
    below = replace(draft, league=NEWEST.leagues[-1])
    assert below.warfare_rule is None and below.warfare is not None  # the answer is kept


@pytest.mark.parametrize("answer", [NONE_SHOWN, OTHER])
def test_no_rule_and_another_rule_are_answers_without_effect(answer):
    draft = Draft(NEWEST, Side.MINE, "champion", warfare=answer)
    again = Draft.read(json.dumps(draft.to_dict()), RULES)
    assert again.warfare == answer and again.warfare_rule is None


def test_old_drafts_load_unchanged_and_a_damaged_rule_costs_no_draft():
    old = Draft(NEWEST, Side.MINE, "champion").add(Action(Kind.PRE_BAN, Side.MINE, "h1"))
    stored = old.to_dict()
    assert "warfare" not in stored and stored["schema_version"] == 1
    assert Draft.read(json.dumps(stored), RULES) == old
    for damaged in (7, "Wall", {}, {"id": "a", "name": 3, "wording": ""}, {"id": "", "name": "a"}):
        assert Draft.read(json.dumps(stored | {"warfare": damaged}), RULES) == old
    assert Shown.read({"id": "a", "name": "n" * 999, "wording": "w" * 9999}).name == "n" * 40


# What it changes for a hero


def effects(rule, text, soulburn=None, passive=False):
    skills = [{"slot": 2, "name": "Sample Skill", "description": f"Sample song. {text}",
               "passive": passive,
               **({"soulburn": f"Sample song. {soulburn}"} if soulburn else {})}]
    catalog = parse_catalog(dataset(hero(1, skills=skills)), approved=frozenset())
    found = WarfareEffects(WarfareRule("Sample", rule).shown, catalog, RoleReader(catalog))
    assert found.points("sample:1") == max(-MOST, min(MOST, sum(
        change.points for change in found.of("sample:1"))))
    return found.of("sample:1")


def points(*given, **more):
    return [change.points for change in effects(*given, **more)]


@pytest.mark.parametrize(("text", "expected"), [
    ("Increases Evasion by 50%, and when evading, sings.", [-3]),
    ("Increases Speed by 5% and Evasion by 9% for each note.", [-2]),
    ("For every surviving ally, increases Evasion by 9%.", [-2]),
    ("Lowers the drum, decreasing Combat Readiness by 5%, before granting increased Evasion to "
     "the caster for 2 turns.", [-1]),
    ("Decreases the enemy’s Evasion by 50%.", []),
    ("Increases Hit Chance by 50%.", []),
])
def test_less_evasion_costs_those_who_live_on_it(text, expected):
    assert points(DODGE, text) == expected


def test_a_reason_names_the_figure_and_the_skill():
    change, = effects(DODGE, "Increases Evasion by 50%.")
    assert change.text == "Lives on Evasion, and this match lowers it by 40%"
    assert change.why == "Skill 2: Increases Evasion by 50%."


@pytest.mark.parametrize(("text", "expected"), [
    ("Deals more damage when the target is granted a barrier.", [2]),
    ("Inflicts barrier inversion on all enemies.", [2]),
    ("When the caster is granted a barrier, sings.", [1]),
    ("When the caster is granted Multilayer Barrier, sings.", []),
    ("Grants a barrier to all allies for 2 turns.", []),
])
def test_a_barrier_for_all_helps_those_who_use_one(text, expected):
    assert points(WALL, text) == expected


@pytest.mark.parametrize(("text", "burn", "expected"), [
    ("When Soul is 12 or higher, sings.", None, [2]),
    ("When Soul is 13 or higher, sings.", None, []),
    ("Inflicts 4 Soul Removal on the enemy.", None, [1]),
    ("Attacks the enemy by slashing their soul.", None, []),
    ("Sings.", "Grants an extra turn. (-10 souls)", [2]),
    ("Sings.", "Grants an extra turn. (-20 souls)", []),
    ("Sings.", "Grants an extra turn.", []),  # without its price it is unknown
    ("Sings.", "Increases damage dealt. (-10 souls)", []),
    ("Sings.", "Ignores Effect Resistenace. (-10 Souls)", [1]),  # misspelt like the real texts
    ("Decreases the amount of Soul acquired by the enemy by 100%.", None, []),
])
def test_early_soul_helps_those_who_have_a_use_for_it(text, burn, expected):
    assert points(SOUL, text, soulburn=burn) == expected


STUNS = "Attacks all enemies, stunning for 1 turn."


@pytest.mark.parametrize(("text", "burn", "expected"), [
    (STUNS, None, [-2]),
    (STUNS + " Ignores Effect Resistance.", None, [2]),
    (STUNS + " When the caster sings, ignores Effect Resistance.", None, [-1]),
    (STUNS, "Ignores Effect Reistance. (-20 souls)", [-1]),
    ("Attacks the enemy. When the caster sings, ignores Effect Resistance.", None, [1]),
    # What is ignored here is nothing done to an enemy.
    ("Dispels all buffs from the caster. Ignores Effect Resistance.", None, []),
    ("Increases Effect Resistance by 50%.", None, []),
])
def test_more_resistance_costs_those_who_stun_and_weaken(text, burn, expected):
    assert points(FIRM, text, soulburn=burn) == expected


def test_a_passive_that_ignores_resistance_says_nothing_about_the_hero():
    assert points(FIRM, "Dispels songs. Ignores Effect Resistance.", passive=True) == []


def test_an_unknown_rule_is_shown_and_counts_nothing():
    assert effects(STRANGE, "Increases Evasion by 50%.") == ()
    catalog = parse_catalog(dataset(hero(1)), approved=frozenset())
    reader = RoleReader(catalog)
    strange = WarfareEffects(WarfareRule("Sample", STRANGE).shown, catalog, reader)
    assert not strange.understood and not strange.styles() and "counts nothing" in strange.about
    none = WarfareEffects(None, catalog, reader)
    assert not none.understood and none.of("sample:1") == () and none.about == ""


def test_a_rule_helps_or_hinders_playstyles():
    catalog = parse_catalog(dataset(hero(1)), approved=frozenset())

    def styles(words):
        made = WarfareEffects(WarfareRule("Sample", words).shown, catalog, RoleReader(catalog))
        assert made.about.startswith("Derived")
        return {style: change.helps for style, change in made.styles().items()}

    assert styles(WALL) == {Playstyle.AGGRESSIVE_TEMPO: False, Playstyle.TANK_TURN_TWO: True}
    assert styles(SOUL) == {Playstyle.AGGRESSIVE_TEMPO: True}
    assert styles(FIRM) == {Playstyle.CONTROL: False}
    assert styles(DODGE) == {}


# The channel

NOW = datetime(2031, 3, 9, 12, 0, tzinfo=UTC)


def news(*posts, feed="steam_community_announcements"):
    return json.dumps({"appnews": {"newsitems": [
        {"title": title, "contents": content, "feedname": feed, "url":
         f"https://steamcommunity.com/{number}",
         "date": datetime(posted.year, posted.month, posted.day, tzinfo=UTC).timestamp()}
        for number, (title, posted, content) in enumerate(posts)]}}).encode()


@pytest.fixture
def world(tmp_path):
    class World:
        time = NOW

        def __init__(self):
            self.channel = WarfareChannel(tmp_path, lambda: self.time)

        def fetched(self, content, ago=timedelta(0)):
            """As if the hero channel had read it from Steam."""
            cache = Fetcher(tmp_path / "import_cache", download=lambda url: content)
            cache.get(STEAMNEWS["url"])
            stamp = (self.time - ago).timestamp()
            os.utime(cache.copy(STEAMNEWS["url"]), (stamp, stamp))

        def find(self):
            return self.channel.find(Task(), None)

    return World()


def test_the_channel_uses_what_the_hero_channel_has_fetched(world, tmp_path):
    assert world.channel.needs_consent() and world.channel.release() is None
    with pytest.raises(UpdateError) as missing:
        world.find()
    assert missing.value.kind == UNREACHABLE
    world.fetched(news((TITLE, POSTED, season_notice(*FOUR))))
    found = world.find()
    assert found.ready and set(found.changes.new) == {"Song", "Wall", "Mist", "Stone"}
    assert not world.channel.current().known  # not before it is activated
    world.channel.activate()
    assert world.channel.release().version == "Autumn 2031"
    assert "Song, Wall, Mist, Stone" in world.channel.release().content
    assert not world.find().ready
    # The next start needs no look at the notices.
    again = WarfareChannel(tmp_path, lambda: NOW).current()
    assert again == world.channel.current() and again.rules[0].wording == SOUL


def test_the_last_good_list_survives_failures_and_dropped_posts(world, tmp_path):
    world.fetched(news((TITLE, POSTED, season_notice(*FOUR))))
    world.find()
    world.channel.activate()
    good = world.channel.current()
    world.fetched(b"<html>down</html>")
    with pytest.raises(UpdateError) as failure:
        world.find()
    assert failure.value.kind == REFUSED and world.channel.current() == good
    world.fetched(news(), ago=timedelta(days=3))
    with pytest.raises(UpdateError) as failure:
        world.find()  # Steam no longer lists the post, and was not read for three days
    assert "2031-03-06" in str(failure.value) and world.channel.current() == good
    world.fetched(news(), ago=timedelta(days=15))
    assert "may have begun" in world.channel.current().doubt


def test_notices_of_others_are_not_read(world):
    world.fetched(news((TITLE, POSTED, season_notice(*FOUR)), feed="somebody"))
    assert not world.find().ready and not world.channel.current().known


def test_a_season_changes_while_the_app_is_open(world):
    world.time = NOW - timedelta(days=2)
    world.fetched(news(("1/2 (Thu) Update", date(2031, 1, 1), change_notice(*FOUR)),
                       (TITLE, POSTED, season_notice())))
    world.find()
    world.channel.activate()
    assert world.channel.current().known
    world.time = NOW
    assert not world.channel.current().known
    assert "names no rules" in world.channel.release().content


def test_a_damaged_file_is_set_aside_and_read_anew(world, tmp_path):
    world.fetched(news((TITLE, POSTED, season_notice(*FOUR))))
    world.find()
    world.channel.activate()
    file = tmp_path / "updates" / FILE
    for damaged in ('{"schema_version": 1, "reports": [{"rules": 3}]}', '{"schema_version": 9}',
                    "nonsense"):
        file.write_text(damaged, encoding="utf-8")
        world.channel = WarfareChannel(tmp_path, lambda: NOW)
        assert not world.channel.current().known
        assert (tmp_path / "updates" / "warfare.damaged.json").exists()
        assert world.find().ready
        world.channel.activate()
        assert world.channel.current().known


def test_it_is_looked_at_after_every_check_of_the_heroes(start, server):  # noqa: F811
    steam = "maxlength=0"  # the end of the address
    first = ("5/28 (Thu) Update", date(2026, 5, 27), change_notice(*FOUR))
    server.files[steam] = news(first)
    app = start()
    channel = WarfareChannel(app.directory, app.updates._now)
    app.updates.channels.append(channel)
    app.updates._use = lambda used: None
    app.updates.set_automatic(False)
    app.updates.check()
    app.settle()
    assert [rule.name for rule in channel.current().rules] == ["Song", "Wall", "Mist", "Stone"]
    assert sum(steam in url for url in server.asked) == 1  # no request more than for the heroes
    assert "warfare" in {entry.channel for entry in app.updates.journal.entries}
    # A hero check of the app itself brings the change of a rule with it, in the same go.
    server.files[steam] = news(first, ("6/1 (Mon) Update", date(2026, 6, 1), change_notice(
        ("Wall", STRANGE), about="The \\[Wall] Warfare Rules will be updated.")))
    app.updates._now.forward(days=2)
    for path in (app.directory / "import_cache").iterdir():  # so that Steam is asked again
        os.utime(path, (0, 0))
    app.updates._add(_Job(CHECK, app.heroes, BY_APP))
    app.settle()
    assert {rule.name: rule.wording for rule in channel.current().rules}["Wall"] == STRANGE

