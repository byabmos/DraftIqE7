"""Everything the key maker does, without its window.

Its folder holds two files: the encrypted private key, and a register of the keys made with
the numbers of signed files. Both belong in every backup.
"""

import hashlib
import json
import os
import secrets
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from draftiqe7.access.checking import REVOKED, list_content, write_safely
from draftiqe7.access.keys import (
    MAX_NAME,
    AccessKey,
    key_facts,
    key_message,
    key_text,
    read_code,
    read_key,
)
from draftiqe7.access.public_keys import FORMAT, parse_public_keys
from draftiqe7.access.signed import SignedFile, envelope, read_signed, signed_message
from draftiqe7.app_update.notice import (
    CHANNEL,
    MAX_CHANGES,
    MAX_INSTALLER,
    NOTICE,
    Notice,
    UpdateProblem,
    installer_name,
    read_notice,
    to_content,
    version_of,
)
from draftiqe7_keymaker import vault
from draftiqe7_keymaker.vault import KeyMakerError

PRIVATE = "private.key"  # *.key is also in .gitignore
REGISTER = "register.json"
OVERRIDE = "DRAFTIQE7_KEYMAKER_DIR"


def default_folder() -> Path:
    """Apart from the app's own data, so that a copy or report of that never holds it."""
    if os.environ.get(OVERRIDE):
        return Path(os.environ[OVERRIDE])
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".local" / "share") / "DraftIqE7KeyMaker"


@dataclass(frozen=True)
class Issued:
    """A key that was made, as the register keeps it."""

    key: AccessKey
    text: str
    revoked: date | None = None


@dataclass
class _Register:
    keys: list[Issued]
    numbers: dict[str, int]  # the last number of each channel
    list_made: date | None = None
    old_public: str | None = None  # of the key pair before this one
    backed_up: bool = False  # everything that cannot be made again is in a backup


def _write_register(register: _Register) -> bytes:
    def day(value: date | None) -> str | None:
        return value.isoformat() if value else None

    keys = [{"id": i.key.id, "name": i.key.name, "code": i.key.code, "made": day(i.key.made),
             "until": day(i.key.until), "revoked": day(i.revoked), "text": i.text}
            for i in register.keys]
    return json.dumps(
        {"format": 1, "keys": keys, "numbers": register.numbers,
         "list_made": day(register.list_made), "old_public": register.old_public,
         "backed_up": register.backed_up}, ensure_ascii=False, indent=1).encode("utf-8")


def _read_register(content: bytes) -> _Register:
    def day(value: str | None) -> date | None:
        return date.fromisoformat(value) if value else None

    try:
        fields = json.loads(content)
        if fields["format"] != 1:
            raise ValueError
        keys = [Issued(AccessKey(k["id"], k["name"], k["code"], date.fromisoformat(k["made"]),
                                 day(k["until"])), k["text"], day(k["revoked"]))
                for k in fields["keys"]]
        return _Register(keys, dict(fields["numbers"]), day(fields["list_made"]),
                         fields["old_public"], fields["backed_up"])
    except (ValueError, KeyError, TypeError):
        raise KeyMakerError(
            f"The list of keys ({REGISTER}) is damaged. Use your backup.") from None


