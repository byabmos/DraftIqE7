import logging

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
    assert r"\OneDrive\Desktop" in result and r"\\<computer>\share" in result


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
