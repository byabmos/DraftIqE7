"""The player's own hero pictures, chosen as a folder in Settings.

Checked copies are kept in the user data folder and shown instead of the collected ones,
matched by hero ID. Hero data and its updates are not touched, and removing them brings the
collected pictures back. Names: c1144.png or Abigail.png for a portrait, c1144_s.png or
Abigail_icon.png for the small picture.
"""

import hashlib
import json
import logging
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtGui import QImage

from draftiqe7.account.preview import key
from draftiqe7.models.hero import Hero, HeroCatalog, Portrait
from draftiqe7.portraits import MAX_BYTES, PortraitStore, read_image

log = logging.getLogger("draftiqe7")

FOLDER = "own_pictures"  # inside the user data folder
INDEX = "pictures.json"
MOST_FILES = 5000  # looked at in the chosen folder
MOST_BYTES = 500 * 1024 * 1024  # of all accepted pictures together
_SUFFIXES = {".png": ".png", ".jpg": ".jpg", ".jpeg": ".jpg", ".webp": ".webp"}
_KEPT = re.compile(r"[0-9a-f]{64}\.(png|jpg|webp)")
# Codes the publisher lists more than once for one hero. Repeated here because the app itself
# never loads the importer, which uses the internet. A test keeps the two alike.
ALIASES = {"c0001": "c1005", "c0002": "c1005"}


class PicturesError(RuntimeError):
    """Nothing was changed; the text says why."""


@dataclass(frozen=True)
class Added:
    portraits: int
    icons: int
    heroes: int
    unmatched: tuple[str, ...]  # file names that fit no hero
    unreadable: tuple[str, ...]
    more: bool  # the folder held more files than are looked at


def _index(folder: Path) -> dict[str, dict[str, Portrait]]:
    """Hero ID and kind to the kept file. Anything unreadable counts as no picture."""
    try:
        raw = json.loads((folder / INDEX).read_text(encoding="utf-8"))
        return {
            str(hero): {kind: Portrait(name, name.partition(".")[0])
                        for kind, name in kinds.items()
                        if kind in ("icon", "portrait") and _KEPT.fullmatch(name)}
            for hero, kinds in raw.items()}
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        return {}


def count(directory: Path) -> tuple[int, int]:
    """How many heroes have an own picture, and how many pictures there are."""
    index = _index(directory / FOLDER)
    return len(index), sum(map(len, index.values()))


class OwnPictureStore(PortraitStore):
    """The collected pictures, with the player's own in front."""

    def __init__(self, directory: Path, collected: Path) -> None:
        super().__init__(collected)
        self._own_folder = directory / FOLDER
        self._own_store = PortraitStore(self._own_folder)
        self._own: dict[str, dict[str, Portrait]] = {}
        self.reload()

    def reload(self) -> None:
        self._own = _index(self._own_folder)

    def _mine(self, hero: Hero, kind: str) -> QImage | None:
        entry = self._own.get(hero.id, {}).get(kind)
        return self._own_store._picture(entry) if entry else None

    def load(self, hero: Hero) -> QImage | None:
        return self._mine(hero, "portrait") or super().load(hero)

    def load_icon(self, hero: Hero) -> QImage | None:
        """An own portrait never replaces a collected small picture, only a missing one."""
        return (self._mine(hero, "icon") or self._picture(hero.icon)
                or self._mine(hero, "portrait") or self._picture(hero.portrait))


def _files(folder: Path) -> tuple[list[Path], bool]:
    """The picture files in the folder and below it. Links are not followed."""
    found, seen = [], 0
    for root, folders, names in os.walk(folder):
        folders.sort()
        for name in sorted(names):
            seen += 1
            if seen > MOST_FILES:
                return found, True
            path = Path(root) / name
            if path.suffix.lower() in _SUFFIXES and path.is_file() and not path.is_symlink():
                found.append(path)
    return found, False


def add_folder(directory: Path, chosen: Path, catalog: HeroCatalog) -> Added:
    """Keep a checked copy of every picture in `chosen` that belongs to a hero.

    A picture given again replaces the earlier one; the others stay.
    """
    if not catalog.heroes:
        raise PicturesError("Collect the hero data first, so that pictures can be matched.")
    if not chosen.is_dir():
        raise PicturesError("There is no such folder.")
    codes = {hero.id.partition(":")[2].casefold(): hero.id for hero in catalog.heroes}
    names = {key(hero.name): hero.id for hero in catalog.heroes}
    folder = directory / FOLDER
    try:
        files, more = _files(chosen)
        index = _index(folder)
        unmatched, unreadable, added, total = [], [], {}, 0
        folder.mkdir(parents=True, exist_ok=True)
        for path in files:
            match = re.fullmatch(r"(.+?)(_s|_icon)?", path.stem)
            stem, kind = match[1], "icon" if match[2] else "portrait"
            code = ALIASES.get(stem.casefold(), stem.casefold())
            hero = codes.get(code) or names.get(key(stem))
            if hero is None:
                unmatched.append(path.name)
                continue
            with path.open("rb") as file:
                content = file.read(MAX_BYTES + 1)
            suffix = _SUFFIXES[path.suffix.lower()]
            if read_image(content, suffix) is None:
                unreadable.append(path.name)
                continue
            total += len(content)
            if total > MOST_BYTES:
                raise PicturesError("The pictures in this folder are too large together.")
            name = hashlib.sha256(content).hexdigest() + suffix
            if not (folder / name).exists():
                temporary = folder / (name + ".part")
                temporary.write_bytes(content)
                os.replace(temporary, folder / name)
            index.setdefault(hero, {})[kind] = Portrait(name, name.partition(".")[0])
            added[hero, kind] = name
        if added:
            _write(folder, index)
    except OSError as error:
        log.warning("Own pictures could not be added", exc_info=True)
        raise PicturesError(f"The pictures could not be copied: {error}") from error
    kinds = [kind for _, kind in added]
    return Added(kinds.count("portrait"), kinds.count("icon"), len({hero for hero, _ in added}),
                 tuple(unmatched), tuple(unreadable), more)


def _write(folder: Path, index: dict[str, dict[str, Portrait]]) -> None:
    temporary = folder / (INDEX + ".part")
    temporary.write_text(json.dumps(
        {hero: {kind: entry.file for kind, entry in kinds.items()}
         for hero, kinds in sorted(index.items())}, indent=1), encoding="utf-8")
    os.replace(temporary, folder / INDEX)
    used = {entry.file for kinds in index.values() for entry in kinds.values()}
    for path in folder.iterdir():
        if _KEPT.fullmatch(path.name) and path.name not in used:
            path.unlink(missing_ok=True)


def remove_all(directory: Path) -> None:
    """Back to the collected pictures. Only the app's own copies are deleted."""
    try:
        shutil.rmtree(directory / FOLDER)
    except FileNotFoundError:
        pass
    except OSError as error:
        raise PicturesError(f"Your pictures could not be removed: {error}") from error
