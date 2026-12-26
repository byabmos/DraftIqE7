"""Report a Bug: say what is wrong, ask or wish; read all of it, then save it as one file.

Two pages. The second shows the very object that is saved, every text and the picture, and
only there is a Save button: nothing can be in the file that was not on the screen before.
The app sends nothing: the player hands the file on. The tester version has the same window.
"""

import logging
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QSizePolicy,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from draftiqe7 import edition
from draftiqe7.coach.ahead import Cancelled
from draftiqe7.diagnostics import Report
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.report.file import (
    ABOUT,
    ANSWERS,
    DRAFT,
    HEROES,
    LOG,
    PICTURES,
    REPORT,
    Category,
    Part,
    ReportFile,
    compose,
    file_name,
    save,
)
from draftiqe7.ui.controls import Button, NavBar, NoticeArea
from draftiqe7.ui.library_parts import row_of, wrapped
from draftiqe7.ui.report_drafts import Case
from draftiqe7.ui.report_picture import ENDINGS, PictureError, attachment, read_picture
from draftiqe7.ui.theme import LARGE_TEXT, is_large
from draftiqe7.ui.welcome import scrolled

log = logging.getLogger(LOGGER_NAME)

TITLES = {edition.Edition.NORMAL: "Report a Bug", edition.Edition.TESTER: "Report or ask"}
HAND_ON = "Send this file to whoever gave you DRAFTIQ."
NOTHING_SENT = "The app sends nothing. It makes one file, and you hand it on."
HEROES_INSIDE = ("Your own heroes are in this file: how far each is geared, and its Speed. "
                 "It helps to find mistakes. Take them out under My heroes if you like.")
NOTES_INSIDE = ("Your own heroes and your notes about the drafts are in this file. Read it, and "
                "take out what you like.")
CATEGORIES = {
    Category.BUG: ("Something is wrong", "What did you do, and what happened?"),
    Category.QUESTION: ("A question", "What would you like to know?"),
    Category.WISH: ("A wish", "What should the app do?"),
}
NAMES = {REPORT: "Your text", ABOUT: "This PC", DRAFT: "Draft", HEROES: "My heroes",
         LOG: "Notes of the app", ANSWERS: "For the computer", **dict.fromkeys(PICTURES, "Picture")}


def title() -> str:
    return TITLES[edition.current()]


def show_file(path: Path) -> None:
    """Open its folder, on Windows with the file selected."""
    if sys.platform == "win32":
        explorer = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "explorer.exe"
        # Explorer reads this line in its own way: the quotes stand around the path alone.
        subprocess.Popen(f'"{explorer}" /select,"{path}"')
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))


class _Shown(QLabel):
    """A picture as large as there is room, so that everything in it can be checked."""

    def __init__(self, picture: QPixmap) -> None:
        super().__init__(alignment=Qt.AlignmentFlag.AlignCenter)
        self._picture = picture
        self.setMinimumSize(120, 90)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setAccessibleName("The picture in the file")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        room = self.size().boundedTo(self._picture.size())
        self.setPixmap(self._picture.scaled(room, Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation))


class _Writer:
    """Does the slow part beside the screen: one draft thinks each own step through."""

    def __init__(self, work: Callable[[Callable[[], bool]], object]) -> None:
        self.made: object = None
        self.failed = ""  # the kind of error, if it did not work
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(work,), name="for a report",
                                        daemon=True)
        self._thread.start()

    def _run(self, work) -> None:
        try:
            self.made = work(self._stopped.is_set)
        except Cancelled:
            pass
        except Exception as error:  # the report is needed most when something is broken
            log.exception("A part of a report could not be written")
            self.failed = type(error).__name__

    def stop(self) -> None:
        self._stopped.set()

    @property
    def done(self) -> bool:
        return not self._thread.is_alive()


