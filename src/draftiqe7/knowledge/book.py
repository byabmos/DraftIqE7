"""What the app knows about heroes together and against each other, ready to be asked.

A book joins three things without mixing them: the entries that came with the app, the
owner's decisions on this PC, and the hero data, which only tells whether a skill still
reads as it did when an entry was checked.
"""

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from draftiqe7.draft.rules import Trust
from draftiqe7.knowledge.entries import (
    ENTRIES_FILE,
    Basis,
    Confidence,
    Entry,
    KnowledgeError,
    Kind,
    Status,
    fingerprint,
    load_entries,
)
from draftiqe7.knowledge.reviews import Decision, Reviews, Verdict
from draftiqe7.models.hero import Effect, HeroCatalog, Skill

log = logging.getLogger("draftiqe7")


@dataclass(frozen=True)
class Item:
    """An entry as it stands on this PC today."""

    entry: Entry
    status: Status  # after the owner's decisions here
    trust: Trust
    reviewed_on: date | None
    to_check: tuple[str, ...]  # why it should be checked again; empty while nothing changed
    unknown: tuple[str, ...]  # heroes it names that the installed hero data does not have
    changed: bool  # the owner decided about an earlier version of it
    note: str  # the owner's own

    @property
    def id(self) -> str:
        return self.entry.id

    @property
    def usable(self) -> bool:
        return self.status is Status.REVIEWED

    @property
    def check_again(self) -> bool:
        return bool(self.to_check)

    @property
    def confidence(self) -> Confidence:
        return self.entry.confidence

    @property
    def waits(self) -> bool:
        """Whether the owner is asked about it."""
        return self.status is Status.PROPOSED or (self.usable and self.check_again)

    def partners(self, hero_id: str | None = None) -> tuple[str, ...]:
        """The heroes who do it, without the one that was asked about."""
        return tuple(hero for hero in self.entry.heroes if hero != hero_id)


@dataclass(frozen=True)
class Line:
    """One line of the patch history of the whole library."""

    day: date
    what: str
    note: str
    item: Item
    same: bool = True  # False for a decision about an earlier version of the entry


@dataclass(frozen=True)
class HeroCoverage:
    """How much reviewed knowledge there is about one hero. Flagged entries do not count."""

    hero_id: str
    name: str
    counters: int
    synergies: int
    compositions: int
    to_check: int
    proposed: int

    @property
    def covered(self) -> bool:
        return self.counters > 0 and self.synergies > 0


@dataclass(frozen=True)
class Coverage:
    heroes: tuple[HeroCoverage, ...]

    @property
    def covered(self) -> int:
        return sum(hero.covered for hero in self.heroes)

    @property
    def complete(self) -> bool:
        return bool(self.heroes) and self.covered == len(self.heroes)

    def text(self) -> str:
        lines = [f"{self.covered} of {len(self.heroes)} heroes have a reviewed counter and a "
                 "reviewed synergy."]
        for hero in self.heroes:
            lines.append(
                f"{'done   ' if hero.covered else 'missing'}  {hero.name}: "
                f"counters {hero.counters}, synergies {hero.synergies}, "
                f"compositions {hero.compositions}, to check again {hero.to_check}, "
                f"waiting for review {hero.proposed}")
        return "\n".join(lines)


_TRUST = {trust: place for place, trust in enumerate(Trust)}
_CONFIDENCE = {level: place for place, level in enumerate(Confidence)}


def _best_first(item: Item) -> tuple:
    return item.check_again, _TRUST[item.trust], _CONFIDENCE[item.confidence]


