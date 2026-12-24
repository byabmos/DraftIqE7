"""The balance notices and how they reach the skill texts. Every notice here is invented."""

import json
import os
from datetime import UTC, date, datetime, timedelta

import pytest

from draftiqe7.ingest import adapters, patches
from draftiqe7.ingest.fetch import Answer, Fetcher, FetchError, Missing
from draftiqe7.ingest.notices import (
    Notice,
    NoticeError,
    Row,
    Section,
    mirror_notice,
    remember,
    steam_notice,
)
from draftiqe7.ingest.sources import STEAMNEWS

DAY = date(2026, 5, 7)


def steam(*blocks):
    return "".join(blocks)


def para(text):
    return f"[p]{text}[/p]"


def table(*rows):
    cells = "".join(
        "[tr]" + "".join(f'[td][p align="center"]{cell}\u00a0[/p][/td]' for cell in row) + "[/tr]"
        for row in rows)
    return f"[table]{cells}[/table]"


def page(body, title="5/7 (Thu) Update Content - News"):
    return f"<html><title>{title}</title><script>x</script>{body}</html>"


def html_table(*rows):
    return "<table>" + "".join(
        "<tr>" + "".join(f"<td><p>{cell}</p></td>" for cell in row) + "</tr>"
        for row in rows) + "</table>"


POKE = [("Poke (Before)", "Poke (After)"),
        ("Pokes the enemy, with a 50% chance to stun.",
         "Pokes the enemy, with a [b]75%[/b] chance to stun. (Edited)")]


def notice(*rows, day=DAY, heading="Sample Hero", source="steamnews"):
    return Notice(day, source, (Section(heading, tuple(rows)),))


def row(before, after, label="Poke", after_label=None, extras=()):
    return Row(label, after_label or label, before, after, extras)


def hero(*skills, **facts):
    return {"id": "sample:1", "name": "Sample Hero", "skills": [
        {"slot": slot, "name": name, "description": text, "effects": []}
        for slot, (name, text) in enumerate(skills, 1)], "notes": [], "provenance": {}, **facts}


def dataset(*heroes, **lists):
    return {"updated": "2026-06-01", "sources": [], "heroes": list(heroes),
            "effects": [{"id": "sample:stun", "name": "Stun", "kind": "debuff"}], **lists}


# Reading


def test_a_steam_post_gives_its_changes_under_their_heading():
    found = steam_notice("5/7 (Thu) Version 1 Update Content", date(2026, 5, 6), steam(
        para("[b]Sample Hero[/b]"),
        table(*POKE, ("Cooldown: 4 Turns", "Cooldown: 3 Turns")),
        para("A long explanation by the developers of why this was done, which names nobody.")))
    assert (found.day, found.source) == (DAY, "steamnews")
    [section] = found.sections
    assert section.heading == "Sample Hero"
    assert section.rows[0].after == "Pokes the enemy, with a 75% chance to stun."
    assert section.rows[0].extras == (("Cooldown: 4 Turns", "Cooldown: 3 Turns"),)


def test_a_page_of_the_mirror_is_read_the_same_way():
    body = "<p>Sample Hero</p>" + html_table(
        ("Poke (After)", "Poke (After)"),  # the publisher has headed both columns so
        ("Pokes.", "Pokes twice.")) + "<p>Other</p>" + html_table(
            ("Task", "Mission (Before)", "Mission (After)"), ("1", "Do 2", "Do 1"))
    found = mirror_notice(page(body), DAY)
    assert found.sections == (Section("Sample Hero", (row("Pokes.", "Pokes twice."),)),)


def test_a_post_without_such_tables_is_no_notice():
    assert steam_notice("Sample news", DAY, steam(
        para("Before: two. After: three."), table(("League", "Before", "After")))) is None


@pytest.mark.parametrize("broken", [
    table(("Poke (Before)", "Poke (After)")),  # no texts
    table(("Poke (Before)", "Poke (After)"), ("only one cell",)),
    table(("Poke (Before)", "Kick")),
    table(("Poke (Before)", "Poke (After)")) + para("text outside the table"),
])
def test_a_notice_of_another_form_is_refused_whole(broken):
    with pytest.raises(NoticeError):
        steam_notice("5/7 (Thu) Update", date(2026, 5, 6),
                     para("Sample Hero") + table(*POKE) + broken)


