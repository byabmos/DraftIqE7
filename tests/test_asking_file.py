"""One file with all drafts and answers, and what the tool makes of the files of all testers."""

import json
import sys
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

from draftiqe7 import edition
from draftiqe7.asking.bundle import Played, everything, in_text, packed
from draftiqe7.asking.told import Reply, Told
from draftiqe7.report.file import ANSWERS, Category, ReportError, clean, compose, file_name, save
from draftiqe7.tester.questions import Answer
from stats_samples import sid
from test_asking import DRAFT, PLACES, WHOLE, name, told, way

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import collect_reports  # noqa: E402

FILE = file_name(Category.DRAFTS)


@pytest.fixture(autouse=True)
def tester(monkeypatch):
    monkeypatch.setattr(edition, "_current", edition.Edition.TESTER)


SAID = (WHOLE.with_reply("why/11", Reply("answers", sid(3), "always"))
        .with_reply("why/4", Reply("know")).with_reply("nonsense", Reply(hero=sid(24)))
        .with_reply("missing", Reply(hero=sid(33))).with_reply("decided", Reply("speed"))
        .with_reply("problem", Reply(hero=sid(3))).with_reply("plan", Reply(skipped=True))
        .with_reply("places", Reply(places=tuple(reversed(PLACES)))))


def played(number=1, result="lost", said=SAID, **more):
    return Played(number, "2026-12-26 20:15", DRAFT, said, result, **more)


def data(*drafts, tester="0123abcd", made="2026-12-26 21:00", years="Longer", library=None,
         private=lambda text: text):
    given = {"you-years": Answer("How long?", years), "you-league": Answer("League?", "Champion")}
    return everything(drafts, library or {}, given, tester, made, name, private)


def write(folder, found, file="a.zip"):
    made = compose(Category.DRAFTS, in_text(found), private=lambda text: text,
                   answers=packed(found))
    save(made, folder / file)
    return folder / file


def test_text_and_data_say_the_same():
    found = data(played(note="She was too slow", went=("unlucky",), token="ab" * 8), library={
        "beats/a/b": Answer("Is A good against B?", "Yes", "first turn"),
        "you-years": Answer("How long?", "Longer")})
    text = in_text(found)
    for wanted in ("1 draft and 1 answer from", "Has played for: Longer", "World Arena, League not",
                   "Lost", "Sample Hero 08, my own way. Suggested: Sample Hero 24",
                   "Sample Hero 08 answers their Sample Hero 03. always",
                   "Was one of the suggestions nonsense? Sample Hero 24", "How it went: Unlucky",
                   "Note: She was too slow", "Is A good against B? Yes. first turn"):
        assert wanted in text, wanted
    draft = found["drafts"][0]
    assert len(draft["answers"]) == 7  # a skipped one is none
    assert found["names"][sid(33)] == name(sid(33))
    assert [one["id"] for one in found["library"]] == ["beats/a/b"]  # who answers stands above


def test_private_details_leave_every_text_and_the_data_stays_readable(tmp_path):
    def private(text):
        return clean(text, lambda one: one.replace("Secret Squad", "<profile>"))

    said = SAID.with_reply("why/4", Reply("know", words="Secret Squad, my number is 123456789"))
    found = data(played(said=said, note="Secret Squad \"quoted\" token: abc123456"),
                 private=private)
    path = write(tmp_path, found)
    with zipfile.ZipFile(path) as archive:
        both = [archive.read(one).decode("utf-8") for one in archive.namelist()]
    assert not [text for text in both if "Secret Squad" in text or "123456789" in text]
    who, drafts, _ = collect_reports.read(path)
    assert "<profile>" in drafts[0].note and who["league"] == "Champion"


