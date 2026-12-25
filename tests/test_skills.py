"""Reading skill texts into facts. Every sentence is invented; only its wording follows the game."""

import re
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from draftiqe7.models.hero import Skill, parse_catalog
from draftiqe7.skills.coverage import coverage
from draftiqe7.skills.knows import NOT_YET, knows, words
from draftiqe7.skills.model import ALL, UNKNOWN_CHANCE, Fact, What, When, Who
from draftiqe7.skills.reader import facts, read, reading
from hero_datasets import dataset, hero, install

HERO = parse_catalog(dataset(hero(1))).heroes[0]


def one(*texts, names=(), **changes):
    """A hero with these skill texts, from skill 1 on."""
    return replace(HERO, skills=tuple(
        Skill(slot, dict(names).get(slot, f"Sample {slot}"), text, **changes)
        for slot, text in enumerate(texts, 1)))


def found(text, **changes):
    result = read(one(text, **changes))
    assert not result.unread, result.unread
    return result.facts


def short(text, **changes):
    """What, for whom, and the thing, of each fact."""
    return [(fact.what, fact.who, fact.thing) for fact in found(text, **changes)]


# What is done, to whom, how much, for how long

@pytest.mark.parametrize(("text", "expected"), [
    ("Attacks the enemy with a spoon, with a 40% chance to stun for 2 turns.",
     [dict(what=What.ATTACK, who=Who.ENEMY, chance=None),
      dict(what=What.DEBUFF, who=Who.ENEMY, thing="Stun", chance=40, turns=2)]),
    ("Attacks all enemies with soup, dispelling three buffs before decreasing Defense for 1 turn.",
     [dict(what=What.ATTACK, who=Who.ENEMIES), dict(what=What.STRIP, who=Who.ENEMIES, times=3),
      dict(what=What.DEBUFF, who=Who.ENEMIES, thing="Decreased Defense", turns=1)]),
    ("Dispels all debuffs from all allies before increasing Combat Readiness by 35%.",
     [dict(what=What.CLEANSE, who=Who.ALLIES, times=ALL),
      dict(what=What.PUSH, who=Who.ALLIES, amount=35, percent=True)]),
    ("Attacks all enemies, decreasing Combat Readiness by a random amount between 5% and 45%.",
     [dict(what=What.ATTACK), dict(what=What.PUSH_BACK, who=Who.ENEMIES, amount=5, most=45)]),
    ("Increases Attack by 45%.", [dict(what=What.STAT_UP, thing="Attack", amount=45, turns=None)]),
    ("Increases Attack of all allies for 3 turns.",
     [dict(what=What.BUFF, thing="Increased Attack", who=Who.ALLIES, turns=3)]),
    ("Grants a barrier (proportional to the caster's Defense) to an ally for 2 turns.",
     [dict(what=What.BARRIER, who=Who.ALLY, grows="caster's defense", turns=2)]),
    ("Decreases skill cooldowns by 2 turns.", [dict(what=What.COOLDOWN_DOWN, amount=2)]),
    ("Damage suffered in one attack does not exceed 44% of max Health.",
     [dict(what=What.DAMAGE_CAP, who=Who.SELF, amount=44, percent=True)]),
    ("Attacks the enemy, inflicting up to 12% injuries.",
     [dict(what=What.ATTACK), dict(what=What.INJURY, most=12, percent=True)]),
    ("Has a chance to provoke the enemy for 1 turn.",
     [dict(what=What.DEBUFF, thing="Provoke", chance=UNKNOWN_CHANCE)]),
])
def test_an_action_with_everything_it_says(text, expected):
    result = found(text)
    assert len(result) == len(expected)
    for fact, wanted in zip(result, expected, strict=True):
        assert {key: getattr(fact, key) for key in wanted} == wanted
        assert fact.quote == text and fact.slot == 1


