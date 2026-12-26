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
    evident,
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
from test_knowledge import entry, reviewed, source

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
            assert suggestion.reasons and suggestion.risks
            assert 0 < len(suggestion.headline) <= 60 and "%" not in suggestion.headline
            if target.kind is not Kind.FINAL_BAN:  # there they are only compared
                assert suggestion.supported != suggestion.general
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
        if target and target.kind is Kind.PICK and (group or entries):  # F40: never empty
            free = [hero for hero, state in heroes.items() if hero not in gone
                    and is_eligible(state, include_built=built)]
            if target.side is MINE or advice.ahead:
                assert len(advice.suggestions) == min(5, len(free))
        if target is None:
            assert not advice.suggestions
            break
        options = [hero.id for hero in CATALOG.heroes]
        draft = draft.add(Action(target.kind, target.side, chance.choice(
            draft.legal(target.kind, target.side, options))))
    assert given or len(heroes) < 12


def test_unready_heroes_are_never_suggested_and_built_only_if_wanted(coach):
    draft = drafted(THEIRS, picks=(2,))
    assert evident(ask(coach, draft, roster(1, 3))) == [sid(1), sid(3)]
    for entry_of_one in (Readiness.PLANNED, Readiness.IN_PROGRESS, BUILT,
                         RosterEntry(sid(1), READY, unavailable=True)):
        assert evident(ask(coach, draft, roster(3, h1=entry_of_one))) == [sid(3)]
    heroes = roster(3, h1=BUILT)
    assert evident(ask(coach, draft, heroes, include_built=True)) == [sid(1), sid(3)]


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
    assert best.hero == sid(1) and best.reasons[0].text == (
        "Nobody of yours answers Sample Hero 02 yet. Sample Hero 01 does.")
    counter = best.reasons[1]
    assert "Answers Sample Hero 02" in counter.text and counter.watch == ("Needs to act first.",)
    assert counter.why
    # Reviewed 6 for the counter. The partner who is still free counts nothing any more. The
    # team may come to rest on one hero for what this one does not bring.
    assert best.contributions == (
        (Basis.REVIEWED, 6, -1), (Basis.FACT, 0, -1), (Basis.STYLE, 3, 0))
    assert best.confidence is Confidence.HIGH and best.sample is None and best.day
    assert "Sample Hero 08" in texts(best.risks)  # who can still answer it
    assert any("Speed" in line for line in best.unknown)
    assert sid(3) in best.alternatives


def test_a_counter_on_the_table_counts_against_a_hero(coach):
    draft = drafted(THEIRS, picks=(2, 20, 21, 8))
    judged, _ = coach.about(Situation(draft, EVERYBODY), sid(1))
    assert judged.risks[0].points == -4 and "counters it" in judged.risks[0].text


@pytest.mark.parametrize(("confidence", "cost"), [("high", -2), ("medium", -1), ("low", 0)])
def test_the_hardest_open_counter_costs_a_little_until_the_last_pick(confidence, cost):
    coach = Coach(CATALOG, library(
        reviewed("counter-a", (8,), (1,), confidence=confidence),
        reviewed("counter-b", (9,), (1,), confidence=confidence)))
    def costs(draft):
        return sum(risk.points for risk in about(coach, draft, 1).risks
                   if risk.basis is Basis.REVIEWED)
    assert costs(drafted(THEIRS, picks=(2,))) == cost
    last = drafted(MINE, picks=(5, 2, 20, 6, 7, 21, 22, 23))  # one pick each is left
    assert costs(last) == cost
    after = drafted(THEIRS, picks=(2, 5, 6, 20, 21, 7, 22, 23, 24))  # they have all five
    assert not after.chosen(Kind.PICK, THEIRS)[5:] and about(coach, after, 1).points(
        Basis.REVIEWED) == 0


def test_partners_count_only_if_they_can_still_come(coach):
    draft = drafted(THEIRS, picks=(2, 5, 9))
    judged, _ = coach.about(Situation(draft, EVERYBODY), sid(10))
    assert "Completes a team" in judged.reasons[0].text and judged.reasons[0].points == 4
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
    assert judged.points(Basis.REVIEWED) == 6 and len(judged.reasons) >= 2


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
    assert set(evident(plain)) == set(evident(styled)) == {sid(n) for n in (3, 4, 10, 11)}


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
    assert evident(advice) == [sid(11)]
    best = advice.suggestions[0]
    assert best.observed_only and best.confidence is Confidence.LOW and best.sample == 2_000
    assert "55% of 2,000 matches" in best.reasons[1].text and "counter" not in texts(best.reasons)
    assert best.reasons[0].source == "Top players" and best.day == TODAY


