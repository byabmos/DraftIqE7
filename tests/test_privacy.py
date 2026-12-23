import logging
import random
import time

import pytest

from abmos_rta_coach.logging_setup import LOGGER_NAME, setup_logging
from abmos_rta_coach.privacy import local_identifiers, redact


@pytest.mark.parametrize(
    "path",
    [
        r"C:\Users\Jane Doe\AppData\Local\AbmosRTACoach\user.db",
        r"C:\\Users\\Jane Doe\\AppData\\Local\\user.db",
        "c:/users/Jane Doe/Desktop/app.log",
        "file:///C:/Users/Jane%20Doe/app.log",
        r"D:\Users\JANEDO~1\Temp\x",
        r"C:\Users\Jane O'Doe\Temp\x",
        "/home/janedoe/.local/share/AbmosRTACoach",
        r"Cannot write to C:\Users\Jane Doe",
        r"Cannot write to C:\Users\Jane Doe: access denied",
        r"PermissionError: 'C:\\Users\\Jane Doe'",
    ],
)
def test_user_names_are_removed_from_paths(path):
    result = redact(path)
    assert "<user>" in result
    assert "jane" not in result.lower() and "doe" not in result.lower()


def test_onedrive_organisation_and_network_computer_are_removed():
    result = redact(r"C:\Users\Jane\OneDrive - Contoso School\Desktop and \\JANE-PC\share\a.txt")
    assert "Contoso" not in result and "JANE-PC" not in result
    assert r"\OneDrive - <organisation>\Desktop" in result and r"\\<computer>\share" in result


@pytest.mark.parametrize(
    "text",
    [
        "mail jane.doe+e7@example.co.uk now",
        "password=hunter2secret",
        "DB_PASSWORD: 'hunter2 secret'",
        '{"api_key": "hunter2secret"}',
        "?access_token=hunter2secret&x=1",
        "Authorization: Bearer hunter2secret",
        "https://jane:hunter2secret@example.com/path",
        "key ghp_hunter2secret000000000000",
        "eyJhbGci.hunter2secret.sig",
        "-----BEGIN PRIVATE KEY-----\nhunter2secret\n-----END PRIVATE KEY-----",
    ],
)
def test_emails_and_secrets_are_removed(text):
    result = redact(text)
    assert "hunter2" not in result and "jane" not in result
    assert redact(result) == result


def test_given_names_are_removed_as_whole_words_only():
    result = redact(
        "Profile Ann Lee (ann) on DESKTOP-1; annual banner",
        user_names=["ann"],
        computer_names=["DESKTOP-1"],
        profile_names=["Ann Lee", "a"],
    )
    assert result == "Profile <profile> (<user>) on <computer>; annual banner"


def test_names_that_look_like_labels_or_code_files_do_not_damage_the_report():
    names = ["user", "main", "profile"]
    text = r'File "C:\Users\bob\app\main.py", line 3 by main'
    once = redact(text, profile_names=names)
    assert once == r'File "C:\Users\<user>\app\main.py", line 3 by <profile>'
    assert redact(once, profile_names=names) == once


def test_a_real_crash_log_stays_readable_and_the_original_is_untouched(tmp_path):
    log_file = setup_logging(tmp_path)
    logger = logging.getLogger(LOGGER_NAME)
    try:
        try:
            raise ValueError(r"bad file C:\Users\Jane Doe\x.json for Abmos, token=hunter2secret")
        except ValueError:
            logger.exception("Could not start")
    finally:
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
    original = log_file.read_bytes()

    result = redact(original.decode("utf-8"), profile_names=["Abmos"])

    for private in ("Jane", "Abmos,", "hunter2"):
        assert private not in result
    for useful in ("Traceback", "ValueError", "test_privacy.py", ", line ", "Could not start"):
        assert useful in result
    assert log_file.read_bytes() == original


def test_ordinary_text_is_unchanged():
    text = "2026-12-23 10:00 INFO Starting version 0.1.0\nTokenError: unexpected EOF, line 12"
    assert redact(text, profile_names=["Player"]) == text


