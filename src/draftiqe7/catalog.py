"""Searching and filtering the hero list."""

import unicodedata

from draftiqe7.models.hero import Hero, HeroCatalog

ANY = object()  # no filter; None means "only heroes where this is unknown"


def _fold(text: str) -> str:
    """Ignore case and accents, so "zoe" finds "Zoë"."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


class HeroIndex:
    """Prepared once per catalogue so that each keystroke is cheap."""

    def __init__(self, catalog: HeroCatalog) -> None:
        self._entries = [(hero, _fold(hero.name)) for hero in catalog.heroes]

    def search(self, text: str = "", *, element=ANY, hero_class=ANY) -> list[Hero]:
        """Heroes whose name contains every typed word, in catalogue order."""
        words = _fold(text).split()
        return [
            hero
            for hero, name in self._entries
            if (element is ANY or hero.element == element)
            and (hero_class is ANY or hero.hero_class == hero_class)
            and all(word in name for word in words)
        ]
