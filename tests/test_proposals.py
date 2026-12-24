"""The checker of proposed knowledge, on invented heroes; and the form of the real file."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location("check_proposals",
                                               ROOT / "tools" / "check_proposals.py")
checker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checker)

BELL = "Rings a sample bell so that every sample enemy forgets its sample shield for two turns."
SHIELD = "Raises a sample shield over the whole sample team."
HUSH = "The sample hero hears no sample sound at all until its next sample turn has ended."
DATA = {"heroes": [
    {"id": "sample:1", "name": "Sample Ringer", "skills": [{"slot": 1, "description": BELL}]},
    {"id": "sample:2", "name": "Sample Guard", "skills": [{"slot": 2, "description": SHIELD}]},
    {"id": "sample:3", "name": "Sample Mute", "skills": [{"slot": 1, "description": None}]},
], "effects": [{"id": "sample:e1", "name": "Sample Hush", "description": HUSH}]}


def source(name, **changes):
    return {"name": name, "url": "https://example.invalid/page", "seen": "2026-01-31",
            "published": None, "says": "It says so.", **changes}


@pytest.fixture
def entry():
    return {
        "id": "counter-ringer-guard", "kind": "counter", "heroes": ["sample:1"],
        "against": ["sample:2"], "claim": "Sample Ringer takes away what Sample Guard gives.",
        "why": "The bell (skill 1) removes the shield (skill 2).",
        "limits": ["Only if the bell comes after the shield."], "roles": {"sample:1": ["debuffer"]},
        "confidence": "medium", "trust": "community", "status": "proposed", "reviewed_on": None,
        "season": "Sample Season", "checked_on": "2026-01-31",
        "sources": [source("Current skill text of Sample Ringer"),
                    source("Current skill text of Sample Guard"), source("Sample guide")],
        "rests_on": [
            {"hero": "sample:1", "skill": 1, "fingerprint": checker.fingerprint(BELL)},
            {"hero": "sample:2", "skill": 2, "fingerprint": checker.fingerprint(SHIELD)},
            {"effect": "Sample Hush", "fingerprint": checker.fingerprint(HUSH)}],
        "history": [{"day": "2026-01-31", "change": "added", "note": "First proposal."}],
    }


def check(*entries, data=DATA):
    return checker.problems({"schema_version": 1, "entries": list(entries)},
                            checker.Heroes(data))


def test_a_complete_proposal_passes(entry):
    assert check(entry) == []


def skill_only(entry):
    entry["sources"].pop()


def results_only(entry):
    entry["sources"][2]["name"] = "e7meta matchup and partner table"


def popular(entry):
    entry["why"] = "It is popular. Its win rate is high."


@pytest.mark.parametrize("spoil, problem", [
    (lambda e: e.update(heroes=["sample:9"], rests_on=e["rests_on"][1:]), "unknown hero"),
    (lambda e: e["rests_on"][0].update(fingerprint="0" * 64), "wrong fingerprint"),
    (lambda e: e["rests_on"][0].update(skill=2), "unknown skill"),
    (lambda e: e.update(rests_on=[]), "no skill it rests on"),
    (lambda e: e["sources"].pop(0), "does not cite the skill text of Sample Ringer"),
    (lambda e: e.update(sources=[]), "does not cite"),
    (skill_only, "without a guide"),
    (skill_only, "confidence must be low"),
    (results_only, "without a guide"),
    (results_only, "confidence must be low"),
    (lambda e: e["rests_on"][2].update(effect="Sample Noise"), "unknown effect"),
    (lambda e: e["rests_on"][2].update(fingerprint="0" * 64), "wrong fingerprint: effect"),
    (lambda e: e["rests_on"][2].update(hero="sample:1"), "neither a skill nor an effect"),
    (lambda e: e.update(rests_on=e["rests_on"][2:]), "no skill it rests on"),
    (lambda e: e.update(roles={"sample:1": "debuffer"}), "seven agreed"),
    (lambda e: e.update(roles={"sample:1": ["healer"]}), "seven agreed"),
    (lambda e: e.update(roles={"sample:1": []}), "seven agreed"),
    (lambda e: e.update(roles={"sample:3": ["tank"]}), "does not name"),
    (lambda e: e.update(trust="official"), "without a page of the publisher"),
    (lambda e: e.update(trust="uncertain", confidence="high"), "highly confident"),
    (popular, "only reason"),
    (lambda e: e.update(limits=[]), "no limit"),
    (lambda e: e.update(claim="x" * 301), "over 300"),
    (lambda e: e.update(why=" "), "empty text"),
    (lambda e: e["sources"][2].update(says=f"They write: {BELL}"), "words of a game text"),
    (lambda e: e.update(why=BELL.upper().replace(" ", ", ")), "words of a game text"),
    (lambda e: e.update(claim=HUSH), "words of a game text"),
    (lambda e: e.update(status="reviewed", reviewed_on="2026-01-31"), "owner's review"),
    (lambda e: e.update(kind="synergy", id="synergy-x"), "2 to 5 heroes"),
    (lambda e: e.update(against=[]), "must name opponents"),
    (lambda e: e.update(against=["sample:1"]), "names a hero twice"),
    (lambda e: e.update(id="ringer"), "needs an id"),
    (lambda e: e["sources"][2].update(url="http://example.invalid"), "https"),
    (lambda e: e["sources"][2].update(seen="31.01.2026"), "valid dates"),
    (lambda e: e.update(history=[]), "history"),
    (lambda e: e.update(extra=1), "unknown fields"),
    (lambda e: e.update(sources=[1]), "malformed"),
])
def test_a_faulty_proposal_is_refused(entry, spoil, problem):
    spoil(entry)
    assert any(problem in found for found in check(entry)), check(entry)


def test_the_same_claim_twice_is_noticed(entry):
    other = copy.deepcopy(entry)
    assert any("appears twice" in found for found in check(entry, other))
    other["id"] = "counter-another-name"
    assert check(entry, other) == ["counter-another-name: another entry makes the same claim"]


def test_a_changed_skill_text_makes_the_fingerprint_wrong(entry):
    data = copy.deepcopy(DATA)
    data["heroes"][0]["skills"][0]["description"] = "Rings two sample bells."
    assert check(entry, data=data) == [
        "counter-ringer-guard: has a wrong fingerprint: sample:1 skill 1"]


def test_command_line(entry, tmp_path, capsys):
    proposals, heroes = tmp_path / "proposals.json", tmp_path / "heroes.json"
    proposals.write_text(json.dumps({"schema_version": 1, "entries": [entry]}), "utf-8")
    heroes.write_text(json.dumps(DATA), "utf-8")
    assert checker.main([str(proposals), "--heroes", str(heroes)]) == 0
    assert "NOT checked" not in capsys.readouterr().out
    assert checker.main([str(proposals)]) == 0
    assert "NOT checked" in capsys.readouterr().out
    proposals.write_text(json.dumps({"schema_version": 1, "entries": [{}]}), "utf-8")
    assert checker.main([str(proposals), "--heroes", str(heroes)]) == 1


def test_the_real_proposals_are_well_formed_and_unreviewed():
    """Without the private hero data: names, fingerprints and overlaps are checked by hand."""
    raw = json.loads((ROOT / "docs" / "knowledge" / "proposals.json").read_text("utf-8"))
    assert raw["entries"]
    assert checker.problems(raw) == []
