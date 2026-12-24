"""The knowledge file: only supported entries, never reviewed by anyone but the owner."""

import copy
import hashlib
import json
import tomllib
from datetime import date
from pathlib import Path

import pytest

from draftiqe7.draft.rules import Trust
from draftiqe7.knowledge.__main__ import main
from draftiqe7.knowledge.book import KnowledgeBook, open_book
from draftiqe7.knowledge.editing import (
    check_follows,
    copied_texts,
    corrected,
    merged,
    with_proposals,
    withdrawn,
)
from draftiqe7.knowledge.entries import (
    KnowledgeError,
    Status,
    UnreadableError,
    fingerprint,
    load_entries,
    only_popularity,
    parse_entries,
)
from draftiqe7.knowledge.filters import Filters, Ready, split
from draftiqe7.knowledge import reviews as reviews_module
from draftiqe7.knowledge.reviews import REVIEWS_FILE, Decision, Reviews, Verdict
from draftiqe7.models.hero import Skill, parse_catalog
from draftiqe7.roster import Readiness, RosterEntry
from hero_datasets import dataset, effect, hero

DAY = date(2027, 2, 1)


def text_of(number, slot=1):
    return f"Sample text {slot} of hero {number}, which removes one invented buff from the target."


def catalog(count=8, shield_text=None, **changed_texts):
    """Invented heroes with skills. changed_texts: h1="Sample other text" for skill 1."""
    effects = {} if shield_text is None else {"effects": [effect(description=shield_text)]}
    return parse_catalog(dataset(*(hero(n, skills=[
        {"slot": slot, "name": f"Sample Skill {slot}",
         "description": changed_texts.get(f"h{n}", text_of(n)) if slot == 1 else text_of(n, slot)}
        for slot in (1, 2)]) for n in range(1, count + 1)), **effects), approved=frozenset())


def source(number=1, **changes):
    return {"name": f"Sample guide {number}", "url": f"https://example.invalid/{number}",
            "seen": "2027-01-02", "published": None, "says": "It strips the buff first.", **changes}


def basis(number, slot=1, text=None):
    return {"hero": f"sample:{number}", "skill": slot, "fingerprint": hashlib.sha256(
        (text or text_of(number, slot)).encode()).hexdigest()}


SHIELD = "Sample text: absorbs one invented hit."


def shield(text=SHIELD):
    return {"effect": "Sample Shield", "fingerprint": hashlib.sha256(text.encode()).hexdigest()}


def entry(name="counter-a", heroes=(1,), against=(2,), **changes):
    kind = name.split("-")[0]
    result = {
        "id": name, "kind": kind, "heroes": [f"sample:{n}" for n in heroes],
        "claim": f"Claim of {name}.", "why": "The first skill removes the buff he depends on.",
        "limits": ["Needs to act first."], "roles": {}, "confidence": "medium",
        "trust": "community", "status": "proposed", "reviewed_on": None,
        "season": "Sample Season", "checked_on": "2027-01-02",
        "sources": [source(1), source(2)], "rests_on": [basis(heroes[0])],
        "history": [{"day": "2027-01-02", "change": "added", "note": "First version."}],
    }
    if kind == "counter":
        result["against"] = [f"sample:{n}" for n in against]
    return result | changes


def reviewed(name="counter-a", heroes=(1,), against=(2,), **changes):
    return entry(name, heroes, against, status="reviewed", reviewed_on="2027-01-05", **changes)


def gone(raw):
    raw["history"] = [*raw["history"],
                      {"day": "2027-01-09", "change": "withdrawn", "note": "It was wrong."}]
    return raw | {"status": "withdrawn"}


def file(*entries):
    return {"schema_version": 1, "entries": list(entries)}


def book(*entries, heroes=None, reviews=None, today=DAY):
    return KnowledgeBook(parse_entries(file(*entries)), heroes or catalog(), reviews, today)


def ids(items):
    return [item.id for item in items]


def test_the_shipped_file_is_valid_and_reviewed_by_nobody_but_the_owner():
    for item in load_entries():
        assert item.status is not Status.REVIEWED or item.reviewed_on


def test_a_whole_entry_is_read():
    [item] = parse_entries(file(entry(roles={"sample:1": ["tank", "opener"]})))
    assert item.heroes == ("sample:1",) and item.against == ("sample:2",)
    assert item.roles == (("sample:1", ("opener", "tank")),)
    assert item.sources[0].published is None and item.history[0].note == "First version."


