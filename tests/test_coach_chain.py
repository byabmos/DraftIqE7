"""Who moves after whom. All heroes and sources are invented; only the wording follows the game."""

import json
from dataclasses import replace

import pytest

from coach_world import EVERYBODY, MINE, THEIRS, ask, drafted, matches
from draftiqe7.coach.board import Does
from draftiqe7.coach.chain import (
    Known,
    after,
    begins_first,
    begun,
    opening,
    sequence,
    told,
)
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import Basis, Situation, Spot
from draftiqe7.coach.pairs import Chains, Kind
from draftiqe7.knowledge.entries import KnowledgeError
from draftiqe7.knowledge.openings import Openings, load_openings, parse_openings, shipped
from draftiqe7.models.hero import Skill
from stats_samples import sid
from test_coach_fight import fight, world

# One hero takes Combat Readiness away, another lives on that.
PUSHES_BACK = "Attacks the enemy, before decreasing Combat Readiness by 40%."
PUSHES_ALL_BACK = "Attacks all enemies, decreasing Combat Readiness by 15%."
FILLED = ("Starts the first battle with 60 Fighting Spirit. When Combat Readiness of an enemy is "
          "decreased, gains Fighting Spirit equal to the amount of Combat Readiness reduced, and "
          "at the end of a turn, when Fighting Spirit is full, consumes all Fighting Spirit, "
          "increasing Combat Readiness of the caster by 100% and granting possession for 2 turns.")
AGAIN = ("Attacks all enemies. When the caster is granted possession, grants an extra turn.")
NO_PUSH = "Decreases Combat Readiness increase effects of all Heroes by 100%."
NO_SPIRIT = "Decreases the amount of Fighting Spirit gained by the enemy by 100%."
HALF = "Decreases the amount of resources gained by the enemy by 50%."
STEADY = "Unaffected by Combat Readiness increase and decrease effects."
PLAIN = Skill(1, "Sample Strike", "Attacks the enemy.")


def hero(number, *skills):
    """An invented hero with these skills from slot 2 on, as (text, cooldown or None: passive)."""
    return replace(world().heroes[number - 1], skills=(PLAIN, *(
        Skill(slot, f"Sample Skill {slot}", text, passive=turns is None, cooldown=turns)
        for slot, (text, turns) in enumerate(skills, 2))))


def test_the_proof_case_is_counted_from_the_facts_alone():
    """60 to start with and 40 taken make 100: full, so it acts right after."""
    first, second = hero(1, (PUSHES_BACK, 6)), hero(2, (FILLED, None), (AGAIN, 5))
    steps = [step for step in after(first.id, 2, (first, second)) if step.hero == second.id]
    assert [(step.does, step.amount) for step in steps] == [(Does.FILLS, 100), (Does.ACTS, 100)]
    assert all(step.lands and not step.needs for step in steps)  # it can be resisted
    turns = sequence((first, second)).turns
    assert [(turn.hero, turn.slot, turn.extra) for turn in turns] == [
        (first.id, 2, False), (second.id, 3, True)]
    names = {first.id: "Sample A", second.id: "Sample B"}
    assert told(sequence((first, second)), names.get) == (
        "If skill 2 of Sample A lands, Sample B acts right after: skill 3 and an Extra Turn.")


@pytest.mark.parametrize("rule, own, enemy", [
    (NO_PUSH, True, True), (NO_SPIRIT, False, True), (HALF, False, True)])
def test_whoever_forbids_a_part_of_it_stops_it(rule, own, enemy):
    first, second = hero(1, (PUSHES_BACK, 6)), hero(2, (FILLED, None), (AGAIN, 5))
    other = hero(3, (rule, None))
    assert (sequence((first, second, other)) is None) == own
    assert (sequence((first, second), (other,)) is None) == enemy


def test_who_cannot_lose_combat_readiness_feeds_nobody():
    first, second = hero(1, (PUSHES_BACK, 6)), hero(2, (FILLED, None))
    steady = tuple(hero(n, (STEADY, None)) for n in (11, 12, 13, 14))
    assert sequence((first, second), steady) is None
    assert sequence((first, second), (*steady[:3], hero(14, ("Attacks the enemy.", 3))))


def test_what_is_enough_only_for_several_hit_is_a_can():
    """15 of one enemy are too little; whether each one counts is not said."""
    first, second = hero(1, (PUSHES_ALL_BACK, 6)), hero(2, (FILLED, None))
    [full] = [step for step in after(first.id, 2, (first, second)) if step.does is Does.FILLS]
    assert full.every and not full.sure
    assert "can act right after" in told(sequence((first, second)), str)


