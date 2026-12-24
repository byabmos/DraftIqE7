"""Installation codes and access keys as text.

A key looks like DE7K1.<facts>.<signature>. The facts are plain JSON that anyone can read;
the signature is what nobody but the owner can make.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from draftiqe7.access.public_keys import from_text, is_signed, to_text

if TYPE_CHECKING:  # public_keys.py says why it is not loaded here
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PREFIX = "DE7K1"
MAX_TEXT = 2000  # characters of a key
MAX_NAME = 60
# Named in what is signed, so a signature for one purpose never fits another.
_PURPOSE = b"DRAFTIQE7 access key 1\n"

# ---------------------------------------------------------------- installation codes

_LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # without I, L, O and U, which are misread
_RANDOM, _CHECK = 16, 4


def _check_letters(body: str) -> str:
    """Catch a code that was mistyped, before a useless key is made for it."""
    number = int.from_bytes(hashlib.sha256(body.encode("ascii")).digest()[:4], "big")
    return "".join(_LETTERS[number >> 5 * i & 31] for i in range(_CHECK))


def new_code() -> str:
    """Random, 80 bits. It says nothing about the PC or its user."""
    body = "".join(secrets.choice(_LETTERS) for _ in range(_RANDOM))
    return _grouped(body + _check_letters(body))


def _grouped(plain: str) -> str:
    return "-".join(plain[i:i + 4] for i in range(0, len(plain), 4))


def read_code(text: str) -> str:
    """The code as the app shows it, however it was typed. ValueError if mistyped."""
    plain = re.sub(r"[\s-]", "", text).upper().translate(str.maketrans("ILO", "110"))
    if len(plain) != _RANDOM + _CHECK or set(plain) - set(_LETTERS):
        raise ValueError(f"An installation code has {_RANDOM + _CHECK} letters and numbers")
    if _check_letters(plain[:_RANDOM]) != plain[_RANDOM:]:
        raise ValueError("This installation code has a typing mistake")
    return _grouped(plain)


# ---------------------------------------------------------------- keys

class UnreadableKey(ValueError):
    """Not a key, or a part of it is missing."""


class NotSigned(ValueError):
    """It has the form of a key, but the owner did not sign exactly this."""


@dataclass(frozen=True)
class AccessKey:
    id: str  # what a revocation names
    name: str  # whom the owner made it for
    code: str
    made: date
    until: date | None = None  # the last day it works


def key_facts(key: AccessKey) -> bytes:
    facts = {"id": key.id, "name": key.name, "code": key.code, "made": key.made.isoformat(),
             "until": key.until.isoformat() if key.until else None}
    return json.dumps(facts, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def key_message(facts: bytes) -> bytes:
    """What the owner's signature covers."""
    return _PURPOSE + facts


def key_text(facts: bytes, signature: bytes) -> str:
    return f"{PREFIX}.{to_text(facts)}.{to_text(signature)}"


def is_key_id(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{12}", value) is not None


def _facts(content: bytes) -> AccessKey:
    stated = json.loads(content)
    if stated.keys() != {"id", "name", "code", "made", "until"} or not is_key_id(stated["id"]):
        raise ValueError("Unknown facts")
    if not isinstance(stated["name"], str) or len(stated["name"]) > MAX_NAME:
        raise ValueError("Bad name")
    until = stated["until"]
    return AccessKey(stated["id"], stated["name"], read_code(stated["code"]),
                     date.fromisoformat(stated["made"]),
                     None if until is None else date.fromisoformat(until))


def read_key(text: str, keys: tuple[Ed25519PublicKey, ...]) -> AccessKey:
    """Check the signature, then read the facts. Whether they suit this PC comes later.

    Spaces and line breaks are ignored, since mail programs add them.
    """
    if len(text) > MAX_TEXT:
        raise UnreadableKey("Too long for a key")
    match = re.fullmatch(rf"{PREFIX}\.([\w-]+)\.([\w-]+)", re.sub(r"\s", "", text), re.ASCII)
    if match is None:
        raise UnreadableKey("Not in the form of a key")
    try:
        facts, signature = (from_text(part) for part in match.groups())
    except ValueError as error:
        raise UnreadableKey("A part of the key is missing") from error
    if not is_signed(key_message(facts), signature, keys):
        raise NotSigned("The signature does not fit")
    try:
        return _facts(facts)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise UnreadableKey("The key holds something this version does not know") from error
