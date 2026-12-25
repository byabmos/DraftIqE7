"""Reads the publisher's balance notices: which text was changed to what, and when.

The notices are read on each PC. Their texts are never part of the program. Two places
carry them: Steam's public news service (the publisher's own posts, since October 2026)
and E7Baron's news pages, a mirror, for the older ones. Each has its own markup; both are
first cut into paragraphs and table rows, which one parser then reads.
"""

import html
import json
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import date, timedelta

from draftiqe7.ingest.fetch import Fetcher

KEPT = "balance-notices.json"  # everything read so far; a source may drop old posts
MAX_TEXT = 3000
MAX_ROWS = 600
# Steam before e7meta's copy of the latest notice, before the mirror: of one day only one.
PRIORITY = ("steamnews", "e7baron", "e7meta")
_HEADER = re.compile(r"(.+?)\s*\((Before|After)\)", re.IGNORECASE)
_DAY = re.compile(r"(\d{1,2})/(\d{1,2}) ?\(")


class NoticeError(ValueError):
    """The notice has another form than the known one. Nothing of it is used."""


@dataclass(frozen=True)
class Row:
    """One changed thing: "X (Before)" and "Y (After)" with the two texts."""

    label: str
    after_label: str  # differs when a skill was renamed
    before: str  # empty if there was none
    after: str  # empty if it was removed
    extras: tuple[tuple[str, str], ...] = ()  # cooldowns, souls and the like


@dataclass(frozen=True)
class Section:
    heading: str  # a hero, artifact or effect
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class Notice:
    day: date  # of the patch
    source: str  # ID of the source it was read from
    sections: tuple[Section, ...]


# A token is ("p", text) or ("tr", [cell, ...]).
Token = tuple[str, object]


def steam_posts(content: bytes) -> list[dict]:
    """The publisher's own posts in an answer of Steam's news service, not those of others."""
    try:
        return [post for post in json.loads(content.decode("utf-8-sig"))["appnews"]["newsitems"]
                if post["feedname"] == "steam_community_announcements"]
    except (ValueError, KeyError, TypeError) as error:
        raise NoticeError("Steam's news has another form") from error


def _plain(text: str) -> str:
    text = html.unescape(text).replace("\u00a0", " ").replace("\u202f", " ")
    text = "".join(char for char in text if char.isprintable() or char == "\n")
    text = re.sub(r"\(Edited[^()]*\)", "", text)  # the publisher marks its own corrections
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r" ?\n[\n ]*", "\n", text).strip()


def steam_tokens(content: str) -> Iterator[Token]:
    """Steam's own markup, much like BBCode. A bracket meant as text is escaped."""
    def text(part: str) -> str:
        part = re.sub(r"\[img[^\]]*\].*?\[/img\]", "", part, flags=re.DOTALL)
        part = part.replace("[/p]", "\n")
        part = re.sub(r"(?<!\\)\[/?[a-z0-9*]+(?:[ =][^\]]*)?\]", "", part)
        return _plain(part.replace("\\[", "["))

    pattern = r"\[tr\](.*?)\[/tr\]|\[(p|h\d)(?:[ =][^\]]*)?\](.*?)\[/\2\]"
    for found in re.finditer(pattern, content, re.DOTALL):
        if found[1] is not None:
            cells = re.findall(r"\[t[dh][^\]]*\](.*?)\[/t[dh]\]", found[1], re.DOTALL)
            yield "tr", [text(cell) for cell in cells]
        else:
            yield "p", text(found[3])


def _html_tokens(page: str) -> Iterator[Token]:
    def text(part: str) -> str:
        part = re.sub(r"</p>|</li>|<br\s*/?>", "\n", part)
        return _plain(re.sub(r"<[^>]*>", "", part))

    page = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.DOTALL)
    pattern = r"<tr\b[^>]*>(.*?)</tr>|<(p|h\d)\b[^>]*>(.*?)</\2>"
    for found in re.finditer(pattern, page, re.DOTALL):
        if found[1] is not None:
            cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", found[1], re.DOTALL)
            yield "tr", [text(cell) for cell in cells]
        else:
            yield "p", text(found[3])


