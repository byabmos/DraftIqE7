"""Every rule from both pick sides, with invented hero names."""

import json
import random
from dataclasses import replace
from datetime import date

import pytest

from draftiqe7.draft.rules import RulesError, Trust, load_rules
from draftiqe7.draft.state import (
    Action,
    Draft,
    DraftError,
    IllegalAction,
    Kind,
    Severity,
    Side,
)

RULES = load_rules()["2026-12-23.2"]  # official, but none confirmed: see also verified()
MINE, THEIRS = Side.MINE, Side.THEIRS
POOL = [f"h{n}" for n in range(30)]
both_sides = pytest.mark.parametrize("first", list(Side))


def with_rule(rules, name, **fields):
    return replace(rules, rules={**rules.rules, name: replace(rules[name], **fields)})


def verified(rules=RULES, *names):
    """The same rules as if the owner had checked them."""
    for name in names or [n for n, rule in rules.rules.items() if rule.value is not None]:
        rules = with_rule(rules, name, trust=Trust.VERIFIED, confirmed=date(2026, 12, 24))
    return rules


def pre_banned(draft):
    for side in Side:
        for n in range(2):
            draft = draft.add(Action(Kind.PRE_BAN, side, f"pre-{side}-{n}"))
    return draft


def picked(draft):
    draft = pre_banned(draft)
    while (turn := draft.turn()).kind is Kind.PICK:
        number = len(draft.picks(turn.side)) + 1
        draft = draft.add(Action(Kind.PICK, turn.side, f"{turn.side}-{number}"))
    return draft


def severities(draft, kind, side, hero):
    return {(p.severity, p.rule) for p in draft.check(Action(kind, side, hero))}


@both_sides
def test_whole_draft(first):
    second = first.other
    draft = Draft(RULES, first)
    assert (draft.turn().kind, draft.turn().side, draft.turn().left) == (Kind.PRE_BAN, None, 4)
    draft = pre_banned(draft)
    seen = []
    while (turn := draft.turn()).kind is Kind.PICK:
        seen.append((turn.side, turn.left))
        draft = draft.add(Action(Kind.PICK, turn.side, f"{turn.side}-{len(seen)}"))
    assert seen == [
        (first, 1), (second, 2), (second, 1), (first, 2), (first, 1),
        (second, 2), (second, 1), (first, 2), (first, 1), (second, 1)]
    assert (draft.turn().kind, draft.turn().side, draft.turn().left) == (Kind.FINAL_BAN, None, 2)
    draft = draft.add(Action(Kind.FINAL_BAN, first, draft.picks(second)[0]))
    assert draft.turn().side is second
    draft = draft.add(Action(Kind.FINAL_BAN, second, draft.picks(first)[4]))
    assert draft.finished and not draft.problems()
    assert draft.lineup(first) == draft.picks(first)[:4]
    assert draft.lineup(second) == draft.picks(second)[1:]


@both_sides
@pytest.mark.parametrize("league", [None, *RULES.leagues])
def test_following_the_rules_always_ends_in_a_clean_draft(first, league):
    chance = random.Random(f"{first}{league}")
    for _ in range(20):
        draft = Draft(verified(), first, league)
        steps = 0
        while turn := draft.turn():
            options = [
                Action(turn.kind, side, hero)
                for side in ([turn.side] if turn.side else Side)
                for hero in draft.legal(turn.kind, side, POOL)]
            draft = draft.add(chance.choice(options))
            steps += 1
        assert steps == 4 + 10 + 2
        assert not draft.problems()
        assert not draft.pre_banned() & {*draft.picks(MINE), *draft.picks(THEIRS)}
        assert not {*draft.picks(MINE)} & {*draft.picks(THEIRS)}
        for side in Side:
            assert len(draft.lineup(side)) == 4
            assert draft.protected(side)[0] in draft.lineup(side)


@both_sides
def test_protected_third_pick(first):
    for rules, expected in ((RULES, Severity.WARNING), (verified(), Severity.BLOCKED)):
        draft = picked(Draft(rules, first))
        for side in Side:
            third = draft.picks(side.other)[2]
            assert draft.protected(side.other) == (third,)
            assert severities(draft, Kind.FINAL_BAN, side, third) == {
                (expected, "protected_picks")}
            assert third not in draft.legal(Kind.FINAL_BAN, side, draft.picks(side.other))
            assert len(draft.legal(Kind.FINAL_BAN, side, draft.picks(side.other))) == 4