def test_this_computer_can_be_identified():
    users, computers = local_identifiers({"USERNAME": "jane", "COMPUTERNAME": "DESKTOP-1"})
    assert users == ["jane"] and "DESKTOP-1" in computers


# ---- regressions from the review of the first version


@pytest.mark.parametrize(
    "text",
    [
        "Authorization: Token abc123secretvalue",
        "Authorization: ApiKey abc123secretvalue",
        "Password is abc123secretvalue",
        "my password was: abc123secretvalue",
        "password: correct abc123secretvalue staple",
        "pwd = 'it''s abc123secretvalue'",
        r'{"password": "a\"abc123secretvalue"}',
        "password: str = 'abc123secretvalue'",
        "api key: abc123secretvalue",
        "apikey abc123secretvalue",
        "token abc123secretvalue",
        "X-Auth: abc123secretvalue",
        "Set-Cookie: a=1; b=abc123secretvalue",
        "AKIAABC123SECRETVALU",
        "AIzaabc123secretvalue0000000000000000000",
        "xoxb-1234-abc123secretvalue",
    ],
)
def test_missed_secrets_are_now_removed(text):
    result = redact(text)
    assert "abc123secret" not in result.lower() and "staple" not in result
    assert redact(result) == result


@pytest.mark.parametrize(
    "text",
    [
        "token: str = None",
        "def load(token: str | None) -> None:",
        "Password is required",
        "SecretKeyError: bad",
        "password_error: x",
        "Bearer of bad news",
        "basic validation failed",
        "tokenizer: ready",
        "started 01:26:55, Windows 10.0.19045.4046",
        r"C:\Program Files (x86)\\Abmos",
        "see https://example.com/help // note",
    ],
)
def test_ordinary_diagnostics_are_left_alone(text):
    assert redact(text) == text


@pytest.mark.parametrize(
    "path",
    [
        r"C:\Documents and Settings\Jane Doe\x",
        "file:///C:/Documents%20and%20Settings/Jane%20Doe/x",
        "%2FUsers%2FJane%20Doe%2Fx",
        "C%3A%5CUsers%5CJane%20Doe%5Cx",
        r"/mnt/c/Users/Jane Doe/x",
        r"C:\Users\Jane Doe could not be opened",
        r"C:\Users\Jane\a then D:\Backup\Jane\b",
    ],
)
def test_missed_user_paths_are_now_removed(path):
    result = redact(path)
    assert "<user>" in result and "Jane" not in result and "Doe" not in result
    assert redact(result) == result


def test_text_after_a_path_is_kept():
    assert redact(r"C:\Users\Jane Doe, retrying") == r"C:\Users\<user>, retrying"
    assert redact(r"C:\Users\Jane Doe could not be opened") == r"C:\Users\<user> could not be opened"


def test_a_custom_folder_is_cleaned_when_the_name_is_known():
    result = redact(r"D:\Jane Doe\Games and D:\Jane_backup.db", user_names=["Jane Doe", "Jane"])
    assert result == r"D:\<user>\Games and D:\<user>_backup.db"


@pytest.mark.parametrize(
    "path",
    [
        "//JANE-PC/share/a",
        r"\\?\UNC\JANE-PC\share\a",
        r"\\\\?\\UNC\\JANE-PC\\share",
        r"host=\\JANE-PC",
        r"'\\\\JANE-PC\\share'",
    ],
)
def test_missed_network_computers_are_now_removed(path):
    result = redact(path)
    assert "JANE" not in result and "<computer>" in result
    assert redact(result) == result


def test_local_addresses_and_account_ids_are_removed():
    result = redact(
        "jane@localhost 192.168.1.20 fe80::1c2d:3e4f 00:1A:2B:3C:4D:5E "
        "S-1-5-21-1111111111-222222222-333333333-1001"
    )
    assert result == "<email> <ip> <ip> <mac> <account-id>"