@pytest.mark.parametrize(("changes", "reason"), [
    ({"sources": []}, "names no source"),
    ({"why": " "}, "reason \\(why\\) is missing"),
    ({"why": "He is picked often. His win rate is high!"}, "popularity or a win rate is its"),
    ({"limits": []}, "names no limit"),
    ({"kind": "tier"}, "kind must be one of: counter, synergy, composition"),
    ({"status": "reviewed"}, "without the day of the owner's review"),
    ({"reviewed_on": "2027-01-05"}, "only proposed"),
    ({"trust": "verified"}, "only the owner's review"),
    ({"trust": "official"}, "without a source of the publisher"),
    ({"trust": "unknown"}, "cannot be unknown"),
    ({"sources": [source()]}, "one source alone is uncertain"),
    ({"rests_on": []}, "a balance change could not be noticed"),
    ({"rests_on": [basis(7)]}, "a hero it does not name"),
    ({"rests_on": [basis(1), basis(1)]}, "same skill or effect twice"),
    ({"rests_on": [basis(1) | {"fingerprint": "abc"}]}, "not a SHA-256"),
    ({"rests_on": [basis(1) | {"skill": True}]}, "number from 1 to 9"),
    ({"heroes": ["Sample Hero 1"]}, "hero IDs"),
    ({"heroes": ["sample:1", "sample:1"]}, "names a hero twice"),
    ({"heroes": []}, "needs 1 to 5 heroes"),
    ({"against": []}, "says against whom"),
    ({"roles": {"sample:5": ["opener"]}}, "roles must belong"),
    ({"roles": {"sample:1": "opener"}}, "must be a list"),
    ({"roles": {"sample:1": []}}, "list of different roles"),
    ({"roles": {"sample:1": ["tank", "tank"]}}, "list of different roles"),
    ({"roles": {"sample:1": ["healer"]}}, "a role must be one of: opener, damage dealer"),
    ({"roles": {"sample:1": [["tank"]]}}, "a role must be one of"),
    ({"why": "Wins 60% of battles against her."}, "win rate is its only reason"),
    ({"rests_on": [{"effect": "Sample Shield"}]}, "missing: fingerprint"),
    ({"rests_on": [shield() | {"hero": "sample:1"}]}, "unknown fields: hero"),
    ({"rests_on": [shield(), shield()]}, "same skill or effect twice"),
    ({"history": []}, "no history"),
    ({"history": [{"day": "2027-01-02", "change": "corrected", "note": "x"}]}, "begin with being"),
    ({"status": "withdrawn"}, "do not agree"),
    ({"checked_on": "2.1.2027"}, "must be a date"),
    ({"season": None}, "season is missing"),
    ({"claim": "Two\nlines"}, "not text"),
    ({"claim": "x" * 301}, "longer than 300"),
    ({"confidence": "certain"}, "confidence must be one of"),
    ({"sources": [source(url="http://example.invalid"), source(2)]}, "https:// link"),
    ({"sources": [source(url="https://a b"), source(2)]}, "https:// link"),
    ({"sources": [source(url="javascript:alert(1)"), source(2)]}, "https:// link"),
    ({"sources": [source(url="https://onstove.com@example.invalid/"), source(2)]}, "https:// link"),
    ({"sources": [source(url="https://example.invalid/'onclick=1"), source(2)]}, "https:// link"),
    ({"pick_rate": 0.4}, "unknown fields: pick_rate"),
])
def test_unsupported_entries_are_refused_with_the_reason(changes, reason):
    with pytest.raises(KnowledgeError, match=f"counter-a: .*{reason}"):
        parse_entries(file(entry() | changes))


def test_synergies_and_compositions_have_their_own_shape():
    parse_entries(file(entry("synergy-a", (1, 2)), entry("composition-a", (1, 2, 3))))
    for bad, reason in ((entry("synergy-a", (1,)), "2 to 5"),
                        (entry("composition-a", (1, 2)), "3 to 5"),
                        (entry("synergy-a", (1, 2), id="counter-a"), "must look like synergy-"),
                        (entry("synergy-a", (1, 2)) | {"against": ["sample:3"]},
                         "only a counter")):
        with pytest.raises(KnowledgeError, match=reason):
            parse_entries(file(bad))


def test_official_needs_the_publishers_own_page():
    sources = [source(url="https://epic7.onstove.com/en/gg")]
    parse_entries(file(entry(trust="official", sources=sources)))
    for address in ("https://onstove.com.example.invalid/", "https://notonstove.com/"):
        with pytest.raises(KnowledgeError, match="publisher"):
            parse_entries(file(entry(trust="official", sources=[source(url=address)])))


def test_every_problem_is_named_and_one_refuses_the_whole_file():
    with pytest.raises(KnowledgeError) as caught:
        parse_entries(file(entry(), entry(sources=[], limits=[]), "nonsense"))
    problems = " | ".join(caught.value.problems)
    for text in ("appears twice", "no source", "no limit", "Entry 3: it must be an object"):
        assert text in problems


