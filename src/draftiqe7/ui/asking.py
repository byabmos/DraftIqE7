"""One short question at a time: a tap is the answer, words are optional, all can be skipped."""

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCompleter,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.asking.after import Ask
from draftiqe7.asking.told import LONGEST, Reply
from draftiqe7.coach.model import Spot
from draftiqe7.ui.controls import Button
from draftiqe7.ui.fight_view import SPOT_WORDS
from draftiqe7.ui.library_parts import row_of, wrapped
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.theme import LARGE_TEXT, is_large
from draftiqe7.ui.welcome import scrolled

_FACE, _SMALL, _LARGE = 44, 30, 96
_ROUND = (10, 6, 10, 8)  # the room inside the small window of "Why?"


class Faces:
    """How a hero is shown here: `icon(hero id)` or None, and `name(hero id)`. `everybody`:
    names and ids for the search."""

    def __init__(self, pictures, heroes: Callable[[str], object], name: Callable[[str], str],
                 everybody: Callable[[], dict[str, str]]) -> None:
        self._pictures, self._heroes = pictures, heroes
        self.name, self.everybody = name, everybody

    def button(self, hero: str, size: int = _FACE) -> Button:
        found = self._heroes(hero)
        made = (Button(self._pictures.icon(found), self.name(hero)) if found is not None
                else Button(self.name(hero)))
        made.setIconSize(QSize(size, size))
        return made


    def portrait(self, hero: str) -> QWidget:
        """Only to look at, with the name below."""
        holder, found = QWidget(), self._heroes(hero)
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        face, said = QLabel(), QLabel(self.name(hero))
        if found is not None:
            face.setPixmap(self._pictures.icon(found).pixmap(QSize(_LARGE, _LARGE)))
        for part in (face, said):
            part.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(part)
        holder.setMinimumWidth(_LARGE + 24)
        return holder


