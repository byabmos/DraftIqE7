"""What the players are asked in the Library, in groups, and what they said.

They have played for a long time, and the app lacks what they know. The questions are made by
rules from the hero data, the library and the statistics, the most picked heroes first, so they
renew themselves with what is played. A question keeps its name (`Question.id`), so nobody is
asked the same twice. Every answer is an opinion: it is kept here, reaches the owner in a file
the player saves and hands on, and changes nothing in the advice.

A counter that waits for the owner's review is only ever a question here, never told as if it
were known; and no question says what the statistics hold, which would lead the answer.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from itertools import zip_longest
from pathlib import Path

from draftiqe7.asking.after import Ask
from draftiqe7.coach.places import aims_in_front
from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.knowledge.entries import Kind
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.models.rta_stats import LEAGUES, TOP
from draftiqe7.stats import Measure, Scope, StatsBook
from draftiqe7.tester.rules_asked import DONT_KNOW, RULES
from draftiqe7.updates.files import JsonFile

FOLDER = "tester"  # in the data folder
LONGEST = 500  # characters of one answer in the player's own words
MOST_PICKED = 45  # heroes of today that are asked about
PER_HERO = 2  # pairs from the matches for each of them
CLEAR = 200  # matches from which a pair is worth a question
_NAME = re.compile(r"\{([^}]+)\}")

Choices = tuple[str, ...]
JUDGED: Choices = ("Yes", "No", "It depends", DONT_KNOW)


class Group(StrEnum):
    YOU = "About you"
    RULES = "How skills work"
    COUNTERS = "Who beats whom"
    PAIRS = "Who belongs together"
    OPENERS = "How a hero opens"
    PLACES = "Team Formation"
    TARGETS = "Whom to attack"
    BUILDS = "Sets and Speed"
    NICKNAMES = "Nicknames"
    APP = "The app"


@dataclass(frozen=True)
class Question:
    group: Group
    ask: Ask

    @property
    def id(self) -> str:
        return self.ask.id


@dataclass(frozen=True)
class Answer:
    question: str  # as it was asked, since questions may change
    choice: str = ""  # in words; the name of a hero where one was asked for
    words: str = ""
    saved: bool = False  # it is in a file already
    skipped: bool = False


def _make(group: Group, key: str, text: str, choices: Choices = (), hint: str = "",
          heroes: tuple[str, ...] = (), search: bool = False) -> Question:
    return Question(group, Ask(key, text, tuple((one, one) for one in choices), faces=heroes,
                               search=search, hint=hint or "A few words, if you like"))


# First, so that an answer can be weighed.
YEARS, LEAGUE = "you-years", "you-league"
ABOUT_YOU = (
    _make(Group.YOU, YEARS, "How long have you played Epic Seven?", (
        "Less than a year", "1 to 2 years", "3 to 4 years", "Longer")),
    _make(Group.YOU, LEAGUE, "Which league do you reach in World Arena?", (
        *(league.capitalize() for league in LEAGUES), "I don't play it")),
)
ABOUT_THE_APP = (
    _make(Group.APP, "app-wrong", "Which rule or number in this app is wrong?", ("None I know of",),
          "Where did you see it, and what is right?"),
    _make(Group.APP, "app-too-often", "Whom does the app suggest far too often?", ("Nobody",),
          "Why is that hero not so good?", search=True),
    _make(Group.APP, "app-never", "Whom does the app never suggest, although the hero is strong?",
          ("Nobody",), "What makes the hero strong?", search=True),
    _make(Group.APP, "app-fast", "Is the app fast enough while the game clock runs?",
          ("Yes", "Mostly", "No"), "Where do you wait?"),
    _make(Group.APP, "app-word", "Which word in the app is hard to understand?",
          ("None",), "Which one, and where?"),
    _make(Group.APP, "app-first-look", "What do you look at first when it is your pick?", (
        "Their last picks", "My plan for the team", "Who can still be banned", "My best heroes"),
        "And after that?"),
    _make(Group.APP, "app-ban", "How do you choose your final ban?", (
        "The strongest hero", "Whoever beats my team", "Whoever moves first", "It depends"),
        "What decides it?"),
    _make(Group.APP, "app-pre-ban", "Whom do you pre-ban almost always?", ("Nobody",),
          "Why that hero?", search=True),
    _make(Group.APP, "app-comfort", "Do you rather take a hero you know well than a stronger one?",
          ("Yes", "No", "It depends"), "When not?"),
    _make(Group.APP, "app-third", "Whom do you put third, where Ban Protection is?", (
        "My most important hero", "Whoever they would ban", "Whoever is left", "It depends"),
        "An example?"),
)


def _names(heroes: Mapping[str, Hero], ids: Iterable[str]) -> str:
    names = [heroes[hero].name for hero in ids]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _rules(heroes: Mapping[str, Hero]) -> list[Question]:
    found = []
    for key, text, choices, hint in RULES:
        named = tuple(_NAME.findall(text))
        if all(hero in heroes for hero in named):
            found.append(_make(
                Group.RULES, f"rule/{key}", _NAME.sub(lambda m: heroes[m[1]].name, text), choices,
                hint, named))
    return found


def _pair_key(kind: str, one: str, other: str) -> str:
    return f"{kind}/{one}/{other}"


def _beats(heroes, doing: tuple[str, ...], foe: str, key: str = "") -> Question:
    verb = "Is" if len(doing) == 1 else "Are"
    return _make(Group.COUNTERS, key or _pair_key("beats", doing[0], foe),
                 f"{verb} {_names(heroes, doing)} good against {heroes[foe].name}?", JUDGED,
                 "What makes the difference?", (*doing, foe))


def _together(heroes, pair: tuple[str, ...], key: str = "") -> Question:
    return _make(Group.PAIRS, key or _pair_key("pair", *sorted(pair[:2])),
                 f"Do {_names(heroes, pair)} belong together?", JUDGED,
                 "What do they do for each other?", pair)


def _from_library(book: KnowledgeBook, heroes, mine: frozenset[str]) -> list[Question]:
    """What waits for the owner's review, own heroes first."""
    found = []
    waiting = [item for item in book.to_review() if not item.unknown]
    for item in sorted(waiting, key=lambda item: not mine & set(item.entry.named)):
        entry = item.entry
        if entry.kind is Kind.COUNTER:
            found += [_beats(heroes, entry.heroes, foe, "" if len(entry.heroes) == 1 else
                             f"{entry.id}/{foe}") for foe in entry.against]
        elif entry.kind is Kind.SYNERGY:
            found.append(_together(heroes, entry.heroes, "" if len(entry.heroes) == 2
                                   else entry.id))
        elif entry.kind is Kind.COMPOSITION:
            found.append(_make(
                Group.TARGETS, f"first-target/{entry.id}",
                f"You face {_names(heroes, entry.heroes)}. Whom do you attack first?",
                (*(heroes[hero].name for hero in entry.heroes), "It depends"), "Why?",
                entry.heroes))
    return found


