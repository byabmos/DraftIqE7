"""Learning is tested on simulated matches whose true effects are known."""

import ast
import json
import math
import random
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

import draftiqe7.learning
from draftiqe7.learning.advice import Outcome, review, suggest
from draftiqe7.learning.model import METHOD_VERSION, build
from draftiqe7.learning.records import Match, Mode, Origin, RecordError, usable
from draftiqe7.learning.store import (
    MIN_NEW,
    MIN_TOTAL,
    ModelStore,
    StoreError,
    _digest,
    _encode,
    data_id,
)
from draftiqe7.roster import Readiness, RosterEntry, eligible_hero_ids

TODAY = date(2026, 6, 30)
HEROES = [f"sample:{n:02}" for n in range(16)]
A, B, C, D = HEROES[:4]
TEST_SOURCE = frozenset({"test"})


def simulate(count, seed=1, synergy=0.0, counter=0.0, strengths=None, end=TODAY, days=60):
    """4v4 matches. A with B gains `synergy`, and C against D gains `counter` (log-odds)."""
    rng = random.Random(seed)
    strengths = strengths or {}
    matches = []
    for number in range(count):
        chosen = rng.sample(HEROES, 8)
        first, second = frozenset(chosen[:4]), frozenset(chosen[4:])
        edge = 0.0
        for sign, own, other in ((1, first, second), (-1, second, first)):
            edge += sign * sum(strengths.get(hero, 0) for hero in own)
            edge += sign * synergy * ({A, B} <= own)
            edge += sign * counter * (C in own and D in other)
        played = end - timedelta(days=days * (count - 1 - number) // count)
        matches.append(Match(
            f"{seed}-{number}", played, Mode.RTA, Origin.LICENSED, "test",
            first, second, rng.random() < 1 / (1 + math.exp(-edge)),
        ))
    return matches


def supported(model):
    return [key for group in (model.heroes, model.pairs, model.matchups)
            for key, evidence in group.items() if evidence.supported]


# Which matches may be used


def test_nothing_is_used_without_permission_or_consent():
    licensed = simulate(1)[0]
    personal = replace(licensed, id="p", origin=Origin.PERSONAL, source="user")
    both = [licensed, personal]
    assert usable(both, Mode.RTA, TODAY) == []
    assert usable(both, Mode.RTA, TODAY, use_personal=True) == [personal]
    assert usable(both, Mode.RTA, TODAY, approved_sources=TEST_SOURCE) == [licensed]


def test_other_formats_future_dates_and_repeats_are_left_out():
    match = simulate(1)[0]
    others = [match, match, replace(match, id="g", mode=Mode.GUILD_WAR),
              replace(match, id="f", played=TODAY + timedelta(days=1))]
    assert usable(others, Mode.RTA, TODAY, approved_sources=TEST_SOURCE) == [match]
    with pytest.raises(ValueError, match="mixed"):
        build(others, Mode.RTA, TODAY)


def test_impossible_matches_are_refused():
    match = simulate(1)[0]
    for change in ({"first": frozenset()}, {"first": frozenset(HEROES[:6])},
                   {"first_won": None}, {"source": ""},
                   {"source": "user"}, {"origin": Origin.PERSONAL}):
        with pytest.raises(RecordError):
            replace(match, **change)


# What is concluded


def test_a_real_synergy_and_counter_are_found():
    model = build(simulate(6000, synergy=1.2, counter=1.2), Mode.RTA, TODAY)
    assert model.synergy(A, B) > 0.05
    assert model.synergy(B, A) == model.synergy(A, B)
    assert model.counter(C, D) > 0.05
    assert model.counter(D, C) == -model.counter(C, D)


def test_chance_alone_almost_never_produces_a_claim():
    false_claims = sum(bool(supported(build(simulate(1500, seed), Mode.RTA, TODAY)))
                       for seed in range(20))
    assert false_claims <= 2


def test_two_strong_heroes_are_not_mistaken_for_a_synergy():
    model = build(simulate(6000, strengths={A: 0.6, B: 0.6}), Mode.RTA, TODAY)
    assert model.strength(A) > 0 and model.strength(B) > 0
    assert model.synergy(A, B) == 0


def test_a_perfect_but_tiny_record_claims_nothing():
    lucky = [Match(str(n), TODAY, Mode.RTA, Origin.LICENSED, "test",
                   frozenset({A}), frozenset({D}), True) for n in range(10)]
    model = build(lucky, Mode.RTA, TODAY)
    evidence = model.heroes[A]
    assert evidence.rate < 0.65
    assert evidence.confidence(TODAY) == "not enough matches"
    assert suggest(model, {A}, set(), {D}, TODAY) == []


def test_old_results_fade_and_are_called_outdated():
    old = build(simulate(6000, synergy=1.2, end=TODAY - timedelta(days=720)), Mode.RTA, TODAY)
    assert old.synergy(A, B) == 0
    model = build(simulate(6000, synergy=1.2), Mode.RTA, TODAY)
    assert model.pairs[A, B].confidence(TODAY) in {"medium", "high"}
    assert model.pairs[A, B].confidence(TODAY + timedelta(days=120)) == "outdated"


# What is suggested


def test_suggestions_are_explained_and_respect_the_roster():
    model = build(simulate(6000, synergy=1.2, counter=1.2), Mode.RTA, TODAY)
    roster = {
        A: RosterEntry(A, Readiness.READY),
        C: RosterEntry(C, Readiness.PLANNED),
    }
    eligible = eligible_hero_ids(roster, HEROES)
    found = suggest(model, eligible, {B}, {D}, TODAY)
    assert [item.hero_id for item in found] == [A]  # C is the counter, but is not built
    text = found[0].reasons[-1].text
    assert "matches" in text and "expectation" in text
    assert suggest(model, set(), {B}, {D}, TODAY) == []
    assert suggest(model, eligible, {B}, {D}, TODAY + timedelta(days=120)) == []


def test_past_suggestions_are_judged_only_with_enough_matches():
    good = [Outcome(1, True, n % 10 < 7) for n in range(200)]
    bad = [Outcome(1, False, n % 10 < 4) for n in range(200)]
    assert review(good + bad, 1).verdict == "helped"
    assert review(good[:5] + bad[:5], 1).verdict == "not enough matches"
    assert review(good + bad, 2).verdict == "not enough matches"
    same = [Outcome(1, followed, n % 2 == 0) for n in range(200) for followed in (True, False)]
    assert review(same, 1).verdict == "no clear difference"


# Versions


STRONG = {"synergy": 1.5, "counter": 1.5, "strengths": {A: 0.8, D: -0.8}}


@pytest.fixture(scope="module")
def matches():
    return simulate(3000, **STRONG)


@pytest.fixture
def store(tmp_path):
    # Simulated matches stand in for a licensed source that only tests approve.
    return ModelStore(tmp_path, Mode.RTA, approved_sources=TEST_SOURCE)


def test_a_model_survives_saving(store, matches):
    attempt = store.learn(matches, TODAY)
    assert attempt.accepted
    saved = store.active()
    assert saved.version == 1
    assert saved.model == build(matches, Mode.RTA, TODAY)
    assert saved.data_id == data_id(matches) == data_id(matches[::-1])
    assert saved.sources == ("test",)


def test_one_result_never_changes_the_model(store, matches):
    store.learn(matches, TODAY)
    before = store.active()
    newest = matches[-1]
    for won in (True, False):
        extra = [replace(newest, id="extra", first_won=won)]
        assert not store.learn(matches + extra, TODAY).accepted
        assert store.active() == before
    # Even at the edge of a block, a single result is not what is learned from.
    almost = matches + simulate(MIN_NEW - 1, seed=9, **STRONG)
    assert not store.learn(almost, TODAY).accepted
    assert store.active() == before


def test_too_few_matches_or_pure_chance_make_no_model(store):
    assert not store.learn(simulate(MIN_TOTAL - 1), TODAY).accepted
    assert not store.learn(simulate(1500), TODAY).accepted
    assert store.active() is None


def test_a_worse_candidate_is_refused(store, matches):
    store.learn(matches, TODAY)

    def misled(data, mode, today):
        return build([replace(m, first_won=not m.first_won) for m in data], mode, today)

    more = matches + simulate(500, seed=5, **STRONG)
    assert not store.learn(more, TODAY, builder=misled).accepted
    assert store.active().version == 1


def test_going_back_to_an_earlier_version(store, matches):
    store.learn(matches, TODAY)
    store._path(2).write_text(store._path(1).read_text())  # stands for a later version
    store.use(2)
    assert store.active().version == 2
    first = store.load(1)
    store.use(1)
    assert store.active() == first
    assert store.versions() == [1, 2]  # nothing is deleted


def test_a_damaged_model_is_refused_and_the_older_one_used(store, matches):
    store.learn(matches, TODAY)
    original = store._path(1).read_text()
    store._path(2).write_text(original.replace('"matches": 3000', '"matches": 9000'))
    with pytest.raises(StoreError, match="altered"):
        store.use(2)
    (store._folder / "active").write_text("2")
    assert store.active().version == 1


def test_formats_are_stored_apart(tmp_path, store, matches):
    store.learn(matches, TODAY)
    assert ModelStore(
        tmp_path, Mode.GUILD_WAR, approved_sources=TEST_SOURCE).active() is None


def test_learning_code_cannot_reach_the_network():
    allowed = {"collections", "dataclasses", "datetime", "draftiqe7", "enum", "hashlib",
               "itertools", "json", "math", "os", "pathlib", "statistics"}
    for path in Path(draftiqe7.learning.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module]
            assert {name.split(".")[0] for name in names} <= allowed, path.name


def test_simulated_matches_are_never_learned_from(store, matches):
    simulated = [replace(match, origin=Origin.SIMULATED) for match in matches]
    assert usable(simulated, Mode.RTA, TODAY, approved_sources=TEST_SOURCE,
                  use_personal=True) == []
    assert not store.learn(simulated, TODAY).accepted
    assert store.versions() == []


def test_the_store_itself_enforces_permission(tmp_path, matches):
    closed = ModelStore(tmp_path, Mode.RTA)
    personal = [replace(m, origin=Origin.PERSONAL, source="user") for m in matches]
    assert not closed.learn(matches, TODAY).accepted
    assert not closed.learn(personal, TODAY).accepted
    # Naming "user" as an approved source is not consent.
    tricked = ModelStore(tmp_path, Mode.RTA, approved_sources=frozenset({"user"}))
    assert not tricked.learn(personal, TODAY).accepted
    assert closed.versions() == []


def test_a_model_stops_being_used_when_permission_ends(tmp_path, store, matches):
    assert store.learn(matches, TODAY).accepted
    withdrawn = ModelStore(tmp_path, Mode.RTA)
    assert withdrawn.active() is None
    with pytest.raises(StoreError, match="not permitted"):
        withdrawn.use(1)
    assert store.active().version == 1


def test_a_model_from_personal_matches_needs_continued_consent(tmp_path, matches):
    personal = [replace(m, origin=Origin.PERSONAL, source="user") for m in matches]
    agreed = ModelStore(tmp_path, Mode.RTA, use_personal=True)
    assert agreed.learn(personal, TODAY).accepted
    assert agreed.active() is not None
    assert ModelStore(tmp_path, Mode.RTA).active() is None


def test_an_undone_version_does_not_come_straight_back(store, matches):
    earlier = matches[:1000]
    assert store.learn(earlier, TODAY).accepted
    # A second version made from more matches, then undone by the user.
    path = store._path(2)
    model = build(matches, Mode.RTA, TODAY)
    body = _encode(model) | {"method": METHOD_VERSION, "data_id": data_id(matches),
                             "sources": ["test"]}
    path.write_text(json.dumps({"sha256": _digest(body), "body": body}))
    store.use(2)
    store.use(1)
    assert store.learn(matches, TODAY).reason == "A saved version already uses these matches"
    assert store.active().version == 1


def test_very_old_and_future_matches_are_handled(matches):
    ancient = [replace(matches[0], played=date(1900, 1, 1))]
    model = build(ancient, Mode.RTA, TODAY)
    assert all(not e.supported for e in model.heroes.values())
    with pytest.raises(ValueError, match="future"):
        build([replace(matches[0], played=TODAY + timedelta(days=1))], Mode.RTA, TODAY)


def test_the_app_itself_does_not_use_the_learning_code():
    package = Path(draftiqe7.learning.__file__).parent.parent
    for path in package.rglob("*.py"):
        if path.parent.name != "learning":
            assert "learning" not in path.read_text(encoding="utf-8"), path.name
    assert not list(package.rglob("model-*.json"))  # and no model is shipped
