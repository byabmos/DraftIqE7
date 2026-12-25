"""The Battle Rules of a Mock Battle, from both pick sides, with invented hero names."""

import json
from dataclasses import replace

import pytest

from draftiqe7.backup.checking import profile_of_setting
from draftiqe7.db.database import open_database
from draftiqe7.db.drafts import LOST, WON, DraftRepository
from draftiqe7.db.mock_battles import (
    Options,
    load_options,
    new_match,
    played,
    save_options,
    standing,
)
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.draft.choices import choices, next_target
from draftiqe7.draft.mock_battle import USUAL, BattleRules, Played, Room, Round, options
from draftiqe7.draft.report import describe
from draftiqe7.draft.rules import current_rules, load_rules
from draftiqe7.draft.state import Action, Draft, Kind, Severity, Side
from draftiqe7.draft.warfare import NONE_SHOWN, Match
from hero_datasets import load_sample_catalog

RANKED, KNOWN = current_rules(), load_rules()
MINE, THEIRS = Side.MINE, Side.THEIRS
STANDARD, ROUND_MODE, LUNATIC, DRAFT_MODE, CLASSES = (
    BattleRules.STANDARD, BattleRules.ROUND_MODE, BattleRules.LUNATIC_DRAFT,
    BattleRules.DRAFT_MODE, BattleRules.NO_DUPLICATE_CLASSES)
both_sides = pytest.mark.parametrize("first", list(Side))


def enter(draft, *steps):
    for kind, side, hero in steps:
        draft = draft.add(Action(kind, side, hero))
    return draft


def played_through(draft, mark):
    """Every step the rules ask for, each with a hero of its own, and none marked as wrong."""
    number = 0
    while target := next_target(draft):
        hero = f"{mark}-{number}"
        if target.kind is Kind.FINAL_BAN:
            other = target.side.other
            hero = next(h for h in draft.picks(other) if h not in draft.protected(other))
        action = Action(target.kind, target.side, hero)
        assert draft.check(action) == []
        draft, number = draft.add(action), number + 1
    return draft


def series(room, first, results):
    """A whole Mock Battle. Returns the draft of each round, and the round after the last."""
    now, drafts = Round("m", room), []
    for number, result in enumerate(results, 1):
        draft = Draft.for_round(now, RANKED)
        draft = replace(draft, first=first if number % 2 else first.other)
        drafts.append(played_through(draft, f"r{number}"))
        now = Round("m", room, (*now.before, played(drafts[-1], result)))
    return drafts, now


def marks(draft, kind, side, hero):
    return [(p.severity, p.rule, p.brief) for p in draft.check(Action(kind, side, hero))]


# What the publisher's help adds up to


@both_sides
def test_round_mode_ends_with_16_pre_banned_heroes(first):
    room = replace(USUAL[ROUND_MODE], best_of=7)
    drafts, end = series(room, first, [WON, LOST] * 3 + [WON])
    assert [len(d.pre_banned()) for d in drafts] == [4, 2, 2, 2, 2, 2, 2]
    assert [len(d.barred()) for d in drafts] == [0, 4, 6, 8, 10, 12, 14]
    assert len(drafts[-1].barred()) + len(drafts[-1].pre_banned()) == 16
    assert end.score == (4, 3) and end.over


@both_sides
def test_lunatic_draft_ends_with_38_banned_heroes(first):
    room = replace(USUAL[LUNATIC], best_of=7)
    drafts, end = series(room, first, [WON, LOST] * 3 + [LOST])
    last = drafts[-1]
    assert len(last.mock.lunatic_ban_list) == 10
    assert len(last.barred()) + len(last.pre_banned()) == 38
    assert end.score == (3, 4) and end.over


# Each of the Battle Rules


@both_sides
def test_standard_is_the_ranked_draft_and_a_mock_battle(first):
    draft = replace(Draft.for_round(Round("m", Room()), RANKED, "gold"), first=first)
    ranked = Draft(RANKED, first, "gold")
    assert draft.match is Match.MOCK and draft.rules.version == RANKED.version
    while target := next_target(ranked):
        assert next_target(draft) == target
        hero = (ranked.picks(target.side.other)[0] if target.kind is Kind.FINAL_BAN
                else f"h{len(ranked.actions)}")
        action = Action(target.kind, target.side, hero)
        ranked, draft = ranked.add(action), draft.add(action)
    assert draft.finished and draft.barred() == {}