@pytest.mark.parametrize(("why", "only"), [
    ("Everyone picks her. Her pick rate is 40%", False),  # the first says nothing of rates
    ("Very popular in the meta.", True),
    ("Her pick rate rose\nShe is often picked with him.", True),
    ("Popular. Her second skill strips all buffs.", False),
    ("Wins 60% of battles against her.", True),
    ("She has 61.5 % against him", True),
    ("In 40 of 60 matches she won.", True),
    ("Their win rate together is high.", True),
    ("She usually wins this. She won most fights.", True),
    ("Her first skill gives 30% Combat Readiness after each attack.", False),
    ("At the start of the battle he gains 50% Speed.", False),
    ("Deals 20% more damage against her.", False),
])
def test_popularity_is_told_from_a_mechanism(why, only):
    assert only_popularity(why) is only


@pytest.mark.parametrize("content", [
    b"", b"[]", b"{", b'{"schema_version": 2, "entries": []}', b'{"schema_version": 1}',
    b'{"schema_version": true, "entries": []}', b'{"schema_version": 1, "entries": {}}',
    b'{"schema_version": 1, "schema_version": 1, "entries": []}', b"\xff\xfe",
    b"[" * 100_000,
])
def test_a_bad_file_leaves_an_empty_library_and_says_why(tmp_path, content):
    path = tmp_path / "entries.json"
    path.write_bytes(content)
    library, problem = open_book(catalog(), tmp_path, path)
    assert library.items == () and "refused" in problem


def test_only_reviewed_entries_are_given_out():
    library = book(reviewed(), entry("counter-b"), gone(reviewed("counter-c")),
                   reviewed("synergy-a", (1, 3)), reviewed("composition-a", (1, 4, 5)))
    assert ids(library.counters_to("sample:2")) == ["counter-a"]
    assert ids(library.strong_against("sample:1")) == ["counter-a"]
    assert library.counters_to("sample:1") == []
    assert ids(library.good_with("sample:3")) == ["synergy-a"]
    assert ids(library.compositions(["sample:4"])) == ["composition-a"]
    assert library.compositions(["sample:2"]) == []
    assert ids(library.withdrawn("sample:2")) == ["counter-c"]
    [item] = library.counters_to("sample:2")
    assert (item.trust, item.confidence, item.reviewed_on) == (
        Trust.COMMUNITY, "medium", date(2027, 1, 5))


def test_the_closest_composition_and_the_best_evidence_come_first():
    library = book(reviewed("composition-a", (1, 4, 5)), reviewed("composition-b", (1, 2, 3)),
                   reviewed("counter-a", confidence="low"), reviewed("counter-b", trust="verified"),
                   reviewed("counter-c", confidence="high"))
    assert ids(library.compositions(["sample:1", "sample:2"])) == ["composition-b", "composition-a"]
    assert len(library.compositions()) == 2
    assert ids(library.counters_to("sample:2")) == ["counter-b", "counter-c", "counter-a"]


def test_a_changed_skill_text_flags_the_entries_that_rest_on_it():
    entries = reviewed(), reviewed("counter-b", (3,))
    assert not any(item.check_again for item in book(*entries).items)
    library = book(*entries, heroes=catalog(h1="Sample new text"))
    first, second = library.counters_to("sample:2")  # the flagged one comes last, still marked
    assert (first.id, second.id) == ("counter-b", "counter-a")
    assert second.check_again and "skill 1 of Sample Hero 1" in second.to_check[0]
    assert ids(library.to_review()) == ["counter-a"]


def test_a_later_balance_change_flags_what_the_text_cannot_show():
    """A shorter cooldown changes no description, but the hero data knows the day."""
    def heroes(day):
        return parse_catalog(dataset(hero(1, skills=[
            {"slot": 1, "name": None, "description": text_of(1)}], changes=[day]), hero(2)),
            approved=frozenset())
    assert not book(reviewed(), heroes=heroes("2027-01-02")).items[0].check_again
    assert not book(reviewed(), heroes=heroes("2027-03-01")).items[0].check_again  # announced
    [item] = book(reviewed(), heroes=heroes("2027-01-20")).items
    assert "balance change on 2027-01-20" in item.to_check[0]


def test_a_missing_skill_text_is_said_not_passed_over():
    [item] = book(reviewed(), heroes=parse_catalog(dataset(), approved=frozenset())).items
    assert "cannot be compared" in item.to_check[0]
    assert fingerprint(Skill(1, None, None)) is None


def test_unknown_heroes_are_named_and_kept():
    library = book(reviewed(heroes=(1,), against=(99,)))
    [item] = library.counters_to("sample:99")
    assert item.unknown == ("sample:99",)
    assert library.name("sample:99") == "Unknown hero (sample:99)"


