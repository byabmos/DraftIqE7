"""The plan for the fight, and what it reads from skill texts, with invented heroes."""

import random
from dataclasses import replace

import pytest

from coach_world import MINE, READY, THEIRS, ask, drafted, library, matches
from draftiqe7.coach import passives
from draftiqe7.coach.battle import certainly_faster, strong_element, turn_order, weak_element
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import Spot
from draftiqe7.coach.places import place
from draftiqe7.coach.roles import RoleReader
from draftiqe7.models.hero import parse_catalog
from draftiqe7.roster import RosterEntry
from hero_datasets import dataset, hero
from stats_samples import sid
from test_knowledge import reviewed, text_of

ELEMENTS = ["Fire", "Ice", "Earth", "Light", "Dark", "Aether", "Sample Red"]
# Mine are 1 to 5 and theirs 6 to 10. The one who does nothing special has these words.
PLAIN = "Sample blade attacks the enemy."
PICKS = (1, 6, 7, 2, 3, 8, 9, 4, 5, 10)
FINAL = ((MINE, 10), (THEIRS, 5))


def world(texts=None, elements=None, stats=None, names=None):
    """A catalogue of forty heroes; only what is named differs from the ordinary one.

    The sentences and elements the rules look for are put in afterwards, since every text of a
    sample dataset has to begin with "Sample".
    """
    texts, elements, stats, names = texts or {}, elements or {}, stats or {}, names or {}
    catalog = parse_catalog(dataset(*(hero(
        n, name=names.get(n, f"Sample Hero {n:02}"), element="Sample Red",
        hero_class="Sample Guard",
        skills=[{"slot": 1, "name": "Sample Strike", "description": text_of(n)},
                {"slot": 2, "name": "Sample Skill", "description": PLAIN, "cooldown": 3}],
        # Those who take no part are less sturdy, so the ones who do are ordinary.
        stats={"Sample Attack": 1000, "Sample Health": 5000 - 500 * (n > 20),
               "Sample Defense": 500 - 50 * (n > 20),
               "Sample Speed": 100} | {f"Sample {k}": v for k, v in stats.get(n, {}).items()})
        for n in range(1, 41))), approved=frozenset())
    return replace(catalog, heroes=tuple(replace(
        found, element=elements.get(n, found.element), skills=(
            found.skills[0], replace(found.skills[1], description=texts.get(n, PLAIN))))
        for n, found in enumerate(catalog.heroes, 1)))


def one(text):
    return world({1: text}).heroes[0]


def fight(catalog, book=None, stats=None, speeds=(), **changes):
    roster = {sid(n): RosterEntry(sid(n), READY, speed=dict(speeds).get(n)) for n in range(1, 41)}
    draft = drafted(MINE, picks=PICKS, final=changes.pop("final", FINAL))
    return ask(Coach(catalog, book, stats), draft, roster, **changes).fight


def texts_of(points):
    return [point.text for point in points]


# Reading the texts

@pytest.mark.parametrize(("text", "said"), [
    ("When attacked, has a 30% chance to counterattack.",
     "{enemy} may counterattack when attacked."),
    ("At the start of battle and at the end of the turn, adopts a counterattacking stance for 1 "
     "turn.", "{enemy} counterattacks when attacked."),
    ("After being attacked, increases Combat Readiness by 20%.",
     "Hits give {enemy} Combat Readiness."),
    ("After being attacked, when the caster does not have a debuff, increases Combat Readiness of "
     "the caster by 20%.", "Hits can give {enemy} Combat Readiness."),
    ("After being attacked, increases Combat Readiness of all allies by 10%.",
     "Hits on {enemy} give its whole team Combat Readiness."),
    ("When attacked, damage suffered in one attack does not exceed 51% of max Health.",
     "One hit takes at most 51% of {enemy}'s Health."),
    ("Upon receiving lethal damage, grants immortality for 1 turn.",
     "{enemy} survives the first deadly hit."),
])
def test_what_happens_when_a_hero_is_attacked(text, said):
    (found,) = passives.when_attacked(one(text))
    assert found.text == said and found.why == f"Skill 2: {text}"


