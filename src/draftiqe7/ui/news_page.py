"""News: the publisher's notices as far as they concern a player, and new versions of the app.

It reads the answer of Steam's news service that the hero data's update already keeps on this
PC, so it asks nobody and works offline. What it shows is the app's own reading
(ingest/news.py): a title, a day, a few facts and a button that opens the notice.
"""

import json
import sqlite3
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.ui.controls import Button, Empty, Notice
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import COLOURS, PAGE
from draftiqe7.ui.updates_section import Flow
from draftiqe7.updates import news

NEWEST, SEEN = "news_newest", "news_seen"  # settings: what there is, and what was looked at
APP, APP_SEEN = "news_app", "news_app_seen"  # the same for a new version of the app
STALE = timedelta(days=2)  # Steam is asked daily while the app runs
FIRST, MORE = 20, 30  # notices built at once, and with each "Show older"
TWO_COLUMNS = 1500  # pixels of width
COLUMN = 900  # the widest a card is read comfortably
NARROW = 760
MOST_NAMES = 12  # of heroes written out in a line
MOST_LINE = 60  # characters of a title in the line for Home


def latest(settings) -> str:
    """One short line for Home while something is new since News was last opened, else
    empty. Reads only what the page has noted, so it is instant and never fails."""
    try:
        app = _stored(settings, APP)
        if app and app.get("version") != settings.get(APP_SEEN):
            return str(app.get("line", ""))[:200]
        newest = _stored(settings, NEWEST)
        if newest and int(newest["posted"]) > int(settings.get(SEEN) or 0):
            return str(newest["line"])[:200]
    except (sqlite3.Error, KeyError, TypeError, ValueError, OverflowError):
        return ""
    return ""


def _stored(settings, name: str) -> dict:
    found = json.loads(settings.get(name) or "{}")
    return found if isinstance(found, dict) else {}


def _day(moment) -> str:
    return f"{moment.day} {moment:%b %Y}"


def _text(words: str = "", name: str = "") -> QLabel:
    """Plain text from outside: never read as markup, and never a reason to be wide."""
    label = QLabel(words)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    if name:
        label.setObjectName(name)
    return label


def _gold(words: str) -> QLabel:
    label = _text(words)
    label.setStyleSheet(f"color: {COLOURS['accent']}; font-weight: 700;")
    return label


class _Face(QWidget):
    """One hero, large, with the name below."""

    def __init__(self, hero: Hero, pictures: HeroPictures, size: int) -> None:
        super().__init__()
        self.setAccessibleName(hero.name)
        self.setToolTip(hero.name)
        picture = QLabel()
        picture.setPixmap(pictures.icon(hero).pixmap(QSize(size, size)))
        picture.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        picture.setFixedHeight(size)
        name = QLabel(hero.name)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setWordWrap(True)
        name.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(3)
        column.addWidget(picture)
        column.addWidget(name)
        width = size + 30
        name.setFixedWidth(width)
        name.ensurePolished()  # the height depends on the text size the style gives
        name.setFixedHeight(name.heightForWidth(width))
        self.setFixedSize(width, size + 3 + name.height())


