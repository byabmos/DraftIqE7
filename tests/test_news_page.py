"""G13: the News page and what it reads, with invented notices. Never the network."""

import json
import os
import time
from datetime import date, datetime

import pytest
from PySide6.QtWidgets import QLabel

from draftiqe7.ingest import news
from draftiqe7.ingest.adapters import key
from draftiqe7.ingest.fetch import Fetcher
from draftiqe7.ingest.notices import NoticeError
from draftiqe7.ingest.sources import STEAMNEWS
from draftiqe7.models.hero import parse_content
from draftiqe7.portraits import PortraitStore
from draftiqe7.ui.controls import Button
from draftiqe7.ui.news_page import NewsPage, latest
from draftiqe7.ui.pictures import HeroPictures
from hero_datasets import dataset, hero

ADDRESS = "https://store.steampowered.com/news/app/5019180/view/1"
NAMES = {key("Sample Hero 1"): "sample:1", key("Sample Hero 2"): "sample:2"}


def paragraph(text):
    return f"[p]{text}[/p]"


def table(before="Sample Skill"):
    cells = lambda a, b: f"[tr][td]{a}[/td][td]{b}[/td][/tr]"
    return ("[table]" + cells(f"{before} (Before)", f"{before} (After)")
            + cells("Old words.", "New words.") + "[/table]")


BALANCE = (paragraph("1. New 5★ Hero & Artifact, Sample Newcomer & Sample Ring")
           + paragraph("2. World Arena Spring 2031 Season Begins!")
           + paragraph("Sample Hero 1") + table() + paragraph("Sample Hero 2") + table()
           + paragraph("Sample Ring") + table("Effect"))


def stamp(day):
    return int(datetime.fromisoformat(f"{day}T03:00:00+00:00").timestamp())


def post(day="2031-03-10", title="A sample notice", contents="", url=ADDRESS, **more):
    return {"feedname": "steam_community_announcements", "date": stamp(day), "title": title,
            "contents": contents, "url": url, **more}


def answer(*posts):
    return json.dumps({"appnews": {"newsitems": list(posts)}}).encode()


class Settings(dict):
    def set(self, name, value):
        self[name] = value


class Profiles:
    def roster(self, profile_id):
        return {"sample:1": object()}


@pytest.fixture
def make(tmp_path):
    catalog = parse_content(json.dumps(dataset(hero(1), hero(2))).encode(), frozenset({"sample"}))
    pictures = HeroPictures(PortraitStore(tmp_path))
    fetch = Fetcher(tmp_path / "import_cache", download=lambda url: fetch.content)
    opened = []

    def build(content, days_old=0, settings=None, app_update=None, width=1000):
        if content is not None:
            fetch.content = content
            fetch.get(STEAMNEWS["url"])
            then = time.time() - days_old * 86400
            for path in (tmp_path / "import_cache").iterdir():
                os.utime(path, (then, then))
        page = NewsPage(tmp_path, Profiles(), catalog, pictures,
                        Settings() if settings is None else settings, app_update,
                        open_address=opened.append)
        page.show_profile(1)
        page.resize(width, 700)
        page.show()
        page.opened = opened
        return page

    return build


def texts(page):
    return "\n".join(label.text() for card in page.cards for label in card.findChildren(QLabel))


def test_what_is_read_in_a_post_is_our_own_reading():
    one = news.read_posts(answer(post(contents=BALANCE)))[0]
    said = news.matters(one, NAMES)
    assert said.changed == ("sample:1", "sample:2") and said.other_changes
    assert said.new_heroes == ("Sample Newcomer",)
    assert said.seasons == ("World Arena Spring 2031",) and not said.unread
    broken = news.read_posts(answer(post(contents=table().replace("(After)[/td]", "x[/td]"))))
    assert news.matters(broken[0], NAMES).unread


def test_text_from_outside_is_limited():
    long = "word\x00\n " * 200
    posts = news.read_posts(answer(
        post(title=long), post("2031-01-01", date="yesterday"),
        post("2031-01-02", contents="x" * (news.MAX_CONTENT + 1)),
        post("2031-01-03", feedname="others")))
    assert len(posts) == 2
    assert len(posts[0].title) <= news.MAX_TITLE and posts[0].title.isprintable()
    assert news.matters(posts[1], NAMES).unread
    many = news.read_posts(answer(*[post() for _ in range(news.MAX_POSTS + 5)]))
    assert len(many) == news.MAX_POSTS
    for wrong in (b"<html>", b"[]", b"x" * (news.MAX_ANSWER + 1)):
        with pytest.raises(NoticeError):
            news.read_posts(wrong)