def test_the_owner_decides_in_the_app_and_it_lasts(tmp_path):
    library = book(entry(), entry("counter-b"), entry("counter-c"), reviews=Reviews(tmp_path))
    assert ids(library.to_review()) == ["counter-a", "counter-b", "counter-c"]
    library = library.decide(library.get("counter-a"), Verdict.APPROVED, DAY)
    library = library.decide(library.get("counter-b"), Verdict.APPROVED, DAY, seen_in_game=True)
    library = library.decide(library.get("counter-c"), Verdict.REJECTED, DAY)
    again = book(entry(), entry("counter-b"), entry("counter-c"), reviews=Reviews(tmp_path))
    for one in (library, again):
        assert ids(one.counters_to("sample:2")) == ["counter-b", "counter-a"]
        assert [i.trust for i in one.counters_to("sample:2")] == [Trust.VERIFIED, Trust.COMMUNITY]
        assert one.get("counter-c").status is Status.WITHDRAWN and one.to_review() == []


def test_put_off_entries_come_last():
    library = book(entry(), entry("counter-b"), reviews=Reviews())
    library = library.decide(library.get("counter-a"), Verdict.LATER, DAY)
    assert ids(library.to_review()) == ["counter-b", "counter-a"]
    library = library.decide(library.get("counter-b"), Verdict.LATER, DAY)
    assert ids(library.to_review()) == ["counter-a", "counter-b"]
    assert library.counters_to("sample:2") == []


def test_a_decision_survives_updates_until_the_entry_changes(tmp_path):
    library = book(entry(), reviews=Reviews(tmp_path))
    library.decide(library.get("counter-a"), Verdict.APPROVED, DAY)
    longer = entry()
    longer["history"].append({"day": "2027-01-03", "change": "corrected", "note": "Spelling"})
    assert book(longer, entry("counter-b"), reviews=Reviews(tmp_path)).get("counter-a").usable
    other = book(entry(claim="Something else."), reviews=Reviews(tmp_path)).get("counter-a")
    assert not other.usable and other.changed and other.waits


def test_approving_a_flagged_entry_settles_it_for_the_new_text():
    heroes = catalog(h1="Sample new text")
    library = book(reviewed(), heroes=heroes, reviews=Reviews())
    assert library.items[0].check_again
    library = library.decide(library.items[0], Verdict.APPROVED, DAY)
    assert not library.items[0].check_again and library.to_review() == []
    later = book(reviewed(), heroes=catalog(h1="Sample third text"), reviews=library.reviews)
    assert later.items[0].check_again


def test_approving_without_a_skill_text_does_not_ask_for_ever():
    library = book(entry(), heroes=parse_catalog(dataset(hero(1), hero(2)), approved=frozenset()),
                   reviews=Reviews())
    library = library.decide(library.items[0], Verdict.APPROVED, DAY)
    assert library.to_review() == [] and library.items[0].usable


def test_the_file_wins_once_the_owner_has_reviewed_it_again():
    old = Reviews()
    rejected = Decision("counter-a", parse_entries(file(entry()))[0].digest, Verdict.REJECTED,
                        date(2027, 1, 3))
    old.record(rejected)
    assert book(reviewed(), reviews=old).items[0].usable
    assert not book(entry(), reviews=old).items[0].usable


def test_undo_and_notes(tmp_path):
    reviews = Reviews(tmp_path)
    library = book(entry(), reviews=reviews)
    reviews.set_note("counter-a", "  Ask Sample friend ")
    library = library.renewed()
    assert library.items[0].note == "Ask Sample friend"
    library = library.decide(library.items[0], Verdict.REJECTED, DAY)
    assert reviews.decisions[-1].note == "Ask Sample friend"
    assert reviews.undo().verdict is Verdict.REJECTED and reviews.undo() is None
    assert library.renewed().items[0].waits
    assert Reviews(tmp_path).notes == {"counter-a": "Ask Sample friend"}
    reviews.set_note("counter-a", "")
    assert Reviews(tmp_path).notes == {}


def test_damaged_reviews_fall_back_and_are_never_overwritten(tmp_path):
    reviews = Reviews(tmp_path)
    library = book(entry(), entry("counter-b"), reviews=reviews)
    library = library.decide(library.items[0], Verdict.APPROVED, DAY)
    library.decide(library.items[1], Verdict.APPROVED, DAY)
    path = tmp_path / REVIEWS_FILE
    path.write_text("{damaged", encoding="utf-8")
    again = Reviews(tmp_path)
    assert len(again.decisions) == 1 and "could not be read" in again.problem
    assert path.read_text(encoding="utf-8") == "{damaged"  # looking changes nothing
    again.set_note("counter-a", "x")
    assert (path.parent / "reviews.damaged-1.json").read_text(encoding="utf-8") == "{damaged"
    assert Reviews(tmp_path).problem is None and len(Reviews(tmp_path).decisions) == 1


