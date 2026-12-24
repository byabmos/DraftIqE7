"""Whether this installation may be used, decided on this PC alone.

Everything is kept in the folder "access" of the user data folder, apart from the profiles.
A key that does not fit changes nothing: profiles are not read, locked or deleted here.

Honest limits, also in docs/access_keys.md: whoever can change the files of this PC can get
around any check made on it, for example by deleting the list of revoked keys, or by copying
this folder to another PC together with the installation code in it.
"""

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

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
from draftiqe7.access.public_keys import PublicKeysError, load_public_keys
from draftiqe7.access.signed import (
    OlderFileError,
    SignedFile,
    SignedFileError,
    read_signed,
)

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


def written(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


@dataclass(frozen=True)
class Status:
    state: State
    code: str = ""  # of this installation
    key: AccessKey | None = None
    message: str = ""  # for the player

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
}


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
            current = self._newest_list(keys)
            if current is not None:
                if new.number < current.number:
                    raise OlderFileError("This list is older than the one in use")
                if new.number == current.number:
                    return current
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
        except PublicKeysError:
            state = State.BAD_PROGRAM
        except OSError as error:
            log.warning("Access check: %s", type(error).__name__)
            state = State.UNREADABLE
        return Status(state, message=_MESSAGES[state])

    def _check(self, keys) -> Status:
        code = self._installation_code()
        kept = _read(self._key, 4 * MAX_TEXT)
        if kept is None:
            return Status(State.MISSING, code, message=_MESSAGES[State.MISSING])
        try:
            fields = json.loads(kept)
            text, seen = fields["key"], fields["seen"]
            seen = None if seen is None else date.fromisoformat(seen)
            if not isinstance(text, str):
                raise TypeError
        except (ValueError, KeyError, TypeError, RecursionError):
            return Status(State.DAMAGED, code, message=_MESSAGES[State.DAMAGED])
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
        status, latest = self._judge(text, kept, self._installation_code(), keys)
        if status.opens:
            self._keep(text, latest)
        return status

    def _kept_date(self, text: str) -> date | None:
        """The same key entered again does not forget the latest date it has seen."""
        try:
            fields = json.loads(_read(self._key, 4 * MAX_TEXT) or b"{}")
            if fields["key"] == text and fields["seen"]:
                return date.fromisoformat(fields["seen"])
        except (ValueError, KeyError, TypeError, RecursionError):
            pass
        return None

    def _keep(self, text: str, seen: date | None) -> None:
        fields = {"key": text, "seen": seen.isoformat() if seen else None}
        write_safely(self._key, json.dumps(fields).encode("utf-8"))

    def _judge(self, text: str, seen: date | None, code: str, keys) -> tuple[Status, date | None]:
        """The answer for one key, and the latest date known, if the key has an end."""
        def refused(state: State, key: AccessKey | None = None, message: str = "") -> Status:
            return Status(state, code, key, message or _MESSAGES[state])

        try:
            key = read_key(text, keys)
        except UnreadableKey:
            return refused(State.DAMAGED), seen
        except NotSigned:
            return refused(State.CHANGED), seen
        if key.code != code:
            return refused(State.WRONG_PC, key), seen
        listed = self._newest_list(keys)
        if listed is not None and key.id in _revoked_ids(listed):
            return refused(State.REVOKED, key), seen
        if key.until is None:
            return Status(State.VALID, code, key, f"This key was made for {key.name}. "
                          "It has no end date."), None
        # The date of a PC can be wrong or set back. It is never before the day the key was
        # made, nor before a day the app has already seen.
        today = self._today()
        latest = max(today, key.made, seen or key.made)
        if latest > key.until:
            message = f"This key ended on {written(key.until)}. Ask the owner for a new one."
            if today <= key.until:
                message += (f" This PC now says {written(today)}, but the app has already been "
                            f"used on {written(latest)}.")
            return refused(State.EXPIRED, key, message), latest
        return Status(State.VALID, code, key, f"This key was made for {key.name}. "
                      f"It works until {written(key.until)}."), latest

    def _installation_code(self) -> str:
        kept = _read(self._code, 200)
        if kept is not None:
            try:
                return read_code(kept.decode("ascii"))
            except ValueError:
                log.warning("Access check: the installation code was damaged, so it is new")
        code = new_code()
        write_safely(self._code, code.encode("ascii"))
        return code

    def _newest_list(self, keys) -> SignedFile | None:
        """From the program or from this PC, whichever is newer.

        A list signed with a key pair the app no longer accepts does not count.
        """
        found = []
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
        return max(found, key=lambda file: file.number, default=None)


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