class QuestionCard(QFrame):
    """Shows one `Ask` after another and says what was answered. It keeps nothing itself."""

    answered = Signal(str, object)  # the id of the question, and the Reply
    enough = Signal()
    finished = Signal()  # there are no more

    def __init__(self, faces: Faces, last: str = "Enough for today", large: bool = False
                 ) -> None:
        """`last`: the button that ends it, if there is one. `large`: with room to show the
        heroes a question is about."""
        super().__init__(objectName="panel")
        self.setAccessibleName("A question about this draft" if last else "A question for you")
        self._large = large
        self._faces = faces
        self.asks: list[Ask] = []
        self.ask: Ask | None = None
        self._before: tuple[Ask, Reply] | None = None  # to add a word to it
        self._reply: Reply | None = None  # of a question that is looked at again
        self._places: list[tuple[str, str]] = []
        self._moving: int | None = None
        self.buttons: dict[str, Button] = {}  # by the key of the answer or the hero
        self.count = QLabel(objectName="caption")
        self.text = wrapped(name="sectionTitle")
        self._holder = QVBoxLayout()
        self._holder.setSpacing(8)
        self._body: QWidget | None = None
        self.words = QLineEdit()
        self.words.setMaxLength(LONGEST)
        self.words.returnPressed.connect(self._say_words)
        self.words.textChanged.connect(lambda _: self._allow())
        self.next_button = Button("Next")
        self.next_button.clicked.connect(self._say_words)
        self.skip_button = Button("Skip")
        self.skip_button.clicked.connect(lambda: self._give(Reply(skipped=True)))
        self.enough_button = Button(last)
        self.enough_button.clicked.connect(self.enough)
        self.again_button = Button("Add a few words to the last answer", objectName="link")
        self.again_button.clicked.connect(self._again)
        said = QHBoxLayout()
        said.addWidget(self.words, 1)
        said.addWidget(self.next_button)
        body = QWidget()
        inside = QVBoxLayout(body)
        inside.setContentsMargins(0, 0, 4, 0)
        inside.setSpacing(10)
        inside.addWidget(self.text)
        inside.addLayout(self._holder)
        inside.addLayout(said)
        inside.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 12, 10)
        layout.setSpacing(6)
        layout.addWidget(self.count)
        layout.addWidget(scrolled(body), 1)
        layout.addWidget(row_of(self.skip_button, *([self.enough_button] if last else []),
                                self.again_button))
        for button in (self.next_button, self.skip_button, self.enough_button,
                       self.again_button):
            button.setAutoDefault(False)

    # Showing

    def show_asks(self, asks: list[Ask], first: bool = False) -> None:
        """Those that are still open. The one on the screen stays if it is among them, unless
        the first of these is wanted."""
        self.asks = asks
        if self._reply is not None and not first:
            return  # words are being added to an earlier one
        if first:
            self._before = None
        wanted = asks[0] if first and asks else next((one for one in asks if self.ask and one.id == self.ask.id),
                      asks[0] if asks else None)
        if wanted != self.ask or wanted is None:
            self._show(wanted)
        self._say_count()

    def _say_count(self) -> None:
        many = len(self.asks)
        self.count.setText("ONE MORE QUESTION" if many == 1 else f"{many} SHORT QUESTIONS")
        self.count.setVisible(not self._large)  # there the page itself counts them

    def _show(self, ask: Ask | None, reply: Reply | None = None) -> None:
        self.ask, self._reply, self._moving = ask, reply, None
        if ask is None:
            return
        self.text.setText(ask.text)
        self._places = list(reply.places if reply and reply.places else ask.places)
        self._fill(ask)
        self.words.setText(reply.words if reply else "")
        self.words.setPlaceholderText(ask.hint)
        self.words.setAccessibleName(ask.hint)
        self.again_button.setVisible(self._before is not None and reply is None)
        if reply is not None and (chosen := self.buttons.get(reply.choice or reply.hero)):
            chosen.setCheckable(True)
            chosen.setChecked(True)
        self._allow()
        reveal(self, slide=4)

    def _fill(self, ask: Ask, whom: tuple[str, ...] = (), choice: str = "") -> None:
        """The answers; or, with `whom`, the heroes the chosen answer is about."""
        self.buttons = {}
        parts: list[QWidget] = []
        if whom:
            parts.append(wrapped("Whom?", "muted"))
            parts.append(row_of(*(self._hero(hero, Reply(choice, hero)) for hero in whom)))
        else:
            if self._large and ask.faces:
                parts.append(row_of(*(self._faces.portrait(hero) for hero in ask.faces)))
            if ask.places:
                parts.append(wrapped("If not: tap two heroes to change their places.", "muted"))
                parts.append(self._places_row())
            choices = []
            for key, words in ask.choices:
                button = Button(words)
                button.clicked.connect(lambda _=False, k=key: self._choose(k))
                self.buttons[key] = button
                choices.append(button)
            if len(max((words for _, words in ask.choices), key=len, default="")) > 60:
                parts += [self._line(key, words) for key, words in ask.choices]
            elif choices:
                parts.append(row_of(*choices))
            if ask.heroes:
                parts.append(row_of(*(self._hero(hero, Reply(hero=hero)) for hero in ask.heroes)))
            if ask.search:
                parts.append(self._search())
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        for part in parts:
            layout.addWidget(part)
        if self._body is not None:
            self._holder.removeWidget(self._body)
            self._body.hide()
            self._body.deleteLater()
        self._body = body
        self._holder.addWidget(body)

    def _line(self, key: str, words: str) -> QWidget:
        """A sentence of the plan can be long: a small button, and the words beside it."""
        self.buttons.pop(key).deleteLater()
        short = key == "fine"
        button = Button(words if short else "This")
        button.setAccessibleName(words)
        button.clicked.connect(lambda: self._choose(key))
        self.buttons[key] = button
        if short:
            return row_of(button)
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(button)
        row.addWidget(wrapped(words), 1)
        return holder

    def _hero(self, hero: str, reply: Reply) -> Button:
        button = self._faces.button(hero)
        button.clicked.connect(lambda: self._give(reply))
        self.buttons[hero] = button
        return button

    def _places_row(self) -> QWidget:
        self._spots: list[Button] = []
        for number, (spot, hero) in enumerate(self._places):
            button = self._faces.button(hero)
            button.setText(f"{SPOT_WORDS[Spot(spot)]}: {self._faces.name(hero)}")
            button.setCheckable(True)
            button.setChecked(number == self._moving)
            button.clicked.connect(lambda _=False, n=number: self._move(n))
            self._spots.append(button)
        self.buttons["like this"] = done = Button("Like this")
        done.clicked.connect(lambda: self._give(Reply(places=tuple(self._places))))
        done.setVisible(tuple(self._places) != self.ask.places)
        return row_of(*self._spots, done)

    def _search(self) -> QWidget:
        field, everybody = QLineEdit(placeholderText="Type a hero's name"), self._faces.everybody()
        names = {name.casefold(): hero for name, hero in everybody.items()}
        completer = QCompleter(sorted(everybody), field)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        field.setCompleter(completer)
        field.setAccessibleName("The hero who was missing")

        def take(text: str = "") -> None:
            hero = names.get((text or field.text()).strip().casefold())
            if hero is not None:
                self._give(Reply(hero=hero))

        completer.activated.connect(lambda text: QTimer.singleShot(0, field, lambda: take(text)))
        field.returnPressed.connect(take)
        self.search = field
        return field

    # Answering

    def _move(self, number: int) -> None:
        if self._moving is None or self._moving == number:
            self._moving = number if self._moving is None else None
        else:
            one, other = self._places[self._moving], self._places[number]
            self._places[self._moving] = one[0], other[1]
            self._places[number] = other[0], one[1]
            self._moving = None
        self._fill(self.ask)

    def _choose(self, key: str) -> None:
        whom = self.ask.then.get(key, ())
        if len(whom) > 1:
            self._fill(self.ask, whom, key)
        else:
            self._give(Reply(key, whom[0] if whom else ""))

    def _allow(self) -> None:
        self.next_button.setVisible(self._reply is not None or bool(self.words.text().strip()))

    def _say_words(self) -> None:
        """Only words, or words for what was tapped before."""
        words = self.words.text().strip()
        if self._reply is not None:
            self._give(replace(self._reply, words=words, skipped=False))
        elif words:
            self._give(Reply())

    def _give(self, reply: Reply) -> None:
        """The answer. Words that stand there already go along; then the next question."""
        ask, words = self.ask, self.words.text().strip()
        if ask is None:
            return
        if words and not reply.skipped:
            reply = replace(reply, words=words)
        self._before = None if reply.skipped or reply.words else (ask, reply)
        self.asks = [one for one in self.asks if one.id != ask.id]
        self._reply = None
        self.answered.emit(ask.id, reply)
        if self.ask is ask:  # whoever listened may have shown the next one already
            self._show(self.asks[0] if self.asks else None)
        self._say_count()
        if self.ask is None:
            self._before = None
            self.finished.emit()

    def _again(self) -> None:
        if self._before is not None:
            ask, reply = self._before
            self._before = None
            self._show(ask, reply)
            self.words.setFocus()