def _sections(tokens: Iterator[Token]) -> tuple[Section, ...]:
    """Tables of "X (Before) | X (After)", each under a short line that names whose.

    Empty for a post without any such table. A table of that kind in another shape
    refuses the whole post: half a patch would leave the rest looking current.
    """
    found: dict[str, list[Row]] = {}
    heading, header, row, count = "", None, None, 0

    def close() -> None:
        nonlocal row, count
        if row is not None:
            found.setdefault(row[0], []).append(Row(*row[1:5], tuple(row[5])))
            row, count = None, count + 1

    for kind, value in tokens:
        if kind == "p":
            if header is not None and value:
                raise NoticeError("a table heading without its texts")
            close()
            line = str(value)
            if line and len(line) <= 60 and "\n" not in line and line[0] not in "-*[■※└●":
                heading = line
            continue
        cells = list(value)
        marks = [_HEADER.fullmatch(cell.replace("\n", " ")) for cell in cells]
        # The place says which is which: the publisher has headed both columns "After".
        if len(cells) == 2 and all(marks) and marks[1][2].lower() == "after":
            if header is not None:
                raise NoticeError("two table headings in a row")
            close()
            header = marks[0][1].strip(), marks[1][1].strip()
        elif header is not None:
            if len(cells) != 2 or not heading or not any(cells):
                raise NoticeError("a changed text in another shape")
            if max(map(len, cells)) > MAX_TEXT:
                raise NoticeError("a text that is too long")
            row, header = [heading, *header, *cells, []], None
        elif row is not None and len(cells) == 2 and not any(marks):
            row[5].append((cells[0][:MAX_TEXT], cells[1][:MAX_TEXT]))
        elif len(cells) == 2 and any(marks):
            raise NoticeError("a Before without its After")
        else:
            close()  # a table about something else, such as missions
    if header is not None:
        raise NoticeError("a table heading without its texts")
    close()
    if count > MAX_ROWS:
        raise NoticeError("implausibly many changes")
    return tuple(Section(name, tuple(rows)) for name, rows in found.items())


def changed_things(content: str) -> tuple[str, ...]:
    """The headings of a post's balance tables: heroes, artifacts and effects that changed.
    Raises NoticeError for tables in another shape."""
    return tuple(section.heading for section in _sections(steam_tokens(content)))


def patch_day(title: str, posted: date) -> date:
    """"11/19 (Thu) ... Update Content", posted a day or so before, in this year or next."""
    named = _DAY.match(title.strip())
    if not named:
        raise NoticeError("no day in the title")
    for year in (posted.year, posted.year + 1):
        try:
            day = date(year, int(named[1]), int(named[2]))
        except ValueError:
            continue
        if timedelta(days=-30) <= day - posted <= timedelta(days=60):
            return day
    raise NoticeError("the day in the title does not fit the day of the post")


def steam_notice(title: str, posted: date, content: str) -> Notice | None:
    """The notice in one post of the publisher, or None if it changes no balance."""
    sections = _sections(steam_tokens(content))
    return Notice(patch_day(title, posted), "steamnews", sections) if sections else None


def mirror_notice(page: str, day: date) -> Notice:
    """One page of the mirror, known beforehand to be the balance notice of that day."""
    title = re.search(r"<title[^>]*>([^<]*)", page)
    named = _DAY.match(_plain(title[1])) if title else None
    if not named or (int(named[1]), int(named[2])) != (day.month, day.day):
        raise NoticeError("not the expected page")
    sections = _sections(_html_tokens(page))
    if not sections:
        raise NoticeError("the page holds no changed texts")
    return Notice(day, "e7baron", sections)


def _restored(raw: dict) -> Notice:
    return Notice(date.fromisoformat(raw["day"]), raw["source"], tuple(
        Section(section["heading"], tuple(
            Row(row["label"], row["after_label"], row["before"], row["after"],
                tuple((str(a), str(b)) for a, b in row["extras"]))
            for row in section["rows"]))
        for section in raw["sections"]))


def remember(fetch: Fetcher, new: list[Notice]) -> list[Notice]:
    """These and all notices read before, one for each day, oldest first.

    What a source no longer lists stays known here, so a text never goes back.
    """
    every: dict[tuple[date, str], Notice] = {}
    try:
        for raw in json.loads((fetch.kept(KEPT) or b"[]").decode("utf-8")):
            notice = _restored(raw)
            every[notice.day, notice.source] = notice
    except (ValueError, KeyError, TypeError, AttributeError):
        every = {}  # damaged: what the sources have now is written again
    every |= {(notice.day, notice.source): notice for notice in new
              if notice.source in PRIORITY}
    ordered = sorted(every.values(), key=lambda n: (n.day, PRIORITY.index(n.source)
                                                   if n.source in PRIORITY else len(PRIORITY)))
    if new:
        fetch.keep(KEPT, json.dumps(
            [asdict(notice) | {"day": notice.day.isoformat()} for notice in ordered],
            ensure_ascii=False).encode("utf-8"))
    best: dict[date, Notice] = {}
    for notice in ordered:
        best.setdefault(notice.day, notice)
    return list(best.values())