class KeyMaker:
    def __init__(self, folder: Path, now: Callable[[], datetime] = datetime.now) -> None:
        self.folder = folder
        self._now = now
        self._private: Ed25519PrivateKey | None = None
        self._register = _Register([], {})
        if self.exists:
            try:
                self._register = _read_register((folder / REGISTER).read_bytes())
            except FileNotFoundError:  # going on would forget who is revoked
                raise KeyMakerError(
                    f"The list of keys ({REGISTER}) is missing. Use your backup.") from None

    # ---------------------------------------------------------------- the key pair

    @property
    def exists(self) -> bool:
        return (self.folder / PRIVATE).exists()

    @property
    def unlocked(self) -> bool:
        return self._private is not None

    @property
    def backed_up(self) -> bool:
        return self._register.backed_up

    @property
    def has_old_public(self) -> bool:
        return self._register.old_public is not None

    @property
    def public(self) -> str:
        return vault.public_of((self.folder / PRIVATE).read_bytes())

    def create(self, passphrase: str) -> None:
        if self.exists:
            raise KeyMakerError("There is a key pair already")
        private = Ed25519PrivateKey.generate()
        locked = vault.lock(private, passphrase)
        self._set_register_aside()
        self._save()
        write_safely(self.folder / PRIVATE, locked)
        self._private = private

    def _set_register_aside(self) -> None:
        """Without its private key a list of keys is of no use here, but it is not deleted."""
        old = self.folder / REGISTER
        if old.exists():
            os.replace(old, self.folder / f"replaced {self._now():%Y-%m-%d %H%M%S}.json")

    def unlock(self, passphrase: str) -> None:
        self._private = vault.unlock((self.folder / PRIVATE).read_bytes(), passphrase)

    def replace_pair(self, passphrase: str) -> None:
        """A new pair. The old public key is remembered, and nothing is deleted.

        The old passphrase is not needed, since it may be the reason for this.
        """
        private = Ed25519PrivateKey.generate()
        locked = vault.lock(private, passphrase)
        write_safely(self.folder / f"replaced {self._now():%Y-%m-%d %H%M%S}.key",
                     (self.folder / PRIVATE).read_bytes())
        self._register.old_public = self.public
        self._register.backed_up = False
        self._new_list()  # the same revocations, to be signed with the new key
        self._save()
        write_safely(self.folder / PRIVATE, locked)
        self._private = private

    def _seal(self, message: bytes) -> bytes:
        if self._private is None:
            raise KeyMakerError("Enter your passphrase first")
        return self._private.sign(message)

    # ---------------------------------------------------------------- keys

    @property
    def keys(self) -> tuple[Issued, ...]:
        return tuple(self._register.keys)

    def issue(self, code: str, name: str, until: date | None = None) -> Issued:
        """A key for one installation. `until` is the last day it works."""
        today = self._now().date()
        try:
            code = read_code(code)
        except ValueError as error:
            raise KeyMakerError(str(error)) from None
        name = " ".join(name.split())
        if not name or len(name) > MAX_NAME or not name.isprintable():
            raise KeyMakerError(f"Enter a name of up to {MAX_NAME} letters")
        if until is not None and until < today:
            raise KeyMakerError("The end date has already passed")
        key = AccessKey(secrets.token_hex(6), name, code, today, until)
        facts = key_facts(key)
        issued = Issued(key, key_text(facts, self._seal(key_message(facts))))
        # The same reading as in the app, before the key is given to anyone.
        if read_key(issued.text, self._public_keys(old=False)) != key:
            raise KeyMakerError("The new key failed its own check")
        self._register.keys.append(issued)
        self._register.backed_up = False
        self._save()
        return issued

    def revoke(self, code: str) -> int:
        """Revoke every key made so far for this installation. A later one works again."""
        today, count = self._now().date(), 0
        for index, issued in enumerate(self._register.keys):
            if issued.key.code == code and issued.revoked is None:
                self._register.keys[index] = replace(issued, revoked=today)
                count += 1
        if count:
            self._new_list()
            self._register.backed_up = False
            self._save()
        return count

    # ---------------------------------------------------------------- signed files

    def _next_number(self, channel: str) -> int:
        """Always rising, even if an old backup of the register is in use again."""
        number = max(self._register.numbers.get(channel, 0) + 1,
                     int(f"{self._now():%Y%m%d%H%M}"))
        self._register.numbers[channel] = number
        return number

    def _new_list(self) -> None:
        self._register.list_made = self._now().date()
        self._next_number(REVOKED)

    def _signed(self, file: SignedFile) -> bytes:
        data = envelope(file, self._seal(signed_message(file)))
        read_signed(data, file.channel, keys=self._public_keys(old=False))
        return data

    def revocation_list(self) -> bytes:
        """Every revoked key, by number only: the list holds no names."""
        self._seal(b"")  # the passphrase first, before anything is changed
        if self._register.list_made is None:
            self._new_list()
            self._save()
        ids = [issued.key.id for issued in self._register.keys if issued.revoked]
        return self._signed(SignedFile(REVOKED, self._register.numbers[REVOKED],
                                       self._register.list_made, list_content(ids)))

    def sign_file(self, channel: str, content: bytes) -> bytes:
        """For rules or knowledge the owner has reviewed. Each signing gets a higher number."""
        if channel == REVOKED:
            raise KeyMakerError("The list of revoked keys is made from the keys themselves")
        if channel == CHANNEL:
            raise KeyMakerError("A new version of the app is signed with Prepare an update")
        self._seal(b"")
        try:
            number = self._next_number(channel)
            data = self._signed(SignedFile(channel, number, self._now().date(), content))
        except ValueError as error:
            raise KeyMakerError(str(error)) from None
        self._save()
        return data

    # ---------------------------------------------------------------- a new version

    def prepare_update(self, installer: Path, changes: str, target: Path) -> Notice:
        """Copy the installer into the update folder, with a signed notice beside it.

        The notice comes last: until then the folder still announces what it did before.
        """
        self._seal(b"")
        version = version_of(installer.name)
        if version is None:
            raise KeyMakerError("Choose the installer under the name it was built with, "
                                f"{installer_name('1.2.3')} for example")
        changes = "\n".join(" ".join(line.split()) for line in changes.strip().splitlines())
        if not changes or len(changes) > MAX_CHANGES:
            raise KeyMakerError(f"Write what changed, in up to {MAX_CHANGES} characters")
        size, checksum = self._copy_installer(installer, target)
        today = self._now().date()
        notice = Notice(version, today, size, checksum, changes)
        number = self._next_number(CHANNEL)
        data = self._signed(SignedFile(CHANNEL, number, today, to_content(notice)))
        # The same reading as in the app, before anything is announced.
        try:
            read_notice(data, self._public_keys(old=False))
        except UpdateProblem as problem:
            raise KeyMakerError(str(problem)) from None
        self._save()
        write_safely(target / NOTICE, data)
        return notice

    @staticmethod
    def _copy_installer(installer: Path, target: Path) -> tuple[int, str]:
        """Size and checksum of what was copied. It gets its name when it is complete."""
        checksum, size = hashlib.sha256(), 0
        handle, name = tempfile.mkstemp(".part", "update-", target)
        try:
            with os.fdopen(handle, "wb") as copy, installer.open("rb") as source:
                while block := source.read(1024 * 1024):
                    if not size and not block.startswith(b"MZ"):  # as every Windows program
                        raise KeyMakerError("This file is not a Windows program")
                    size += len(block)
                    if size > MAX_INSTALLER:
                        raise KeyMakerError("This file is too large for an installer")
                    checksum.update(block)
                    copy.write(block)
                copy.flush()
                os.fsync(copy.fileno())
            if not size:
                raise KeyMakerError("This file is empty")
            os.replace(name, target / installer.name)  # may be the chosen file itself
        except BaseException:
            Path(name).unlink(missing_ok=True)
            raise
        return size, checksum.hexdigest()

    # ---------------------------------------------------------------- the app

    def _public_texts(self, old: bool) -> list[str]:
        texts = [self.public]
        if old and self._register.old_public and self._register.old_public != texts[0]:
            texts.append(self._register.old_public)
        return texts

    def public_file(self, old: bool = True) -> bytes:
        """public_keys.json for the app."""
        fields = {"format": FORMAT, "keys": self._public_texts(old)}
        content = (json.dumps(fields, indent=2) + "\n").encode("ascii")
        parse_public_keys(content)
        return content

    def _public_keys(self, old: bool):
        return parse_public_keys(self.public_file(old))

    def write_into_app(self, project: Path, old: bool = True) -> Path:
        """Put the public keys and the revocation list into the app's source folder."""
        folder = next((place for place in (project / "src" / "draftiqe7" / "access", project)
                       if (place / "public_keys.json").is_file()), None)
        if folder is None:
            raise KeyMakerError("This is not the DraftIqE7 project folder")
        revoked = any(issued.revoked for issued in self._register.keys)
        content = self.revocation_list() if revoked else b"{}\n"
        write_safely(folder / "public_keys.json", self.public_file(old))
        write_safely(folder / "revoked_keys.json", content)
        return folder

    # ---------------------------------------------------------------- backup

    def back_up(self, target: Path) -> Path:
        """Copy both files to a new folder in `target`. The private key stays encrypted."""
        target = target.resolve()
        if any((place / ".git").exists() for place in (target, *target.parents)):
            raise KeyMakerError("This folder belongs to a project that may be published. "
                                "Choose another one, best on a USB stick.")
        folder = target / f"DraftIqE7 key maker backup {self._now():%Y-%m-%d %H%M%S}"
        backed_up = replace(self._register, backed_up=True)
        contents = {PRIVATE: (self.folder / PRIVATE).read_bytes(),
                    REGISTER: _write_register(backed_up)}
        for name, content in contents.items():
            write_safely(folder / name, content)
            if (folder / name).read_bytes() != content:
                raise KeyMakerError("The backup could not be read again. Try another place.")
        self._register = backed_up
        self._save()
        return folder

    def restore(self, source: Path) -> None:
        """Take over a backup. Only where there is no key pair yet, so nothing is lost."""
        if self.exists:
            raise KeyMakerError("There is a key pair already")
        try:
            private = (source / PRIVATE).read_bytes()
            register = (source / REGISTER).read_bytes()
        except OSError:
            raise KeyMakerError("This folder holds no backup of the key maker") from None
        vault.public_of(private)
        restored = _read_register(register)
        self._set_register_aside()
        self._register = restored
        write_safely(self.folder / REGISTER, register)
        write_safely(self.folder / PRIVATE, private)

    def _save(self) -> None:
        write_safely(self.folder / REGISTER, _write_register(self._register))