def test_a_chain_of_several_steps():
    """The skill attacks nobody and gives vigor; that sets off a kick, and with vigor a turn."""
    gives = hero(1, ("Grants vigor to all allies for 2 turns.", 4))
    waits = hero(2, ("After an ally uses a non-attack skill, activates Sample Kick on the enemy "
                     "with the highest Defense. Sample Kick: Attacks the enemy by leaping forward. "
                     "When the caster is granted vigor, grants an extra turn.", None))
    does = [step.does for step in after(gives.id, 2, (gives, waits)) if step.hero == waits.id]
    assert does == [Does.ATTACKS, Does.EXTRA_TURN]
    without = hero(1, ("Grants immunity to all allies for 2 turns.", 4))
    does = [step.does for step in after(without.id, 2, (without, waits))]
    assert Does.EXTRA_TURN not in does


def test_chance_stays_chance():
    first = hero(1, ("Attacks all enemies.", 3))
    lucky = hero(2, ("After an ally uses an attack that targets all enemies, has a 35% chance to "
                     "increase Combat Readiness of the caster by 100%.", None))
    [step] = [step for step in after(first.id, 2, (first, lucky)) if step.hero == lucky.id]
    assert step.chance == 35 and not step.sure
    assert sequence((first, lucky)) is None


def test_a_combat_readiness_an_enemy_waits_for_is_seen_too():
    push = hero(1, ("Increases Combat Readiness of all allies by 20%.", 4))
    other = hero(9, ("When Combat Readiness of an enemy increases during battle, increases Combat "
                     "Readiness of the caster by 50% of the amount of Combat Readiness increased.",
                     None))
    [step] = [step for step in after(push.id, 2, (push,), (other,)) if step.hero == other.id]
    assert step.does is Does.CLOSER and step.amount == 10


# How a hero begins

def slots(found):
    return [(step.slot, step.known) for step in found.steps]


def test_a_skill_with_an_extra_turn_comes_before_the_other_one():
    found = opening(hero(1, ("Grants an extra turn to the caster.", 3),
                         ("Attacks all enemies.", 5)))
    assert slots(found) == [(2, Known.TEXT), (3, Known.ONLY)] and found.steps[0].extra
    assert begun(found) == "It begins with skill 2 and an Extra Turn, then skill 3."


def test_what_brings_the_state_another_skill_asks_for_comes_first():
    found = opening(hero(1, ("Grants immortality to the caster for 2 turns.", 3), (
        "Attacks all enemies. When the caster is granted immortality, ignores Effect Resistance.",
        5)))
    assert slots(found)[0] == (2, Known.TEXT)


def test_what_nothing_decides_stays_open():
    two = opening(hero(1, ("Attacks the enemy.", 3), ("Attacks all enemies.", 5)))
    assert not two.steps and "skills 2 and 3 comes first" in two.open and not begun(two)
    late = opening(hero(1, ("Attacks the enemy.", None), (
        "Attacks all enemies. Begins the first battle with a full skill cooldown count.", 5)))
    assert not late.steps and "starts on cooldown, unless its gear" in late.open


def test_a_skill_without_a_cooldown_is_never_ready_unless_its_cost_is_known():
    """The hero data has no cooldown for skills that cost Focus or Fighting Spirit."""
    waits = hero(1, ("At the start of the first battle, gains 50 Fighting Spirit.", None),
                 ("Attacks all enemies.", 0))
    assert not opening(waits).steps and "what skill 3 costs is not known" in opening(waits).open
    dear, cheap = (Openings(costs=parse_openings(file_of(costs=[
        cost(waits.id, amount, "a", "b")])).costs) for amount in (75, 50))
    assert "skill 3 costs 75 Fighting Spirit" in opening(waits, known=dear).open
    assert slots(opening(waits, known=cheap)) == [(3, Known.ONLY)]
    heard = parse_openings(file_of(costs=[cost(waits.id, 50, "a")]))
    assert not opening(waits, known=heard).steps
    assert "one source says" in opening(waits, known=heard).open


def test_a_soulburn_begins_only_where_there_is_soul():
    burns = replace(hero(1, ("Attacks the enemy.", 5)), skills=(
        PLAIN, Skill(2, "Sample", "Attacks the enemy.", passive=False, cooldown=5,
                     soulburn="Grants an extra turn. (-10 souls)")))
    assert not opening(burns).steps[0].soulburn  # nobody has any at the start
    assert opening(burns, soul=10).steps[0].soulburn  # by a Warfare Rule
    free = replace(burns, skills=(*burns.skills, Skill(
        3, "Sample Will", "When using Soulburn, if Health exceeds 51%, consumes 51% Health "
        "instead of Soul, and grants an extra turn.", passive=True)))
    assert opening(free).steps[0].soulburn
    assert not opening(free, soul=None).steps[0].soulburn  # the Arena knows none