@both_sides
def test_broken_rule_warns_until_checked_then_blocks(first):
    for rules, expected in ((RULES, Severity.WARNING), (verified(), Severity.BLOCKED)):
        start = pre_banned(Draft(rules, first, "gold"))
        one = start.add(Action(Kind.PICK, first, "a"))
        cases = [
            (start, Kind.PRE_BAN, first, "x", "pre_bans_below_champion"),
            (start, Kind.PICK, first.other, "x", "pick_order"),
            (start, Kind.PICK, first, "pre-mine-0", "pre_banned_unavailable"),
            (one, Kind.PICK, first.other, "a", "same_hero_both_sides"),
        ]
        full = picked(Draft(rules, first, "gold"))
        full = full.add(Action(Kind.FINAL_BAN, first, full.picks(first.other)[0]))
        cases.append((full, Kind.FINAL_BAN, first, full.picks(first.other)[1], "final_bans"))
        for draft, kind, side, hero, name in cases:
            assert (expected, name) in severities(draft, kind, side, hero), name
            assert hero not in draft.legal(kind, side, [hero]), name
            if expected is Severity.BLOCKED:
                with pytest.raises(IllegalAction):
                    draft.add(Action(kind, side, hero))
            else:
                assert name in {p.rule for _, p in draft.add(Action(kind, side, hero)).problems()}


@both_sides
def test_official_rule_warns_and_says_it_was_not_checked(first):
    start = pre_banned(Draft(RULES, first))
    for rules, words in (
        (RULES, "official but not checked in the game"),
        (load_rules()["2026-12-23"], "not confirmed yet"),
    ):
        (problem,) = replace(start, rules=rules).check(Action(Kind.PICK, first, "pre-mine-0"))
        assert problem.severity is Severity.WARNING and words in problem.message
    (problem,) = replace(start, rules=verified()).check(Action(Kind.PICK, first, "pre-mine-0"))
    assert problem.severity is Severity.BLOCKED
    assert problem.message == "That hero was pre-banned."


@pytest.mark.parametrize("league", [None, *RULES.leagues])
def test_each_side_has_two_pre_bans_in_every_league(league):
    draft = Draft(RULES, MINE, league)
    assert draft.turn().left == 4
    draft = pre_banned(draft)
    assert draft.turn().kind is Kind.PICK
    for side in Side:
        (problem,) = draft.check(Action(Kind.PRE_BAN, side, "third"))
        assert problem.severity is Severity.WARNING and "2 pre-bans" in problem.message


@both_sides
def test_overlapping_pre_bans_remove_one_hero_for_both(first):
    draft = Draft(RULES, first)
    for side, hero in ((MINE, "same"), (MINE, "a"), (THEIRS, "same"), (THEIRS, "b")):
        draft = draft.add(Action(Kind.PRE_BAN, side, hero))
    assert not draft.problems() and draft.turn().kind is Kind.PICK
    assert draft.pre_banned() == {"same", "a", "b"}
    for side in Side:
        assert not draft.legal(Kind.PICK, side, ["same"])


def test_unknown_season_bans_restrict_and_claim_nothing():
    for kind in (Kind.PRE_BAN, Kind.PICK):
        assert not Draft(verified(), MINE).check(Action(kind, MINE, "maybe banned"))


def test_both_sides_may_pre_ban_the_same_hero():
    draft = Draft(RULES, MINE).add(Action(Kind.PRE_BAN, MINE, "a"))
    assert not draft.check(Action(Kind.PRE_BAN, THEIRS, "a"))
    changed = Draft(with_rule(RULES, "pre_bans_may_match", value=False), MINE)
    changed = changed.add(Action(Kind.PRE_BAN, MINE, "a"))
    assert (Severity.WARNING, "pre_bans_may_match") in severities(
        changed, Kind.PRE_BAN, THEIRS, "a")


def test_nonsense_is_blocked_even_without_checked_rules():
    start = Draft(RULES, MINE).add(Action(Kind.PRE_BAN, MINE, "a"))
    full = picked(Draft(RULES, MINE))
    banned = full.add(Action(Kind.FINAL_BAN, MINE, "theirs-1"))
    for draft, action in [
        (start, Action(Kind.PRE_BAN, MINE, "a")),
        (start, Action(Kind.PICK, MINE, "")),
        (start, Action(Kind.FINAL_BAN, MINE, "a")),
        (start.add(Action(Kind.PICK, MINE, "b")), Action(Kind.PICK, MINE, "b")),
        (full, Action(Kind.PICK, MINE, "sixth")),
        (full, Action(Kind.FINAL_BAN, MINE, "mine-1")),
        (full, Action(Kind.FINAL_BAN, MINE, "never picked")),
        (banned, Action(Kind.FINAL_BAN, MINE, "theirs-1")),
    ]:
        with pytest.raises(IllegalAction):
            draft.add(action)


