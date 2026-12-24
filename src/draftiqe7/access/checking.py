"""Whether this installation may be used, decided on this PC alone.

Everything is kept in the folder "access" of the user data folder, apart from the profiles.
A key that does not fit changes nothing: profiles are not read, locked or deleted here.

Honest limits, also in docs/access_keys.md: whoever can change the files of this PC can get
around any check made on it, for example by deleting the list of revoked keys, or by copying
this folder to another PC.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from draftiqe7.access.keys import (
    MAX_TEXT,
    AccessKey,
    NotSigned,
    UnreadableKey,
    is_key_id,
    new_code,
    read_code,
    read_key,
)
from draftiqe7.access.public_keys import LibraryError, PublicKeysError, load_public_keys
from draftiqe7.access.signed import (
    OlderFileError,
    SignedFile,
    SignedFileError,
    read_signed,
)

if TYPE_CHECKING:  # public_keys.py says why it is not loaded here
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

log = logging.getLogger("draftiqe7")

FOLDER = "access"
REVOKED = "revoked-keys"  # the channel of the signed list
SHIPPED_LIST = Path(__file__).with_name("revoked_keys.json")  # "{}" until there is one
MAX_LIST = 1_000_000


class State(StrEnum):
    NOT_SET_UP = "not set up"
    VALID = "valid"
    MISSING = "missing"
    DAMAGED = "damaged"
    CHANGED = "changed"
    WRONG_PC = "made for another installation"
    REVOKED = "revoked"
    EXPIRED = "expired"
    UNREADABLE = "its files cannot be used"
    BAD_PROGRAM = "public keys damaged"
    NO_LIBRARY = "checking library cannot be loaded"


def written(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


@dataclass(frozen=True)
class Status:
    state: State
    code: str = ""  # of this installation
    key: AccessKey | None = None
    message: str = ""  # for the player
    warning: str = ""  # something else that is wrong, whether the key works or not

    @property
    def opens(self) -> bool:
        return self.state in (State.VALID, State.NOT_SET_UP)


_MESSAGES = {
    State.NOT_SET_UP: "Access keys are not set up in this version. The app opens without one.",
    State.MISSING: "This installation needs an access key. Give the code below to the owner of "
                   "the app, who makes the key for it. You are asked only once.",
    State.DAMAGED: "This is not a complete access key. Copy the whole key, from "
                   "DE7K1 to its last character, or open the key file.",
    State.CHANGED: "This key was changed after it was made, or was not made by the owner of this "
                   "app. If the owner has replaced the key pair, ask for a new key.",
    State.WRONG_PC: "This key was made for another installation. A key works on one PC only. "
                    "Give the code below to the owner to get one for this PC.",
    State.REVOKED: "The owner has revoked this key. Only the owner can give you a new one.",
    State.UNREADABLE: "The files of the access key cannot be read or written. Check that the "
                      "disk is not full and that no other program is using them, then try again.",
    State.BAD_PROGRAM: "The app's own list of public keys is damaged, so no key can be checked. "
                       "Install the app again.",
    State.NO_LIBRARY: "The part of the app that checks keys cannot be loaded on this PC, so no "
                      "key can be checked. You do not need a new key. Install the app again, and "
                      "make a problem report if that does not help.",
}
_NEW_CODE = (" The installation code of this PC was lost or damaged and had to be replaced. A key "
             "made for the old code no longer works: ask the owner for one for the code below.")
_LIST_DAMAGED = ("The list of revoked keys on this PC is damaged, or this version cannot check it, "
                 "so it is not used. Ask the owner for the newest list and open it here.")
_OWN_LIST_DAMAGED = "The app's own list of revoked keys is damaged. Install the app again."


class Access:
    """The key, the installation code and the revocation list of one data folder."""

    def __init__(
        self,
        directory: Path,
        *,
        public_keys: tuple[Ed25519PublicKey, ...] | None = None,
        shipped_list: Path | None = None,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._folder = directory / FOLDER
        self._code = self._folder / "installation.txt"
        self._key = self._folder / "key.json"
        self._list = self._folder / "revoked.json"
        # What was damaged is kept under another name, never deleted.
        self._old_code = self._folder / "installation.damaged.txt"
        self._old_list = self._folder / "revoked.damaged.json"
        self._given_keys = public_keys
        self._shipped = shipped_list or SHIPPED_LIST
        self._today = today

    # ---------------------------------------------------------------- questions

    def check(self) -> Status:
        """May the app open? Looks at the kept key. Creates the installation code if needed."""
        return self._answer(self._check)

    def enter(self, text: str) -> Status:
        """Try a key. It is kept only if it opens the app, so a wrong one replaces nothing."""
        return self._answer(lambda keys: self._enter(text, keys))

    def install_list(self, data: bytes) -> SignedFile:
        """Take a newer list of revoked keys. SignedFileError if it is wrong or older.

        It decides from the next check on. The same list again is fine.
        """
        if len(data) > MAX_LIST:
            raise SignedFileError("The file is too large")
        try:
            keys = self._keys()
            new = read_signed(data, REVOKED, keys=keys)
            _revoked_ids(new)
            current, warning = self._newest_list(keys)
            damaged = warning == _LIST_DAMAGED
            if current is not None:
                if new.number < current.number:
                    raise OlderFileError("This list is older than the one in use")
                if new.number == current.number and not damaged:
                    return current
            if damaged:
                shutil.copyfile(self._list, self._old_list)
            write_safely(self._list, data)
        except PublicKeysError as error:
            raise SignedFileError(str(error)) from error
        except OSError as error:
            raise SignedFileError(f"The list could not be saved: {error.strerror}") from error
        return new

    # ---------------------------------------------------------------- inside

    def _keys(self) -> tuple[Ed25519PublicKey, ...]:
        return load_public_keys() if self._given_keys is None else self._given_keys

    def _answer(self, question: Callable[[tuple[Ed25519PublicKey, ...]], Status]) -> Status:
        try:
            keys = self._keys()
            if not keys:
                return Status(State.NOT_SET_UP, message=_MESSAGES[State.NOT_SET_UP])
            return question(keys)
        except LibraryError as error:
            log.error("Access check: the library cannot be loaded", exc_info=error.__cause__)
            state = State.NO_LIBRARY
        except PublicKeysError:
            state = State.BAD_PROGRAM
        except OSError as error:
            log.warning("Access check: %s", type(error).__name__)
            state = State.UNREADABLE
        return Status(state, message=_MESSAGES[state])

    def _check(self, keys) -> Status:
        code = self._installation_code(keys)
        kept = _read(self._key, 4 * MAX_TEXT)
        try:
            text, seen = _kept_fields(kept) if kept is not None else ("", None)
        except (ValueError, KeyError, TypeError, RecursionError):
            text, seen = "", None
        if not text:
            state = State.MISSING if kept is None else State.DAMAGED
            return Status(state, code, None, _MESSAGES[state] + self._about_code(),
                          self._newest_list(keys)[1])
        status, latest = self._judge(text, seen, code, keys)
        if status.key and status.key.until and latest != seen:
            try:  # also when it has just ended: a clock set back must not revive it
                self._keep(text, latest)
            except OSError:
                log.warning("Access check: the date could not be kept")
        return status

    def _enter(self, text: str, keys) -> Status:
        text = "".join(text.split())
        kept = self._kept_date(text)
        status, latest = self._judge(text, kept, self._installation_code(keys), keys)
        if status.opens:
            self._keep(text, latest)
        return status

    def _kept_date(self, text: str) -> date | None:
        """The same key entered again does not forget the latest date it has seen."""
        try:
            kept, seen = _kept_fields(_read(self._key, 4 * MAX_TEXT) or b"{}")
            return seen if kept == text else None
        except (ValueError, KeyError, TypeError, RecursionError):
            return None

    def _keep(self, text: str, seen: date | None) -> None:
        fields = {"key": text, "seen": seen.isoformat() if seen else None}
        write_safely(self._key, json.dumps(fields).encode("utf-8"))

    def _judge(self, text: str, seen: date | None, code: str, keys) -> tuple[Status, date | None]:
        """The answer for one key, and the latest date known, if the key has an end."""
        listed, warning = self._newest_list(keys)

        def refused(state: State, key: AccessKey | None = None, message: str = "") -> Status:
            return Status(state, code, key, message or _MESSAGES[state], warning)

        try:
            key = read_key(text, keys)
        except UnreadableKey:
            return refused(State.DAMAGED), seen
        except NotSigned:
            return refused(State.CHANGED), seen
        if key.code != code:
            return refused(State.WRONG_PC, key,
                           _MESSAGES[State.WRONG_PC] + self._about_code()), seen
        if listed is not None and key.id in _revoked_ids(listed):
            return refused(State.REVOKED, key), seen
        if key.until is None:
            return Status(State.VALID, code, key, f"This key was made for {key.name}. "
                          "It has no end date.", warning), None
        # The date of a PC can be wrong or set back. It is never before the day the key was
        # made, nor before a day the app has already seen.
        today = self._today()
        latest = max(today, key.made, seen or key.made)
        if latest > key.until:
            message = f"This key ended on {written(key.until)}. Ask the owner for a new one."
            if today <= key.until:
                message += (f" The app was already used while this PC said {written(latest)}. Even "
                            "if that date was wrong, only a new key helps.")
            else:
                message += (f" This PC says it is {written(today)}. If that is wrong, set its "
                            "clock right first, or the new key is refused as well.")
            return refused(State.EXPIRED, key, message), latest
        return Status(State.VALID, code, key, f"This key was made for {key.name}. "
                      f"It works until {written(key.until)}.", warning), latest

    def _installation_code(self, keys) -> str:
        """The kept code. If that is lost, the one in the kept key; if that is lost too, new."""
        kept = _read(self._code, 200)
        if kept is not None:
            try:
                return read_code(kept.decode("ascii"))
            except ValueError:
                pass
        key = _read(self._key, 4 * MAX_TEXT)
        try:  # its signature proves that the owner made it for this code
            code = read_key(json.loads(key or b"{}")["key"], keys).code
            log.warning("Access check: the installation code was restored from the key")
        except (ValueError, KeyError, TypeError, RecursionError):
            code = new_code()
            if kept is not None or key is not None:  # not simply the first start
                log.warning("Access check: the installation code was lost, so it is new")
                write_safely(self._old_code, kept or b"")
        write_safely(self._code, code.encode("ascii"))
        return code

    def _about_code(self) -> str:
        return _NEW_CODE if self._old_code.exists() else ""

    def _newest_list(self, keys) -> tuple[SignedFile | None, str]:
        """From the program or from this PC, whichever is newer, and what is wrong with them.

        A list signed with a key pair the app no longer accepts does not count.
        """
        found, damaged = [], {}
        for path in (self._shipped, self._list):
            data = _read(path, MAX_LIST)
            if data is None or data.strip() == b"{}":
                continue
            try:
                file = read_signed(data, REVOKED, keys=keys)
                _revoked_ids(file)
                found.append(file)
            except SignedFileError as error:
                log.warning("Access check: a list of revoked keys was ignored. %s", error)
                damaged[path] = _stated_number(data)
        newest = max(found, key=lambda file: file.number, default=None)
        # Nobody needs to know about one that is older than the list in use anyway.
        lost = [path for path, number in damaged.items()
                if newest is None or number is None or number > newest.number]
        warning = (_LIST_DAMAGED if self._list in lost else _OWN_LIST_DAMAGED) if lost else ""
        return newest, warning


def _kept_fields(content: bytes) -> tuple[str, date | None]:
    """The key and the latest date it has seen. Any of several errors if they are damaged."""
    fields = json.loads(content)
    text, seen = fields["key"], fields["seen"]
    if not isinstance(text, str):
        raise TypeError("No key")
    return text, None if seen is None else date.fromisoformat(seen)


def _stated_number(data: bytes) -> int | None:
    """What a list that cannot be trusted says about its age, if it can be read at all."""
    try:
        number = json.loads(data)["number"]
        return number if type(number) is int else None
    except (ValueError, KeyError, TypeError, RecursionError):
        return None


def list_content(ids: list[str]) -> bytes:
    return json.dumps({"revoked": sorted(ids)}).encode("ascii")


def _revoked_ids(file: SignedFile) -> frozenset[str]:
    try:
        ids = json.loads(file.content)["revoked"]
        if isinstance(ids, list) and all(map(is_key_id, ids)):
            return frozenset(ids)
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    raise SignedFileError("The list of revoked keys cannot be read")


def _read(path: Path, limit: int) -> bytes | None:
    """None if there is no such file. More than the limit is cut, which makes it invalid."""
    try:
        with path.open("rb") as file:
            return file.read(limit + 1)
    except FileNotFoundError:
        return None


def write_safely(path: Path, content: bytes) -> None:
    """Replace a file completely or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    try:
        with temporary.open("wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
