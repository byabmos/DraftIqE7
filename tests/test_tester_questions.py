"""The many questions of the Library: which, in which order, and what becomes of an answer."""

import re

import pytest

import coach_world as world
from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.knowledge.entries import parse_entries
from draftiqe7.models.hero import NO_DATA
from draftiqe7.tester import questions as module
from draftiqe7.tester.questions import ABOUT_YOU, Answers, Group, questions
from draftiqe7.tester.rules_asked import DONT_KNOW, RULES
from stats_samples import sid
from test_knowledge import entry, file
from test_library_page import heroes


def book(catalog):
    return KnowledgeBook(parse_entries(file(
        entry("counter-p", (12,), (13, 14)), entry("synergy-p", (14, 15)),
        entry("counter-q", (3, 4), (5,)), entry("composition-p", (6, 7, 8)),
        entry("counter-unknown", (99,), (1,)))), catalog)


@pytest.fixture
def asked():
    catalog = heroes()
    return questions(catalog, book(catalog), mine=["sample:3", "sample:9"],
                     nicknamed=["sample:9"])


def test_first_who_answers_then_the_rules_then_a_mixture(asked):
    assert tuple(asked[:2]) == ABOUT_YOU
    # Of the rules only those that name no hero: the invented ones are not in them.
    general = [key for key, text, *_ in RULES if "{" not in text]
    assert [one.id for one in asked[2:2 + len(general)]] == [f"rule/{key}" for key in general]
    after = asked[2 + len(general):]
    assert len({one.group for one in after[:4]}) >= 3  # never many of a kind in a row
    texts = [one.ask.text for one in asked]
    for wanted in ("Are Sample Hero 3 and Sample Hero 4 good against Sample Hero 5?",
                   "Is Sample Hero 12 good against Sample Hero 13?",
                   "Do Sample Hero 14 and Sample Hero 15 belong together?",
                   "You face Sample Hero 6, Sample Hero 7 and Sample Hero 8. Whom do you attack "
                   "first?", "What do players call Sample Hero 3?",
                   "Where do you put Sample Hero 9 in Team Formation?"):
        assert wanted in texts
    assert "What do players call Sample Hero 9?" not in texts  # a nickname is known


def test_every_question_reads_well_and_none_comes_twice(asked):
    claims = [item.entry.claim for item in book(heroes()).items]
    assert len({one.id for one in asked}) == len(asked)
    assert len({one.ask.text for one in asked}) == len(asked)
    for one in asked:
        text = one.ask.text
        assert text.endswith("?") and len(text) < 130 and "{" not in text and "99" not in text
        assert one.ask.choices or one.ask.search
        assert not [claim for claim in claims if claim in text + one.ask.hint]
        assert not re.search(r"\d+ ?%|the matches say", text + one.ask.hint)  # leads no answer


def test_the_rules_nobody_could_tell_us_are_there_with_i_dont_know():
    assert len(RULES) >= 25 and len({key for key, *_ in RULES}) == len(RULES)
    for _key, text, choices, hint in RULES:
        assert text.endswith("?") and text.count("?") == 1 and hint
        assert choices[-1] == DONT_KNOW
    first = " ".join(text for _, text, *_ in RULES[:8])
    assert "detain" in first and "foremost" in first and "Sanctuary of Battle" in first
    assert "sealed" not in " ".join(text for _, text, *_ in RULES)  # that one is answered


def test_what_is_played_brings_its_own_questions(tmp_path):
    stats = world.matches(tmp_path, partners={(1, 2): (900, 0.6, 0.09), (1, 3): (50, 0.9, 0.4)},
                          enemies={(1, 4): (900, 0.4, -0.1), (2, 5): (800, 0.55, 0.05)})
    found = questions(world.CATALOG, KnowledgeBook(), stats=stats)
    ids = [one.id for one in found]
    assert "beats/sample:1/sample:4" in ids and f"pair/{sid(1)}/{sid(2)}" in ids
    assert f"pair/{sid(1)}/{sid(3)}" not in ids  # too few matches to be worth asking
    assert f"answer/{sid(1)}" in ids  # the one picked most is asked about
    assert len(found) > 250
    assert {one.group for one in found} >= {
        Group.COUNTERS, Group.PAIRS, Group.PLACES, Group.TARGETS, Group.BUILDS, Group.NICKNAMES,
        Group.APP, Group.RULES}


def test_the_most_picked_heroes_come_first_and_new_ones_bring_new_questions(tmp_path):
    stats = world.matches(tmp_path)
    some = [one for one in questions(world.CATALOG, KnowledgeBook(), stats=stats)
            if one.id.startswith("target/")]
    assert len(some) <= module.MOST_PICKED
    assert {one.id for one in some} >= {f"target/{sid(n)}" for n in range(1, 11)}


def test_without_hero_data_the_general_questions_stay():
    found = questions(NO_DATA, KnowledgeBook())
    assert 15 < len(found) < 30 and not [one for one in found if one.ask.faces]


def test_answers_stay_over_a_restart_and_are_marked_once_they_are_in_a_file(asked, tmp_path):
    answers = Answers(tmp_path)
    answers.give(asked[0].ask, "Longer")
    answers.give(asked[2].ask, "It depends", "only with Speed")
    answers.skip(asked[3].ask)
    again = Answers(tmp_path)
    assert again.given == answers.given and again.skipped == 1
    assert set(again.unsaved) == {asked[0].id, asked[2].id}
    again.mark_saved(again.unsaved)
    assert not Answers(tmp_path).unsaved and Answers(tmp_path).given[asked[2].id].saved
    again.ask_skipped_again()
    assert asked[3].id not in Answers(tmp_path).given


@pytest.mark.parametrize("content", ["{", "[]", '{"answers": 3}', '{"answers": {"a": 1}}',
                                     '{"answers": {"a": {"question": 1}}}',
                                     '{"answers": {"a": {"other": "x"}}}'])
def test_a_damaged_file_only_means_to_be_asked_again(tmp_path, content):
    (tmp_path / "tester").mkdir()
    (tmp_path / "tester" / "answers.json").write_text(content)
    assert Answers(tmp_path).given == {}
