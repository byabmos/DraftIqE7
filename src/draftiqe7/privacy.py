"""Removing private details from report text (milestone M4).

`redact` only returns a new string: it reads and writes no files, and uses no
network. It recognises the patterns below and the names it knows. It cannot find
every private detail, so a report must still be shown before export.

Speed matters: a report may hold a very long line. No pattern may retry from
every character of a long run, so repeated parts are anchored at the start of a
run or cannot backtrack. tests/test_privacy.py times this.
"""

import ipaddress
import os
import platform
import re
import unicodedata
from bisect import bisect_right
from collections.abc import Iterable, Mapping

# ---------------------------------------------------------------- secrets

_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL
)
# Keys recognisable by their shape, with no label next to them.
_KNOWN_KEYS = (
    re.compile(r"(?<![A-Za-z0-9])(?:gh[pousr]_|github_pat_|sk-)[\w-]{16,}"),
    re.compile(r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![0-9A-Z])"),  # Amazon
    re.compile(r"(?<![A-Za-z0-9])AIza[\w-]{30,}"),  # Google
    re.compile(r"(?<![A-Za-z0-9])xox[abeoprs]-[\w-]{10,}"),  # Slack
    re.compile(r"(?<![\w-])eyJ[\w-]*+\.[\w-]++\.[\w-]++"),  # JSON web token
    re.compile(r"(?<![A-Za-z0-9])DE7K1\.[\w-]++(?:\.[\w-]++)?"),  # our access keys hold a name
    # Installation codes. Hexadecimal groups of four would match too, which does no harm.
    re.compile(r"(?<![\w-])[0-9A-HJKMNP-TV-Z]{4}(?:-[0-9A-HJKMNP-TV-Z]{4}){4}(?![\w-])"),
)
# user:password@host inside a web address
_URL_LOGIN = re.compile(r"(?<=://)[^/\s\"'@<>]++(?=@)")
_BEARER = re.compile(r"\b(Bearer|Basic) +[\w.~+/=-]{8,}")

# A word and whatever joins it to a value. The word is judged in _sensitive.
_LABEL = re.compile(
    r"(?<![\w-])(?P<word>(?i:api|access|secret|private)[ ](?i:key)(?![\w-])|[\w-]++)"
    r"(?:(?P<sign>\\?[\"']?[ \t]*+[:=]>?[ \t]*+)"
    r"|(?P<said>[ \t]++(?i:is|was)(?:[ \t]*+[:=])?[ \t]++)"
    r"|(?P<space>[ \t]++))"
)
_QUOTED = re.compile(r"\"(?:\\.|\"\"|[^\"\\\r\n])*+\"?|'(?:\\.|''|[^'\\\r\n])*+'?")
_REST_OF_LINE = re.compile(r"[^\r\n&]*+")
_ONE_VALUE = re.compile(r"(?:(?:Bearer|Basic|Token|ApiKey) ++)?[^\s,;&\"'}\])]*+")
_TYPE_NAME = re.compile(
    r"(?:str|bytes|int|bool|float|None|null|True|False|Optional\[\w++\])(?![^\s,;)\]}=|:\"'])(?:[ \t]*+\|[ \t]*+None)?"
)
_DEFAULT_SIGN = re.compile(r"[ \t]*+=[ \t]*+")
# Labels this module writes. They are not secrets and do not make a value look like one.
_LABELS = re.compile(r"<(?:secret|email|ip|mac|account-id|user|computer|profile|organisation)>")
_PATH_VALUE = re.compile(r"[\\/](?:(?:Users|home)[\\/]|<(?:user|computer)>)", re.IGNORECASE)
_ORDINARY_AFTER_IS = {
    "required", "missing", "invalid", "expired", "not", "empty", "wrong", "incorrect",
    "none", "null", "too", "a", "an", "the",
}


def _sensitive(word: str) -> str | None:
    """'line' if the whole rest of the line is private, 'value' if one value is."""
    plain = re.sub(r"[-_ ]", "", word.lower())
    if plain.endswith(("error", "exception", "warning")) or "tokeniz" in plain:
        return None
    if any(part in plain for part in ("password", "passwd", "passphrase", "pwd", "authorization", "cookie")):
        return "line"
    if any(part in plain for part in ("token", "secret", "apikey", "accesskey", "privatekey", "credential")):
        return "value"
    return "value" if "auth" in re.split(r"[-_]", word.lower()) else None


