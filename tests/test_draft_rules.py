import copy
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


@pytest.fixture
def raw():
    return json.loads(RULES_FILE.read_text(encoding="utf-8"))


def change(raw, name, **fields):
    raw["rulesets"][0]["rules"][name].update(fields)
    return raw


def test_shipped_rules_name_their_evidence():
    rules = current_rules()
    for rule in rules.rules.values():
        assert rule.sources
        assert all(source.url.startswith("https://") for source in rule.sources)


def test_only_rules_checked_by_the_owner_are_enforced():
    for rule in current_rules().rules.values():
        assert rule.enforced == (rule.confirmed is not None)


def test_five_picks_each_in_the_known_order():
    rules = current_rules()
    assert rules.team_size == 5
    assert rules.order == (
        "first", "second", "second", "first", "first",
        "second", "second", "first", "first", "second")


def test_pre_bans_depend_on_the_league(raw):
    change(raw, "pre_bans_below_champion", value=1)
    rules = parse_rules(raw)["2026-12-23"]
    assert [rules.pre_bans(x).value for x in ("legend", "champion", "challenger", "bronze")] == [
        2, 2, 1, 1]
    unknown = rules.pre_bans(None)
    assert unknown.value is None and unknown.trust is Trust.UNKNOWN


def test_without_a_league_the_less_certain_rule_counts():
    assert current_rules().pre_bans(None).trust is Trust.UNCERTAIN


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
    ("final_bans", {"sources": []}),
    ("final_bans", {"sources": [{"name": "x", "url": "https://x", "seen": "2026-13-01"}]}),
    ("final_bans", {"extra": 1}),
])
def test_damaged_rule_refuses_the_file(raw, name, fields):
    with pytest.raises(RulesError):
        parse_rules(change(raw, name, **fields))


def test_missing_unknown_or_repeated_rules_are_refused(raw):
    missing, extra, twice = (copy.deepcopy(raw) for _ in range(3))
    del missing["rulesets"][0]["rules"]["final_bans"]
    extra["rulesets"][0]["rules"]["new_rule"] = raw["rulesets"][0]["rules"]["final_bans"]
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
    change(raw, "final_bans", trust="verified", confirmed="2026-12-24")
    rule = parse_rules(raw)["2026-12-23"]["final_bans"]
    assert rule.enforced and rule.confirmed == date(2026, 12, 24)