def test_observations_add_at_most_eight_points(tmp_path):
    clear = (2_000, 0.6, 0.1)
    coach = Coach(CATALOG, None, matches(
        tmp_path, enemies={(11, n): clear for n in (2, 6, 7)}, partners={(11, 5): clear}))
    best = one(ask(coach, drafted(THEIRS, picks=(2, 5, 8, 6, 7)), group="top"), 11)
    assert sum(r.points for r in best.reasons if r.effect) == 8
    assert sum(bool(r.effect) for r in best.reasons) == 4


def test_popularity_alone_is_no_reason(tmp_path):
    advice = ask(Coach(CATALOG, None, matches(tmp_path)), drafted(THEIRS, picks=(2,)), group="top")
    assert not evident(advice) and all(s.total <= 0 for s in advice.suggestions)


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
    assert evident(ask(coach, draft, group="top")) == [sid(11)]


def test_figures_without_a_number_of_battles_support_and_rank_nothing(tmp_path):
    """A hero may 'win' 100% of a dozen matches in a low league."""
    store = StatsStore(tmp_path)
    store.save([rates("bronze", heroes={sid(4): HeroRates(0.9, 1.0, 0.9),
                                        sid(3): HeroRates(0.1, 0.2, 0.1)}, named={})])
    coach = Coach(CATALOG, library(*(reviewed(f"counter-{n}", (n,), (2,)) for n in (3, 4))),
                  StatsBook(store, lambda: TODAY))
    advice = ask(coach, drafted(THEIRS, picks=(2,)), group="bronze")
    assert evident(advice) == [sid(3), sid(4)]  # equal, so by name and not by popularity
    assert all(s.points(Basis.OBSERVED) == 0 for s in advice.suggestions)
    ban = ask(coach, Draft(current_rules(), MINE), roster(2), group="bronze").suggestions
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
        assert [s.hero for s in advice.suggestions if s.supported] == expected
        assert not set(suggested(advice)) & set(draft.protected(THEIRS))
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
    assert not {"Turn order", "Your turn order"} & set(lines)  # one Speed makes no order
    assert lines["Your ban: Sample Hero 08"].good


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


# What the independent review of 2026-12-24 found

CLEAR, LOST = (2_000, 0.56, 0.08), (2_000, 0.40, -0.10)


def about(coach, draft, number, **changes):
    return coach.about(Situation(draft, EVERYBODY, **changes), sid(number))[0]


def test_a_clearly_bad_pairing_with_my_own_pick_counts_against_a_hero(tmp_path):
    coach = Coach(CATALOG, None, matches(
        tmp_path, partners={(11, 5): LOST, (5, 11): LOST}, enemies={(11, 2): CLEAR}))
    judged = about(coach, drafted(THEIRS, picks=(2, 5, 7)), 11, group="top")
    risk = judged.risks[0]
    assert risk.points == -6 and "With Sample Hero 05 the team won 40%" in risk.text
    assert not judged.supported


@pytest.mark.parametrize(("why", "limits", "points"), [
    ("Its second skill stops one enemy.", ["Needs to act first."], 0),
    ("Its second skill stops revival.", ["Your own team cannot revive either."], -6),
    ("It stops revival for both teams.", ["Slow."], -6),
    ("It stops enemies without harming its own team.", ["Slow."], 0)])
def test_a_counter_against_my_own_pick_warns_and_counts_if_it_hits_both_sides(
        why, limits, points):
    coach = Coach(CATALOG, library(
        reviewed("counter-a", (1,), (5,), confidence="high", why=why, limits=limits)))
    draft = drafted(THEIRS, picks=(2, 5, 7))
    for judged in (about(coach, draft, 1), about(coach, drafted(THEIRS, picks=(2, 1, 7)), 5)):
        warning = next(r for r in judged.risks if "may also hit" in r.text.lower())
        assert warning.points == points


