"""The questions for the testers: which, in which order, and what becomes of an answer."""

import pytest

from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.knowledge.entries import parse_entries
from draftiqe7.models.hero import NO_DATA
from draftiqe7.tester.questions import ABOUT_YOU, Answers, How, questions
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


def test_first_who_answers_then_a_mixture_beginning_with_own_heroes(asked):
    assert tuple(asked[:2]) == ABOUT_YOU
    assert asked[2].text == "Are Sample Hero 3 and Sample Hero 4 good against Sample Hero 5?"
    texts = [one.text for one in asked]
    assert "Do Sample Hero 14 and Sample Hero 15 work well together?" in texts
    assert ("You face Sample Hero 6, Sample Hero 7 and Sample Hero 8. Whom do you attack first?"
            in texts)
    assert "What do players call Sample Hero 3?" in texts
    assert "What do players call Sample Hero 9?" not in texts  # a nickname is known
    assert "Where do you put Sample Hero 9 in Team Formation?" in texts
    assert not [text for text in texts if "Unknown" in text or "99" in text]
    assert len({one.id for one in asked}) == len(asked)


def test_a_proposal_is_only_ever_a_question(asked):
    """Nobody has reviewed it, so nothing of its claim may be read here."""
    claims = [item.entry.claim for item in book(heroes()).items]
    for one in asked:
        assert one.text.endswith("?")
        assert not [claim for claim in claims if claim in one.text + one.hint]


def test_without_hero_data_the_general_questions_stay():
    found = questions(NO_DATA, KnowledgeBook())
    assert len(found) == 7 and not [one for one in found if one.heroes]


def test_answers_stay_over_a_restart_and_come_into_one_file(asked, tmp_path):
    answers = Answers(tmp_path)
    answers.give(asked[0], "Longer")
    answers.give(asked[2], "It depends", "only with Speed")
    answers.skip(asked[3])
    again = Answers(tmp_path)
    assert again.given == answers.given and again.skipped == 1
    text = again.text()
    assert "How long have you played Epic Seven? Longer" in text
    assert f"It depends. only with Speed  [{asked[2].id}]" in text
    assert asked[3].text not in text
    again.mark_saved(again.unsaved)
    assert not Answers(tmp_path).unsaved
    again.give(asked[4], "Yes")
    assert "Longer" in again.text() and "only with Speed" not in again.text()
    again.ask_skipped_again()
    assert asked[3].id not in Answers(tmp_path).given


@pytest.mark.parametrize("content", ["{", "[]", '{"answers": 3}', '{"answers": {"a": 1}}',
                                     '{"answers": {"a": {"question": 1}}}',
                                     '{"answers": {"a": {"other": "x"}}}'])
def test_a_damaged_file_only_means_to_be_asked_again(tmp_path, content):
    (tmp_path / "tester").mkdir()
    (tmp_path / "tester" / "answers.json").write_text(content)
    assert Answers(tmp_path).given == {}


def test_open_points_are_asked_in_own_words(asked):
    frenzy = next(one for one in asked if one.id == "open-battle-frenzy")
    assert frenzy.how is How.WORDS and "Battle Frenzy" in frenzy.text
