"""New kinds of passives, asked of the facts of the skills. All heroes are invented."""

from dataclasses import replace

import pytest

from coach_world import MINE, ask, drafted, matches, roster
from draftiqe7.coach import passives
from draftiqe7.coach.arena import Arena
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.interplay import Interplay
from draftiqe7.coach.model import Basis
from stats_samples import sid
from test_coach_fight import one, world

COMES_BACK = "Upon dying, revives with 40% Health."
REVIVES = "Revives a dead ally."
NO_REVIVAL = "All Heroes cannot revive."
STUNG = "After suffering an attack that targets all allies, activates Sample Wave."
ALL = "Attacks all enemies."


def said(function, text):
    return [reaction.text for reaction in function(one(text))]


@pytest.mark.parametrize(("text", "line"), [
    ("After being attacked, when the caster has a debuff, activates Sample Wave.",
     "Hits can set off {enemy}."),
    (COMES_BACK, "{enemy} comes back to life after its first death."),
    ("When evading, counterattacks.", "{enemy} counterattacks when it evades a hit."),
    ("When the caster suffers a critical hit, counterattacks.",
     "{enemy} counterattacks after a Critical Hit."),
    ("At the moment the caster is attacked, burns the attacker for 1 turn.",
     "Whoever attacks {enemy} can suffer Burn."),
    ("When attacked, reflects 15% of the damage suffered to the attacker.",
     "{enemy} can hurt whoever attacks it."),
])
def test_why_a_hero_is_better_left_alone(text, line):
    assert said(passives.when_attacked, text) == [line]


@pytest.mark.parametrize(("text", "line"), [
    ("Decreases the amount of Focus gained by the enemy by 110%.",
     "{mine} gains no Focus while {enemy} is there."),
    ("At the end of the turn, dispels immortality from all enemies.",
     "{enemy} dispels Immortality from {mine}."),
    ("When Combat Readiness of an enemy is decreased, gains 5 Focus.",
     "Taking Combat Readiness away with {mine} helps {enemy}."),
    ("When someone uses a Soulburn, increases Combat Readiness of the caster by 15%.",
     "A Soulburn gives {enemy} Combat Readiness."),
    ("When an ally except for the caster is attacked, has a 15% chance to counterattack.",
     "An attack on its team can set off {enemy}."),
    ("When the caster is granted Sample Luck, enemy Heroes cannot counterattack.",
     "{enemy} can keep {mine} from counterattacking."),
])
def test_what_my_heroes_set_off_or_lose(text, line):
    assert said(passives.set_off, text) == [line]


def test_what_a_dispelled_effect_brings_the_opponent_is_said_before_the_dispel():
    both = ("At the end of the turn, dispels immortality from all enemies. At the end of someone's "
            "turn, when the enemy is granted immortality, increases Combat Readiness of the caster "
            "by 45%.")
    assert said(passives.set_off, both) == [
        "Immortality from {mine} gives {enemy} Combat Readiness.",
        "{enemy} dispels Immortality from {mine}."]


@pytest.mark.parametrize("text", [
    "When an ally uses a Soulburn, increases Combat Readiness of the caster by 15%.",  # not mine
    "When an ally is attacked, decreases damage suffered by 15%.",  # that sets nothing off
    "When using Soulburn, grants an extra turn.",  # its own
    "On the caster's turn, decreases Combat Readiness increase effects of all Heroes by 100%.",
])
def test_what_nearly_looks_like_it(text):
    assert said(passives.set_off, text) == []


def test_a_skill_with_an_unread_part_attacks_nobody_only_if_the_enhancements_say_so():
    hero = one("Grants all allies a barrier. Teaches a cat to juggle.")
    assert passives.skill_without_attack(hero) == 0
    for line, slot in (("+5% barrier strength", 2), ("+5% damage dealt", 0)):
        known = replace(hero, skills=(hero.skills[0], replace(
            hero.skills[1], enhancements=(line,))))
        assert passives.skill_without_attack(known) == slot
    attacks = one("Grants all allies a barrier. Attacks all enemies with a juggling chance.")
    known = replace(attacks, skills=(attacks.skills[0], replace(
        attacks.skills[1], enhancements=("+5% barrier strength",))))
    assert passives.skill_without_attack(known) == 0


def test_who_only_comes_back_itself_revives_nobody():
    """Found with real heroes: they were called able to revive others."""
    itself, others = one(COMES_BACK), one(REVIVES)
    assert (passives.revives(itself), passives.comes_back(itself)) == (False, True)
    assert (passives.revives(others), passives.comes_back(others)) == (True, False)
    arena = Arena.of(Coach(world({1: COMES_BACK})))
    assert not arena.answered([sid(1)], [sid(2)])
    heroes = {hero.id: hero for hero in world({1: NO_REVIVAL, 2: COMES_BACK}).heroes}
    link = Interplay(heroes, lambda hero: frozenset()).reacts(sid(1), sid(2))
    assert "cannot come back to life" in link.text and link.points == 2


def ban_reasons(coach, pool, hero, **changes):
    advice = ask(coach, drafted(MINE, bans=()), roster(*pool), **changes)
    judged = next(s for s in advice.suggestions if s.hero == sid(hero))
    return [reason for reason in judged.reasons if reason.basis is Basis.SKILLS]


def test_a_passive_that_many_of_my_heroes_set_off_is_a_reason_for_a_pre_ban(tmp_path):
    pool = range(11, 31)
    good = {(1, n): (4_000, 0.58, 0.06) for n in range(11, 17)}  # so it is suggested at all
    good |= {(b, a): (n, 1 - won, -gap) for (a, b), (n, won, gap) in good.items()}
    stats = matches(tmp_path, enemies=good)
    many = world({1: STUNG, **{n: ALL for n in range(17, 29)}})
    [reason] = ban_reasons(Coach(many, None, stats), pool, 1, group="top")
    assert reason.points == 2 and "12 of your 14 ready heroes" in reason.text
    assert STUNG in reason.why and sid(11) not in reason.heroes  # its matches say it already
    few = world({1: STUNG, 17: ALL, 18: ALL})
    assert not ban_reasons(Coach(few, None, stats), pool, 1, group="top")


def test_a_few_ready_heroes_say_nothing_about_a_pre_ban(tmp_path):
    good = {(1, 11): (4_000, 0.58, 0.06), (11, 1): (4_000, 0.42, -0.06)}
    texts = {1: STUNG, **{n: ALL for n in range(11, 17)}}
    coach = Coach(world(texts), None, matches(tmp_path, enemies=good))
    assert not ban_reasons(coach, range(11, 17), 1, group="top")