def test_a_counter_against_my_own_pick_counts_if_the_pair_did_worse(tmp_path):
    coach = Coach(CATALOG, library(reviewed("counter-a", (1,), (5,), confidence="high")),
                  matches(tmp_path, partners={(1, 5): LOST}))
    judged = about(coach, drafted(THEIRS, picks=(2, 5, 7)), 1, group="top")
    assert judged.points(Basis.REVIEWED) == -6 and judged.points(Basis.OBSERVED) == -6


def test_the_size_of_a_result_decides_not_the_number_of_matches(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies={
        (3, 2): (40_000, 0.52, 0.02), (12, 2): (1_500, 0.62, 0.12), (4, 2): (3_000, 0.55, 0.05),
        (6, 2): (40_000, 0.51, 0.01)}))
    advice = ask(coach, drafted(THEIRS, picks=(2,)), group="top")
    assert evident(advice) == [sid(12), sid(4), sid(3)]  # hero 3 is picked most
    assert [s.points(Basis.OBSERVED) for s in advice.suggestions] == [6, 4, 2, 0, 0]


def test_equal_points_are_settled_by_effect_and_pick_rate_comes_last(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies={
        (3, 2): (2_000, 0.60, 0.09), (12, 2): (2_000, 0.60, 0.10), (13, 2): (2_000, 0.60, 0.10)}))
    advice = ask(coach, drafted(THEIRS, picks=(2,)), group="top")
    assert evident(advice) == [sid(12), sid(13), sid(3)]
    assert len({s.total for s in advice.suggestions[:3]}) == 1


def test_better_than_expected_but_still_lost_is_no_reason(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies={(11, 2): (2_000, 0.43, 0.06)}))
    judged = about(coach, drafted(THEIRS, picks=(2,)), 11, group="top")
    assert not judged.supported and judged.risks[0].points == -1
    assert "still lost more often" in judged.risks[0].text


def test_a_reviewed_counter_that_clearly_loses_counts_little(tmp_path):
    coach = Coach(CATALOG, library(reviewed("counter-a", (1,), (2,), confidence="high")),
                  matches(tmp_path, enemies={(1, 2): (2_000, 0.43, 0.02)}))
    judged = about(coach, drafted(THEIRS, picks=(2,)), 1, group="top")
    assert judged.points(Basis.REVIEWED) == 1 and "Yet it won only 43%" in judged.reasons[0].text


def test_uncertain_ground_weighs_less_than_a_clear_result(tmp_path):
    coach = Coach(CATALOG, library(
        reviewed("counter-a", (1,), (2,), confidence="medium", trust="uncertain")),
        matches(tmp_path, enemies={(12, 2): (3_000, 0.55, 0.05)}))
    assert evident(ask(coach, drafted(THEIRS, picks=(2,)), group="top")) == [sid(12), sid(1)]


def test_an_open_combination_counts_only_for_the_very_first_pick():
    coach = Coach(CATALOG, library(reviewed("synergy-a", (1, 5))))
    first = ask(coach, drafted(MINE))
    assert set(evident(first)) == {sid(1), sid(5)}
    assert not evident(ask(coach, drafted(THEIRS, picks=(2,))))


def test_confidence_is_that_of_the_whole_suggestion(tmp_path):
    entries = library(reviewed("counter-a", (1,), (2,), confidence="high"))
    draft = drafted(THEIRS, picks=(2, 20, 21, 6))
    alone = about(Coach(CATALOG, entries), draft, 1)
    assert alone.confidence is Confidence.HIGH
    against = about(Coach(CATALOG, entries, matches(tmp_path, enemies={
        (1, 2): (2_000, 0.56, 0.08), (1, 6): LOST})), draft, 1, group="top")
    assert against.confidence is Confidence.LOW
    assert (Basis.OBSERVED, 4, -6) in against.contributions  # cancelled, but not silent


def test_a_weakness_names_its_combination_and_only_heroes_who_are_there():
    coach = Coach(CATALOG, library(
        reviewed("synergy-a", (1, 5), limits=["Both must live."]),
        reviewed("composition-b", (1, 5, 9), limits=["Nobody may be silenced."])))
    judged = about(coach, drafted(THEIRS, picks=(2, 5, 7)), 1)
    assert [risk.text for risk in judged.risks] == ["With Sample Hero 05: Both must live."]


