"""The owner's public keys, and checking a signature with them.

They come from one place, public_keys.json beside this file. It is shipped empty, since
only the owner can make the first pair of keys. While it is empty nobody is asked for a
key. It holds up to two, so that one pair can be replaced by another.
"""

import base64
import binascii
import json
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

FILE = Path(__file__).with_name("public_keys.json")
FORMAT = 1
MOST = 2


class PublicKeysError(Exception):
    """The file is there to be filled in by hand or by the key maker, and is wrong."""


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
        return tuple(Ed25519PublicKey.from_public_bytes(from_text(text)) for text in texts)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise PublicKeysError("The app's list of public keys is damaged") from error


def load_public_keys(path: Path | None = None) -> tuple[Ed25519PublicKey, ...]:
    """Empty when the owner has not set up access keys yet."""
    try:
        return parse_public_keys((path or FILE).read_bytes())
    except OSError as error:
        raise PublicKeysError("The app's list of public keys is missing") from error


def is_signed(message: bytes, signature: bytes, keys: tuple[Ed25519PublicKey, ...]) -> bool:
    for key in keys:
        try:
            key.verify(signature, message)
            return True
        except InvalidSignature:
            continue
    return False
