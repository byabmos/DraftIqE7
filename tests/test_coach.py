"""The coach: who may be suggested, in which order, and with which reasons."""

import random
import time
from datetime import timedelta
from pathlib import Path

import pytest

import draftiqe7.coach
from coach_world import (
    BUILT,
    CATALOG,
    EVERYBODY,
    MINE,
    READY,
    THEIRS,
    ask,
    drafted,
    library,
    matches,
    roster,
    suggested,
)
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import Basis, Go, Situation
from draftiqe7.draft.choices import Target, next_target
from draftiqe7.draft.rules import current_rules
from draftiqe7.draft.state import Action, Draft, Kind
from draftiqe7.knowledge.entries import Confidence
from draftiqe7.models.rta_stats import LEAGUES, HeroRates
from draftiqe7.roster import Playstyle, Readiness, RosterEntry, is_eligible
from draftiqe7.stats.book import StatsBook
from draftiqe7.stats.store import StatsStore
from stats_samples import TODAY, rates, sid
from test_knowledge import entry, reviewed

# Five entries that touch most of the early heroes.
ENTRIES = (
    reviewed("counter-a", (1,), (2, 6), confidence="high"),
    reviewed("counter-b", (3,), (2,), confidence="low"),
    reviewed("counter-c", (8,), (1,)),
    reviewed("synergy-d", (1, 5)),
    reviewed("composition-e", (5, 9, 10)),
)


@pytest.fixture
def coach():
    return Coach(CATALOG, library(*ENTRIES))


def one(advice, number):
    return next(s for s in advice.suggestions if s.hero == sid(number))


def texts(reasons):
    return " ".join(reason.text for reason in reasons)


# Who may be suggested

def _random_roster(chance):
    states = [*Readiness, READY, READY, None]
    return {sid(n): RosterEntry(sid(n), state, chance.random() < 0.15, None)
            for n in range(1, 41) if (state := chance.choice(states))}


@pytest.mark.parametrize("seed", range(40))
def test_no_draft_ever_gets_an_illegal_or_unusable_suggestion(seed, tmp_path_factory):
    """Random drafts for both pick sides and all leagues, asked at every step."""
    chance = random.Random(seed)
    entries = [reviewed(f"counter-{n}", (chance.randint(1, 20),), (chance.randint(21, 40),))
               for n in range(25)] + [
        reviewed(f"synergy-{n}", chance.sample(range(1, 41), 2)) for n in range(25)] + [
        reviewed(f"composition-{n}", chance.sample(range(1, 41), 3)) for n in range(5)]
    pairs = {(a, b): (chance.randint(30, 3000), 0.5, chance.uniform(-0.2, 0.2))
             for a in range(1, 41) for b in chance.sample(range(1, 41), 8) if a != b}
    stats = matches(tmp_path_factory.mktemp("stats"), pairs, pairs)
    coach = Coach(CATALOG, library(*entries), stats)
    draft = Draft(current_rules(), (MINE, THEIRS)[seed % 2], [None, *LEAGUES][seed % 10])
    heroes, built, group = _random_roster(chance), seed % 3 == 0, ("top", None)[seed % 7 == 0]
    given = 0
    while True:
        target = next_target(draft)
        advice = ask(coach, draft, heroes, include_built=built, group=group,
                     playstyles=frozenset(chance.sample(list(Playstyle), 2)))
        assert len(advice.suggestions) <= 5 and advice.target == target
        gone = draft.pre_banned() | {*draft.picks(MINE), *draft.picks(THEIRS)}
        for suggestion in advice.suggestions:
            hero = suggestion.hero
            if target.kind is Kind.PICK:
                assert is_eligible(heroes[hero], include_built=built) and hero not in gone
            if not advice.ahead:
                assert draft.legal(target.kind, MINE, [hero]) == [hero]
                draft.add(Action(target.kind, MINE, hero))  # the engine takes it too
            assert suggestion.reasons and suggestion.risks and suggestion.supported
            given += 1
        for gap in advice.gaps:
            assert not gone & set(gap.heroes)
            assert all(is_eligible(heroes[hero], include_built=built) for hero in gap.heroes)
        for likely in advice.likely:
            if target.kind is Kind.PICK:
                assert likely.hero not in gone
            else:
                assert draft.legal(target.kind, THEIRS, [likely.hero]) or (
                    len(draft.chosen(target.kind, THEIRS)) >= 1)
        if target is None:
            assert advice.review and not advice.suggestions
            break
        options = [hero.id for hero in CATALOG.heroes]
        draft = draft.add(Action(target.kind, target.side, chance.choice(
            draft.legal(target.kind, target.side, options))))
    assert given or len(heroes) < 12