def test_names_cannot_damage_the_log_structure():
    text = (
        "2026-12-23 10:00:23 INFO abmos_rta_coach: Starting version 0.1.23\n"
        "Traceback (most recent call last):\n"
        '  File "C:\\app\\load.py", line 23, in load\n'
        "ValueError: File line INFO 23 load"
    )
    names = ["File", "line", "INFO", "23", "load", "Traceback", "ValueError", "abmos", "0"]
    result = redact(text, profile_names=names)
    assert result.splitlines()[:3] == text.splitlines()[:3]
    assert result.splitlines()[3] == "ValueError: " + " ".join(["<profile>"] * 5)


def test_accents_escaped_quotes_and_one_character_names():
    result = redact(
        "JOSÉ / Jose\u0301 / O\\'Brien / 李", profile_names=["José", "O'Brien", "李"]
    )
    assert result == "<profile> / <profile> / <profile> / <profile>"


def test_identifiers_include_the_profile_folder_and_domain():
    users, computers = local_identifiers(
        {"USERPROFILE": r"C:\Users\Jane Doe", "USERDOMAIN": "SCHOOL"}
    )
    assert users == ["Jane Doe"] and "SCHOOL" in computers


@pytest.mark.parametrize(
    "piece",
    ["a", "a.", "a-", "token", "eyJ-", "\\", "/", "%5C", ":", "1.", "password is ", "OneDrive - ",
     "/Users/", "\\Users\\a ", "sk-", "@", "File ", ", line 1", "S-1-5-21-1-", "api ", " "],
)
def test_long_input_does_not_stall(piece):
    text = (piece * 200_000)[:200_000]
    started = time.perf_counter()
    redact(text, profile_names=["Player"])
    assert time.perf_counter() - started < 5


# ---- filtering twice must change nothing more


@pytest.mark.parametrize(
    "text",
    [
        "J@s%@b",
        "jane%40school%40example.org",
        "20::bob",
        "bob::fe",
        r"\\PC::19",
        "apikey:str@N",
        "apikey 0%40::",
        "OneDrive - Contoso - UK",
        "passwdOneDrive - d:<",
        "OneDrive - %5C::",
        "://OneDrive - e)@",
        "token OneDrive - h>1",
        "token OneDrive - Bearer OneDrive%4",
        r"token \Users\ %2F",
        "OneDrive - n/home%5Cs",
        "token 5Authorization:/Users\\",
        r"token \Users\]%5C",
        r"token @\Users\]%5C",
        r"token \\Users\%2F",
    ],
)
def test_filtering_twice_changes_nothing_more(text):
    names = {"profile_names": ["bob"], "computer_names": ["PC"]}
    once = redact(text, **names)
    assert redact(once, **names) == once


def test_fixing_repeats_did_not_let_anything_through():
    assert redact("jane@a.org%@b.org") == "<email>"
    assert redact("20::bob fe80::1", profile_names=["bob"]) == "<ip><profile> <ip>"
    assert "abc123secret" not in redact("apikey:str@abc123secret")
    assert "abc123secret" not in redact(r"token \Users\abc123secret")
    assert redact("OneDrive - Contoso - UK\\x") == "OneDrive - <organisation>\\x"
    assert "abc123secret" not in redact("OneDrive - x password: abc123secret")


def test_many_mixed_inputs_are_stable():
    pieces = [
        "\\", "/", "Users", " ", "OneDrive - ", ":", "::", "=", "password", "token ", "apikey ",
        "is", "str", "a", "bob", "1", "fe80", ".", "@", "%40", "%5C", "<", ">", "-", "(", "]",
        "Bearer ", "://", "UNC", "?", "\n", "Authorization: ",
    ]
    chooser = random.Random(1)  # fixed, so a failure can be repeated
    for _ in range(5000):
        text = "".join(chooser.choice(pieces) for _ in range(chooser.randint(1, 14)))
        once = redact(text, profile_names=["bob"])
        assert redact(once, profile_names=["bob"]) == once, repr(text)


def test_the_app_name_survives_a_computer_with_the_same_name():
    result = redact("Abmos RTA Coach problem report on Abmos", computer_names=["Abmos"])
    assert result == "Abmos RTA Coach problem report on <computer>"