@pytest.mark.parametrize("text", [
    "When an ally is attacked, has a 20% chance to counterattack.",  # leaving it alone is no help
    "This skill cannot trigger a counterattack.",
    "When attacked by an enemy inflicted with provoke, doubles effect chance.",
    "At the moment the caster is attacked, if the caster successfully evades, decreases cooldown "
    "of the caster by 1 turn.",
    "When the ally in the back row receives lethal damage, grants immortality to that ally.",
    "Decreases damage suffered from a critical hit by 30%.",
])
def test_what_nearly_looks_like_it_is_not_said(text):
    assert passives.when_attacked(one(text)) == ()


def test_the_stat_attack_is_no_attack_on_all():
    """Like "Health" and healing: "Attack" is a stat as well."""
    assert passives.attacks_all(one("Sample wave attacks all enemies.")) == 2
    assert passives.attacks_all(one("Inflicts decreased Attack for 2 turns on all enemies.")) == 0
    assert passives.attacks_all(one("Attacks the enemy, before decreasing Speed of all enemies."
                                    )) == 0
    assert passives.attacks_all(one("After an ally uses an attack that targets all enemies, "
                                    "activates Sample.")) == 0


@pytest.mark.parametrize(("does", "text", "expected"), [
    (passives.takes_extra_turns, "Grants an extra turn to the caster.", True),
    (passives.takes_extra_turns, "At the start of an enemy's extra turn, grants a barrier.", False),
    (passives.strikes_back, "When attacked, has a 30% chance to counterattack.", True),
    (passives.strikes_back, "When an ally suffers a counterattack, grants a barrier.", False),
    (passives.strikes_back, "This skill cannot trigger a counterattack.", False),
    (passives.revives, "Opens a gate to revive all dead allies.", True),
    (passives.revives, "Allies and enemies cannot revive.", False),
    (passives.makes_immortal, "Grants immortality to an ally.", True),
    (passives.makes_immortal, "Dispels immortality from all enemies.", False),
    (passives.skill_without_attack, "Grants all allies a barrier.", True),
    (passives.skill_without_attack, "Sample blade attacks the enemy.", False),
    (passives.skill_without_attack, "Increases Attack of all allies.", True),
])
def test_what_my_heroes_do(does, text, expected):
    assert bool(does(one(text))) is expected


@pytest.mark.parametrize(("enemy", "mine", "said"), [
    ("At the start of an enemy's extra turn, increases Combat Readiness of the caster by 40%.",
     "Grants an extra turn.", "An Extra Turn of Sample B gives Sample A Combat Readiness."),
    ("After an enemy uses a non-attack skill, activates Sample Blink.",
     "Grants all allies a barrier.", "A skill of Sample B that attacks nobody sets off Sample A."),
    ("When suffering an attack that targets all allies, activates Sample Storm.",
     "Attacks all enemies.", "An attack on all by Sample B sets off Sample A."),
    ("After suffering an attack that targets all allies, when the caster has a debuff, has a 100% "
     "chance to counterattack.", "Attacks all enemies.",
     "An attack on all by Sample B can set off Sample A."),
    ("All Heroes except for the caster cannot counterattack.",
     "When attacked, has a 50% chance to counterattack.",
     "Sample B cannot counterattack while Sample A is there."),
    ("All Heroes cannot revive.", "Revives all dead allies.",
     "Sample B cannot revive anybody while Sample A is there."),
    ("When an enemy revives, gains 40 Fighting Spirit.", "Revives an ally.",
     "A revival by Sample B helps Sample A."),
])
def test_what_my_heroes_could_set_off(enemy, mine, said):
    catalog = world({6: enemy, 1: mine}, names={6: "Sample A", 1: "Sample B"})
    (careful,) = fight(catalog).careful
    assert (careful.hero, careful.text, careful.sure) == (sid(6), said, True)
    assert careful.why == f"Skill 2: {enemy}"
    assert fight(world({6: enemy}, names={6: "Sample A"})).careful == ()  # nobody of mine does that


