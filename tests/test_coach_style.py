"""How the opponent seems to play, why each hero was taken, and what a chosen style changes."""

from dataclasses import replace

import pytest

from coach_world import (
    CATALOG,
    EVERYBODY,
    MINE,
    THEIRS,
    ask,
    drafted,
    library,
    matches,
    roster,
    suggested,
)
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import Basis, Situation
from draftiqe7.draft.rules import current_rules
from draftiqe7.draft.state import Action, Draft, Kind
from draftiqe7.draft.warfare import WarfareRule
from draftiqe7.knowledge.entries import Confidence
from draftiqe7.roster import Playstyle
from stats_samples import sid
from test_knowledge import reviewed

# In the invented game 1, 6, 11, 16 and 21 stun; 5, 10, 15 and 20 are tanks who help allies; 2, 4,
# 7, 9 and 12 deal damage; 3, 8 and 13 do none of it.
GOOD = (2_000, 0.60, 0.10)
CONTROL = frozenset({Playstyle.CONTROL})
ORDER = list(Confidence)  # the surest first


def looks(coach, *theirs, mine=(3, 8, 13, 18, 23), bans=(37, 38, 39, 40), **changes):
    """After these picks of theirs; they pick first."""
    order, draft = iter(theirs), drafted(THEIRS, bans=bans)
    mine = iter(mine)
    while (turn := draft.turn()).kind is Kind.PICK:
        hero = next(order if turn.side is THEIRS else mine, None)
        if hero is None:
            break
        draft = draft.add(Action(Kind.PICK, turn.side, sid(hero)))
    return ask(coach, draft, **changes).their_style


# How the opponent seems to play

def test_one_pick_says_nothing_and_each_further_one_makes_it_surer():
    coach = Coach(CATALOG)
    assert looks(coach, 1) is None
    found = [looks(coach, *(1, 6, 11, 16, 21)[:n]) for n in (2, 3, 4, 5)]
    assert all(guess.styles[0] is Playstyle.CONTROL for guess in found)
    assert found[-1].text == "Looks like Control" and found[-1].confidence is Confidence.HIGH
    places = [ORDER.index(guess.confidence) for guess in found]
    assert places == sorted(places, reverse=True) and places[0] > places[-1]


def test_the_guess_says_what_it_rests_on_and_that_it_is_none_of_the_facts():
    guess = looks(Coach(CATALOG), 1, 6, 11, 16)
    assert [point.hero for point in guess.why] == [sid(n) for n in (1, 6, 11, 16)]
    assert "Crowd control" in guess.why[0].text and guess.why[0].why
    assert "Ban Protection" in guess.why[2].text  # their third pick
    assert not any(point.sure for point in guess.why)


def test_a_balanced_team_looks_like_standard_and_never_surely():
    guess = looks(Coach(CATALOG), 20, 35, 1, 7, 2, bans=(22, 27, 32, 37))
    assert guess.styles == (Playstyle.STANDARD,) and guess.confidence is Confidence.LOW


def test_unknown_heroes_say_nothing():
    draft = drafted(THEIRS)
    for name in ("unlisted:Somebody", "unlisted:Else"):
        draft = replace(draft, actions=(*draft.actions, Action(Kind.PICK, THEIRS, name)))
    assert ask(Coach(CATALOG), draft).their_style is None


def test_what_they_pre_ban_counts_a_little(tmp_path):
    """Hero 30 beats those who stun and nobody else."""
    pairs = {(30, n): GOOD if n % 5 == 1 else (2_000, 0.5, 0.0) for n in range(1, 41) if n != 30}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=pairs))
    def sure(bans):
        guess = looks(coach, 1, 2, 6, 5, bans=bans, group="top")
        assert guess.styles[0] is Playstyle.CONTROL
        return ORDER.index(guess.confidence), guess.why
    plain, _ = sure((37, 38, 39, 40))
    fearing, why = sure((37, 38, 30, 40))
    assert fearing < plain and why[-1].hero == sid(30)
    assert "strong against Control" in why[-1].text and "8 of 8" in why[-1].why


def test_their_style_never_supports_a_pick_and_only_moves_equals(tmp_path):
    """3 does well against those who stun, 8 against as many others."""
    wins = {(3, n): GOOD for n in (1, 6, 11, 16)} | {(8, n): GOOD for n in (4, 7, 9, 12)}
    even = {(a, n): (2_000, 0.5, 0.0) for a in (3, 8) for n in range(1, 21) if a != n}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=even | wins))
    draft = drafted(THEIRS, picks=(31, 23, 28, 21, 26, 33, 34))
    situation = Situation(draft, EVERYBODY, group="top")
    assert ask(coach, draft, group="top").their_style.confidence is not Confidence.LOW
    def coming(hero):
        judged, _ = coach.about(situation, sid(hero))
        return [r for r in (*judged.reasons, *judged.risks) if "Their team looks" in r.text]
    (reason,) = coming(3)
    assert reason.points == 1 and reason.basis is Basis.MET and "a guess" in reason.text
    assert coming(8) == []


