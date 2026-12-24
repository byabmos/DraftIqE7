"""The owner's public keys, and checking a signature with them.

They come from one place, public_keys.json beside this file. It is shipped empty, since
only the owner can make the first pair of keys. While it is empty nobody is asked for a
key. It holds up to two, so that one pair can be replaced by another.

The `cryptography` library is loaded only once there is a key to check with. So a PC on
which it cannot be loaded still starts the app, which can then say what is wrong.
"""

from __future__ import annotations

import base64
import binascii
import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

FILE = Path(__file__).with_name("public_keys.json")
FORMAT = 1
MOST = 2


class PublicKeysError(Exception):
    """The file is there to be filled in by hand or by the key maker, and is wrong."""


class LibraryError(PublicKeysError):
    """There is a public key, but the library that checks with it cannot be loaded."""


def to_text(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def from_text(text: str) -> bytes:
    """The reverse of `to_text`. ValueError for anything that function would not write.

    Decoders usually ignore a few bits of the last character, so that two texts could
    mean the same key. Here every changed character counts.
    """
    try:
        data = base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
    except binascii.Error as error:
        raise ValueError(str(error)) from error
    if to_text(data) != text:
        raise ValueError("Not written the usual way")
    return data


def parse_public_keys(content: bytes) -> tuple[Ed25519PublicKey, ...]:
    try:
        stated = json.loads(content)
        texts = stated["keys"]
        if stated["format"] != FORMAT or not isinstance(texts, list):
            raise ValueError("Unknown format")
        if len(texts) > MOST or len(set(texts)) != len(texts):
            raise ValueError(f"At most {MOST} different keys")
        raw = [from_text(text) for text in texts]
        if not raw:
            return ()
        make = _library().from_public_bytes
        return tuple(make(key) for key in raw)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise PublicKeysError("The app's list of public keys is damaged") from error


def _library() -> type[Ed25519PublicKey]:
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except Exception as error:  # a missing or blocked file, in whatever way that shows
        raise LibraryError("The part of the app that checks keys cannot be loaded") from error
    return Ed25519PublicKey


def load_public_keys(path: Path | None = None) -> tuple[Ed25519PublicKey, ...]:
    """Empty when the owner has not set up access keys yet."""
    try:
        return parse_public_keys((path or FILE).read_bytes())
    except OSError as error:
        raise PublicKeysError("The app's list of public keys is missing") from error


def is_signed(message: bytes, signature: bytes, keys: tuple[Ed25519PublicKey, ...]) -> bool:
    if not keys:
        return False
    from cryptography.exceptions import InvalidSignature

    for key in keys:
        try:
            key.verify(signature, message)
            return True
        except InvalidSignature:
            continue
    return False