def test_unready_heroes_are_never_suggested_and_built_only_if_wanted(coach):
    draft = drafted(THEIRS, picks=(2,))
    assert suggested(ask(coach, draft, roster(1, 3))) == [sid(1), sid(3)]
    for entry_of_one in (Readiness.PLANNED, Readiness.IN_PROGRESS, BUILT,
                         RosterEntry(sid(1), READY, unavailable=True)):
        assert suggested(ask(coach, draft, roster(3, h1=entry_of_one))) == [sid(3)]
    heroes = roster(3, h1=BUILT)
    assert suggested(ask(coach, draft, heroes, include_built=True)) == [sid(1), sid(3)]


def test_a_pre_banned_or_picked_hero_leaves_the_suggestions(coach):
    assert sid(1) not in suggested(ask(coach, drafted(THEIRS, bans=(1, 38, 39, 40), picks=(2,))))
    assert sid(1) not in suggested(ask(coach, drafted(THEIRS, picks=(2, 1))))


def test_on_the_opponents_turn_it_looks_ahead_and_says_so(coach):
    advice = ask(coach, drafted(MINE, picks=(20, 2)))
    assert advice.ahead and "Ahead" in advice.title and suggested(advice)[0] == sid(1)


# Reasons and their order

def test_reasons_name_their_kind_and_what_each_added(coach):
    advice = ask(coach, drafted(THEIRS, picks=(2,)), playstyles=frozenset({Playstyle.CONTROL}))
    best = advice.suggestions[0]
    assert best.hero == sid(1) and "Answers Sample Hero 02" in best.reasons[0].text
    assert best.reasons[0].why and best.reasons[0].watch == ("Needs to act first.",)
    # Reviewed 3 for the counter and 1 for a partner who is still free; it also stuns.
    assert dict(best.contributions) == {Basis.REVIEWED: 4, Basis.STYLE: 1}
    assert best.confidence is Confidence.HIGH and best.sample is None and best.day
    assert "Sample Hero 08" in texts(best.risks)  # who can still answer it
    assert any("Speed" in line for line in best.unknown)
    assert sid(3) in best.alternatives


def test_a_counter_on_the_table_counts_against_a_hero(coach):
    draft = drafted(THEIRS, picks=(2, 20, 21, 8))
    judged, _ = coach.about(Situation(draft, EVERYBODY), sid(1))
    assert judged.risks[0].points == -2 and "counters it" in judged.risks[0].text


def test_an_open_counter_costs_nothing(coach):
    """Else the heroes the library knows best would come last."""
    judged, _ = coach.about(Situation(drafted(THEIRS, picks=(2,)), EVERYBODY), sid(1))
    assert all(risk.points == 0 for risk in judged.risks)


def test_partners_count_only_if_they_can_still_come(coach):
    draft = drafted(THEIRS, picks=(2, 5, 9))
    judged, _ = coach.about(Situation(draft, EVERYBODY), sid(10))
    assert "Completes a team" in judged.reasons[0].text and judged.reasons[0].points == 2
    early = drafted(THEIRS, picks=(2, 5))
    judged, _ = coach.about(Situation(early, EVERYBODY), sid(10))
    assert "You still need Sample Hero 09" in judged.reasons[0].text
    assert judged.reasons[0].points == 1
    judged, _ = coach.about(Situation(early, roster(5, 10)), sid(10))
    assert not judged.supported  # hero 9 is not ready


def test_the_same_enemy_is_counted_once():
    coach = Coach(CATALOG, library(
        reviewed("counter-a", (1,), (2,), confidence="high"),
        reviewed("counter-b", (1,), (2,), confidence="medium")))
    judged = one(ask(coach, drafted(THEIRS, picks=(2,))), 1)
    assert judged.points(Basis.REVIEWED) == 3 and len(judged.reasons) >= 2


def test_an_entry_to_check_again_counts_least_and_is_marked():
    changed = entry()["rests_on"][0] | {"fingerprint": "0" * 64}
    coach = Coach(CATALOG, library(reviewed(confidence="high", rests_on=[changed])))
    best = one(ask(coach, drafted(THEIRS, picks=(2,))), 1)
    assert best.points(Basis.REVIEWED) == 1 and best.reasons[0].check_again


@pytest.mark.parametrize("style", list(Playstyle))
def test_playstyle_changes_places_but_never_who_is_eligible(style):
    entries = [reviewed(f"counter-{n}", (n,), (2,)) for n in (3, 4, 10, 11)]
    coach = Coach(CATALOG, library(*entries))
    draft = drafted(THEIRS, picks=(2,))
    plain = ask(coach, draft)
    styled = ask(coach, draft, playstyles=frozenset({style}))
    assert set(suggested(plain)) == set(suggested(styled)) == {sid(n) for n in (3, 4, 10, 11)}