# Why each hero was taken or banned

def test_each_step_gets_one_short_reason_or_none(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies={
        (11, 2): GOOD, (6, 11): GOOD, **{(30, n): GOOD for n in range(1, 13)}}))
    draft = drafted(THEIRS, bans=(30, 38, 40, 1), picks=(2, 11, 3, 6))
    entered = ask(coach, draft, group="top").entered
    assert entered[sid(30)] == "Strong against many of your heroes"
    assert entered[sid(40)] == "Probably: often pre-banned by top players"
    assert entered[sid(11)] == "Strong against Sample Hero 02"
    assert entered[sid(6)] == "Probably: strong against your Sample Hero 11"
    assert sid(3) not in entered  # nothing on record speaks for it
    assert all(0 < len(text) <= 60 for text in entered.values())


def test_a_reason_stays_as_it_was_when_the_draft_goes_on(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies={(11, 2): GOOD, (6, 11): GOOD}))
    before = drafted(THEIRS, picks=(2, 11))
    first = ask(coach, before, group="top").entered[sid(11)]
    after = drafted(THEIRS, picks=(2, 11, 3, 6, 7))
    assert ask(coach, after, group="top").entered[sid(11)] == first
    fresh = Coach(CATALOG, None, matches(tmp_path / "2", enemies={(11, 2): GOOD, (6, 11): GOOD}))
    assert ask(fresh, after, group="top") == ask(coach, after, group="top")


def test_who_is_banned_at_the_end_gets_the_reason_for_the_ban():
    coach = Coach(CATALOG, library(reviewed("counter-a", (8,), (1,)),
                                   reviewed("counter-b", (5,), (2,))))
    draft = drafted(THEIRS, picks=(2, 1, 5, 8, 12, 3, 13, 14, 17, 18))
    assert ask(coach, draft).entered[sid(5)] == "Strong against Sample Hero 02"
    over = draft.add(Action(Kind.FINAL_BAN, MINE, sid(8))).add(
        Action(Kind.FINAL_BAN, THEIRS, sid(5)))
    entered = ask(coach, over).entered
    assert entered[sid(8)] == "Strong against your Sample Hero 01"
    assert entered[sid(5)] == "Probably: strong against their Sample Hero 02"
    none = draft.add(Action(Kind.FINAL_BAN, MINE, sid(14))).add(
        Action(Kind.FINAL_BAN, THEIRS, sid(1)))
    assert not {sid(14), sid(1)} & set(ask(coach, none).entered)  # not why it was picked


def test_their_pre_ban_is_explained_by_how_their_team_looks(tmp_path):
    pairs = {(30, n): GOOD if n % 5 == 1 else (2_000, 0.5, 0.0) for n in range(1, 41) if n != 30}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=pairs))
    draft = drafted(THEIRS, bans=(37, 38, 30, 39), picks=(1, 3, 8, 6, 11, 13, 18, 16))
    assert ask(coach, draft, group="top").entered[sid(30)] == "Probably: breaks a Control team"


# The playstyle leads

def test_with_a_style_the_pre_ban_goes_to_who_breaks_it_first(tmp_path):
    """31 beats more of all my heroes, 30 those who stun."""
    mine = roster(*range(1, 23))
    stuns = (1, 6, 11, 16, 21)
    even = {(a, n): (2_000, 0.5, 0.0) for a in (30, 31) for n in range(1, 23)}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=even | {
        (30, n): GOOD for n in stuns} | {(31, n): GOOD for n in range(2, 16) if n not in stuns}))
    draft = Draft(current_rules(), MINE)
    assert suggested(ask(coach, draft, mine, group="top"))[0] == sid(31)
    best = ask(coach, draft, mine, group="top", playstyles=CONTROL).suggestions[0]
    assert best.hero == sid(30) and best.headline == "Breaks your Control style"


def test_several_styles_count_together(tmp_path):
    mine = roster(*range(1, 23))
    both = {n for n in range(1, 23) if n % 5 in (0, 1)}
    even = {(30, n): (2_000, 0.5, 0.0) for n in range(1, 23)}
    coach = Coach(CATALOG, None, matches(tmp_path, enemies=even | {(30, n): GOOD for n in both}))
    def style_points(*styles):
        judged, _ = coach.about(Situation(Draft(current_rules(), MINE), mine, group="top",
                                          playstyles=frozenset(styles)), sid(30))
        return judged.points(Basis.STYLE)
    alone = style_points(Playstyle.CONTROL)
    assert style_points(Playstyle.CONTROL, Playstyle.TANK_TURN_TWO) == alone + 1