@both_sides
@pytest.mark.parametrize("pre_bans", [0, 1, 2])
def test_round_mode_starts_as_the_room_says_and_adds_one(first, pre_bans):
    room = replace(USUAL[ROUND_MODE], pre_bans=pre_bans)
    drafts, _ = series(room, first, [WON, LOST])
    assert [len(d.chosen(Kind.PRE_BAN, side)) for d in drafts for side in Side] == [
        pre_bans, pre_bans, 1, 1]


@both_sides
def test_pre_bans_stay_and_picks_are_free_again_in_round_mode(first):
    drafts, now = series(USUAL[ROUND_MODE], first, [WON])
    draft = replace(Draft.for_round(now, RANKED), first=first)
    gone, used = drafts[0].chosen(Kind.PRE_BAN, THEIRS)[0], drafts[0].picks(THEIRS)[0]
    said = [(Severity.WARNING, "earlier_pre_bans", "Pre-banned in Round 1")]
    assert marks(draft, Kind.PRE_BAN, MINE, gone) == said
    assert marks(draft, Kind.PRE_BAN, MINE, used) == []
    draft = enter(draft, (Kind.PRE_BAN, MINE, "a"), (Kind.PRE_BAN, THEIRS, "b"))
    assert marks(draft, Kind.PICK, first, gone) == said
    assert draft.legal(Kind.PICK, first, [gone, used, "a", "new"]) == [used, "new"]


@both_sides
def test_the_ten_picked_heroes_are_gone_for_one_round_in_lunatic_draft(first):
    drafts, now = series(replace(USUAL[LUNATIC], best_of=5), first, [WON])
    ten = set(drafts[0].picks(MINE) + drafts[0].picks(THEIRS))
    second = replace(Draft.for_round(now, RANKED), first=first)
    assert set(second.mock.lunatic_ban_list) == ten and len(ten) == 10
    hero = sorted(ten)[0]
    for kind, side in ((Kind.PRE_BAN, MINE), (Kind.PRE_BAN, THEIRS), (Kind.PICK, first)):
        assert (Severity.WARNING, "lunatic_ban_list", "Lunatic Ban list of Round 2") in marks(
            second, kind, side, hero)
    _, third = series(replace(USUAL[LUNATIC], best_of=5), first, [WON, LOST])
    third = replace(Draft.for_round(third, RANKED), first=first)
    assert not ten & set(third.barred())  # free again, while the pre-bans stay
    assert set(drafts[0].pre_banned()) <= set(third.barred())


def test_a_hero_both_pre_banned_counts_once_later():
    before = Played(True, ("x", "x", "y"), ("p", "q"))
    assert Round("m", USUAL[ROUND_MODE], (before,)).earlier_pre_bans == {
        "x": "Pre-banned in Round 1", "y": "Pre-banned in Round 1"}


@both_sides
def test_a_team_has_five_different_classes(first):
    classes = {"k1": "Knight", "k2": "Knight", "m1": "Mage", "odd": None}
    draft = replace(Draft.for_round(Round("m", USUAL[CLASSES]), RANKED, classes=classes),
                    first=first)
    assert next_target(draft).kind is Kind.PICK  # no source names pre-bans here
    draft = enter(draft, (Kind.PICK, first, "k1"))
    second = first.other
    assert draft.legal(Kind.PICK, second, ["k2", "m1", "odd"]) == ["k2", "m1", "odd"]
    draft = enter(draft, (Kind.PICK, second, "m1"), (Kind.PICK, second, "odd"))
    assert marks(draft, Kind.PICK, first, "k2") == [
        (Severity.WARNING, "different_classes", "Class already picked")]


def test_draft_mode_asks_for_no_order_and_no_pre_bans():
    draft = Draft.for_round(Round("m", USUAL[DRAFT_MODE]), RANKED)
    steps = [(Kind.PICK, side, f"{side}{n}") for n in range(5) for side in Side]
    for one in (steps, sorted(steps, key=lambda step: step[1]), steps[::-1]):
        done = enter(draft, *one)
        assert done.problems() == [] and next_target(done).kind is Kind.FINAL_BAN
        assert done.protected(MINE) == ()
    both = enter(draft, (Kind.PICK, MINE, "same"), (Kind.PICK, THEIRS, "same"))
    assert both.problems() == []  # nobody says whether that can happen, so nothing is said


# Options


