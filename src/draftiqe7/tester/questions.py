"""What the testers are asked, one short question at a time, and what they said.

They have played for a long time, and the owner wants to know what they know. Every answer
is an opinion: it is kept here, reaches the owner in a file the tester saves and hands on, and
changes nothing in the advice. A counter that waits for the owner's review is only ever a question
here, never told as if it were known.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from itertools import chain, zip_longest
from pathlib import Path

from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.knowledge.entries import Kind
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.models.rta_stats import LEAGUES
from draftiqe7.updates.files import JsonFile

FOLDER = "tester"  # in the data folder
LONGEST = 500  # characters of one answer in the tester's own words
_MOST_OF_A_KIND = 40  # so that nobody faces hundreds of cards


class How(StrEnum):
    CHOICE = "choice"  # tap one, and say why if you like
    WORDS = "words"


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    how: How = How.CHOICE
    choices: tuple[str, ...] = ("Yes", "No", "It depends")
    heroes: tuple[str, ...] = ()  # shown beside it
    hint: str = "Why? A few words are enough."


@dataclass(frozen=True)
class Answer:
    question: str  # as it was asked, since questions may change
    choice: str = ""
    words: str = ""
    saved: bool = False  # it is in a file already
    skipped: bool = False


# First, so that an answer can be weighed.
ABOUT_YOU = (
    Question("you-years", "How long have you played Epic Seven?", choices=(
        "Less than a year", "1 to 2 years", "3 to 4 years", "Longer"), hint=""),
    Question("you-league", "Which league do you reach in World Arena?", choices=(
        *(league.capitalize() for league in LEAGUES), "I don't play it"), hint=""),
)
# What the publisher's texts leave open: docs/battle_rules.md and docs/warfare_rules.md.
OPEN_POINTS = (
    Question("open-battle-frenzy", "When does Battle Frenzy begin in World Arena?", How.WORDS,
             hint="At which turn, as far as you know?"),
    Question("open-warfare-both", "Does a Warfare Rule hold for both teams?",
             hint="How do you know?"),
    Question("open-foremost", "The hero in front dies. Is the next one then the foremost ally "
             "for skills that name one?", hint="Which hero have you seen it with?"),
    Question("open-soul", "How much Soul does a team have at the start in World Arena?",
             How.WORDS, hint="And the most it can hold?"),
    Question("open-wrong", "Which rule or number in this app is wrong?", How.WORDS,
             hint="Where did you see it, and what is right?"),
)


def _names(heroes: Mapping[str, Hero], ids: Iterable[str]) -> str:
    names = [heroes[hero].name for hero in ids]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _about_entries(book: KnowledgeBook, heroes: Mapping[str, Hero],
                   mine: frozenset[str]) -> tuple[list[Question], list[Question]]:
    """(who beats whom and who goes together, whom to attack first). Own heroes first."""
    pairs, teams = [], []
    waiting = [item for item in book.to_review() if not item.unknown]
    for item in sorted(waiting, key=lambda item: not mine & set(item.entry.named)):
        entry, doing = item.entry, _names(heroes, item.entry.heroes)
        many = len(entry.heroes) > 1
        if entry.kind is Kind.COUNTER:
            pairs += [Question(f"{entry.id}/{foe}",
                               f"{'Are' if many else 'Is'} {doing} good against "
                               f"{heroes[foe].name}?", heroes=(*entry.heroes, foe))
                      for foe in entry.against]
        elif entry.kind is Kind.SYNERGY:
            pairs.append(Question(entry.id, f"Do {doing} work well together?",
                                  heroes=entry.heroes))
        elif entry.kind is Kind.COMPOSITION:
            teams.append(Question(
                f"first-target/{entry.id}", f"You face {doing}. Whom do you attack first?",
                choices=(*(heroes[hero].name for hero in entry.heroes), "It depends"),
                heroes=entry.heroes))
    return pairs[:_MOST_OF_A_KIND], teams[:_MOST_OF_A_KIND]


def questions(catalog: HeroCatalog, book: KnowledgeBook, mine: Iterable[str] = (),
              nicknamed: Iterable[str] = ()) -> list[Question]:
    """All of them, in the order they are asked. Without hero data only the general ones."""
    heroes = {hero.id: hero for hero in catalog.heroes}
    mine, nicknamed = frozenset(mine) & heroes.keys(), frozenset(nicknamed)
    pairs, teams = _about_entries(book, heroes, mine)
    known = [hero for hero in catalog.heroes if hero.id in mine]  # those a tester can speak of
    places = [Question(f"place/{hero.id}", f"Where do you put {hero.name} in Team Formation?",
                       choices=("In front", "At the back", "In between", "It depends"),
                       heroes=(hero.id,)) for hero in known[:_MOST_OF_A_KIND]]
    names = [Question(f"nickname/{hero.id}", f"What do players call {hero.name}?", How.WORDS,
                      heroes=(hero.id,), hint="Every nickname you know")
             for hero in known if hero.id not in nicknamed][:_MOST_OF_A_KIND]
    others = [one for turn in zip_longest(OPEN_POINTS, teams, places, names)
              for one in turn if one]
    # Two about counters, then one of the others, so that it does not feel like a form.
    mixed = zip_longest(pairs[::2], pairs[1::2], others)
    return [*ABOUT_YOU, *(one for one in chain.from_iterable(mixed) if one)]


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

    def give(self, question: Question, choice: str = "", words: str = "") -> bool:
        """False if it could not be saved; it still counts until the app closes."""
        self.given[question.id] = Answer(question.text, choice, words.strip()[:LONGEST])
        return self._save()

    def skip(self, question: Question) -> bool:
        self.given[question.id] = Answer(question.text, skipped=True)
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

    def text(self) -> str:
        """For the file: who answers, then each answer that is not in one yet."""
        you = [f"{one.text} {self.given[one.id].choice}" for one in ABOUT_YOU
               if one.id in self.given and not self.given[one.id].skipped]
        lines = []
        for key, answer in self.unsaved.items():
            if key in {one.id for one in ABOUT_YOU}:
                continue
            said = ". ".join(filter(None, (answer.choice, answer.words)))
            lines.append(f"{answer.question}\n  {said}  [{key}]")
        return "\n".join([*you, *([""] if you and lines else []), *lines])

    def mark_saved(self, keys: Iterable[str]) -> None:
        for key in keys:
            answer = self.given.get(key)
            if answer is not None:
                self.given[key] = Answer(answer.question, answer.choice, answer.words, True)
        self._save()
