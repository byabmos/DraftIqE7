"""Removing private details from report text (milestone M4).

`redact` only returns a new string: it reads and writes no files, and uses no
network. It recognises the patterns below and the names it is given. It cannot
find every private detail, so a report must still be shown before export.
"""

import os
import platform
import re
from collections.abc import Iterable, Mapping

# Characters Windows does not allow in a folder name, so they end a user name.
_NAME = r'[^\\/:*?"<>|\r\n]'

# C:\Users\name, C:\\Users\\name (as Python prints it), C:/Users/name, /home/name
_USER_FOLDER = re.compile(
    rf"(?P<root>(?:[\\/]+Users|(?<![\w.])/home)[\\/]+)"
    rf"(?:{_NAME}+(?=[\\/])|[^\\/:*?\"'<>|\r\n]+)",
    re.IGNORECASE,
)
# "OneDrive - Company Name" reveals an employer or school.
_ONEDRIVE = re.compile(rf"(OneDrive) - (?:{_NAME}+(?=[\\/])|[^\\/:*?\"'<>|\r\n]+)", re.IGNORECASE)
# \\SERVER\share
_NETWORK_PATH = re.compile(r"(?:^|(?<=[\s\"'(]))(\\{2}|\\{4})[\w.$-]+(?=\\)", re.MULTILINE)

_EMAIL = re.compile(r"[\w.+%-]+(?:@|%40)[\w-]+(?:\.[\w-]+)+")

_SECRETS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL),
    re.compile(r"\b(?:gh[pousr]_|github_pat_|sk-)[\w-]{16,}"),
    re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+"),  # JSON web token
)
# user:password@host inside a web address
_URL_LOGIN = re.compile(r"(?<=://)[^/\s\"'@<>]+(?=@)")
_BEARER = re.compile(r"\b(Bearer|Basic) +[\w.~+/=-]{8,}")
# password=..., "api_key": "...", token: ...   (not exception names like TokenError:)
_ASSIGNED = re.compile(
    r"(?P<key>\b[\w-]*(?:password|passwd|pwd|token|secret|api[_-]?key|authorization|cookie)"
    r"(?<!error)[\w-]*(?<!error)[\"']?[ \t]*[:=][ \t]*)"
    r"(?!(?:Bearer|Basic) )(?P<value>\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s,;&\"'}\])]+)",
    re.IGNORECASE,
)


def local_identifiers(env: Mapping[str, str] | None = None) -> tuple[list[str], list[str]]:
    """This PC's user names and computer names, to pass to `redact`."""
    env = os.environ if env is None else env
    users = [env[key] for key in ("USERNAME", "USER") if env.get(key)]
    computers = [name for name in (env.get("COMPUTERNAME"), platform.node()) if name]
    return users, computers


def _remove_names(text: str, labelled: Iterable[tuple[str, str]]) -> str:
    # All kinds together, longest first, so "Ann Lee" goes before "Ann".
    names = [(name.strip(), label) for name, label in labelled]
    for name, label in sorted(names, key=lambda pair: len(pair[0]), reverse=True):
        if len(name) < 2:  # one letter identifies nobody
            continue
        # Whole words only, never our own <labels>, never a code file such as main.py.
        pattern = rf"(?<![\w<]){re.escape(name)}(?![\w>])(?!\.py\b)"
        text = re.sub(pattern, label, text, flags=re.IGNORECASE)
    return text


def redact(
    text: str,
    *,
    user_names: Iterable[str] = (),
    computer_names: Iterable[str] = (),
    profile_names: Iterable[str] = (),
) -> str:
    """Return `text` with private details replaced by labels such as <user>."""
    for pattern in _SECRETS:
        text = pattern.sub("<secret>", text)
    text = _URL_LOGIN.sub("<secret>", text)
    text = _BEARER.sub(r"\1 <secret>", text)
    text = _ASSIGNED.sub(
        lambda m: m["key"] + (m["value"][0] + "<secret>" + m["value"][0]
                              if m["value"][0] in "\"'" else "<secret>"),
        text,
    )
    text = _EMAIL.sub("<email>", text)
    text = _USER_FOLDER.sub(r"\g<root><user>", text)
    text = _ONEDRIVE.sub(r"\1", text)
    text = _NETWORK_PATH.sub(r"\1<computer>", text)
    return _remove_names(
        text,
        [(name, "<user>") for name in user_names]
        + [(name, "<computer>") for name in computer_names]
        + [(name, "<profile>") for name in profile_names],
    )
