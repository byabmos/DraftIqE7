"""Searching and filtering the hero list."""

import re
import unicodedata
from collections.abc import Iterable, Mapping

from draftiqe7.models.hero import Hero, HeroCatalog

ANY = object()  # no filter; None means "only heroes where this is unknown"


_SMALL = frozenset({"of", "the", "and"})
_MOONLIGHT = frozenset({"light", "dark"})  # "ml" is what players call these versions
MIDDLE = 4  # a fit from here on is inside a word, or only the beginning of the initials


def fold(text: str) -> str:
    """Ignore case and accents, so "zoe" finds "Zoë"."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _initials(name: str) -> tuple[str, ...]:
    """The first letters of the words, with and without "of", "the" and "and"."""
    words = [word for word in re.split(r"[^\w]+", name) if word]
    kept = [word for word in words if word not in _SMALL]
    return tuple({"".join(word[0] for word in some) for some in (words, kept) if len(some) > 1})


class HeroIndex:
    """Prepared once per catalogue so that each keystroke is cheap."""

    def __init__(self, catalog: HeroCatalog) -> None:
        self._entries = [(hero, name, _initials(name)) for hero in catalog.heroes
                         for name in (fold(hero.name),)]
        self.ids = frozenset(hero.id for hero in catalog.heroes)

    def search(self, text: str = "", *, element=ANY, hero_class=ANY) -> list[Hero]:
        """Heroes whose name contains every typed word, in catalogue order."""
        words = fold(text).split()
        return [
            hero
            for hero, name, _ in self._entries
            if (element is ANY or hero.element == element)
            and (hero_class is ANY or hero.hero_class == hero_class)
            and all(word in name for word in words)
        ]

    def best_first(self, text: str, also: Iterable[Hero] = (),
                   nicknames: Mapping[str, str] | None = None) -> list[tuple[int, Hero]]:
        """Heroes the typed words mean, with how well they fit: 0 is best.

        The whole name or a nickname of the player (0), the beginning of the name (1) or of a
        word (2), the initials (3), inside a word (4), the beginning of the initials (5).
        "ml" asks for the Light and Dark versions. `also` adds heroes who are not in the data,
        for example one drafted by name only; `nicknames` are folded names with hero IDs.
        """
        words = fold(text).split()
        whole, own = " ".join(words), nicknames or {}
        moonlight = "ml" in words
        words = [word for word in words if word != "ml"]
        typed, letters = " ".join(words), "".join(words)
        entries = [*self._entries, *((hero, fold(hero.name), ()) for hero in also)]
        if not whole:
            return [(0, hero) for hero, _, _ in entries]
        found = []
        for hero, name, initials in entries:
            light = (hero.element or "").casefold() in _MOONLIGHT
            fit = None
            if own.get(whole) == hero.id:
                fit = 0
            elif len(whole) > 1 and any(
                    nick.startswith(whole) and meant == hero.id for nick, meant in own.items()):
                fit = 2
            elif moonlight and not light:
                continue
            elif all(word in name for word in words):
                fit = (2 if not words else 0 if name == typed else 1 if name.startswith(typed)
                       else 2 if f" {typed}" in name else MIDDLE)
            if (fit is None or fit >= MIDDLE) and len(letters) > 1:
                if letters in initials:
                    fit = 3
                elif fit is None and any(short.startswith(letters) for short in initials):
                    fit = 5
            if fit is not None:
                found.append((fit, hero))
        return sorted(found, key=lambda entry: entry[0])