def _from_matches(stats: StatsBook | None, heroes, often: list[str]) -> list[Question]:
    """Pairs that show in the matches, one way or the other: here to be asked for the reason."""
    if stats is None:
        return []
    found, scope = [], Scope(TOP)
    for hero in often:
        for pairs, make in (
                (stats.matchups(hero, scope), lambda other: _beats(heroes, (hero,), other)),
                (stats.partners(hero, scope), lambda other: _together(heroes, (hero, other)))):
            clear = [pair for pair in pairs if pair.win.sample >= CLEAR and pair.other in heroes]
            clear.sort(key=lambda pair: -abs(pair.gap))
            found += [make(pair.other) for pair in clear[:PER_HERO]]
    return found


def _about_hero(hero: Hero) -> list[Question]:
    """What every player of today has an opinion about."""
    name, only = hero.name, (hero.id,)
    found = [
        _make(Group.COUNTERS, f"answer/{hero.id}", f"Who is the best answer to {name}?",
              (DONT_KNOW,), "What does that hero do against it?", only, search=True),
        _make(Group.TARGETS, f"target/{hero.id}",
              f"{name} is on the other side. When do you attack this hero?",
              ("First", "Later", "Last", "It depends"), "Why then?", only),
        _make(Group.PAIRS, f"beside/{hero.id}", f"Whom do you like most beside {name}?",
              (DONT_KNOW,), "What do they do together?", only, search=True),
        _make(Group.PLACES, f"place/{hero.id}", f"Where do you put {name} in Team Formation?",
              ("Front", "Top or Bottom", "Back", "It depends"), "Why there?", only),
        _make(Group.BUILDS, f"speed/{hero.id}", f"How fast do you expect {name} to be?",
              ("Under 180", "180 to 220", "220 to 260", "Over 260", DONT_KNOW),
              "In your league", only),
        _make(Group.BUILDS, f"sets/{hero.id}", f"Which sets do you expect on {name}?",
              (DONT_KNOW,), "For example Speed and Hit", only),
    ]
    active = [skill for skill in hero.skills or () if skill.slot > 1 and skill.passive is False]
    if len(active) > 1:
        found.append(_make(
            Group.OPENERS, f"opens/{hero.id}", f"With which skill does {name} usually begin?",
            (*(f"Skill {skill.slot}{f': {skill.name}' if skill.name else ''}"
               for skill in active), "It depends"), "When not?", only))
    aimed = aims_in_front(hero)
    if aimed is not None:
        found.append(_make(
            Group.PLACES, f"against-front/{hero.id}",
            f"{name} is on the other side and hits whoever stands in front. Whom do you put there?",
            ("My sturdiest hero", "Whom I can spare", "The same as always", DONT_KNOW),
            "An example?", only))
    return found


