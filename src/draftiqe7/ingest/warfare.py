"""Reads the season's Warfare Rules from the publisher's notices on Steam.

The app fetches these notices for the balance changes already; this reads the same file once
more and asks nobody. Three forms of notice are known:

* the season's: a heading "■ Spring 2027 Season Warfare Rules" and lines "- words [Name]";
* between or within seasons: a table "Warfare Rules | Effect", with all rules or, if a line
  before it names one in brackets, with that one only;
* the end of a season: no list, only the day of the next one.

Whatever else says that the rules change makes them unknown, with the reason. A half-read
list would be worse than none.
"""

import re
from collections.abc import Iterable, Iterator
from datetime import UTC, date, datetime, timedelta

from draftiqe7.draft.warfare import MAX_NAME, MAX_WORDING, Report
from draftiqe7.ingest.notices import NoticeError, patch_day, steam_posts, steam_tokens

LEAST, MOST = 2, 12  # rules a whole list can plausibly have
STORE = "https://store.steampowered.com/news/app/5019180"
# Where a post may be opened: a stored address is shown to the player as a link.
_ADDRESSES = ("https://steamstore-a.akamaihd.net/news/", "https://store.steampowered.com/news/",
              "https://steamcommunity.com/")
_SEASON = r"(?P<season>[A-Z][a-z]+ \d{4})"
_LIST = re.compile(rf"■? ?(?:World Arena )?{_SEASON} Season Warfare Rules?:?")
_NEXT_PART = re.compile(r"■|\d+\. ")
_RULE = re.compile(r"[-–•·] ?(?P<words>[^\[\]]+?) ?\[(?P<name>[^\[\]]+)\]\.?")
_BEGINS = re.compile(rf"(?:World Arena )?{_SEASON} Season (?:Beginning|Beginn?s|Start\w*)")
_DAY = re.compile(r"(\d{1,2})/(\d{1,2})\b")
_EXPECTED = re.compile(
    r"new warfare rules? (?:is|are) scheduled to be \w+ (?:on|from|with) (\d{1,2})/(\d{1,2})\b",
    re.IGNORECASE)
_NAMED = re.compile(r"\[([^\[\]]+)\] warfare rules?\b", re.IGNORECASE)
_CHANGE = re.compile(
    r"warfare rules? (?:will be|has been|have been|is|are|was|were) (?:newly )?"
    r"(?:changed|updated|adjusted|replaced|revised|renewed|added|applied)\b", re.IGNORECASE)


def _near(month: str, day: str, posted: date) -> date | None:
    """A day without its year: the one that fits a post, which speaks of the time ahead."""
    for year in (posted.year, posted.year + 1):
        try:
            found = date(year, int(month), int(day))
        except ValueError:
            continue
        if timedelta(days=-30) <= found - posted <= timedelta(days=200):
            return found
    return None


def _lines(content: str) -> Iterator[tuple[str, tuple[str, ...]]]:
    """("p", (line,)) or ("tr", cells), without empty paragraphs."""
    for kind, value in steam_tokens(content):
        if kind == "p":
            yield from (("p", (line.strip(),)) for line in str(value).split("\n") if line.strip())
        else:
            yield "tr", tuple(" ".join(cell.split()) for cell in value)


def _is_table(cells: tuple[str, ...]) -> bool:
    return bool(cells) and re.fullmatch(r"warfare rules?", cells[0], re.IGNORECASE) is not None


def _trouble_with(rules: list[tuple[str, str]], part: bool) -> str:
    names = [name.casefold() for name, _ in rules]
    if len(set(names)) < len(names):
        return "names a rule twice"
    if not (1 if part else LEAST) <= len(rules) <= MOST:
        return "holds an implausible number of rules"
    if any(not 0 < len(name) <= MAX_NAME or not 5 <= len(words) <= MAX_WORDING
           for name, words in rules):
        return "holds a rule in another form"
    return ""


