"""Own ways and the questions about a draft: what is noticed, asked, kept and read again."""

import json

import pytest

from coach_world import CATALOG, MINE, THEIRS, drafted
from draftiqe7 import edition
from draftiqe7.asking import switch
from draftiqe7.asking.after import chosen, every, in_words, own_ways, why
from draftiqe7.asking.told import KEY, Reply, Told, Way, from_dict, told_in, with_told
from draftiqe7.draft.state import Kind
from stats_samples import sid

NAMES = {hero.id: hero.name for hero in CATALOG.heroes}
# First pick mine: my picks are 1, 4, 5, 8, 9, theirs 2, 3, 6, 7, 10; steps 0 to 3 are pre-bans.
DRAFT = drafted(MINE, picks=(1, 2, 3, 4, 5, 6, 7, 8, 9, 10), final=((MINE, 2), (THEIRS, 1)))
PLACES = (("front", sid(4)), ("top", sid(5)), ("bottom", sid(8)), ("back", sid(9)))


def name(hero):
    return NAMES.get(hero, hero)


def way(step, hero, *suggested, turn=1, kind=Kind.PICK):
    return Way(step, kind, sid(hero), tuple(map(sid, suggested)), turn)


def told(*ways, **more):
    return Told({one.step: one for one in ways}, **more)


WHOLE = told(way(4, 1, 20, 21, 1), way(7, 4, 5, 4, 22, turn=2), way(8, 5, 5, 23),
             way(11, 8, 24, 25), way(12, 9, 9, 26), way(14, 2, 3, 2, kind=Kind.FINAL_BAN),
             places=PLACES, lines=("Go for first: Sample Hero 03: it falls quickly.",))


def test_an_own_way_is_whoever_was_not_what_the_turn_suggested():
    assert way(4, 1, 20, 1).own and way(4, 1, 20, 1).place == 2
    assert way(4, 1, 20).own and way(4, 1, 20).place is None
    assert not way(4, 1, 1, 20).own
    assert not way(7, 4, 5, 4, turn=2).own  # two picks in a turn: their order is free
    assert way(8, 4, 5, 4, turn=1).own


def test_the_most_telling_ways_come_first():
    assert [one.step for one in own_ways(WHOLE)] == [11, 4, 14]


def test_why_names_both_heroes_and_the_ones_that_can_be_meant():
    ask = why(DRAFT, WHOLE.ways[4], name)
    assert ask.text == "You took Sample Hero 01 instead of Sample Hero 20. Why?"
    assert "answers" not in dict(ask.choices)  # nobody of theirs was there yet
    ask = why(DRAFT, WHOLE.ways[11], name)
    assert dict(ask.choices)["weak"] == "Sample Hero 24 is weak here"
    assert ask.then["answers"] == tuple(map(sid, (2, 3, 6, 7)))  # theirs until then
    ban = why(DRAFT, WHOLE.ways[14], name)
    assert ban.text.startswith("You banned Sample Hero 02 instead of Sample Hero 03")
    assert ban.then["answers"] == DRAFT.picks(MINE)


@pytest.mark.parametrize("result, most", [("lost", 7), ("won", 4), (None, 4)])
def test_never_too_many_and_the_important_ones_first(result, most):
    seen = set()
    for seed in range(12):
        asks = chosen(DRAFT, WHOLE, result, name, seed)
        assert len(asks) == most and len({ask.id for ask in asks}) == most
        assert asks[0].id == "why/11"
        assert ("decided" in [ask.id for ask in asks]) is (result is not None)
        seen |= {ask.id for ask in asks}
    if result == "lost":  # what is left over changes from draft to draft
        assert seen >= {"problem", "nonsense", "places", "ban", "plan", "missing", "first"}


def test_a_followed_draft_is_asked_less_and_nothing_is_asked_twice():
    followed = told(way(4, 1, 1, 20))
    assert [ask.id for ask in chosen(DRAFT, followed, "won", name, 0)][0] == "decided"
    asks = chosen(DRAFT, WHOLE, "lost", name, 3)
    after = WHOLE.with_reply(asks[0].id, Reply("know")).with_reply(asks[1].id, Reply(skipped=True))
    assert chosen(DRAFT, after, "lost", name, 3) == asks[2:]  # and none comes instead
    assert not chosen(DRAFT, Told(), None, name, 0) or all(
        ask.id == "ban" for ask in chosen(DRAFT, Told(), None, name, 0))