def test_all_testers_together(tmp_path, capsys):
    followed = told(way(4, 1, 1, 20), way(7, 4, 4, 5, turn=2)).with_reply(
        "decided", Reply("luck"))
    question = "Is A good against B?"
    write(tmp_path, data(played(token="aa" * 8), played(2, "won", followed, token="bb" * 8),
                         library={"beats/a/b": Answer(question, "Yes", "first turn"),
                                  "sets/a": Answer("Which sets?", "I don't know")}), "a.zip")
    write(tmp_path, data(played(3, "lost", replace(SAID, replies={"why/4": Reply("know")}),
                                token="cc" * 8), tester="99999999", years="1 to 2 years",
                         library={"beats/a/b": Answer(question, "No"),
                                  "sets/a": Answer("Which sets?", words="Speed")}), "b.zip")
    # The same draft again, later, with one more answer: it counts once.
    write(tmp_path, data(played(token="aa" * 8, said=SAID.with_reply(
        "ban", Reply("same"))), made="2026-12-27 09:00"), "c.zip")
    save(compose(Category.BUG, "only a bug", private=str), tmp_path / "d.zip")
    (tmp_path / "e.zip").write_bytes(b"PK nonsense")
    assert collect_reports.main([str(tmp_path)]) == 0
    text = capsys.readouterr().out
    for wanted in ("2 testers, 3 drafts. 1 other reports, 1 files refused.",
                   "0123abcd (Longer, Champion): 2 drafts",
                   "picks 8 of 12 (67%)", "every pick as suggested: 1 of 1 (100%)",
                   "with three or more own ways: 0 of 2 (0%)", "2  I know mine better",
                   "1  answers one of theirs", "1  Sample Hero 24", "1  Sample Hero 33",
                   "2  Sample Hero 24, passed over for Sample Hero 08",
                   "Speed (lost)", "Luck (won)", "Sample Hero 02 again", "always"):
        assert wanted in text, wanted
    apart = text[text.index("THEY DISAGREE"):text.index("THE OTHER ANSWERS")]
    assert "0123abcd (Longer, Champion): Yes. first turn" in apart
    assert "99999999 (1 to 2 years, Champion): No" in apart and "Which sets?" not in apart


def test_a_folder_without_files_is_no_error(tmp_path, capsys):
    assert collect_reports.main([str(tmp_path)]) == 0
    assert "0 testers, 0 drafts" in capsys.readouterr().out
    assert collect_reports.main([str(tmp_path / "missing")]) == 2


def broken(change):
    found = json.loads(packed(data(played(token="aa" * 8), library={
        "beats/a/b": Answer("Is A good against B?", "Yes")})))
    change(found)
    return found


@pytest.mark.parametrize("change", [
    lambda d: d.update(format=2), lambda d: d.update(tester="../../x"),
    lambda d: d.update(made="now"), lambda d: d.pop("names"),
    lambda d: d.update(drafts=d["drafts"] * 101), lambda d: d.update(years="x" * 99),
    lambda d: d["drafts"][0].update(result="perhaps"),
    lambda d: d["drafts"][0].update(actions=[["pick", "mine", 3]]),
    lambda d: d["drafts"][0].update(actions=[]),  # the own steps do not fit it any more
    lambda d: d["drafts"][0]["ways"].append([1, "pick", "x"]),
    lambda d: d["drafts"][0]["answers"][0].update(id="../x"),
    lambda d: d["drafts"][0]["answers"][0].update(words="x" * 501),
    lambda d: d["drafts"][0].update(note=["x"]), lambda d: d["library"][0].update(id="a\nb"),
    lambda d: d.update(library=3),
])
def test_what_the_app_does_not_write_is_refused_whole(tmp_path, change, capsys):
    save(compose(Category.DRAFTS, "x", private=str, answers=json.dumps(broken(change))),
         tmp_path / "x.zip")
    with pytest.raises(ReportError):
        collect_reports.read(tmp_path / "x.zip")
    assert collect_reports.main([str(tmp_path)]) == 0
    assert "1 files refused" in capsys.readouterr().out


def test_nothing_printed_steers_a_terminal(tmp_path, capsys):
    write(tmp_path, data(played(note="red \x1b[31m\u202e", said=Told())))
    collect_reports.main([str(tmp_path)])
    assert not {"\x1b", "\u202e"} & set(capsys.readouterr().out)


def test_the_file_says_what_it_is():
    assert FILE.startswith("DRAFTIQ drafts 20") and ANSWERS == "answers.json"
