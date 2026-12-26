"""Settings: what this app is, what changed, where its data comes from and what it cannot do."""

import re
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetricsF
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget

from draftiqe7 import __version__
from draftiqe7.access.public_keys import PublicKeysError, load_public_keys
from draftiqe7.branding import PRODUCT
from draftiqe7.draft.rules import RuleSet, current_rules
from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.ui.theme import GAP

# What changed in each version, newest first. Add to the top; never rewrite what was said.
CHANGES = (
    ("0.12.3", "to try, 2026-12-26", (
        "The tester version shows the whole app in a tour over the window, with a practice draft.",
        "After each update it shows in a few steps what is new.",
    )),
    ("0.12.2", "to try, 2026-12-26", (
        "A report is one file with the whole draft: every suggestion and its reasons, places and "
        "the plan.",
        "\"Report this draft\" also works the day after.",
        "A tester version with its own guide, questions and wishes.",
    )),
    ("0.12.1", "to try, 2026-12-26", (
        "Suggestions are thought through to the end of the draft, and checked for contradictions.",
        "Whoever your team needs most is kept away from a skill that hits the front.",
        "Skills count as in World Arena: maxed and after the third awakening, for every hero.",
        "Who acts right after whom, how heroes begin, and who of theirs is usually faster.",
        "Arena: the defenders at their places, and teams chosen for Auto.",
        "The hero list shows every hero again when sorted and filtered.",
    )),
    ("0.12.0", "to try, 2026-12-25", (
        "A calm new face: Home, Heroes, Meta and Settings, and larger text everywhere.",
        "A match takes the whole window. Leave keeps it, and Home leads back to it.",
        "World Arena, Arena, Mock Battle and Practice start from one gold button.",
        "Arena: a team against any defense, a defense of your own, and your results.",
        "A startup guide with a practice draft against an invented opponent.",
        "Heroes as pictures with their gear. Meta answers who beats a hero, yours first.",
        "News from the publisher's notices, the hour of the figures, and common nicknames.",
    )),
    ("0.11.1", "to try, 2026-12-25", (
        "Skills and passives of both teams count for every pick and final ban.",
        "Ban Protection goes to the hero your team rests on, and the app says why.",
    )),
    ("0.11.0", "to try, 2026-12-25", (
        "Warfare Rules: from Champion on the match begins with its rule, and the advice follows it.",
        "Mock Battle with all Battle Rules: Standard, Round Mode, Lunatic Draft, Draft Mode and No "
        "Duplicate Classes.",
        "Your playstyle leads pre-bans, picks and bans, and the opponent's is guessed.",
        "After the bans: Team Formation and how to play it.",
        "A reason under every hero, element and class beside the search, answers for a win.",
        "Three steps to set up, speed in the roster, and what changed after an import.",
    )),
    ("0.10.0", "to try, 2026-12-25", (
        "Live mode: one step at a time, one tap for each hero, and a clear \"Ban this\".",
        "Advice for the whole team from the first pick, and never an empty list on your turn.",
        "The playstyle counts for picks and pre-bans, and the best hero to protect goes third.",
        "The import sets readiness and speeds from the gear. It can repair an earlier import.",
    )),
    ("0.9.2", "to try, 2026-12-24", (
        "Windows fit down to 640 wide, with every suggestion in view where it is high enough.",
        "New versions can be taken from a folder you name, once the owner has set up a key.",
    )),
    ("0.9.1", "to try, 2026-12-24", (
        "Resizing, changing pages and animations are much smoother.",
        "Upright monitors at 125% and half windows show everything.",
    )),
    ("0.9.0", "to try, 2026-12-24", (
        "Suggestions judge what a pick adds to the whole team, and who hurts yours.",
        "Skill texts follow the publisher's balance notices.",
        "Nicknames, initials and suggestions by keyboard in a live draft.",
        "Profiles with a roster, gear readiness, speed and playstyles.",
        "Hero data and pictures collected and kept current by the app itself.",
        "Live draft entry with the confirmed rules, results, notes and history.",
        "A library of counters and synergies that count only once you approve them.",
        "Current RTA statistics with their date and whose matches they cover.",
        "Explained pick and ban advice from your own ready heroes.",
        "Import of a Fribbels Optimizer file (tried with one real file).",
        "Backup and restore, first steps, your own pictures and this page.",
    )),
)

PRIVACY = (
    "Everything you enter stays on this PC. There is no account, no tracking and nothing is "
    "sent anywhere.",
    "The app uses the internet only to fetch hero data, pictures and statistics from the "
    "sources named here. Like any website, they see your internet address. They are told "
    "nothing about you or your heroes.",
    "A problem report and a backup are files that you save yourself. Nothing is sent for you.",
)
GAME = (
    "The app never touches Epic Seven. It does not read the screen or the game's memory, does "
    "not press anything and does not connect to the game. You enter every draft by hand.",
    "Smilegate says that programs it has not approved may be considered unauthorized. Using "
    "any companion program is your own decision.",
)
GAPS = (
    "Heroes banned for a season are not known, so they are not blocked.",
    "The opponent's speeds are never known. Your own ones only say who of yours moves first.",
    "Counters and synergies count only after review. Many heroes have none.",
    "Statistics show what others play, not what beats what. Figures of a league have no number "
    "of matches, so nobody can tell how sure they are; its pre-bans and first picks are not "
    "published.",
    "Artifacts, sets and Support Heroes are not part of the advice.",
    "What a Warfare Rule changes is derived from its words and the skill texts, not from results.",
    "When Battle Frenzy begins is known only from a table of January 2024.",
    "Draft rules are confirmed for Rank Battles in World Arena. For a Mock Battle look for "
    "\"Check in the room\".",
    "A hero and its Specialty Change version are treated as two heroes.",
    "Your gear is judged by the number of pieces and their enhancement only, not yet by how "
    "good it is for the hero.",
    "The improved skill texts after the third awakening are not collected.",
)
NO_KEYS = "Access keys are not set up yet, so the app opens without one."