def test_every_question_reads_well():
    for ask in every(DRAFT, WHOLE, "lost", name).values():
        assert ask.text.endswith("?") and len(ask.text) < 90
        assert ask.choices and len({key for key, _ in ask.choices}) == len(ask.choices)
    assert len(every(DRAFT, WHOLE, "lost", name)) == 11


def test_what_was_told_goes_with_the_record_and_back():
    full = (WHOLE.with_reply("why/11", Reply("answers", sid(3), "  seen it twice "))
            .with_reply("places", Reply(places=tuple(reversed(PLACES))))
            .with_reply("plan", Reply(skipped=True)))
    record = json.dumps(DRAFT.to_dict() | {"went": ["unlucky"]})
    again = told_in(with_told(record, full))
    assert again == full and again.replies["why/11"].words == "seen it twice"
    assert json.loads(with_told(record, full))["went"] == ["unlucky"]
    assert with_told(with_told(record, full), Told()) == record


@pytest.mark.parametrize("raw", [
    3, [], {"ways": 3}, {"ways": [[1]]}, {"ways": [[1, "pick", "x", [], 1]]},
    {"ways": [[-1, "pick", "a:1", [], 1]]}, {"replies": {"../x": {}}},
    {"replies": {"why/1": {"hero": 3}}}, {"replies": {"plan": {"words": "x" * 9999}}},
    {"replies": {"places": {"places": [["roof", "a:1"]]}}}, {"places": [["front"]]},
    {"lines": ["x"] * 99}, {"replies": [1]},
])
def test_what_is_not_ours_counts_as_nothing_told(raw):
    with pytest.raises(ValueError):
        from_dict(raw)
    assert told_in(json.dumps({KEY: raw})) == Told()
    assert told_in("{broken") == Told()


def test_steps_taken_back_or_corrected_take_their_reasons_along():
    said = WHOLE.with_reply("why/11", Reply("know")).with_reply("why/4", Reply("know"))
    shorter = said.of(drafted(MINE, picks=(1, 2, 3, 4, 5)))
    assert set(shorter.ways) == {4, 7, 8} and set(shorter.replies) == {"why/4"}
    assert not shorter.places and not shorter.lines  # that plan was for another four
    other = said.of(drafted(MINE, picks=(30, 2, 3, 4, 5)))
    assert 4 not in other.ways and "why/4" not in other.replies
    assert "why/4" not in said.with_way(way(4, 1, 22)).replies  # taken anew


def test_answers_become_sentences():
    ask = why(DRAFT, WHOLE.ways[11], name)
    assert in_words(ask, Reply("answers", sid(3), "always"), name) == (
        "Sample Hero 08 answers their Sample Hero 03. always")
    asks = every(DRAFT, WHOLE, "lost", name)
    assert in_words(asks["problem"], Reply(hero=sid(3)), name) == "Sample Hero 03"
    assert in_words(asks["places"], Reply(places=PLACES), name).startswith(
        "No, rather front Sample Hero 04, top")
    assert in_words(asks["ban"], Reply("same"), name) == "Sample Hero 02 again"
    assert in_words(asks["ban"], Reply(skipped=True), name) == "skipped"


def test_testers_are_asked_and_others_only_if_they_want(monkeypatch):
    from datetime import date

    class Settings(dict):
        def set(self, key, value):
            self[key] = value

    day, settings = date(2026, 12, 26), Settings()
    monkeypatch.setattr(edition, "_current", edition.Edition.NORMAL)
    assert not switch.is_on(settings)
    switch.turn(settings, True)
    assert switch.asks_today(settings, day)
    switch.enough(settings, day)
    assert switch.is_on(settings) and not switch.asks_today(settings, day)
    assert switch.asks_today(settings, date(2026, 12, 27))
    monkeypatch.setattr(edition, "_current", edition.Edition.TESTER)
    assert switch.is_on(Settings())
    switch.turn(settings, False)
    assert not switch.is_on(settings)