def test_season_ban_counts_once_known():
    rules = with_rule(RULES, "season_banned_heroes", value=["a"], trust=Trust.COMMUNITY)
    for kind in (Kind.PRE_BAN, Kind.PICK):
        assert Draft(rules, MINE).legal(kind, MINE, ["a", "b"]) == ["b"]
        assert Draft(RULES, MINE).legal(kind, MINE, ["a", "b"]) == ["a", "b"]


def test_pre_bans_can_be_skipped():
    draft = Draft(RULES, MINE).add(Action(Kind.PICK, MINE, "a"))
    assert draft.turn().kind is Kind.PICK and draft.turn().side is THEIRS


def test_undo_and_redo_the_whole_draft():
    full = picked(Draft(RULES, MINE))
    draft, states = full, []
    while draft.actions:
        states.append(draft.actions)
        draft = draft.undo()
    assert draft.undo() == draft
    for actions in reversed(states):
        draft = draft.redo()
        assert draft.actions == actions
    assert draft == full == full.redo()
    assert not full.undo().add(Action(Kind.PICK, THEIRS, "other")).undone


def test_correcting_an_early_step():
    full = picked(Draft(RULES, MINE)).add(Action(Kind.FINAL_BAN, THEIRS, "mine-1"))
    place = next(n for n, a in enumerate(full.actions) if a.hero == "mine-1")
    changed = full.correct(place, "right")
    assert changed.picks(MINE)[0] == "right"
    assert changed.chosen(Kind.FINAL_BAN, THEIRS) == ("right",)
    assert len(changed.actions) == len(full.actions) and not changed.problems()
    assert full.picks(MINE)[0] == "mine-1"
    with pytest.raises(IllegalAction):  # both pre-bans of one side cannot be the same hero
        full.correct(0, full.actions[1].hero)
    for wrong in (-1, len(full.actions)):
        with pytest.raises(DraftError):
            full.correct(wrong, "x")


@both_sides
def test_saved_draft_comes_back_the_same(first):
    draft = picked(Draft(RULES, first, "champion"))
    saved = json.loads(json.dumps(draft.to_dict()))
    assert Draft.from_dict(saved, {RULES.version: RULES}) == draft


@both_sides
def test_draft_saved_under_older_rules_keeps_them(first):
    known = load_rules()
    old = picked(Draft(known["2026-12-23"], first, "gold"))
    saved = json.loads(json.dumps(old.to_dict()))
    again = Draft.from_dict(saved, known)
    assert again == old and again.rules.version == "2026-12-23" != RULES.version
    assert again.to_dict() == saved


def test_running_draft_keeps_its_rules():
    newer = with_rule(replace(RULES, version="later"), "final_bans", value=2)
    draft = picked(Draft(RULES, MINE))
    known = {RULES.version: RULES, newer.version: newer}
    assert Draft.from_dict(draft.to_dict(), known).rules is RULES


def test_damaged_saved_draft_is_refused():
    good = pre_banned(Draft(RULES, MINE)).to_dict()
    known = {RULES.version: RULES}
    for bad in (None, [], {}, {**good, "schema_version": 9}, {**good, "rules": "old"},
                {**good, "rules": []}, {**good, "first": "nobody"}, {**good, "league": "wood"},
                {**good, "league": []}, {**good, "actions": 5},
                {**good, "actions": [["pick", "mine"]]},
                {**good, "actions": [["pick", "mine", 5]]},
                {**good, "actions": [["pick", "mine", ["a"]]]},
                {**good, "actions": [["pick", "mine", "a"], ["pick", "mine", "a"]]}):
        with pytest.raises(DraftError):
            Draft.from_dict(bad, known)


def test_unknown_league_is_refused():
    with pytest.raises(RulesError):
        Draft(RULES, MINE, "wood")


def test_old_draft_stays_readable_after_a_rule_is_confirmed():
    draft = pre_banned(Draft(RULES, MINE)).add(Action(Kind.PICK, MINE, "pre-mine-0"))
    later = verified()
    again = Draft.from_dict(draft.to_dict(), {later.version: later})
    assert again.actions == draft.actions and again.problems()