class WhyPanel(QFrame):
    """The same answers during the draft, once somebody has tapped "Why?". It lies over the
    teams, never over what the next step needs, and goes as soon as the draft goes on."""

    answered = Signal(str, object)

    def __init__(self, faces: Faces, parent: QWidget) -> None:
        super().__init__(parent, objectName="panel")
        self.setAutoFillBackground(True)
        self._faces = faces
        self.ask: Ask | None = None
        self.buttons: dict[str, Button] = {}
        self._most = 9999
        self._area: QScrollArea | None = None
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(*_ROUND)
        self.hide()

    def open(self, ask: Ask, width: int, most: int) -> None:
        """No higher than `most`; what does not fit then is scrolled."""
        self.ask, self._most = ask, most
        self._fill(ask.text, {
            key: (Button(words), ask.then.get(key, ()), key) for key, words in ask.choices})
        self._fit(width)
        self.show()
        self.raise_()

    def _fill(self, text: str, answers: dict) -> None:
        if self._area is not None:
            self._layout.removeWidget(self._area)
            self._area.hide()
            self._area.deleteLater()
        self.buttons = {}
        close = Button("Later")
        close.clicked.connect(self.hide)
        for key, (button, whom, choice) in answers.items():
            button.clicked.connect(lambda _=False, k=key, w=whom, c=choice: self._tap(k, w, c))
            self.buttons[key] = button
        for button in (*self.buttons.values(), close):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # the search field keeps the keys
            button.setStyleSheet("padding: 4px 9px;")  # little room, and not for long
        body = QWidget()
        inside = QVBoxLayout(body)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(5)
        inside.addWidget(wrapped(text, "lineTitle"))
        inside.addWidget(row_of(*self.buttons.values(), close, gap=4))
        self._area = scrolled(body)
        self._layout.addWidget(self._area)
        self._area.show()  # else a part added to an open window counts as empty until later

    def _tap(self, key: str, whom: tuple[str, ...], choice: str) -> None:
        if len(whom) > 1:
            width = self.width()
            self._fill("Whom?", {hero: (self._faces.button(hero, _SMALL), (), choice)
                                 for hero in whom})
            self._fit(width)
            return
        hero = key if key != choice else whom[0] if whom else ""
        ask, self.ask = self.ask, None
        self.hide()
        self.answered.emit(ask.id, Reply(choice, hero))

    def _fit(self, width: int) -> None:
        left, top, right, bottom = _ROUND
        body = self._area.widget()
        for part in body.findChildren(QWidget):
            part.ensurePolished()  # the size of its letters is only known then
        body.layout().invalidate()
        needed = max(body.layout().totalHeightForWidth(width - left - right - 4),
                     body.layout().totalMinimumSize().height())
        self.setFixedSize(width, min(needed + top + bottom + 4, self._most))

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange and self.isVisible():
            self._fit(self.width())


class AskDialog(QDialog):
    """All questions about an earlier draft, for whoever wants to say more."""

    def __init__(self, faces: Faces, about: str, asks: list[Ask],
                 keep: Callable[[str, Reply], object], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Questions about this draft")
        self.card = QuestionCard(faces, "Close")
        self.card.answered.connect(keep)
        self.card.enough.connect(self.accept)
        self.card.finished.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.addWidget(QLabel("What do you say?", objectName="dialogTitle"))
        layout.addWidget(wrapped(about, "muted"))
        layout.addWidget(self.card, 1)
        around = parent.window().size() if parent is not None else QSize(800, 620)
        if is_large(around.width(), around.height()):
            self.setStyleSheet(LARGE_TEXT)
        self.resize(max(420, min(around.width() - 40, 860)),
                    max(400, min(around.height() - 60, 640)))
        self.card.show_asks(asks)