def test_the_patch_day_comes_from_the_title_and_fits_the_post():
    body = para("Sample Hero") + table(*POKE)
    assert steam_notice("1/7 (Thu) Update", date(2026, 12, 30), body).day == date(2027, 1, 7)
    for title in ("Update Content", "13/1 (Thu)", "1/7 (Thu)"):
        with pytest.raises(NoticeError):
            steam_notice(title, date(2026, 5, 6), body)


def test_another_page_than_expected_is_refused():
    for wrong in (page("<p>nothing</p>"), page("", "6/1 (Mon) Update"), "Access denied"):
        with pytest.raises(NoticeError):
            mirror_notice(wrong, DAY)


# Applying


@pytest.mark.parametrize("held, becomes, kind", [
    ("Pokes the enemy, with a 50% chance to stun.", "After", "updated"),
    ("Pokes  the enemy with a 50 % chance to stun", "After", "updated"),
    # The same change in other words: it says 50 and not 75.
    ("Attacks the enemy with a poke that has a 50% chance to stun.", "After", "updated"),
    ("Attacks the enemy with a poke that has a 75% chance to stun.", "kept", "current"),
    ("Pokes the enemy, with a 75% chance to stun.", "kept", "current"),
    ("Pokes the enemy, with a 90% chance to stun.", "kept", "check"),
])
def test_a_text_is_replaced_only_where_it_is_the_old_one(held, becomes, kind):
    data = dataset(hero(("Poke", held)))
    after = "Pokes the enemy, with a 75% chance to stun."
    report = patches.apply(data, [notice(row("Pokes the enemy, with a 50% chance to stun.",
                                             after))])
    [poke] = data["heroes"][0]["skills"]
    assert poke["description"] == (after if becomes == "After" else held)
    assert len(getattr(report, kind)) == 1
    assert data["heroes"][0]["changes"] == ["2026-05-07"]
    said = " ".join(data["heroes"][0]["notes"])
    assert ("please check in the game. The notice says: " + after in said) == (kind == "check")
    if kind == "updated":
        assert poke["source"] == "steamnews" and poke["effects"] == ["sample:stun"]
        assert [s["id"] for s in data["sources"]] == ["steamnews"]
        assert data["sources"][0]["version"] == report.applied_through == "2026-05-07"


@pytest.mark.parametrize("held", ["Pokes once.", "Pokes twice.", "Pokes three times."])
def test_a_text_changed_twice_ends_at_the_last_notice(held):
    data = dataset(hero(("Poke", held)))
    patches.apply(data, [
        notice(row("Pokes twice.", "Pokes three times."), day=date(2026, 7, 1)),
        notice(row("Pokes once.", "Pokes twice."))])
    assert data["heroes"][0]["skills"][0]["description"] == "Pokes three times."
    assert data["heroes"][0]["changes"] == ["2026-05-07", "2026-07-01"]


def test_words_left_as_they_were_need_no_checking():
    data = dataset(hero(("Poke", "Something worded quite differently.")))
    report = patches.apply(data, [notice(row("Pokes.", "Pokes."))])
    assert report.check == [] and len(report.current) == 1


def test_the_form_without_awakening_is_not_given_the_awakened_text():
    data = dataset(hero(("Poke", "Pokes the enemy once.")))
    patches.apply(data, [notice(
        row("Pokes the enemy once.", "Pokes the enemy twice."),
        row("Pokes the enemy once and grants an extra turn.",
            "Pokes the enemy twice and grants an extra turn.", "Poke (Awakened)"))])
    assert data["heroes"][0]["skills"][0]["description"] == "Pokes the enemy twice."
    other = dataset(hero(("Poke", "Pokes the enemy once.")))
    report = patches.apply(other, [notice(row(
        "Pokes the enemy once and grants an extra turn.",
        "Pokes the enemy once and grants two extra turns.", "Poke (Awakened)"))])
    assert other["heroes"][0]["skills"][0]["description"] == "Pokes the enemy once."
    assert "awakened form changed" in other["heroes"][0]["notes"][0] and report.unknown