def test_health_and_attack_are_stats_as_well():
    """The two errors of before: "Health" read as healing, "Attack" as an attack."""
    assert short("Grants a barrier to the ally with the lowest Health for 2 turns.") == [
        (What.BARRIER, Who.ALLY_BY_STAT, "")]
    assert short("Inflicts decreased Attack for 2 turns on all enemies.") == [
        (What.DEBUFF, Who.ENEMIES, "Decreased Attack")]
    assert short("Attack increases by 20%.") == [(What.STAT_UP, Who.SELF, "Attack")]


@pytest.mark.parametrize(("text", "who"), [
    # A thing without a name of its own reaches whoever the sentence named before or after it ...
    ("Recovers Health and increases Defense of all allies for 2 turns.", [Who.ALLIES] * 2),
    ("Uses music to recover Health, increase Combat Readiness by 5%, and grant immunity for 2 "
     "turns to all allies.", [Who.ALLIES] * 3),
    ("Heals an ally and the caster, granting stealth for 1 turn.",
     [Who.ALLY, Who.SELF, Who.ALLY, Who.SELF]),
    # ... but never against a statement of its own
    ("Increases Evasion by 35% and increases Evasion of all allies except for the caster by 5%.",
     [Who.SELF, Who.OTHER_ALLIES]),
    ("Heals the target, before increasing Combat Readiness of the caster by 5%.",
     [Who.ALLY, Who.SELF]),
    ("After an ally is attacked, when the ally's Health is 40% or less, grants increased Defense "
     "to the target for 2 turns.", [Who.ALLY]),
    ("Attacks all enemies, dispelling one buff, and increases skill cooldowns of the target with "
     "the highest Attack by 1 turn.", [Who.ENEMIES, Who.ENEMIES, Who.ENEMY_BY_STAT]),
    ("When the enemy is defeated, inflicts stun, and inflicts additional damage "
     "proportional to the caster's Speed on all enemies except for the target.",
     [Who.ENEMY, Who.SOME_ENEMIES]),
])
def test_whom_it_reaches(text, who):
    assert [fact.who for fact in sorted(found(text), key=lambda f: 0)] == who


def test_the_target_of_a_skill_for_an_ally_stays_that_ally():
    result = found("Revives a dead ally. When the target is not dead, grants increased Speed for "
                   "2 turns.")
    assert result[-1].who is Who.ALLY and result[-1].if_ == "when the target is not dead"


def test_a_chance_covers_what_comes_or_fails_with_it():
    result = found("After being attacked, has a 30% chance to grant immunity to the foremost ally "
                   "for 1 turn before making them counterattack.")
    assert [(fact.who, fact.chance) for fact in result] == [(Who.FRONT_ALLY, 30)] * 2
    before = found("Has a 30% chance to silence the enemy for 1 turn before attacking.")
    assert [fact.chance for fact in before] == [30, None]  # the attack itself is certain


# When

@pytest.mark.parametrize(("words", "when", "state"), [
    ("At the start of the first battle", When.BATTLE_START, ""),
    ("At the end of the turn", When.TURN_END, ""),
    ("At the end of a turn", When.ANY_TURN_END, ""),
    ("At the start of an enemy's extra turn", When.ENEMY_EXTRA_TURN, ""),
    ("After being attacked, when the caster has a debuff", When.ATTACKED,
     "when the caster has a debuff"),
    ("After suffering an attack that targets all allies", When.ATTACKED_WITH_ALL, ""),
    ("When an ally suffers a critical hit", When.ALLY_CRIT_SUFFERED, ""),
    ("After an enemy uses a non-attack skill", When.ENEMY_NO_ATTACK, ""),
    ("When Health of the ally in the back row is 40% or less after being attacked",
     When.ALLY_ATTACKED, "when health of the ally in the back row is 40% or less"),
    ("When this skill is not on cooldown, at the start of an ally's extra turn",
     When.ALLY_EXTRA_TURN, "when this skill is not on cooldown"),
    # Never seen before: kept in its own words
    ("When a comet falls", When.OTHER, "when a comet falls"),
])
def test_what_sets_it_off(words, when, state):
    [fact] = found(f"{words}, increases Combat Readiness of the caster by 10%.")
    assert (fact.when, fact.if_) == (when, state)


