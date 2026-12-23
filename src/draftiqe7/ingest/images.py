"""Hero pictures: the official ones, or the user's own collection.

Files are stored unmodified under a name made from the hero's code and the
picture's checksum. A changed picture is therefore a new file, and an earlier
data release still finds the ones it needs.
"""

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from draftiqe7.ingest.adapters import ALIASES, Names
from draftiqe7.ingest.fetch import Fetcher, Missing
from draftiqe7.portraits import read_image

_BASE = "https://static-pubcomm.onstove.com/event/live/epic7/guide/images/hero"
KINDS = {"icon": f"{_BASE}/{{code}}_s.png", "portrait": f"{_BASE}/portrait/{{code}}.png"}
WORKERS = 4  # gentle on the server
_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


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


def download(fetch: Fetcher, heroes: list[dict], *, refresh: bool) -> dict:
    """Pictures from the publisher's own server, by hero ID and kind."""
    def one(job):
        hero, kind = job
        for code in _codes(hero["id"].partition(":")[2]):
            try:
                url = KINDS[kind].format(code=code)
                return (hero["id"], kind), (fetch.get(url, reuse=not refresh), ".png")
            except Missing:
                continue
        return (hero["id"], kind), None

    jobs = [(hero, kind) for hero in heroes for kind in KINDS]
    with ThreadPoolExecutor(WORKERS) as pool:
        return {where: content for where, content in pool.map(one, jobs) if content}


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


def store(pictures: dict, heroes: list[dict], folder: Path, report: ImageReport) -> None:
    """Check each picture, save it, and attach it to its hero."""
    folder.mkdir(parents=True, exist_ok=True)
    owners: dict[str, list[str]] = {}
    sizes: dict[str, set] = {kind: set() for kind in KINDS}
    for hero in heroes:
        for kind in KINDS:
            content, suffix = pictures.get((hero["id"], kind), (None, None))
            image = read_image(content, suffix) if content else None
            if image is None:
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
