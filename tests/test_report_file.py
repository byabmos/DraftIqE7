"""The report file: what is in it, and that a strange one is refused."""

import sys
import zipfile
from datetime import datetime
from pathlib import Path

import pytest

from coach_world import CATALOG, EVERYBODY, MINE, THEIRS, drafted, matches
from draftiqe7 import edition
from draftiqe7.coach.ahead import Cancelled
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import Situation
from draftiqe7.diagnostics import Report
from draftiqe7.draft.state import Draft, Side
from draftiqe7.report import file as reports
from draftiqe7.report.file import (
    Category,
    Part,
    ReportError,
    clean,
    compose,
    file_name,
    load,
    save,
)
from draftiqe7.roster import Readiness, RosterEntry
from draftiqe7.report.story import Look, key, own_heroes, story
from stats_samples import sid

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import read_report  # noqa: E402

NOW = datetime(2026, 12, 26, 9, 15)
PNG = b"\x89PNG\r\n\x1a\n" + b"invented"
NAMES = {hero.id: hero.name for hero in CATALOG.heroes}


@pytest.fixture(autouse=True)
def tester(monkeypatch):
    monkeypatch.setattr(edition, "_current", edition.Edition.TESTER)


def plain(text):
    return text


def name(hero):
    return NAMES.get(hero, hero)


# What turns the edition on


def test_only_the_whole_small_file_turns_the_tester_version_on(tmp_path, monkeypatch):
    marker = tmp_path / edition.MARKER
    assert edition.start(tmp_path) is edition.Edition.NORMAL
    for damaged in (b"", b"something else", b"DRAFTIQ tester", b"\xff\xfe\x00",
                    b"DRAFTIQ tester version" + b"x" * 5000):
        marker.write_bytes(damaged)
        assert edition.start(tmp_path) is edition.Edition.NORMAL, damaged
    marker.unlink()
    marker.mkdir()
    assert edition.start(tmp_path) is edition.Edition.NORMAL
    marker.rmdir()
    marker.write_bytes(b"\xef\xbb\xbfDRAFTIQ tester version \r\nfor people")
    assert edition.start(tmp_path) is edition.Edition.TESTER and edition.is_tester()
    edition.turn_off(tmp_path)
    assert edition.is_tester()  # read once, at the start
    assert edition.start(tmp_path) is edition.Edition.NORMAL
    edition.turn_on(tmp_path)
    assert edition.start(tmp_path) is edition.Edition.TESTER


# The file


def test_a_saved_file_holds_exactly_what_was_read(tmp_path):
    made = compose(Category.WISH, "a larger clock", private=plain, about="System: invented",
                   draft="1. Sample One", heroes="Ready: 1", log="a line",
                   picture=Part("picture.png", PNG), now=NOW)
    assert made.names == ("report.txt", "about.txt", "draft.txt", "heroes.txt", "log.txt",
                          "picture.png")
    assert "Tester version\nWish, 2026-12-26 09:15\n\na larger clock" in made.parts[0].text
    path = tmp_path / file_name(Category.WISH, NOW)
    assert path.name == "DRAFTIQ wish 2026-12-26 0915.zip"
    save(made, path)
    assert load(path) == made
    assert [one.name for one in tmp_path.iterdir()] == [path.name]
    assert made.without("heroes.txt").names == tuple(
        one for one in made.names if one != "heroes.txt")


def test_private_details_are_taken_out_of_every_part(tmp_path):
    env = {"USERNAME": "invented.person", "COMPUTERNAME": "INVENTED-PC",
           "USERPROFILE": r"C:\Users\Invented Person"}
    report = Report(tmp_path, None, ["Secret Squad"], env=env)
    text = "\n".join((
        r"C:\Users\Invented Person\Desktop\a.png", "invented.person on INVENTED-PC",
        "me@example.org", "my player number is 123 456 789", "UID: 98765432", "87654321",
        "Secret Squad", "DE7K1.abcdefghijk.lmnop", "192.168.0.17", "speeds 250 300 1200"))
    made = compose(Category.BUG, text, private=report.clean, about=f"{report.about}\n{text}",
                   draft=text, heroes=text, log=text)
    assert len(made.parts) == 5
    for part in made.parts:
        for private in ("Invented Person", "invented.person", "INVENTED-PC", "example.org",
                        "123 456", "456 789", "98765432", "87654321", "Secret Squad", "DE7K1",
                        "192.168"):
            assert private not in part.text, private
        assert "speeds 250 300 1200" in part.text


