"""Where the player gives heroes names of their own, and takes them away again."""

from collections.abc import Callable, Mapping, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCompleter,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from draftiqe7.catalog import HeroIndex, fold
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.nicknames import LONGEST, MOST, tidy
from draftiqe7.ui.controls import Button
from draftiqe7.ui.icons import icon

EXPLAINED = ("Type a nickname and the hero it stands for. On the draft screen the nickname then "
             "finds the hero. Initials such as “bbk”, and “ml” for Light and Dark versions, work "
             "without this.")


class NicknameDialog(QDialog):
    """`keep` stores the whole list and says whether that worked."""

    def __init__(self, catalog: HeroCatalog, names: Mapping[str, str],
                 keep: Callable[[dict[str, str]], bool], typed: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Nicknames")
        self._index = HeroIndex(catalog)
        self._heroes: dict[str, Hero] = {hero.id: hero for hero in catalog.heroes}
        self._names, self._keep = dict(names), keep
        self._once = bool(tidy(typed))  # asked for while drafting: close when it is done

        explained = QLabel(EXPLAINED, objectName="muted")
        explained.setWordWrap(True)
        self.nickname = QLineEdit(tidy(typed), placeholderText="Nickname")
        self.nickname.setMaxLength(LONGEST)
        self.nickname.setAccessibleName("Nickname")
        self.hero = QLineEdit(placeholderText="Hero")
        self.hero.setAccessibleName("Hero the nickname stands for")
        completer = QCompleter([hero.name for hero in catalog.heroes], self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.hero.setCompleter(completer)
        self.add_button = Button(icon("add"), "Add", objectName="primary")
        self.add_button.setDefault(True)  # Enter in either field
        self.add_button.clicked.connect(self.add)
        self.said = QLabel(objectName="muted")
        self.said.setWordWrap(True)
        self.list = QListWidget()
        self.list.setAccessibleName("Your nicknames")
        self.remove_button = Button(icon("delete"), "Remove")
        self.remove_button.clicked.connect(self.remove)
        close = Button("Close")
        close.clicked.connect(self.reject)
        for button in (self.remove_button, close):
            button.setAutoDefault(False)

        entry = QHBoxLayout()
        entry.addWidget(self.nickname, 1)
        entry.addWidget(self.hero, 2)
        entry.addWidget(self.add_button)
        foot = QHBoxLayout()
        foot.addWidget(self.remove_button)
        foot.addStretch()
        foot.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addWidget(explained)
        layout.addLayout(entry)
        layout.addWidget(self.said)
        layout.addWidget(self.list, 1)
        layout.addLayout(foot)
        self.resize(560, 420)
        self._fill()
        (self.hero if self._once else self.nickname).setFocus()

    def _fill(self) -> None:
        self.list.clear()
        for name, hero_id in sorted(self._names.items(), key=lambda entry: fold(entry[0])):
            hero = self._heroes.get(hero_id)
            item = QListWidgetItem(
                f"{name}  →  {hero.name if hero else 'a hero no longer in the data'}")
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.list.addItem(item)
        self.remove_button.setEnabled(bool(self._names))

    def _meant(self) -> Hero | None:
        """The hero with that whole name, or the only one the words fit."""
        typed = self.hero.text().strip()
        found = self._index.best_first(typed) if typed else []
        exact = [hero for fit, hero in found if fit == 0]
        if exact or len(found) == 1:
            return exact[0] if exact else found[0][1]
        return None

    def add(self) -> None:
        name, hero = tidy(self.nickname.text()), self._meant()
        if not name:
            self.said.setText("Type the nickname first.")
        elif hero is None:
            self.said.setText("Type the hero's name until only one fits, or choose it from the "
                              "list that opens.")
        elif len(self._names) >= MOST:
            self.said.setText(f"{MOST} nicknames are the most. Remove one first.")
        else:
            kept = {other: hero_id for other, hero_id in self._names.items()
                    if fold(other) != fold(name)} | {name: hero.id}
            if self._keep(kept):
                self._names = kept
                self._fill()
                self.said.setText(f"“{name}” now finds {hero.name}.")
                self.nickname.clear()
                self.hero.clear()
                self.nickname.setFocus()
                if self._once:
                    self.accept()

    def remove(self) -> None:
        item = self.list.currentItem()
        if item is None:
            self.said.setText("Choose a nickname in the list first.")
            return
        name = item.data(Qt.ItemDataRole.UserRole)
        kept = {other: hero for other, hero in self._names.items() if other != name}
        if self._keep(kept):
            self._names = kept
            self._fill()
            self.said.setText(f"“{name}” was removed.")


class NicknameSection(QFrame):
    """On the settings screen; the dialog is for the profile that is chosen."""

    def __init__(self, open_dialog: Callable[[], object]) -> None:
        super().__init__(objectName="panel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(8)
        text = QLabel("Your own names for heroes, for this profile.")
        text.setWordWrap(True)
        self.button = Button("Edit nicknames…")
        self.button.clicked.connect(lambda _=False: open_dialog())
        layout.addWidget(text)
        layout.addWidget(self.button, 0)
