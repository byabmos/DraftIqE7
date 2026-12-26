"""Where the hero pages are, how one is asked for, and what was read from them on this PC.

One page for each hero, read once and then kept as what it says, not as the page. What the pages
hold is read in heropages.py and joined to the hero data in forms.py; updates/skilltexts.py
decides when one is asked for.
"""

import gzip
import io
import json
import logging
import re
import urllib.error
import urllib.request
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path

from draftiqe7.ingest.adapters import key
from draftiqe7.ingest.fetch import FetchError, Missing, NotApproved, approved
from draftiqe7.ingest.heropages import Form, HeroPage, PageSkill
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import write_safely

SITEMAP = "https://www.gacha.gg/sitemap.xml"
FOLDER = "skill_pages"  # in the import cache
PAUSE = 4  # seconds between two pages
AGAIN = timedelta(days=60)
# Unpacked. A hero page has about 0.5 MB, the list of all addresses 4.4 MB (2026-12-26), and it
# grows with every game the site takes up.
MAX_BYTES = 16 * 1024 * 1024
MAX_KEPT = 256 * 1024
SCHEMA_VERSION = 1
REFUSALS = (401, 403, 429, 503)

_PAGE = re.compile(r"<loc>\s*(https://www\.gacha\.gg/epic-seven/characters/([a-z0-9-]{1,80}))\s*"
                   r"</loc>")
_BROKEN = (KeyError, TypeError, ValueError, AttributeError, IndexError, RecursionError)

log = logging.getLogger(LOGGER_NAME)


class Refused(FetchError):
    """The site does not want to be asked now, or at all."""


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # then it counts as an error


def download(url: str) -> str:
    """One page, packed on the way so that it costs the site and the player little."""
    if not approved(url):
        raise NotApproved(f"Not an approved source: {url}")
    request = urllib.request.Request(url, headers={
        "User-Agent": "hero-data-importer/1", "Accept-Encoding": "gzip"})
    opener = urllib.request.build_opener(_NoRedirects)  # certificates are checked
    try:
        with opener.open(request, timeout=30) as answer:
            content = answer.read(MAX_BYTES + 1)
            packed = answer.headers.get("Content-Encoding") == "gzip"
        if packed:
            with gzip.GzipFile(fileobj=io.BytesIO(content)) as file:
                content = file.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise FetchError(f"Too large: {url}")
        return content.decode("utf-8")
    except urllib.error.HTTPError as error:
        code = error.code
        error.close()
        kind = Refused if code in REFUSALS else Missing if code in (404, 410) else FetchError
        raise kind(f"{code}: {url}") from error
    except (OSError, EOFError, ValueError) as error:  # no connection, or not what it says it is
        if isinstance(error, FetchError):
            raise
        raise FetchError(f"{type(error).__name__}: {url}") from error


def addresses(sitemap: str, heroes: Mapping[str, str]) -> dict[str, str]:
    """The page of each hero, by ID; `heroes`: their names. An address names a hero in its own
    way at times, so what is left over is matched where one has all the words of the other. Whose
    page it is, the page itself has to say when it is read."""
    words = {key(match[2]): set(match[2].split("-")) for match in _PAGE.finditer(sitemap)}
    left = {key(match[2]): match[1] for match in _PAGE.finditer(sitemap)}
    found, without = {}, {}
    for hero, name in heroes.items():
        names = (key(name), key(name.replace("&", " and ")))
        if url := next((left.pop(one) for one in names if one in left), None):
            found[hero] = url
        else:
            without[hero] = set(filter(None, map(key, name.split())))
    for hero, name in without.items():
        near = sorted((len(words[one] & name), one) for one in left
                      if words[one] <= name or name <= words[one])
        if near and (len(near) == 1 or near[-1][0] > near[-2][0]):
            found[hero] = left.pop(near[-1][1])
    return found


class PageStore:
    """What was read, one small file for each hero, beside the other downloads."""

    def __init__(self, cache: Path) -> None:
        """cache is the import cache."""
        self._folder = cache / FOLDER

    def _path(self, hero: str) -> Path:
        return self._folder / f"{re.sub(r'[^a-z0-9_-]', '_', hero.partition(':')[2])}.json"

    def _load(self, path: Path) -> dict | None:
        try:
            with path.open("rb") as file:
                content = file.read(MAX_KEPT + 1)
            raw = json.loads(content.decode("utf-8")) if len(content) <= MAX_KEPT else None
        except (OSError, ValueError, RecursionError):
            return None
        return raw if isinstance(raw, dict) else None

    def read(self, hero: str) -> tuple[HeroPage, date] | None:
        """None if there is none or it is damaged; then the page is asked for again."""
        raw = self._load(self._path(hero))
        try:
            if raw is None or raw["schema_version"] != SCHEMA_VERSION or raw["hero"] != hero:
                return None
            return _page(raw["page"]), date.fromisoformat(raw["read"])
        except _BROKEN:
            return None

    def pages(self, heroes: Iterable[str]) -> dict[str, tuple[HeroPage, date]]:
        if not self._folder.is_dir():
            return {}
        return {hero: found for hero in heroes if (found := self.read(hero))}

    def save(self, hero: str, page: HeroPage, day: date) -> None:
        """May raise OSError."""
        self._write(self._path(hero), {"schema_version": SCHEMA_VERSION, "hero": hero,
                                       "read": day.isoformat(), "page": asdict(page)})

    def state(self) -> dict:
        """The addresses, and what was refused or missing. Empty if nothing is known."""
        return self._load(self._folder / "_state.json") or {}

    def note(self, state: dict) -> None:
        self._write(self._folder / "_state.json", state)

    def _write(self, path: Path, data: dict) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        write_safely(path, json.dumps(data, ensure_ascii=False).encode("utf-8"))


def _form(raw: dict | None) -> Form | None:
    if raw is None:
        return None
    form = Form(raw["description"], raw["cooldown"], raw["soulburn"], raw["soulburn_cost"])
    if not isinstance(form.description, str) or not form.description or not all(
            value is None or type(value) is int and 0 <= value < 100
            for value in (form.cooldown, form.soulburn_cost)):
        raise ValueError("a form of another shape")
    return form


def _page(raw: dict) -> HeroPage:
    skills = tuple(PageSkill(
        one["slot"], one["name"], _form(one["maxed"]), _form(one["basic"]),
        _form(one["awakened"]), tuple(map(str, one["upgrades"])), one["souls"],
        one["passive"] is True) for one in raw["skills"])
    if [one.slot for one in skills] != [1, 2, 3] or any(one.maxed is None for one in skills):
        raise ValueError("a page of another shape")
    return HeroPage(str(raw["name"]), skills)