@pytest.mark.parametrize("address", [
    "http://store.steampowered.com/news/", "https://evil.example/news",
    "https://store.steampowered.com.evil.example/", "https://user@store.steampowered.com/",
    "https://store.steampowered.com:8443/", "file:///c:/windows",
    "https://store.steampowered.com/ x",
    "https://evil.example\\@store.steampowered.com/", "https://[", None, 3,
])
def test_only_https_addresses_of_known_pages_are_opened(address):
    assert news.safe_address(address) == ""
    assert news.safe_address(ADDRESS) == ADDRESS


def test_your_heroes_come_first_and_the_button_opens_the_notice(make):
    page = make(answer(post(title="3/10 (Mon) Update Content", contents=BALANCE),
                       post("2031-03-01", url="http://evil.example/")))
    words = texts(page)
    assert words.index("Heroes of yours that changed") < words.index("Also changed: Sample Hero 2")
    assert "Old words" not in words and "New words" not in words  # no copied text
    assert "New hero: Sample Newcomer" in words and "notice on Steam" in words
    buttons = [b for card in page.cards for b in card.findChildren(Button)]
    assert len(buttons) == 1 and "3/10" in buttons[0].accessibleName()
    buttons[0].click()
    assert page.opened == [ADDRESS]


def test_the_states_without_notices(make):
    assert make(None).empty.title == "Nothing read yet"
    assert make(b"<html>").empty.title == "The notices cannot be read"
    assert make(answer()).empty.title == "No notices"


def test_offline_for_days_is_said(make):
    page = make(answer(post()), days_old=5)
    assert not page.stale.isHidden() and "5 days" in page.stale.text()
    assert page.cards and "Last looked" in page.looked.text()
    assert make(answer(post()), days_old=0).stale.isHidden()


def test_two_hundred_notices_are_built_a_few_at_a_time(make):
    page = make(answer(*[post(title=f"Sample notice {i} " + "long" * 100) for i in range(200)]))
    assert len(page.cards) == 20 and page.more.text() == "Show older (180)"
    assert page.minimumSizeHint().width() <= 640
    page.more.click()
    assert len(page.cards) == 50


def test_the_line_for_home(make):
    settings = Settings()
    assert latest(settings) == ""
    page = make(answer(post(title="Sample maintenance")), settings=settings)
    assert latest(settings) == ""  # the page was looked at
    page.hide()
    page = make(answer(post("2031-03-20", contents=BALANCE), post(title="Sample maintenance")),
                settings=settings)
    page.hide()
    settings["news_seen"] = str(stamp("2031-03-10"))
    page._note_newest()
    assert latest(settings) == "1 hero of yours changed (20 Mar)"
    settings["news_newest"] = "not json"
    assert latest(settings) == ""


class Signal:
    def connect(self, what):
        self.what = what


class Update:
    class offer:
        version, day = "9.9", date(2031, 3, 1)

    offered, changed = True, Signal()


def test_a_new_version_of_the_app_is_a_line_only(make):
    settings, service = Settings(), Update()
    page = make(answer(post()), settings=settings, app_update=service)
    assert "DRAFTIQ 9.9" in page.app_line.text() and latest(settings) == ""
    settings.pop("news_app_seen")
    assert latest(settings) == "DRAFTIQ 9.9 is ready."
    service.offered = False
    service.changed.what()
    assert page.app_line.isHidden() and latest(settings) == ""


def test_a_wide_window_has_two_columns_and_never_grows_its_least_width(make):
    page = make(answer(*[post() for _ in range(4)]), width=2560)
    assert page._grid.itemAtPosition(0, 1) is not None
    assert page.minimumSizeHint().width() <= 640
    page.resize(1080, 1880)
    assert page._grid.itemAtPosition(0, 1) is None


def test_what_concerns_no_draft_waits_behind_a_button(make):
    settings = Settings()
    page = make(answer(post("2031-03-20", title="Sample maintenance"),
                       post("2031-03-10", title="Sample update", contents=BALANCE)),
                settings=settings)
    assert len(page.cards) == 1 and "Sample update" in texts(page)
    assert page.others.text() == "Events, maintenance and others (1)"
    page.others.click()
    assert len(page.cards) == 2 and "Sample maintenance" in texts(page)
    page.others.click()
    assert len(page.cards) == 1
    page.hide()
    settings["news_seen"] = str(stamp("2031-03-15"))  # only the maintenance is newer
    page._note_newest()
    assert latest(settings) == ""
