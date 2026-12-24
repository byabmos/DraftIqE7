"""Opening an account file safely and finding the reader that understands it.

The file is only ever data. Nothing in it is run, and no path or address in it is used.
Each program's format has a reader of its own; two formats are never assumed to be alike.
"""

import json
import logging
import re
from pathlib import Path
from typing import Protocol

from draftiqe7.account.fribbels import FRIBBELS
from draftiqe7.account.model import Account, ImportRefused

log = logging.getLogger("draftiqe7")
# Far more than an account needs, and little enough for a PC with 4 GB (docs/account_import.md).
# Tiny entries take many times their size in memory, so they are counted before parsing.
MAX_BYTES = 32 * 1024 * 1024
MAX_GROUPS = 400_000  # lists and objects
MAX_VALUES = 2_000_000
MAX_DEPTH = 32  # a save has about ten levels


class Reader(Protocol):
    """What a format needs. A new one also needs a real file, a passed test and approval."""

    id: str
    name: str
    usual_place: str
    file_types: str  # for the file chooser, for example "*.json"
    never_in_file: tuple[str, ...]  # what a player may expect and must not look for

    @property
    def tested_versions(self) -> tuple[str, ...]:
        """The program versions whose real files were read correctly. Often none yet."""

    def recognises(self, data: dict) -> bool: ...

    def read(self, data: dict) -> Account: ...


READERS: tuple[Reader, ...] = (FRIBBELS,)


def how_tested(reader: Reader) -> str:
    """The honest sentence about how far a format has been tried."""
    if not reader.tested_versions:
        return (f"Not tested yet: this was built from the public source code of {reader.name} "
                "and has never been tried with a real, current file.")
    return f"Tested with real files of {reader.name} {', '.join(reader.tested_versions)}."


def _content(path: Path) -> bytes:
    try:
        if not path.is_file():  # also turns away folders and devices
            raise ImportRefused("There is no such file.")
        with path.open("rb") as file:
            content = file.read(MAX_BYTES + 1)
    except (OSError, ValueError) as error:
        if isinstance(error, ImportRefused):
            raise
        raise ImportRefused("The file could not be opened. Another program may be using it, or "
                            "Windows does not allow reading it.") from error
    if len(content) > MAX_BYTES:
        raise ImportRefused(f"The file is larger than {MAX_BYTES // 1024 ** 2} MB, which is more "
                            "than an account save should need.")
    if not content.strip(b"\0 \t\r\n"):
        raise ImportRefused("The file is empty.")
    return content


# A whole text, so that brackets inside it do not count, or a quote that nothing closes.
_TOKENS = re.compile(rb'"[^"\\]*+(?:\\.[^"\\]*+)*+"|["\[\]{}]', re.DOTALL)


def _refuse_if_unreasonable(content: bytes) -> None:
    """Look at the size and the depth of the contents before anything is built from them."""
    groups = depth = 0
    for token in _TOKENS.finditer(content):
        mark = content[token.start()]
        if mark in b"[{":
            groups += 1
            depth += 1
            if depth > MAX_DEPTH:
                raise ImportRefused("This is not a save file, or it is damaged: its contents are "
                                    "nested too deeply.")
            if groups > MAX_GROUPS:
                break
        elif mark in b"]}":
            depth -= 1
        elif token.end() - token.start() == 1:
            return  # the text ends inside a word; the parser finds that too and says so
    if groups > MAX_GROUPS or content.count(b",") > MAX_VALUES:
        raise ImportRefused("The file holds far more entries than an account save should need.")


def _fields(pairs: list) -> dict:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ImportRefused("The file is damaged: it states the same thing twice.")
    return found


def _no_constant(_word: str) -> None:
    raise ImportRefused("The file is damaged: it holds a number that is none.")


def _parse(content: bytes) -> object:
    _refuse_if_unreasonable(content)
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ImportRefused("This is not a save file: it is not readable text.") from error
    try:
        # The two functions also let other threads work, so the window stays alive meanwhile.
        return json.loads(text, object_pairs_hook=_fields, parse_constant=_no_constant)
    except json.JSONDecodeError as error:
        ends = error.pos >= len(text.rstrip()) - 1 or error.msg.startswith("Unterminated string")
        if text.lstrip()[:1] == "{" and ends:
            raise ImportRefused("The file ends too early. It was cut off, or is still being "
                                "written. Try again.") from error
        raise ImportRefused("This is not a save file, or it is damaged.") from error
    except ImportRefused:
        raise
    except (ValueError, RecursionError) as error:  # for example an endless number
        raise ImportRefused("This is not a save file, or it is damaged.") from error


def parse_account(content: bytes) -> tuple[Reader, Account]:
    data = _parse(content)
    if isinstance(data, dict):
        for reader in READERS:
            if reader.recognises(data):
                return reader, reader.read(data)
    raise ImportRefused("The file is not in a format this app can read. It reads the save file "
                        f"of {' or '.join(reader.name for reader in READERS)}.")


def read_account(path: Path) -> tuple[Reader, Account]:
    """The whole account, or ImportRefused with a reason for the player.

    Items that cannot be understood are left out and listed in the account's remarks.
    """
    try:
        return parse_account(_content(path))
    except ImportRefused:
        raise
    except MemoryError as error:
        raise ImportRefused("The file needs more memory than this PC has free.") from error
    except Exception as error:  # a file must never be able to stop the app
        log.error("An account file broke its reader: %s", type(error).__name__)
        raise ImportRefused("The file is built in a way this app does not understand.") from error
