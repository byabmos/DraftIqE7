"""The rules a player should know, in short: Warfare Rules and how a battle goes on.

The Warfare Rules are the season's own list from this PC. The battle rules are our own
words; docs/battle_rules.md has every source, with its date and how sure it is.
"""

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QTabWidget, QTextBrowser, QVBoxLayout

from draftiqe7.draft.warfare import RuleList
from draftiqe7.ui.controls import Button
from draftiqe7.ui.theme import COLOURS

# (heading, sentences, how sure and since when)
BATTLE = (
    ("Battle Frenzy", (
        "Only in World Arena, for every hero on both teams.",
        "The longer a battle lasts, the more damage everybody deals, while maximum Health, "
        "healing and barriers shrink. A team that rests on healing has to win before that."),
     "As published in January 2024: it begins to count at turn 26 (+10% Attack, −10% healing "
     "and barriers) and ends at turn 52 (+100% Attack, −70% healing, −90% barriers). Not "
     "confirmed for today."),
    ("Who moves first", (
        "Everybody starts with 0 to 5% Combat Readiness by chance. After that Speed decides.",
        "A hero is certainly first only with about 5% more Speed: 250 beats 237, but not "
        "always 240."),
     "From the game's guide."),
    ("Elements", (
        "Fire beats Earth, Earth beats Ice, Ice beats Fire. Light and Dark beat each other.",
        "Aether beats Light and Dark, and loses to Fire, Ice and Earth.",
        "With the stronger element: more damage and more critical hits. With the weaker one half "
        "the hits miss, and a miss places no debuff."),
     "From the game's guide; Aether from the publisher's notice of December 2026."),
    ("Debuffs", (
        "Effectiveness raises the chance, Effect Resistance lowers it. It is never above 85%.",),
     "From the game's guide."),
    ("Ban Protection", ("The hero in the third slot cannot be banned.",),
     "From the game's help. Not in Arena."),
    ("Team Formation", (
        "After the bans you place your four heroes, within a time limit.",
        "In World Arena everybody taps their target, so the front protects nobody by itself. "
        "Some skills name the front or the back row, and there the place counts."),
     "From the game's help and the skill texts."),
    ("Protector's Punishment", (
        "Only in Arena, and only for the attacking team: in a long battle it takes more and more "
        "damage, past every barrier.",),
     "From the game's help. By one site without a date it begins at turn 16."),
)


def _page(blocks: list[tuple[str, tuple[str, ...], str]]) -> str:
    accent, muted = COLOURS["accent"], COLOURS["muted"]
    return "".join(
        f"<p style='margin:14px 0 2px 0; color:{accent}; font-size:large; font-weight:600'>"
        f"{escape(title)}</p>"
        + "".join(f"<p style='margin:2px 0'>{escape(line)}</p>" for line in lines)
        + (f"<p style='margin:2px 0; color:{muted}'>{escape(sure)}</p>" if sure else "")
        for title, lines, sure in blocks)


def warfare_text(listed: RuleList) -> str:
    """The season's rules, or why they are not known."""
    first = ("Warfare Rules", (
        "One of them, by chance, holds for a match in World Arena if both players are in "
        "Champion or above. The game shows it before the pre-bans.",
        "In a Mock Battle they can be switched on or off."), "")
    season = f"{listed.season}: " if listed.season else ""
    since = (f"In force since {listed.since:%Y-%m-%d}, by the publisher's notice."
             if listed.since and listed.known else "")
    rules = [(f"{season}{rule.name}", (rule.wording,), "") for rule in listed.rules]
    said = listed.doubt or listed.unknown
    last = [("", (said,), "")] if said else []
    return _page([first, *rules, *last]) + (
        f"<p style='color:{COLOURS['muted']}'>{escape(since)}</p>" if since else "")


class RulesDialog(QDialog):
    def __init__(self, listed: RuleList, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Rules")
        self.warfare, self.battle = QTextBrowser(), QTextBrowser()
        self.warfare.setHtml(warfare_text(listed))
        self.battle.setHtml(_page(list(BATTLE)))
        self.pages = QTabWidget()
        for page, name in ((self.battle, "Battle"), (self.warfare, "Warfare Rules")):
            page.setAccessibleName(name)
            page.setFrameShape(QTextBrowser.Shape.NoFrame)
            page.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                         | Qt.TextInteractionFlag.TextSelectableByKeyboard)
            self.pages.addTab(page, name)
        close = Button("Close", objectName="primary")
        close.clicked.connect(self.accept)
        below = QHBoxLayout()
        below.addStretch()
        below.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addWidget(self.pages, 1)
        layout.addLayout(below)
        room = (parent.window().size() if parent is not None else self.size())
        self.resize(min(680, max(420, room.width() - 60)), min(860, max(420, room.height() - 80)))