def test_the_final_ban_compares_all_and_says_how_thin_the_evidence_is(coach, tmp_path):
    picks = (8, 1, 11, 12, 13, 14, 15, 16, 17, 18)
    advice = ask(coach, drafted(THEIRS, picks=picks))
    assert suggested(advice)[0] == sid(8) and len(advice.suggestions) == 4
    assert advice.caution is None and not advice.close
    thin = Coach(CATALOG, None, matches(tmp_path, enemies={(8, 1): LOST}))
    advice = ask(thin, drafted(THEIRS, picks=picks), group="top")
    assert len(advice.suggestions) == 4 and "better than a guess" in advice.caution.text
    assert suggested(advice)[-1] == sid(8)
    close = Coach(CATALOG, None, matches(tmp_path / "2", enemies={
        (8, 1): (2_000, 0.60, 0.10), (12, 1): (2_000, 0.60, 0.09)}))
    advice = ask(close, drafted(THEIRS, picks=picks), group="top")
    assert advice.close and "close call" in advice.caution.text
    nothing = ask(Coach(CATALOG), drafted(THEIRS, picks=picks))
    assert not nothing.suggestions and nothing.nothing


def test_pre_bans_prefer_what_is_met_and_what_i_can_neither_answer_nor_use(tmp_path):
    mine = roster(*range(1, 21))
    beaten = {(30, n): CLEAR for n in range(1, 13)} | {(39, n): CLEAR for n in range(1, 13)}
    answered = {(31, n): CLEAR for n in range(1, 13)} | {(31, 13): LOST, (31, 14): LOST}
    own = {(20, n): CLEAR for n in range(1, 13)}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=beaten | answered | own))
    advice = ask(coach, Draft(current_rules(), MINE), mine, group="top")
    order = suggested(advice)
    assert order[0] in (sid(30), sid(39)) and order[1] in (sid(30), sid(39))
    assert set(order[2:]) == {sid(20), sid(31)}
    text = texts(advice.suggestions[0].reasons)
    assert "12 of the 12 ready heroes" in text and "No answer in sight" in text
    assert "met: picked or pre-banned" in text
    assert "answers ready: Sample Hero 13 and Sample Hero 14" in texts(
        advice.suggestions[order.index(sid(31))].risks)


def test_how_often_a_hero_is_met_never_supports_a_pre_ban(tmp_path):
    advice = ask(Coach(CATALOG, None, matches(tmp_path)), Draft(current_rules(), MINE),
                 roster(*range(5, 20)), group="top")
    assert not advice.suggestions


def test_a_place_clicked_too_early_says_whose_turn_it_is(coach):
    draft = drafted(MINE, picks=(20, 2))
    advice = ask(coach, draft, target=Target(Kind.PICK, MINE))
    assert advice.ahead and "not your turn" in advice.caution.text and advice.suggestions
    for kind, said in ((Kind.FINAL_BAN, "after all picks"), (Kind.PRE_BAN, "2 pre-bans")):
        advice = ask(coach, draft, target=Target(kind, MINE))
        assert not advice.suggestions and said in advice.nothing.text


def test_waiting_top_statistics_are_offered_when_nothing_is_reviewed(tmp_path):
    draft = drafted(THEIRS, picks=(2,))
    coach = Coach(CATALOG, None, matches(tmp_path, enemies={(11, 2): CLEAR}))
    for group in (None, "gold"):
        assert ask(coach, draft, group=group).nothing.go is Go.TOP_PLAYERS
    assert ask(Coach(CATALOG), draft).nothing.go is Go.REVIEW


def test_a_line_up_that_rests_on_one_hero_is_warned_about():
    coach = Coach(CATALOG, library(
        reviewed("counter-a", (1,), (2, 6)), reviewed("synergy-b", (1, 5))))
    draft = drafted(MINE, picks=(1, 2, 6, 5))
    assert "rests on Sample Hero 01: 3 of its 3" in ask(coach, draft).rests.text
    protected = drafted(MINE, picks=(5, 2, 6, 9, 1))
    assert ask(coach, protected).rests is None


# What the RTA expert found on 2026-12-24

def test_a_hero_taken_late_is_no_opening(tmp_path):
    field = {(n, enemy): CLEAR for n in (11, 12) for enemy in range(1, 11)}
    stats = matches(tmp_path, enemies=field, late=(11,))
    coach = Coach(CATALOG, None, stats)
    advice = ask(coach, drafted(MINE), group="top")
    assert evident(advice)[0] == sid(12) and sid(11) not in evident(advice)
    habits = []
    for draft in (drafted(MINE), drafted(THEIRS, picks=(30,)), drafted(MINE, picks=(5, 30, 31))):
        risks = about(coach, draft, 11, group="top").risks
        habits += [sum(r.points for r in risks if "Usually taken late" in r.text)]
    assert habits == [-4, -1, 0]


