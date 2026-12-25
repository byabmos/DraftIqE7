"""What the app understands of the skills, in the details of a hero. Invented heroes only."""

from dataclasses import replace

import pytest
from PySide6.QtWidgets import QApplication

from draftiqe7.models.hero import Skill
from test_heroes_page import CATALOG, sid, start  # noqa: F401  (a fixture)

TEXT = "When attacked, has a 30% chance to counterattack. Teaches a cat to <juggle>."
WITH_SKILLS = replace(CATALOG, heroes=tuple(
    replace(hero, skills=(Skill(1, "Sample Strike", "Attacks the enemy.", False),
                          Skill(2, "Sample Skill", TEXT, True)))
    if hero.id == sid(7) else hero for hero in CATALOG.heroes))


@pytest.mark.parametrize("size", [(1080, 1880), (640, 1040), (1000, 640)])
def test_it_is_shown_when_asked_for_and_says_what_is_not_understood(start, size):  # noqa: F811
    window = start(size, catalog=WITH_SKILLS)
    page = window.heroes_page
    page.open_hero(sid(7))
    details = page.details
    assert not details.understands.isVisible()
    details.show_page("Skills")
    QApplication.processEvents()
    assert details.understands.isVisible() and not details.understood.isVisible()
    details.understands.setChecked(True)
    QApplication.processEvents()
    shown = details.understood.text()
    assert "Counterattacks (30% chance), when attacked" in shown
    assert "The app does not understand this part yet: Teaches a cat to &lt;juggle&gt;." in shown
    assert "Sample Hero 7" in details.understood.accessibleName()
    assert details._inside.width() <= details.area.viewport().width()
    details.show_page("Build")
    assert not details.understood.isVisible() and not details.understands.isVisible()
    page.open_hero(sid(8))
    details.show_page("Skills")
    assert "no skill texts" in details.understood.text()
