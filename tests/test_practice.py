"""The invented opponent of a practice draft, without any screen. Invented heroes only."""

import pytest

import coach_world as world
from draftiqe7.draft import practice
from draftiqe7.draft.choices import next_target
from draftiqe7.draft.rules import current_rules
from draftiqe7.draft.state import Action, Draft, Kind, Severity, Side
from draftiqe7.roster import Readiness, RosterEntry
from draftiqe7.stats.book import StatsBook
from draftiqe7.stats.store import StatsStore
from stats_samples import TODAY, counted, rates, sid

HEROES = tuple(hero.id for hero in world.CATALOG.heroes)


def played(first, seed, league="champion", figures=practice.Figures(), mine=lambda legal: legal[0]):
    """A whole draft: the opponent against a player who takes the first legal hero."""
    draft = Draft(current_rules(), first, league)
    opponent = practice.Opponent(HEROES, figures, seed)
    while (target := next_target(draft)) is not None:
        if target.side is Side.THEIRS:
            step = opponent.step(draft)
        else:
            pool = draft.picks(Side.THEIRS) if target.kind is Kind.FINAL_BAN else HEROES
            step = Action(target.kind, Side.MINE,
                          mine(draft.legal(target.kind, Side.MINE, pool)))
        assert not [p for p in draft.check(step) if p.severity is not Severity.NOTE], step
        draft = draft.add(step)
    return draft


@pytest.mark.parametrize("first", list(Side))
@pytest.mark.parametrize("league", ["champion", "gold", None])
def test_whole_drafts_never_break_a_rule(first, league):
    for seed in range(8):
        draft = played(first, seed, league)
        assert draft.finished and not [p for _, p in draft.problems()
                                       if p.severity is not Severity.NOTE]
        assert len(draft.picks(Side.THEIRS)) == draft.rules.team_size
        banned = draft.chosen(Kind.FINAL_BAN, Side.THEIRS)
        assert banned and not set(banned) & set(draft.protected(Side.MINE))


def test_it_varies_with_the_seed_and_repeats_with_the_same_one():
    assert len({played(Side.MINE, seed).actions for seed in range(6)}) > 1
    assert played(Side.THEIRS, 3).actions == played(Side.THEIRS, 3).actions


def test_it_takes_what_the_figures_say_is_taken():
    liked = HEROES[-6:]
    figures = practice.Figures({h: 1.0 for h in liked}, {liked[0]: 1.0, liked[1]: 1.0}, {},
                               "top players")
    draft = played(Side.MINE, 1, figures=figures)
    theirs = draft.picks(Side.THEIRS)
    assert set(draft.chosen(Kind.PRE_BAN, Side.THEIRS)) == set(liked[:2])
    assert len(set(theirs) & set(liked)) >= 3


def test_the_ban_is_the_often_banned_hero_but_never_the_protected_one():
    start = Draft(current_rules(), Side.MINE, "champion")
    mine = []
    draft = played(Side.MINE, 2)
    mine = draft.picks(Side.MINE)
    before = draft
    while before.chosen(Kind.FINAL_BAN, Side.THEIRS):
        before = before.undo()
    protected = before.protected(Side.MINE)[0]
    wanted = next(h for h in mine if h != protected)
    figures = practice.Figures(ban={protected: 1.0, wanted: 0.5}, whose="top players")
    assert practice.Opponent(HEROES, figures).choose(before, Kind.FINAL_BAN) == wanted
    assert start.actions == ()


def test_without_figures_it_says_that_it_knows_none():
    assert "No match figures" in practice.figures_of(None, "gold").words
    assert "top players" in practice.Figures({"sample:1": 1.0}, whose="top players").words


def test_undo_takes_back_the_players_step_with_the_answer_to_it():
    draft = Draft(current_rules(), Side.MINE, "champion")
    opponent = practice.Opponent(HEROES, seed=5)
    assert not practice.can_take_back(draft)
    for hero in HEROES[-2:]:
        draft = draft.add(Action(Kind.PRE_BAN, Side.MINE, hero))
    while step := opponent.step(draft):
        draft = draft.add(step)
    back = practice.take_back(draft)
    assert back.actions == draft.actions[:1]
    only_theirs = Draft(current_rules(), Side.THEIRS).add(
        Action(Kind.PICK, Side.THEIRS, HEROES[0]))
    assert practice.take_back(only_theirs) is only_theirs


def test_how_many_ready_heroes_are_missing_and_who_counts_as_owned():
    roster = {"sample:1": RosterEntry("sample:1", Readiness.READY),
              "sample:2": RosterEntry("sample:2", Readiness.BUILT),
              "sample:3": RosterEntry("sample:3", Readiness.PLANNED),
              "sample:4": RosterEntry("sample:4", Readiness.READY, unavailable=True)}
    assert practice.missing_ready(roster, HEROES, 5) == 4
    assert practice.missing_ready(roster, HEROES, 5, include_built=True) == 3
    assert set(practice.all_owned(roster)) == {"sample:1", "sample:2", "sample:3"}


def test_figures_come_from_the_league_and_what_it_lacks_from_the_top_players(tmp_path):
    store = StatsStore(tmp_path)
    store.save((counted(), rates("gold")))
    figures = practice.figures_of(StatsBook(store, lambda: TODAY), "gold")
    assert set(figures.pick) == {sid(1), sid(2), sid(9)}  # Gold's own
    assert sid(3) in figures.preban  # no league publishes pre-bans
    assert figures.whose == "Gold players and top players"
    late = StatsBook(store, lambda: TODAY.replace(year=TODAY.year + 1))
    assert "older figures" in practice.figures_of(late, None).words