def test_two_triggers_are_two_facts_and_one_at_the_end_counts_for_what_an_and_joins():
    result = found("At the start of battle and at the end of the turn, grants rage for 2 turns.")
    assert [fact.when for fact in result] == [When.BATTLE_START, When.TURN_END]
    result = found("Has a 100% chance to dispel one debuff and be granted increased Speed for 2 "
                   "turns when attacked.")
    assert [fact.when for fact in result] == [When.ATTACKED] * 2
    result = found("Penetrates the target's Defense by 20%, or by 90% when the enemy is stunned.")
    assert [(fact.amount, fact.if_) for fact in result] == [
        (20, ""), (90, "when the enemy is stunned")]


def test_a_later_condition_replaces_the_state_and_keeps_the_trigger():
    result = found("At the end of someone's turn, when Focus is 3 or more, increases Combat "
                   "Readiness by 5%, and when Focus is full, dispels all debuffs from the caster.")
    assert {fact.when for fact in result} == {When.ANY_TURN_END}
    assert [fact.if_ for fact in result] == ["when focus is 3 or more", "when focus is full"]


def test_nothing_in_a_passive_skill_is_used():
    text = ("When attacked, increases Combat Readiness by 5%. When the caster's Health is 40% or "
            "less, increases Combat Readiness by an additional 5%. Increases Evasion by 15%.")
    result = found(text, passive=True)
    assert [fact.when for fact in result] == [When.ATTACKED, When.ATTACKED, When.ALWAYS]


def test_a_rule_for_all_heroes_holds_all_the_time():
    """Also where the data does not say that the skill is a passive one."""
    rule, attack = found("Decreases Combat Readiness increase effects of all Heroes by 90%. "
                         "Attacks all enemies.")
    assert (rule.who, rule.when, attack.when) == (Who.EVERYBODY, When.ALWAYS, When.USE)


# Skills named inside a text

def test_a_follow_up_skill_belongs_to_the_skill_that_sets_it_off():
    text = ("After an ally attacks, when the target has a debuff, has a 25% chance to activate "
            "Hot Soup!. Hot Soup! can only be activated once every 3 turns. Hot Soup! (gains 5 "
            "Soul): Attacks all enemies, and when the enemy is defeated, grants an extra turn.")
    sets_off, gains, hits, turn = found(text)
    assert (sets_off.what, sets_off.thing, sets_off.chance) == (What.ACTIVATE, "Hot Soup!", 25)
    assert {fact.skill for fact in (gains, hits, turn)} == {"Hot Soup!"}
    assert (hits.what, hits.who, hits.when) == (What.ATTACK, Who.ENEMIES, When.ALLY_ATTACKS)
    assert hits.if_ == "when the target has a debuff, with a 25% chance"
    assert turn.when is When.KILLS and "after an ally attacks" in turn.if_
    assert {fact.limit for fact in (sets_off, hits, turn)} == {"once every 3 turns"}
    assert (gains.what, gains.thing, gains.amount) == (What.GAIN, "Soul", 5)


def test_a_name_is_never_read_as_an_effect():
    """The names contain a stat, a buff and a verb."""
    text = ("When used on the caster's turn, uses Grant Barrier instead of Attack All Enemies. "
            "Grant Barrier: Attacks the enemy.")
    assert [(fact.what, fact.thing) for fact in found(text)] == [
        (What.REPLACE, "Grant Barrier"), (What.ATTACK, "")]


def test_how_often_belongs_to_what_it_names():
    result = found("When attacked, grants a barrier to the caster for 1 turn, and increases "
                   "Combat Readiness of the caster by 5%. The barrier effect can only be activated "
                   "once per turn.")
    assert [fact.limit for fact in result] == ["once per turn", ""]


# What it does not know

@pytest.mark.parametrize("text", [
    "Teaches the enemy to juggle.",
    "Attacks the enemy, before teaching all allies to juggle.",
    "Attacks the enemy, forgetting all buffs.",
    "Attacks the enemy with an effect that juggles.",  # no colour: it speaks of an effect
    "Has a 50% chance to juggle.",
    "Inflicts lethal damage and juggling damage on the enemy.",
    "When the caster has a hat and attacking, increases damage dealt by 10%, and when attacked, "
    "grants 10% damage reduction.",
])
def test_what_no_rule_reads_is_said_and_never_guessed(text):
    result = read(one(text))
    assert result.facts == () and [(u.slot, u.quote) for u in result.unread] == [(1, text)]
    assert not result.whole