def test_a_failed_save_changes_nothing(tmp_path, monkeypatch):
    reviews = Reviews(tmp_path)
    library = book(entry(), entry("counter-b"), reviews=reviews)
    library = library.decide(library.items[0], Verdict.APPROVED, DAY)

    def broken(*_):
        raise OSError("disk full")
    monkeypatch.setattr("draftiqe7.knowledge.reviews.write_json", broken)
    with pytest.raises(KnowledgeError, match="disk full"):
        library.decide(library.items[1], Verdict.APPROVED, DAY)
    assert len(reviews.decisions) == 1 == len(Reviews(tmp_path).decisions)


def test_exported_decisions_are_merged_into_the_file(tmp_path):
    raw = file(entry(), entry("counter-b"), entry("counter-c"), entry("counter-d"))
    heroes = catalog(h1="Sample new text")
    reviews = Reviews(tmp_path)
    library = book(*raw["entries"], heroes=heroes, reviews=reviews)
    reviews.set_note("counter-c", "She resists it.")
    library = library.decide(library.get("counter-a"), Verdict.APPROVED, DAY, seen_in_game=True)
    library = library.decide(library.get("counter-c"), Verdict.REJECTED, DAY)
    library = library.decide(library.get("counter-d"), Verdict.APPROVED, DAY)
    raw["entries"][3]["claim"] = "Changed in the meantime."
    target, shipped = tmp_path / "decisions.json", tmp_path / "entries.json"
    assert reviews.export(target) == 3
    shipped.write_text(json.dumps(raw), encoding="utf-8")
    assert main(["merge", str(shipped), str(target)]) == 0

    done = json.loads(shipped.read_text(encoding="utf-8"))
    a, b, c, d = parse_entries(done)
    assert (a.status, a.trust, a.reviewed_on) == (Status.REVIEWED, Trust.VERIFIED, DAY)
    assert "Checked again" in a.history[-1].note and not book(*done["entries"], heroes=heroes)\
        .get("counter-a").check_again
    assert (b.status, d.status) == (Status.PROPOSED, Status.PROPOSED)
    assert c.status is Status.WITHDRAWN and "She resists it." in c.history[-1].note
    check_follows(raw, done, reviews.decisions)
    # The PC that made the decisions shows the same with the new file.
    assert book(*done["entries"], heroes=heroes, reviews=reviews).get("counter-a").usable


def test_merging_names_what_does_not_fit():
    raw = file(entry(), gone(entry("counter-b")), reviewed("counter-c"))
    digests = {item.id: item.digest for item in parse_entries(raw)}
    decisions = [Decision(name, digests.get(name, "0" * 64), Verdict.APPROVED, date(2027, 1, 4))
                 for name in ("counter-b", "counter-c", "counter-x")]
    result, left = merged(raw, decisions)
    assert result == raw
    assert [line.split(":")[0] for line in left] == ["counter-b", "counter-c", "counter-x"]


def test_corrections_and_withdrawals_keep_history():
    raw = file(reviewed(), entry("counter-b"))
    before = copy.deepcopy(raw)
    better = corrected(raw, "counter-a", {"claim": "A better claim."}, DAY, "Wrong skill named.")
    [item, _] = parse_entries(better)
    assert (item.status, item.reviewed_on) == (Status.PROPOSED, None)  # asks the owner again
    assert "Wrong skill named." in item.history[-1].note
    assert "Claim before: Claim of counter-a." in item.history[-1].note
    ended = withdrawn(better, "counter-a", DAY, "Removed from the game.")
    assert [c.what for c in parse_entries(ended)[0].history] == ["added", "corrected", "withdrawn"]
    assert raw == before
    check_follows(raw, better)
    check_follows(better, ended)
    with pytest.raises(KnowledgeError, match="not the review"):
        corrected(raw, "counter-a", {"status": "reviewed"}, DAY, "x")
    with pytest.raises(KnowledgeError, match="no longer verified"):
        corrected(file(reviewed(trust="verified")), "counter-a", {"season": "Later"}, DAY, "x")


def test_a_new_file_may_not_forget_or_review_itself():
    raw = file(reviewed(), entry("counter-b"))
    quiet = copy.deepcopy(raw)
    quiet["entries"][0]["claim"] = "Changed quietly."
    kept = copy.deepcopy(quiet)
    kept["entries"][0]["history"].append(
        {"day": "2027-01-06", "change": "corrected", "note": "But still called reviewed."})
    rewritten = copy.deepcopy(raw)
    rewritten["entries"][1]["history"][0]["note"] = "Another story."
    for after, reason in ((file(raw["entries"][0]), "removed"), (quiet, "without a line"),
                          (kept, "after the owner's review"), (rewritten, "history was changed")):
        with pytest.raises(KnowledgeError, match=reason):
            check_follows(raw, after)
    check_follows(raw, raw)


