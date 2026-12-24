"""Files the owner has signed: the list of revoked keys, draft rules, strategy knowledge.

One small JSON envelope holds the file and four facts that the signature covers with it:

- the channel, so that signed rules can never be passed off as signed knowledge;
- a number that only rises, so that an older file never replaces a newer one;
- the day it was signed;
- the content itself, any bytes, unchanged.

The key maker writes these files; the app only reads them.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from draftiqe7.access.public_keys import (
    PublicKeysError,
    from_text,
    is_signed,
    load_public_keys,
    to_text,
)

if TYPE_CHECKING:  # public_keys.py says why it is not loaded here
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

FORMAT = 1
MAX_BYTES = 20_000_000  # of the whole file
MAX_NUMBER = 10**12
_CHANNEL = re.compile(r"[a-z][a-z0-9-]{0,39}")
_FIELDS = {"format", "channel", "number", "made", "content", "signature"}


class SignedFileError(ValueError):
    """Refused, with a reason that can be shown to the player."""


class OlderFileError(SignedFileError):
    """Properly signed, but not newer than what is already in use."""


@dataclass(frozen=True)
class SignedFile:
    channel: str
    number: int
    made: date
    content: bytes


def signed_message(file: SignedFile) -> bytes:
    """What the owner's signature covers. No line break fits into the facts before the content."""
    if not _CHANNEL.fullmatch(file.channel):
        raise ValueError("A channel is named with small letters, numbers and hyphens")
    if type(file.number) is not int or not 0 < file.number < MAX_NUMBER:
        raise ValueError("The number of a signed file must be positive")
    facts = f"DRAFTIQE7 signed file {FORMAT}\n{file.channel}\n{file.number}\n{file.made}\n"
    return facts.encode("ascii") + file.content


def envelope(file: SignedFile, signature: bytes) -> bytes:
    fields = {"format": FORMAT, "channel": file.channel, "number": file.number,
              "made": file.made.isoformat(), "content": to_text(file.content),
              "signature": to_text(signature)}
    return (json.dumps(fields, indent=1) + "\n").encode("ascii")


def read_signed(
    data: bytes,
    channel: str,
    *,
    newer_than: int | None = None,
    keys: tuple[Ed25519PublicKey, ...] | None = None,
) -> SignedFile:
    """The checked file, or SignedFileError. Nothing in it is used before the check.

    `newer_than` is the number of the file in use. `keys` are the app's own unless a test
    gives others. Without any public key nothing can be checked, so everything is refused.
    """
    if keys is None:
        try:
            keys = load_public_keys()
        except PublicKeysError as error:
            raise SignedFileError(str(error)) from error
    if not keys:
        raise SignedFileError("This version of the app has no public key to check the file with")
    if len(data) > MAX_BYTES:
        raise SignedFileError("The file is too large")
    try:
        fields = json.loads(data)
        if fields.keys() != _FIELDS or fields["format"] != FORMAT:
            raise ValueError("Unknown format")
        file = SignedFile(fields["channel"], fields["number"],
                          date.fromisoformat(fields["made"]), from_text(fields["content"]))
        message, signature = signed_message(file), from_text(fields["signature"])
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise SignedFileError("This is not a signed file, or it is damaged") from error
    if not is_signed(message, signature, keys):
        raise SignedFileError(
            "The file was changed, or was not signed with a key this app accepts")
    if file.channel != channel:
        raise SignedFileError(f"The file is meant for something else ({file.channel})")
    if newer_than is not None and file.number <= newer_than:
        raise OlderFileError("The file is not newer than the one in use")
    return file
