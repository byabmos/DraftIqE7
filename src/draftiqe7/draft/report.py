"""A draft as text for a problem report. The player's notes and a friend's name are left out."""

import json
from collections.abc import Callable

from draftiqe7.draft.state import Draft, Kind, Side
from draftiqe7.draft.warfare import Match

_STEPS = {Kind.PRE_BAN: "pre-ban", Kind.PICK: "pick", Kind.FINAL_BAN: "final ban"}
_SIDES = {Side.MINE: "Me", Side.THEIRS: "Opponent"}


def describe(draft: Draft, name: Callable[[str], str]) -> str:
    """Readable steps, what the rules say about them, and a copy that can be replayed."""
    record = draft.to_dict()
    if draft.mock:
        record["mock"]["room"]["friend"] = ""
    lines = [
        f"Draft rules: {draft.rules.version}",
        f"First pick: {_SIDES[draft.first]}, league: {draft.league or 'not set'}",
        *(["Mock Battle" + (f", {draft.mock.room.name}, Round {draft.mock.number}"
                            if draft.mock else "")] if draft.match is Match.MOCK else []),
        *([f"Warfare Rule: {draft.warfare.name}. {draft.warfare.wording}".strip()]
          if draft.warfare else []),
        "",
        *(f"{number}. {_SIDES[a.side]}, {_STEPS[a.kind]}: {name(a.hero)} ({a.hero})"
          for number, a in enumerate(draft.actions, 1)),
        *(f"Step {place + 1}: {problem.message}" for place, problem in draft.problems()),
        "Finished." if draft.finished else "Not finished.",
        "",
        json.dumps(record),
    ]
    return "\n".join(lines) + "\n"