def test_playstyle_can_change_the_first_place():
    coach = Coach(CATALOG, library(*(reviewed(f"counter-{n}", (n,), (2,)) for n in (10, 11))))
    draft = drafted(THEIRS, picks=(2,))
    first = {style: suggested(ask(coach, draft, playstyles=frozenset({style})))[0]
             for style in (Playstyle.TANK_TURN_TWO, Playstyle.CONTROL)}
    assert first == {Playstyle.TANK_TURN_TWO: sid(10), Playstyle.CONTROL: sid(11)}


def test_the_third_pick_is_named_as_protected(coach):
    advice = ask(coach, drafted(MINE, picks=(5, 20, 21, 9)), playstyles=frozenset())
    best = one(advice, 10)
    rule = next(reason for reason in best.reasons if reason.basis is Basis.RULE)
    assert "third pick" in rule.text and rule.points == 1
    before = ask(coach, drafted(MINE, picks=(5, 20, 21)))
    assert any("second is your third pick" in note.text for note in before.notes)


# Evidence, or none

def test_without_reviewed_entries_or_statistics_nothing_is_suggested():
    advice = ask(Coach(CATALOG), drafted(THEIRS, picks=(2,)))
    assert not advice.suggestions and advice.nothing.go is Go.REVIEW
    assert any("no league is chosen" in note.text for note in advice.notes)


def test_nobody_ready_points_to_the_roster(coach):
    advice = ask(coach, drafted(THEIRS, picks=(2,)), {})
    assert advice.nothing.go is Go.ROSTER and not advice.suggestions


def test_proposals_are_shown_apart_and_change_no_place(coach):
    draft = drafted(THEIRS, picks=(2,))
    more = Coach(CATALOG, library(*ENTRIES, entry("counter-new", (7,), (2,), confidence="high"),
                                  entry("counter-one", (3,), (2,), confidence="high")))
    before, after = ask(coach, draft), ask(more, draft)
    assert suggested(before) == suggested(after)
    assert [s.contributions for s in before.suggestions] == [
        s.contributions for s in after.suggestions]
    assert "Claim of counter-new." in after.not_reviewed
    assert one(after, 3).not_reviewed == ("Claim of counter-one.",)


def test_observed_results_support_only_when_clear_and_counted(tmp_path):
    draft = drafted(THEIRS, picks=(2, 5, 6))
    coach = Coach(CATALOG, None, matches(tmp_path, enemies={
        (11, 2): (2_000, 0.55, 0.08), (12, 2): (99, 0.9, 0.4), (13, 2): (2_000, 0.51, 0.01),
        (14, 2): (2_000, 0.4, -0.08)}))
    advice = ask(coach, draft, group="top")
    assert suggested(advice) == [sid(11)]
    best = advice.suggestions[0]
    assert best.observed_only and best.confidence is Confidence.LOW and best.sample == 2_000
    assert "55% of 2,000 matches" in best.reasons[0].text and "counter" not in best.reasons[0].text
    assert best.reasons[0].source == "Top players" and best.day == TODAY


def test_observations_add_at_most_two_points(tmp_path):
    clear = (2_000, 0.6, 0.1)
    coach = Coach(CATALOG, None, matches(
        tmp_path, enemies={(11, n): clear for n in (2, 6, 7)}, partners={(11, 5): clear}))
    best = one(ask(coach, drafted(THEIRS, picks=(2, 5, 8, 6, 7)), group="top"), 11)
    assert best.points(Basis.OBSERVED) == 2
    assert sum(bool(r.heroes) for r in best.reasons if r.basis is Basis.OBSERVED) == 4  # all are shown


def test_popularity_alone_suggests_nothing(tmp_path):
    advice = ask(Coach(CATALOG, None, matches(tmp_path)), drafted(THEIRS, picks=(2,)), group="top")
    assert not advice.suggestions and "guess" in advice.nothing.text


def test_only_the_chosen_league_counts(tmp_path):
    stats = matches(tmp_path, enemies={(11, 2): (2_000, 0.55, 0.08)})
    stats._store.save([rates("gold")])
    stats.reload()
    coach, draft = Coach(CATALOG, None, stats), drafted(THEIRS, picks=(2,))
    for group, said in ((None, "no league is chosen"), ("silver", "none for Silver"),
                        ("gold", "Number of battles unknown")):
        advice = ask(coach, draft, group=group)
        assert not advice.suggestions and not advice.likely
        assert any(said in note.text for note in advice.notes)
    assert suggested(ask(coach, draft, group="top")) == [sid(11)]