def test_moving_first_can_set_something_off_whoever_does_it():
    catalog = world({6: "At the start of the first battle, if an enemy takes the first turn, "
                        "grants immunity to all allies for 3 turns."})
    assert texts_of(fight(catalog).careful) == [
        "If you move first, Sample Hero 06 grants its team Immunity."]


# When there is a plan

def test_the_plan_comes_with_the_second_final_ban_and_only_then():
    assert fight(world(), final=FINAL[:1]) is None
    plan = fight(world())
    assert {point.hero for _, point in plan.places} == {sid(n) for n in (1, 2, 3, 4)}
    # Nothing is known about any of them, so nothing is said.
    assert (plan.danger, plan.first, plan.leave, plan.start, plan.careful) == (
        None, None, (), "", ())


def test_a_banned_hero_is_in_no_line():
    strikes = "When attacked, has a 30% chance to counterattack."
    assert fight(world({10: strikes})).leave == ()
    assert [point.hero for point in fight(world({9: strikes})).leave] == [sid(9)]


# Places

def placed(texts=None, stats=None):
    return {spot: point for spot, point in fight(world(texts, stats=stats)).places}


def test_without_a_skill_the_place_is_a_habit_and_says_so():
    at = placed(stats={3: {"Health": 9000, "Defense": 900}, 2: {"Attack": 2000, "Health": 100,
                                                                "Defense": 10}})
    assert at[Spot.FRONT].hero == sid(3) and at[Spot.BACK].hero == sid(2)
    assert not at[Spot.FRONT].sure and "many put" in at[Spot.FRONT].text
    assert "protects nobody by itself" in at[Spot.FRONT].why
    # That the rest makes no difference is said once.
    assert at[Spot.TOP].text == "any order is fine" and at[Spot.BOTTOM].text == ""


def test_a_skill_that_works_only_in_front_beats_every_habit():
    sturdy = {3: {"Health": 9000, "Defense": 900}, 2: {"Attack": 2000, "Health": 100}}
    at = placed({2: "At the start of battle, when the caster is in the front row, grants a "
                    "stance."}, sturdy)
    assert at[Spot.FRONT].hero == sid(2) and at[Spot.FRONT].sure
    assert at[Spot.FRONT].text == "works only in front (skill 2)"


def test_a_skill_that_fails_at_the_back_keeps_its_hero_away_from_there():
    at = placed({2: "When the caster is in the back row, the effect is not activated."},
                {2: {"Attack": 2000, "Health": 100, "Defense": 10}})
    assert at[Spot.BACK].hero != sid(2)
    (point,) = [point for point in at.values() if point.hero == sid(2)]
    assert point.sure and point.text == "fails at the back (skill 2)"


def test_who_stands_where_a_skill_of_another_helps_is_told_so():
    at = placed({3: "The caster receives 30% of the damage suffered by the ally in the back row in "
                    "their place."})
    assert at[Spot.BACK].hero != sid(3)
    assert at[Spot.BACK].text == "Sample Hero 03 takes part of its damage" and at[Spot.BACK].sure


def test_a_skill_that_hits_the_front_is_a_warning_and_the_opener_stands_elsewhere():
    texts = {8: "Pierces the foremost enemy Hero with light.",
             1: "Increases Combat Readiness of all allies by 30%."}
    fast = {1: {"Speed": 130, "Health": 5100}}
    assert placed({1: texts[1]}, fast)[Spot.FRONT].hero == sid(1)
    plan = fight(world(texts, stats=fast))
    front = dict(plan.places)[Spot.FRONT]
    assert front.hero != sid(1)
    # The place itself says whom it is about, so no second line repeats it.
    assert front.text == "easiest to spare, Sample Hero 08 hits the front" and not plan.careful


TAKES_AWAY = "Pierces the foremost enemy Hero with light, inflicting detain."
REVIVES = "Revives a dead ally with 50% Health."