class NewsPage(QWidget):
    def __init__(
        self,
        directory: Path,
        profiles,  # ProfileRepository
        catalog: HeroCatalog,
        pictures: HeroPictures,
        settings,  # get(key) and set(key, value)
        app_update=None,  # AppUpdate, or None where there is none
        *,
        now: Callable[[], datetime] = lambda: datetime.now().astimezone(),
        open_address: Callable[[str], object] | None = None,
    ) -> None:
        super().__init__()
        self._kept = news.KeptNotices(directory, now)
        self._profiles, self._settings, self._app_update = profiles, settings, app_update
        self._heroes = {hero.id: hero for hero in catalog.heroes}
        self._names = {news.key(hero.name): hero.id for hero in catalog.heroes}
        self._pictures, self._now = pictures, now
        self._open = open_address or (
            lambda address: QDesktopServices.openUrl(
                QUrl(address, QUrl.ParsingMode.StrictMode)))
        self._content: bytes | None = None
        self._posts: list[news.Post] = []
        self._matters: dict[news.Post, news.Matters] = {}
        self._unreadable = False
        self._owned: frozenset[str] = frozenset()
        self._profile_id: int | None = None
        self._shown = FIRST
        self._since = 0  # what was posted after this is marked as new
        self._built: tuple | None = None  # what the cards on the screen were made from
        self.cards: list[QFrame] = []

        self.title = QLabel("News", objectName="dialogTitle")
        self.looked = _text(name="muted")
        self.app_line = Notice()
        self.stale = Notice()
        self.empty = Empty("report")
        self.more = Button("Show older")
        self.more.clicked.connect(self._show_more)
        self._everything = False  # also events, maintenance and the like
        self.others = Button("")
        self.others.clicked.connect(self._show_others)

        self._body = QWidget(objectName="scrollBody")
        self._grid = QGridLayout()
        self._grid.setSpacing(12)
        inner = QVBoxLayout(self._body)
        inner.setContentsMargins(0, 0, 8, 12)
        inner.setSpacing(12)
        inner.addLayout(self._grid)
        inner.addWidget(self.more, 0, Qt.AlignmentFlag.AlignHCenter)
        inner.addWidget(self.others, 0, Qt.AlignmentFlag.AlignHCenter)
        inner.addStretch()
        self.area = QScrollArea(widgetResizable=True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.area.setAccessibleName("Notices")
        self.area.setWidget(self._body)

        # The header and the cards share one column in the middle of a wide window.
        self._column = QWidget()
        column = QVBoxLayout(self._column)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        for part in (self.title, self.looked, self.app_line, self.stale):
            column.addWidget(part)
        column.addWidget(self.area, 1)
        column.addWidget(self.empty, 1)
        row = QHBoxLayout(self)
        row.setContentsMargins(*PAGE)
        row.addStretch()
        row.addWidget(self._column, 1000)
        row.addStretch()

        if app_update is not None:
            app_update.changed.connect(self.refresh)
        self.refresh()

    # For the window

    def load(self, profile_id: int):
        return self._profiles.roster(profile_id)

    def show_profile(self, profile_id: int, loaded=None) -> None:
        roster = self.load(profile_id) if loaded is None else loaded
        self._profile_id, self._owned = profile_id, frozenset(roster)
        self.refresh()

    def refresh(self) -> None:
        """Read what is kept on this PC again. Also to be called after an update."""
        content = self._kept.content()
        if content != self._content:
            self._content, self._posts, self._matters = content, [], {}
            self._unreadable = False
            if content is not None:
                try:
                    self._posts = news.read_posts(content)
                except news.NoticeError:
                    self._unreadable = True
        self._note_newest()
        self._note_app()
        if self.isVisible():
            self._render()
            self._mark_seen()

    # What the player has seen

    def _seen(self) -> int:
        try:
            return int(self._settings.get(SEEN) or 0)
        except (sqlite3.Error, ValueError):
            return 0

    def _write(self, name: str, value: str) -> None:
        try:
            if self._settings.get(name) != value:
                self._settings.set(name, value)
        except sqlite3.Error:
            pass  # only the line on Home stays as it was

    def _mark_seen(self) -> None:
        if self._posts:
            self._write(SEEN, str(max(self._seen(), self._posts[0].posted)))
        if self._offer() is not None:
            self._write(APP_SEEN, self._offer().version)

    def _of(self, post: news.Post) -> news.Matters:
        if post not in self._matters:
            self._matters[post] = news.matters(post, self._names)
        return self._matters[post]

    def _listed(self) -> list[news.Post]:
        """What concerns a player comes first: changed and new heroes, seasons, Warfare Rules.
        Events and maintenance wait behind a button, unless there is nothing else."""
        if self._everything:
            return self._posts
        return [post for post in self._posts if self._of(post).anything] or self._posts

    def _show_others(self) -> None:
        self._everything, self._shown = not self._everything, FIRST
        self._render()
        self.area.verticalScrollBar().setValue(0)
        self.others.setFocus()

    def _note_newest(self) -> None:
        """The line for Home: heroes of the player that changed say the most. An event or a
        maintenance is not worth a line there."""
        newest = next((post for post in self._posts if self._of(post).anything), None)
        if newest is None:
            return
        seen = self._seen()
        line = (f"New notice of {newest.day.day} {newest.day:%b}: "
                f"{news.plain(newest.title, MOST_LINE)}")
        for post in self._posts[:5]:
            if post.posted <= seen:
                break
            yours = self._owned.intersection(self._of(post).changed)
            if yours:
                many = "hero" if len(yours) == 1 else "heroes"
                line = f"{len(yours)} {many} of yours changed ({post.day.day} {post.day:%b})"
                break
        self._write(NEWEST, json.dumps({"posted": newest.posted, "line": line}))

    def _offer(self):
        service = self._app_update
        return service.offer if service is not None and service.offered else None

    def _note_app(self) -> None:
        offer = self._offer()
        if offer is None:
            self.app_line.hide()
            self._write(APP, "{}")
            return
        line = f"DRAFTIQ {offer.version} is ready."
        self.app_line.say(f"DRAFTIQ {offer.version} of {_day(offer.day)} is ready. Update now "
                          "is in the strip above.", "info")
        self._write(APP, json.dumps({"version": offer.version, "line": line}))

    # On the screen

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._since = self._seen()
        self._shown, self._everything = FIRST, False
        self.refresh()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.isVisible():
            self._render()

    def _show_more(self) -> None:
        first_new = self._shown
        self._shown += MORE
        self._render()
        if first_new < len(self.cards):  # the keyboard goes on where the new ones begin
            button = self.cards[first_new].findChild(Button)
            (button or self.area).setFocus()

    def _state(self) -> tuple[str, str] | None:
        """What to say when there is no notice to show."""
        if self._unreadable:
            return ("The notices cannot be read",
                    "Steam has changed their form. A newer version of the app may read them.")
        if self._content is None:
            return ("Nothing read yet",
                    "The notices come with the hero data. Look under Settings, Updates.")
        if not self._posts:
            return ("No notices", "The publisher has posted nothing that can be shown.")
        return None

    def _say_looked(self) -> None:
        age = self._kept.age()
        if age is None:
            self.looked.hide()
            self.stale.hide()
            return
        at = self._now() - age
        self.looked.setText(f"Last looked: {_day(at)}, {at:%H:%M}")
        self.looked.show()
        if age > STALE:
            self.stale.say(f"Not looked for {age.days} days, so newer notices may be missing. "
                           "The app looks again when it is online.", "warning")
        else:
            self.stale.hide()

    def _render(self) -> None:
        self._say_looked()
        state = self._state()
        self.empty.setVisible(state is not None)
        self.area.setVisible(state is None)
        if state:
            self.empty.say(*state)
            return
        columns = 2 if self.width() >= TWO_COLUMNS else 1
        narrow = self.width() < NARROW
        self._column.setMaximumWidth(COLUMN * columns)
        face = 56 if narrow else 80 if columns == 2 else 72
        age = self._kept.age()
        read = self._now() - age if age is not None else None
        listed = self._listed()
        made = (self._content, self._shown, self._everything, columns, narrow, face, self._since, self._owned,
                read and read.date())
        if made == self._built:
            return
        self._built = made
        for card in self.cards:
            self._grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.cards = [self._card(post, face, narrow, read) for post in listed[:self._shown]]
        for column in range(2):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)
        for place, card in enumerate(self.cards):
            self._grid.addWidget(card, *divmod(place, columns), Qt.AlignmentFlag.AlignTop)
        older = len(listed) - len(self.cards)
        self.more.setVisible(older > 0)
        self.more.setText(f"Show older ({older})")
        rest = len(self._posts) - len(listed)
        self.others.setVisible(rest > 0 or self._everything)
        self.others.setText("Only what concerns your drafts" if self._everything else
                            f"Events, maintenance and others ({rest})")

    def _faces(self, heroes: list[Hero], size: int) -> QWidget:
        row = QWidget()
        flow = Flow(10)
        flow.setContentsMargins(0, 0, 0, 0)
        for hero in heroes:
            flow.addWidget(_Face(hero, self._pictures, size))
        row.setLayout(flow)
        return row

    def _named(self, ids: list[str]) -> str:
        names = [self._heroes[hero].name for hero in ids]
        more = len(names) - MOST_NAMES
        return ", ".join(names[:MOST_NAMES]) + (f" and {more} more" if more > 0 else "")

    def _card(self, post: news.Post, face: int, narrow: bool,
              read: datetime | None) -> QFrame:
        card = QFrame(objectName="panel")
        column = QVBoxLayout(card)
        column.setContentsMargins(14, 10, 14, 12)
        column.setSpacing(6)
        about = " · ".join(filter(None, (  # the full address is in the tooltip
            _day(post.day), "Publisher's notice on Steam", f"read {read.day} {read:%b}" if read else "")))
        caption = (_gold(f"New · {about}") if 0 < self._since < post.posted
                   else _text(about, "muted"))
        caption.setToolTip(post.address)
        caption.setAccessibleDescription(post.address)
        column.addWidget(caption)
        title = _text(post.title)
        title.setStyleSheet("font-weight: 700;")
        head = QBoxLayout(QBoxLayout.Direction.TopToBottom if narrow
                          else QBoxLayout.Direction.LeftToRight)
        head.addWidget(title, 1)
        if post.address:
            button = Button("Open notice")
            button.setAccessibleName(f"Open notice: {post.title}")
            button.setToolTip(post.address)
            button.clicked.connect(lambda _=False, address=post.address: self._open(address))
            head.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        column.addLayout(head)
        said = self._of(post)

        yours = [hero for hero in said.changed if hero in self._owned]
        others = [hero for hero in said.changed if hero not in self._owned]
        if yours:
            column.addWidget(_gold("Heroes of yours that changed"))
            column.addWidget(self._faces([self._heroes[hero] for hero in yours], face))
        if others:
            column.addWidget(_text(
                f"{'Also changed' if yours else 'Heroes changed'}: {self._named(others)}"))
        if said.other_changes:
            column.addWidget(_text("Artifacts or effects changed too."
                                   if said.changed else "Artifacts or effects changed."))
        if said.new_heroes:
            label = "New hero" if len(said.new_heroes) == 1 else "New heroes"
            column.addWidget(_text(f"{label}: {', '.join(said.new_heroes)}"))
            known = [self._heroes[found] for name in said.new_heroes
                     if (found := self._names.get(news.key(name)))]
            if known:
                column.addWidget(self._faces(known, face))
        for season in said.seasons:
            column.addWidget(_text(f"New season: {season}"))
        if said.rules:
            column.addWidget(_text(f"Warfare Rules: {', '.join(said.rules)}"))
        if said.rules_from:
            column.addWidget(_text(f"New Warfare Rules are announced for "
                                   f"{_day(said.rules_from)}."))
        if said.unread:
            column.addWidget(_text("The app cannot read all of this notice. Please open it."))

        return card