def test_the_rest_of_a_text_is_read_all_the_same():
    result = read(one("Attacks the enemy. Teaches a cat to juggle. Grants an extra turn."))
    assert [fact.what for fact in result.facts] == [What.ATTACK, What.EXTRA_TURN]
    assert [unread.quote for unread in result.unread] == ["Teaches a cat to juggle."]
    assert result.sentences == 3


@pytest.mark.parametrize("text", ["", " ", ".", "§3", "§7: §8.", "(", "[Acquire 5", "When , and .",
                                  "Sample: ", "Increases by", "100% chance to", "a a a a a a a"])
def test_a_broken_text_is_at_most_not_understood(text):
    assert read(one(text)).facts == ()


def test_a_skill_without_a_text_is_unknown():
    result = read(replace(HERO, skills=(Skill(1, "Sample", None),)))
    assert result.missing == (1,) and not result.whole
    assert read(replace(HERO, skills=None)).facts == ()


def test_an_attack_that_names_no_enemy_is_known_by_its_enhancements():
    text = "Swings a ladle, with a 60% chance to stun for 1 turn."
    plain = [fact.what for fact in read(one(text, enhancements=("+5% effect chance",))).facts]
    assert What.ATTACK not in plain
    assert read(one(text, enhancements=("+5% damage dealt",))).facts[0].what is What.ATTACK


def test_each_hero_is_read_only_once(monkeypatch):
    who = one("Attacks the enemy.")
    first = reading(who)
    monkeypatch.setattr("draftiqe7.skills.reader.read", lambda hero: pytest.fail("read again"))
    assert reading(who) is first and facts(who) is first.facts


# In words, and counted

def test_every_fact_can_be_said_in_words():
    said = {what: words(Fact(1, what, Who.ALLIES if what is not What.REVIVE else Who.SELF, "",
                             thing="Sample", amount=5, percent=True)) for what in What}
    assert len(said) == len(What)
    for text in said.values():
        assert text[0].isupper() and not re.search(r"None|\bWho\.|  ", text), text


def test_what_the_app_knows_and_does_not_know_is_told_with_its_sentence():
    text = "After being attacked, has a 30% chance to counterattack."
    lines = list(knows(read(one(text, "Teaches a cat to juggle."))))
    assert [(line.slot, line.read) for line in lines] == [(1, True), (2, False)]
    assert lines[0].text == "Counterattacks (30% chance), when attacked"
    assert lines[0].quote == text
    assert lines[1].text == f"{NOT_YET}: Teaches a cat to juggle."


def test_coverage_counts_honestly_and_puts_like_beside_like():
    heroes = [one("Attacks the enemy.", "Grants an extra turn."),
              replace(one("Attacks the enemy. Teaches cat 1 to juggle.", "Teaches cat 2 to sing."),
                      id="sample:2", name="Sample Hero 2")]
    result = coverage(heroes)
    assert (result.heroes, result.whole_heroes) == (2, 1)
    assert (result.texts, result.whole_texts, result.unread_texts) == (4, 2, 1)
    assert (result.sentences, result.read) == (5, 3) and result.share == 0.6
    [(likeness, entries)] = result.unread
    assert likeness == "teaches cat N" and [entry[:2] for entry in entries] == [
        ("Sample Hero 2", 1), ("Sample Hero 2", 2)]


def test_the_tool_prints_the_true_numbers(tmp_path):
    install(tmp_path, dataset(hero(1, skills=[{
        "slot": 1, "name": "Sample", "description": "Sample cat juggles."}])))
    done = subprocess.run(
        [sys.executable, str(Path(__file__).parent.parent / "tools" / "skill_coverage.py"),
         str(tmp_path)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "no hero data" in done.stdout  # invented heroes do not count