def test_being_opened_with_often_is_never_a_reason(tmp_path):
    advice = ask(Coach(CATALOG, None, matches(tmp_path)), drafted(MINE), group="top")
    assert not evident(advice)


def test_an_approved_counter_who_loses_all_the_same_is_no_answer(tmp_path):
    mine = roster(*range(1, 21))
    beats = {(30, n): CLEAR for n in range(1, 13)}
    entries = library(reviewed("counter-a", (13,), (30,), confidence="high"))
    def risks(**more):
        coach = Coach(CATALOG, entries, matches(tmp_path / str(len(more)), enemies=beats | {
            (13, 30): (2_000, 0.42, 0.03)} if more else beats))
        best = ask(coach, Draft(current_rules(), MINE), mine, group="top").suggestions[0]
        return texts((*best.reasons, *best.risks))
    assert "answers ready: Sample Hero 13" in risks()
    assert "answers ready" not in risks(lost=1) and "No answer in sight" in risks(lost=1)


def test_a_hero_who_beats_nearly_everybody_is_not_hidden_by_the_expectation(tmp_path):
    strong = {(30, n): (2_000, 0.60, 0.0) for n in range(1, 13)}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=strong))
    best = ask(coach, Draft(current_rules(), MINE), roster(*range(1, 21)),
               group="top").suggestions[0]
    assert best.hero == sid(30)
    raw = next(r for r in best.reasons if "clearly won more often than not" in r.text)
    assert raw.points == 4 and "12 of the 12" in raw.text


def test_plain_results_and_expectation_stay_within_one_limit(tmp_path):
    strong = {(30, n): (2_000, 0.60, 0.1) for n in range(1, 13)}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=strong))
    best = ask(coach, Draft(current_rules(), MINE), roster(*range(1, 21)),
               group="top").suggestions[0]
    assert sum(r.points for r in best.reasons if r.heroes) == 8


def test_owning_a_hero_costs_a_pre_ban_less_if_the_opponent_picks_first(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies={(20, n): CLEAR for n in range(1, 13)}))
    costs = [next(r.points for r in ask(
        coach, Draft(current_rules(), first), roster(*range(1, 21)), group="top"
    ).suggestions[0].risks if "ready yourself" in r.text) for first in (MINE, THEIRS)]
    assert costs == [-4, -2]


@pytest.mark.parametrize(("url", "expected"), [
    ("https://example.invalid/e7meta/table.json", (6, 2)), ("https://example.invalid/x", (6, 4))])
def test_an_entry_on_the_same_matches_is_not_counted_twice(tmp_path, url, expected):

    coach = Coach(CATALOG, library(reviewed(
        "counter-a", (1,), (2,), confidence="high", sources=[source(1), source(2, url=url)])),
        matches(tmp_path, enemies={(1, 2): (2_000, 0.56, 0.08)}))
    judged = about(coach, drafted(THEIRS, picks=(2,)), 1, group="top")
    assert (judged.points(Basis.REVIEWED), judged.points(Basis.OBSERVED)) == expected


# A pick is for the whole team

GOOD, BAD = (2_000, 0.60, 0.10), (2_000, 0.40, -0.10)


def both(pairs):
    """Matchups as the statistics hold them: seen from either side."""
    return pairs | {(b, a): (n, round(1 - win, 4), -gap) for (a, b), (n, win, gap) in pairs.items()}


def observed(judged):
    return sum(r.points for r in judged.reasons if r.effect)


def test_an_enemy_nobody_answers_counts_more_than_one_already_answered(tmp_path):
    # Mine: 5 answers their 2. Candidate 11 answers 2 again, 12 answers 6, whom nobody does.
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(
        {(5, 2): GOOD, (11, 2): GOOD, (12, 6): GOOD})))
    advice = ask(coach, drafted(MINE, picks=(5, 2, 6)), group="top")
    # Both go into this turn. The better one is entered last, as the protected third pick.
    assert evident(advice) == [sid(11), sid(12)] and advice.plan.third == sid(12)
    second, first = advice.suggestions[:2]
    assert (observed(first), observed(second)) == (6, 3)
    assert first.reasons[0].text == (
        "Nobody of yours answers Sample Hero 06 yet. Sample Hero 12 does.")
    assert second.reasons[0].text == (
        "A second answer to Sample Hero 02, should Sample Hero 05 be banned.")


