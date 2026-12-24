import json
from dataclasses import replace

from draftiqe7.catalog import HeroIndex
from draftiqe7.draft.choices import Target, choices, next_target
from draftiqe7.draft.report import describe
from draftiqe7.draft.rules import load_rules
from draftiqe7.draft.state import Action, Draft, Kind, Side
from draftiqe7.models.hero import parse_catalog
from draftiqe7.roster import Readiness, RosterEntry
from hero_datasets import dataset, hero

MINE, THEIRS = Side.MINE, Side.THEIRS
NAMES = ["Alpha", "Beta", "Alpha Beta", "Gamma", "Dalpha", "Delta", "Epsilon", "Zeta", "Eta",
         "Theta", "Iota", "Kappa", "Lambda", "Mu", "Nu", "Xi"]
CATALOG = parse_catalog(dataset(*(hero(n) for n in range(len(NAMES)))), approved=frozenset())
CATALOG = replace(CATALOG, heroes=tuple(
    replace(h, name=NAMES[int(h.id.removeprefix("sample:"))]) for h in CATALOG.heroes))
INDEX = HeroIndex(CATALOG)
IDS = {h.name: h.id for h in CATALOG.heroes}
RULES = load_rules()["2026-12-23.2"]  # official, but none confirmed: everything can be entered


def shown(draft, target, text="", roster=None, built=False):
    return [(c.hero.name, c.remark)
            for c in choices(draft, target, INDEX, text, roster or {}, built)]


def entered(*steps, first=MINE):
    draft = Draft(RULES, first)
    for kind, side, name in steps:
        draft = draft.add(Action(kind, side, IDS[name]))
    return draft


def full():
    draft = Draft(RULES, MINE)
    for hero_id in IDS.values():
        target = next_target(draft)
        if target is None or target.kind is Kind.FINAL_BAN:
            break
        draft = draft.add(Action(target.kind, target.side, hero_id))
    return draft


def test_exact_and_beginning_names_come_first():
    found = shown(Draft(RULES, MINE), Target(Kind.PRE_BAN, MINE), "alpha")
    assert [name for name, _ in found] == ["Alpha", "Alpha Beta", "Dalpha"]
    found = shown(Draft(RULES, MINE), Target(Kind.PRE_BAN, MINE), "BETA")
    assert [name for name, _ in found] == ["Beta", "Alpha Beta"]


def test_own_pick_lists_ready_heroes_first_and_says_why_not():
    roster = {IDS[name]: entry for name, entry in {
        "Gamma": RosterEntry(IDS["Gamma"], Readiness.READY),
        "Delta": RosterEntry(IDS["Delta"], Readiness.READY, unavailable=True),
        "Zeta": RosterEntry(IDS["Zeta"], Readiness.BUILT)}.items()}
    draft, target = Draft(RULES, MINE), Target(Kind.PICK, MINE)
    found = dict(shown(draft, target, roster=roster))
    assert next(iter(found)) == "Gamma" and found["Gamma"] == ""
    assert (found["Delta"], found["Zeta"], found["Mu"]) == ("Unavailable", "Not ready", "Not owned")
    assert dict(shown(draft, target, roster=roster, built=True))["Zeta"] == ""
    # The opponent's heroes have nothing to do with the player's roster.
    assert {remark for _, remark in shown(draft, Target(Kind.PICK, THEIRS), roster=roster)} == {""}


def test_heroes_against_the_rules_come_last_and_impossible_ones_not_at_all():
    draft = entered((Kind.PRE_BAN, MINE, "Alpha"), (Kind.PICK, MINE, "Beta"))
    found = shown(draft, Target(Kind.PICK, THEIRS))
    assert found[-2:] == [("Alpha", "Against the rules"), ("Beta", "Against the rules")]
    names = [name for name, _ in shown(draft, Target(Kind.PICK, MINE))]
    assert "Beta" not in names


def test_playing_out_of_turn_does_not_mark_every_hero():
    draft = entered((Kind.PRE_BAN, MINE, "Alpha"))
    found = shown(draft, Target(Kind.PICK, THEIRS))
    assert {remark for name, remark in found if name != "Alpha"} == {""}


def test_final_ban_offers_only_the_other_sides_picks():
    draft = full()
    target = next_target(draft)
    assert target == Target(Kind.FINAL_BAN, MINE)
    found = shown(draft, target)
    assert {IDS[name] for name, _ in found} == set(draft.picks(THEIRS))
    assert IDS[found[-1][0]] == draft.picks(THEIRS)[2] and found[-1][1] == "Protected"
    draft = draft.add(Action(Kind.FINAL_BAN, MINE, draft.picks(THEIRS)[0]))
    assert next_target(draft) == Target(Kind.FINAL_BAN, THEIRS)


def test_pre_bans_go_to_the_player_first():
    draft, sides = Draft(RULES, THEIRS), []
    for name in NAMES[:4]:
        sides.append(next_target(draft).side)
        draft = draft.add(Action(Kind.PRE_BAN, sides[-1], IDS[name]))
    assert sides == [MINE, MINE, THEIRS, THEIRS]
    assert next_target(draft) == Target(Kind.PICK, THEIRS)


def test_correcting_offers_every_hero():
    draft = entered((Kind.PRE_BAN, MINE, "Alpha"))
    assert len(shown(draft, Target(Kind.PRE_BAN, MINE, 0))) == len(NAMES)
    assert shown(draft, None) == []


def test_swapping_who_is_first_moves_picks_but_not_pre_bans():
    draft = full()
    other = draft.swap_first()
    assert other.first is THEIRS and not other.problems()
    assert (other.picks(MINE), other.picks(THEIRS)) == (draft.picks(THEIRS), draft.picks(MINE))
    assert other.chosen(Kind.PRE_BAN, MINE) == draft.chosen(Kind.PRE_BAN, MINE)
    assert other.swap_first() == draft
    assert draft.undo().swap_first().redo() == other


def test_naming_another_own_pick_swaps_the_two():
    draft = full()
    place = [a.hero for a in draft.actions].index(draft.picks(MINE)[2])
    first, _, third = draft.picks(MINE)[:3]
    changed = draft.correct(place, first)
    assert changed.picks(MINE)[:3] == (third, draft.picks(MINE)[1], first)
    assert not changed.problems()


def test_removing_a_step():
    draft = entered((Kind.PRE_BAN, MINE, "Alpha"), (Kind.PRE_BAN, THEIRS, "Beta"),
                    (Kind.PICK, MINE, "Gamma"))
    changed = draft.remove(0)
    assert [a.hero for a in changed.actions] == [IDS["Beta"], IDS["Gamma"]]


def test_report_names_steps_and_problems_and_can_be_replayed():
    draft = entered((Kind.PRE_BAN, THEIRS, "Alpha"), (Kind.PICK, MINE, "Alpha"))
    text = describe(replace(draft, league="gold"), {v: k for k, v in IDS.items()}.get)
    assert "1. Opponent, pre-ban: Alpha (sample:0)" in text
    assert "league: gold" in text and "Step 2: That hero was pre-banned." in text
    saved = json.loads(text.strip().splitlines()[-1])
    assert Draft.from_dict(saved, {RULES.version: RULES}).actions == draft.actions