def test_figures_without_a_number_of_battles_support_and_rank_nothing(tmp_path):
    """A hero may 'win' 100% of a dozen matches in a low league."""
    store = StatsStore(tmp_path)
    store.save([rates("bronze", heroes={sid(4): HeroRates(0.9, 1.0, 0.9),
                                        sid(3): HeroRates(0.1, 0.2, 0.1)}, named={})])
    coach = Coach(CATALOG, library(*(reviewed(f"counter-{n}", (n,), (2,)) for n in (3, 4))),
                  StatsBook(store, lambda: TODAY))
    advice = ask(coach, drafted(THEIRS, picks=(2,)), group="bronze")
    assert suggested(advice) == [sid(3), sid(4)]  # equal, so by name and not by popularity
    assert all(s.points(Basis.OBSERVED) == 0 for s in advice.suggestions)
    ban = ask(coach, Draft(current_rules(), MINE), group="bronze").suggestions
    unknown = [r for s in ban for r in s.reasons if "battles unknown" in r.text]
    assert unknown and all(r.points == 0 for r in unknown)


def test_old_statistics_are_named_and_not_used(tmp_path):
    stats = matches(tmp_path, enemies={(11, 2): (2_000, 0.55, 0.08)},
                    today=TODAY + timedelta(days=30))
    advice = ask(Coach(CATALOG, None, stats), drafted(THEIRS, picks=(2,)), group="top")
    assert not advice.suggestions
    assert any("Out of date" in note.text and "Not used" in note.text for note in advice.notes)


def test_what_the_app_does_not_know_is_said_once(coach):
    advice = ask(coach, drafted())
    assert sum("Warfare Rules, Support Heroes" in note.text for note in advice.notes) == 1


# The opponent

def test_threats_name_what_they_do_and_who_answers(coach):
    advice = ask(coach, drafted(THEIRS, picks=(8, 1, 3, 2)))
    first, second = advice.threats
    assert first.hero == sid(8) and "Counters your Sample Hero 01" in first.against_you[0].text
    assert second.hero == sid(2) and all(answer.picked for answer in second.answers)
    assert first.watch


def test_a_hero_known_by_name_only_gets_no_analysis(coach):
    draft = drafted(THEIRS).add(Action(Kind.PICK, THEIRS, "unlisted:Somebody New"))
    advice = ask(coach, draft)
    (threat,) = advice.threats
    assert not threat.known and not threat.against_you and threat.points == 0
    assert any("Somebody New" in note.text for note in advice.notes)


def test_likely_replies_need_a_reason_and_must_still_be_possible(coach):
    advice = ask(coach, drafted(MINE, picks=(1,)))
    assert [likely.hero for likely in advice.likely] == [sid(8)]
    assert not ask(coach, drafted(MINE, bans=(8, 38, 39, 40), picks=(1,))).likely


# Bans

def test_pre_ban_advice_protects_the_players_ready_heroes(coach):
    advice = ask(coach, Draft(current_rules(), MINE), roster(2, 6, 3))
    assert suggested(advice) == [sid(1)]
    best = advice.suggestions[0]
    assert "Sample Hero 02 and Sample Hero 06, whom you have ready" in best.reasons[0].text
    assert best.points(Basis.REVIEWED) == 6


def test_a_double_pre_ban_is_never_advised_against(coach):
    alone = ask(coach, Draft(current_rules(), MINE), roster(2, 6))
    theirs = Draft(current_rules(), MINE).add(Action(Kind.PRE_BAN, THEIRS, sid(1)))
    both = ask(coach, theirs, roster(2, 6))
    assert both.suggestions == alone.suggestions


def test_final_ban_never_names_the_protected_pick_and_explains_the_others(coach):
    # Theirs: 8 counters my 1; their third pick is protected.
    for picks, expected in (((8, 1, 11, 12, 13, 14, 15, 16, 17, 18), [sid(8)]),
                            ((12, 1, 11, 13, 8, 14, 15, 16, 17, 18), [])):
        draft = drafted(THEIRS, picks=picks)
        advice = ask(coach, draft)
        assert advice.target == Target(Kind.FINAL_BAN, MINE)
        assert suggested(advice) == expected
        assert (sid(8) in draft.protected(THEIRS)) == (not expected)


def test_likely_final_bans_leave_out_the_protected_pick(coach):
    # My 1 counters their 2 and is my first pick, then my third.
    for picks, there in (((1, 2, 12, 11, 13, 14, 15, 16, 17, 18), True),
                         ((11, 2, 12, 13, 1, 14, 15, 16, 17, 18), False)):
        advice = ask(coach, drafted(MINE, picks=picks))
        assert (sid(1) in [likely.hero for likely in advice.likely]) == there


