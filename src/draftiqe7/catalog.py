"""Searching and filtering the hero list.

Besides the name, every search knows initials and the common nicknames that come with the
app (knowledge/nicknames.py). A nickname of the player's own always comes before those.
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping

from draftiqe7.models.hero import Hero, HeroCatalog

ANY = object()  # no filter; None means "only heroes where this is unknown"


_SMALL = frozenset({"of", "the", "and"})
_MOONLIGHT = frozenset({"light", "dark"})  # "ml" is what players call these versions
LETTERS = 3  # of an element or class before they mean it: "ice" has no more
_NO_GEAR = re.compile(r"\b(?:no|without) gear\b")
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


def without_gear_words(text: str) -> tuple[str, bool]:
    """The typed words without "no gear", and whether that was among them."""
    rest = _NO_GEAR.sub(" ", " ".join(fold(text).split()))
    return " ".join(rest.split()), bool(_NO_GEAR.search(" ".join(fold(text).split())))


class HeroIndex:
    """Prepared once per catalogue so that each keystroke is cheap."""

    def __init__(self, catalog: HeroCatalog,
                 common: Mapping[str, Iterable[str]] | None = None) -> None:
        """`common`: folded nicknames with hero IDs instead of those that come with the app."""
        if common is None:
            from draftiqe7.knowledge import nicknames  # it needs `fold` from here

            common = nicknames.common()
        self._entries = [(hero, name, _initials(name)) for hero in catalog.heroes
                         for name in (fold(hero.name),)]
        self.ids = frozenset(hero.id for hero in catalog.heroes)
        self._common: dict[str, tuple[str, ...]] = {}  # by hero
        for nick, meant in common.items():
            for hero_id in meant:
                self._common[hero_id] = (*self._common.get(hero_id, ()), nick)

    def _nicknamed(self, hero_id: str, typed: str, own: Mapping[str, str]) -> int | None:
        """How well the typed words fit a common nickname. The player's own go before it."""
        nicks = self._common.get(hero_id)
        if not nicks or typed in own:
            return None
        if typed in nicks:
            return 1
        return 3 if len(typed) > 1 and any(nick.startswith(typed) for nick in nicks) else None

    def search(self, text: str = "", *, element=ANY, hero_class=ANY) -> list[Hero]:
        """Heroes whose name contains every typed word, or whose common nickname it is, in
        catalogue order."""
        words = fold(text).split()
        whole = " ".join(words)
        return [
            hero
            for hero, name, _ in self._entries
            if (element is ANY or hero.element == element)
            and (hero_class is ANY or hero.hero_class == hero_class)
            and (all(word in name for word in words)
                 or self._nicknamed(hero.id, whole, {}) is not None)
        ]

    def find(self, text: str = "", nicknames: Mapping[str, str] | None = None, *,
             element=ANY, hero_class=ANY) -> list[Hero]:
        """As `search`, and each word may also be an element or a class ("fire knight"), "ml",
        the initials or a nickname; `nicknames` are the player's own, as in `best_first`."""
        words, own = fold(text).split(), nicknames or {}
        whole, letters = " ".join(words), "".join(words)

        def meant(word: str, hero: Hero, name: str, kinds: list[str]) -> bool:
            return (word in name or word == "ml" and not _MOONLIGHT.isdisjoint(kinds)
                    or len(word) >= LETTERS and any(kind.startswith(word) for kind in kinds)
                    or own.get(word) == hero.id or self._nicknamed(hero.id, word, own) == 1)

        found = []
        for hero, name, initials in self._entries:
            if (element is not ANY and hero.element != element
                    or hero_class is not ANY and hero.hero_class != hero_class):
                continue
            kinds = fold(f"{hero.element or ''} {hero.hero_class or ''}").split()
            if (all(meant(word, hero, name, kinds) for word in words)
                    or letters in initials or self._nicknamed(hero.id, whole, own) is not None
                    or len(whole) > 1 and any(nick.startswith(whole) and who == hero.id
                                              for nick, who in own.items())):
                found.append(hero)
        return found

    def best_first(self, text: str, also: Iterable[Hero] = (),
                   nicknames: Mapping[str, str] | None = None) -> list[tuple[int, Hero]]:
        """Heroes the typed words mean, with how well they fit: 0 is best.

        The whole name or a nickname of the player (0), the beginning of the name or a common
        nickname (1), the beginning of a word (2), the initials or the beginning of a common
        nickname (3), inside a word (4), the beginning of the initials (5).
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
            fit, common = None, self._nicknamed(hero.id, whole, own)
            if own.get(whole) == hero.id:
                fit = 0
            elif len(whole) > 1 and any(
                    nick.startswith(whole) and meant == hero.id for nick, meant in own.items()):
                fit = 2
            elif moonlight and not light:
                if common is None:
                    continue
            elif all(word in name for word in words):
                fit = (2 if not words else 0 if name == typed else 1 if name.startswith(typed)
                       else 2 if f" {typed}" in name else MIDDLE)
            if (fit is None or fit >= MIDDLE) and len(letters) > 1:
                if letters in initials:
                    fit = 3
                elif fit is None and any(short.startswith(letters) for short in initials):
                    fit = 5
            if common is not None:
                fit = common if fit is None else min(fit, common)
            if fit is not None:
                found.append((fit, hero))
        return sorted(found, key=lambda entry: entry[0])