def test_patch_history_of_the_whole_library():
    library = book(gone(entry()), entry("synergy-a", (1, 3)), reviews=Reviews())
    library = library.decide(library.get("synergy-a"), Verdict.APPROVED, DAY)
    lines = [(line.day.isoformat(), line.what, line.item.id) for line in library.changes()]
    assert lines == [("2027-02-01", "Approved by you", "synergy-a"),
                     ("2027-01-09", "Withdrawn", "counter-a"),
                     ("2027-01-02", "Added", "counter-a"), ("2027-01-02", "Added", "synergy-a")]


def test_coverage_counts_only_fresh_reviewed_entries():
    library = book(reviewed(), reviewed("synergy-a", (2, 3)), entry("counter-b", (4,), (3,)),
                   reviewed("counter-c", (5,), (6,)), reviewed("synergy-b", (6, 5)),
                   heroes=catalog(h5="Sample new text"))
    report = library.coverage(["sample:2", "sample:3", "sample:6"])
    two, three, six = report.heroes
    assert two.covered and (two.counters, two.synergies) == (1, 1)
    assert not three.covered and three.proposed == 1
    assert not six.covered and (six.counters, six.to_check) == (0, 1)
    assert (report.covered, report.complete) == (1, False)
    assert "1 of 3" in report.text() and "missing  Sample Hero 3" in report.text()


def test_copied_skill_texts_are_found_before_they_ship(tmp_path, capsys):
    raw = file(entry(), entry("counter-b", why=f"It works: {text_of(1)}"))
    assert [line.split(":")[0] for line in copied_texts(raw, catalog())] == ["counter-b"]
    path = tmp_path / "entries.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert main(["check", str(path)]) == 0
    assert "2 proposed" in capsys.readouterr().out
    path.write_text(json.dumps(file(entry(sources=[]))), encoding="utf-8")
    assert main(["check", str(path)]) == 2
    assert "names no source" in capsys.readouterr().err


def test_a_long_history_is_never_refused_and_a_long_note_still_merges():
    raw = file(entry())
    for number in range(40):
        raw = corrected(raw, "counter-a", {"claim": f"Claim {number}."}, DAY, "x" * 2000)
    [item] = parse_entries(raw)
    assert len(item.history) == 41
    decision = Decision("counter-a", item.digest, Verdict.REJECTED, DAY, note="n" * 2000)
    result, left = merged(raw, [decision])
    assert not left and parse_entries(result)[0].status is Status.WITHDRAWN


def test_a_pasted_note_is_cleaned_not_refused():
    reviews = Reviews()
    reviews.set_note("counter-a", "one\ttwo\x00\nthree\r")
    assert reviews.notes == {"counter-a": "one two \nthree"}


def test_research_can_add_proposals_but_decide_nothing(tmp_path, capsys):
    shipped, proposals = tmp_path / "entries.json", tmp_path / "proposals.json"
    shipped.write_text(json.dumps(file(reviewed())), encoding="utf-8")
    again = entry(claim="A corrected claim.")
    again["history"].append({"day": "2027-01-20", "change": "corrected", "note": "New season."})
    proposals.write_text(json.dumps(file(again, entry("synergy-a", (1, 2)))), encoding="utf-8")
    assert main(["add", str(shipped), str(proposals)]) == 0
    assert "2 proposals" in capsys.readouterr().out
    first, second = load_entries(shipped)
    assert (first.claim, first.status) == ("A corrected claim.", Status.PROPOSED)
    assert second.id == "synergy-a"

    raw = file(reviewed())
    assert with_proposals(raw, file(entry())) == (raw, [])  # the owner's review stays
    with pytest.raises(KnowledgeError, match="cannot decide"):
        with_proposals(raw, file(reviewed("counter-b")))
    quiet = file(entry("counter-b"))
    with pytest.raises(KnowledgeError, match="without a line"):
        with_proposals(quiet, file(entry("counter-b", claim="Changed quietly.")))


def test_filters_ask_only_for_the_heroes_beside_the_one_looked_up():
    library = book(reviewed(), reviewed("counter-b", (3, 4)), reviewed("counter-c", (5,)),
                   reviewed("synergy-a", (2, 3)))
    roster = {f"sample:{n}": RosterEntry(f"sample:{n}", readiness, away) for n, readiness, away in (
        (1, Readiness.BUILT, False), (3, Readiness.READY, False), (4, Readiness.READY, True))}

    def shown(filters, built=False, items=None):
        found, hidden = split(items or library.counters_to("sample:2"), filters, "sample:2",
                              roster, built)
        return ids(found), hidden
    assert shown(Filters())[1] == 0
    assert shown(Filters(owned=True)) == (["counter-a", "counter-b"], 1)
    assert shown(Filters(ready=Ready.DRAFT)) == ([], 3)  # one of the two is unavailable
    assert shown(Filters(ready=Ready.DRAFT), built=True) == (["counter-a"], 2)
    assert shown(Filters(ready=Ready.READY)) == (["counter-b"], 2)
    # The hero looked up is not owned, which hides nothing.
    assert shown(Filters(ready=Ready.DRAFT), items=library.good_with("sample:2")) == (
        ["synergy-a"], 0)


