"""What the app had suggested in the last drafts, kept for a report made later.

One small file for each draft in the data folder, beside the database and not in it. The draft
in the database carries the name of its file (`TOKEN` in its record), so the two stay together
over a restart, a correction or a backup; no backup takes the files along.

A live draft must never wait for this. On the screen's thread a list is only put into a
dictionary. Turning it into text, packing and writing happen in one background thread, and
whatever goes wrong there is logged and costs nothing but this record.
"""

import gzip
import json
import logging
import queue
import re
import secrets
import threading
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from pathlib import Path

from draftiqe7.coach.model import Advice, Situation
from draftiqe7.draft.state import Action, Kind, Side
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import write_safely
from draftiqe7.report.story import Key, Look, Name, key

FOLDER = "shown"
TOKEN = "shown"  # in the record of a draft
MOST_DRAFTS = 20
MOST_LOOKS = 80  # of one draft, which has about 16 steps; corrections make more
MOST_BYTES = 8 * 1024 * 1024  # unpacked; a usual draft has about 0.1 MB
FORMAT = 1
_TOKEN = re.compile(r"[0-9a-f]{16}")
_IN_RECORD = re.compile(rf'"{TOKEN}": ?"([0-9a-f]{{16}})"')
_SUFFIX = ".json.gz"

log = logging.getLogger(LOGGER_NAME)


def new_token() -> str:
    return secrets.token_hex(8)


def token_in(record: str) -> str | None:
    """The name of its file that a stored draft carries, also if the draft is damaged."""
    found = _IN_RECORD.search(record)
    return found.group(1) if found else None


def _packed(texts: Mapping[Key, str]) -> bytes:
    states = [{"first": first.value, "round": number,
               "actions": [[a.kind.value, a.side.value, a.hero] for a in actions], "text": text}
              for (first, number, actions), text in texts.items()]
    return gzip.compress(json.dumps({"format": FORMAT, "states": states}).encode("ascii"), 6)


def _unpacked(path: Path) -> dict[Key, str]:
    """Empty if there is none or it cannot be read: then the lists are worked out again."""
    try:
        with gzip.open(path) as file:
            content = file.read(MOST_BYTES + 1)
        if len(content) > MOST_BYTES:
            raise ValueError("too large")
        raw, found = json.loads(content), {}
        if raw["format"] != FORMAT:
            raise ValueError("another format")
        for state in raw["states"]:
            actions = tuple(Action(Kind(kind), Side(side), str(hero))
                            for kind, side, hero in state["actions"])
            found[Side(state["first"]), int(state["round"]), actions] = str(state["text"])
        return found
    except FileNotFoundError:
        return {}
    except (OSError, EOFError, ValueError, KeyError, TypeError, RecursionError) as error:
        log.info("What was suggested in a draft could not be read (%s)", type(error).__name__)
        return {}
    except Exception as error:  # zlib has an error of its own
        log.info("What was suggested in a draft is damaged (%s)", type(error).__name__)
        return {}


class Shown:
    """One per window. Without a folder everything stays in memory."""

    def __init__(self, directory: Path | None) -> None:
        self._folder = directory / FOLDER if directory is not None else None
        self._token: str | None = None  # whose lists these are; None for a practice draft
        self._looks: dict[Key, Look] = {}
        self._now: Key | None = None
        self._new: dict[Key, Look] = {}  # not handed to the background yet
        self._jobs: queue.SimpleQueue[Callable[[], None] | None] = queue.SimpleQueue()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------- on the screen's thread

    def first(self, token: str | None, situation: Situation, advice: Advice,
              name: Name) -> None:
        """The list that stands there at once."""
        self._now = None
        if token != self._token:
            self.keep()
            self._token, self._looks, self._new = token, {}, {}
        if situation.target is not None:  # a correction, or a place chosen by hand
            return
        self._now = key(situation.draft)
        self._put(Look(advice, name))

    def thought(self, advice: Advice) -> None:
        """The list that took its place."""
        if self._now is not None:
            self._put(replace(self._looks[self._now], thought=advice))

    def _put(self, look: Look) -> None:
        self._looks.pop(self._now, None)
        self._looks[self._now] = self._new[self._now] = look
        while len(self._looks) > MOST_LOOKS:
            del self._looks[next(iter(self._looks))]

    def keep(self) -> None:
        """Hand over what is new. The first look at an empty draft waits for its first step."""
        new, token = self._new, self._token
        if token is None or self._folder is None:
            self._new = {}
        elif any(actions for _, _, actions in new):
            self._new = {}
            self._do(lambda: self._write(token, new))

    def sweep(self, tokens: Iterable[str]) -> None:
        """Remove the files of drafts that are no longer there. `tokens`: of those that are."""
        if self._folder is not None:
            self.keep()  # or a list still waiting would bring a removed file back
            wanted = frozenset(tokens)
            self._do(lambda: self._remove(wanted))

    def of(self, token: str | None) -> Callable[[], dict[Key, str]]:
        """What was suggested in this draft, for a report. The answer reads the disk and makes
        texts, so it is asked for in a background thread."""
        self.keep()
        looks = dict(self._looks) if token == self._token else {}

        def read() -> dict[Key, str]:
            self.wait()
            kept = (_unpacked(self._path(token))
                    if token and self._folder is not None else {})
            return kept | {state: look.text for state, look in looks.items()}

        return read

    def close(self) -> None:
        """At the end of the program: what is waiting is still written, if that is quick."""
        self.keep()
        if self._thread is not None:
            self._jobs.put(None)
            self._thread.join(2)
            self._thread = None

    # ------------------------------------------------------- in the background

    def _do(self, job: Callable[[], None]) -> None:
        self._jobs.put(job)
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._work, name="shown", daemon=True)
            self._thread.start()

    def _work(self) -> None:
        while (job := self._jobs.get()) is not None:
            try:
                job()
            except Exception as error:
                log.warning("What was suggested in a draft was not kept (%s)",
                            type(error).__name__)

    def wait(self, seconds: float = 5) -> None:
        """Until everything handed over so far is done."""
        if self._thread is not None and self._thread.is_alive():
            done = threading.Event()
            self._jobs.put(done.set)
            done.wait(seconds)

    def _path(self, token: str) -> Path:
        if _TOKEN.fullmatch(token) is None:
            raise ValueError("Not the name of a draft")
        return self._folder / f"{token}{_SUFFIX}"

    def _files(self) -> list[Path]:
        return [path for path in self._folder.glob(f"*{_SUFFIX}") if path.is_file()]

    def _write(self, token: str, new: dict[Key, Look]) -> None:
        path = self._path(token)
        texts = _unpacked(path) | {state: look.text for state, look in new.items()}
        self._folder.mkdir(parents=True, exist_ok=True)
        write_safely(path, _packed(dict(list(texts.items())[-MOST_LOOKS:])))
        others = sorted((one for one in self._files() if one != path),
                        key=lambda one: one.stat().st_mtime, reverse=True)
        for one in others[MOST_DRAFTS - 1:]:
            one.unlink(missing_ok=True)

    def _remove(self, wanted: frozenset[str]) -> None:
        for path in self._files():
            if path.name.removesuffix(_SUFFIX) not in wanted:
                path.unlink(missing_ok=True)
