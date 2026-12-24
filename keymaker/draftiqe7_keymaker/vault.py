"""The private key in a file, encrypted with the owner's passphrase.

Scrypt turns the passphrase into a key and Fernet encrypts with it, both from the
`cryptography` library and used as its documentation describes. Neither the passphrase nor
the private key is ever part of a message, and this program keeps no log.
"""

import base64
import json
import os

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from draftiqe7.access.public_keys import to_text

KIND = "draftiqe7-private-key"
MIN_PASSPHRASE = 12
COST = 2**17  # about 130 MB of memory and half a second for each guess


class KeyMakerError(Exception):
    """Something the owner should read."""


class WrongPassphrase(KeyMakerError):
    pass


def _locksmith(passphrase: str, salt: bytes, cost: int) -> Fernet:
    key = Scrypt(salt=salt, length=32, n=cost, r=8, p=1).derive(passphrase.encode("utf-8"))
    return Fernet(base64.urlsafe_b64encode(key))


def public_text(private: Ed25519PrivateKey) -> str:
    return to_text(private.public_key().public_bytes_raw())


def lock(private: Ed25519PrivateKey, passphrase: str) -> bytes:
    """What the file holds."""
    if len(passphrase) < MIN_PASSPHRASE:
        raise KeyMakerError(f"Use a passphrase of at least {MIN_PASSPHRASE} characters, "
                            "for example four or five random words")
    salt = os.urandom(16)
    token = _locksmith(passphrase, salt, COST).encrypt(private.private_bytes_raw())
    fields = {"kind": KIND, "format": 1, "public": public_text(private), "salt": salt.hex(),
              "cost": COST, "encrypted": token.decode("ascii")}
    return json.dumps(fields, indent=1).encode("ascii")


def _fields(content: bytes) -> dict:
    try:
        fields = json.loads(content)
        if fields["kind"] != KIND or fields["format"] != 1:
            raise ValueError
        if fields["cost"] not in [2**i for i in range(4, 21)]:
            raise ValueError
        bytes.fromhex(fields["salt"])
        str(fields["public"]), fields["encrypted"].encode("ascii")
        return fields
    except (ValueError, KeyError, TypeError, AttributeError):
        raise KeyMakerError("The file with the private key is damaged. Use your backup.") from None


def public_of(content: bytes) -> str:
    """The public key, which is not secret and needs no passphrase."""
    return _fields(content)["public"]


def unlock(content: bytes, passphrase: str) -> Ed25519PrivateKey:
    fields = _fields(content)
    locksmith = _locksmith(passphrase, bytes.fromhex(fields["salt"]), fields["cost"])
    try:
        private = Ed25519PrivateKey.from_private_bytes(locksmith.decrypt(fields["encrypted"]))
    except InvalidToken:
        raise WrongPassphrase("The passphrase is not right") from None
    if public_text(private) != fields["public"]:
        raise KeyMakerError("The file with the private key is damaged. Use your backup.")
    return private