def test_what_can_be_drafted_comes_first_and_trust_filters():
    library = book(reviewed("counter-a", trust="verified"), reviewed("counter-b", (3,)),
                   reviewed("counter-c", (4,), trust="uncertain"))
    roster = {"sample:3": RosterEntry("sample:3", Readiness.READY)}
    items = library.counters_to("sample:2")
    assert ids(split(items, Filters(), "sample:2", roster, False)[0]) == [
        "counter-b", "counter-a", "counter-c"]
    for least, many in ((Trust.VERIFIED, 1), (Trust.COMMUNITY, 2), (Trust.UNCERTAIN, 3)):
        assert len(split(items, Filters(trust=least), "sample:2", roster, False)[0]) == many


def test_filters_are_remembered_and_anything_strange_filters_nothing():
    heroes = parse_catalog(dataset(hero(1, element="Sample Red"), hero(2)), approved=frozenset())
    for filters in (Filters(), Filters("Sample Red", None, True, Ready.DRAFT, Trust.COMMUNITY)):
        assert Filters.from_text(filters.to_text(), heroes) == filters
        assert filters.active is (filters != Filters())
    for text in (None, "", "{", "[]", "7", '{"element": "Sample Gone", "ready": "x", "trust": []}',
                 '{"element": ["a"], "owned": "yes", "ready": {}}', "[" * 100_000):
        assert Filters.from_text(text, heroes) == Filters()


def test_a_clock_that_is_behind_does_not_lose_a_decision():
    library = book(reviewed(), heroes=catalog(h1="Sample new text"), reviews=Reviews())
    library = library.decide(library.items[0], Verdict.REJECTED, date(2027, 1, 1))
    assert library.items[0].status is Status.WITHDRAWN


def test_a_changed_effect_flags_the_entry_until_it_is_approved_again():
    raw = reviewed(rests_on=[basis(1), shield()])
    assert not book(raw, heroes=catalog(shield_text=SHIELD)).items[0].check_again
    changed = catalog(shield_text="Sample text: absorbs two invented hits.")
    library = book(raw, heroes=changed, reviews=Reviews())
    [reason] = library.items[0].to_check
    assert "effect Sample Shield is not the one" in reason
    assert "cannot be compared" in book(raw).items[0].to_check[0]
    library = library.decide(library.items[0], Verdict.APPROVED, DAY)
    assert not library.items[0].check_again
    result, left = merged(file(raw), library.reviews.decisions)
    assert not left and not book(*result["entries"], heroes=changed).items[0].check_again
    assert copied_texts(file(entry(why=SHIELD * 2 + " So it holds.")),
                        catalog(shield_text=SHIELD * 2), words=4)


def test_an_unreviewed_claim_never_looks_approved():
    """The owner approved something. A later version says something else."""
    library = book(entry(), reviews=Reviews())
    library = library.decide(library.items[0], Verdict.APPROVED, DAY)
    later = book(entry(claim="A new claim."), reviews=library.reviews)
    assert later.changes() == []  # it waits in the review, and only there
    again = book(reviewed(claim="A new claim."), reviews=library.reviews)
    assert [(line.what, line.same) for line in again.changes()] == [
        ("Approved by you", False), ("Added", True)]


def test_a_decision_can_be_changed_later():
    library = book(entry(), reviews=Reviews())
    for verdict, status in ((Verdict.REJECTED, Status.WITHDRAWN),
                            (Verdict.APPROVED, Status.REVIEWED),
                            (Verdict.REJECTED, Status.WITHDRAWN)):
        library = library.decide(library.items[0], verdict, DAY)
        assert library.items[0].status is status


def test_a_withdrawn_entry_comes_back_only_by_a_newer_decision():
    first = book(entry(), reviews=Reviews())
    first = first.decide(first.items[0], Verdict.APPROVED, date(2027, 3, 1))
    raw = gone(entry())
    library = book(raw, reviews=first.reviews)
    assert library.items[0].status is Status.WITHDRAWN  # the approval did not know of it
    assert merged(file(raw), first.reviews.decisions)[1] == ["counter-a: it is already withdrawn"]
    library = library.decide(library.items[0], Verdict.APPROVED, date(2027, 1, 1))
    assert library.items[0].usable
    result, left = merged(file(raw), library.reviews.decisions)
    [item] = parse_entries(result)
    assert not left and item.status is Status.REVIEWED
    assert "Approved again" in item.history[-1].note
    check_follows(file(raw), result, library.reviews.decisions)


