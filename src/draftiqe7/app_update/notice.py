"""The signed notice of a new version: what it holds, and reading it strictly."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from draftiqe7.access.signed import OlderFileError, SignedFileError, read_signed
from draftiqe7.branding import SLUG

if TYPE_CHECKING:  # access/public_keys.py says why it is not loaded here
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

# The purpose, covered by the signature: no other signed file can pass for a notice.
CHANNEL = "app-update"
NOTICE = f"{SLUG}-update.json"  # its name in the folder
MAX_NOTICE = 64 * 1024  # bytes of the whole signed file
MAX_INSTALLER = 600 * 1024 * 1024
MAX_CHANGES = 2000  # characters

_VERSION = re.compile(r"[0-9]{1,5}(\.[0-9]{1,5}){1,3}")
_INSTALLER = re.compile(rf"{SLUG}-Setup-(.+)\.exe")
_FIELDS = {"version", "date", "file", "size", "sha256", "changes"}


class UpdateProblem(Exception):
    """Why there is no update, in words for the player."""


@dataclass(frozen=True)
class Notice:
    version: str
    day: date
    size: int
    sha256: str
    changes: str

    @property
    def file(self) -> str:
        return installer_name(self.version)


def installer_name(version: str) -> str:
    """As installer/draftiqe7.iss names it."""
    return f"{SLUG}-Setup-{version}.exe"


def version_of(name: str) -> str | None:
    """The version in the name of an installer, or None for any other file."""
    found = _INSTALLER.fullmatch(name)
    return found[1] if found and _VERSION.fullmatch(found[1]) else None


def numbers(version: str) -> tuple[int, ...]:
    """For comparing. ValueError for what is no version."""
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise ValueError("Not a version")
    parts = [int(part) for part in version.split(".")]
    return tuple(parts + [0] * (4 - len(parts)))


def to_content(notice: Notice) -> bytes:
    """What the owner signs."""
    return json.dumps(
        {"version": notice.version, "date": notice.day.isoformat(), "file": notice.file,
         "size": notice.size, "sha256": notice.sha256, "changes": notice.changes},
        ensure_ascii=False, indent=1).encode("utf-8")


def from_content(content: bytes) -> Notice:
    """ValueError for anything `to_content` would not write.

    The file's name has to be the one that belongs to the version. So a notice can never
    name another file, a folder or a drive.
    """
    try:
        stated = json.loads(content.decode("utf-8"))
        if stated.keys() != _FIELDS:
            raise ValueError("Unknown facts")
        numbers(stated["version"])
        size, checksum, changes = stated["size"], stated["sha256"], stated["changes"]
        if type(size) is not int or not 0 < size <= MAX_INSTALLER:
            raise ValueError("Bad size")
        if not re.fullmatch(r"[0-9a-f]{64}", checksum):
            raise ValueError("Bad checksum")
        if len(changes) > MAX_CHANGES or not changes.replace("\n", "").isprintable():
            raise ValueError("Bad text")
        notice = Notice(stated["version"], date.fromisoformat(stated["date"]), size, checksum,
                        changes)
        if stated["file"] != notice.file:
            raise ValueError("Another file")
        return notice
    except (KeyError, TypeError, AttributeError, RecursionError) as error:
        raise ValueError("Not a notice") from error


def read_notice(data: bytes, keys: tuple[Ed25519PublicKey, ...],
                seen: int = 0) -> tuple[int, Notice]:
    """The number of the signed notice, and the notice. UpdateProblem if it is not in order.

    `seen` is the highest number this PC has met. The same notice may come again at every
    start, an older one may not: somebody could put it back to hide a later version.
    """
    try:
        signed = read_signed(data, CHANNEL, newer_than=seen - 1, keys=keys)
    except OlderFileError as error:
        raise UpdateProblem("The notice in the folder is older than one this PC has already "
                            "seen, so it is not used") from error
    except SignedFileError as error:
        raise UpdateProblem(f"The notice in the folder is not used. {error}") from error
    try:
        return signed.number, from_content(signed.content)
    except ValueError as error:
        raise UpdateProblem("The notice in the folder holds something this version does not "
                            "know, so it is not used") from error
