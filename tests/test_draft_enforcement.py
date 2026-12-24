"""What the rules confirmed by the owner refuse, and what stays as it was."""

import copy
import json
from collections import Counter
from datetime import date

import pytest

from draftiqe7.draft.rules import (
    RULES_FILE,
    RulesError,
    Trust,
    current_rules,
    load_rules,
    parse_rules,
    with_confirmed,
)
from draftiqe7.draft.report import describe
from draftiqe7.draft.state import Action, Draft, IllegalAction, Kind, Severity, Side
from illegal_drafts import ALL, steps, whole

BROKEN = {"protected_picks", "pre_banned_unavailable", "same_hero_both_sides"}
DAY = date(2026, 12, 24)
HOW = [{"by": "statement", "day": "2026-12-23", "shows": "It."},
       {"by": "recording", "day": "2026-12-24", "shows": "It too."}]
CONFIRMED = {name: HOW for name in BROKEN}
MINE, THEIRS = Side.MINE, Side.THEIRS
both_sides = pytest.mark.parametrize("first", list(Side))


@pytest.fixture
def raw():
    """The file as it was before the owner confirmed any rule."""
    raw = json.loads(RULES_FILE.read_text(encoding="utf-8"))
    del raw["rulesets"][2:]
    return raw


def test_versions_before_the_confirmation_enforce_nothing():
    for version in ("2026-12-23", "2026-12-23.2"):
        assert not any(rule.enforced for rule in load_rules()[version].rules.values())


def test_confirming_adds_a_version_and_leaves_the_others_alone(raw):
    before = copy.deepcopy(raw)
    result = with_confirmed(raw, CONFIRMED, "test")
    assert raw == before and result["rulesets"][:-1] == before["rulesets"]
    old, new = parse_rules(raw)["2026-12-23.2"], parse_rules(result)["test"]
    assert {name for name, rule in new.rules.items() if rule.enforced} == BROKEN
    for name, rule in new.rules.items():
        assert (rule.value, rule.sources) == (old[name].value, old[name].sources)
        assert rule.confirmed == (DAY if name in BROKEN else None)
        assert rule.trust == (Trust.VERIFIED if name in BROKEN else old[name].trust)


@pytest.mark.parametrize(("checks", "version"), [
    ({"season_banned_heroes": HOW}, "test"),  # nothing is known that could be confirmed
    ({"no_such_rule": HOW}, "test"),
    ({"final_bans": []}, "test"),  # does not say how
    ({}, "test"),
    ({"final_bans": HOW}, "2026-12-23"),  # released versions are never edited
])
def test_impossible_confirmations_are_refused(raw, checks, version):
    with pytest.raises(RulesError):
        with_confirmed(raw, checks, version)


@pytest.mark.parametrize("version", ["2026-12-23", "2026-12-23.2"])
def test_the_34_illegal_steps_only_warn_in_drafts_of_older_versions(version):
    found = Counter((problem.rule, problem.severity) for number in ALL
                    for _, problem in whole(number, load_rules()[version]).problems())
    assert found == {("same_hero_both_sides", Severity.WARNING): 15,
                     ("pre_banned_unavailable", Severity.WARNING): 13,
                     ("protected_picks", Severity.WARNING): 6}


@pytest.mark.parametrize(("version", "same_hero"), [
    ("2026-12-24", Severity.WARNING),  # before the owner confirmed that rule too
    ("2026-12-24.2", Severity.BLOCKED),
    ("2026-12-24.3", Severity.BLOCKED),
])
def test_which_of_the_34_illegal_steps_are_refused(version, same_hero):
    found = Counter()
    for number in ALL:
        first, actions = steps(number)
        loose = Draft(load_rules()["2026-12-23"], first)
        for action in actions:
            draft = Draft.from_dict(
                {**loose.to_dict(), "rules": version}, load_rules())
            found.update((p.rule, p.severity) for p in draft.check(action))
            loose = loose.add(action)
    assert found == {("same_hero_both_sides", same_hero): 15,
                     ("pre_banned_unavailable", Severity.BLOCKED): 13,
                     ("protected_picks", Severity.BLOCKED): 6}


@pytest.mark.parametrize("number", ALL)
def test_each_illegal_step_is_blocked_once_its_rule_is_confirmed(raw, number):
    """Only the steps that warn today are refused, and for the same rule."""
    rules = parse_rules(with_confirmed(raw, CONFIRMED, "test"))["test"]
    loose = Draft(load_rules()["2026-12-23"], steps(number)[0])
    refused = 0
    for action in steps(number)[1]:
        warned = {p.rule for p in loose.check(action)}
        draft = Draft.from_dict({**loose.to_dict(), "rules": "test"}, {"test": rules})
        blocked = {p.rule for p in draft.check(action) if p.severity is Severity.BLOCKED}
        assert blocked == warned
        if blocked:
            refused += 1
            with pytest.raises(IllegalAction):
                draft.add(action)
        loose = loose.add(action)
    assert refused == len(loose.problems()) > 0


@pytest.mark.parametrize("number", ALL)
def test_drafts_saved_before_a_confirmation_stay_as_they_are(number):
    known = load_rules()
    for version in ("2026-12-23", "2026-12-23.2"):
        saved = whole(number, known[version]).to_dict()
        again = Draft.from_dict(json.loads(json.dumps(saved)), known)
        assert again.to_dict() == saved and again.finished
        assert {p.severity for _, p in again.problems()} == {Severity.WARNING}


