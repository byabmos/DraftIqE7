"""What the player wants to see in the library, and how that is remembered.

Whether a hero can be drafted is decided by `roster.is_eligible` alone. Nothing here looks
at evidence: a filter hides an entry, it never makes one better or worse.
"""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum

from draftiqe7.catalog import ANY
from draftiqe7.draft.rules import Trust
from draftiqe7.knowledge.book import Item
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.roster import RosterEntry, is_eligible


class Ready(StrEnum):
    """What is asked of the player's own heroes in an entry. All of them must meet it."""

    ANY = "any"
    DRAFT = "draft"  # can be drafted now, by the rule used everywhere
    READY = "ready"
    BUILT = "built"
    IN_PROGRESS = "in_progress"
    PLANNED = "planned"


_TRUST = tuple(Trust)  # surest first


@dataclass(frozen=True)
class Filters:
    element: object = ANY  # these two are about the list of heroes; None means unknown
    hero_class: object = ANY
    owned: bool = False  # these three are about the entries
    ready: Ready = Ready.ANY
    trust: Trust | None = None  # at least this sure

    @property
    def active(self) -> bool:
        return self != Filters()

    def to_text(self) -> str:
        chosen = {name: value for name, value in (
            ("element", self.element), ("hero_class", self.hero_class)) if value is not ANY}
        return json.dumps(chosen | {
            "owned": self.owned, "ready": self.ready.value,
            "trust": self.trust and self.trust.value})

    @classmethod
    def from_text(cls, text: str | None, catalog: HeroCatalog) -> "Filters":
        """What was remembered. Anything unreadable or no longer known filters nothing."""
        try:
            raw = json.loads(text or "{}")
        except (ValueError, RecursionError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        result = cls(owned=raw.get("owned") is True)
        for name, known in (("element", {hero.element for hero in catalog.heroes}),
                            ("hero_class", {hero.hero_class for hero in catalog.heroes})):
            value = raw.get(name, ANY)
            if (value is None or isinstance(value, str)) and value in known:
                result = replace(result, **{name: value})
        for name, kind in (("ready", Ready), ("trust", Trust)):
            try:
                result = replace(result, **{name: kind(raw[name])})
            except (KeyError, ValueError, TypeError):
                continue
        return result

    def fits(self, item: Item, hero_id: str, roster: Mapping[str, RosterEntry],
             include_built: bool) -> bool:
        """Whether an entry about this hero passes. Only the heroes beside it are asked for:
        the player has looked this one up, owned or not."""
        if self.trust is not None and _TRUST.index(item.trust) > _TRUST.index(self.trust):
            return False
        return all(self._hero_fits(roster.get(hero), include_built)
                   for hero in item.partners(hero_id))

    def _hero_fits(self, entry: RosterEntry | None, include_built: bool) -> bool:
        if entry is None:
            return not self.owned and self.ready is Ready.ANY
        if self.ready is Ready.ANY:
            return True
        if self.ready is Ready.DRAFT:
            return is_eligible(entry, include_built=include_built)
        return entry.readiness.value == self.ready.value


def split(items: Iterable[Item], filters: Filters, hero_id: str,
          roster: Mapping[str, RosterEntry], include_built: bool) -> tuple[list[Item], int]:
    """The entries that pass, those the player can draft first, and how many were hidden."""
    every = list(items)
    shown = [item for item in every if filters.fits(item, hero_id, roster, include_built)]
    usable = Filters(ready=Ready.DRAFT)
    shown.sort(key=lambda item: item.check_again or not usable.fits(
        item, hero_id, roster, include_built))
    return shown, len(every) - len(shown)