def test_what_several_sources_say_comes_first_and_one_only_fills_a_gap():
    order = {"order": ["S1", "S3"], "when": "always", "why": "Sample reason."}
    clear = hero(1, ("Grants an extra turn to the caster.", 3), ("Attacks all enemies.", 5))
    unclear = hero(1, ("Attacks the enemy.", 3), ("Attacks all enemies.", 5))
    one, two = (parse_openings(file_of(openings=[
        {"hero": clear.id, **order, "sources": [source(site) for site in sites]}]))
        for sites in ("a", "ab"))
    assert slots(opening(clear, known=two)) == [(1, Known.REVIEWED), (3, Known.REVIEWED)]
    assert slots(opening(clear, known=one))[0] == (2, Known.TEXT)
    assert slots(opening(unclear, known=one))[0] == (1, Known.REPORTED)
    assert "one source says" in begun(opening(unclear, known=one))


def test_an_opening_for_one_case_is_told_and_replaces_nothing():
    unclear = hero(1, ("Attacks the enemy.", 3), ("Attacks all enemies.", 5))
    known = parse_openings(file_of(openings=[{
        "hero": unclear.id, "order": ["S3"], "when": "with a sample set", "why": "Sample reason.",
        "sources": [source("a")]}]))
    found = opening(unclear, known=known)
    assert not found.steps and "with a sample set, one source says" in found.open


# The file

def source(site):
    return {"name": "Sample", "url": f"https://{site}.example/page", "seen": "2026-12-25"}


def cost(hero_id, amount, *sites):
    return {"hero": hero_id, "slot": 3, "resource": "Fighting Spirit", "amount": amount,
            "sources": [source(site) for site in sites]}


def file_of(openings=(), costs=()):
    return {"format": 1, "openings": list(openings), "costs": list(costs)}


@pytest.mark.parametrize("change", [
    {"slot": 4}, {"slot": True}, {"resource": "Sample"}, {"amount": 0}, {"amount": 101},
    {"resource": None}, {"sources": []}, {"sources": [{**source("a"), "url": "http://a.example"}]},
    {"hero": "nobody"}, {"more": 1}])
def test_a_wrong_cost_is_refused(change):
    parse_openings(file_of(costs=[cost(sid(1), 50, "a")]))
    with pytest.raises(KnowledgeError):
        parse_openings(file_of(costs=[{**cost(sid(1), 50, "a"), **change}]))


@pytest.mark.parametrize("change", [
    {"order": []}, {"order": ["S4"]}, {"order": ["S3BB"]}, {"order": "S3"}, {"when": ""},
    {"why": 3}, {"why": "x" * 301}])
def test_a_wrong_opening_is_refused(change):
    right = {"hero": sid(1), "order": ["S1B", "S3"], "when": "always", "why": "Sample reason.",
             "sources": [source("a")]}
    assert parse_openings(file_of(openings=[right])).of(sid(1)).order == ((1, True), (3, False))
    with pytest.raises(KnowledgeError):
        parse_openings(file_of(openings=[{**right, **change}]))
    with pytest.raises(KnowledgeError):
        parse_openings(file_of(openings=[right, right]))


def test_a_broken_file_is_refused_whole(tmp_path):
    path = tmp_path / "openings.json"
    for text in ("[", "[]", json.dumps({**file_of(), "format": 2}), "[" * 100_000):
        path.write_text(text, encoding="utf-8")
        with pytest.raises(KnowledgeError):
            load_openings(path)


def test_the_file_the_app_brings_can_be_read():
    assert load_openings() == shipped()
    assert all(found.sources for found in (*shipped().openings, *shipped().costs))


# Two of one team

def chains(*heroes, hits=True):
    return Chains({one.id: one for one in heroes}, lambda _: hits)


def test_what_a_hero_gets_beside_anybody_is_no_link():
    any_attack = hero(2, ("After an ally attacks, activates Sample Wave. Sample Wave: Attacks "
                          "all enemies.", None))
    own_barrier = ("After an enemy uses a skill, when granted a barrier, activates Sample Storm. "
                   "Sample Storm: Attacks all enemies.")
    first = hero(1, ("Attacks all enemies, before granting a barrier to all allies for 2 "
                     "turns.", 5))
    assert chains(first, any_attack).between(first.id, any_attack.id) is None
    waits = hero(3, (own_barrier, None))
    assert chains(first, waits).between(first.id, waits.id).kind is Kind.SETS_OFF
    helps_itself = hero(3, (own_barrier, None), ("Grants a barrier to the caster for 2 turns.", 4))
    assert chains(first, helps_itself).between(first.id, helps_itself.id) is None


