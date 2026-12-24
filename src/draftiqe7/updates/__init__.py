"""The app keeps its own game data current. See docs/updates.md.

Nothing here opens the user's database. The slow part of an update runs in the
background and only lays a checked release ready; using it is a matter of renaming files.
"""