def test_who_the_team_rests_on_is_kept_from_a_skill_that_takes_the_foremost():
    """The owner's case (2026-12-25): the sturdy one the whole plan rests on stood in front."""
    texts = {1: REVIVES}
    sturdy = {1: {"Health": 9000, "Defense": 900}, 4: {"Health": 100, "Defense": 10}}
    assert placed(texts, sturdy)[Spot.FRONT].hero == sid(1)
    plan = fight(world({**texts, 8: TAKES_AWAY}, stats=sturdy))
    at = dict(plan.places)
    assert at[Spot.FRONT].hero != sid(1) and at[Spot.FRONT].sure
    assert at[Spot.FRONT].text == "easiest to spare, Sample Hero 08 hits the front"
    assert at[Spot.TOP].hero != sid(1)  # the next in line, once the first has fallen


def test_the_one_the_start_counts_on_is_not_called_easiest_to_spare():
    """The owner's match of 2026-12-25, 20:01: the plan opened with the hero it gave away."""
    texts = {2: "Increases Combat Readiness of all allies by 30%.",
             3: "Increases Combat Readiness of all allies by 20%.", 8: TAKES_AWAY}
    plan = fight(world(texts), speeds={1: 200, 2: 270, 3: 210, 4: 180}.items())
    assert "Sample Hero 02 moves first" in plan.start
    assert dict(plan.places)[Spot.FRONT].hero != sid(2)


def test_no_hero_is_spared_as_the_opener_when_the_opponent_slows_everybody():
    """The owner's match of 19:46: the only healer stood in front for an opener without a start."""
    texts = {2: "Increases Combat Readiness of all allies by 30%.", 8: TAKES_AWAY}
    speeds = {1: 200, 2: 270, 3: 210, 4: 180}.items()
    free = fight(world({**texts, 1: REVIVES, 3: REVIVES}), speeds=speeds)
    assert dict(free.places)[Spot.FRONT].hero != sid(2)
    slowed = fight(world({**texts, 1: REVIVES, 3: REVIVES,
                          9: "Speed of all Heroes except for the caster is limited to a maximum "
                             "of 90% of the caster's Speed."}), speeds=speeds)
    assert "keeps everybody else slower" in slowed.start and "moves first:" not in slowed.start


def test_a_skill_that_works_only_in_front_is_no_reason_to_lose_the_one_the_team_rests_on():
    only = "At the start of battle, when the caster is in the front row, grants a stance."
    assert dict(fight(world({1: f"{REVIVES} {only}"})).places)[Spot.FRONT].hero == sid(1)
    # Whoever is taken from there has nothing of it.
    at = dict(fight(world({1: f"{REVIVES} {only}", 8: TAKES_AWAY})).places)
    assert at[Spot.FRONT].hero != sid(1)
    spared = dict(fight(world({1: REVIVES, 2: only, 8: TAKES_AWAY})).places)
    assert spared[Spot.FRONT].hero == sid(2)


def test_less_than_four_heroes_are_not_placed():
    catalog = world()
    assert place(catalog.heroes[:3], (), RoleReader(catalog)) == ()


# Danger, first target, whom to leave alone

def both(pairs):
    return pairs | {(b, a): (n, round(1 - win, 4), -gap) for (a, b), (n, win, gap) in pairs.items()}


def test_danger_and_first_target_rest_on_counted_matches_with_their_date(tmp_path):
    good = (2_000, 0.60, 0.10)
    stats = matches(tmp_path, enemies=both({(7, 1): good, (7, 2): good, (3, 8): good}))
    plan = fight(world({7: "Sample wave attacks all enemies."}), stats=stats, group="top")
    assert plan.danger.hero == sid(7) and plan.danger.text == (
        "Sample Hero 07 does well against your Sample Hero 01 and Sample Hero 02.")
    assert not plan.danger.sure and "2,000 matches" in plan.danger.why
    assert "Counted until" in plan.danger.why
    assert plan.first is None  # one result alone is too little for a target
    frail = {8: {"Health": 4000, "Defense": 400}}
    plan = fight(world(stats=frail), stats=stats, group="top")
    assert plan.first.hero == sid(8) and not plan.first.sure
    assert "falls quickly" in plan.first.text and "Its gear is not known" in plan.first.why


def test_a_reviewed_counter_makes_a_danger():
    plan = fight(world(), library(reviewed("counter-a", (7,), (1,))))
    assert plan.danger.hero == sid(7) and "Sample Hero 01" in plan.danger.text


