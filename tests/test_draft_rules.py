import copy
import hashlib
import json
from datetime import date

import pytest

from draftiqe7.draft.rules import (
    RULES_FILE,
    RulesError,
    Trust,
    current_rules,
    load_rules,
    parse_rules,
)


def shipped():
    return json.loads(RULES_FILE.read_text(encoding="utf-8"))


@pytest.fixture
def raw():
    """The file as it was before the owner confirmed any rule."""
    raw = shipped()
    del raw["rulesets"][2:]
    return raw


def change(raw, name, **fields):
    raw["rulesets"][-1]["rules"][name].update(fields)
    return raw


def newest(raw):
    return list(parse_rules(raw).values())[-1]


def test_shipped_rules_name_their_evidence():
    rules = current_rules()
    for rule in rules.rules.values():
        assert rule.sources
        assert all(source.url.startswith("https://") for source in rule.sources)


def test_only_rules_checked_by_the_owner_are_enforced():
    for rule in current_rules().rules.values():
        assert rule.enforced == (rule.confirmed is not None)


# What every version says. The evidence is in docs/draft_rules.md.
VALUES = {
    "pre_bans_champion_up": 2,
    "pre_bans_below_champion": 2,
    "pre_bans_may_match": True,
    "pre_banned_unavailable": True,
    "pick_order": [["first", 1], ["second", 2], ["first", 2], ["second", 2], ["first", 2],
                   ["second", 1]],
    "same_hero_both_sides": False,
    "final_bans": 1,
    "protected_picks": [3],
}


CHECK = {"by": "recording", "day": "2026-12-24", "shows": "It."}


def test_an_official_text_does_not_make_a_rule_verified():
    rules = load_rules()["2026-12-23.2"]
    assert {name: rule.value for name, rule in rules.rules.items()
            if rule.trust is Trust.OFFICIAL} == VALUES
    for name in VALUES:
        assert any(source.official for source in rules[name].sources), name
        assert not rules[name].enforced and not rules[name].checks, name


def test_only_what_the_owner_confirmed_is_verified_and_says_how():
    rules = current_rules()
    assert rules.version == "2026-12-24.3"
    assert {name: rule.value for name, rule in rules.rules.items() if rule.value is not None
            } == VALUES
    for name in VALUES:
        rule = rules[name]
        assert any(source.official for source in rule.sources), name
        assert rule.enforced and rule.confirmed == date(2026, 12, 24) and rule.checks, name
    # The recording shows four different pre-banned heroes, so this rests on the owner's word.
    assert [check.by for check in rules["pre_bans_may_match"].checks] == ["statement"]
    # Neither does it show a match in Champion or above.
    assert [check.by for check in rules["pre_bans_champion_up"].checks] == ["statement"]
    # What was confirmed only later was not enforced before.
    assert {name for name in VALUES if not load_rules()["2026-12-24"][name].enforced} == {
        "pre_bans_champion_up", "same_hero_both_sides"}
    assert {name for name in VALUES if not load_rules()["2026-12-24.2"][name].enforced} == {
        "pre_bans_champion_up"}


def test_heroes_banned_for_a_season_stay_unknown():
    """They exist, but no complete current list was found. No list is not an empty list."""
    rule = current_rules()["season_banned_heroes"]
    assert rule.value is None and rule.trust is Trust.UNKNOWN and not rule.enforced
    assert set(current_rules().rules) == {*VALUES, "season_banned_heroes"}


def test_released_rules_are_never_edited():
    """Saved drafts name the version they used. Corrections belong in a new version."""
    released = {
        "2026-12-23": "5492c69617af5a80627b60abc135b4b062fff8a14ed8e5d8871c383e5658b2d9",
        "2026-12-23.2": "d95f3cf0bdc7f8a961d6bc2e99027605d794e2c12f04d9920005267f0229eb2a",
        "2026-12-24": "69c4e1f005a0ef3124790f747c17e299bfa613135bf1e9c7beb10f3d20dd3f37",
        "2026-12-24.2": "84c1a79d18aba148ec8ba8002344be83ce52fc1de76018018f4691086e3327f0",
    }
    found = {entry["version"]: hashlib.sha256(
        json.dumps(entry, sort_keys=True).encode()).hexdigest() for entry in shipped()["rulesets"]}
    assert {version: found.get(version) for version in released} == released
    assert set(found) == {*released, current_rules().version}
    assert current_rules().version not in released


def test_new_versions_change_the_evidence_but_no_value():
    old, *newer = load_rules().values()
    assert [rules.version for rules in newer] == [
        "2026-12-23.2", "2026-12-24", "2026-12-24.2", "2026-12-24.3"]
    for new in newer:
        assert new.leagues == old.leagues
        assert {n: r.value for n, r in new.rules.items()} == {
            n: r.value for n, r in old.rules.items()}
    for confirmed in newer[1:]:  # confirming a rule changes no source
        for name, rule in confirmed.rules.items():
            assert rule.sources == newer[0][name].sources


def test_five_picks_each_in_the_known_order():
    rules = current_rules()
    assert rules.team_size == 5
    assert rules.order == (
        "first", "second", "second", "first", "first",
        "second", "second", "first", "first", "second")