def test_a_third_answer_and_a_second_to_a_protected_one_add_little(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(
        {(n, 2): GOOD for n in (5, 7, 11)})))
    draft = drafted(MINE, picks=(5, 2, 6, 7))
    assert observed(about(coach, draft, 11, group="top")) == 2
    protected = drafted(MINE, picks=(20, 2, 6, 21, 5))  # hero 5 is the third pick
    assert observed(about(coach, protected, 11, group="top")) == 2


def test_a_better_answer_counts_by_what_it_adds(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(
        {(5, 2): (2_000, 0.55, 0.035), (11, 2): GOOD})))  # 2 points, and 6
    judged = about(coach, drafted(MINE, picks=(5, 2, 6)), 11, group="top")
    assert observed(judged) == 5  # the 4 that are new, and half of the rest


def test_the_one_answer_to_several_enemies_is_worth_backing_up(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(
        {(5, 2): GOOD, (5, 6): GOOD, (11, 2): GOOD})))
    judged = about(coach, drafted(MINE, picks=(5, 2, 6)), 11, group="top")
    assert observed(judged) == 5  # three quarters


def test_an_answer_that_others_beat_leaves_room_for_a_better_one(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(
        {(5, 2): GOOD, (6, 5): GOOD, (11, 2): GOOD})))
    judged = about(coach, drafted(MINE, picks=(5, 2, 6)), 11, group="top")
    assert observed(judged) == 5  # hero 5 counts 3 of 6; 3 are new, and half of the rest


def test_the_enemy_who_hurts_several_of_mine_weighs_more_and_is_named(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(
        {(2, 5): GOOD, (2, 7): GOOD, (11, 2): GOOD, (12, 6): GOOD})))
    advice = ask(coach, drafted(MINE, picks=(5, 2, 6, 7)), group="top")
    assert evident(advice) == [sid(11), sid(12)]
    assert advice.suggestions[0].reasons[0].text == (
        "Nobody of yours answers Sample Hero 02 yet, who beats Sample Hero 05 and Sample Hero 07. "
        "Sample Hero 11 does.")
    assert advice.suggestions[0].total == advice.suggestions[1].total + 2


def test_one_answer_does_not_make_up_for_two_who_beat_it(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=both(
        {(11, 2): GOOD, (6, 11): GOOD, (20, 11): GOOD, (12, 2): (2_000, 0.55, 0.035)})))
    draft = drafted(THEIRS, picks=(2, 5, 7, 6, 20))
    assert evident(ask(coach, draft, group="top")) == [sid(12)]
    assert observed(about(coach, draft, 11, group="top")) == 0


def test_a_combination_or_a_missing_part_leads_where_nothing_is_open():
    coach = Coach(CATALOG, library(reviewed("synergy-a", (1, 5))))
    judged = about(coach, drafted(THEIRS, picks=(2, 5, 7)), 1)
    assert judged.reasons[0].leads and "Works with Sample Hero 05" in judged.reasons[0].text


def test_a_balanced_player_reads_what_a_hero_brings():
    from draftiqe7.coach.roles import Role
    from draftiqe7.coach.shape import NEEDS, fitting_plainly
    roles = frozenset({Role.BRUISER})
    assert fitting_plainly(Playstyle.STANDARD, roles, NEEDS) == "Brings damage and a front line"
    assert fitting_plainly(Playstyle.CONTROL, roles, NEEDS) == "Fits your playstyle"


def test_a_hero_left_to_the_other_side_is_named(tmp_path):
    """Lisette, 2026-12-26: the strongest of the season stayed open without a word."""
    beats = {(1, n): (2_000, 0.62, 0.12) for n in range(2, 20)}
    beats |= {(m, n): (2_000, 0.58, 0.08) for m in (30, 31) for n in range(2, 20)}
    stats = matches(tmp_path, enemies=beats, prebanned={1: 34_400})
    advice = ask(Coach(CATALOG, None, stats), drafted(MINE, bans=()), roster(*range(2, 20)),
                 group="top")
    assert {s.hero for s in advice.suggestions[:2]} == {sid(30), sid(31)}
    assert "Sample Hero 01 is pre-banned in 86% of the matches" in advice.caution.text
