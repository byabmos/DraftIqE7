"""Feedback on suggestions belongs to its draft."""

import pytest

from draftiqe7.coach.feedback import Feedback, from_text, to_text, with_answer
from draftiqe7.db.database import open_database
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.draft.state import Kind

GOOD = Feedback(4, Kind.PICK, "sample:1", True)
BAD = Feedback(4, Kind.PICK, "sample:1", False)


@pytest.fixture
def stored():
    db = open_database(":memory:")
    yield DraftRepository(db), ProfileRepository(db).create("One").id, db
    db.close()


def test_a_second_answer_replaces_or_takes_back():
    assert with_answer((), GOOD) == (GOOD,)
    assert with_answer((GOOD,), BAD) == (BAD,)
    assert with_answer((BAD,), BAD) == ()


def test_it_is_read_as_it_was_written():
    ban = Feedback(0, Kind.PRE_BAN, "unlisted:New One", False)
    assert from_text(to_text((GOOD, ban))) == (GOOD, ban) and to_text(()) == ""


@pytest.mark.parametrize("text", [
    "", "{", "{}", "3", '[1,"x"]', '[[1,"pick","a"]]', '[[true,"pick","a",true]]',
    '[[1,"dance","a",true]]', '[[1,"pick",5,true]]', "[" * 5000])
def test_damaged_feedback_is_left_out(text):
    assert from_text(text) == ()


def test_it_stays_with_the_draft_until_that_is_deleted(stored):
    drafts, one, db = stored
    drafts.keep(one, "a", feedback="[1]")
    drafts.keep(one, "b", "won", "note")  # says nothing about feedback, so it stays
    assert drafts.running(one).feedback == "[1]"
    drafts.end(one)
    (entry,) = drafts.history(one)
    assert entry.feedback == "[1]"
    drafts.reopen(one, entry.id)
    assert drafts.running(one).feedback == "[1]"
    drafts.end(one)
    drafts.delete(one, entry.id)
    assert db.execute("SELECT COUNT(*) FROM drafts").fetchone() == (0,)