def test_what_a_hero_gives_when_the_fight_begins_is_no_skill_it_uses():
    first = hero(1, ("At the start of battle, grants a barrier to all allies for 2 turns.", None),
                 ("Attacks the enemy.", 4))
    waits = hero(3, ("After an enemy uses a skill, when granted a barrier, activates Sample Storm. "
                     "Sample Storm: Attacks all enemies.", None))
    found = chains(first, waits).between(first.id, waits.id)
    assert (found.kind, found.slot) == (Kind.SETS_OFF, 0)


def test_a_turn_for_an_ally_of_choice_is_a_link_only_for_who_hits():
    gives = hero(1, ("Increases Combat Readiness of an ally by 100%.", 5))
    other = hero(2, ("Attacks all enemies.", 5))
    assert chains(gives, other).between(gives.id, other.id).kind is Kind.CHOSEN
    assert chains(gives, other, hits=False).between(gives.id, other.id) is None
    steady = hero(2, (STEADY, None))
    assert chains(gives, steady).between(gives.id, steady.id) is None


FOLLOWS = ("At the start of the foremost ally's turn except for the caster, increases Combat "
           "Readiness of the caster by 100%.")
QUICK = "Attacks the enemy, and increases Combat Readiness of the caster by 50%."


def test_who_acts_with_the_foremost_ally_wants_a_quick_one_there():
    quick, slow = hero(1, (QUICK, 2)), hero(3, ("Attacks the enemy.", 2))
    follows = hero(2, (FOLLOWS, None))
    found = chains(quick, slow, follows)
    assert found.between(quick.id, follows.id).kind is Kind.TURNS
    assert found.between(slow.id, follows.id) is None
    places = dict(fight(world({2: FOLLOWS, 3: QUICK})).places)
    assert places[Spot.FRONT].hero == sid(3)
    assert "each of its turns brings Sample Hero 02 one" in places[Spot.FRONT].text


# In the advice

def link(judged):
    return [reason for reason in judged.reasons if reason.basis is Basis.SKILLS]


def test_a_pick_that_acts_right_after_an_ally_says_so():
    coach = Coach(world({1: PUSHES_BACK, 2: FILLED}))
    for pick, ally, plain in ((2, 1, "Moves right after your Sample Hero 01"),
                              (1, 2, "Your Sample Hero 02 moves right after it")):
        [reason] = link(coach.about(
            Situation(drafted(MINE, picks=(ally,)), EVERYBODY), sid(pick))[0])
        assert reason.points == 2 and reason.plain == plain
        assert "fills the Fighting Spirit of Sample Hero 02" in reason.text


def test_a_third_hero_on_either_side_can_end_it():
    found = world({1: PUSHES_BACK, 2: FILLED})
    coach = Coach(replace(found, heroes=(*found.heroes[:4], hero(5, (NO_PUSH, None)),
                                         hero(6, (NO_SPIRIT, None)), *found.heroes[6:])))
    for other in (5, 6):
        judged = coach.about(Situation(drafted(MINE, picks=(1, other)), EVERYBODY), sid(2))[0]
        assert not link(judged)


def test_their_chain_is_a_reason_for_the_ban(tmp_path):
    coach = Coach(world({1: PUSHES_BACK, 3: FILLED}), None, matches(tmp_path))
    advice = ask(coach, drafted(THEIRS, picks=(1, 11, 12, 13, 3, 14, 15, 16, 17, 18)), group="top")
    judged = {one.hero: one for one in advice.suggestions}
    mates = [one for one in (sid(1), sid(3)) if one in judged and link(judged[one])]
    assert mates
    assert link(judged[mates[0]])[0].plain == (
        "Without Sample Hero 01, Sample Hero 03 starts slowly")


def test_the_plan_tells_both_starts():
    own = fight(world({1: PUSHES_BACK, 2: FILLED})).start
    assert "If skill 2 of Sample Hero 01 lands, Sample Hero 02 acts right after." in own
    theirs = fight(world({6: PUSHES_BACK, 7: FILLED}))
    said = [point.text for point in theirs.careful]
    assert "Skill 2 of Sample Hero 06 brings Sample Hero 07 its turn at once." in said


def test_who_starts_ahead_can_be_first_with_less_speed():
    ahead = hero(1, ("At the start of battle, increases Combat Readiness of the caster by 30%.",
                     None))
    other = hero(2, ("Attacks the enemy.", 3))
    assert begins_first((ahead, other), {ahead.id: 200, other.id: 240}) == ahead.id
    assert begins_first((ahead, other), {ahead.id: 200, other.id: 290}) == ""  # too close
    assert begins_first((ahead, other), {ahead.id: 200}) == ""