def test_a_reworked_skill_takes_its_new_name_and_loses_what_may_not_hold():
    data = dataset(hero(("Storm", "Storms the enemy.")))
    data["heroes"][0]["skills"][0] |= {"cooldown": 5, "passive": False}
    patches.apply(data, [notice(row(
        "Storms the enemy.", "When attacked, storms back.", "Storm", "Cycle"))])
    [skill] = data["heroes"][0]["skills"]
    assert skill["name"] == "Cycle" and "cooldown" not in skill and "passive" not in skill


def test_cooldown_soulburn_and_enhancements_follow_the_notice():
    data = dataset(hero(("Poke", "Pokes.")))
    data["heroes"][0]["skills"][0] |= {
        "cooldown": 5, "soulburn": "More damage. (-10 souls)",
        "enhancements": ["+5% damage dealt", "-1 turn cooldown"]}
    patches.apply(data, [notice(
        row("Pokes.", "Pokes hard.", extras=(("Cooldown: 4 Turns", "Cooldown: 2 Turns"),)),
        row("More damage. (Consume 10 Soul)", "Ignores resistance. (Consume 20 Soul)",
            "Poke (Soulburn)"),
        row("- +5% damage dealt\n- -1 turn cooldown", "- +10% damage dealt\n- -1 turn cooldown",
            "Poke (Skill Enhance)"))])
    [skill] = data["heroes"][0]["skills"]
    assert skill["cooldown"] == 3  # 2 as fully enhanced, one of which the enhancement takes
    assert skill["soulburn"] == "Ignores resistance. (-20 souls)"
    assert skill["enhancements"] == ["+10% damage dealt", "-1 turn cooldown"]


def test_equipment_artifacts_and_skill_tree():
    data = dataset(
        hero(("Poke", "Pokes."), skill_tree=["Skill 1: Pokes a little harder."]),
        exclusive_equipment=[{"id": "sample:ee", "hero": "sample:1", "options": [
            "Attack: 4% to 8%", "Poke: Grants a barrier for 1 turn when using Poke."]}],
        artifacts=[{"id": "sample:a", "name": "Sample Ring",
                    "effect": "Adds 5.0% (max 10.0%) damage.", "source": "x"},
                   {"id": "sample:b", "name": "Sample Cup", "effect": "Holds tea.",
                    "source": "x"}])
    report = patches.apply(data, [Notice(DAY, "e7baron", (
        Section("Sample Hero", (
            row("When using Poke, grants a barrier for 1 turn.",
                "When using Poke, grants a barrier for 2 turns.",
                "Exclusive Equipment – Effect 1"),
            row("Pokes a bit.", "Pokes much harder.", "Sample Rune"))),
        Section("Sample Ring", (row("Adds 5-10% damage.", "Adds 8-16% damage.", "Effect(s)"),)),
        Section("Sample Cup", (row("Holds water.", "Holds coffee.", "Effect(s)"),)),
        Section("Nobody", (row("a", "b"),))))])
    assert data["exclusive_equipment"][0]["options"][1] == (
        "Poke: When using Poke, grants a barrier for 2 turns.")
    ring, cup = data["artifacts"]
    assert (ring["effect"], ring["source"]) == ("Adds 8-16% damage.", "e7baron")
    assert cup["effect"].endswith("[Changed on 2026-05-07: please check in the game.]")
    assert "Skill tree: Sample Rune changed on 2026-05-07" in data["heroes"][0]["notes"][-1]
    assert report.unknown == ["Nobody (2026-05-07)"]


def test_a_doubt_about_a_replaced_text_is_withdrawn():
    data = dataset(hero(("Poke", "Pokes once."), ("Kick", "Kicks.")))
    data["heroes"][0]["notes"] = [
        "Skill 1, 2: a newer collection may word this differently. Check it in the game."]
    patches.apply(data, [notice(row("Pokes once.", "Pokes twice."))])
    notes = data["heroes"][0]["notes"]
    assert notes[0].startswith("Skill 2: a newer collection")
    assert notes[1].startswith("Skill 1: the text is from the balance notice of 2026-05-07")


