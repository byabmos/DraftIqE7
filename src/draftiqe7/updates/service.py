"""Runs the updates: schedule, background work, installing, log and trial.

Lives on the screen's own thread and starts one worker thread at a time. The worker never
touches a widget or the user's database: it hands its messages to a queue that a timer
empties here. So an answer that comes after cancelling or closing can do no harm.
"""

import logging
import queue
import sqlite3
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from draftiqe7.ingest import fetch as web
from draftiqe7.ingest.fetch import Answer, Stopped
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import CatalogError
from draftiqe7.updates import journal as kinds
from draftiqe7.updates.broken import Result, try_broken
from draftiqe7.updates.channel import FAULT, UNREACHABLE, Channel, Found, Task, UpdateError
from draftiqe7.updates.files import FOLDER, JsonFile
from draftiqe7.updates.fingerprint import differences, short
from draftiqe7.updates.heroes import HeroChannel
from draftiqe7.updates.journal import BY_APP, BY_HAND, Entry, Journal, shortened
from draftiqe7.updates.revision import REVISION
from draftiqe7.updates.schedule import Past, due_at, is_due
from draftiqe7.updates.trial import RUNNING, Trial

AUTOMATIC = "updates_automatic"  # the setting; on unless it says "0"
CHECK, BACK, PACK, RESUME, TIDY, TEST = "check", "back", "pack", "resume", "tidy", "test"
TEXTS = "texts"  # taking in the skill texts of the hero pages
START_AFTER = 4000  # milliseconds: opening the app comes first
LOOK = 60_000  # how often the schedule is looked at; short, so that a sleeping PC catches up
WAITING = 3000  # how often to see whether the draft has ended
CLOSE_WAIT = 1.0  # seconds; a worker that is still busy then ends with the program

log = logging.getLogger(LOGGER_NAME)


def local_now() -> datetime:
    return datetime.now().astimezone()


@dataclass(frozen=True)
class Status:
    """What is known about one channel, kept between starts."""

    tried: str = ""
    succeeded: str = ""
    installed: str = ""  # when the release in use came into use
    failures: int = 0
    problem: str = ""  # of the last check, in plain words
    note: str = ""  # something worth knowing that is no failure
    held: str = ""  # digest of the release the player went back from
    gone_back: bool = False  # the earlier version is the newer one now
    ready: dict = field(default_factory=dict)  # a release that waits: kind, by, version
    stamp: str = ""  # of the installed file, to notice a change from outside

    @staticmethod
    def read(raw: object) -> "Status":
        if not isinstance(raw, dict):
            raise ValueError("not a status")
        plain = Status()
        for name, value in raw.items():
            if type(value) is not type(getattr(plain, name, None)):
                raise ValueError(f"unexpected {name}")
        for name in ("tried", "succeeded", "installed"):
            if raw.get(name) and datetime.fromisoformat(raw[name]).tzinfo is None:
                raise ValueError("a time without its zone")
        if raw.get("ready") and not all(
                isinstance(raw["ready"].get(name), str) for name in ("kind", "by", "version")):
            raise ValueError("unexpected ready")
        return Status(**raw)


@dataclass(frozen=True)
class _Job:
    kind: str
    channel: Channel
    by: str
    pack: Path | None = None
    extra: bool = False  # a look during a day that has had its check