def test_long_and_broken_texts_do_not_stop_a_report():
    assert clean("broken \ud83d here", plain).encode("utf-8")
    huge = compose(Category.BUG, "x" * 50_000, private=plain, log="ü line\n" * 400_000)
    assert len(huge.parts[0].text) < reports.MOST_WRITTEN + 200
    assert huge.parts[1].text.startswith("[older lines left out]")
    assert len(huge.parts[1].content) <= reports.MOST_IN_A_TEXT


# A file that comes back


def packed(tmp_path, *members, **how):
    path = tmp_path / "given.zip"
    with zipfile.ZipFile(path, "w", how.get("kind", zipfile.ZIP_DEFLATED)) as archive:
        for member, content in members:
            archive.writestr(member, content)
    return path


GOOD = ("report.txt", "DRAFTIQᴱ⁷ 0.12.1, Tester version\n\nhello")


def linked(member):
    info = zipfile.ZipInfo(member)
    info.external_attr = 0o120777 << 16
    return info


@pytest.mark.parametrize("members", [
    (), (("about.txt", "x"),), (("report.txt", "somebody else's text"),),
    (GOOD, ("../user.db", "x")), (GOOD, ("folder/draft.txt", "x")), (GOOD, ("/draft.txt", "x")),
    (GOOD, ("C:\\draft.txt", "x")), (GOOD, ("run.exe", "MZ")), (GOOD, ("Draft.txt", "x")),
    (GOOD, ("draft.txt", b"\xff\xfe\x00")), (GOOD, ("picture.png", "not a picture")),
    (GOOD, ("picture.jpg", PNG)), (GOOD, (linked("draft.txt"), "/etc/passwd")),
    (GOOD, ("log.txt", "x" * (reports.MOST_IN_A_TEXT + 1))),  # small when packed
])
def test_anything_odd_is_refused_whole(tmp_path, members, capsys):
    path = packed(tmp_path, *members)
    with pytest.raises(ReportError):
        load(path)
    assert read_report.main([str(path)]) == 1
    printed = capsys.readouterr().out
    assert printed.startswith("REFUSED") and "hello" not in printed


@pytest.mark.filterwarnings("ignore:Duplicate name")
def test_other_archives_and_damaged_ones_are_refused(tmp_path):
    for path in (packed(tmp_path, GOOD, GOOD),
                 packed(tmp_path, GOOD, kind=zipfile.ZIP_BZIP2)):
        with pytest.raises(ReportError):
            load(path)
    good = packed(tmp_path, GOOD).read_bytes()
    for content in (b"", b"PK", good[:-30], good.replace(b"PK\x01\x02", b"PK\x01\x03"),
                    good[:45] + b"\xff" * 12 + good[57:]):
        (tmp_path / "bad.zip").write_bytes(content)
        with pytest.raises(ReportError):
            load(tmp_path / "bad.zip")
    for missing in (tmp_path / "none.zip", tmp_path):
        with pytest.raises(ReportError):
            load(missing)
    with (tmp_path / "large.zip").open("wb") as file:
        file.truncate(reports.MOST_BYTES + 1)
    with pytest.raises(ReportError, match="too large"):
        load(tmp_path / "large.zip")