# Fetching and keeping


def test_what_was_read_stays_and_the_publisher_goes_before_a_mirror(tmp_path):
    fetch = Fetcher(tmp_path)
    old = notice(row("a", "b"), source="e7baron")
    assert remember(fetch, [old]) == [old]
    own = notice(row("a", "c"))
    later = notice(row("c", "d"), day=date(2026, 7, 1), source="e7meta")
    assert remember(fetch, [own, later]) == [own, later]
    assert remember(fetch, []) == [own, later]  # no source lists them any more
    (tmp_path / "balance-notices.json").write_text("damaged")
    assert remember(fetch, [later]) == [later]


def news(*posts):
    return json.dumps({"appnews": {"newsitems": [
        {"title": title, "date": datetime(2026, 5, 6, tzinfo=UTC).timestamp(),
         "contents": content, "feedname": feed}
        for title, content, feed in posts]}}).encode()


def test_steam_is_asked_at_most_once_a_day_and_only_the_publisher_counts(tmp_path):
    asked = []
    body = para("Sample Hero") + table(*POKE)

    def ask(url, tag):
        asked.append(url)
        return Answer(news(("5/7 (Thu) Update", body, "steam_community_announcements"),
                           ("5/7 (Thu) Fan", body, "some_blog"),
                           ("Broken", body, "steam_community_announcements")))

    now = datetime.now().astimezone()
    fetch = Fetcher(tmp_path, ask=ask, now=lambda: now)
    data = adapters.steamnews(fetch, None, None)
    assert [n.day for n in data.notices] == [DAY]
    assert data.unread == ["Broken: no day in the title"]
    adapters.steamnews(fetch, None, None)
    assert len(asked) == 1
    copy = next(path for path in tmp_path.iterdir() if not path.suffix)
    long_ago = (now - timedelta(hours=30)).timestamp()
    os.utime(copy, (long_ago, long_ago))
    adapters.steamnews(fetch, None, None)
    assert asked == [STEAMNEWS["url"]] * 2


def mirror_of(day):
    return page("<p>Sample Hero</p>" + html_table(*POKE), f"{day.month}/{day.day} (Thu) x")


def test_each_page_of_the_mirror_is_read_once_and_slowly(tmp_path):
    days = {f"{adapters.E7BARON['url']}{name}": day for name, day in adapters.MIRRORED}
    asked, waited = [], []

    def download(url):
        asked.append(url)
        return (b"Please prove you are human" if len(asked) == 2
                else mirror_of(days[url]).encode())

    def fetcher():
        return Fetcher(tmp_path, download=download, sleep=waited.append, hold=True)

    fetch = fetcher()
    data = adapters.e7baron(fetch, None, None)
    fetch.accept()
    assert len(data.notices) == len(days) - 1 and len(data.unread) == 1
    assert waited == [adapters.PAUSE] * len(days)
    again = fetcher()
    assert len(adapters.e7baron(again, None, None).notices) == len(days)
    assert len(asked) == len(days) + 1  # only the page that was not what it should be


def test_a_mirror_that_refuses_is_left_alone(tmp_path):
    asked = []

    def download(url):
        asked.append(url)
        raise FetchError("429")

    with pytest.raises(FetchError):
        adapters.e7baron(Fetcher(tmp_path, download=download, tries=1), None, None)
    assert len(asked) == 1
    with pytest.raises(Missing):
        Fetcher(tmp_path, offline=True).get(asked[0])


def test_the_day_the_texts_are_current_to_is_the_last_notice_applied():
    from draftiqe7.models.hero import HeroCatalog, Source

    def source(source_id, version):
        return Source(source_id, "Sample source", "Sample", None, None, version)

    def catalog(*sources):
        return HeroCatalog("verified", "1", DAY, (), (), sources, ())

    assert patches.texts_current_to(catalog(source("e7meta", "2027-01-01"))) is None
    assert patches.texts_current_to(catalog(
        source("e7baron", "2026-09-17"), source("steamnews", "2026-11-19"))) == date(2026, 11, 19)