def test_pre_bans_depend_on_the_league(raw):
    change(raw, "pre_bans_below_champion", value=1)
    rules = newest(raw)
    assert [rules.pre_bans(x).value for x in ("legend", "champion", "challenger", "bronze")] == [
        2, 2, 1, 1]
    unknown = rules.pre_bans(None)
    assert unknown.value is None and unknown.trust is Trust.UNKNOWN


def test_every_league_has_two_pre_bans():
    """No league differs, and without a league set it is just as certain."""
    rules = current_rules()
    for league in (None, *rules.leagues):
        rule = rules.pre_bans(league)
        assert rule.value == 2 and rule.enforced, league


@pytest.mark.parametrize(("high", "low", "expected"), [
    ("official", "uncertain", Trust.UNCERTAIN),
    ("community", "official", Trust.COMMUNITY),
])
def test_without_a_league_the_less_certain_rule_counts(raw, high, low, expected):
    assert load_rules()["2026-12-23"].pre_bans(None).trust is Trust.UNCERTAIN
    change(raw, "pre_bans_champion_up", trust=high)
    change(raw, "pre_bans_below_champion", trust=low)
    assert newest(raw).pre_bans(None).trust is expected


def test_unknown_league_is_refused():
    with pytest.raises(RulesError, match="league"):
        current_rules().pre_bans("wood")


@pytest.mark.parametrize(("name", "fields"), [
    ("pick_order", {"value": [["second", 1], ["first", 1]]}),
    ("pick_order", {"value": [["first", 1], ["second", 2]]}),
    ("pick_order", {"value": [["first", True], ["second", True]]}),
    ("pick_order", {"value": None, "trust": "unknown"}),
    ("final_bans", {"value": "1"}),
    ("final_bans", {"value": -1}),
    ("protected_picks", {"value": [6]}),
    ("same_hero_both_sides", {"value": 0}),
    ("final_bans", {"value": None}),
    ("final_bans", {"trust": "unknown"}),
    ("final_bans", {"trust": "certain"}),
    ("final_bans", {"trust": "verified"}),  # nobody checked it
    ("final_bans", {"confirmed": "2026-12-23"}),  # checked, yet not verified
    ("final_bans", {"trust": "verified", "confirmed": "soon"}),
    ("final_bans", {"trust": "official", "confirmed": "2026-12-23"}),  # checked is verified
    ("final_bans", {"trust": "verified", "confirmed": "2026-12-24"}),  # does not say how
    ("final_bans", {"trust": "verified", "checks": [CHECK]}),  # does not say when
    ("final_bans", {"checks": [CHECK]}),  # checked, yet not verified
    ("final_bans", {"trust": "verified", "confirmed": "2026-12-24",
                    "checks": [{**CHECK, "by": "guide"}]}),  # only the owner can confirm
    ("final_bans", {"trust": "verified", "confirmed": "2026-12-24",
                    "checks": [{**CHECK, "shows": ""}]}),
    ("final_bans", {"trust": "verified", "confirmed": "2026-12-24", "checks": "yes"}),
    ("final_bans", {"trust": "official", "sources": [
        {"name": "x", "url": "https://x", "seen": "2026-12-23"}]}),  # nothing official in it
    ("final_bans", {"trust": "official", "sources": [
        {"name": "x", "url": "https://x", "seen": "2026-12-23", "official": False}]}),
    ("final_bans", {"sources": [
        {"name": "x", "url": "https://x", "seen": "2026-12-23", "official": "yes"}]}),
    ("final_bans", {"sources": [{"name": "x", "url": "https://x", "seen": "2026-12-23",
                                 "official": True, "published": "autumn"}]}),
    ("final_bans", {"sources": []}),
    ("final_bans", {"sources": [{"name": "x", "url": "https://x", "seen": "2026-13-01"}]}),
    ("final_bans", {"extra": 1}),
])
def test_damaged_rule_refuses_the_file(raw, name, fields):
    with pytest.raises(RulesError):
        parse_rules(change(raw, name, **fields))


def test_missing_unknown_or_repeated_rules_are_refused(raw):
    missing, extra, twice = (copy.deepcopy(raw) for _ in range(3))
    del missing["rulesets"][-1]["rules"]["final_bans"]
    extra["rulesets"][-1]["rules"]["new_rule"] = raw["rulesets"][-1]["rules"]["final_bans"]
    twice["rulesets"].append(twice["rulesets"][0])
    for broken in (missing, extra, twice, {**raw, "schema_version": 2}, {}, [], None):
        with pytest.raises(RulesError):
            parse_rules(broken)


def test_unreadable_file_is_refused(tmp_path):
    path = tmp_path / "rules.json"
    with pytest.raises(RulesError):
        load_rules(path)
    path.write_text("{", encoding="utf-8")
    with pytest.raises(RulesError):
        load_rules(path)


def test_checked_rule_is_enforced(raw):
    change(raw, "final_bans", trust="verified", confirmed="2026-12-24", checks=[CHECK])
    rule = newest(raw)["final_bans"]
    assert rule.enforced and rule.confirmed == date(2026, 12, 24)
    assert rule.checks[0].shows == "It."