def built() -> str:
    """When this program was built; a copy run from source has no such date."""
    if not getattr(sys, "frozen", False):
        return "Running from the source code."
    try:
        stamp = Path(sys.executable).stat().st_mtime
    except OSError:
        return "The date of this build is unknown."
    return f"Built on {datetime.fromtimestamp(stamp):%Y-%m-%d}."


def _keys_set_up() -> bool:
    try:
        return bool(load_public_keys())
    except PublicKeysError:
        return True


def gaps() -> tuple[str, ...]:
    return GAPS if _keys_set_up() else (*GAPS, NO_KEYS)


def rules_words(rules: RuleSet) -> str:
    """Which draft rules are used, and what happens at a step against them."""
    confirmed = {rule.enforced for rule in rules.rules.values() if rule.value is not None}
    return f"Draft rules of {rules.version}. " + (
        "Confirmed in the game: a step against them is refused." if confirmed == {True} else
        "Not confirmed in the game yet: a step against them is marked, not refused."
        if confirmed == {False} else
        "A step against a rule confirmed in the game is refused; against the others it is only "
        "marked.")


def credits(catalog: HeroCatalog, book: KnowledgeBook) -> tuple[str, ...]:
    """Every source of what is on the screen, with the credit each one asks for."""
    lines = ["Epic Seven, its heroes, names, texts and pictures belong to Smilegate. This app "
             "is private and has no connection with Smilegate."]
    if catalog.sources:
        lines.append(f"Hero data and pictures (version {catalog.data_version}):")
        lines += [f"{source.name}: {source.attribution}" for source in catalog.sources]
    else:
        lines.append("Hero data: none is installed yet.")
    lines.append("Statistics: e7meta (matches of top players) and Smilegate's official Hero "
                 "Analysis (each league).")
    lines.append(f"{rules_words(current_rules())} From Smilegate's notices and in-game Help, "
                 "checked by the owner in the game.")
    hosts = sorted({found[1].removeprefix("www.") for entry in book.entries
                    for source in entry.sources
                    if (found := re.match(r"https://([^/?#]+)", source.url))})
    if hosts:
        lines.append("Counters and synergies are our own texts. Their sources are linked in "
                     f"the Library: {', '.join(hosts)}.")
    lines.append("Built with Python, Qt for Python (PySide6, LGPL), SQLite and the "
                 "cryptography library.")
    return tuple(lines)


class _Block(QFrame):
    def __init__(self, title: str) -> None:
        super().__init__(objectName="panel")
        self.setAccessibleName(title)
        column = QVBoxLayout(self)
        column.setContentsMargins(14, 10, 14, 12)
        column.setSpacing(6)
        heading = QLabel(title, objectName="dialogTitle")
        heading.setWordWrap(True)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.TextFormat.PlainText)  # credits come from data files
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.text.setMinimumWidth(1)
        column.addWidget(heading)
        column.addWidget(self.text)
        column.addStretch()

    def show_lines(self, lines: tuple[str, ...]) -> None:
        self.text.setText("\n\n".join(lines))


class AboutSection(QWidget):
    def __init__(self, catalog: Callable[[], HeroCatalog], book: Callable[[], KnowledgeBook],
                 parent=None) -> None:
        super().__init__(parent)
        self._catalog, self._book = catalog, book
        self.blocks = {title: _Block(title) for title in (
            "Version", "What changed", "Privacy", "The game", "Sources and credits",
            "Known gaps")}
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(GAP)
        self._columns = 0
        self._arrange()
        self.refresh()

    def refresh(self) -> None:
        self.blocks["Version"].show_lines(
            (f"{PRODUCT} {__version__}. {built()}", "Created and developed by Abmos."))
        self.blocks["What changed"].show_lines(tuple(
            "\n".join([f"Version {version} ({when})", *(f"• {line}" for line in lines)])
            for version, when, lines in CHANGES))
        self.blocks["Privacy"].show_lines(PRIVACY)
        self.blocks["The game"].show_lines(GAME)
        self.blocks["Sources and credits"].show_lines(credits(self._catalog(), self._book()))
        self.blocks["Known gaps"].show_lines(tuple(f"• {line}" for line in gaps()))

    def _arrange(self) -> None:
        em = QFontMetricsF(self.font()).horizontalAdvance("0")
        columns = 2 if self.width() >= 120 * em else 1
        if columns == self._columns:
            return
        self._columns = columns
        for number, block in enumerate(self.blocks.values()):
            self._grid.removeWidget(block)
            self._grid.addWidget(block, number // columns, number % columns)
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(1, 1 if columns == 2 else 0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()