def enter(draft, *steps_):
    for kind, side, hero in steps_:
        draft = draft.add(Action(kind, side, hero))
    return draft


def pre_bans(mine, theirs):
    return [(Kind.PRE_BAN, side, hero) for side, heroes in ((MINE, mine), (THEIRS, theirs))
            for hero in heroes]


@both_sides
def test_a_match_like_the_recorded_one_breaks_no_rule(first):
    """Turns of 1, 2, 2, 2, 2 and 1 after two pre-bans each, then one final ban each."""
    second = first.other
    draft = enter(Draft(current_rules(), first, "master"), *pre_bans("ab", "cd"))
    for number, side in enumerate((first, second, second, first, first,
                                   second, second, first, first, second)):
        with pytest.raises(IllegalAction, match="other side's turn|has its 5 picks"):
            draft.add(Action(Kind.PICK, side.other, "x"))
        draft = enter(draft, (Kind.PICK, side, f"hero {number}"))
    for side in Side:
        third = draft.picks(side.other)[2]
        with pytest.raises(IllegalAction, match="protected"):
            draft.add(Action(Kind.FINAL_BAN, side, third))
        draft = enter(draft, (Kind.FINAL_BAN, side, draft.picks(side.other)[4]))
        with pytest.raises(IllegalAction, match="1 final ban"):
            draft.add(Action(Kind.FINAL_BAN, side, draft.picks(side.other)[0]))
    assert draft.finished and not draft.problems()


@both_sides
def test_a_hero_of_one_side_cannot_be_picked_by_the_other(first):
    """Whoever has the hero, and also when an earlier pick is corrected."""
    draft = enter(Draft(current_rules(), first, "master"), *pre_bans("ab", "cd"),
                  (Kind.PICK, first, "Estelle"))
    with pytest.raises(IllegalAction, match="other side has picked"):
        draft.add(Action(Kind.PICK, first.other, "Estelle"))
    draft = enter(draft, (Kind.PICK, first.other, "x"), (Kind.PICK, first.other, "y"))
    with pytest.raises(IllegalAction, match="other side has picked"):
        draft.add(Action(Kind.PICK, first, "x"))
    # Naming the other side's pick in a correction means the two were entered the wrong
    # way round. They trade places, so each hero is still picked only once.
    swapped = draft.correct(4, "y")
    assert (swapped.picks(first), swapped.picks(first.other)) == (("y",), ("x", "Estelle"))
    assert not swapped.problems()
    free = draft.correct(4, "Estelle 2")  # once the wrong pick is corrected, she is free
    assert not free.problems()
    assert not enter(free, (Kind.PICK, first, "Estelle")).problems()


@both_sides
def test_a_hero_pre_banned_by_both_counts_twice_and_nobody_can_pick_it(first):
    draft = enter(Draft(current_rules(), first, "master"), *pre_bans("AB", "AC"))
    assert not draft.problems() and draft.turn().kind is Kind.PICK
    for again in (draft, Draft.from_dict(json.loads(json.dumps(draft.to_dict())), load_rules())):
        assert [a.hero for a in again.actions] == ["A", "B", "A", "C"]
        assert again.chosen(Kind.PRE_BAN, MINE) == ("A", "B")
        assert again.chosen(Kind.PRE_BAN, THEIRS) == ("A", "C")
    assert describe(draft, str).count("pre-ban: A") == 2
    for side in Side:
        turn = enter(draft, (Kind.PICK, first, "x")) if side is not first else draft
        with pytest.raises(IllegalAction, match="pre-banned"):
            turn.add(Action(Kind.PICK, side, "A"))
    once = draft.remove(0)  # taking back one of the two leaves the other
    assert once.chosen(Kind.PRE_BAN, THEIRS) == ("A", "C") and "A" in once.pre_banned()


@pytest.mark.parametrize("league", [None, *current_rules().leagues])
def test_the_same_ban_rules_hold_in_every_league(league):
    draft = Draft(current_rules(), MINE, league)
    assert draft.turn().left == 4
    draft = enter(draft, *pre_bans("AB", "AC"))  # one hero named by both
    assert draft.turn().kind is Kind.PICK and not draft.problems()
    for side in Side:
        with pytest.raises(IllegalAction, match="2 pre-bans"):
            draft.add(Action(Kind.PRE_BAN, side, "D"))
    with pytest.raises(IllegalAction, match="pre-banned"):
        draft.add(Action(Kind.PICK, MINE, "A"))
    while (turn := draft.turn()).kind is Kind.PICK:
        draft = enter(draft, (Kind.PICK, turn.side, f"hero {len(draft.actions)}"))
    for side in Side:
        with pytest.raises(IllegalAction, match="protected"):
            draft.add(Action(Kind.FINAL_BAN, side, draft.picks(side.other)[2]))
        draft = enter(draft, (Kind.FINAL_BAN, side, draft.picks(side.other)[0]))
    assert draft.finished and not draft.problems()


def test_a_third_pre_ban_only_warned_before_it_was_confirmed_for_champion():
    draft = enter(Draft(load_rules()["2026-12-24.2"], MINE, "champion"), *pre_bans("ab", "cd"))
    (problem,) = draft.check(Action(Kind.PRE_BAN, MINE, "e"))
    assert problem.severity is Severity.WARNING