def questions(catalog: HeroCatalog, book: KnowledgeBook, mine: Iterable[str] = (),
              nicknamed: Iterable[str] = (), stats: StatsBook | None = None) -> list[Question]:
    """All of them, in the order they are asked. Without hero data only the general ones."""
    heroes = {hero.id: hero for hero in catalog.heroes}
    mine, nicknamed = frozenset(mine) & heroes.keys(), frozenset(nicknamed)
    picked = [share.hero for share in (stats.ranking(Measure.PICK, Scope(TOP)) or ())
              ] if stats is not None else []
    named = [hero for item in book.items for hero in item.entry.named]
    often = [hero for hero in dict.fromkeys((*picked, *named, *sorted(mine)))
             if hero in heroes][:MOST_PICKED]
    known = [*_from_library(book, heroes, mine), *_from_matches(stats, heroes, often)]
    each = [_about_hero(heroes[hero]) for hero in often]
    # One of every kind for the first hero, then for the next: never five of a kind in a row.
    turns = [one for turn in zip_longest(*(row[n % len(row):] + row[:n % len(row)]
                                           for n, row in enumerate(each))) for one in turn if one]
    names = [_make(Group.NICKNAMES, f"nickname/{hero}",
                   f"What do players call {heroes[hero].name}?", ("Only by the name", DONT_KNOW), "Every nickname you know", (hero,))
             for hero in often if hero not in nicknamed]
    others = [one for turn in zip_longest(known, turns, ABOUT_THE_APP, names)
              for one in turn if one]
    found, rules = [*ABOUT_YOU], _rules(heroes)
    found += rules  # nobody but a player can settle these
    unique = {one.id: one for one in reversed([*found, *others])}
    return [unique.pop(one.id) for one in (*found, *others) if one.id in unique]


class Answers:
    """Kept in one small file on this PC."""

    def __init__(self, directory: Path | None) -> None:
        self._file = JsonFile(directory / FOLDER / "answers.json", "The file with your answers"
                              ) if directory else None
        self.given: dict[str, Answer] = {}
        stored = self._file.load().get("answers") if self._file else None
        for key, value in (stored if isinstance(stored, dict) else {}).items():
            try:
                answer = Answer(**value)
            except TypeError:
                continue  # one that cannot be read is asked again
            if all(isinstance(text, str) for text in (
                    answer.question, answer.choice, answer.words)):
                self.given[key] = answer

    def _save(self) -> bool:
        return self._file is None or self._file.save({"answers": {
            key: vars(answer) for key, answer in self.given.items()}})

    def give(self, ask: Ask, choice: str = "", words: str = "") -> bool:
        """False if it could not be saved; it still counts until the app closes."""
        self.given[ask.id] = Answer(ask.text, choice, words.strip()[:LONGEST])
        return self._save()

    def skip(self, ask: Ask) -> bool:
        self.given[ask.id] = Answer(ask.text, skipped=True)
        return self._save()

    def ask_skipped_again(self) -> None:
        self.given = {key: one for key, one in self.given.items() if not one.skipped}
        self._save()

    def take_back(self, key: str) -> None:
        self.given.pop(key, None)
        self._save()

    @property
    def skipped(self) -> int:
        return sum(answer.skipped for answer in self.given.values())

    @property
    def unsaved(self) -> dict[str, Answer]:
        return {key: answer for key, answer in self.given.items()
                if not answer.skipped and not answer.saved}

    def mark_saved(self, keys: Iterable[str]) -> None:
        for key in keys:
            answer = self.given.get(key)
            if answer is not None:
                self.given[key] = Answer(answer.question, answer.choice, answer.words, True)
        self._save()
