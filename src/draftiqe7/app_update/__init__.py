"""New versions of the app itself, taken from a folder the owner names (T24).

The app only reads in that folder and never uses the internet for this. In it lie an
installer and a small notice the owner has signed. Nothing in the folder is trusted: the
notice counts only with a right signature, and the installer only with the size and the
checksum that the notice states.

notice.py says what a notice holds, files.py reads, copies and starts, and service.py runs
it all beside the screen. The updates of the game data are another matter: see updates/.
"""
