"""The two-week trial of the automatic updates, counted by the table in the release plan.

Pure rules: the time, the version of the updating code and the results are handed in. What
counts and why is explained in docs/updates.md.
"""

from dataclasses import asdict, dataclass, field, fields, replace
from datetime import date, datetime, timedelta

DAYS = 14
# A PC whose clock is further off than this cannot say which day it is. No wrong time zone
# or late correction shifts a day by more than a few hours.
CLOCK = timedelta(hours=3)

OFF, RUNNING, PASSED = "off", "running", "passed"


@dataclass(frozen=True)
class Trial:
    status: str = OFF
    begun: str = ""  # when the owner started it
    since: str = ""  # when counting began, later than begun after a return to day 0
    code: str = ""  # which updating code is on trial
    days: tuple[str, ...] = ()  # that count, in order
    waiting: tuple[str, ...] = ()  # days with a source down, until the app has recovered
    seen: str = ""  # the latest time confirmed by a server
    closed: str = ""  # a day that can no longer count, because it began again on it
    change: str = ""  # the real change of game data that arrived
    broken: str = ""  # when the broken update was refused
    back: str = ""  # when going back to an earlier version worked
    passed: str = ""
    returns: tuple[tuple[str, str], ...] = field(default=())  # every return to day 0: when, why
    note: str = ""  # why the last check did not count, if it did not

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(raw: dict) -> "Trial":
        """Raises ValueError for anything that this module did not write."""
        if not raw:
            return Trial()
        names = {item.name for item in fields(Trial)}
        lists = {"days", "waiting", "returns"}
        if raw.keys() != names or raw["status"] not in (OFF, RUNNING, PASSED):
            raise ValueError("not a trial")
        if not all(isinstance(raw[name], list if name in lists else str) for name in names):
            raise ValueError("not a trial")
        days, waiting = (tuple(date.fromisoformat(day).isoformat() for day in raw[name])
                         for name in ("days", "waiting"))
        returns = tuple((str(when), str(why)) for when, why in raw["returns"])
        for name in ("begun", "since", "seen"):
            if raw[name] and datetime.fromisoformat(raw[name]).tzinfo is None:
                raise ValueError("a time without its zone")
        if list(days) != sorted(set(days)) or list(waiting) != sorted(set(waiting)):
            raise ValueError("a day counted twice")
        if raw["status"] != OFF and not raw["since"]:
            raise ValueError("no beginning")
        return Trial(**(raw | {"days": days, "waiting": waiting, "returns": returns}))

    # What happens to it

    def begin(self, now: datetime, code: str) -> "Trial":
        """The day of the start counts if the app checks by itself after this moment."""
        when = _text(now)
        return Trial(RUNNING, begun=when, since=when, code=code, returns=self.returns)

    def again(self, now: datetime, why: str) -> "Trial":
        """Back to day 0. Counting goes on with the next day."""
        if self.status != RUNNING:
            return self
        when = _text(now)
        return Trial(
            RUNNING, begun=self.begun, since=when, code=self.code, seen=self.seen,
            closed=max(self.closed, now.date().isoformat()),
            returns=(*self.returns, (when, why))[-50:])

    def with_code(self, now: datetime, code: str) -> "Trial":
        """Another updating code has to prove itself anew, even after a passed trial."""
        if self.status == OFF or code == self.code:
            return self
        again = replace(self, status=RUNNING).again(now, "The updating code has changed")
        return replace(again, code=code)

    def checked(self, now: datetime, *, whole: bool, ahead: timedelta | None) -> "Trial":
        """The app checked by itself and could use its sources.

        whole is False if one of them was down: the day then waits until all answer again.
        ahead is how far the servers' clock is ahead of this one.
        """
        if self.status != RUNNING:
            return self
        if ahead is None:
            return replace(self, note="No server confirmed the date, so this day does not "
                                      "count yet.")
        if abs(ahead) > CLOCK:
            return replace(self, note="The clock of this PC is wrong, so this day does not "
                                      "count. Correct it in the Windows settings.")
        if self.seen and now < datetime.fromisoformat(self.seen) - CLOCK:
            return replace(self, note="The clock of this PC was set back, so this day does "
                                      "not count.")
        later = not self.seen or now > datetime.fromisoformat(self.seen)
        trial = replace(self, seen=_text(now) if later else self.seen, note="")
        today = now.date().isoformat()
        if not whole:
            return trial._wait(today)
        # Days on which a source was down count now: the app has recovered by itself.
        for day in (*trial.waiting, today):
            if trial._open(day) and day <= today:
                trial = replace(trial, days=(*trial.days, day))
        return replace(trial, waiting=())._finish(now)

    def unreachable(self, now: datetime) -> "Trial":
        """The app checked by itself, but nothing could be read. It said so."""
        return self._wait(now.date().isoformat()) if self.status == RUNNING else self

    def arrived(self, now: datetime, change: str) -> "Trial":
        return self._mark(now, change=self.change or change)

    def refused_broken(self, now: datetime) -> "Trial":
        return self._mark(now, broken=self.broken or _text(now))

    def went_back(self, now: datetime) -> "Trial":
        return self._mark(now, back=self.back or _text(now))

    def _mark(self, now: datetime, **what: str) -> "Trial":
        return replace(self, **what)._finish(now) if self.status == RUNNING else self

    def _open(self, day: str) -> bool:
        """Whether this day may still be added: never twice, never backwards."""
        last = self.days[-1] if self.days else ""
        return day > last and day > self.closed and day >= self.since[:10]

    def _wait(self, day: str) -> "Trial":
        if not self._open(day) or (self.waiting and day <= self.waiting[-1]):
            return self
        return replace(self, waiting=(*self.waiting, day),
                       note="A source could not be reached. This day counts as soon as the app "
                            "has recovered by itself.")

    def _finish(self, now: datetime) -> "Trial":
        if len(self.days) >= DAYS and self.change and self.broken and self.back:
            return replace(self, status=PASSED, passed=_text(now))
        return self

    # What it says

    def parts(self) -> list[tuple[bool, str]]:
        """Everything it takes, and whether it is done."""
        return [
            (len(self.days) >= DAYS,
             f"{min(len(self.days), DAYS)} of {DAYS} days on which the app checked by itself"),
            (bool(self.change), self.change or "A real change of game data, such as a new hero "
                                               "or a balance patch, has arrived by itself"),
            (bool(self.broken), "A broken update was refused"),
            (bool(self.back), "Going back to an earlier version worked"),
        ]

    def left_to_do(self) -> list[str]:
        """What the owner still has to do. The rest happens by itself."""
        if self.status != RUNNING:
            return []
        left = []
        if len(self.days) < DAYS:
            left.append("Open the app on a normal day and leave it open until it has checked. "
                        "Days without the app do not matter")
        if not self.broken:
            left.append("Press Try a broken update once")
        if not self.back:
            left.append("Once an earlier version exists, press Go back to the previous version, "
                        "then Use the newest again")
        return left


def _text(now: datetime) -> str:
    return now.isoformat(timespec="seconds")