def test_the_tool_prints_a_report_and_nothing_that_steers_a_terminal(tmp_path, capsys):
    path = tmp_path / "r.zip"
    save(compose(Category.BUG, "red \x1b[31m and \u202e turned\x07", private=plain,
                 draft="the draft", picture=Part("picture.png", PNG)), path)
    assert read_report.main([str(path)]) == 0
    out = capsys.readouterr().out
    assert "THE TEXT" in out and "the draft" in out and "Picture: picture.png" in out
    assert not {"\x1b", "\u202e", "\x07"} & set(out)
    assert read_report.main([str(path), "--only", "draft"]) == 0
    assert "THE TEXT" not in capsys.readouterr().out
    assert read_report.main([str(path), "--picture", str(tmp_path / "p.png")]) == 0
    assert (tmp_path / "p.png").read_bytes() == PNG
    assert read_report.main([str(path), "--picture", str(tmp_path / "p.png")]) == 1


def test_a_report_of_an_older_version_is_read_too(tmp_path, capsys):
    path = packed(tmp_path, ("report.txt", "DRAFTIQᴱ⁷ problem report\nsteps to see it"),
                  ("log.txt", "a line"), ("crash.txt", "Nothing recorded."),
                  ("draft.txt", "the draft"), ("screenshot.png", PNG))
    assert read_report.main([str(path)]) == 0
    out = capsys.readouterr().out
    assert "steps to see it" in out and "CRASHES" in out and "screenshot.png" in out


# The draft in it


@pytest.fixture
def coach(tmp_path):
    return Coach(CATALOG, None, matches(tmp_path))


def situation(draft):
    return Situation(draft, EVERYBODY, group="top")


def shown(coach, draft):
    """What stood on the screen after each step."""
    found = {}
    for many in range(len(draft.actions) + 1):
        before = Draft(draft.rules, draft.first, actions=draft.actions[:many])
        advice = coach.advise(situation(before))
        thought = coach.think(situation(before), advice)
        found[key(before)] = Look(advice, name, thought if thought is not advice else None).text
    return found


def test_every_own_step_tells_what_stood_on_the_screen(coach):
    draft = drafted(MINE, picks=(1, 2, 3, 4, 5, 6, 7, 8, 9, 10), final=((MINE, 2), (THEIRS, 1)))
    text = story(draft, name, shown(coach, draft), coach, situation(draft))
    own = [action for action in draft.actions if action.side is Side.MINE]
    assert text.count("As it stood on the screen.") == len(own) + 1  # and the plan
    assert "Worked out again" not in text
    for number, action in enumerate(draft.actions, 1):
        assert f"{number}. {'Me' if action.side is Side.MINE else 'Opponent'}" in text
    assert text.count("First list") >= 5 and text.count("Thought-out list") >= 5
    assert "For: " in text and "Against: " in text and "Thought through: worth" in text
    assert "Plan for the fight" in text and "Place, front" in text
    assert '"actions": [[' in text  # to be replayed


def test_what_was_not_kept_is_worked_out_again_and_says_so(coach):
    draft = drafted(MINE, picks=(1, 2, 3, 4, 5))
    kept = shown(coach, drafted(MINE, picks=(1, 2, 3)))  # not the state before the last pick
    text = story(draft, name, kept, coach, situation(draft), "Played: before.")
    assert text.startswith("Played: before.")
    assert text.count("As it stood on the screen.") == 4  # two pre-bans, the first two picks
    assert text.count("may have been different in the match") == 1
    with pytest.raises(Cancelled):
        story(draft, name, {}, coach, situation(draft), cancelled=lambda: True)


def test_own_heroes_stand_with_readiness_and_speed():
    text = own_heroes({
        sid(1): RosterEntry(sid(1), Readiness.READY, speed=251),
        sid(2): RosterEntry(sid(2), Readiness.BUILT),
        sid(3): RosterEntry(sid(3), Readiness.READY, unavailable=True)}, name)
    assert "3 own heroes" in text and "Ready: 2" in text and "Built: 1" in text
    assert f"{name(sid(1))}, Speed 251" in text
    assert f"{name(sid(3))}, Speed not known, unavailable" in text
    assert own_heroes({}, name) == "No heroes entered.\n"
