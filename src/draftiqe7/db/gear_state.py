"""Who set the readiness of a hero: the app, or the player's own hand.

Kept for each profile in one setting, so that the tables need no new format. A hero the
app cannot tell about counts as the player's own. Nothing here commits: the caller does,
together with what it changes in the roster.
"""

import json
import sqlite3

KEY = "gear:{}"  # backups carry it with the profile; see backup/checking.py


def raw(db: sqlite3.Connection, profile_id: int) -> str | None:
    row = db.execute("SELECT value FROM app_settings WHERE key = ?",
                     (KEY.format(profile_id),)).fetchone()
    return None if row is None else row[0]


def read(db: sqlite3.Connection, profile_id: int) -> dict:
    stored = raw(db, profile_id)
    try:
        state = json.loads(stored) if stored else {}
        if not isinstance(state, dict):
            return {}
        kinds = {"app": dict, "hand": list, "repair": dict, "summary": dict}
        return {name: value for name, value in state.items()
                if isinstance(value, kinds.get(name, object))}
    except (ValueError, RecursionError):
        return {}  # then everything counts as the player's own


def write(db: sqlite3.Connection, profile_id: int, state: dict) -> None:
    db.execute("INSERT INTO app_settings (key, value) VALUES (?, ?) "
               "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
               (KEY.format(profile_id), json.dumps(state)))


def without_previous(stored: str | None) -> str | None:
    """A note to keep inside another one: without its own, so that it cannot grow."""
    try:
        state = json.loads(stored or "null")
    except (ValueError, RecursionError):
        return None
    if not isinstance(state, dict):
        return None
    return json.dumps({name: value for name, value in state.items()
                       if name not in ("previous", "written_hand")})


def go_back(db: sqlite3.Connection, profile_id: int, restored: list[str]) -> None:
    """The note as it was before the last import. What was set by hand since stays so."""
    state = read(db, profile_id)
    since = set(state.get("hand", ())) - set(state.get("written_hand", ())) - set(restored)
    previous = state.get("previous")
    if "previous" not in state:  # further back than one step: the older records speak
        earlier = {name: value for name, value in state.items()
                   if name not in ("repair", "summary")}
        earlier["app"] = {hero_id: value for hero_id, value in state.get("app", {}).items()
                          if hero_id not in restored}
        previous = json.dumps(earlier)
    if since:
        earlier = json.loads(previous or "{}")
        earlier["hand"] = sorted(since | set(earlier.get("hand", ())))
        previous = json.dumps(earlier)
    if previous is None:
        db.execute("DELETE FROM app_settings WHERE key = ?", (KEY.format(profile_id),))
    else:
        db.execute("INSERT INTO app_settings (key, value) VALUES (?, ?) "
                   "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                   (KEY.format(profile_id), previous))


def mark_by_hand(db: sqlite3.Connection, profile_id: int, hero_id: str) -> None:
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'app_settings'").fetchone():
        return  # format 1, which only the upgrade ever opens: nothing to note yet
    state = read(db, profile_id)
    hand = set(state.get("hand", ()))
    app = state.get("app", {})
    if hero_id in hand and hero_id not in app:
        return
    app.pop(hero_id, None)
    write(db, profile_id, state | {"app": app, "hand": sorted(hand | {hero_id})})


def set_by_app(db: sqlite3.Connection, profile_id: int) -> dict[str, str]:
    """Heroes whose readiness an import or a repair gave them, with what it gave.

    A database of 0.9 has no note of its own. There the record each import keeps for its
    undo tells the same: what it changed the readiness to. The newest record counts.
    """
    state = read(db, profile_id)
    found: dict[str, str] = {}
    for hero_id, before, after in db.execute(
            "SELECT c.hero_id, c.before_readiness, c.after_readiness FROM import_changes c "
            "JOIN imports i ON i.id = c.import_id WHERE i.profile_id = ? ORDER BY i.id",
            (profile_id,)):
        if before != after:
            found[hero_id] = after
    found |= state.get("app", {})
    for hero_id in state.get("hand", ()):
        found.pop(hero_id, None)
    return found


def by_hand(db: sqlite3.Connection, profile_id: int,
            roster: dict[str, str]) -> set[str]:
    """Owned heroes whose present readiness the app did not give them."""
    app = set_by_app(db, profile_id)
    return {hero_id for hero_id, readiness in roster.items() if app.get(hero_id) != readiness}