def test_likely_pre_bans_come_from_the_chosen_group_only(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path))
    draft = Draft(current_rules(), MINE)
    advice = ask(coach, draft, roster(40), group="top")
    assert advice.likely[0].hero == sid(40) and advice.likely[0].ready
    assert "20% of 40,000" in advice.likely[0].reasons[0].text
    assert not ask(coach, draft, group="gold").likely


# The roster, the end and the rest

def test_roster_weaknesses_are_named(coach):
    few = ask(coach, drafted(), roster(3, 4)).roster
    assert "Only 2 of your heroes" in few[0]
    assert any("None of your ready heroes is known to bring help for allies" in line
               for line in few)
    one_helper = ask(coach, drafted(), roster(3, 4, 8, 9, 10, 13)).roster
    assert any("Only Sample Hero 10 brings help" in line for line in one_helper)


def test_a_finished_draft_is_reviewed(coach):
    draft = drafted(THEIRS, picks=(2, 1, 5, 8, 14, 16, 17, 18, 19, 21),
                    final=((MINE, 8), (THEIRS, 5)))
    advice = ask(coach, draft, roster(1, 5, h1=RosterEntry(sid(1), READY, speed=250)))
    lines = {line.title: line for line in advice.review}
    assert advice.target is None and not advice.suggestions
    assert lines["Sample Hero 02 is answered"].good
    assert "broke it apart" in lines["Your combination: Sample Hero 01 and Sample Hero 05"].text
    assert "Sample Hero 01 (250)" in lines["Turn order"].text
    assert "unknown" in lines["Turn order"].text
    assert lines["Your final ban: Sample Hero 08"].good


def test_about_says_why_a_hero_does_not_suit(coach):
    draft = drafted(THEIRS, picks=(2,))
    for heroes, said in ((roster(3), "do not own"), (roster(h1=BUILT), "not marked it ready"),
                         (roster(h1=RosterEntry(sid(1), READY, True)), "unavailable")):
        assert said in coach.about(Situation(draft, heroes), sid(1))[1]
    assert "no longer" in coach.about(Situation(draft, EVERYBODY), sid(2))[1]
    assert coach.about(Situation(draft, EVERYBODY), sid(1))[1] == ""
    assert "Nothing on record" in coach.about(Situation(draft, EVERYBODY), sid(30))[1]


def test_a_correction_asks_for_no_suggestion(coach):
    advice = ask(coach, drafted(THEIRS, picks=(2, 1)), target=Target(Kind.PICK, MINE, 5))
    assert not advice.suggestions and "Correcting" in advice.title


def test_nothing_learned_enters_the_advice():
    """A learned playstyle could only override the chosen one if it were asked for."""
    for path in Path(draftiqe7.coach.__file__).parent.glob("*.py"):
        assert "learning" not in path.read_text(encoding="utf-8")


def test_the_same_situation_gives_the_same_advice(coach):
    draft = drafted(THEIRS, picks=(2,))
    assert ask(coach, draft) == ask(Coach(CATALOG, library(*ENTRIES)), draft)


def test_advice_is_quick_with_many_heroes_and_entries(tmp_path):
    """The budget here is 100 ms, so that a slow PC stays below half a second."""
    chance = random.Random(1)
    entries = [reviewed(f"counter-{n}", (chance.randint(1, 20),), (chance.randint(21, 40),))
               for n in range(400)]
    clear = {(a, b): (2_000, 0.55, 0.08) for a in range(1, 41) for b in range(1, 41) if a != b}
    coach = Coach(CATALOG, library(*entries), matches(tmp_path, clear, clear))
    draft = drafted(THEIRS, picks=(2, 1, 5, 8, 14, 16, 17))
    ask(coach, draft, group="top")  # the first question reads the file
    took = []
    for _ in range(5):
        started = time.perf_counter()
        ask(coach, draft, group="top")
        took.append(time.perf_counter() - started)
    assert min(took) < 0.1


def test_a_heros_own_results_stand_beside_the_groups_average_and_count_nothing(tmp_path):
    draft = drafted(THEIRS, picks=(2,))
    judged, _ = Coach(CATALOG, None, matches(tmp_path)).about(
        Situation(draft, EVERYBODY, group="top"), sid(1))
    record = judged.reasons[-1]
    assert "Overall it won" in record.text and "average hero there" in record.text
    assert record.points == 0 and record.sample == 8_900 and not judged.supported
