"""The short questions about one draft: which ones, and in which order.

At most seven, chosen by what happened: a lost match and own ways ask more, a win asks less,
and what is left changes from draft to draft. Any can be skipped. The same questions, all of
them, can be answered later from My drafts.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from draftiqe7.asking.told import Reply, Told, Way
from draftiqe7.draft.state import Draft, Kind, Side

MOST = {"lost": 7, "won": 4, None: 4}
MOST_WAYS = 3
_NOBODY = "nobody"

Name = Callable[[str], str]


@dataclass(frozen=True)
class Ask:
    """One question. A tap on an answer or a hero is the whole answer; words are optional."""

    id: str
    text: str
    choices: tuple[tuple[str, str], ...] = ()  # (key, words)
    heroes: tuple[str, ...] = ()  # to tap one instead
    then: Mapping[str, tuple[str, ...]] = field(default_factory=dict)  # after this answer: whom?
    search: bool = False  # any hero, by name
    places: tuple[tuple[str, str], ...] = ()  # (spot, hero), to be put right
    hint: str = "A few words, if you like"
    faces: tuple[str, ...] = ()  # whom it is about


def why(draft: Draft, way: Way, name: Name) -> Ask:
    """Why somebody else was taken than the one suggested first."""
    took, first = name(way.hero), name(way.suggested[0])
    before = Draft(draft.rules, draft.first, actions=draft.actions[:way.step])
    then: dict[str, tuple[str, ...]] = {}
    if way.kind is Kind.FINAL_BAN:
        choices = [("danger", f"{took} is more dangerous"), ("answers", f"{took} beats my …"),
                   ("handled", f"I can handle {first}"), ("plan", f"I need {took} gone"),
                   ("feeling", "Just a feeling")]
        then["answers"] = draft.picks(Side.MINE)
        text = f"You banned {took} instead of {first}. Why?"
    else:
        choices = [("weak", f"{first} is weak here"), ("answers", f"{took} answers their …"),
                   ("team", f"{took} fits my team better"), ("know", f"I know {took} better"),
                   ("built", f"My {first} is not built well"),
                   ("banned", f"{first} would be banned"), ("taken", f"They would take {took}"),
                   ("feeling", "Just a feeling")]
        then["answers"] = before.picks(Side.THEIRS)
        if not then["answers"]:
            choices = [one for one in choices if one[0] != "answers"]
            then = {}
        text = f"You took {took} instead of {first}. Why?"
    return Ask(f"why/{way.step}", text, tuple(choices), then=then, faces=(way.hero,
                                                                         way.suggested[0]))


def own_ways(told: Told) -> list[Way]:
    """The most telling first: a hero who was not in the list at all, and picks before bans."""
    return sorted((way for way in told.ways.values() if way.own),
                  key=lambda way: (way.kind is not Kind.PICK, way.place is not None,
                                   -(way.place or 0), way.step))


def _suggested(told: Told) -> tuple[str, ...]:
    """Those that stood high in a list for a pick, each once."""
    return tuple(dict.fromkeys(hero for way in told.ways.values() if way.kind is Kind.PICK
                               for hero in way.suggested[:3]))[:12]


def _battle(draft: Draft, result: str | None) -> dict[str, Ask]:
    mine, theirs = draft.lineup(Side.MINE), draft.lineup(Side.THEIRS)
    if result is None or not draft.finished:
        return {}
    good = result == "won"
    return {
        "decided": Ask("decided", "What decided the battle?", (
            ("speed", "Speed"), ("passive", "A passive"), ("ban", "A ban"), ("gear", "Gear"),
            ("luck", "Luck"), ("draft", "The draft"),
            ("play", "How I played" if good else "A mistake of mine"))),
        "problem": Ask("problem", "Which of their heroes gave you the most trouble?",
                       ((_NOBODY, "None of them"),), theirs, hint="What did it do?"),
        "first": Ask("first", "Who moved first?", (("unsure", "I don't know"),),
                     (*mine, *theirs), hint="Did you expect that?"),
    }


def every(draft: Draft, told: Told, result: str | None, name: Name,
          known: Callable[[str], str] | None = None) -> dict[str, Ask]:
    """All that can be asked about this draft, by id."""
    found = {ask.id: ask for ask in (why(draft, way, name) for way in own_ways(told))}
    found |= _battle(draft, result)
    if heroes := _suggested(told):
        found["nonsense"] = Ask("nonsense", "Was one of the suggestions nonsense?",
                                (("no", "No"),), heroes, hint="Why does that hero not fit?")
        found["missing"] = Ask("missing", "Who was missing from the suggestions?",
                               ((_NOBODY, "Nobody"),), search=True, hint="Why that hero?")
    if len(told.places) == 4:
        found["places"] = Ask("places", "Did the places make sense?",
                              (("yes", "Yes, they were fine"),), places=told.places,
                              hint="Why there?")
    if told.lines:
        found["plan"] = Ask("plan", "Was something in the plan wrong?", (
            ("fine", "No, all fine"),
            *((f"line{n}", line) for n, line in enumerate(told.lines))),
            hint="What is right?")
    if banned := draft.chosen(Kind.FINAL_BAN, Side.MINE):
        others = tuple(hero for hero in draft.picks(Side.THEIRS) if hero not in banned)
        found["ban"] = Ask("ban", "Looking back, whom would you have banned?",
                           (("same", f"{name(banned[0])} again"),), others, hint="Why?")
    return found


def chosen(draft: Draft, told: Told, result: str | None, name: Name, seed: int) -> list[Ask]:
    """Those for right after the draft, without the ones that have an answer already. `seed`
    belongs to the draft, so that the same ones come again after a restart."""
    all_, most = every(draft, told, result, name), MOST.get(result, 4)
    first = [key for key in all_ if key.startswith("why/")][:MOST_WAYS if result != "won" else 2]
    first += [key for key in (("decided", "problem") if result == "lost" else ("decided",))
              if key in all_]
    order = {"lost": ("nonsense", "places", "ban", "plan", "missing", "first"),
             "won": ("places", "problem", "missing", "first", "plan", "nonsense")}.get(
        result, ("nonsense", "missing", "ban", "places", "plan"))
    rest = [key for key in order if key in all_]
    turn = seed % len(rest) if rest else 0
    wanted = [*first, *rest[turn:], *rest[:turn]][:most]
    return [all_[key] for key in wanted if key not in told.replies]


def in_words(ask: Ask, reply: Reply, name: Name) -> str:
    """An answer as a sentence, for the file."""
    if reply.skipped:
        return "skipped"
    said = dict(ask.choices).get(reply.choice, reply.choice)
    if reply.hero:
        said = said.replace("…", name(reply.hero)) if "…" in said else name(reply.hero)
    if reply.places:
        said = "No, rather " + ", ".join(f"{spot} {name(hero)}" for spot, hero in reply.places)
    return ". ".join(filter(None, (said, reply.words)))