class KnowledgeBook:
    """Never changes: after a decision or an update a new one is made.

    Everything asked about a hero returns only usable entries, which means reviewed by the
    owner and not withdrawn. Those to be checked again are included, marked, and come last.
    """

    def __init__(self, entries: Iterable[Entry] = (), catalog: HeroCatalog | None = None,
                 reviews: Reviews | None = None, today: date | None = None) -> None:
        self.entries = tuple(entries)
        self._catalog = catalog
        self._given_day = today
        self._today = today or date.today()  # a change announced for later is not in effect
        self.reviews = reviews or Reviews()
        heroes = catalog.heroes if catalog else ()
        self._names = {hero.id: hero.name for hero in heroes}
        self._balance = {hero.id: hero.changes or () for hero in heroes}
        # By the key of a Basis: skills by hero and number, effects by name.
        self._texts: dict[tuple, Skill | Effect] = {
            (hero.id, skill.slot): skill for hero in heroes for skill in hero.skills or ()}
        self._texts |= {(effect.name,): effect for effect in (catalog and catalog.effects) or ()}
        latest: dict[str, Decision] = {}
        self._put_off: dict[tuple[str, str], int] = {}
        for place, decision in enumerate(self.reviews.decisions):
            if decision.verdict is Verdict.LATER:
                self._put_off[decision.entry, decision.digest] = place
            else:
                latest[decision.entry] = decision
        self._latest = latest
        self.items = tuple(self._item(entry) for entry in self.entries)
        self._by_id = {item.id: item for item in self.items}

    def _item(self, entry: Entry) -> Item:
        decision = self._latest.get(entry.id)
        status, trust, reviewed_on = entry.status, entry.trust, entry.reviewed_on
        # The entry may have been approved again, in the file, after a decision made here.
        counts = decision is not None and decision.digest == entry.digest and (
            reviewed_on is None or decision.day >= reviewed_on)
        if status is Status.WITHDRAWN:  # only a decision that knew of it can bring it back
            counts = counts and decision.withdrawn and decision.day >= entry.history[-1].day
        approved = counts and decision.verdict is Verdict.APPROVED
        if counts:
            status = Status.REVIEWED if approved else Status.WITHDRAWN
            if approved:
                reviewed_on = decision.day
                trust = Trust.VERIFIED if decision.seen_in_game else trust
        return Item(
            entry, status, trust, reviewed_on,
            self._to_check(entry, decision if approved else None),
            tuple(hero for hero in entry.named if hero not in self._names),
            decision is not None and not counts and status is Status.PROPOSED,
            self.reviews.notes.get(entry.id, ""))

    def _to_check(self, entry: Entry, approval: Decision | None) -> tuple[str, ...]:
        """What has happened to its heroes since someone last compared it with the game."""
        read = {basis.key: basis.fingerprint for basis in entry.rests_on}
        since = entry.checked_on
        seen = {basis.key: basis.fingerprint for basis in approval.texts} if approval else {}
        if approval:  # the owner has seen the texts of that day beside the entry
            read |= seen
            since = max(since, approval.day)
        found = []
        for key, known in read.items():
            if len(key) == 2 and key[0] not in self._names:
                continue  # an unknown hero is named instead
            what = f"skill {key[1]} of {self.name(key[0])}" if len(key) == 2 else (
                f"the effect {key[0]}")
            now = fingerprint(self._texts.get(key))
            if now is None and approval and key not in seen:
                continue  # the owner approved it knowing that there is no text
            if now is None:
                found.append(f"The text of {what} is not in the hero data, so it cannot be "
                             "compared.")
            elif now != known:
                found.append(f"The text of {what} is not the one that was checked.")
        for hero in entry.named:
            later = [day for day in self._balance.get(hero, ()) if since < day <= self._today]
            if later:
                found.append(f"{self.name(hero)} had a balance change on {max(later)}, after the "
                             f"last check on {since}.")
        return tuple(found)

    def name(self, hero_id: str) -> str:
        return self._names.get(hero_id) or f"Unknown hero ({hero_id})"

    def text(self, basis: Basis) -> Skill | Effect | None:
        """The skill or effect as the installed hero data has it now."""
        return self._texts.get(basis.key)

    def get(self, entry_id: str) -> Item | None:
        return self._by_id.get(entry_id)

    def _usable(self, kind: Kind, wanted: Callable[[Entry], bool]) -> list[Item]:
        return sorted((item for item in self.items
                       if item.usable and item.entry.kind is kind and wanted(item.entry)),
                      key=_best_first)

    def counters_to(self, hero_id: str) -> list[Item]:
        """What beats this hero. Several heroes in one entry do it together."""
        return self._usable(Kind.COUNTER, lambda entry: hero_id in entry.against)

    def strong_against(self, hero_id: str) -> list[Item]:
        """Whom this hero counters."""
        return self._usable(Kind.COUNTER, lambda entry: hero_id in entry.heroes)

    def good_with(self, hero_id: str) -> list[Item]:
        """Synergies of this hero. Whole teams are compositions."""
        return self._usable(Kind.SYNERGY, lambda entry: hero_id in entry.heroes)

    def compositions(self, heroes: Iterable[str] = ()) -> list[Item]:
        """Teams that share a hero with these, the closest first. Without heroes: all."""
        wanted = frozenset(heroes)
        found = self._usable(
            Kind.COMPOSITION, lambda entry: not wanted or bool(wanted & set(entry.heroes)))
        return sorted(found, key=lambda item: -len(wanted & set(item.entry.heroes)))

    def withdrawn(self, hero_id: str) -> list[Item]:
        return [item for item in self.items
                if item.status is Status.WITHDRAWN and hero_id in item.entry.named]

    def waiting(self, hero_id: str) -> list[Item]:
        """Proposals about this hero that nobody has reviewed yet. Never to be used as advice."""
        return [item for item in self.items
                if item.status is Status.PROPOSED and hero_id in item.entry.named]

    def known_heroes(self) -> frozenset[str]:
        """Heroes with at least one usable entry."""
        return frozenset(hero for item in self.items if item.usable for hero in item.entry.named)

    def to_review(self) -> list[Item]:
        """What the owner is asked, in the order of the file. What was put off comes last."""
        return sorted((item for item in self.items if item.waits),
                      key=lambda item: self._put_off.get((item.id, item.entry.digest), -1))

    def put_off(self, item: Item) -> bool:
        """Whether the owner has said "later" about it as it is now."""
        return (item.id, item.entry.digest) in self._put_off

    def approval_texts(self, item: Item) -> tuple[Basis, ...]:
        """The texts as the hero data has them now, for the owner's decision."""
        now = ((basis, fingerprint(self.text(basis))) for basis in item.entry.rests_on)
        return tuple(replace(basis, fingerprint=text) for basis, text in now if text is not None)

    def decide(self, item: Item, verdict: Verdict, day: date, *,
               seen_in_game: bool = False) -> "KnowledgeBook":
        """Store the owner's decision and return the book as it stands afterwards."""
        # The clock of this PC may be behind the day of an earlier review in the file.
        gone = item.entry.status is Status.WITHDRAWN
        day = max(day, item.reviewed_on or day, item.entry.history[-1].day if gone else day)
        self.reviews.record(Decision(
            item.id, item.entry.digest, verdict, day,
            seen_in_game and verdict is Verdict.APPROVED, self.reviews.notes.get(item.id, ""),
            self.approval_texts(item), gone))
        return self.renewed()

    def renewed(self) -> "KnowledgeBook":
        """The same entries after a change to the decisions."""
        return KnowledgeBook(self.entries, self._catalog, self.reviews, self._given_day)

    def changes(self) -> list[Line]:
        """Additions, corrections, withdrawals and decisions made here, the newest first.

        Nothing about proposals: a claim nobody has reviewed must not be read here as if the
        library said it, least of all beside an approval of its earlier version.
        """
        told = {item.id: item for item in self.items if item.status is not Status.PROPOSED}
        lines = [Line(change.day, change.what.value.capitalize(), change.note, item)
                 for item in told.values() for change in item.entry.history]
        lines += [Line(d.day, d.verdict.value.capitalize() + " by you", d.note, told[d.entry],
                       d.digest == told[d.entry].entry.digest)
                  for d in self.reviews.decisions
                  if d.verdict is not Verdict.LATER and d.entry in told]
        return sorted(lines, key=lambda line: line.day, reverse=True)

    def coverage(self, heroes: Iterable[str]) -> Coverage:
        """For the release: which of these heroes have reviewed counters and synergies."""
        rows = []
        for hero in dict.fromkeys(heroes):
            about = {Kind.COUNTER: self.counters_to(hero), Kind.SYNERGY: self.good_with(hero),
                     Kind.COMPOSITION: self.compositions([hero])}
            fresh = {kind: sum(not item.check_again for item in items)
                     for kind, items in about.items()}
            rows.append(HeroCoverage(
                hero, self.name(hero), fresh[Kind.COUNTER], fresh[Kind.SYNERGY],
                fresh[Kind.COMPOSITION],
                sum(item.check_again for items in about.values() for item in items),
                sum(item.status is Status.PROPOSED and hero in (
                    item.entry.against or item.entry.heroes) for item in self.items)))
        return Coverage(tuple(rows))


def open_book(catalog: HeroCatalog, directory: Path | None = None,
              path: Path = ENTRIES_FILE) -> tuple[KnowledgeBook, str | None]:
    """The book for this PC, and what the player should know if something was refused."""
    problem, entries = None, ()
    try:
        entries = load_entries(path)
    except KnowledgeError as error:
        log.warning("The knowledge file was refused: %s", error)
        problem = f"The knowledge file was refused: {error}."
    reviews = Reviews(directory)
    if reviews.problem:
        log.warning("Reviews: %s", reviews.problem)
        problem = " ".join(filter(None, (problem, f"{reviews.problem}.")))
    return KnowledgeBook(entries, catalog, reviews), problem