@pytest.mark.parametrize("battle_rules", list(BattleRules))
def test_each_option_changes_the_rules_it_names(battle_rules):
    offered = options(battle_rules)
    for option in offered:
        assert getattr(USUAL[battle_rules], option.field) in dict(option.values)
    assert {"ban_protection", "warfare"} <= {option.field for option in offered}
    for protected in (True, False):
        for warfare in (True, False):
            room = replace(USUAL[battle_rules], ban_protection=protected, warfare=warfare)
            draft = Draft.for_round(Round("m", room), RANKED, "bronze")
            for n in range(5):
                draft = replace(draft, actions=(*draft.actions, Action(
                    Kind.PICK, MINE, f"a{n}"), Action(Kind.PICK, THEIRS, f"b{n}")))
            assert draft.protected(THEIRS) == (("b2",) if protected else ())
            assert draft.may_have_warfare is warfare
            assert (draft.warfare == NONE_SHOWN) is not warfare


def test_what_no_source_settles_is_marked_and_never_refused():
    checks = {rules: {o.field for o in options(rules) if o.check} for rules in BattleRules}
    assert checks == {
        STANDARD: {"pre_bans", "ban_protection"}, ROUND_MODE: {"ban_protection"},
        LUNATIC: {"pre_bans", "added", "ban_protection"}, DRAFT_MODE: {"ban_protection"},
        CLASSES: {"pre_bans", "ban_protection"}}
    draft = Draft.for_round(Round("m", USUAL[ROUND_MODE]), RANKED, "gold")
    draft = enter(draft, *((Kind.PRE_BAN, MINE, f"p{n}") for n in range(3)))
    assert [p.rule for _, p in draft.problems()] == ["pre_bans_below_champion"]


def test_options_can_be_corrected_during_a_round():
    now = Round("m", USUAL[LUNATIC], (Played(False, ("a",), ("b",)),))
    draft = enter(Draft.for_round(now, RANKED), (Kind.PRE_BAN, MINE, "c"))
    fewer = replace(now, room=replace(now.room, added=1, warfare=True))
    changed = draft.under(fewer, RANKED)
    assert changed.actions == draft.actions and changed.turn().left == 1
    assert changed.warfare is None and changed.barred() == draft.barred()


@pytest.mark.parametrize("best_of, results, over, more", [
    (1, [], False, False), (1, [WON], True, False), (3, [WON], False, True),
    (3, [WON, LOST], False, False), (3, [WON, None, LOST, LOST], True, True),
    (7, [WON, WON, WON, LOST], False, True)])
def test_the_score_decides(best_of, results, over, more):
    before = tuple(Played(None if r is None else r == WON) for r in results)
    now = Round("m", replace(USUAL[LUNATIC], best_of=best_of), before)
    assert now.over is over
    if not over:
        assert now.another_may_follow is more and now.spends_picks is more


def test_the_loser_chooses_who_picks_first_in_round_mode():
    def asked(rules, won):
        return Round("m", USUAL[rules], (Played(won),)).i_choose_first
    assert [asked(ROUND_MODE, won) for won in (True, False, None)] == [False, True, None]
    assert asked(LUNATIC, False) is None  # no source says so
    assert Round("m", USUAL[ROUND_MODE]).i_choose_first is None


# In lists and reports


def test_a_hero_who_is_gone_comes_last_with_the_reason():
    from draftiqe7.catalog import HeroIndex
    catalog = load_sample_catalog()
    gone, *others = [hero.id for hero in catalog.heroes]
    now = Round("m", USUAL[LUNATIC], (Played(True, (), (gone,)),))
    draft = Draft.for_round(now, RANKED)
    found = choices(draft, next_target(draft), HeroIndex(catalog), "", {})
    assert found[-1].hero.id == gone and found[-1].remark == "Lunatic Ban list of Round 2"
    assert len(found) == len(others) + 1


def test_a_report_names_the_battle_rules_and_not_the_friend():
    room = replace(USUAL[ROUND_MODE], friend="Private Person")
    text = describe(Draft.for_round(Round("m", room), RANKED), str)
    assert "Mock Battle, Round Mode, Round 1" in text and "Private Person" not in text


# Stored


@pytest.fixture
def store(tmp_path):
    connection = open_database(tmp_path / "user.db")
    profile = ProfileRepository(connection).create("Me").id
    yield connection, DraftRepository(connection), profile
    connection.close()


def keep(repo, profile, draft, result):
    repo.keep(profile, json.dumps(draft.to_dict()), result)
    repo.end(profile)


@pytest.mark.parametrize("battle_rules", list(BattleRules))
def test_a_round_is_read_back_with_its_rules(battle_rules):
    room = replace(USUAL[battle_rules], friend="Sam", warfare=True)
    now = Round("m", room, (Played(True, ("a", "b"), ("c",)), Played(None)))
    draft = enter(Draft.for_round(now, RANKED), (Kind.PICK, MINE, "x"))
    again = Draft.read(json.dumps(draft.to_dict()), KNOWN)
    assert again == draft