def test_the_final_ban_takes_whom_the_style_can_least_live_with(tmp_path):
    """Of two equal ones the one who beats the heroes the style rests on."""
    coach = Coach(CATALOG, None, matches(tmp_path, enemies={
        (12, 1): GOOD, (12, 6): GOOD, (13, 3): GOOD, (13, 8): GOOD}))
    draft = drafted(THEIRS, picks=(12, 1, 6, 13, 14, 3, 8, 17, 18, 23))
    plain = {s.hero: s for s in ask(coach, draft, group="top").suggestions}
    assert plain[sid(12)].total == plain[sid(13)].total
    styled = ask(coach, draft, group="top", playstyles=CONTROL).suggestions
    assert styled[0].hero == sid(12) and styled[0].total == plain[sid(12)].total + 3
    assert "rests on Sample Hero 01 and Sample Hero 06" in next(
        r.text for r in styled[0].reasons if r.basis is Basis.STYLE)


def test_a_hero_of_the_style_who_loses_stays_behind_and_says_so(tmp_path):
    coach = Coach(CATALOG, None, matches(tmp_path, enemies={(11, 2): (2_000, 0.475, -0.045)}))
    judged, _ = coach.about(Situation(drafted(THEIRS, picks=(2,)), EVERYBODY, group="top",
                                      playstyles=CONTROL), sid(11))
    assert judged.points(Basis.STYLE) == 0
    assert judged.headline == "Fits your playstyle, but not against this team"
    assert "counts nothing" in next(r.text for r in judged.reasons if r.basis is Basis.STYLE)


# Battle rules and Warfare Rules

@pytest.mark.parametrize("counted", [False, True])
def test_a_weak_element_is_a_small_risk_that_is_never_counted_twice(counted, tmp_path):
    fire, earth = "Fire", "Earth"
    catalog = replace(CATALOG, heroes=tuple(
        replace(h, element={sid(2): fire, sid(11): earth}.get(h.id, h.element))
        for h in CATALOG.heroes))
    stats = matches(tmp_path, enemies={(11, 2): (2_000, 0.5, 0.0)} if counted else {})
    judged, _ = Coach(catalog, None, stats).about(
        Situation(drafted(THEIRS, picks=(2,)), EVERYBODY, group="top"), sid(11))
    (risk,) = [r for r in judged.risks if "Weak element" in r.text]
    assert risk.points == (0 if counted else -1)
    assert risk.brief == "Weak element against Sample Hero 02"


def under(draft, wording):
    """The draft as a match in Champion with this Warfare Rule."""
    return replace(draft, league="champion", warfare=WarfareRule("Sample Rule", wording).shown)


RESISTANCE = "Increases Effect Resistance by 30%."


def test_a_warfare_rule_the_app_does_not_know_changes_nothing_and_that_is_said():
    coach = Coach(CATALOG, library(reviewed("counter-a", (3,), (2,))))
    draft = replace(drafted(THEIRS, picks=(2,)), league="champion")
    plain, ruled = ask(coach, draft), ask(coach, under(draft, "Everybody sings."))
    assert ruled.suggestions == plain.suggestions
    assert any("counts nothing" in note.text for note in ruled.notes)
    assert "Warfare Rules" in ruled.notes[-1].text


def test_a_warfare_rule_counts_for_picks_and_bans_and_never_supports():
    """More Effect Resistance for all: whoever stuns is worth less, on either side."""
    coach = Coach(CATALOG, library(reviewed("counter-a", (3,), (2,))))
    for draft in (drafted(THEIRS, picks=(2,)), Draft(current_rules(), MINE),
                  drafted(THEIRS, picks=(11, 1, 5, 8, 12, 3, 13, 14, 17, 18))):
        judged, _ = coach.about(Situation(under(draft, RESISTANCE), EVERYBODY), sid(11))
        (risk,) = [r for r in judged.risks if r.basis is Basis.WARFARE]
        assert risk.points == -2 and "resisted more often" in risk.text and risk.why
        assert "Derived from the rule's words" in risk.watch[0] and not judged.supported
        below, _ = coach.about(Situation(replace(under(draft, RESISTANCE), league="master"),
                                         EVERYBODY), sid(11))
        assert below.points(Basis.WARFARE) == 0  # there is no such rule below Champion
    said = [note.text for note in ask(coach, under(drafted(), RESISTANCE)).notes]
    assert any("Sample Rule" in text and "Derived" in text for text in said)
    assert "Warfare Rules" not in said[-1]


def test_a_warfare_rule_moves_the_worth_of_a_style_and_says_so():
    coach = Coach(CATALOG, library(reviewed("counter-a", (3,), (2,))))
    draft = under(drafted(THEIRS, picks=(2,)), RESISTANCE)
    judged, _ = coach.about(Situation(draft, EVERYBODY, playstyles=CONTROL), sid(11))
    assert judged.points(Basis.STYLE) == 2
    assert "under this Warfare Rule" in next(
        r.text for r in judged.reasons if r.basis is Basis.STYLE)
    notes = [note.text for note in ask(coach, draft, playstyles=CONTROL).notes]
    assert any(text.startswith("It works against Control") for text in notes)
