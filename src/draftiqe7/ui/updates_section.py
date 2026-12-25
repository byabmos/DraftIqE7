"""The part of the settings about keeping the game data current."""

import html
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QLabel,
    QLayout,
    QMessageBox,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.branding import PRODUCT
from draftiqe7.ui.controls import Button, Notice, colour, rounded
from draftiqe7.ui.icons import icon
from draftiqe7.ui.motion import Blend
from draftiqe7.ui.saving import save
from draftiqe7.ui.theme import COLOURS, GAP
from draftiqe7.updates import journal, service
from draftiqe7.updates.channel import Channel
from draftiqe7.updates.heroes import FIRST_SIZE
from draftiqe7.updates.service import Updates
from draftiqe7.updates.trial import DAYS, OFF, PASSED, RUNNING

SHOWN = 60  # entries of the log
DOING = {
    service.CHECK: "Checking for updates", service.BACK: "Changing the version",
    service.PACK: "Reading the data pack", service.RESUME: "Checking the waiting update",
    service.TEST: "Trying broken updates", service.TEXTS: "Taking in the skill texts",
}


class Flow(QLayout):
    """Controls side by side, and in further rows where the width ends."""

    def __init__(self, gap: int = 8) -> None:
        super().__init__()
        self._items: list = []
        self.setSpacing(gap)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._arrange(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._arrange(rect, move=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        sizes = [item.minimumSize() for item in self._items if not item.isEmpty()]
        return QSize(max((size.width() for size in sizes), default=0),
                     max((size.height() for size in sizes), default=0))

    def _arrange(self, rect: QRect, move: bool) -> int:
        x, y, row = rect.x(), rect.y(), 0
        for item in self._items:
            if item.isEmpty():
                continue
            size = item.sizeHint()
            size.setWidth(min(size.width(), rect.width()))
            if x > rect.x() and x + size.width() > rect.right() + 1:
                x, y, row = rect.x(), y + row + self.spacing(), 0
            if move:
                item.setGeometry(QRect(x, y, size.width(), size.height()))
            x += size.width() + self.spacing()
            row = max(row, size.height())
        return y + row - rect.y()


class Progress(QWidget):
    """How far the work is, or, with an unknown length, only that it goes on."""

    def __init__(self) -> None:
        super().__init__()
        self.done = self.total = 0
        self._share = Blend(self)
        self.setFixedHeight(8)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def show_step(self, done: int, total: int) -> None:
        self.done, self.total = done, total
        self._share.to(done / total if total else 0.0)
        self.setAccessibleName(f"{done} of {total}" if total else "Working")
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, box.height() / 2)
        painter.fillPath(shape, colour("window"))
        painter.save()
        painter.setClipPath(shape)
        if self.total:
            painter.fillRect(QRectF(box.left(), box.top(), box.width() * self._share.value,
                                    box.height()), colour("accent"))
        else:  # stripes say "going on"; nothing moves without an end
            painter.setPen(QPen(colour("accent_deep"), 5))
            for x in range(0, self.width() + 16, 16):
                painter.drawLine(QPointF(x, box.bottom() + 3), QPointF(x + 8, box.top() - 3))
        painter.restore()
        painter.setPen(QPen(colour("border_strong"), 1))
        painter.drawPath(shape)


class DayStrip(QWidget):
    """The days of the trial as numbered places. Counted ones are filled and ticked."""

    def __init__(self) -> None:
        super().__init__()
        self._days: tuple[str, ...] = ()
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def show_days(self, days: tuple[str, ...]) -> None:
        self._days = days
        self.setAccessibleName(f"{len(days)} of {DAYS} days counted")
        self.setToolTip("Counted: " + ", ".join(days) if days else "No day counted yet")
        self.update()

    def _cell(self) -> int:
        return round(QFontMetricsF(self.font()).height()) + 12

    def _columns(self, width: int) -> int:
        return DAYS if width >= DAYS * self._cell() else DAYS // 2

    def heightForWidth(self, width: int) -> int:
        return -(-DAYS // self._columns(width)) * self._cell()

    def sizeHint(self) -> QSize:
        return QSize(DAYS * self._cell(), self.heightForWidth(self.width()))

    def minimumSizeHint(self) -> QSize:
        return QSize(DAYS // 2 * self._cell() // 2, self._cell())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.setMinimumHeight(self.heightForWidth(self.width()))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cell, columns = self._cell(), self._columns(self.width())
        step = min(cell + 8, self.width() / columns)
        for number in range(DAYS):
            row, column = divmod(number, columns)
            box = QRectF(column * step, row * cell, min(step, cell) - 4, cell - 4)
            counted = number < len(self._days)
            shape = rounded(box.adjusted(1, 1, -1, -1), 6)
            painter.fillPath(shape, colour("accent" if counted else "window"))
            painter.setPen(QPen(colour("accent" if counted else "border_strong"), 1))
            painter.drawPath(shape)
            painter.setPen(colour("on_accent" if counted else "muted"))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter,
                             "✓" if counted else str(number + 1))


def moment(text: str, now: datetime) -> str:
    """A stored time with its age, for example 2026-06-01 09:00 (3 hours ago)."""
    if not text:
        return "Never"
    when = datetime.fromisoformat(text).astimezone(now.tzinfo)
    minutes = int((now - when).total_seconds() // 60)
    if minutes < -5:
        age = "later than this PC's clock"
    elif minutes < 2:
        age = "just now"
    elif minutes < 120:
        age = f"{minutes} minutes ago"
    elif minutes < 48 * 60:
        age = f"{minutes // 60} hours ago"
    else:
        age = f"{minutes // (24 * 60)} days ago"
    return f"{when:%Y-%m-%d %H:%M} ({age})"


def _wrapped(name: str = "") -> QLabel:
    label = QLabel(objectName=name)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)  # some of it comes from data files
    return label


class ChannelCard(QFrame):
    """One kind of game data: what is in use, how old it is and how the last check went."""

    ROWS = ("In use", "Data from", "Last checked", "Last successful check", "In use since",
            "Sources", "Status")

    def __init__(self, channel: Channel) -> None:
        super().__init__(objectName="panel")
        self.channel = channel
        grid = QGridLayout(self)
        grid.setContentsMargins(14, 10, 14, 12)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(5)
        grid.setColumnStretch(1, 1)
        title = QLabel(channel.name, objectName="dialogTitle")
        title.setWordWrap(True)
        grid.addWidget(title, 0, 0, 1, 2)
        self.values: dict[str, QLabel] = {}
        self._captions: dict[str, QLabel] = {}
        for row, name in enumerate(self.ROWS, 1):
            caption, value = _wrapped("muted"), _wrapped()
            caption.setText(name)
            grid.addWidget(caption, row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(value, row, 1, Qt.AlignmentFlag.AlignTop)
            self.values[name], self._captions[name] = value, caption
        grid.setRowStretch(len(self.ROWS) + 1, 1)

    def show_values(self, values: dict[str, str]) -> None:
        for name, label in self.values.items():
            text = values.get(name, "")
            label.setText(text)
            label.setVisible(bool(text))
            self._captions[name].setVisible(bool(text))


class UpdatesSection(QWidget):
    def __init__(self, updates: Updates, parent=None) -> None:
        super().__init__(parent)
        self._updates = updates
        self.automatic = QCheckBox("Keep game data up to date by itself")
        self.automatic.toggled.connect(self._set_automatic)
        self.about = _wrapped("muted")
        self.check_button = Button(
            icon("import"), "Check for updates")
        self.check_button.clicked.connect(self.ask_check)
        self.cancel_button = Button(icon("close"), "Cancel")
        self.cancel_button.clicked.connect(updates.cancel)
        self.back_button = Button(icon("undo"), "")
        self.back_button.clicked.connect(updates.go_back)
        self.pack_button = Button("Import a data pack…")
        self.pack_button.setToolTip("A data pack from another PC in your household")
        self.pack_button.clicked.connect(self.ask_pack)
        actions = Flow()
        for button in (self.check_button, self.cancel_button, self.back_button,
                       self.pack_button):
            actions.addWidget(button)
        self.doing = _wrapped()
        self.bar = Progress()
        self.notice = Notice()
        self.cards = [ChannelCard(channel) for channel in updates.channels]

        self.main = QWidget()
        column = QVBoxLayout(self.main)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(GAP)
        for part in (self.automatic, self.about):
            column.addWidget(part)
        column.addLayout(actions)
        for part in (self.doing, self.bar, self.notice):
            column.addWidget(part)
        self._cards = QGridLayout()
        self._cards.setSpacing(GAP)
        column.addLayout(self._cards)
        column.addStretch()
        self._column = column

        self.side = QWidget()
        column = QVBoxLayout(self.side)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(GAP)
        column.addWidget(self._trial_panel())
        column.addWidget(self._log_panel(), 1)

        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(GAP)
        self._shape: tuple[bool, int] | None = None
        self._arrange()

        updates.changed.connect(self.refresh)
        updates.progress.connect(self._show_progress)
        self._seen = False  # reading the version before takes a second: not at the start
        self.refresh()

    def add(self, panel: QWidget) -> None:
        """Below the game data, for what else is kept up to date."""
        self._column.insertWidget(self._column.count() - 1, panel)

    def _trial_panel(self) -> QFrame:
        panel = QFrame(objectName="panel")
        column = QVBoxLayout(panel)
        column.setContentsMargins(14, 10, 14, 12)
        column.setSpacing(7)
        title = QLabel("Two-week trial", objectName="dialogTitle")
        title.setWordWrap(True)
        self.trial_state = _wrapped()
        self.days = DayStrip()
        self.parts = _wrapped()
        self.left = _wrapped("muted")
        self.trial_note = Notice()
        self.returns = _wrapped("muted")
        self.begin_button = Button("Start the trial")
        self.begin_button.clicked.connect(self._updates.begin_trial)
        self.broken_button = Button(icon("shield"), "Try a broken update")
        self.broken_button.setToolTip("Four damaged updates, made here, that must all be refused")
        self.broken_button.clicked.connect(self._updates.try_broken)
        self.wrong_button = Button("I found a wrong value")
        self.wrong_button.setToolTip("Something in the hero data is wrong or missing since an "
                                     "update")
        self.wrong_button.clicked.connect(self._ask_wrong)
        actions = Flow()
        for button in (self.begin_button, self.broken_button, self.wrong_button):
            actions.addWidget(button)
        for part in (title, self.trial_state, self.days, self.parts, self.left, self.trial_note):
            column.addWidget(part)
        column.addLayout(actions)
        column.addWidget(self.returns)
        return panel

    def _log_panel(self) -> QFrame:
        panel = QFrame(objectName="panel")
        column = QVBoxLayout(panel)
        column.setContentsMargins(14, 10, 14, 12)
        title = QLabel("What the updates did", objectName="dialogTitle")
        title.setWordWrap(True)
        self.log = QTextBrowser(objectName="heroText")
        self.log.setAccessibleName("What the updates did")
        self.log.setMinimumHeight(220)
        column.addWidget(title)
        column.addWidget(self.log, 1)
        return panel

    # Shape

    def _arrange(self) -> None:
        """Side by side where there is room for both halves, else one below the other."""
        em = QFontMetricsF(self.font()).horizontalAdvance("0")
        wide = self.width() >= 190 * em
        main = self.width() * 0.56 if wide else self.width()
        columns = 2 if main >= 100 * em else 1
        if (wide, columns) == self._shape:
            return
        self._shape = wide, columns
        for part in (self.main, self.side):
            self._grid.removeWidget(part)
        self._grid.addWidget(self.main, 0, 0)
        self._grid.addWidget(self.side, *((0, 1) if wide else (1, 0)))
        self._grid.setColumnStretch(0, 56)
        self._grid.setColumnStretch(1, 44 if wide else 0)
        for card in self.cards:
            self._cards.removeWidget(card)
        for number, card in enumerate(self.cards):
            self._cards.addWidget(card, number // columns, number % columns)
        self._cards.setColumnStretch(0, 1)
        self._cards.setColumnStretch(1, 1 if columns == 2 else 0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._seen = True
        self.refresh()  # the ages of everything have grown since

    # Asking

    def _sure(self, title: str, question: str) -> bool:
        return QMessageBox.question(
            self, title, question,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def _trial_may_restart(self, what: str) -> bool:
        """The trial is about the app managing alone, so a hand on it is asked about first."""
        return self._updates.trial.status != RUNNING or self._sure(
            what, "The two-week trial is running. Doing this by hand puts it back to day 0. "
                  "The app checks by itself every day.\n\nGo on anyway?")

    def ask_check(self) -> None:
        heroes = self._updates.heroes
        if heroes is not None and heroes.needs_consent():
            self.collect()
        elif self._trial_may_restart("Check for updates"):
            self._updates.check()

    def collect(self) -> None:
        """The first collection. Its button has already said how much it is."""
        self._updates.check()

    def ask_pack(self) -> None:
        if not self._trial_may_restart("Import a data pack"):
            return
        name, _ = QFileDialog.getOpenFileName(
            self, "Import a data pack", "", "Hero data pack (*.zip)")
        if name:
            self._updates.import_pack(Path(name))

    def _ask_wrong(self) -> None:
        if self._sure("I found a wrong value",
                      "This puts the trial back to day 0, as agreed for a wrong or lost value. "
                      "Report a Bug keeps the details.\n\nGo on?"):
            self._updates.report_wrong_value()

    def _set_automatic(self, on: bool) -> None:
        if not save(self, lambda: self._updates.set_automatic(on)):
            self.refresh()

    # Showing

    def _show_progress(self, text: str, done: int, total: int) -> None:
        self.doing.setText(f"{text}: {done} of {total}" if total else text)
        self.bar.show_step(done, total)

    def refresh(self) -> None:
        updates = self._updates
        running, heroes = updates.running, updates.heroes
        self.automatic.blockSignals(True)
        self.automatic.setChecked(updates.automatic)
        self.automatic.blockSignals(False)
        self.about.setText(
            f"{PRODUCT} looks for new heroes, balance changes and pictures when it starts and "
            "every six hours while it is open. Each source is asked once a day at most; skill "
            "texts and usual builds come one hero at a time, slowly. Your heroes,"
            " readiness, playstyles, drafts and settings are never changed."
            if updates.automatic else
            "Switched off: nothing is checked or downloaded unless you press Check for updates.")
        first = heroes is not None and heroes.needs_consent()
        self.check_button.setText(
            f"Collect hero data ({FIRST_SIZE})" if first else "Check for updates")
        self.check_button.setEnabled(running is None)
        self.pack_button.setEnabled(running is None)
        focused = self.cancel_button.hasFocus()
        self.cancel_button.setVisible(running is not None)
        if focused and running is None:
            self.check_button.setFocus()
        earlier = heroes.earlier() if heroes and self._seen else None
        back = updates.of(heroes).gone_back if heroes else False
        self.back_button.setVisible(earlier is not None)
        self.back_button.setEnabled(running is None)
        self.back_button.setText(
            "Use the newest again" if back else "Go back to the previous version")
        self.back_button.setToolTip(f"Version {earlier}" if earlier else "")
        for part in (self.doing, self.bar):
            part.setVisible(running is not None)
        if running is not None and not self.doing.text():
            self._show_progress(DOING[running], 0, 0)
        elif running is None:
            self.doing.setText("")
        self._show_notice()
        for card in self.cards:
            card.show_values(self._values(card.channel))
        self._show_trial()
        self._show_log()

    def _show_notice(self) -> None:
        updates = self._updates
        lines, kind = [], "info"
        for channel in updates.channels:
            status = updates.of(channel)
            if updates.waits(channel):
                lines.append(f"Version {status.ready['version']} is ready. It will be used as "
                             "soon as your draft has ended and no question is open.")
            if status.problem:
                lines.append(f"{channel.name}: {status.problem}")
                kind = "warning"
            elif status.note:
                lines.append(status.note)
        if updates.problems:
            kind = "warning"
            lines += updates.problems
        if lines:
            self.notice.say("\n".join(lines), kind)
        else:
            self.notice.hide()

    def _values(self, channel: Channel) -> dict[str, str]:
        release, status, now = channel.release(), self._updates.of(channel), self._updates._now()
        values = {"In use": "Nothing yet"}
        if release is not None:
            values = {"In use": f"Version {release.version}: {release.content}",
                      "Data from": f"{release.dated:%Y-%m-%d}" if release.dated else "",
                      "Sources": release.source}
        if not channel.automatic:
            return values | {"Status": channel.status}
        values |= {"Last checked": moment(status.tried, now),
                   "Last successful check": moment(status.succeeded, now)}
        if status.installed:
            values["In use since"] = moment(status.installed, now)
        return values | {"Status": self.state_of(channel)}

    def state_of(self, channel: Channel) -> str:
        """The state in words."""
        updates, status = self._updates, self._updates.of(channel)
        if updates.running and updates._job.channel is channel:
            return DOING[updates.running]
        if updates.waits(channel):
            return "An update is ready and waits"
        if channel.needs_consent():
            return "Nothing collected yet"
        at = updates.next_check(channel) if updates.automatic else None
        again = "" if at is None else (  # the schedule is looked at once a minute
            f" Next check: {at:%Y-%m-%d %H:%M}, if the app is open." if at > updates._now()
            else " Next check: within a minute.")
        if status.failures:
            return "The last check had a problem." + again
        if not status.succeeded:
            return "Not checked by the app yet." + again
        age = updates._now() - datetime.fromisoformat(status.succeeded)
        if age.days >= 3:
            return f"May be out of date: not checked for {age.days} days." + again
        return ("An earlier version is in use, as you asked." if status.gone_back
                else "Up to date.") + again

    def _show_trial(self) -> None:
        updates, trial, now = self._updates, self._updates.trial, self._updates._now()
        why = updates.why_no_trial()
        if trial.status == OFF:
            self.trial_state.setText(
                "Before version 1.0, the app has to keep its hero data current for 14 days "
                "without help. The days begin to count with the first check that the app makes "
                f"by itself after you start.{f' Not yet possible: {why}' if why else ''}")
        elif trial.status == PASSED:
            self.trial_state.setText(f"Passed on {trial.passed[:10]}. Started on "
                                     f"{trial.begun[:10]}, counted from {trial.since[:10]}.")
        else:
            self.trial_state.setText(
                f"Day {len(trial.days)} of {DAYS}. Started on {trial.begun[:10]}, counting since "
                f"{trial.since[:10]}."
                + (f" The last day counted was {trial.days[-1]}." if trial.days else ""))
        going = trial.status != OFF
        self.days.setVisible(going)
        self.days.show_days(trial.days[:DAYS])
        self.parts.setVisible(going)
        self.parts.setText("\n".join(
            f"{'✓ Done' if done else '○ Open'}: {text}" for done, text in trial.parts()))
        left = trial.left_to_do()
        self.left.setVisible(bool(left))
        self.left.setText("What is left for you:\n" + "\n".join(f"• {line}." for line in left))
        note = why if why and trial.status == RUNNING else trial.note
        if note:
            self.trial_note.say(note, "warning")
        else:
            self.trial_note.hide()
        self.begin_button.setVisible(trial.status == OFF)
        self.begin_button.setEnabled(why is None)
        self.broken_button.setEnabled(
            updates.running is None and bool(updates.heroes and updates.heroes.catalog.heroes))
        self.wrong_button.setVisible(trial.status == RUNNING)
        self.returns.setVisible(bool(trial.returns))
        self.returns.setText("Back to day 0:\n" + "\n".join(
            f"• {moment(when, now)}: {text}" for when, text in reversed(trial.returns[-5:])))

    def _show_log(self) -> None:
        entries = self._updates.journal.entries[-SHOWN:]
        names = {channel.id: channel.name for channel in self._updates.channels}
        parts = []
        for entry in reversed(entries):
            who = "by the app" if entry.by == journal.BY_APP else "by hand"
            title = (f"{entry.when[:16].replace('T', ' ')} · {names.get(entry.channel, '')} · "
                     f"{entry.result}, {who}" + (f" · {entry.version}" if entry.version else ""))
            lines = [entry.text, *entry.details]
            if entry.before:
                lines.append(
                    f"Your data before {entry.before}, after {entry.after or 'unknown'}: "
                    + ("identical" if entry.before == entry.after else "NOT IDENTICAL"))
            parts.append(
                f"<p style='margin:0 0 9px 0'><b style='color:{COLOURS['accent']}'>"
                f"{html.escape(title)}</b><br>"
                f"{'<br>'.join(html.escape(line) for line in lines if line)}</p>")
        content = "".join(parts) or "<p>Nothing yet.</p>"
        if content != getattr(self, "_logged", None):  # keep the place where someone reads
            self._logged = content
            self.log.setHtml(content)


__all__ = ["ChannelCard", "DayStrip", "Flow", "Progress", "UpdatesSection", "moment"]