def test_a_draft_of_a_version_without_battle_rules_reads_as_before():
    ranked = Draft(RANKED, MINE, "gold", (Action(Kind.PRE_BAN, MINE, "a"),))
    assert "mock" not in ranked.to_dict() and "match" not in ranked.to_dict()
    stored = replace(ranked, match=Match.MOCK).to_dict()
    assert Draft.from_dict(stored, KNOWN).mock is None
    draft = enter(Draft.for_round(Round("m", USUAL[LUNATIC]), RANKED), (Kind.PRE_BAN, MINE, "a"))
    assert draft.to_dict()["schema_version"] == 1  # so older versions open it


@pytest.mark.parametrize("damage", [
    None, [], {}, {"match": "", "room": {}, "before": []}, {"match": "m", "room": None, "before": []},
    {"match": "m", "room": {"battle_rules": "new"}, "before": []},
    {"match": "m", "room": {"battle_rules": "standard"}, "before": [{"won": 1}]},
    {"match": "m", "room": {"battle_rules": ["standard"]}, "before": 3}])
def test_a_damaged_round_costs_no_draft(damage):
    stored = enter(Draft.for_round(Round("m", USUAL[LUNATIC]), RANKED),
                   (Kind.PICK, MINE, "a")).to_dict() | {"mock": damage}
    draft = Draft.from_dict(stored, KNOWN)
    assert draft.mock is None and draft.match is Match.MOCK and draft.picks(MINE) == ("a",)


def test_damaged_options_of_a_room_are_the_usual_ones():
    raw = USUAL[LUNATIC].to_dict() | {"best_of": 4, "added": True, "ban_protection": 0,
                                      "friend": 7}
    assert Room.read(raw) == USUAL[LUNATIC]


def test_a_mock_battle_goes_on_after_a_restart(store):
    connection, repo, profile = store
    match, room = new_match(), replace(USUAL[LUNATIC], best_of=5)
    drafts, _ = series(room, MINE, [WON, LOST])
    for draft, result in zip(drafts, (WON, LOST), strict=True):
        keep(repo, profile, replace(draft, mock=replace(draft.mock, match=match)), result)
        keep(repo, profile, Draft(RANKED, MINE, "gold", (Action(Kind.PICK, MINE, "z"),)), WON)
    now = standing(match, room, repo.history(profile), KNOWN)
    assert now.next.number == 3 and now.next.score == (1, 1) and not now.undecided
    assert set(now.next.lunatic_ban_list) == set(drafts[1].picks(MINE) + drafts[1].picks(THEIRS))

    # The first draft is deleted: what it was is still known from the second.
    repo.delete(profile, min(stored.id for stored in repo.history(profile)))
    assert standing(match, room, repo.history(profile), KNOWN).next == now.next


def test_a_corrected_round_and_one_played_again_count(store):
    _, repo, profile = store
    room = USUAL[ROUND_MODE]
    first, _ = series(room, MINE, [None])
    keep(repo, profile, first[0], None)
    now = standing("m", room, repo.history(profile), KNOWN)
    assert now.undecided and now.next.score == (0, 0) and now.last.id == 1
    repo.describe(profile, 1, LOST, "")
    assert standing("m", room, repo.history(profile), KNOWN).next.score == (0, 1)
    again = enter(Draft.for_round(Round("m", room), RANKED), (Kind.PRE_BAN, MINE, "other"))
    keep(repo, profile, again, WON)
    now = standing("m", room, repo.history(profile), KNOWN)
    assert now.next.score == (1, 0) and list(now.next.earlier_pre_bans) == ["other"]


def test_options_are_kept_for_each_profile_and_damage_is_left_out(store):
    connection, _, profile = store
    settings = AppSettings(connection)
    assert load_options(settings, profile) == Options()
    kept = Options(USUAL[LUNATIC], {"Friday with the guys": USUAL[ROUND_MODE]},
                   ("m", USUAL[CLASSES]))
    save_options(settings, profile, kept)
    assert load_options(settings, profile) == kept
    assert load_options(settings, profile + 1) == Options()
    assert profile_of_setting(f"mock_battle:{profile}") == ("mock_battle:", profile)
    for text in ("", "[]", "{", '{"last": 3, "saved": [1], "open": {"match": 3}}'):
        assert Options.read(text) == Options()