def _secret_value(text: str, start: int, reach: str, joined_by: str) -> tuple[int, str] | None:
    """Where the value after a label ends, and what to put there."""
    quoted = _QUOTED.match(text, start)
    if quoted:
        found = quoted.group()
        quote = found[0]
        closed = len(found) > 1 and found.endswith(quote)
        inner = found[1:-1] if closed else found[1:]
        if not inner or inner.startswith("<secret>"):
            return None
        return quoted.end(), f"{quote}<secret>{quote if closed else ''}"
    if joined_by == "space":  # "token abc123": only something that looks like a key
        value = _ONE_VALUE.match(text, start)
        if "<secret>" in value.group():  # already dealt with
            return None
        if _PATH_VALUE.search(value.group()):  # a folder, which the path rules clean
            return None
        found = _LABELS.sub("", value.group())
        looks_random = len(found) >= 6 and re.search(r"\d", found) and re.search(r"[A-Za-z]", found)
        return (value.end(), "<secret>") if looks_random else None
    value = (_REST_OF_LINE if reach == "line" else _ONE_VALUE).match(text, start)
    found = value.group().rstrip()
    if not found or found.startswith("<secret>") or _LABELS.fullmatch(found):
        return None
    if joined_by == "said" and found.split()[0].strip(".,;:").lower() in _ORDINARY_AFTER_IS:
        return None
    return start + len(found), "<secret>"


def _remove_labelled_secrets(text: str) -> str:
    pieces: list[str] = []
    done = 0
    for label in _LABEL.finditer(text):
        if label.start() < done:
            continue
        reach = _sensitive(label["word"])
        if reach is None:
            continue
        start = label.end()
        joined_by = label.lastgroup
        type_name = _TYPE_NAME.match(text, start) if joined_by == "sign" else None
        if type_name:  # "token: str" is code; judge the default value of "password: str = ..." instead
            default = _DEFAULT_SIGN.match(text, type_name.end())
            if not default or _TYPE_NAME.match(text, default.end()):
                continue
            start = default.end()
        found = _secret_value(text, start, reach, joined_by)
        if found:
            end, replacement = found
            pieces += [text[done:start], replacement]
            done = end
    return "".join(pieces) + text[done:]


# ---------------------------------------------------------------- places and machines

# A path separator, plain or as written in a web address.
_SEP = r"(?:[\\/]|%5[Cc]|%2[Ff])"
# A folder name followed by a separator. Windows forbids these characters in names,
# and allows 255 at most; the limit also keeps repeated "OneDrive - " text fast.
_FOLDER = r"(?:(?!%5[Cc]|%2[Ff])[^\\/:*?\"<>|\r\n]){1,255}+"
# A folder name ending the path: stop at punctuation or where a sentence carries on.
_LAST_FOLDER = (
    r"(?:(?!%5[Cc]|%2[Ff]| (?:- |(?:could|was|is|not|cannot|does|did|failed|and|or|has|for)\b))"
    r"(?:[^\\/:*?\"'<>|\r\n,;()\[\]]|'(?=\w))){1,255}+"
)
_NAME = rf"(?:{_FOLDER}(?={_SEP})|{_LAST_FOLDER})"
_USER_FOLDER = re.compile(
    rf"(?P<root>(?:{_SEP}(?:Users|Documents(?: |%20)and(?: |%20)Settings)|(?<![\w.])/home){_SEP}++)"
    rf"(?P<name>{_NAME})",
    re.IGNORECASE,
)
_SHARED_FOLDERS = {"public", "default", "all users", "default user"}
# "OneDrive - Company Name" reveals an employer or school.
_ONEDRIVE = re.compile(
    rf"(?<![A-Za-z])(OneDrive)(?:(?: |%20)-(?: |%20){_NAME})++", re.IGNORECASE
)
# \\?\UNC\SERVER\share, then \\SERVER, \\\\SERVER and //SERVER
_LONG_NETWORK_PATH = re.compile(r"([\\/]{1,4}\?[\\/]{1,2}UNC[\\/]{1,2})[\w.$-]++", re.IGNORECASE)
_NETWORK_PATH = re.compile(r"(?<![\\/\w.:>~$)\]-])(\\{4}|\\{2}|//)[\w$-][\w.$-]*+")

# Addresses run together (a@b%@c) are taken as one, so no fragment is left over.
_AT_DOMAIN = r"(?:@|%40)[\w-]++(?:\.[\w-]++)*+"
_EMAIL = re.compile(
    rf"(?<![\w.+%-])[\w.+%-]+?{_AT_DOMAIN}(?:[.+%-][\w.+%-]*?{_AT_DOMAIN})*+"
)
_ACCOUNT_ID = re.compile(r"\bS-1-(?:5-21|12-1)(?:-\d++){3,5}")
_MAC = re.compile(r"(?<![\w:-])[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}(?![\w:-])")
_IPV4 = re.compile(
    r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\d|\.\d)"
)
_IPV6 = re.compile(r"(?<![\w:.%])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?![\w:])")


def _ipv6(match: re.Match) -> str:
    found = match.group()
    if sum(c != ":" for c in found) < 2:
        return found
    try:
        ipaddress.IPv6Address(found)
    except ValueError:
        return found  # a time such as 01:26:55, for example
    return "<ip>"


# ---------------------------------------------------------------- names

