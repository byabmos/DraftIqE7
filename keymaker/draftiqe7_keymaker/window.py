"""The key maker's window: first the key pair, then everything done with it."""

import re
from collections.abc import Callable
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDateEdit,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.access.checking import write_safely
from draftiqe7.branding import PRODUCT
from draftiqe7.ui.controls import Button, NavBar, Notice
from draftiqe7_keymaker.maker import Issued, KeyMaker
from draftiqe7_keymaker.vault import MIN_PASSPHRASE, KeyMakerError

TITLE = f"{PRODUCT} Key Maker"
BACKUP_NEEDED = (
    "Something here is not in a backup yet. If this PC breaks, you could not make keys any "
    "more. Save a backup on a USB stick, and keep the passphrase somewhere else.")


def _text(words: str) -> QLabel:
    label = QLabel(words, objectName="muted")
    label.setWordWrap(True)
    return label


def _caption(words: str) -> QLabel:
    return QLabel(words, objectName="caption")


def _secret(name: str) -> QLineEdit:
    field = QLineEdit(echoMode=QLineEdit.EchoMode.Password, placeholderText=name)
    field.setAccessibleName(name)
    return field


def _page(*parts: QWidget | QHBoxLayout | None) -> QScrollArea:
    """Parts below each other; None is where the free space goes. Scrolls on a small screen."""
    page = QWidget(objectName="scrollBody")
    layout = QVBoxLayout(page)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(10)
    for part in parts:
        if part is None:
            layout.addStretch()
        elif isinstance(part, QWidget):
            layout.addWidget(part)
        else:
            layout.addLayout(part)
    area = QScrollArea(widgetResizable=True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    area.setWidget(page)
    return area


def _row(*parts: QWidget) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(8)
    for part in parts:
        row.addWidget(part)
    row.addStretch()
    return row


class KeyMakerWindow(QMainWindow):
    def __init__(self, maker: KeyMaker) -> None:
        super().__init__()
        self._maker = maker
        self.setWindowTitle(TITLE)
        self.resize(900, 640)
        self.pages = QStackedWidget()
        self.first, self.lock_page, self.work = self._first(), self._locked(), self._work()
        for page in (self.first, self.lock_page, self.work):
            self.pages.addWidget(page)
        self.notice = Notice()
        self.notice.setVisible(False)
        central = QWidget(objectName="root")
        central.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)
        layout.addWidget(QLabel(TITLE, objectName="appTitle"))
        layout.addWidget(self.notice)
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(central)
        self._arrange()

    # ---------------------------------------------------------------- pages

    def _first(self) -> QWidget:
        self.new_pass = _secret("New passphrase")
        self.new_again = _secret("The same passphrase again")
        create = Button("Create the key pair", objectName="primary")
        create.clicked.connect(self.create_pair)
        restore = Button("Use a backup…")
        restore.clicked.connect(self._ask_restore)
        return _page(
            _text("This program belongs to the owner alone. It makes the access keys. Never give "
                  "it, its folder or a backup to anyone."),
            _caption("FIRST TIME: CREATE THE KEY PAIR"),
            _text(f"The passphrase protects the private key. Use at least {MIN_PASSPHRASE} "
                  "characters, for example five random words. Nobody can recover it, so write it "
                  "down and keep it apart from the backup."),
            self.new_pass, self.new_again, _row(create),
            _caption("NEW PC: USE A BACKUP"), _row(restore), None)

    def _locked(self) -> QWidget:
        self.passphrase = _secret("Passphrase")
        self.passphrase.returnPressed.connect(self.unlock)
        go = Button("Continue", objectName="primary")
        go.clicked.connect(self.unlock)
        replace = Button("Replace the key pair…")
        replace.clicked.connect(self._ask_replace)
        return _page(
            _caption("YOUR PASSPHRASE"), self.passphrase, _row(go),
            _caption("PASSPHRASE LOST"),
            _text("Nobody can recover it. A new key pair takes over the list of keys made. The "
                  "keys already given out go on working if you choose so."), _row(replace),
            _caption("FILES DAMAGED"),
            _text("Close this program and copy both files of your newest backup into "
                  f"{self._maker.folder}"), None)

    def _work(self) -> QWidget:
        tabs = QTabWidget()
        tabs.setTabBar(NavBar())
        tabs.addTab(self._making(), "Make a key")
        tabs.addTab(self._list(), "Keys made")
        tabs.addTab(self._app(), "App and backup")
        return tabs

    def _making(self) -> QWidget:
        self.code = QLineEdit(placeholderText="Installation code, as shown by the app")
        self.code.setAccessibleName("Installation code")
        self.name = QLineEdit(placeholderText="For whom, for example Anna's laptop")
        self.name.setAccessibleName("Name")
        self.ends = QCheckBox("Works only until")
        self.until = QDateEdit(QDate.currentDate().addYears(1), displayFormat="yyyy-MM-dd")
        self.until.setAccessibleName("Last day")
        self.until.setEnabled(False)
        self.ends.toggled.connect(self.until.setEnabled)
        make = Button("Make the key", objectName="primary")
        make.clicked.connect(self.make_key)
        self.result = QPlainTextEdit(readOnly=True, placeholderText="The key appears here")
        self.result.setAccessibleName("The new key")
        self.result.setFixedHeight(120)
        self.copy = Button("Copy")
        self.copy.clicked.connect(self._copy_result)
        self.save = Button("Save as a file…")
        self.save.clicked.connect(self._ask_save_key)
        self._shown: Issued | None = None
        self._show_key(None)
        return _page(
            _caption("INSTALLATION CODE"), self.code, _caption("NAME"), self.name,
            _row(self.ends, self.until), _row(make), _caption("KEY"), self.result,
            _row(self.copy, self.save),
            _text("The key fits this one installation only, so it can be sent by e-mail or "
                  "chat. The name can be read in the key."), None)

    def _list(self) -> QWidget:
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Name", "Installation", "Made", "Ends", "Status"])
        self.table.setAccessibleName("Keys made")
        self.table.setMinimumHeight(160)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setTabKeyNavigation(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._selected)
        self.again = Button("Show this key")
        self.again.clicked.connect(lambda: self._show_again())
        self.revoke_button = Button("Revoke…")
        self.revoke_button.clicked.connect(self._ask_revoke)
        lists = Button("Save the list of revoked keys…")
        lists.clicked.connect(self._ask_save_list)
        return _page(
            self.table, _row(self.again, self.revoke_button, lists),
            _text("A revoked key stops working once that PC has the list: as a file opened in "
                  "the app, or with a new version of the app. A PC that never gets the list goes "
                  "on working, so give a key an end date where you want to be certain."))

    def _app(self) -> QWidget:
        def button(words: str, action: Callable[[], None]) -> QHBoxLayout:
            made = Button(words)
            made.clicked.connect(action)
            return _row(made)

        self.keep_old = QCheckBox("Keys made with the pair before this one go on working")
        self.keep_old.setChecked(True)
        return _page(
            _caption("PUBLIC KEY"),
            _text("Put the public key and the list of revoked keys into the project folder, then "
                  "build the app. From then on it asks for a key."),
            self.keep_old, button("Put into the project folder…", self._ask_project),
            _caption("NEW VERSION OF THE APP"),
            _text("Puts the installer and a signed notice into the update folder. Every app that "
                  "has this public key and looks in that folder then offers the version."),
            button("Prepare an update…", self._ask_update),
            _caption("BACKUP"),
            button("Save a backup…", self._ask_backup),
            _caption("SIGN A FILE"),
            _text("For draft rules or strategy knowledge you have checked yourself."),
            button("Sign a file…", self._ask_sign),
            _caption("REPLACE THE KEY PAIR"),
            _text("Only if the private key was copied or the passphrase is known to someone. "
                  "Then give everybody a new key and take the tick above away: until you do, "
                  "whoever has the old private key can still make keys."),
            button("Replace…", self._ask_replace), None)

    # ---------------------------------------------------------------- what is shown

    def _arrange(self) -> None:
        maker = self._maker
        self.pages.setCurrentWidget(
            self.first if not maker.exists else self.work if maker.unlocked else self.lock_page)
        self.keep_old.setVisible(maker.has_old_public)
        if maker.unlocked and not maker.backed_up:
            self.notice.say(BACKUP_NEEDED, "warning")
        else:
            self.notice.setVisible(False)
        self.table.setRowCount(len(maker.keys))
        for row, issued in enumerate(reversed(maker.keys)):  # newest first
            key = issued.key
            cells = (key.name, key.code, key.made.isoformat(),
                     key.until.isoformat() if key.until else "never", self._state(issued))
            for column, words in enumerate(cells):
                self.table.setItem(row, column, QTableWidgetItem(words))
        self._selected()

    @staticmethod
    def _state(issued: Issued) -> str:
        if issued.revoked:
            return f"Revoked on {issued.revoked}"
        if issued.key.until and issued.key.until < date.today():
            return "Ended"
        return "Valid"

    def _chosen(self) -> Issued | None:
        rows = {index.row() for index in self.table.selectedIndexes()}
        return self._maker.keys[-1 - rows.pop()] if rows else None

    def _selected(self) -> None:
        chosen = self._chosen()
        self.again.setEnabled(chosen is not None)
        self.revoke_button.setEnabled(chosen is not None and chosen.revoked is None)

    def _show_key(self, issued: Issued | None) -> None:
        self._shown = issued
        self.result.setPlainText(issued.text if issued else "")
        self.copy.setEnabled(issued is not None)
        self.save.setEnabled(issued is not None)

    def _show_again(self) -> None:
        self._show_key(self._chosen())
        self.work.setCurrentIndex(0)

    def attempt(self, action: Callable[[], object], done: str = "") -> bool:
        """Do something, then say how it went. Messages never hold a secret."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            action()
        except (KeyMakerError, OSError) as error:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, TITLE, str(error))
            return False
        QApplication.restoreOverrideCursor()
        self._arrange()
        if done:
            QMessageBox.information(self, TITLE, done)
        return True

    # ---------------------------------------------------------------- the key pair

    def _new_passphrase(self) -> str:
        first, again = self.new_pass.text(), self.new_again.text()
        if first != again:
            raise KeyMakerError("The two passphrases are not the same")
        return first

    def create_pair(self) -> None:
        if self.attempt(lambda: self._maker.create(self._new_passphrase())):
            self.new_pass.clear()
            self.new_again.clear()

    def unlock(self) -> None:
        self.attempt(lambda: self._maker.unlock(self.passphrase.text()))
        self.passphrase.clear()

    def _ask_restore(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Folder with the backup")
        if folder:
            self.attempt(lambda: self._maker.restore(Path(folder)))

    def _ask_replace(self) -> None:
        answer = QMessageBox.question(
            self, TITLE,
            "Create a new key pair? Afterwards put the new public key into the app, build it and "
            "install it on every PC. Keys made from now on work only in that new version.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        entered = []
        for words in ("New passphrase:", "The same passphrase again:"):
            text, accepted = QInputDialog.getText(
                self, TITLE, words, QLineEdit.EchoMode.Password)
            if not accepted:
                return
            entered.append(text)

        def replace_pair() -> None:
            if entered[0] != entered[1]:
                raise KeyMakerError("The two passphrases are not the same")
            self._maker.replace_pair(entered[0])

        self.attempt(replace_pair, "The new key pair is in use. Save a new backup now.")

    # ---------------------------------------------------------------- keys

    def make_key(self) -> None:
        until = self.until.date().toPython() if self.ends.isChecked() else None

        def make() -> None:
            self._show_key(self._maker.issue(self.code.text(), self.name.text(), until))

        self._show_key(None)
        self.attempt(make)

    def _copy_result(self) -> None:
        QApplication.clipboard().setText(self.result.toPlainText())

    def _ask_save_key(self) -> None:
        name = re.sub(r"[^\w -]", "", self._shown.key.name).strip() or "PC"
        self._ask_save(f"DraftIqE7 key for {name}.txt", "Text (*.txt)",
                       lambda: self._shown.text.encode("ascii"))

    def _ask_revoke(self) -> None:
        issued = self._chosen()
        answer = QMessageBox.question(
            self, TITLE,
            f"Revoke every key made for '{issued.key.name}' ({issued.key.code})? This cannot be "
            "undone, but you can make a new key for the same installation.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            self.attempt(lambda: self._maker.revoke(issued.key.code),
                         "Revoked. Now bring the list to that PC: save it as a file, or put it "
                         "into the project folder and build a new version.")

    def _ask_save_list(self) -> None:
        self._ask_save("DraftIqE7 revoked keys.json", "List (*.json)",
                       self._maker.revocation_list)

    def _ask_save(self, name: str, kind: str, content: Callable[[], bytes]) -> None:
        chosen, _ = QFileDialog.getSaveFileName(self, "Save", name, kind)
        if chosen:
            self.attempt(lambda: write_safely(Path(chosen), content()))

    # ---------------------------------------------------------------- app and backup

    def _ask_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "The DraftIqE7 project folder")
        if folder:
            old = self._maker.has_old_public and self.keep_old.isChecked()
            self.attempt(lambda: self._maker.write_into_app(Path(folder), old),
                         "Done. Now run build_windows.bat. The new version asks for a key.")

    def _ask_update(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, "The new installer", "", "Installer (DraftIqE7-Setup-*.exe)")
        if not name:
            return
        changes, accepted = QInputDialog.getMultiLineText(
            self, TITLE, "What changed? The players read this:")
        if not accepted:
            return
        folder = QFileDialog.getExistingDirectory(self, "The update folder")
        if folder:
            self.attempt(
                lambda: self._maker.prepare_update(Path(name), changes, Path(folder)),
                "Both files are in the folder. If it is synchronised, let that finish before "
                "you switch this PC off.")

    def _ask_backup(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Where to save the backup")
        if folder:
            self.attempt(lambda: self._maker.back_up(Path(folder)),
                         "The backup was saved and read again. It is useless without the "
                         "passphrase, so keep that in another place.")

    def _ask_sign(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, "File to sign")
        if not name:
            return
        channel, accepted = QInputDialog.getText(
            self, TITLE, "What is it for? The app expects this name, for example rules:")
        if not accepted:
            return
        source = Path(name)
        self._ask_save(f"{source.stem}.signed.json", "Signed file (*.json)",
                       lambda: self._maker.sign_file(channel.strip(), source.read_bytes()))