class ReportDialog(QDialog):
    def __init__(self, report: Report, screenshot: QPixmap | None = None,
                 cases: list[Case] | None = None, heroes: str = "", data: str = "",
                 category: Category = Category.BUG, wanted: int | None = None,
                 bundle: Callable[[], ReportFile] | None = None, more: bool = False,
                 parent: QWidget | None = None) -> None:
        """`cases`: the drafts that can be added. `data`: how old the app's data is. `wanted`:
        the number of the stored draft it is about. `bundle`: makes the file with all drafts
        and answers, and then nothing is written here. `more`: offers to make that one."""
        super().__init__(parent)
        self.setWindowTitle(title())
        self._report, self._screenshot = report, screenshot
        self._cases, self._heroes, self._data = cases or [], heroes, data
        self._bundle, self._wanted, self._more = bundle, wanted, more
        self.everything = False  # the player rather wants the file with all drafts and answers
        self.category = Category.DRAFTS if bundle else category
        self._picture: Part | None = None
        self._written: dict[int, str] = {}  # texts of drafts, by their place in the list
        self._writer: _Writer | None = None
        self.file: ReportFile | None = None  # what the second page shows
        self.saved: Path | None = None

        self.pages = QStackedWidget()
        self.pages.addWidget(self._writing_page())
        self.pages.addWidget(self._reading_page())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.addWidget(self.pages)
        self._look = QTimer(self, interval=60)
        self._look.timeout.connect(self._draft_written)

        around = parent.window().size() if parent is not None else self.sizeHint()
        if is_large(around.width(), around.height()):
            self.setStyleSheet(LARGE_TEXT)
        self.resize(max(min(around.width() - 40, 980), 420),
                    max(min(around.height() - 40, 900), 460))
        if bundle:
            self.pages.addWidget(wrapped("Writing down your drafts and answers…", "lineTitle"))
            self.pages.setCurrentIndex(2)
            self._writer = _Writer(lambda _stopped: bundle())
            self._look.start()
        else:
            self._choose(self.category)
            self.written.setFocus()

    # ---------------------------------------------------------------- writing

    def _writing_page(self) -> QWidget:
        self.categories: dict[Category, Button] = {}
        group = QButtonGroup(self)
        for category, (name, _) in CATEGORIES.items():
            button = Button(name)
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, c=category: self._choose(c))
            group.addButton(button)
            self.categories[category] = button

        self.written = QPlainTextEdit()
        self.written.setTabChangesFocus(True)
        self.written.setMinimumHeight(96)
        self.written.textChanged.connect(self._allow)

        self.draft = QComboBox()
        self.draft.setAccessibleName("Which draft goes into the file")
        self.draft.setMinimumContentsLength(12)
        self.draft.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.draft.addItems(["No draft", *(case.title for case in self._cases)])
        about = [case.number for case in self._cases]  # None: the draft on the screen
        self.draft.setCurrentIndex(about.index(self._wanted) + 1 if self._wanted in about else 0)
        self.parts: dict[str, QCheckBox] = {}
        for name, words in ((HEROES, "My heroes, how far they are geared, and their Speed"),
                            (ABOUT, "Version, Windows and how old the data is"),
                            (LOG, "Notes of the app, if something went wrong")):
            box = QCheckBox(words)
            box.setChecked(True)
            self.parts[name] = box
        self.parts[HEROES].setVisible(bool(self._heroes))

        self.shot_button = Button("The app's window")
        self.shot_button.setToolTip("How it looked when you pressed the button. Names of "
                                    "profiles are covered.")
        self.shot_button.setVisible(self._screenshot is not None)
        self.shot_button.clicked.connect(self._take_screenshot)
        self.file_button = Button("Choose a picture…")
        self.file_button.clicked.connect(self._ask_picture)
        self.no_picture = Button("No picture")
        self.no_picture.clicked.connect(lambda: self._use_picture(None))
        self.picture_words = wrapped(name="muted")

        body = QWidget()
        inside = QVBoxLayout(body)
        inside.setContentsMargins(0, 0, 4, 0)
        inside.setSpacing(8)
        inside.addWidget(wrapped(NOTHING_SENT, "muted"))
        inside.addWidget(row_of(*self.categories.values()))
        inside.addWidget(self.written, 1)
        inside.addWidget(QLabel("IS IT ABOUT A DRAFT?", objectName="caption"))
        inside.addWidget(self.draft)
        inside.addWidget(QLabel("ALSO IN THE FILE", objectName="caption"))
        for box in self.parts.values():
            inside.addWidget(box)
        inside.addWidget(QLabel("A PICTURE, IF YOU LIKE", objectName="caption"))
        inside.addWidget(row_of(self.shot_button, self.file_button, self.no_picture))
        inside.addWidget(self.picture_words)

        self.more_button = Button("Send my drafts and answers instead", objectName="link")
        self.more_button.setVisible(self._more)
        self.more_button.clicked.connect(self._want_everything)
        inside.addWidget(self.more_button, 0, Qt.AlignmentFlag.AlignLeft)

        close = Button("Close")
        close.clicked.connect(self.reject)
        self.next_button = Button("Next: read it", objectName="primary")
        self.next_button.clicked.connect(self.look_at_it)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(QLabel(title(), objectName="dialogTitle"))
        layout.addWidget(scrolled(body), 1)
        layout.addWidget(self._foot((close,), (self.next_button,)))
        self._use_picture(None)
        return page

    @staticmethod
    def _foot(left: tuple[Button, ...], right: tuple[Button, ...]) -> QWidget:
        foot = QWidget()
        row = QHBoxLayout(foot)
        row.setContentsMargins(0, 0, 0, 0)
        for button in left:
            row.addWidget(button)
        row.addStretch()
        for button in right:
            row.addWidget(button)
        for button in (*left, *right):
            button.setAutoDefault(False)  # Enter in a text must not press anything
        return foot

    def _choose(self, category: Category) -> None:
        self.category = category
        for one, button in self.categories.items():
            name = CATEGORIES[one][0]
            button.setChecked(one is category)
            button.setText(f"✓ {name}" if one is category else name)
        self.written.setPlaceholderText(CATEGORIES[category][1])
        self.written.setAccessibleName(CATEGORIES[category][1])
        self._allow()

    def _allow(self) -> None:
        """A question needs its words. What went wrong can speak for itself, by a draft or by
        the notes of the app."""
        busy = self._writer is not None
        self.next_button.setEnabled(not busy and (
            self.category is Category.BUG or bool(self.written.toPlainText().strip())))
        self.next_button.setText("Writing down the draft…" if busy else "Next: read it")
        self.next_button.setToolTip("" if self.next_button.isEnabled() or busy else
                                    "Write something first")

    def _take_screenshot(self) -> None:
        try:
            self._use_picture(attachment(self._screenshot), "The app's window is in the file.")
        except PictureError as error:
            self._use_picture(None, str(error))

    def _ask_picture(self) -> None:
        folder = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.PicturesLocation)
        name, _ = QFileDialog.getOpenFileName(self, "Choose a picture", folder, ENDINGS)
        if name:
            self.take_picture(Path(name))

    def take_picture(self, path: Path) -> None:
        try:
            self._use_picture(attachment(read_picture(path)), "Your picture is in the file.")
        except PictureError as error:
            self._use_picture(None, str(error))

    def _use_picture(self, picture: Part | None, words: str = "") -> None:
        self._picture = picture
        self.no_picture.setVisible(picture is not None)
        self.picture_words.setText(
            f"{words} Look at it on the next page: names in it can be read."
            if picture else words)
        self.picture_words.setVisible(bool(words))

    # ---------------------------------------------------------------- the draft

    def look_at_it(self) -> None:
        """To the second page, as soon as the chosen draft is written down."""
        place = self.draft.currentIndex() - 1
        if place < 0 or place in self._written:
            self._show(self._composed())
            return
        self._writer = _Writer(self._cases[place].write)
        self.pages.widget(0).setEnabled(False)
        self._allow()
        self._look.start()

    def _draft_written(self) -> None:
        if self._writer is None or not self._writer.done:
            return
        self._look.stop()
        made, failed, self._writer = self._writer.made, self._writer.failed, None
        if self._bundle:
            if made is None:
                QMessageBox.warning(self, title(), "The drafts could not be written down "
                                    f"({failed}).")
                self.reject()
            else:
                self._show(made)
            return
        self._written[self.draft.currentIndex() - 1] = made or (
            f"This draft could not be written ({failed}).\n")
        self.pages.widget(0).setEnabled(True)
        self._allow()
        self._show(self._composed())

    # ---------------------------------------------------------------- reading all of it

    def _reading_page(self) -> QWidget:
        self.heading = QLabel(objectName="dialogTitle")
        self.where = wrapped(name="muted")
        self.tabs = QTabWidget(objectName="parts")
        self.tabs.setTabBar(NavBar())
        self.tabs.tabBar().setUsesScrollButtons(True)
        self.notice = NoticeArea()

        self.back_button = Button("Back")
        self.back_button.clicked.connect(self._back)
        self.close_button = Button("Close")
        self.close_button.clicked.connect(self.reject)
        self.folder_button = Button("Show the file")
        self.folder_button.clicked.connect(lambda: show_file(self.saved))
        self.save_button = Button("Save the file…", objectName="primary")
        self.save_button.clicked.connect(self._ask_where)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.heading)
        layout.addWidget(self.where)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.notice)
        layout.addWidget(self._foot((self.back_button, self.close_button),
                                    (self.folder_button, self.save_button)))
        return page

    def _composed(self) -> ReportFile:
        on = {name: box.isChecked() for name, box in self.parts.items()}
        report = self._report
        return compose(
            self.category, self.written.toPlainText(), private=report.clean,
            about=f"{report.about}\n{self._data}" if on[ABOUT] else "",
            draft=self._written.get(self.draft.currentIndex() - 1, ""),
            heroes=self._heroes if on[HEROES] else "",
            log=f"{report.log}\nCrashes:\n{report.crash}" if on[LOG] else "",
            picture=self._picture)

    def _show(self, file: ReportFile) -> None:
        """Nothing else fills the second page, and `save_to` takes only what it shows."""
        self.file, self.saved = file, None
        while self.tabs.count():
            page = self.tabs.widget(0)
            self.tabs.removeTab(0)
            page.deleteLater()
        self.previews: dict[str, QWidget] = {}
        self.out_buttons: dict[str, Button] = {}
        for part in file.parts:
            if part.text is None:
                picture = QPixmap()
                picture.loadFromData(part.content)
                view = _Shown(picture)
            else:
                view = QPlainTextEdit(readOnly=True)
                view.setPlainText(part.text)
                view.setTabChangesFocus(True)
                view.setAccessibleName(NAMES[part.name])
            self._add(part.name, view)
        self.pages.setCurrentIndex(1)
        self._show_state()
        self.save_button.setFocus()

    def _add(self, name: str, view: QWidget) -> None:
        self.previews[name] = view
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(view, 1)
        if name != REPORT:
            out = Button("Take this out")
            out.setAccessibleName(f"Take this out: {NAMES[name]}")
            out.setAutoDefault(False)
            out.clicked.connect(lambda: self.take_out(name))
            layout.addWidget(out, 0, Qt.AlignmentFlag.AlignLeft)
            self.out_buttons[name] = out
        self.tabs.addTab(page, NAMES[name])

    def take_out(self, name: str) -> None:
        """Without this part. The rest stays exactly as it was read."""
        if name in self.parts:
            self.parts[name].setChecked(False)
        elif name == DRAFT:
            self.draft.setCurrentIndex(0)
        elif name in PICTURES:
            self._use_picture(None)
        self._show(self.file.without(name))

    def _want_everything(self) -> None:
        self.everything = True
        QDialog.reject(self)

    def _show_state(self) -> None:
        done = self.saved is not None
        self.heading.setText("Saved" if done else "This is all that is in the file")
        self.where.setText(f"{self.saved.name if done else ''}" or NOTHING_SENT)
        if done and edition.is_tester():
            self.notice.say(HAND_ON, "info")
        elif not done and HEROES in self.file.names:
            self.notice.say(NOTES_INSIDE if self._bundle else HEROES_INSIDE, "info")
        else:
            self.notice.hide()
        for button in self.out_buttons.values():
            button.setVisible(not done)
        self.back_button.setVisible(not done and not self._bundle)
        self.close_button.setVisible(done or bool(self._bundle))
        self.folder_button.setVisible(done)
        self.save_button.setVisible(not done)

    def _back(self) -> None:
        self.pages.setCurrentIndex(0)
        self.written.setFocus()

    # ---------------------------------------------------------------- saving it

    def save_to(self, path: Path) -> bool:
        try:
            save(self.file, path)
        except OSError as error:
            log.error("A report could not be saved: %s", type(error).__name__)
            self.notice.say("It was not saved. Try another folder.", "error")
            return False
        self.saved = path
        self._show_state()
        self.folder_button.setFocus()
        return True

    def _ask_where(self) -> None:
        places = QStandardPaths.StandardLocation
        folder = next((path for path in map(QStandardPaths.writableLocation, (
            places.DesktopLocation, places.DocumentsLocation)) if path and Path(path).is_dir()),
            str(Path.home()))
        name, _ = QFileDialog.getSaveFileName(
            self, "Save the file", str(Path(folder) / file_name(self.category, datetime.now())),
            "ZIP (*.zip)")
        if name:
            self.save_to(Path(name))

    # ---------------------------------------------------------------- leaving

    def reject(self) -> None:
        """Esc must not throw away what somebody has written."""
        if (self.written.toPlainText().strip() and self.saved is None
                and QMessageBox.question(
                    self, title(), "Close without saving? What you wrote is lost then.",
                    QMessageBox.StandardButton.Close | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Close):
            return
        self._look.stop()
        if self._writer is not None:
            self._writer.stop()
        super().reject()

    def closeEvent(self, event) -> None:
        event.ignore()  # the cross at the top asks the same
        self.reject()