# Parts of a log or traceback that a name must never rewrite.
_STRUCTURE = tuple(
    re.compile(pattern, re.MULTILINE)
    for pattern in (
        r"^\d{4}-\d\d-\d\d(?:[ T]\d\d:\d\d:\d\d(?:[,.]\d++)?(?: (?:DEBUG|INFO|WARNING|ERROR|CRITICAL))?)?",
        # The app's own names, even on a PC or account that shares a word with them.
        # "Abmos RTA Coach" is the previous name, still found in copied logs.
        r"DRAFTIQᴱ⁷",
        r"(?<![\w-])DraftIqE7(?![\w-])",
        r"Abmos RTA Coach",
        r"Traceback \(most recent call last\):",
        r"^[ \t]*+File (?=\")",
        r", line \d++(?:, in [<\w>]++)?",
        r"(?<![\w-])[\w-]++\.py\b",
        r"(?<![\w.])(?:draftiqe7|abmos_rta_coach)(?:\.\w++)*+",
        r"(?<!\w)__\w++",
        r"(?<!\w)\w++(?:(?<=Error)|(?<=Exception)|(?<=Warning))",
        r"(?<![\d.])\d++\.\d++\.\d++(?![\d.])",
    )
)


def _protected_spans(text: str) -> tuple[list[int], list[int]]:
    spans = sorted(m.span() for pattern in _STRUCTURE for m in pattern.finditer(text))
    starts: list[int] = []
    ends: list[int] = []
    for start, end in spans:
        starts.append(start)
        ends.append(max(end, ends[-1] if ends else 0))
    return starts, ends


def _name_pattern(name: str) -> str:
    return re.escape(name).replace(r"\ ", r"(?: |%20)").replace("'", r"\\{0,2}'")


def _remove_names(text: str, labelled: Iterable[tuple[str, str]]) -> str:
    wanted: dict[str, str] = {}
    for name, label in labelled:
        name = name.strip()
        if len(name) < 2 and name.isascii():  # one Latin letter identifies nobody
            continue
        for form in ("NFC", "NFD"):  # an accent can be stored two ways
            wanted.setdefault(unicodedata.normalize(form, name), label)
    if not wanted:
        return text
    # All kinds together, longest first, so "Ann Lee" goes before "Ann".
    ordered = sorted(wanted, key=len, reverse=True)
    groups = "|".join(f"(?P<n{i}>{_name_pattern(name)})" for i, name in enumerate(ordered))
    # Whole words ("_" separates words), and never inside our own <labels>.
    pattern = re.compile(rf"(?<![^\W_])(?<!<)(?:{groups})(?![^\W_])(?!>)", re.IGNORECASE)
    starts, ends = _protected_spans(text)

    def replace(match: re.Match) -> str:
        before = bisect_right(starts, match.start()) - 1
        if before >= 0 and match.end() <= ends[before]:
            return match.group()
        return wanted[ordered[int(match.lastgroup[1:])]]

    return pattern.sub(replace, text)


# ---------------------------------------------------------------- public

def local_identifiers(env: Mapping[str, str] | None = None) -> tuple[list[str], list[str]]:
    """This PC's user names and computer names, to pass to `redact`."""
    env = os.environ if env is None else env
    users = [env[key] for key in ("USERNAME", "USER") if env.get(key)]
    profile_folder = re.split(r"[\\/]", env.get("USERPROFILE", "").rstrip("\\/"))[-1]
    if profile_folder and profile_folder not in users:
        users.append(profile_folder)
    computers = [env.get(key) for key in ("COMPUTERNAME", "USERDOMAIN")] + [platform.node()]
    return users, list(dict.fromkeys(name for name in computers if name))


def redact(
    text: str,
    *,
    user_names: Iterable[str] = (),
    computer_names: Iterable[str] = (),
    profile_names: Iterable[str] = (),
) -> str:
    """Return `text` with private details replaced by labels such as <user>."""
    text = _PRIVATE_KEY.sub("<secret>", text)
    for pattern in _KNOWN_KEYS:
        text = pattern.sub("<secret>", text)
    text = _URL_LOGIN.sub("<secret>", text)
    text = _BEARER.sub(r"\1 <secret>", text)
    text = _remove_labelled_secrets(text)
    text = _EMAIL.sub("<email>", text)
    text = _ACCOUNT_ID.sub("<account-id>", text)
    text = _MAC.sub("<mac>", text)
    text = _IPV4.sub("<ip>", text)

    # Labelled, not deleted: shortening the text would change how it reads next time.
    text = _ONEDRIVE.sub(r"\1 - <organisation>", text)

    # A name seen in a user folder is also removed wherever else it appears.
    found = [
        m["name"] for m in _USER_FOLDER.finditer(text)
        if m["name"].lower() not in _SHARED_FOLDERS
    ]
    text = _USER_FOLDER.sub(r"\g<root><user>", text)
    text = _LONG_NETWORK_PATH.sub(r"\1<computer>", text)
    text = _NETWORK_PATH.sub(r"\1<computer>", text)
    text = _remove_names(
        text,
        [(name, "<user>") for name in [*user_names, *found]]
        + [(name, "<computer>") for name in computer_names]
        + [(name, "<profile>") for name in profile_names],
    )
    # Last, because a name removed above can be what stood against an address.
    return _IPV6.sub(_ipv6, text)