def read(content: str, title: str, posted: date, address: str = "") -> Report | None:
    """What one post says about the Warfare Rules, or None if nothing."""
    lines = list(_lines(content))
    try:
        day = patch_day(title, posted)
    except NoticeError:
        day = posted  # a post of its own, without the day of a patch in its title
    season, begins, expected, trouble, change = "", None, None, "", False
    named: set[str] = set()
    lists: list[list[tuple[str, str]]] = []
    tables: list[list[tuple[str, str]]] = []
    inside = ""  # "list" after its heading, "table" after its first row
    for kind, cells in lines:
        text = cells[0] if cells else ""
        if kind == "tr":
            if _is_table(cells):
                inside = "table"
                tables.append([])
                if len(cells) != 2 or not re.fullmatch(r"effects?", cells[1], re.IGNORECASE):
                    trouble = "holds a table in another form"
            elif inside == "table":
                if len(cells) != 2 or not all(cells):
                    trouble = "holds a table in another form"
                else:
                    tables[-1].append((cells[0], cells[1]))
            else:
                if inside == "list":
                    trouble = "holds a list in another form"
                if (start := _BEGINS.fullmatch(text)) and len(cells) > 1 and (
                        on := _DAY.match(cells[1])):
                    begins, season = _near(on[1], on[2], posted), start["season"]
            continue
        if inside == "table":
            inside = ""
        if heading := _LIST.fullmatch(text):
            inside = "list"
            lists.append([])
            # The schedule decides: a heading has named the wrong season before.
            season = season if begins else heading["season"]
            continue
        if inside == "list" and _NEXT_PART.match(text):
            inside = ""
        if inside == "list":
            if rule := _RULE.fullmatch(text):
                lists[-1].append((rule["name"].strip(), rule["words"].strip()))
            elif text[0] in "-–•·" and "warfare rule" not in text.casefold():
                trouble = "holds a list in another form"
        if when := _EXPECTED.search(text):
            expected = _near(when[1], when[2], posted)
        elif _CHANGE.search(text):
            change = True
            named |= {name.strip().casefold() for name in _NAMED.findall(text)}

    found = [*lists, *tables]
    rules: list[tuple[str, str]] = found[0] if found else []
    # Only a table without a season's list can be about single rules.
    part = bool(not lists and rules and {name.casefold() for name, _ in rules} <= named)
    if any(other != rules for other in found):
        trouble = trouble or "holds two different lists"
    elif lists and not rules:
        trouble = trouble or "names no rules"
    elif found:
        trouble = trouble or _trouble_with(rules, part)
    elif change:
        trouble = "changes the rules in another form"
    if trouble:
        about = f"the {season} season" if season and lists else f"{day}"
        trouble = (f"The notice about the Warfare Rules of {about} {trouble}, so the app does "
                   "not know them.")
        rules = []
    if not (rules or trouble or expected or begins):
        return None
    if not (begins or lists):
        season = ""
    return Report(address if address.startswith(_ADDRESSES) else STORE, posted, day, season,
                  begins, tuple(rules), part and bool(rules), expected, trouble)


def read_all(content: bytes) -> list[Report]:
    """All that Steam's answer says about the rules. Raises NoticeError if it is no such."""
    found = []
    for post in steam_posts(content):
        try:
            posted = datetime.fromtimestamp(post["date"], UTC).date()
            report = read(post["contents"], post["title"], posted, str(post.get("url") or ""))
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            continue  # one damaged post; the balance notices report it
        if report:
            found.append(report)
    return found


# Keeping what was read


def to_dict(report: Report) -> dict:
    def day(value: date | None) -> str:
        return value.isoformat() if value else ""

    return {"address": report.address, "posted": day(report.posted), "day": day(report.day),
            "season": report.season, "begins": day(report.begins),
            "rules": [list(rule) for rule in report.rules], "part": report.part,
            "expected": day(report.expected), "trouble": report.trouble}


def from_dict(raw: dict) -> Report:
    """Raises ValueError, KeyError or TypeError for anything that to_dict has not made."""
    def day(key: str) -> date | None:
        return date.fromisoformat(raw[key]) if raw[key] else None

    texts = [raw["address"], raw["season"], raw["trouble"]]
    rules = tuple((name, words) for name, words in raw["rules"])
    if not all(isinstance(text, str) for text in (*texts, *(t for rule in rules for t in rule))):
        raise ValueError("a text that is none")
    if type(raw["part"]) is not bool or not raw["address"].startswith((STORE, *_ADDRESSES)):
        raise ValueError("not a report")
    return Report(texts[0], date.fromisoformat(raw["posted"]), date.fromisoformat(raw["day"]),
                  texts[1], day("begins"), rules, raw["part"], day("expected"), texts[2])


def joined(old: Iterable[Report], new: Iterable[Report], most: int) -> tuple[Report, ...]:
    """Everything known, each notice as it was read last. Steam may drop old posts."""
    # A whole notice has its own address; without one, day and season tell notices apart.
    def key(report: Report) -> tuple:
        return ((report.address,) if report.address != STORE else
                (report.posted, report.day, report.season))

    every = {key(report): report for report in (*old, *new)}
    return tuple(sorted(every.values(), key=lambda r: (r.posted, r.day, r.address))[-most:])
