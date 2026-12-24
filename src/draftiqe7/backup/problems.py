"""Why a backup could not be made, read or put back. The text is shown to the player."""


class BackupFileError(RuntimeError):
    """Refused or failed, with nothing changed."""