def test_who_punishes_attacks_is_left_alone_and_no_first_target():
    texts = {8: "After being attacked, increases Combat Readiness by 20%."}
    plan = fight(world(texts, stats={8: {"Health": 4000, "Defense": 400}}))
    assert plan.first is None and [point.hero for point in plan.leave] == [sid(8)]
    assert plan.leave[0].sure and plan.leave[0].why.endswith(texts[8])


def test_who_survives_a_deadly_hit_does_not_fall_quickly():
    frail = {8: {"Health": 4000, "Defense": 400}}
    assert "falls quickly" in fight(world(stats=frail)).first.text
    texts = {8: "Upon receiving lethal damage, grants immortality for 1 turn."}
    assert fight(world(texts, stats=frail)).first is None


def test_reviving_is_no_reason_where_nobody_can_revive():
    texts, frail = {8: "Revives all dead allies."}, {8: {"Health": 4000, "Defense": 400}}
    assert "can revive its team" in fight(world(texts, stats=frail)).first.text
    for hero, text in ((1, "Allies and enemies cannot revive."), (1, "Enemies cannot revive."),
                       (6, "All Heroes cannot revive.")):
        assert "revive" not in fight(world(texts | {hero: text}, stats=frail)).first.text
    own = fight(world(texts | {6: "Enemies cannot revive."}, stats=frail))  # that hits only mine
    assert "can revive its team" in own.first.text


def test_the_plan_stays_short_and_its_lines_too():
    strikes = "When attacked, has a 30% chance to counterattack."
    texts = {n: f"{strikes} When an enemy revives, gains 40 Fighting Spirit." for n in (6, 7, 8, 9)}
    long = {n: "Sample Hero With A Rather Long Name" for n in range(1, 11)}
    plan = fight(world(texts | {1: "Revives all dead allies."}, names=long))
    assert len(plan.leave) + len(plan.careful) == 3
    assert all(len(point.text) <= 80 for point in (*plan.leave, *plan.careful))


# Elements

def test_which_element_is_weak_against_which():
    of = {name: world(elements={1: name}).heroes[0] for name in ELEMENTS}
    weak = {(a, b) for a in of for b in of if weak_element(of[a], of[b])}
    assert weak == {("Earth", "Fire"), ("Ice", "Earth"), ("Fire", "Ice"), ("Aether", "Fire"),
                    ("Aether", "Ice"), ("Aether", "Earth"), ("Light", "Aether"),
                    ("Dark", "Aether")}
    assert strong_element(of["Light"], of["Dark"]) and strong_element(of["Dark"], of["Light"])


def test_nobody_is_sent_against_a_hero_all_attackers_are_weak_against():
    hits = {1: {"Attack": 2000}}
    elements = {1: "Earth", 6: "Fire", 7: "Ice"}
    frail = {6: {"Health": 4000, "Defense": 400}, 7: {"Health": 4000, "Defense": 400}}
    plan = fight(world(elements=elements, stats=hits | frail))
    assert texts_of(plan.leave) == [
        "Your Sample Hero 01 has the weaker element against Sample Hero 06."]
    assert plan.first.hero == sid(7) and "better element" in plan.first.text


# The start

def test_who_moves_first_is_said_only_where_chance_cannot_turn_it():
    assert certainly_faster(250, 237) and not certainly_faster(249, 237)
    assert turn_order({"a": 250, "b": 230, "c": 225}) == (("a",), ("b", "c"))
    pushes = {2: "Increases Combat Readiness of all allies by 30%."}
    said = fight(world(pushes), speeds={1: 200, 2: 250, 3: 190, 4: 180}).start
    assert said == ("Of your four, Sample Hero 02 moves first: skill 2 gives all allies Combat "
                    "Readiness.")
    close = fight(world(pushes), speeds={1: 245, 2: 250, 3: 190, 4: 180}).start
    assert "Sample Hero 02 or Sample Hero 01" in close and "too close to tell" in close
    assert fight(world(pushes), speeds={1: 200, 2: 250, 3: 190}).start == ""  # one is unknown


