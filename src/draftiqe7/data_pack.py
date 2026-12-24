"""Hero data and pictures in one ZIP file, to move them between household PCs."""

import hashlib
import os
import re
import zipfile
from pathlib import Path

from draftiqe7.models.hero import (
    APPROVED_SOURCES,
    INSTALLED_FILE,
    NEXT_FILE,
    NONE,
    PREVIOUS_FILE,
    SAMPLE,
    CatalogError,
    HeroCatalog,
    install_hero_data,
    load_catalog,
    load_hero_database,
    parse_content,
)
from draftiqe7.models.hero import MAX_BYTES as MAX_DATA
from draftiqe7.portraits import FOLDER
from draftiqe7.portraits import MAX_BYTES as MAX_PICTURE

_DATA, _PICTURES, _NOTICE = "heroes.json", "portraits/", "READ ME.txt"
_TEXT = ("DRAFTIQᴱ⁷ hero data for private household use. It contains material belonging to "
         "Smilegate and others. Do not publish or sell it.\n")


def _pictures(catalog: HeroCatalog) -> dict[str, str]:
    return {entry.file: entry.sha256 for hero in catalog.heroes
            for entry in (hero.icon, hero.portrait) if entry}


def make_pack(directory: Path, target: Path) -> int:
    """Write the installed data and its pictures to a ZIP. Returns the picture count."""
    catalog, _ = load_hero_database(directory)
    if catalog.dataset_kind == NONE:
        raise CatalogError("There is no hero data to put in a pack")
    temporary = target.with_suffix(".part")
    written = 0
    # Pictures are already compressed.
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_STORED) as pack:
        pack.writestr(_NOTICE, _TEXT)
        pack.write(directory / INSTALLED_FILE, _DATA, zipfile.ZIP_DEFLATED)
        for name in sorted(_pictures(catalog)):
            path = directory / FOLDER / name
            if path.exists():
                pack.write(path, _PICTURES + name)
                written += 1
    os.replace(temporary, target)
    return written


def _member(pack: zipfile.ZipFile, name: str, limit: int) -> bytes:
    with pack.open(name) as file:  # the stated size is not trusted
        content = file.read(limit + 1)
    if len(content) > limit:
        raise CatalogError(f"A file in the pack is too large: {name}")
    return content


def unpack(
    directory: Path, source: Path, approved: frozenset[str] = APPROVED_SOURCES
) -> bytes:
    """Check a pack, store its pictures and return its data. Nothing in use is changed.

    Only pictures the data names are taken, each under a checked file name, so a
    pack cannot write anywhere else. The user's database is never touched.
    """
    try:
        with zipfile.ZipFile(source) as pack:
            present = set(pack.namelist())
            if _DATA not in present:
                raise CatalogError("This is not a hero data pack")
            content = _member(pack, _DATA, MAX_DATA)
            catalog = parse_content(content, approved)
            if catalog.dataset_kind == SAMPLE:
                raise CatalogError("This is invented test data, not Epic Seven data")
            folder = directory / FOLDER
            folder.mkdir(parents=True, exist_ok=True)
            for name, digest in _pictures(catalog).items():
                path = folder / name
                if _PICTURES + name not in present or _same(path, digest):
                    continue
                picture = _member(pack, _PICTURES + name, MAX_PICTURE)
                if hashlib.sha256(picture).hexdigest() != digest:
                    raise CatalogError(f"A picture in the pack is damaged: {name}")
                temporary = path.with_suffix(".part")
                temporary.write_bytes(picture)
                os.replace(temporary, path)
        return content
    except (OSError, zipfile.BadZipFile, NotImplementedError, RuntimeError) as error:
        raise CatalogError(f"The pack could not be installed: {error}") from error


def install_pack(
    directory: Path, source: Path, approved: frozenset[str] = APPROVED_SOURCES
) -> HeroCatalog:
    """The data comes last, so a failure changes nothing in use."""
    return install_hero_data(directory, unpack(directory, source, approved), approved)


def _same(path: Path, digest: str) -> bool:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest() == digest
    except OSError:
        return False


def remove_unused_pictures(directory: Path) -> int:
    """Delete imported pictures that no release here names."""
    keep: set[str] = set()
    for name in (INSTALLED_FILE, PREVIOUS_FILE, NEXT_FILE):
        if (directory / name).exists():
            try:
                keep |= _pictures(load_catalog(directory / name)).keys()
            except CatalogError:
                return 0  # unsure what is needed, so keep everything
    removed = 0
    for path in (directory / FOLDER).glob("*"):
        # Only files named the way the importer names them.
        ours = re.fullmatch(r"[a-z0-9]+_(icon|portrait)_[0-9a-f]{12}\.(png|jpg|webp)", path.name)
        if ours and path.name not in keep:
            path.unlink()
            removed += 1
    return removed
