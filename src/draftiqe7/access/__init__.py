"""Access keys, the checking half (milestone M13A).

The app can only check. Keys are made by the separate program in the `keymaker` folder,
which stays with the owner. Nothing under `src` may sign, or know that program;
tests/test_access_build.py fails if that changes.

Nothing here uses the network or looks at the PC's hardware.
"""
