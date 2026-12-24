"""The player's own backup of everything they have entered, and putting it back.

A backup is one file that holds the database (profiles, rosters, drafts, notes, settings,
imported gear) and the owner's knowledge reviews. Never the access key, hero data,
pictures, statistics or logs.
"""

from draftiqe7.backup.contents import Contents, ProfileSummary, present_contents
from draftiqe7.backup.files import SUFFIX, Backup, create_backup, read_backup
from draftiqe7.backup.problems import BackupFileError
from draftiqe7.backup.restoring import (
    Mode,
    Restored,
    copy_before_update,
    finish_interrupted_restore,
    restore,
    safety_folder,
)

__all__ = [
    "SUFFIX", "Backup", "BackupFileError", "Contents", "Mode", "ProfileSummary", "Restored",
    "copy_before_update", "create_backup", "finish_interrupted_restore", "present_contents",
    "read_backup", "restore", "safety_folder",
]