def test_nobody_reviews_by_editing_the_file(tmp_path, capsys):
    raw = file(entry())
    by_hand = file(reviewed())
    with pytest.raises(KnowledgeError, match="only the owner's decision"):
        check_follows(raw, by_hand)
    with pytest.raises(KnowledgeError, match="only the owner's decision"):
        check_follows(file(), by_hand)  # nor by adding it as reviewed
    with pytest.raises(KnowledgeError, match="only the owner's decision"):
        check_follows(file(reviewed()), file(reviewed() | {"reviewed_on": "2027-01-06"}))
    library = book(entry(), reviews=Reviews())
    decisions = library.decide(library.items[0], Verdict.APPROVED, DAY).reviews
    result = merged(raw, decisions.decisions)[0]
    check_follows(raw, result, decisions.decisions)
    with pytest.raises(KnowledgeError, match="only the owner's decision"):
        check_follows(raw, result)
    paths = [tmp_path / name for name in ("new.json", "old.json", "decisions.json")]
    for path, content in zip(paths, (result, raw), strict=False):
        path.write_text(json.dumps(content), encoding="utf-8")
    decisions.export(paths[2])
    assert main(["follows", *map(str, paths)]) == 0
    assert main(["follows", *map(str, paths[:2])]) == 2
    assert "only the owner's decision" in capsys.readouterr().err


@pytest.fixture
def locked(monkeypatch):
    """Files that cannot be opened at the moment, as when another program holds them."""
    names, real = set(), reviews_module.read_json

    def reading(path, what):
        if path.name in names:
            raise UnreadableError(f"{what} could not be opened") from PermissionError(13, "in use")
        return real(path, what)
    monkeypatch.setattr(reviews_module, "read_json", reading)
    monkeypatch.setattr(reviews_module, "_PAUSE", 0)
    return names


def two_decisions(folder):
    library = book(entry(), entry("counter-b"), reviews=Reviews(folder))
    for item in library.items:
        library = library.decide(library.get(item.id), Verdict.APPROVED, DAY)
    return folder / REVIEWS_FILE


def test_a_file_in_use_loses_nothing(tmp_path, locked):
    path = two_decisions(tmp_path)
    before = path.read_bytes()
    locked.add(path.name)
    reviews = Reviews(tmp_path)
    assert len(reviews.decisions) == 1 and "newest ones could be lost" in reviews.problem
    library = book(entry(), entry("counter-b"), entry("counter-c"), reviews=reviews)
    for change in (lambda: library.decide(library.items[2], Verdict.REJECTED, DAY),
                   lambda: reviews.set_note("counter-a", "x"), reviews.undo,
                   lambda: reviews.export(tmp_path / "out.json")):
        with pytest.raises(KnowledgeError, match="nothing is saved"):
            change()
    assert path.read_bytes() == before and len(list(path.parent.iterdir())) == 2
    locked.clear()  # and once it is free, the newest decisions are there again
    library = library.decide(library.items[2], Verdict.REJECTED, DAY)
    assert len(Reviews(tmp_path).decisions) == 3 and reviews.problem is None


def test_a_file_that_is_free_again_in_a_moment_is_simply_read(tmp_path, monkeypatch):
    two_decisions(tmp_path)
    real, calls = reviews_module.read_json, []

    def busy_twice(path, what):
        calls.append(path)
        if len(calls) < 3:
            raise UnreadableError("in use") from PermissionError(13, "in use")
        return real(path, what)
    monkeypatch.setattr(reviews_module, "read_json", busy_twice)
    monkeypatch.setattr(reviews_module, "_PAUSE", 0)
    reviews = Reviews(tmp_path)
    assert len(reviews.decisions) == 2 and reviews.problem is None and not reviews.unreadable


def test_the_copy_before_may_be_in_use_too(tmp_path, locked):
    path = two_decisions(tmp_path)
    path.write_text("{damaged", encoding="utf-8")
    locked.add("reviews.previous.json")
    reviews = Reviews(tmp_path)
    with pytest.raises(KnowledgeError, match="nothing is saved"):
        reviews.set_note("counter-a", "x")
    assert path.read_text(encoding="utf-8") == "{damaged"


def test_two_damaged_files_are_both_kept(tmp_path):
    path = two_decisions(tmp_path)
    previous = path.with_name("reviews.previous.json")
    path.write_text("{one", encoding="utf-8")
    previous.write_text("{two", encoding="utf-8")
    reviews = Reviews(tmp_path)
    assert reviews.decisions == [] and "may be missing" in reviews.problem
    reviews.set_note("counter-a", "x")
    reviews.set_note("counter-a", "y")
    kept = {file.read_text(encoding="utf-8") for file in path.parent.glob("reviews.damaged-*")}
    assert kept == {"{one", "{two"} and Reviews(tmp_path).notes == {"counter-a": "y"}


def test_the_knowledge_file_belongs_to_the_installed_package():
    project = tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text(
        encoding="utf-8"))
    assert "knowledge/*.json" in project["tool"]["setuptools"]["package-data"]["draftiqe7"]
