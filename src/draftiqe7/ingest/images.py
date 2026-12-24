"""Hero pictures: the official ones, or the user's own collection.

Files are stored unmodified under a name made from the hero's code and the
picture's checksum. A changed picture is therefore a new file, and an earlier
data release still finds the ones it needs.
"""

import hashlib
import queue
import re
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

from draftiqe7.ingest.adapters import ALIASES, Names
from draftiqe7.ingest.fetch import Fetcher, Missing
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.portraits import read_image

_BASE = "https://static-pubcomm.onstove.com/event/live/epic7/guide/images/hero"
KINDS = {"icon": f"{_BASE}/{{code}}_s.png", "portrait": f"{_BASE}/portrait/{{code}}.png"}
WORKERS = 4  # gentle on the server
_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass(frozen=True)
class Stored:
    """A picture that is in the portrait folder already."""

    path: Path
    sha256: str


@dataclass
class ImageReport:
    found: dict[str, int] = field(default_factory=dict)
    missing: dict[str, list[str]] = field(default_factory=dict)
    unreadable: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)  # one picture, several heroes
    unmatched: list[str] = field(default_factory=list)  # user files no hero matches
    sizes: dict[str, str] = field(default_factory=dict)


def _codes(code: str) -> list[str]:
    return [code, *(other for other, main in ALIASES.items() if main == code)]


def addresses(hero_id: str, kind: str) -> list[str]:
    return [KINDS[kind].format(code=code) for code in _codes(hero_id.partition(":")[2])]


def _each(work: Callable, jobs: list, done: Callable[[int], None]) -> list:
    """The results in order, from a few threads.

    Not a ThreadPoolExecutor: Python waits for its threads when the app closes, which
    could take a minute while a server does not answer.
    """
    results: list = [None] * len(jobs)
    waiting: queue.SimpleQueue = queue.SimpleQueue()
    finished: queue.SimpleQueue = queue.SimpleQueue()
    for number in range(len(jobs)):
        waiting.put(number)

    def run() -> None:
        while True:
            try:
                number = waiting.get_nowait()
            except queue.Empty:
                return
            try:
                results[number] = work(jobs[number])
                finished.put(None)
            except BaseException as error:  # handed to the caller, which ends the others
                finished.put(error)
                return

    for _ in range(min(WORKERS, len(jobs))):
        threading.Thread(target=run, name="pictures", daemon=True).start()
    try:
        for count in range(1, len(jobs) + 1):
            error = finished.get()
            if error is not None:
                raise error
            done(count)
    finally:
        while not waiting.empty():
            try:
                waiting.get_nowait()
            except queue.Empty:
                break
    return results


def stored(catalog: HeroCatalog, folder: Path) -> dict[tuple[str, str], Stored]:
    """The pictures of a release that are here."""
    return {(hero.id, kind): Stored(folder / picture.file, picture.sha256)
            for hero in catalog.heroes
            for kind, picture in (("icon", hero.icon), ("portrait", hero.portrait))
            if picture and (folder / picture.file).exists()}


def download(fetch: Fetcher, heroes: list[dict], *, refresh: bool,
             here: Mapping[tuple[str, str], Stored] = MappingProxyType({}),
             look_again: Callable[[str], bool] = lambda hero_id: False,
             done: Callable[[int, int], None] = lambda count, total: None) -> dict:
    """Pictures from the publisher's own server, by hero ID and kind.

    Those named in here are already stored and only asked for again, by hero ID, if
    look_again says so; then only a changed one is sent.
    """
    def one(job):
        hero, kind = job
        where = hero["id"], kind
        stored = here.get(where)
        for url in addresses(*where):
            try:
                if stored is None:
                    fetch.get(url, reuse=not refresh)
                    return where, (fetch.copy(url), ".png")
                if not look_again(hero["id"]):
                    return where, stored
                newer = fetch.changed(url, stored.path.read_bytes())
                if newer is None or read_image(newer, ".png") is None:
                    return where, stored
                return where, (fetch.copy(url), ".png")
            except Missing:
                continue
        return where, stored

    jobs = [(hero, kind) for hero in heroes for kind in KINDS]
    found = _each(one, jobs, lambda count: done(count, len(jobs)))
    return {where: content for where, content in found if content}


def from_folder(folder: Path, heroes: list[dict], report: ImageReport) -> dict:
    """The user's own pictures, named by game code or hero name.

    `c1144.png` or `Abigail.png` is a portrait; `c1144_s.png` or `Abigail_icon.png`
    an icon.
    """
    codes = {hero["id"].partition(":")[2]: hero["id"] for hero in heroes}
    names = Names({hero["id"]: hero["name"] for hero in heroes})
    found = {}
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in _SUFFIXES:
            continue
        match = re.fullmatch(r"(.+?)(_s|_icon)?", path.stem)
        stem, icon = match[1], match[2]
        code = ALIASES.get(stem.casefold(), stem.casefold())
        hero = codes.get(code) or names.code(stem)
        if hero is None:
            report.unmatched.append(path.name)
            continue
        suffix = ".jpg" if path.suffix.lower() == ".jpeg" else path.suffix.lower()
        found[hero, "icon" if icon else "portrait"] = (path.read_bytes(), suffix)
    return found


def store(pictures: dict, heroes: list[dict], folder: Path, report: ImageReport,
          stop: Callable[[], None] = lambda: None) -> None:
    """Check each picture, save it, and attach it to its hero."""
    folder.mkdir(parents=True, exist_ok=True)
    owners: dict[str, list[str]] = {}
    sizes: dict[str, set] = {kind: set() for kind in KINDS}
    for hero in heroes:
        stop()
        for kind in KINDS:
            given = pictures.get((hero["id"], kind))
            if isinstance(given, Stored):  # checked when it was stored
                hero[kind] = {"file": given.path.name, "sha256": given.sha256}
                report.found[kind] = report.found.get(kind, 0) + 1
                owners.setdefault(given.sha256, []).append(hero["name"])
                continue
            content, suffix = given or (None, None)
            if isinstance(content, Path):  # read one at a time: together they are 140 MB
                content = content.read_bytes()
            image = read_image(content, suffix) if content else None
            if image is None:
                if given and isinstance(given[0], Path):
                    given[0].unlink(missing_ok=True)  # so that it is asked for again
                (report.unreadable if content else report.missing.setdefault(kind, [])).append(
                    hero["name"])
                continue
            digest = hashlib.sha256(content).hexdigest()
            name = f"{hero['id'].partition(':')[2]}_{kind}_{digest[:12]}{suffix}"
            path = folder / name
            if not path.exists():
                temporary = path.with_suffix(".part")
                temporary.write_bytes(content)
                temporary.replace(path)
            hero[kind] = {"file": name, "sha256": digest}
            report.found[kind] = report.found.get(kind, 0) + 1
            sizes[kind].add((image.width(), image.height()))
            owners.setdefault(digest, []).append(hero["name"])
    report.duplicates = [" = ".join(names) for names in owners.values() if len(set(names)) > 1]
    for kind, seen in sizes.items():
        if seen:
            low, high = min(seen), max(seen)
            report.sizes[kind] = f"{low[0]}x{low[1]}" + (
                f" to {high[0]}x{high[1]}" if low != high else "")
