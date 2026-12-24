"""Carrying over what the player sees when new hero data gives a screen new content.

The roster and the draft are built once from the hero data. With new data the window makes
them again, which leaves nothing old behind, and puts everything back that is not stored:
typed searches, filters, the open hero and an unsaved note.

A screen may bring its own methods `state()` and `restore(state)` instead.
"""

from PySide6.QtWidgets import QComboBox, QWidget

from draftiqe7.ui.draft_page import DraftPage
from draftiqe7.ui.roster_page import RosterPage


def _choose(box: QComboBox, value: object) -> None:
    """The same choice again, if it still exists."""
    place = next((n for n in range(box.count()) if box.itemData(n) == value), 0)
    box.setCurrentIndex(place)


def _roster(page: RosterPage) -> dict:
    return {
        "search": page.search.text(), "cursor": page.search.cursorPosition(),
        "typing": page.search.hasFocus(), "owned": page.owned_only.isChecked(),
        "element": page.element_filter.currentData(), "class": page.class_filter.currentData(),
        "hero": None if page.panel.isHidden() else page.panel.hero_id,
        "row": page.table.item(page.table.currentRow(), 0).text()
        if page.table.currentRow() >= 0 else None,
        "place": page.table.verticalScrollBar().value(),
        "tab": page.panel.tabs.currentIndex(),
    }


def _restore_roster(page: RosterPage, state: dict) -> None:
    page.owned_only.setChecked(state["owned"])
    _choose(page.element_filter, state["element"])
    _choose(page.class_filter, state["class"])
    page.search.setText(state["search"])
    page.search.setCursorPosition(state["cursor"])
    for row in range(page.table.rowCount()):
        if state["row"] is not None and page.table.item(row, 0).text() == state["row"]:
            page.table.setCurrentCell(row, 0)
    if state["hero"] in page._rows:
        page.show_hero(state["hero"])
        page.panel.tabs.setCurrentIndex(state["tab"])
    page.table.verticalScrollBar().setValue(state["place"])
    if state["typing"]:
        page.search.setFocus()


def _draft(page: DraftPage) -> dict:
    return {
        "profile": page._profile_id, "draft": page.draft, "chosen": page._chosen,
        "search": page.search.text(), "cursor": page.search.cursorPosition(),
        "note": page.note.text(), "typing": page.search.hasFocus(),
    }


def _restore_draft(page: DraftPage, state: dict) -> None:
    if state["profile"] != page._profile_id:
        return
    page.draft, page._chosen = state["draft"], state["chosen"]
    page.note.setText(state["note"])
    page.refresh()
    page.search.setText(state["search"])
    page.search.setCursorPosition(state["cursor"])
    if state["typing"]:
        page.search.setFocus()


_KNOWN = {RosterPage: (_roster, _restore_roster), DraftPage: (_draft, _restore_draft)}


def state_of(page: QWidget) -> object:
    if hasattr(page, "state"):
        return page.state()
    keep, _ = _KNOWN.get(type(page), (None, None))
    return keep(page) if keep else None


def restore(page: QWidget, state: object) -> None:
    if hasattr(page, "restore"):
        page.restore(state)
    elif type(page) in _KNOWN:
        _KNOWN[type(page)][1](page, state)