class Updates(QObject):
    changed = Signal()  # something that a screen shows
    said = Signal(str)  # worth a short confirmation
    progress = Signal(str, int, int)  # what is being done, how far, of how much (0: unknown)

    def __init__(
        self,
        directory: Path,
        channels: list[Channel],
        settings,  # get(key) and set(key, value), as AppSettings has them
        *,
        busy: Callable[[], bool] = lambda: False,
        fingerprint: Callable[[], dict[str, str]] = dict,
        use: Callable[[Channel], None] = lambda channel: None,
        now: Callable[[], datetime] = local_now,
        ask: Callable[..., Answer] = web.ask,
        packaged: bool | None = None,
        parent=None,
    ) -> None:
        """busy tells whether installing has to wait; use shows a new release everywhere."""
        super().__init__(parent)
        self._directory, self.channels, self._settings = directory, channels, settings
        self._busy, self._fingerprint, self._use = busy, fingerprint, use
        self._now, self._asking = now, ask
        self.packaged = packaged if packaged is not None else (
            bool(getattr(sys, "frozen", False)) and sys.platform == "win32")
        self.heroes = next((c for c in channels if isinstance(c, HeroChannel)), None)

        self._state_file = JsonFile(directory / FOLDER / "state.json", "The state of the updates")
        self._trial_file = JsonFile(directory / FOLDER / "trial.json", "The record of the trial")
        self.status: dict[str, Status] = {}
        try:
            self.status = {name: Status.read(raw)
                           for name, raw in self._state_file.load().get("channels", {}).items()}
        except (ValueError, TypeError, AttributeError):
            self._state_file.set_aside()
        try:
            self.trial = Trial.from_dict(self._trial_file.load())
        except (ValueError, TypeError):
            self._trial_file.set_aside()
            self.trial = Trial()
        self.journal = Journal(directory)

        self._jobs: list[_Job] = []
        self._job: _Job | None = None
        self._task: Task | None = None
        self._thread: threading.Thread | None = None
        self._mail: queue.SimpleQueue = queue.SimpleQueue()
        self._found: dict[str, Found] = {}  # by channel: what a waiting release changes
        self._test_before: dict[str, str] = {}
        self.test: Result | None = None  # of the broken update, in this session
        self._launched: set[str] = set()  # channels checked since the app was opened
        self._closed = False
        self._post = self._timer(100, self._empty)
        self._clock = self._timer(LOOK, self._look)
        self._waiting = self._timer(WAITING, self._install)

    def _timer(self, interval: int, action: Callable[[], None]) -> QTimer:
        timer = QTimer(self, interval=interval)
        timer.timeout.connect(action)
        return timer

    # For the screens

    @property
    def running(self) -> str | None:
        """What is being done, or None."""
        return self._job.kind if self._job and self._job.kind != TIDY else None

    @property
    def problems(self) -> list[str]:
        """Files of the updates themselves that were damaged or cannot be written."""
        return [text for text in (
            self._state_file.problem, self._trial_file.problem, self.journal.problem) if text]

    @property
    def automatic(self) -> bool:
        try:
            return self._settings.get(AUTOMATIC) != "0"
        except sqlite3.Error:
            return False  # rather too little than against the player's wish

    def set_automatic(self, on: bool) -> None:
        """May raise sqlite3.Error, as every setting."""
        self._settings.set(AUTOMATIC, "1" if on else "0")
        self.changed.emit()
        if on:
            self._look()

    def of(self, channel: Channel) -> Status:
        return self.status.get(channel.id, Status())

    def next_check(self, channel: Channel) -> datetime | None:
        """When the app checks by itself again. None: at the next opportunity."""
        return due_at(self._past(channel), daily=channel.daily,
                      again=getattr(channel, "again", False))

    def why_no_trial(self) -> str | None:
        if not self.packaged:
            return ("The trial runs in the built app on Windows. This copy runs from the source "
                    "folder.")
        if self.heroes is None or self.heroes.needs_consent():
            return "Hero data has to be there first."
        if not self.automatic:
            return "Automatic updates are switched off."
        return None

    # What the player can ask for

    def check(self) -> None:
        """Check for updates now, whatever the schedule says."""
        self._by_hand("An update was started by hand")
        for channel in self.channels:
            if channel.automatic:
                self._add(_Job(CHECK, channel, BY_HAND))

    def go_back(self) -> None:
        """To the earlier version, or, after that, to the newest again."""
        self._add(_Job(BACK, self.heroes, BY_HAND))

    def import_pack(self, pack: Path) -> None:
        self._by_hand("A data pack was imported by hand")
        self._add(_Job(PACK, self.heroes, BY_HAND, pack))

    @property
    def reads_texts(self) -> bool:
        """Whether hero pages are read now: only where updates may come, there are heroes, and
        the player has not gone back to an earlier version."""
        return self.automatic and self.heroes is not None and not (
            self.heroes.needs_consent() or self.of(self.heroes).gone_back)

    def take_texts(self) -> None:
        """Hero pages were read. Not while the player has gone back to an earlier version."""
        if self.heroes is not None and not self.of(self.heroes).gone_back:
            self._add(_Job(TEXTS, self.heroes, BY_APP))

    def try_broken(self) -> None:
        self._add(_Job(TEST, self.heroes, BY_HAND))

    def cancel(self) -> None:
        self._jobs.clear()
        if self._job is not None and self._job.kind != TIDY:
            self._task.stop()
            job, self._job, self._thread = self._job, None, None
            self._mail = queue.SimpleQueue()  # whatever the old worker still says is not read
            self._post.stop()
            if job.kind == CHECK:
                self._keep(job.channel, tried=self._time(), problem="", failures=0,
                           note="The last check was cancelled.")
            elif job.kind == RESUME:  # it will be found again
                self._keep(job.channel, ready={}, tried="")
            if job.kind != TEST:
                self._write(job, kinds.STOPPED, "Cancelled. Nothing was changed.")
            self.changed.emit()
            self._next()

    def begin_trial(self) -> None:
        if self.why_no_trial() is None:
            self._keep(self.heroes, stamp=self.heroes.stamp())
            self._set_trial(self.trial.begin(self._now(), REVISION))

    def report_wrong_value(self) -> None:
        """The owner found something wrong in the data: the trial begins again."""
        self._set_trial(self.trial.again(self._now(), "A wrong value was found"))

    # Schedule

    def start(self) -> None:
        """Once the window is open. Without this nothing ever happens by itself."""
        self._set_trial(self.trial.with_code(self._now(), REVISION))
        if self.heroes is not None:
            status, stamp = self.of(self.heroes), self.heroes.stamp()
            if stamp != status.stamp:
                if status.stamp:
                    self._by_hand("Hero data was imported from outside the app")
                self._keep(self.heroes, stamp=stamp)
        for channel in self.channels:
            if ready := self.of(channel).ready:  # laid ready before the app was closed
                if hasattr(channel, "resume"):
                    self._add(_Job(RESUME, channel, ready["by"]))
                else:
                    self._keep(channel, ready={}, tried="")
        self._clock.start()
        QTimer.singleShot(START_AFTER, self, self._look)

    def _look(self) -> None:
        """Start what is due."""
        if self._closed or not self.automatic:
            return
        for channel in self.channels:
            if not channel.automatic or channel.needs_consent():
                continue
            past, launch = self._past(channel), channel.id not in self._launched
            again = getattr(channel, "again", False)
            if is_due(past, self._now(), daily=channel.daily, launch=launch, again=again):
                extra = again and not is_due(
                    past, self._now(), daily=channel.daily, launch=launch)
                self._add(_Job(CHECK, channel, BY_APP, extra=extra))

    def _past(self, channel: Channel) -> Past:
        status = self.of(channel)
        tried = datetime.fromisoformat(status.tried).astimezone(
            self._now().tzinfo) if status.tried else None
        return Past(tried, status.failures)

    # Background work

    def _add(self, job: _Job) -> None:
        if self._closed or job.channel is None:
            return
        asked = [*self._jobs, *([self._job] if self._job else [])]
        if any((other.kind, other.channel) == (job.kind, job.channel) for other in asked):
            return
        self._jobs.append(job)
        self._next()

    def _next(self) -> None:
        if self._job is not None or not self._jobs or self._closed:
            return
        self._job = job = self._jobs.pop(0)
        if job.kind == CHECK:
            self._launched.add(job.channel.id)
        elif job.kind == TEST:
            self._test_before = self._read_fingerprint()
        self._mail = mail = queue.SimpleQueue()
        self._task = task = Task(
            lambda *what: mail.put(("say", what)), self._asking, self._now)
        task.extra = job.extra
        # Asked by hand, a release that was given up is taken, unless one button does that.
        status = self.of(job.channel)
        held = status.held if job.by == BY_APP or status.gone_back else ""
        self._thread = threading.Thread(
            target=self._work, args=(job, task, held or None, mail), name="updates", daemon=True)
        self._thread.start()
        self._post.start()
        self.changed.emit()

    def _work(self, job: _Job, task: Task, held: str | None, mail: queue.SimpleQueue) -> None:
        channel = job.channel
        try:
            if job.kind == CHECK:
                result = channel.find(task, held)
            elif job.kind == BACK:
                result = channel.find_earlier(task)
            elif job.kind == PACK:
                result = channel.find_in_pack(task, job.pack)
            elif job.kind == RESUME:
                result = channel.resume(task)
            elif job.kind == TIDY:
                result = channel.tidy(task)
            elif job.kind == TEXTS:
                result = channel.find_texts(task)
            else:
                result = try_broken(channel, self._directory, task)
            mail.put(("done", result))
        except Stopped:
            mail.put(("stopped", None))
        except UpdateError as error:
            mail.put(("failed", error))
        except OSError as error:
            log.error("An update failed", exc_info=True)
            mail.put(("failed", UpdateError(
                f"A file could not be read or written ({error.strerror or 'disk error'})")))
        except Exception:
            log.error("An update failed unexpectedly", exc_info=True)
            mail.put(("failed", UpdateError(
                "Something unexpected went wrong. The log has the details", FAULT)))

    def _empty(self) -> None:
        """Read what the worker has said."""
        progress = None
        while True:
            try:
                kind, what = self._mail.get_nowait()
            except queue.Empty:
                break
            if kind == "say":
                progress = what  # only the latest one is worth drawing
                continue
            job, self._job, self._thread = self._job, None, None
            self._post.stop()
            self._finished(job, kind, what)
            self.changed.emit()
            self._next()
            return
        if progress is not None and self.running:
            self.progress.emit(*progress)

    def _finished(self, job: _Job, how: str, result) -> None:
        if job.kind == TIDY or how == "stopped":
            return  # nothing depends on it; it is done again after the next update
        if job.kind == TEXTS and (how == "failed" or not result.ready):
            if how == "failed":  # the next check takes them in as well
                log.warning("The skill texts were not taken in: %s", result)
            return
        if job.kind == TEST:
            self._tested(job, result)
        elif how == "failed":
            self._failed(job, result)
        else:
            self._succeeded(job, result)
        if job.kind == CHECK:  # what reads the files of this channel looks at them now
            for channel in self.channels:
                if getattr(channel, "follows", None) == job.channel.id:
                    self._add(_Job(CHECK, channel, job.by))

    def _failed(self, job: _Job, error: UpdateError) -> None:
        reason = f"{str(error).rstrip('.')}. What you have stays in use."
        log.warning("Update of %s failed: %s", job.channel.id, reason)
        if job.kind == CHECK:
            self._keep(job.channel, tried=self._time(), problem=reason, note="",
                       failures=self.of(job.channel).failures + 1)
            if job.by == BY_APP and error.kind == UNREACHABLE and job.channel is self.heroes:
                self._set_trial(self.trial.unreachable(self._now()))
        else:
            self._keep(job.channel, problem=reason, note="", ready={})
        self._write(job, kinds.FAILED, reason)

    def _succeeded(self, job: _Job, found: Found) -> None:
        down = "; ".join(f"{name}: {reason}" for name, reason in found.problems.items())
        problem = f"Not every source could be read. {down}." if down else ""
        note = f"{found.note}." if found.note else ""
        if job.kind == CHECK:
            time = self._time()
            last = self.of(job.channel)
            self._keep(job.channel, tried=time, problem=problem, note=note,
                       succeeded=last.succeeded if down else time,
                       failures=last.failures + 1 if down else 0)
            if job.by == BY_APP and job.channel is self.heroes:
                self._set_trial(self.trial.checked(
                    self._now(), whole=not down, ahead=found.ahead))
        else:
            self._keep(job.channel, problem="", note=note)
        if found.ready:
            kind = self.of(job.channel).ready.get("kind", CHECK) if job.kind == RESUME else job.kind
            self._keep(job.channel, ready={"kind": kind, "by": job.by, "version": found.version})
            self._found[job.channel.id] = found
            self._install()
        else:
            self._write(job, kinds.UNCHANGED, " ".join(filter(None, (
                note or "Nothing new.", problem))), found.version)
            if job.by == BY_HAND:
                self.said.emit("Checked. Nothing new" if not found.note else "Nothing was changed")

    # Installing

    def waits(self, channel: Channel) -> bool:
        """Whether a checked release is ready but may not be used yet."""
        return bool(self.of(channel).ready)

    def _install(self) -> None:
        """Use what is ready, unless a draft or an open question is in the way."""
        channel = next((c for c in self.channels if c.id in self._found), None)
        if channel is None:
            self._waiting.stop()
            return
        if self._job is not None or self._busy():
            self._waiting.start()
            return
        try:
            before = self._fingerprint()
        except sqlite3.Error:
            log.warning("The user's data could not be read, so the update waits", exc_info=True)
            self._waiting.start()
            return
        self._waiting.stop()
        ready, found = self.of(channel).ready, self._found.pop(channel.id)
        job = _Job(ready["kind"], channel, ready["by"])
        try:
            channel.activate()
        except (CatalogError, UpdateError) as error:
            channel.drop()
            self._keep(channel, ready={})
            # Another program may hold the file for a moment, so a check is tried again soon.
            self._failed(replace(job, kind=CHECK) if job.kind == RESUME else job,
                         UpdateError(str(error)))
            self.changed.emit()
            return
        self._use(channel)
        after = self._read_fingerprint()
        self._installed(job, found, before, after)
        self._add(_Job(TIDY, channel, BY_APP))
        self.changed.emit()
        if self._found:
            self._waiting.start()

    def _installed(self, job: _Job, found: Found, before: dict, after: dict) -> None:
        changes, status = found.changes, self.of(job.channel)
        going_back = job.kind == BACK and not status.gone_back
        self._keep(
            job.channel, ready={}, installed=self._time(),
            gone_back=going_back,
            held=found.leaving if going_back else "" if job.kind == BACK else status.held,
            stamp=job.channel.stamp() if job.channel is self.heroes else "",
            note=f"You went back to this version on {self._now():%Y-%m-%d}. The newer one is "
                 "not used again unless you ask for it." if going_back else "")
        touched = differences(before, after)
        text = f"Changes: {changes.text}."
        if touched:
            log.critical("An update changed the user's data: %s", ", ".join(touched))
            text += f" WARNING: these were changed too: {', '.join(touched)}."
        details = (
            *shortened(tuple(f"New: {name}" for name in changes.new)),
            *shortened(tuple(f"Changed: {name}" for name in changes.changed)),
            *shortened(tuple(f"Missing now: {name}" for name in changes.lost)),
            *(f"Source: {name}: {reason}" for name, reason in found.problems.items()))
        self._write(job, kinds.WENT_BACK if job.kind == BACK else kinds.INSTALLED, text,
                    found.version, details, short(before), short(after))
        self._judge(job, found, touched)
        if job.kind == BACK:
            self.said.emit("The earlier version is in use" if going_back
                           else "The newest version is in use again")
        else:
            many = len(changes.new)
            self.said.emit("Skill texts updated" if job.kind == TEXTS else
                           "Game data updated" + (f": {many} new" if many else ""))

    def _judge(self, job: _Job, found: Found, touched: list[str]) -> None:
        """What an installed release means for the trial."""
        now, trial = self._now(), self.trial
        if touched:
            trial = trial.again(now, f"An update changed {', '.join(touched)}")
        elif job.kind == BACK:
            trial = trial.went_back(now)
        elif job.by == BY_APP and job.channel is self.heroes:
            if found.changes.lost:
                trial = trial.again(now, "An update lost something: "
                                         + ", ".join(shortened(found.changes.lost)[:3]))
            elif found.changes.game:
                trial = trial.arrived(
                    now, f"{found.changes.game[0]} arrived by itself on {now:%Y-%m-%d}")
        self._set_trial(trial)

    def _tested(self, job: _Job, result) -> None:
        if isinstance(result, UpdateError):
            self._keep(job.channel, note=f"{result}.")
            return
        self.test = result
        after = self._read_fingerprint()
        same = after == self._test_before and bool(after)
        count = sum(attempt.refused for attempt in result.attempts)
        text = (f"{count} of {len(result.attempts)} broken updates were refused. The data in use "
                + ("was not changed." if result.untouched else "WAS CHANGED."))
        if not same:
            text += " Your own data changed while the test ran, so please run it once more."
        self._write(job, kinds.TESTED, text, details=tuple(
            f"{attempt.what}: {attempt.reason}" for attempt in result.attempts),
            before=short(self._test_before), after=short(after))
        if result.good and same:
            self._set_trial(self.trial.refused_broken(self._now()))
        elif not result.good:
            self._set_trial(self.trial.again(self._now(), "A broken update was not refused"))

    # Remembering

    def _read_fingerprint(self) -> dict[str, str]:
        try:
            return self._fingerprint()
        except sqlite3.Error:
            log.error("The user's data could not be read for comparison", exc_info=True)
            return {}

    def _time(self) -> str:
        return self._now().isoformat(timespec="seconds")

    def _keep(self, channel: Channel, **what) -> None:
        self.status[channel.id] = replace(self.of(channel), **what)
        self._state_file.save({"channels": {
            name: status.__dict__ for name, status in self.status.items()}})

    def _set_trial(self, trial: Trial) -> None:
        if trial != self.trial:
            began_again = len(trial.returns) > len(self.trial.returns)
            self.trial = trial
            self._trial_file.save(trial.to_dict())
            if began_again:
                log.info("The trial is back at day 0: %s", trial.returns[-1][1])
            self.changed.emit()

    def _by_hand(self, why: str) -> None:
        if self.trial.status == RUNNING:
            self._set_trial(self.trial.again(self._now(), why))

    def _write(self, job: _Job, result: str, text: str, version: str = "",
               details: tuple[str, ...] = (), before: str = "", after: str = "") -> None:
        self.journal.add(Entry(self._time(), job.channel.id, result, job.by, version, text,
                               details, before, after))

    def close(self) -> None:
        """Quick, whatever is going on. What is in use is always complete."""
        self._closed = True
        for timer in (self._post, self._clock, self._waiting):
            timer.stop()
        if self._task is not None:
            self._task.stop()
        if self._thread is not None:
            self._thread.join(CLOSE_WAIT)


__all__ = ["AUTOMATIC", "Status", "Updates", "local_now"]