def test_nobody_is_called_faster_than_the_opponent():
    said = fight(world(stats={6: {"Speed": 90}}), speeds={1: 300, 2: 250, 3: 200, 4: 150}).start
    assert said == "Of your four, Sample Hero 01 moves first."


def test_a_skill_that_limits_everybodys_speed_comes_first():
    text = ("At the start of battle, Speed of all Heroes except for the caster is limited to a "
            "maximum of 90% of the caster's Speed.")
    assert "so it probably moves first" in fight(world({6: text})).start
    assert "so yours probably moves first" in fight(world({1: text})).start


# A long fight

def test_a_team_that_lives_on_healing_is_told_that_it_fades():
    heals = {1: "Recovers Health of all allies.", 2: "Grants a barrier to all allies.",
             3: "Sample stone.", 4: "Sample stone."}
    theirs = {n: {"Attack": 2000} for n in (6, 7)}
    (careful,) = fight(world(heals, stats=theirs)).careful
    assert careful.hero == sid(1) and "Battle Frenzy weakens healing" in careful.text
    assert "turn" not in careful.text and "2024" in careful.why  # the only table is old
    ends = fight(world(heals, stats=theirs | {4: {"Attack": 2000}} ) )
    assert texts_of(ends.careful) == texts_of([careful])  # hero 4 attacks nobody
    ends = fight(world(heals | {4: PLAIN}, stats=theirs | {4: {"Attack": 2000}}))
    assert ends.careful == ()  # somebody who can end it in time


# Whom a team can spare, by what was counted

def test_who_the_four_would_miss_most_never_stands_where_the_foremost_is_taken(tmp_path):
    """Many teams with other results each time: the figures decide beside the jobs."""
    rng = random.Random(1)
    for number in range(12):
        gaps = {(n, enemy): (3_000, 0.5 + gap, gap) for n in (1, 2, 3, 4) for enemy in (6, 7, 9)
                for gap in (rng.choice((-0.06, -0.02, 0.02, 0.06)),)}
        folder = tmp_path / str(number)
        folder.mkdir()
        plan = fight(world({8: TAKES_AWAY}), stats=matches(folder, enemies=both(gaps)),
                     group="top")
        worth = {n: sum(gap for (one, _), (_, _, gap) in gaps.items() if one == n)
                 for n in (1, 2, 3, 4)}
        front = dict(plan.places)[Spot.FRONT].hero
        assert worth[int(front.split(":")[1])] < max(worth.values()) or (
            len(set(worth.values())) == 1)


def test_whom_the_plan_names_for_later_is_not_given_away_in_front(tmp_path):
    """The owner's match of 2026-12-25: "then skill 3 of" the very hero who stood in front."""
    last = ("While the stance is maintained, changes the battlefield into the Sanctuary of Battle.")
    fear = "Attacks all enemies, inflicting fear for 2 turns."
    texts = {1: last, 2: fear, 3: fear, 8: TAKES_AWAY}
    weak = {(1, enemy): (3_000, 0.40, -0.10) for enemy in (6, 7, 9)}  # by the figures it could go
    plan = fight(world(texts), stats=matches(tmp_path, enemies=both(weak)), group="top")
    assert any(point.hero == sid(1) and point.later for point in plan.careful)
    assert dict(plan.places)[Spot.FRONT].hero != sid(1)


def test_whoever_keeps_their_plan_from_working_has_to_live():
    texts = {6: "Increases Combat Readiness of the ally by 100%.", 2: "All Heroes cannot revive.",
             7: "Revives all dead allies."}
    lines = texts_of(fight(world(texts)).careful)
    assert "Keep Sample Hero 02 alive: with it Sample Hero 07 cannot revive anybody." in lines


def test_what_a_skill_of_theirs_can_stop_for_a_while_is_said_if_my_team_rests_on_it():
    stops = "Attacks all enemies, inflicting unhealable for 2 turns."
    assert texts_of(fight(world({6: stops, 1: "Recovers Health of all allies."})).careful)[0] == (
        "Skill 2 of Sample Hero 06 can stop healing of your team for a while.")
    assert not any("can stop" in text for text in texts_of(fight(world({6: stops})).careful))
