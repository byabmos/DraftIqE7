"""Searching and filtering the hero list."""

import unicodedata
from collections.abc import Iterable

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
        self.ids = frozenset(hero.id for hero in catalog.heroes)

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

    def best_first(self, text: str, also: Iterable[Hero] = ()) -> list[tuple[int, Hero]]:
        """The same heroes with how well the name fits: 0 is best.

        `also` adds heroes who are not in the data, for example one drafted by name only.
        """
        words = _fold(text).split()
        typed = " ".join(words)
        entries = [*self._entries, *((hero, _fold(hero.name)) for hero in also)]
        if not words:
            return [(0, hero) for hero, _ in entries]
        found = []
        for hero, name in entries:
            if all(word in name for word in words):
                fit = (0 if name == typed else 1 if name.startswith(typed)
                       else 2 if f" {typed}" in name else 3)
                found.append((fit, hero))
        return sorted(found, key=lambda entry: entry[0])
