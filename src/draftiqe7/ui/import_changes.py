"""The summary of an import: what changed since the one before, names behind a tap."""

from collections.abc import Mapping

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from draftiqe7.account.changes import Changes
from draftiqe7.roster import Readiness
from draftiqe7.ui.controls import Button

_WORDS = {Readiness.READY.value: "Ready", Readiness.BUILT.value: "Built",
          Readiness.IN_PROGRESS.value: "In progress", Readiness.PLANNED.value: "Planned"}


def _wrapped(text: str, kind: str = "muted") -> QLabel:
    label = QLabel(text, objectName=kind)
    label.setTextFormat(Qt.TextFormat.PlainText)  # names come from a file
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


def _speed(value: int | None) -> str:
    return "none" if value is None else str(value)


class ChangesView(QWidget):
    """One line for each kind of change that happened. A tap shows who."""

    def __init__(self) -> None:
        super().__init__()
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)
        self.rows: dict[str, tuple[Button, QLabel]] = {}
        self.lines: list[str] = []  # what stands there, in words

    def show_changes(self, changes: Changes | None, names: Mapping[str, str]) -> None:
        while self._layout.count():
            widget = self._layout.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        self.rows, self.lines = {}, []
        if changes is None:
            return

        def name(hero_id: str) -> str:
            return names.get(hero_id, "a hero no longer in the data")

        speeds = []
        for one in changes.speed:
            words = f"{name(one.hero_id)}: {_speed(one.before)} to {_speed(one.now)}"
            if one.kept is not None:
                words += f" (yours stays {one.kept})"
            speeds.append(words)
        readiness = [f"{name(hero)}: {_WORDS.get(old, old)} to {_WORDS.get(new, new)}"
                     for hero, old, new in changes.readiness]
        if changes.previous is None:
            self._say("The first import of this profile, so there is nothing to compare with.")
        else:
            self._say(f"Compared with the import of {changes.previous}.")
        shown = 0
        for key, title, listed in (
                ("new", "New heroes", [name(hero) for hero in changes.new]),
                ("gear", "Changed gear", [name(hero) for hero in changes.gear]),
                ("speed", "Changed speed", speeds),
                ("readiness", "Changed readiness", readiness),
                ("gone", "Not in the file any more", [name(hero) for hero in changes.gone])):
            if not listed:
                continue
            shown += 1
            words = "; ".join(listed) if key in ("speed", "readiness") else ", ".join(listed)
            if key == "gone":
                words += ". They stay among your heroes."
            self._row(key, title, len(listed), words)
        if not shown and changes.previous is not None:
            self._say("No hero, gear, speed or readiness changed.")
        if changes.unread:
            self._row("unread", "Could not be read", sum(count for _, count in changes.unread),
                      "\n".join(f"{text} ({count})" for text, count in changes.unread))
        else:
            self._say("Everything in the file was read.")

    def _say(self, words: str) -> None:
        self.lines.append(words)
        self._layout.addWidget(_wrapped(words))

    def _row(self, key: str, title: str, count: int, words: str) -> None:
        button = Button()
        button.setCheckable(True)
        button.setText(f"▸ {title}: {count}")
        button.setAccessibleName(f"{title}: {count}. Show which.")
        button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        listed = _wrapped(words)
        listed.hide()

        def toggle(shown: bool) -> None:
            listed.setVisible(shown)
            button.setText(f"{'▾' if shown else '▸'} {title}: {count}")

        button.toggled.connect(toggle)
        self.lines.append(f"{title}: {count}")
        self.rows[key] = button, listed
        self._layout.addWidget(button)
        self._layout.addWidget(listed)
